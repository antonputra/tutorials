#!/bin/bash
# database-machine.sh <the lab's files .tar.gz>: what a person types on a new, empty machine to make it the
# database's machine: install PostgreSQL, let the app's machine in, make the role, the database, the tables
# and the seats. Nothing in the machine's image does any of this.
set -euo pipefail
sudo timedatectl set-timezone America/New_York
sudo systemctl stop apt-daily.timer apt-daily-upgrade.timer     # no upgrade of its own in the middle of a sale
sudo apt-get -o DPkg::Lock::Timeout=300 update -q > /dev/null
sudo env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y -q postgresql > /tmp/apt-install.log 2>&1
tail -n 1 /tmp/apt-install.log
psql --version
sudo -u postgres psql -q -c "ALTER SYSTEM SET listen_addresses = '*'" -c "ALTER SYSTEM SET timezone = 'America/New_York'" -c "ALTER SYSTEM SET log_timezone = 'America/New_York'"
echo "host tickets tickets 192.168.252.0/24 scram-sha-256" | sudo tee -a /etc/postgresql/18/main/pg_hba.conf
sudo systemctl restart postgresql
sudo -u postgres psql -q -c "CREATE ROLE tickets LOGIN PASSWORD 'tickets'" -c "CREATE DATABASE tickets OWNER tickets"
mkdir -p ~/unpack4 && tar -xzf "$1" -C ~/unpack4
PGPASSWORD=tickets psql -h 127.0.0.1 -U tickets -d tickets -X -q -f ~/unpack4/db/schema.sql -f ~/unpack4/db/seed.sql
PGPASSWORD=tickets psql -h 127.0.0.1 -U tickets -d tickets -X -c "SELECT count(*) AS events, (SELECT count(*) FROM seats) AS seats FROM events"
sudo ss -ltn | grep 5432
