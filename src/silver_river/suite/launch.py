"""Launch a benchmarking suite across many potential deploys"""

from datetime import datetime
import secrets
import shlex
from silver_river.suite.box import Box
from silver_river.suite.digitalocean import create_droplet
from silver_river.suite.preflight import PlannedRun, preflight
from silver_river.suite.state import LaunchedBox, SuiteState, new_suite_id, save_state
from pathlib import Path

def launch(root:Path, targets: list[str]) -> SuiteState:
    plans, warnings = preflight(root, targets)
    if warnings:
        for warning in warnings:
            print(warning)
    suite_id = new_suite_id()
    suite_tag = f"sr-{suite_id}"
    state = SuiteState(suite_id=suite_id, suite_tag=suite_tag, boxes=[])
    for plan in plans:
        launched_box = create_box(root, state, plan)
        state.boxes.append(launched_box)
        save_state(root, state)
        launched_box.box.wait_for_ssh()
        provision(launched_box.box, root, plan.harness_commit)
        ship(root, launched_box.box, plan)
        write_env(launched_box.box, plan)
        start_bench(launched_box.box)
    return state

def create_box(root:Path, state:SuiteState, plan:PlannedRun) -> LaunchedBox:
    """Create a box on a cloud platform to run the benchmark on.
    modified the running suite state"""

    box_name = f"sr-{plan.name}-{state.suite_id}"
    droplet = create_droplet(box_name, plan.deploy, ["silver-river", state.suite_tag])
    (root / ".suite").mkdir(exist_ok=True) # make sure the .suite dir was created for holding onto known_hosts
    box = Box(droplet_id=droplet.id, ip=droplet.ip, ssh_key=plan.deploy.ssh_key,
            known_hosts=root / ".suite" / f"{box_name}.known_hosts")
    return LaunchedBox(
        target=plan.name,
        box=box,
        agd_commit=plan.agd_commit,
        harness_commit=plan.harness_commit,
        launched_at=datetime.now()
    )

def provision(box:Box, root:Path, harness_commit:str) -> None:
    install_script = box.ssh(f"cd /root/silver-river && git show {harness_commit}:scripts/box/install_docker.sh")
    box.ssh("bash -s", f"{install_script}")

def ship(root:Path, box:Box, plan:PlannedRun) -> None:
    """push the harness and AGD system code to the remote box"""
    box.pipe_from(
        ["git", "-C", f"{root}", "archive", plan.harness_commit],
        "mkdir -p /root/silver-river && tar -x -C /root/silver-river"
    )
    box.pipe_from(
        ["git", "-C", f"{plan.agd_repo}", "archive", plan.agd_commit],
        "mkdir -p /root/agd && tar -x -C /root/agd"
    )

def write_env(box:Box, plan:PlannedRun) -> None:
    box.ssh(
        "cat > /root/silver-river/.env",
        input=f"""
        AGD_REPO=/root/agd
        SR_AGD_COMMIT={plan.agd_commit}
        SR_OBS_PASSWORD={secrets.token_hex(16)}
        """
    )

def start_bench(box:Box) -> None:
    bench_cmd = shlex.quote("nohup sh -c 'scripts/box/bench.sh do-c-4 bench > bench.log 2>&1; echo $? > bench.exit' > /dev/null 2>&1 &")
    box.ssh(f"cd /root/silver-river && {bench_cmd}")
