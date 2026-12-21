
from pathlib import Path
import tempfile
from silver_river.suite.box import Box
from silver_river.suite.digitalocean import DoctlError, create_droplet, destroy_droplet, list_tagged
from silver_river.suite.preflight import load_deploy
from silver_river.suite.state import new_suite_id

EXPECTED = "hello from the laptop\n"

def smoke(root: Path, targets: list[str]) -> None:
    suite_id = new_suite_id()
    suite_tag = f"sr-{suite_id}"
    for target in targets:
        name = f"sr-{target}-{suite_id}"
        deploy = load_deploy(root, target)
        droplet = None
        try:
            print(f"Target: {name}", flush=True)
            print("creating...", flush=True)
            droplet = create_droplet(name, deploy, ["silver-river", suite_tag])
            (root / ".suite").mkdir(exist_ok=True) # make sure the .suite dir was created for holding onto known_hosts
            box = Box(droplet_id=droplet.id, ip=droplet.ip, ssh_key=deploy.ssh_key,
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
            destroyed_ids = []
            if droplet:
                try:
                    destroy_droplet(droplet.id)
                    destroyed_ids.append(droplet.id)
                except DoctlError as e:
                    print(f"{droplet.name} {droplet.id} failed to be torn down", flush=True)
                    print(f"{e}", flush=True)
            tagged_droplets = []
            try:
                tagged_droplets = list_tagged(suite_tag)
            except DoctlError as e:
                print(f"unable to get a droplet list for {suite_tag}", flush=True)
                print(f"{e}", flush=True)
            for d in tagged_droplets:
                if d.id not in destroyed_ids:
                    try:
                        destroy_droplet(d.id)
                        destroyed_ids.append(d.id)
                    except DoctlError as e:
                        print(f"{d.name} {d.id} failed to be torn down", flush=True)
                        print(f"{e}", flush=True)
        print("----------", flush=True)