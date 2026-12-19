#!/usr/bin/env bash
# Puts the arcade online on an Oracle Cloud "Always Free" Ubuntu VM, or updates it.
#
# First time, on the VM:
#   git clone https://github.com/lastnamefirstname2027-byte/classgame.git
#   bash classgame/deploy/oracle-setup.sh
#
# To update after pushing new code, run the same script again:
#   bash classgame/deploy/oracle-setup.sh
#
# What it does:
#   1. installs Docker and git (first run only)
#   2. opens the game's port in the VM's own firewall and keeps it open after reboots
#   3. pulls the latest code from main
#   4. builds the image on the VM itself, so it matches the CPU (Arm or AMD)
#   5. runs the game in Docker, restarting it on crashes and reboots
#
# Scores live in the Docker volume "classgame-data", so rebuilds keep them.
# Change the public port with:  PUBLIC_PORT=8000 bash classgame/deploy/oracle-setup.sh

main() {
    set -euo pipefail

    local port="${PUBLIC_PORT:-80}"
    local name="classgame"
    local repo_url="https://github.com/lastnamefirstname2027-byte/classgame.git"
    local here app_dir
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    if git -C "$here/.." rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        app_dir="$(cd "$here/.." && pwd)"
    else
        app_dir="$HOME/classgame"
    fi

    if ! grep -qi '^ID=ubuntu' /etc/os-release 2>/dev/null; then
        echo "This script is for Ubuntu. Create the VM with a Canonical Ubuntu image." >&2
        exit 1
    fi

    step "1/5 Docker and git"
    if ! command -v docker >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
        sudo apt-get update -y
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io git curl
    fi
    sudo systemctl enable --now docker >/dev/null

    step "2/5 Firewall: port $port"
    open_port "$port"

    step "3/5 Latest code"
    if [ -d "$app_dir/.git" ]; then
        git -C "$app_dir" pull --ff-only
    else
        git clone --depth 1 "$repo_url" "$app_dir"
    fi
    git -C "$app_dir" log -1 --format='  %h %s'

    step "4/5 Building the image"
    sudo docker build -t "$name:latest" "$app_dir"

    step "5/5 Starting the game"
    sudo docker rm -f "$name" >/dev/null 2>&1 || true
    # --network host: the game listens straight on the VM's port, so the firewall rule above
    #   is the only thing between it and the internet.
    # PC_ID=browser: everyone at one college or home shares one public IP, so players are
    #   told apart by browser instead of by IP address.
    sudo docker run -d --name "$name" \
        --restart unless-stopped \
        --network host \
        -e PORT="$port" \
        -e PC_ID=browser \
        -v classgame-data:/data \
        --log-opt max-size=10m --log-opt max-file=3 \
        "$name:latest" >/dev/null
    sudo docker image prune -f >/dev/null

    local ok=""
    for _ in $(seq 1 20); do
        if curl -fsS --max-time 2 "http://127.0.0.1:$port/api/live" >/dev/null 2>&1; then
            ok=1
            break
        fi
        sleep 1
    done
    if [ -z "$ok" ]; then
        echo "The game didn't answer on port $port. Its last log lines:" >&2
        sudo docker logs --tail 30 "$name" >&2
        exit 1
    fi

    local ip url
    ip="$(curl -fsS --max-time 5 https://checkip.amazonaws.com 2>/dev/null | tr -d '[:space:]' || true)"
    url="http://${ip:-<your-VM-public-IP>}"
    [ "$port" = "80" ] || url="$url:$port"
    echo
    echo "The game is running: $url"
    echo "If it doesn't open from your PC, add an ingress rule for TCP port $port"
    echo "to the VM's subnet security list in the Oracle console."
}

step() {
    printf '\n== %s ==\n' "$1"
}

# Oracle's Ubuntu images block every incoming port except SSH with iptables rules
# kept in /etc/iptables/rules.v4. Open the port now, and add it to that file for reboots.
open_port() {
    local port="$1"
    local rule=(-p tcp -m state --state NEW -m tcp --dport "$port" -j ACCEPT)
    local line="-A INPUT ${rule[*]}"
    local rules=/etc/iptables/rules.v4

    if ! sudo iptables -C INPUT "${rule[@]}" 2>/dev/null; then
        sudo iptables -I INPUT 1 "${rule[@]}"
    fi

    if [ -f "$rules" ]; then
        if ! sudo grep -qxF -- "$line" "$rules"; then
            if sudo grep -q -- '--dport 22 -j ACCEPT' "$rules"; then
                sudo sed -i "0,/--dport 22 -j ACCEPT/s//&\n$line/" "$rules"
            elif sudo grep -q -- '^-A INPUT -j REJECT' "$rules"; then
                sudo sed -i "0,/^-A INPUT -j REJECT/s//$line\n&/" "$rules"
            else
                echo "  Couldn't find where to add the rule in $rules; port $port is open until the next reboot." >&2
            fi
        fi
    fi

    if command -v ufw >/dev/null 2>&1 && grep -q '^Status: active' <<<"$(sudo ufw status 2>/dev/null)"; then
        sudo ufw allow "$port/tcp" >/dev/null
    fi
    echo "  Port $port is open."
}

main "$@"
exit
