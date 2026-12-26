
from pathlib import Path
import tempfile
from silver_river.suite.box import Box
from silver_river.suite.cloud import create_machine
from silver_river.suite.digitalocean import DoctlError, destroy_all, list_tagged
from silver_river.suite.preflight import load_deploy
from silver_river.suite.state import new_suite_id

EXPECTED = "hello from the laptop\n"

def smoke(root: Path, targets: list[str]) -> None:
    suite_id = new_suite_id()
    suite_tag = f"sr-{suite_id}"
    for target in targets:
        name = f"sr-{target}-{suite_id}"
        deploy = load_deploy(root, target)
        machine = None
        try:
            print(f"Target: {name}", flush=True)
            print("creating...", flush=True)
            machine = create_machine(name, deploy, suite_id=suite_id)
            (root / ".suite").mkdir(exist_ok=True) # make sure the .suite dir was created for holding onto known_hosts
            box = Box(machine_id=machine.id, ip=machine.ip, ssh_key=deploy.ssh_key,
                    known_hosts=root / ".suite" / f"{name}.known_hosts")
            print("waiting for ssh...", flush=True)
            box.wait_for_ssh()
            # sanity check
            box_name = box.ssh("uname -a")
            print(f"uname -a: {box_name}", flush=True)
            if "Linux" not in box_name: raise RuntimeError("Box name doesn't contain Linux!")

            # remote commands
            print("piping...", flush=True)
            box.pipe_from(["printf", "%s", EXPECTED], "cat > /tmp/hello")
            remote_text = box.ssh("cat /tmp/hello")

            # sync to get local text
            print("syncing...", flush=True)
            with tempfile.TemporaryDirectory() as tmp:
                box.rsync_from("/tmp/hello", Path(tmp))
                print("Done! Sync check", flush=True)
                with open(Path(tmp) / "hello", "r") as f:
                    local_text = f.read()
                print(f"remote: {remote_text}", flush=True)
                print(f"local: {local_text}", flush=True)
                cmp_result = remote_text == EXPECTED and local_text == EXPECTED
                print(f"same? {cmp_result}", flush=True)
                if not cmp_result: raise RuntimeError(f"Text was not the same across local and the box\nlocal:{repr(local_text)}\nremote:{repr(remote_text)}")
        finally:
            tagged = []
            try:
                tagged = list_tagged(suite_tag)
            except DoctlError as e:
                print(f"unable to get a machine list for {suite_tag}", flush=True)
                print(f"{e}", flush=True)
            ids = {d.id for d in tagged}
            pending = tagged + ([machine] if machine and machine.id not in ids else [])
            failed = destroy_all(pending)
            if failed:
                 print(f"Was unable to completely destroy {", ".join([str(d.id) for d in failed])}")
                 print(f"use the digital ocean console to completely remove them")
           
            print("----------", flush=True)
        