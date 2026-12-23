#!/usr/bin/env bash
# Install MarketLens on this computer, or update it (docs/specs/launch.md 2). For macOS and Linux:
#
#   curl -fsSL https://github.com/savya14/marketlens/releases/latest/download/install.sh | bash
#
# It needs Docker and nothing else. It makes one folder, ~/marketlens, and Docker's own volumes. Run it
# again after a failure and it does what is missing; run it after a new release and it updates. The
# data in the database is never replaced.
#
# Optional settings, for example `... | MARKETLENS_PORT=9000 bash`:
#   MARKETLENS_PORT       the port of the site on this computer (8080)
#   MARKETLENS_SEC_EMAIL  the contact address for the SEC, instead of the question; "" for none
#   MARKETLENS_DIR        the folder (~/marketlens)
#   MARKETLENS_RELEASE    a release's tag (the latest)
#   MARKETLENS_FILES      a URL with the files of the release, for tests
#
# Everything is in functions and the last line starts it, so half a download does nothing. It must run
# in Bash 3.2, the one of macOS. Mind that Bash ignores `set -e` inside $(...) and left of || and &&:
# what can fail there says so itself.
set -euo pipefail

REPOSITORY="https://github.com/savya14/marketlens"
MEMORY_BYTES=2000000000 # measured: about 0.9 GiB with the workers, just started
DISK_KILOBYTES=7000000  # measured: 5.6 GB, of which the image of Postgres takes 4.2
# The name of the project in docker-compose.prod.yml, and the volume of its database.
PROJECT="marketlens-app"
DATA_VOLUME="${PROJECT}_pgdata"
COMPOSE_FILES="docker-compose.yml:docker-compose.prod.yml"

step="starting"
stopped=""

say() { printf '%s\n' "$*"; }

stop() {
  stopped=yes
  printf 'Stopped: %s\n' "$*" >&2
  exit 1
}

on_exit() {
  local status=$?
  if [ "$status" -ne 0 ] && [ -z "$stopped" ]; then
    printf '\nIt failed while %s; the reason is above. It is safe to run the same command again.\n' "$step" >&2
  fi
}

# One setting of the .env in the current folder.
setting() { sed -n "s/^$1=//p" .env | tail -n 1; }
has_setting() { [ -f .env ] && grep -q "^$1=" .env; }

# Replace or add one setting. Only this user may read the file, and it is never half written.
save_setting() {
  (
    umask 077
    { if [ -f .env ]; then grep -v "^$1=" .env || true; fi; printf '%s=%s\n' "$1" "$2"; } > .env.new
    mv .env.new .env
  )
}

password() {
  local made
  # A fixed amount of random bytes, about 240 of them usable. Reading until there are enough would
  # never end where the signal for a closed pipe is ignored.
  made="$(head -c 1000 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c 1-40)"
  [ "${#made}" -eq 40 ] || stop "this computer gave no random numbers for a password."
  printf '%s' "$made"
}

# GitHub's download server has several addresses, and a network may not reach all of them. curl gives
# the first one half of this limit, then tries the next; without a limit it waited 30 seconds.
CONNECT_SECONDS=10

fetch() {
  curl --fail --silent --show-error --location --connect-timeout "$CONNECT_SECONDS" --retry 3 \
    --output "$2" "$files/$1"
}

checksum_is_right() {
  if command -v sha256sum > /dev/null; then sha256sum -c "$1"; else shasum -a 256 -c "$1"; fi > /dev/null 2>&1
}

port_is_busy() { (exec 3<> "/dev/tcp/127.0.0.1/$1") 2> /dev/null; }

# Errors only: the notices of TimescaleDB would look like something to act on.
sql() {
  docker compose exec -T -e PGOPTIONS=--client-min-messages=error postgres \
    psql -X -q -At -v ON_ERROR_STOP=1 -U marketlens -d "$1" -c "$2"
}

check_computer() {
  step="checking this computer"
  case "$(uname -s)" in
    Darwin | Linux) ;;
    *) stop "this works on macOS and Linux only." ;;
  esac
  command -v curl > /dev/null || stop "curl is missing. Install it and run this again."
  command -v docker > /dev/null || stop "Docker is missing. Install it from https://docs.docker.com/get-docker/ and run this again."
  local memory
  memory="$(docker info --format '{{.MemTotal}}' 2> /dev/null)" ||
    stop "Docker does not answer. Start it and run this again. On Linux, your user must be allowed to use it."
  docker compose version > /dev/null 2>&1 || stop "Docker Compose is missing. Update Docker and run this again."
  [ "$memory" -ge "$MEMORY_BYTES" ] ||
    stop "Docker may use $((memory / 1000000)) MB of memory; MarketLens needs $((MEMORY_BYTES / 1000000)) MB. On a Mac: Docker Desktop, Settings, Resources."
}

