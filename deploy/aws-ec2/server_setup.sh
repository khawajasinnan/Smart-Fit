#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 EC2 server for SmartFit (run on the SERVER, not your PC):
#   bash ~/smartfit/deploy/aws-ec2/server_setup.sh
# Installs Docker and Docker Compose from Ubuntu's own packages, adds 4 GB of swap (headroom for the
# AI models while the images build), and caps Docker's log files so they never fill the disk.
set -euo pipefail

echo "== Installing Docker =="
sudo apt-get update -y
sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "== Log size limits =="
echo '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}' | sudo tee /etc/docker/daemon.json >/dev/null
sudo systemctl restart docker

echo "== 4 GB swap =="
if ! sudo swapon --show | grep -q /swapfile; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

docker --version
docker compose version
echo
echo "Done. Log out and back in once (so 'docker' works without sudo), then follow step 6 of the README."
