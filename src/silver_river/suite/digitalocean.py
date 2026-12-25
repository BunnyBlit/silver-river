"""For creating and tearing down digital ocean instances via doctl"""

from pathlib import Path
from pydantic import BaseModel
from typing import Any, Self
import json
import subprocess

from silver_river.suite.deploy import DigitalOceanDeploy

class DoctlError(RuntimeError):
    ...

class Droplet(BaseModel):
    id: int
    name: str
    ip: str

    @classmethod
    def from_doctl(cls, obj:dict) -> Self:
        """create the droplet object based on what we get from doctl json
        args:
            obj (dict): parsed doctl json
        """
        ip_addr = next(iter([address["ip_address"] for address in obj["networks"]["v4"] if address["type"] == "public"]), None)
        if ip_addr is None: raise DoctlError(f"{obj['name']} did not have a public ip v4 address")
        return cls(
            id=obj["id"],
            name=obj["name"],
            ip=ip_addr
        )

def _doctl_json(args: list[str]) -> Any:
    try:
        process = subprocess.run(["doctl", *args, "-o", "json"], check=True, text=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise DoctlError(e.stderr) from e

    return json.loads(process.stdout)

def key_fingerprint(key:Path) -> str:
    """read a public ssh key at key, return its fingerprint"""
    process = subprocess.run(["ssh-keygen", "-l", "-E", "md5", "-f", f"{key}.pub"], check=True, text=True, capture_output=True)
    return process.stdout.split()[1].removeprefix("MD5:")

def create_droplet(name: str, deploy:DigitalOceanDeploy, tags: list[str]) -> Droplet:
    """Create a new droplet!
    args:
        name (str) -- name of the droplet. By convention, this should be "sr-<target>-<suite_id>"
        deploy (DigitalOceanDeploy) -- deployment information
        tags (list[str]) -- list of tags to give the droplet. by convention, this should contain "silver-river"
    """
    # TODO: add warnings for missing silver-river in tags, or if the name doesn't follow convention

    result = _doctl_json([
        "compute", "droplet", "create", name, 
        "--size", deploy.size, 
        "--region", deploy.region, 
        "--image", deploy.image,
        "--ssh-keys", key_fingerprint(deploy.ssh_key),
        "--tag-names", ",".join(tags),
        "--wait",
        "--wait-timeout", "5m"
    ])
    droplet_info = next(iter(result), None)
    if droplet_info is None: raise DoctlError("Didn't get any droplet info back from create!")
    return Droplet.from_doctl(droplet_info)

def destroy_droplet(droplet_id: int) -> None:
    """tear down a droplet"""
    try:
        subprocess.run(["doctl", "compute", "droplet", "delete", str(droplet_id), "--force"], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        raise DoctlError(e.stderr) from e

def list_tagged(tag:str) -> list[Droplet]:
    """list all droplets with a particular tag"""
    return [
        Droplet.from_doctl(result)
        for result in _doctl_json(["compute", "droplet", "list", "--tag-name", f"{tag}"])
    ]

def destroy_all(droplets: list[Droplet]) -> list[Droplet]:
    """Destroy each. Returns the ones that failed."""
    failed=[]
    for droplet in droplets:
        try:
            destroy_droplet(droplet.id)
        except DoctlError as e:
            print(f"{droplet.name} {droplet.id} failed to be torn down", flush=True)
            print(f"{e}", flush=True)
            failed.append(droplet)
        
    return failed

def destroy_and_verify(droplets: list[Droplet]) -> list[Droplet]:
    wanted = {d.id for d in droplets}
    destroy_all(droplets)
    remaining = [d for d in list_tagged("silver-river") if d.id in wanted]
    
    return remaining
        

