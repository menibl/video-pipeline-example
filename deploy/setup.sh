#!/usr/bin/env bash
# setup.sh — install Docker + Docker Compose on a fresh Ubuntu/Debian host
# Run as root: sudo bash setup.sh

set -euo pipefail

echo "==> Updating package index..."
apt-get update -q

echo "==> Installing dependencies..."
apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
    lsb-release

echo "==> Adding Docker GPG key..."
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
chmod a+r /etc/apt/keyrings/docker.gpg

echo "==> Adding Docker apt repository..."
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" \
  | tee /etc/apt/sources.list.d/docker.list > /dev/null

echo "==> Installing Docker Engine + Compose plugin..."
apt-get update -q
apt-get install -y --no-install-recommends \
    docker-ce \
    docker-ce-cli \
    containerd.io \
    docker-buildx-plugin \
    docker-compose-plugin

echo "==> Enabling Docker to start on boot..."
systemctl enable --now docker

echo ""
echo "Docker installed successfully."
docker --version
docker compose version

echo ""
echo "Next steps:"
echo "  1. Copy the video-pipeline directory to this host"
echo "  2. cd video-pipeline"
echo "  3. cp .env.example .env  # then fill in DB credentials and camera IDs"
echo "  4. docker compose build"
echo "  5. docker compose up -d  # starts stream-1 only"
echo "  6. docker compose --profile full up -d  # starts all 5 streams"
