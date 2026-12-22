from pathlib import Path
import shutil
import subprocess
import tomllib
from dotenv import dotenv_values
from pydantic import BaseModel, ValidationError
from silver_river.settings import BenchSettings, load_settings
from silver_river.suite.deploy import DigitalOceanDeploy


WORKLOAD_FIELDS = ("godot_env", "duration", "interval", "fps", "width", "height", "godot_rendering_driver", "godot_warmup", "obs_warmup")

class PlannedRun(BaseModel):
    name: str
    deploy: DigitalOceanDeploy
    settings: BenchSettings
    agd_repo: Path
    agd_commit: str
    harness_commit: str

class PreflightError(Exception):
    errors: list[str]
    warnings: list[str] | None = None

    def __init__(self, errors, warnings=None):
        super().__init__(errors, warnings)
        self.errors=errors
        self.warnings=warnings or []

def plan_target(root_dir: Path, name: str, agd_repo: Path, agd_commit: str, harness_commit: str) -> PlannedRun:
    deploy = load_deploy(root_dir, name)
    if not (root_dir / "targets" / "shared.env").exists():
        raise FileNotFoundError(root_dir / "targets" / "shared.env")
    env_values = dotenv_values(root_dir / "targets" / "shared.env") or {}
    if not (root_dir / "targets" / f"{name}.env").exists():
        raise FileNotFoundError(root_dir / "targets" / f"{name}.env")

    env_values.update(**dotenv_values(root_dir / "targets" / f"{name}.env"))
    
    clean_values: dict[str, str] = {}
    for key, value in env_values.items():
        if value is not None:
            clean_values[key] = value
        else:
            raise ValueError(f"targets/{name}.env: {key} has no value")

    # append in the AGD commit & preflight obs password placeholder
    clean_values["SR_AGD_COMMIT"] = agd_commit
    clean_values["SR_OBS_PASSWORD"] = "preflight-placeholder"

    settings = load_settings(clean_values)
    return PlannedRun(
        name=name,
        deploy=deploy,
        settings=settings,
        agd_repo=agd_repo,
        agd_commit=agd_commit,
        harness_commit=harness_commit
    )

def load_deploy(root_dir: Path, name: str) -> DigitalOceanDeploy:
    with open(root_dir / "targets" / f"{name}.toml", "rb") as f:
        return DigitalOceanDeploy.model_validate(tomllib.load(f))

def preflight(root_dir: Path, names: list[str]) -> tuple[list[PlannedRun], list[str]]:
    warnings = []
    errors = []

    # test for doctl, ssh & rsync
    missing_tools = [tool for tool in ["git", "doctl", "ssh", "rsync"] if not shutil.which(tool)]
    if missing_tools:
       raise PreflightError([f"missing {tool}, please install" for tool in missing_tools])
    
    # test for local .env
    agd_repo_env = dotenv_values(root_dir / ".env").get("AGD_REPO")
    if not agd_repo_env:
        raise PreflightError(["missing AGD repo path, set AGD_REPO in .env"])

    # get both commits, test that nothing is dirty
    try:
        harness_dirty = git_dirty(root_dir, ":!src/silver_river/suite")
        if harness_dirty:
            errors.append("Harness git repo is dirty -- commit everything you want to run or it won't be on the remote box")
        
        agd_repo_path = Path(agd_repo_env).expanduser().resolve()
        agd_dirty = git_dirty(agd_repo_path)
        if agd_dirty:
            warnings.append(f"Brawler AGD repo is dirty -- might have differences between local and remote boxes")
        
        harness_commit = git_head(root_dir)
        agd_commit = git_head(agd_repo_path)
    except subprocess.CalledProcessError as e:
        raise PreflightError([e.stderr]) from e

    # per target validation
    plans:list[PlannedRun] = []
    for target in names:
        try:
            plans.append(plan_target(root_dir, target, agd_repo_path, agd_commit, harness_commit))
        except (ValidationError, ValueError, OSError, tomllib.TOMLDecodeError) as e:
            errors.append(f"{target}: {e}")
    
    # across target validation
    if len(plans) > 1:
        if len([plan.settings.label for plan in plans]) != len(set([plan.settings.label for plan in plans])):
            errors.append(f"not all target labels are unique: {[plan.settings.label for plan in plans]}")
        
        cross_target_problems = []
        first = plans[0]
        for field in WORKLOAD_FIELDS:
            values = {p.name: getattr(p.settings, field) for p in plans}
            if any(v != getattr(first.settings, field) for v in values.values()):
                cross_target_problems.append(f"{field} is different across targets: {values}")
        
        if any([plan.settings.role == "measure" for plan in plans]):
            errors.extend(cross_target_problems)
        else:
            warnings.extend(cross_target_problems)
    
    # finally doctl check
    process = subprocess.run(["doctl", "account", "get"], capture_output=True)
    if process.returncode != 0:
        errors.append("Unable to get any account information from doctl")
    
    if errors:
        raise PreflightError(errors, warnings)

    return plans, warnings

def git_head(repo:Path) -> str:
    result = run(["git", "-C", f"{repo}", "rev-parse", "--short", "HEAD"])
    return result

def git_dirty(repo:Path, *exclude: str) -> bool:
    result = run(["git", "-C", f"{repo}", "status", "--porcelain", "--", ".", *exclude])
    return bool(result) #a blank result is a clean git repo

   
def run(cmd: list[str]) -> str:
    process = subprocess.run(cmd, check=True, text=True, capture_output=True)
    return process.stdout.strip()
