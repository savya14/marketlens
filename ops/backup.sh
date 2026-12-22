#!/usr/bin/env bash
# NOT IN USE. Written for a server, which there is not (docs/specs/launch.md 14). Kept until step 3 of
# W8b-1 turns the dump and the row counts into the database file of a release (launch.md 4).
#
# Dump the database and upload it to Azure Blob storage.
#
# Uploads daily/<time>.dump and daily/<time>.json, the number of rows of every table in that same
# dump, which `make restore-check` compares; on Sundays the same two under weekly/.
#
# Reads from .env, without quotes around the values:
#   BACKUP_SAS_URL     the container's URL with a SAS token that may only create. So this machine can
#                      neither delete nor overwrite old backups; a rule in Azure deletes them.
#   ALERT_WEBHOOK_URL  Discord webhook for failures and a full disk. Empty: they are only printed.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

DISK_LIMIT_PERCENT=80

setting() { sed -n "s/^$1=//p" .env | tail -n 1; }

# The messages are fixed texts without quotes or backslashes, so they need no JSON escaping. The
# URLs go to curl on stdin, because everybody on the machine can read a command line.
alert() {
  echo "ALERT: $1" >&2
  local webhook
  webhook="$(setting ALERT_WEBHOOK_URL)"
  [ -n "$webhook" ] || return 0
  curl --config - --silent --show-error --fail --output /dev/null --max-time 20 --retry 3 \
    --header 'Content-Type: application/json' --data "{\"content\": \"MarketLens: $1\"}" \
    <<< "url = \"$webhook\"" || echo "The alert could not be sent" >&2
}

upload() {
  local file="$1" name="$2"
  echo "Uploading $name"
  curl --config - --silent --show-error --fail --output /dev/null --max-time 1800 --retry 3 \
    --header 'x-ms-blob-type: BlockBlob' --header 'Content-Type: application/octet-stream' \
    --upload-file "$file" <<< "url = \"${sas_url%%\?*}/$name?${sas_url#*\?}\""
}

step="starting"
work=""
finish() {
  local status=$?
  if [ -n "$work" ]; then rm -rf "$work"; fi
  if [ "$status" -ne 0 ]; then alert "the backup FAILED while $step. See journalctl -u marketlens-backup"; fi
}
trap finish EXIT

used="$(df -P . | awk 'NR == 2 { print $5 + 0 }')"
if [ "$used" -ge "$DISK_LIMIT_PERCENT" ]; then alert "the disk of the VM is $used% full"; fi

step="reading BACKUP_SAS_URL and .release"
sas_url="$(setting BACKUP_SAS_URL)"
[[ "$sas_url" == https://*\?* ]] || exit 1
RELEASE="$(cat .release)"
export RELEASE
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml:docker-compose.prod.yml}"

step="dumping the database"
mkdir -p backups
work="$(mktemp -d backups/nightly.XXXXXX)"
# One transaction exports its snapshot, pg_dump reads that snapshot and the rows are counted in it:
# so the counts belong to the dump even while a worker is writing. The dump goes to stdout.
# shellcheck disable=SC2016  # the variables are the container's
docker compose exec -T postgres sh -c '
  psql -X -q -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f -' \
  > "$work/dump" <<'SQL'
begin transaction isolation level repeatable read read only;
select pg_export_snapshot() as snapshot \gset
\setenv SNAPSHOT :snapshot
\! pg_dump -Fc --snapshot="$SNAPSHOT" -U "$POSTGRES_USER" "$POSTGRES_DB"
\if :SHELL_ERROR
  select 'pg_dump failed'::integer;
\endif
\o /tmp/backup-counts.json
select json_object_agg(relname, (xpath('/row/n/text()',
    query_to_xml(format('select count(*) as n from public.%I', relname), false, true, '')
  ))[1]::text::bigint order by relname)
from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r';
\o
commit;
SQL
docker compose exec -T postgres cat /tmp/backup-counts.json > "$work/counts"

# Reads the table of contents, which is at the start, and nothing else: enough to refuse a file
# that is no dump. Whether it can be restored is what `make restore-check` is for.
step="checking the dump"
docker compose exec -T postgres pg_restore --list < "$work/dump" > /dev/null
[ -s "$work/counts" ]

step="uploading"
name="$(date -u +%Y-%m-%dT%H%M%SZ)"
folders=(daily)
if [ "$(date -u +%u)" = 7 ]; then folders+=(weekly); fi
for folder in "${folders[@]}"; do
  upload "$work/dump" "$folder/$name.dump"
  upload "$work/counts" "$folder/$name.json"
done
echo "Backup $name is stored: $(wc -c < "$work/dump" | tr -d ' ') bytes"
