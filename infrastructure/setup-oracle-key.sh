#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p "$HOME/.ssh"
file="$HOME/.ssh/authorized_keys"
touch "$file"
if grep -q ' vestis-actions$' "$file"; then
  echo "VESTIS key already installed."
  exit 1
fi
tmp=$(mktemp -d)
trap 'rm -f "$tmp/key" "$tmp/key.pub"; rmdir "$tmp"' EXIT
ssh-keygen -q -t ed25519 -N '' -C vestis-actions -f "$tmp/key"
host=$(cut -d ' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)
printf 'restrict,command="bash /home/ubuntu/apps/vestis/backend/infrastructure/deploy-oracle.sh" %s\n' "$(cat "$tmp/key.pub")" >> "$file"
printf 'ORACLE_KNOWN_HOST\n80.225.204.56 %s\nORACLE_DEPLOY_KEY\n' "$host"
cat "$tmp/key"
