#!/bin/bash
# Let a standby copy this database: one line in pg_hba.conf. The lab's network is private, so no password.
echo "host replication all all trust" >> "$PGDATA/pg_hba.conf"
