from pathlib import Path
import shlex
import subprocess
from pydantic import BaseModel
import time

class SshError(RuntimeError):
    """Class for ssh errors so we can also hold onto the stderr messages
    ssh raises
    """

class Box(BaseModel):
    machine_id: int
    ip: str
    ssh_key: Path
    known_hosts: Path

    def ssh(self, cmd: str, input: str | None = None) -> str:
        try:
            result = subprocess.run(["ssh", *self._ssh_opts(), f"root@{self.ip}", cmd], check=True, text=True, capture_output=True, input=input)
        except subprocess.CalledProcessError as e:
            raise SshError(e.stderr) from e # attach stderr info to the error
        return result.stdout
    
    def wait_for_ssh(self, timeout:float = 180) -> None:
        start = time.monotonic()
        err = None
        while(time.monotonic() < start + timeout):
            try:
                self.ssh("true")
                return
            except SshError as e:
                err = f"{e}"
                time.sleep(2)
        raise TimeoutError(err)
    
    def pipe_from(self, local_cmd: list[str], remote_cmd:str) -> None:
        """ pipe the results of local_cmd over to remote_cmd"""
        producer = subprocess.Popen(local_cmd, stdout=subprocess.PIPE)
        try:
            subprocess.run(["ssh", *self._ssh_opts(), f"root@{self.ip}", remote_cmd], stdin=producer.stdout, check=True)
            if producer.stdout: producer.stdout.close()
            if producer.wait() != 0: raise RuntimeError(f"producer {local_cmd} didn't terminate correctly")
        finally:
            if producer.stdout: producer.stdout.close()
            producer.wait()
    
    def rsync_from(self, remote_path: str, local_path: Path) -> None:
        subprocess.run(["rsync", "-az", "-e", shlex.join(["ssh", *self._ssh_opts()]), f"root@{self.ip}:{remote_path}", f"{local_path.resolve()}"], check=True)

    def _ssh_opts(self) -> list[str]:
        """set all the SSH options we know we need to run ssh commands"""
        return [
            "-i", f"{self.ssh_key}",
            "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes", #never prompt
            "-o", "ConnectTimeout=10", #timeouts so we can attempt reconnects
            "-o", "ServerAliveInterval=15", #notice a dead connection rather than hanging
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={self.known_hosts}"
        ]
