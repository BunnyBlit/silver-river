from typing import Literal
from pydantic import BaseModel


class Machine(BaseModel):
    provider: Literal["digitalocean", "hetzner"]
    id: int
    name: str
    ip: str