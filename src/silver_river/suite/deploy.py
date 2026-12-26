from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Annotated, Literal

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
        if not Path(f"{result}.pub").exists():
            raise ValueError(f"public ssh key not found: {result}.pub")
        return result

class HetznerDeploy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["hetzner"]
    server_type: str
    location: str
    image: str
    ssh_key: Path

    @field_validator('ssh_key', mode='after')
    @classmethod
    def key_exists(cls, path:Path) -> Path:
        result = path.expanduser()
        if not result.exists():
            raise ValueError(f"ssh key not found: {result}")
        if not Path(f"{result}.pub").exists():
            raise ValueError(f"public ssh key not found: {result}.pub")
        return result

Deploy = Annotated[DigitalOceanDeploy | HetznerDeploy, Field(discriminator="kind")]