check_disk() {
  local free
  free="$(df -Pk "$1" | awk 'NR == 2 { print $4 }')"
  [ "$free" -ge "$DISK_KILOBYTES" ] ||
    stop "there are $((free / 1000000)) GB free on the disk; the first install needs $((DISK_KILOBYTES / 1000000)) GB."
}

choose_release() {
  step="looking for the latest release"
  release="${MARKETLENS_RELEASE:-}"
  if [ -z "$release" ]; then
    # GitHub answers with the address of the latest release, which ends with its tag.
    release="$(curl --fail --silent --show-error --location --head --connect-timeout "$CONNECT_SECONDS" \
      --output /dev/null --write-out '%{url_effective}' "$REPOSITORY/releases/latest")"
    release="${release##*/}"
  fi
  [[ "$release" =~ ^v[0-9][0-9A-Za-z.-]*$ ]] || stop "there is no release to install at $REPOSITORY/releases yet."
  files="${MARKETLENS_FILES:-$REPOSITORY/releases/download/$release}"
}

# The folder is ours if it is new, empty, or has our .env, which is therefore made first.
open_folder() {
  step="preparing the folder $folder"
  if [ -e "$folder" ] && [ ! -d "$folder" ]; then stop "$folder is a file. Choose a folder with MARKETLENS_DIR."; fi
  if [ -d "$folder" ] && [ -n "$(ls -A "$folder")" ] &&
    ! grep -qs "^COMPOSE_FILE=$COMPOSE_FILES\$" "$folder/.env"; then
    stop "$folder has other files in it. Nothing was changed. Choose another folder with MARKETLENS_DIR."
  fi
  if [ ! -f "$folder/.env" ]; then
    if docker volume inspect "$DATA_VOLUME" > /dev/null 2>&1; then
      stop "Docker still has the database of an earlier install, but its password was in $folder/.env, which is gone. To delete that database and start again: docker compose -p $PROJECT down -v"
    fi
    mkdir -p "$folder"
    check_disk "$folder"
  fi
  cd "$folder"
  if [ ! -f .env ]; then
    save_setting COMPOSE_FILE "$COMPOSE_FILES"
    save_setting POSTGRES_USER marketlens
    save_setting POSTGRES_DB marketlens
  fi
  local name made
  for name in POSTGRES_PASSWORD REDIS_PASSWORD; do
    if has_setting "$name"; then continue; fi
    made="$(password)"
    save_setting "$name" "$made"
  done
}

choose_port() {
  local port="$wanted_port"
  if [ -z "$port" ] && has_setting MARKETLENS_PORT; then port="$(setting MARKETLENS_PORT)"; fi
  port="${port:-8080}"
  [[ "$port" =~ ^[0-9]{1,5}$ ]] || stop "MARKETLENS_PORT must be a number."
  # A port that our own running app uses is busy as well, and right.
  local ours=""
  if [ -f docker-compose.prod.yml ] && has_setting RELEASE && [ "$port" = "$(setting MARKETLENS_PORT)" ]; then
    ours="$(docker compose ps --quiet --status running caddy 2> /dev/null || true)"
  fi
  if [ -z "$ours" ] && port_is_busy "$port"; then
    stop "port $port is used by another program. Choose another one: run this again with MARKETLENS_PORT=9000 in front of bash."
  fi
  save_setting MARKETLENS_PORT "$port"
}

is_address() { [[ "$1" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$ ]]; }

choose_address() {
  local address=""
  if [ -n "${MARKETLENS_SEC_EMAIL+given}" ]; then
    address="$MARKETLENS_SEC_EMAIL"
    [ -z "$address" ] || is_address "$address" || stop "MARKETLENS_SEC_EMAIL is not an e-mail address."
  elif has_setting SEC_USER_AGENT; then
    return 0
  elif { exec 3<> /dev/tty; } 2> /dev/null; then
    # From the terminal, not from the input: that is this script when it comes through a pipe.
    {
      echo
      echo "To fetch new filings, MarketLens asks the SEC, which wants a contact e-mail address in every"
      echo "request. Yours stays on this computer and goes to the SEC only. Without one the app works,"
      echo "but shows only the data it comes with."
    } >&3
    while true; do
      printf 'E-mail address, or Enter for none: ' >&3
      IFS= read -r address <&3 || address=""
      if [ -z "$address" ] || is_address "$address"; then break; fi
      echo "That is not an e-mail address." >&3
    done
    exec 3>&-
  fi
  if [ -n "$address" ]; then
    save_setting SEC_USER_AGENT "MarketLens $address"
    save_setting COMPOSE_PROFILES updates
  else
    save_setting SEC_USER_AGENT ""
    save_setting COMPOSE_PROFILES ""
  fi
}

