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
    bad_runs = [] # collected and destroyed, but the run itself failed or left no results
    for launched in state.boxes:
        machine = by_id.get(launched.box.machine_id)
        if not machine:
            print(f"{launched.target} isn't alive")
            print(f"Can't collect stats from it")
            continue
        try:
            exited = bench_status(launched.box)
            if exited is None:
                print(f"{launched.target} is still running")
                still_alive.append(launched)
                continue
            if exited > 0:
                print(f"{launched.target} did not exit cleanly, see {state.suite_id}_{launched.target}_bench.log")
                bad_runs.append(launched)
            
            #pulling down benchmark results
            launched.box.rsync_from("/root/silver-river/benchmark_results/", root / "benchmark_results")
            launched.box.rsync_from("/root/silver-river/bench.log", root / "benchmark_results" / f"{state.suite_id}_{launched.target}_bench.log")

            names = launched.box.ssh("cd /root/silver-river/benchmark_results && ls *.json 2>/dev/null || true").split()
            if not names:
                print(f"No results seen for {launched.target}, see {state.suite_id}_{launched.target}_bench.log")
                if launched not in bad_runs:
                    bad_runs.append(launched)

            for file in [(root / "benchmark_results" / name) for name in names]:
                with open(file, "r") as f:
                    raw = json.load(f)
                    print(f"{launched.target}: {file.name} -> {raw["metadata"]["outcome"]} {raw["metadata"]["failed_checks"]}")
    
            if not keep:
                alive = destroy_and_verify([machine])
                still_alive.extend(alive)

        except CalledProcessError as e:
            print(f"leaving {launched.target} up, unable to rsync")
            print(f"{e}")
            still_alive.append(launched)
            continue
        except SshError as e:
            print(f"leaving {launched.target} up, unable to ssh to it")
            print(f"{e}")
            still_alive.append(launched)
            continue

    return 0 if not still_alive and not bad_runs else 1
    
        



def bench_status(box:Box) -> int | None:
    status = box.ssh("cat /root/silver-river/bench.exit 2>/dev/null || true")
    if status:
        return int(status)
    return None