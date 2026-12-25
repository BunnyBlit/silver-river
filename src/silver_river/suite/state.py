"""keep track of launched boxes for benchmarking"""

from datetime import UTC, datetime
from pathlib import Path
from pydantic import BaseModel, ConfigDict
import os
import json
import re
from silver_river.suite.box import Box

SUITE_ID = re.compile(r"\d{8}-\d{6}")

def new_suite_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")

class LaunchedBox(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str #name of the target .env file
    label: str #from the plan
    box: Box # the box we launched
    agd_commit: str
    harness_commit: str #what was shipped
    launched_at: datetime

class SuiteState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    suite_id: str
    suite_tag: str
    boxes: list[LaunchedBox]

def suite_dir(root: Path, suite_id: str) -> Path:
    """get the path to a suite's data dir from root by id
    no guarantee that this dir actually exists
    """
    dir_path = root / ".suite" / suite_id
    return dir_path

def save_state(root: Path, state: SuiteState) -> None:
    save_dir = suite_dir(root, state.suite_id)
    save_dir.mkdir(exist_ok=True, parents=True)
    #atomic write -- write everything to a temp file,then promote it in one op
    (save_dir / "state.json.tmp").write_text(state.model_dump_json(indent=2))
    os.replace(save_dir / "state.json.tmp", save_dir / "state.json")

def load_state(root: Path, suite_id: str | None = None) -> SuiteState:
    """
    Load a state from a suite_id's state.json file, if it exists. If no id is passed in, return 
    the latest state.
    If state.json doesn't exist for suite_id or latest, raise a runtime error
    """
    if suite_id:
        state_dir = suite_dir(root, suite_id)
    else:
        state_dir = _find_latest_suite(root)
    
    if state_dir is None:
        raise RuntimeError(f"Unable to load a state for suite {suite_id} from {root}")
    
    if not (state_dir / "state.json").exists():
        raise RuntimeError(f"Unable to load state from {state_dir}")
    
    return SuiteState.model_validate_json((state_dir / "state.json").read_text())

def _find_latest_suite(root:Path) -> Path | None:
    """function to iterate over the ids (which are timestamps) and find the latest one
    for when None gets passed to load_state
    """
    state_dir = root / ".suite"
    if not state_dir.exists():
        return None
    dirs = [path for path in state_dir.iterdir() if SUITE_ID.fullmatch(path.name) and (path / "state.json").exists()]
    return max(dirs, key=lambda path: path.name, default=None)