# All of them, or none: a failed download leaves an installed release as it is.
fetch_compose_files() {
  step="downloading the files of $release"
  say "Downloading the files of $release"
  rm -rf .incoming
  mkdir -p .incoming ops/caddy
  fetch docker-compose.yml .incoming/docker-compose.yml
  fetch docker-compose.prod.yml .incoming/docker-compose.prod.yml
  fetch Caddyfile .incoming/Caddyfile
  RELEASE="$release" docker compose --env-file .env -f .incoming/docker-compose.yml \
    -f .incoming/docker-compose.prod.yml config --quiet ||
    stop "this version of Docker Compose cannot read the files of $release. Update Docker and run this again."
  # Compose does not see a change inside a mounted file, so a running Caddy would keep the old one.
  if has_setting RELEASE && ! cmp -s .incoming/Caddyfile ops/caddy/Caddyfile; then
    docker compose rm --stop --force caddy
  fi
  mv .incoming/docker-compose.yml .incoming/docker-compose.prod.yml .
  mv .incoming/Caddyfile ops/caddy/Caddyfile
  rmdir .incoming
  save_setting RELEASE "$release"
}

# Prints yes or no. Only a database that is not there, or has none of our tables, may be replaced; and
# one that could not be asked must not count as either, so then this fails.
has_data() {
  local there table
  there="$(sql postgres "select count(*) from pg_database where datname = 'marketlens'")" || return 1
  if [ "$there" = 0 ]; then echo no; return 0; fi
  table="$(sql marketlens "select to_regclass('public.alembic_version') is not null")" || return 1
  case "$table" in
    t) echo yes ;;
    f) echo no ;;
    *) return 1 ;;
  esac
}

restore_database() {
  local dump=marketlens-db.dump
  if [ ! -f "$dump" ] || [ ! -f "$dump.sha256" ] || ! checksum_is_right "$dump.sha256"; then
    step="downloading the database file"
    say "Downloading the database file (about 53 MB)"
    fetch "$dump.sha256" "$dump.sha256"
    fetch "$dump" "$dump"
    if ! checksum_is_right "$dump.sha256"; then
      rm -f "$dump" "$dump.sha256"
      stop "the database file is damaged or incomplete. It was deleted; run this again."
    fi
  fi
  # Under another name first: a restore that is stopped halfway leaves nothing that looks finished.
  step="restoring the database"
  say "Restoring the database"
  sql postgres "drop database if exists incoming with (force)"
  sql postgres "create database incoming"
  # TimescaleDB's own procedure: its catalog may only be filled between these two calls.
  sql incoming "create extension if not exists timescaledb"
  sql incoming "select timescaledb_pre_restore()" > /dev/null
  docker compose exec -T postgres pg_restore --no-owner --exit-on-error -U marketlens -d incoming < "$dump"
  sql incoming "select timescaledb_post_restore()" > /dev/null
  sql postgres "drop database if exists marketlens with (force)"
  sql postgres "alter database incoming rename to marketlens"
  rm -f "$dump" "$dump.sha256"
}

start_app() {
  step="starting the database"
  say "Starting MarketLens $release. The first time, this downloads about 1.2 GB."
  docker compose up --detach --wait postgres redis
  step="looking at the database"
  local data
  data="$(has_data)"
  if [ "$data" = no ]; then restore_database; fi
  step="updating the tables of the database"
  docker compose run --rm -T api alembic upgrade head
  step="starting the app"
  # After an address was taken away: Compose would leave the workers running.
  if [ -z "$(setting COMPOSE_PROFILES)" ] &&
    [ -n "$(docker compose --profile updates ps --all --quiet worker-io worker-cpu)" ]; then
    docker compose --profile updates rm --stop --force worker-io worker-cpu
  fi
  docker compose up --detach --wait --wait-timeout 180
  curl --fail --silent --show-error --max-time 20 --output /dev/null "http://127.0.0.1:$(setting MARKETLENS_PORT)/"
}

main() {
  trap on_exit EXIT
  # Compose prefers a variable of the shell to the same one in .env.
  wanted_port="${MARKETLENS_PORT:-}"
  unset MARKETLENS_PORT COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PROJECT_NAME COMPOSE_ENV_FILES RELEASE SEC_USER_AGENT
  unset POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB REDIS_PASSWORD ADMIN_TOKEN
  folder="${MARKETLENS_DIR:-$HOME/marketlens}"

  check_computer
  choose_release
  open_folder
  choose_port
  choose_address
  fetch_compose_files
  start_app

  say ""
  say "MarketLens $release is running: http://localhost:$(setting MARKETLENS_PORT)"
  say ""
  say "It starts only when you start it. In the folder $folder:"
  say "  stop it     docker compose stop"
  say "  start it    docker compose up -d --wait"
  say "  delete it   docker compose down -v    (with its data; then delete the folder)"
  say "Update it with the command that installed it."
}

main "$@" < /dev/null
