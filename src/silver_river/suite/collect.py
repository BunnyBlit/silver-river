"""Collect results from a running suite"""

import json
from pathlib import Path
from subprocess import CalledProcessError

from silver_river.suite.box import Box, SshError
from silver_river.suite.digitalocean import destroy_and_verify, list_tagged
from silver_river.suite.state import load_state

def collect(root:Path, suite_id:str | None = None, keep:bool = False) -> int:
    
    state = load_state(root, suite_id)
    alive = list_tagged(state.suite_tag)
    by_id = {d.id: d for d in alive}

    still_alive = []
    for box in state.boxes:
        droplet = by_id.get(box.box.droplet_id)
        if not droplet:
            print(f"{box.box.droplet_id} isn't alive")
            print(f"Can't collect stats from it")
            continue
        try:
            exited = bench_status(box.box)
            if exited is None:
                print(f"{box.target} is still running")
                still_alive.append(box)
                continue
            if exited > 0:
                print(f"{box.target} did not exit cleanly, see {state.suite_id}_{box.target}_bench.log")
            
            #pulling down benchmark results
            box.box.rsync_from("/root/silver-river/benchmark_results/", root / "benchmark_results")
            box.box.rsync_from("/root/silver-river/bench.log", root / "benchmark_results" / f"{state.suite_id}_{box.target}_bench.log")

            names = box.box.ssh("cd /root/silver-river/benchmark_results && ls *.json 2>/dev/null || true").split()
            if not names:
                print(f"No results seen for {box.target}")

            for file in [(root / "benchmark_results" / name) for name in names]:
                with open(file, "r") as f:
                    raw = json.load(f)
                    print(raw["metadata"]["outcome"])
                    # filter down our alive list to just the droplet we just pulled info from
    
            if not keep:
                alive = destroy_and_verify([droplet])
                still_alive.extend(alive)

        except CalledProcessError as e:
            print(f"leaving {box.target} up, unable to rsync")
            print(f"{e}")
            still_alive.append(box)
            continue
        except SshError as e:
            print(f"leaving {box.target} up, unable to ssh to it")
            print(f"{e}")
            still_alive.append(box)
            continue

    return 0 if not still_alive else 1
    
        



def bench_status(box:Box) -> int | None:
    status = box.ssh("cat /root/silver-river/bench.exit 2>/dev/null || true")
    if status:
        return int(status)
    return None