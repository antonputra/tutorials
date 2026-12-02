#!/bin/bash
# app-uses-database-at.sh <address>: on the app's machine, point the app at a database on another machine, and
# stop the database that runs here. "local" puts it back: the app asks the database on its own machine again.
set -euo pipefail
if [ "$1" = local ]; then
  sudo rm -f /etc/systemd/system/tickets.service.d/database.conf
  sudo systemctl start postgresql@18-main
else
  sudo mkdir -p /etc/systemd/system/tickets.service.d
  printf '[Service]\nEnvironment=DATABASE_URL=postgresql://tickets:tickets@%s:5432/tickets\n' "$1" | sudo tee /etc/systemd/system/tickets.service.d/database.conf
  sudo systemctl stop postgresql@18-main
fi
sudo systemctl daemon-reload
sudo systemctl restart tickets
sleep 2
echo "the database on this machine is $(systemctl is-active postgresql@18-main || true); the app is $(systemctl is-active tickets)"
curl -s http://127.0.0.1/events/2; echo
