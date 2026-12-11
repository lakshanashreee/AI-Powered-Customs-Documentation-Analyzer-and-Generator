#!/usr/bin/env bash
set -euo pipefail

echo "=== CrossBorder Ready AWS EC2 Docker Bootstrap ==="

if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker & Docker Compose plugin..."
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl gnupg
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$USER" || true
fi

# Add 4GB swap as a safety buffer if instance has 8GB RAM
if [ ! -f /swapfile ] && [ "$(free -g | awk '/Mem:/ {print $2}')" -lt 12 ]; then
  echo "Adding 4GB swapfile for extra memory safety..."
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "Building and starting all CrossBorder Ready containers..."
sudo docker compose up -d --build

PUBLIC_IP=$(curl -fsS http://169.254.169.254/latest/meta-data/public-ipv4 2>/dev/null || curl -fsS https://checkip.amazonaws.com 2>/dev/null || echo "<YOUR-EC2-IP>")

echo ""
echo "Deployment initiated! Check container status with:"
echo "  sudo docker compose ps"
echo "  sudo docker compose logs -f ollama-init ai-service"
echo ""
echo "Once all containers show 'healthy', open in your browser:"
echo "  http://${PUBLIC_IP}"
