#!/bin/bash
# Put the app on the one server: files in /opt/tickets, a user, three systemd units. Run in the VM with sudo.
set -euo pipefail
id tickets > /dev/null 2>&1 || useradd --system --home /opt/tickets --shell /usr/sbin/nologin tickets
rm -rf /opt/tickets.new && mkdir -p /opt/tickets.new
tar -xzf "$1" -C /opt/tickets.new
rm -rf /opt/tickets.old; [ -d /opt/tickets ] && mv /opt/tickets /opt/tickets.old
mv /opt/tickets.new /opt/tickets
chown -R root:root /opt/tickets
install -m 644 /opt/tickets/vm/tickets.service /opt/tickets/vm/payments-standin.service /opt/tickets/vm/mail-standin.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --quiet tickets payments-standin mail-standin
systemctl restart payments-standin mail-standin tickets
sleep 2
systemctl is-active tickets payments-standin mail-standin
