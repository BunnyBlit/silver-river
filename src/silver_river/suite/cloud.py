"""Generic, cross-cloud functions for doing things on several different clouds"""

from typing import assert_never

from silver_river.suite.deploy import Deploy, DigitalOceanDeploy, HetznerDeploy
from silver_river.suite.digitalocean import create_droplet
from silver_river.suite.machine import Machine

def create_machine(name: str, deploy: Deploy, suite_id: str) -> Machine:
    match deploy:
        case DigitalOceanDeploy():
           return create_droplet(name, deploy, ["silver-river", f"sr-{suite_id}"])    
        case HetznerDeploy():
            raise NotImplementedError("hetzner")
        case _:
            assert_never(deploy)