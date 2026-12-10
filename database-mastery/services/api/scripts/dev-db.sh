#!/usr/bin/env bash
# Starts two local PostgreSQL clusters without Docker (for dev/CI machines with PostgreSQL binaries).
#   platform: port 54321 (user dm / dm, db dm)
#   labs:     port 54322 (user labadmin / labadmin) — separate cluster, as required by the design.
set -euo pipefail
PGBIN="${PGBIN:-$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)}"
BASE="${DM_PGDATA:-/tmp/dm-pg}"
RUNAS=()
if [ "$(id -u)" = "0" ]; then id dmpg >/dev/null 2>&1 || useradd -r -m dmpg; RUNAS=(sudo -u dmpg); mkdir -p "$BASE"; chown dmpg "$BASE"; fi
start() { # name port user pass extra_conf
  local d="$BASE/$1"
  if [ ! -d "$d" ]; then
    echo "$4" > "$BASE/.pw-$1"; [ ${#RUNAS[@]} -gt 0 ] && chown dmpg "$BASE/.pw-$1"
    "${RUNAS[@]}" "$PGBIN/initdb" -D "$d" -U "$3" --pwfile="$BASE/.pw-$1" --auth=scram-sha-256 -E UTF8 --locale=C.UTF-8 >/dev/null
    printf "%s\n" "$5" >> "$d/postgresql.conf"
  fi
  "${RUNAS[@]}" "$PGBIN/pg_ctl" -D "$d" -o "-p $2 -k /tmp" -l "$BASE/$1.log" status >/dev/null 2>&1 || \
  "${RUNAS[@]}" "$PGBIN/pg_ctl" -D "$d" -o "-p $2 -k /tmp -c listen_addresses=127.0.0.1" -l "$BASE/$1.log" start >/dev/null
}
start platform 54321 dm dm ""
start labs 54322 labadmin labadmin "max_connections = 200
temp_file_limit = 64MB
statement_timeout = 8000
log_min_duration_statement = 2000"
sleep 1
PGPASSWORD=dm "$PGBIN/psql" -h 127.0.0.1 -p 54321 -U dm -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='dm'" | grep -q 1 || \
PGPASSWORD=dm "$PGBIN/psql" -h 127.0.0.1 -p 54321 -U dm -d postgres -c "CREATE DATABASE dm" >/dev/null
PGPASSWORD=dm "$PGBIN/psql" -h 127.0.0.1 -p 54321 -U dm -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='dm_test'" | grep -q 1 || \
PGPASSWORD=dm "$PGBIN/psql" -h 127.0.0.1 -p 54321 -U dm -d postgres -c "CREATE DATABASE dm_test" >/dev/null
echo "platform: postgresql://dm:dm@127.0.0.1:54321/dm"
echo "labs:     postgresql://labadmin:labadmin@127.0.0.1:54322/postgres"
