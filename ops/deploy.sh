#!/usr/bin/env bash
# Put a release on the VM, and go back to the one before it if anything fails
# (docs/specs/launch.md 3). Run on the VM, in the clone of the repository:
#
#   ops/deploy.sh v0.2.0                 deploy a tag whose images CI has pushed
#   ops/deploy.sh v0.1.0 --no-migrate    go back by hand to an older release: its image does not
#                                        know newer migrations, and does not need to, because
#                                        migrations only add
#
# Needs .env with SITE_ADDRESS, SITE_NOINDEX and COMPOSE_PROFILES=prod. Avoid 03:00 to 05:30 UTC,
# when the nightly jobs run: the workers are restarted. Run it inside tmux, so that a lost
# connection does not stop it halfway.
#
# The running release is kept in .release. Exit 0: the new one runs. Exit 1: it does not, and the
# last lines say what runs instead.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml:docker-compose.prod.yml}"
WAIT_SECONDS="${WAIT_SECONDS:-180}"   # for the containers to become healthy
CHECK_SECONDS="${CHECK_SECONDS:-90}"  # for the site to answer; the first time includes certificates
KEEP_DUMPS=3

say() { echo "==> $*"; }

# No `set -e`: Bash ignores it inside a function called from `if`. Every step ends in `|| return 1`.

checkout() { git checkout --quiet --detach "refs/tags/$1"; }

# Everything that changes the running site. $RELEASE says which images.
start() {
  docker compose up -d --wait --wait-timeout "$WAIT_SECONDS" || return 1
  # Caddy reads the Caddyfile only when it starts, and Compose does not see that the file changed.
  # Always, because it takes a second and a rule for when to skip it can be wrong.
  docker compose restart caddy
}

# The status of a page as a visitor gets it: through Caddy, certificate included. --resolve asks
# this machine, so it does not depend on DNS.
status_of() {
  curl --silent --output /dev/null --max-time 10 --write-out '%{http_code}' \
    --resolve "$host:443:127.0.0.1" "https://$host$1"
}

check_site() {
  local host deadline expected path got
  host="$(docker compose exec -T caddy printenv SITE_ADDRESS)" || return 1
  host="${host%%,*}"
  deadline=$((SECONDS + CHECK_SECONDS))
  docker compose exec -T api python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)" \
    || { say "The API is not ready"; return 1; }
  while read -r expected path; do
    until got="$(status_of "$path")"; [ "$got" = "$expected" ]; do
      if [ "$SECONDS" -ge "$deadline" ]; then
        say "https://$host$path answers $got instead of $expected"
        return 1
      fi
      sleep 2
    done
  done <<'PATHS'
200 /health
200 /
200 /companies/NVDA
200 /v1/companies
404 /v1/admin/jobs
PATHS
}

# A dump of the database as it is before the migration, for a release that has to go back across a
# migration that did more than add.
dump_database() {
  local file="backups/pre-$1.dump"
  mkdir -p backups && chmod 700 backups || return 1
  if [ -z "$(docker compose ps -q --status running postgres)" ]; then
    docker compose up -d --wait postgres || return 1
  fi
  # shellcheck disable=SC2016  # the variables are the container's
  docker compose exec -T postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' \
    > "$file.partial" || { rm -f "$file.partial"; return 1; }
  mv "$file.partial" "$file" || return 1
  # Newest first; names come from tags, so they have no spaces.
  # shellcheck disable=SC2012
  ls -t backups/pre-*.dump | tail -n "+$((KEEP_DUMPS + 1))" | while read -r old; do rm -f "$old"; done
}

release() {
  say "Getting the files and images of $1"
  checkout "$1" || return 1
  docker compose pull --quiet || return 1
  if [ "$migrate" = yes ]; then
    say "Dumping the database, then migrating"
    dump_database "$1" || return 1
    docker compose run --rm --no-deps -T api alembic upgrade head || return 1
  fi
  say "Starting $1"
  start || return 1
  say "Checking the site"
  check_site
}

main() {
  local tag="${1:-}" previous=""
  migrate=yes
  if [ "${2:-}" = --no-migrate ]; then migrate=no; elif [ $# -gt 1 ]; then tag=""; fi
  if ! [[ "$tag" =~ ^v[0-9][0-9A-Za-z.-]*$ ]]; then
    echo "usage: ops/deploy.sh <tag> [--no-migrate], for example ops/deploy.sh v0.2.0" >&2
    return 1
  fi
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    say "Files here were changed by hand; a release would mix with them. Nothing was done:"
    git status --short --untracked-files=no
    return 1
  fi
  git fetch --quiet --tags origin || return 1
  if ! git rev-parse --quiet --verify "refs/tags/$tag" > /dev/null; then
    say "There is no tag $tag. Nothing was done"
    return 1
  fi
  if [ -f .release ]; then previous="$(cat .release)"; fi

  export RELEASE="$tag"
  if release "$tag"; then
    echo "$tag" > .release
    say "$tag is live (before: ${previous:-nothing})"
    return 0
  fi

  if [ -z "$previous" ]; then
    say "$tag FAILED, and there is no earlier release to go back to"
    return 1
  fi
  say "$tag FAILED. Going back to $previous"
  export RELEASE="$previous"
  if checkout "$previous" && start && check_site; then
    say "$previous is live again. The database keeps any migration of $tag"
  else
    say "GOING BACK FAILED TOO. The site may be down; look at: docker compose ps, docker compose logs"
  fi
  return 1
}

# Bash reads a script while it runs it, and `checkout` replaces this very file. By this line all of
# it has been read, and `exit` keeps Bash from looking for more.
main "$@"
exit
