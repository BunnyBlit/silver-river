"""Launch a benchmarking suite across many potential deploys"""

from datetime import UTC, datetime
import secrets
import shlex
from silver_river.suite.box import Box
from silver_river.suite.digitalocean import create_droplet
from silver_river.suite.preflight import PlannedRun, preflight, run
from silver_river.suite.state import LaunchedBox, SuiteState, new_suite_id, save_state, suite_dir
from pathlib import Path

def launch(root:Path, targets: list[str]) -> SuiteState:
    plans, warnings = preflight(root, targets)
    if warnings:
        for warning in warnings:
            print(warning)
    suite_id = new_suite_id()
    suite_tag = f"sr-{suite_id}"
    state = SuiteState(suite_id=suite_id, suite_tag=suite_tag, boxes=[])
    print(f"starting suite {suite_id} ...", flush=True)
    for plan in plans:
        print(f"creating a remote box for {plan.name}", flush=True)
        launched_box = create_box(root, state, plan)
        state.boxes.append(launched_box)
        print(f"saving state for {plan.name}", flush=True)
        save_state(root, state)
        print(f"waiting for ssh on {plan.name}", flush=True)
        launched_box.box.wait_for_ssh()
        print(f"provisioning for {plan.name}", flush=True)
        provision(root, launched_box.box, plan.harness_commit)
        print(f"deploying code to {plan.name}", flush=True)
        ship(root, launched_box.box, plan)
        print(f"writing env for {plan.name}", flush=True)
        write_env(launched_box.box, plan)
        print(f"starting benchmark for {plan.name}", flush=True)
        start_bench(launched_box.box, plan.name)
        print("done!", flush=True)
        print("-----------", flush=True)
    return state

def create_box(root:Path, state:SuiteState, plan:PlannedRun) -> LaunchedBox:
    """Create a box on a cloud platform to run the benchmark on"""

    box_name = f"sr-{plan.name}-{state.suite_id}"
    droplet = create_droplet(box_name, plan.deploy, ["silver-river", state.suite_tag])
    (root / ".suite").mkdir(exist_ok=True) # make sure the .suite dir was created for holding onto known_hosts
    suite_path = suite_dir(root, state.suite_id)
    suite_path.mkdir(exist_ok=True, parents=True)
    box = Box(droplet_id=droplet.id, ip=droplet.ip, ssh_key=plan.deploy.ssh_key,
            known_hosts=suite_path / f"{box_name}.known_hosts")
    return LaunchedBox(
        target=plan.name,
        label=plan.settings.label,
        box=box,
        agd_commit=plan.agd_commit,
        harness_commit=plan.harness_commit,
        launched_at=datetime.now(UTC)
    )

def provision(root:Path, box:Box, harness_commit:str) -> None:
    script = run(["git", "-C", str(root), "show", f"{harness_commit}:scripts/box/install_docker.sh"])
    box.ssh("bash -s", input=script)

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
    body = "\n".join([f"AGD_REPO=/root/agd", f"SR_AGD_COMMIT={plan.agd_commit}", f"SR_OBS_PASSWORD={secrets.token_hex(16)}"]) + "\n"
    box.ssh(
        "cat > /root/silver-river/.env",
        input=body
    )

def start_bench(box:Box, target:str) -> None:
    inner = f"cd /root/silver-river && scripts/box/bench.sh {shlex.quote(target)} bench > bench.log 2>&1; echo $? > bench.exit"
    cmd = f"nohup sh -c {shlex.quote(inner)} < /dev/null > /dev/null 2>&1 &"
    box.ssh(cmd)
