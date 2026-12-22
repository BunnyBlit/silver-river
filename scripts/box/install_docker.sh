#!/usr/bin/env bash
# script to install docker via the apt repository
set -euo pipefail

# wait until we're good to go
cloud-init status --wait || [ $? -eq 2 ]

# update apt, install curl & certs
sudo apt update -o DPkg::Lock::Timeout=300
sudo apt-get install ca-certificates curl -y -o DPkg::Lock::Timeout=300

# setup keyrings, download docker's GPG key
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

# Add the repository to Apt sources:
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update -o DPkg::Lock::Timeout=300

# install latest
sudo apt-get install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin -y -o DPkg::Lock::Timeout=300

docker compose version