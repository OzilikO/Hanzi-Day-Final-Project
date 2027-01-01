#!/usr/bin/env bash
# Prepares a new Ubuntu VM on Azure: Docker, swap, and the GitHub runner that
# deploys every release. Run it once on the VM, with the token that GitHub shows
# under Settings -> Actions -> Runners -> New self-hosted runner:
#
#     bash setup_vm.sh <token>
set -euo pipefail

token=${1:?"Usage: bash setup_vm.sh <runner token from GitHub>"}
repository=https://github.com/OzilikO/Hanzi-Day-Final-Project

sudo apt-get update
sudo apt-get install -y docker.io docker-buildx docker-compose-v2 curl
sudo usermod -aG docker "$USER"

# A small VM needs more memory than it has while it builds an image.
if [ ! -f /swapfile ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab
fi

mkdir -p ~/actions-runner
cd ~/actions-runner
latest=$(curl -fsS -o /dev/null -w '%{redirect_url}' https://github.com/actions/runner/releases/latest)
version=${latest##*/v}
curl -fsSL "https://github.com/actions/runner/releases/download/v$version/actions-runner-linux-x64-$version.tar.gz" | tar xz
sudo ./bin/installdependencies.sh
./config.sh --unattended --replace --name hanziday-vm --url "$repository" --token "$token"
# As a service it also starts after a reboot.
sudo ./svc.sh install "$USER"
sudo ./svc.sh start

echo "Ready. The runner 'hanziday-vm' should now be Idle on GitHub."
