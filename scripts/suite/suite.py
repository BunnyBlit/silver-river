""" Run a suite of benchmarks for AGD streaming"""
import argparse
from pathlib import Path
import subprocess
from pydantic import BaseModel, ValidationError, field_validator, ConfigDict
from typing import Literal
import tomllib
import shutil
from dotenv import dotenv_values
import sys
from silver_river.settings import BenchSettings, load_settings
ROOT = Path(__file__).resolve().parents[2]

WORKLOAD_FIELDS = ("godot_env", "duration", "interval", "fps", "width", "height", "godot_rendering_driver", "godot_warmup", "obs_warmup")

class DigitalOceanDeploy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["digitalocean"]
    size: str
    region: str
    image: str
    ssh_key: Path

    @field_validator('ssh_key', mode='after')
    @classmethod
    def key_exists(cls, path:Path) -> Path:
        result = path.expanduser()
        if not result.exists():
            raise ValueError(f"ssh key not found: {result}")
        return result

class PlannedRun(BaseModel):
    name: str
    deploy: DigitalOceanDeploy
    settings: BenchSettings
    agd_commit: str
    harness_commit: str

class PreflightError(Exception):
    errors: list[str]
    warnings: list[str] | None = None

    def __init__(self, errors, warnings=None):
        super().__init__(errors, warnings)
        self.errors=errors
        self.warnings=warnings or []

def plan_target(name: str, agd_commit: str, harness_commit: str) -> PlannedRun:
    deploy = load_deploy(name)
    if not (ROOT / "targets" / "shared.env").exists():
        raise FileNotFoundError(ROOT / "targets" / "shared.env")
    env_values = dotenv_values(ROOT / "targets" / "shared.env") or {}
    if not (ROOT / "targets" / f"{name}.env").exists():
        raise FileNotFoundError(ROOT / "targets" / f"{name}.env")

    env_values.update(**dotenv_values(ROOT / "targets" / f"{name}.env"))
    if not env_values:
        raise RuntimeError(f"Unable to get an environment at targets/{name}")
    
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
        agd_commit=agd_commit,
        harness_commit=harness_commit
    )

def load_deploy(name: str) -> DigitalOceanDeploy:
    with open(ROOT / "targets" / f"{name}.toml", "rb") as f:
        return DigitalOceanDeploy.model_validate(tomllib.load(f))

def preflight(names: list[str]) -> tuple[list[PlannedRun], list[str]]:
    warnings = []
    errors = []

    # test for doctl, ssh & rsync
    missing_tools = [tool for tool in ["git", "doctl", "ssh", "rsync"] if not shutil.which(tool)]
    if missing_tools:
       raise PreflightError([f"missing {tool}, please install" for tool in missing_tools])
    
    # test for local .env
    agd_repo_env = dotenv_values(ROOT / ".env").get("AGD_REPO")
    if not agd_repo_env:
        raise PreflightError(["missing AGD repo path, set AGD_REPO in .env"])

    # get both commits, test that nothing is dirty
    try:
        harness_dirty = git_dirty(ROOT, ":!scripts/suite")
        if harness_dirty:
            errors.append("Harness git repo is dirty -- commit everything you want to run or it won't be on the remote box")
        
        agd_repo_path = Path(agd_repo_env).expanduser().resolve()
        agd_dirty = git_dirty(agd_repo_path)
        if agd_dirty:
            warnings.append(f"Brawler AGD repo is dirty -- might have differences between local and remote boxes")
        
        harness_commit = git_head(ROOT)
        agd_commit = git_head(agd_repo_path)
    except subprocess.CalledProcessError as e:
        raise PreflightError([e.stderr]) from e

    # per target validation
    plans:list[PlannedRun] = []
    for target in names:
        try:
            plans.append(plan_target(target, agd_commit, harness_commit))
        except (ValidationError, ValueError, OSError, tomllib.TOMLDecodeError) as e:
            errors.append(f"{target}: {e}")
    
    # across target validation
    if len(plans) > 1:
        if len([plan.settings.label for plan in plans]) != len(set([plan.settings.label for plan in plans])):
            errors.append(f"not all target labels are unique: {[plan.name for plan in plans]}")
        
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

def cmd_check(args) -> None:
    try:
        plans, warnings = preflight(args.targets)
        print("targets:")
        for plan in plans:
            print(f"{plan.name}")
            print(f"\t{plan.settings.label}")
            print(f"\t{plan.settings.role}")
            print(f"\t{plan.deploy.size}")
            print(f"\t{plan.settings.duration}") 

        if warnings:
            print("Warning!")
            for warning in warnings:
                print(f"{warning}")
    except PreflightError as e:
        print("Errors found:")
        for error in e.errors:
            print(f"{error}")
        if e.warnings:
            print("Warning!")
            for warning in e.warnings:
                print(f"{warning}")
        sys.exit(2)

def build_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Script for running a Brawler AGD streaming benchmark suite")
    command = p.add_subparsers(dest="command", required=True, help="subcommands")
    check = command.add_parser("check", help="validate a set of targets")
    check.add_argument("targets", nargs="+", help="targets to validate (names of files in targets/)")
    check.set_defaults(func=cmd_check)
    return p

def main() -> None:
    cli = build_cli()
    args = cli.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()