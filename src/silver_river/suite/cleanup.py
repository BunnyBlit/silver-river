from pathlib import Path
from silver_river.suite.digitalocean import Droplet, destroy_all, list_tagged
from silver_river.suite.state import load_state

def cleanup(root:Path, suite_id:str | None, all_flag:bool=False, skip:bool=False) -> int:
    live = list_tagged("silver-river")
    to_destroy = live
    if not all_flag:
        state = load_state(root, suite_id)
        ids_in_state = {i.box.droplet_id for i in state.boxes}
        to_destroy = [d for d in to_destroy if d.id in ids_in_state]
        filter_ids = {d.id for d in to_destroy}
        tagged = list_tagged(state.suite_tag)
        new = [d for d in tagged if d.id not in filter_ids]
        to_destroy.extend(new)
    
    if not to_destroy:
        print("Nothing to clean up")
        return 0
    
    confirmed = prompt_and_destroy(to_destroy, skip)
    if confirmed:
        wanted = {d.id for d in to_destroy}
        remaining = [d for d in list_tagged("silver-river") if d.id in wanted]
        if remaining:
            print("... still alive, delete these manually:")
        for d in remaining:
            print(f"doctl compute droplet delete {d.id} --force")
        return len(remaining)

    print("Aborted, nothing destroyed")
    return 0

def prompt_and_destroy(droplets:list[Droplet], skip:bool=False) -> bool:
    print("Will Destroy:")
    for droplet in droplets:
        print(f"{droplet.name}\t{droplet.id}")
    
    if skip or confirm(f"destroy these {len(droplets)} droplets?"):
        destroy_all(droplets)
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
    
