from pathlib import Path
from silver_river.suite.digitalocean import destroy_and_verify, list_tagged
from silver_river.suite.state import load_state
from silver_river.suite.cloud import Machine

def cleanup(root:Path, suite_id:str | None, all_flag:bool=False, skip:bool=False) -> int:
    live = list_tagged("silver-river")
    to_destroy = live
    if not all_flag:
        state = load_state(root, suite_id)
        ids_in_state = {i.box.machine_id for i in state.boxes}
        to_destroy = [d for d in to_destroy if d.id in ids_in_state]
        filter_ids = {d.id for d in to_destroy}
        tagged = list_tagged(state.suite_tag)
        new = [d for d in tagged if d.id not in filter_ids]
        to_destroy.extend(new)
    
    if not to_destroy:
        print("Nothing to clean up")
        return 0
    
    if not confirm_destroy(to_destroy, skip):
        print("Aborted, nothing destroyed")
        return 0
    
    remaining = destroy_and_verify(to_destroy)
    if remaining:
        print("still alive, delete these manually:")
        for d in remaining:
            print(f"doctl compute droplet delete {d.id} --force")
        return 1
    
    print("done")
    return 0

    

def confirm_destroy(machines:list[Machine], skip:bool=False) -> bool:
    if skip:
        return True

    print("Will Destroy:")
    for machine in machines:
        print(f"{machine.name}\t{machine.id}")
    
    if confirm(f"destroy these {len(machines)} machines?"):
        return True
    return False
    

def confirm(prompt: str, default: bool = False) -> bool:
    suffix = " [y/N]: "
    while True:
        choice = input(prompt + suffix).strip().lower()
        if not choice:
            return default
        if choice in ("y", "yes"):
            return True
        if choice in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")
    
