#!/bin/bash
set -Eeuo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
base=/var/www/botuth
repo=/var/lib/botuth-deploy/repo.git
cd "$base"
exec 9>state/lock
flock -n 9 || exit 0

git_main() { runuser -u botuth-deploy -- env GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=10" git -C "$repo" "$@"; }
fetch() { timeout 50 runuser -u botuth-deploy -- env GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=10" git -C "$repo" fetch -q --depth=2 --no-tags origin +refs/heads/main:refs/heads/main; }
put() { printf '%s\n' "$2" > "state/$1.tmp"; mv -Tf "state/$1.tmp" "state/$1"; }
link_release() { ln -sfn "releases/$1" .next; mv -Tf .next backend; }
restart() { systemctl reset-failed botuth.service || true; systemctl restart botuth.service; }
healthy() {
    curl -fsS --max-time 8 http://127.0.0.1:3102/api/health |
        python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(not (d.get("status")=="healthy" and d.get("is_postgres") is True))' &&
    curl -fsS --max-time 5 http://127.0.0.1:3102/api/v1/auth/me | grep -Eq '"authenticated": *false' &&
    curl -fsS --max-time 8 --resolve api.botuth.xyz:443:127.0.0.1 https://api.botuth.xyz/api/health | grep -Eq '"status": *"healthy"'
}
ready() {
    for _ in {1..25}; do
        if healthy 2>/dev/null; then return 0; fi
        sleep 2
    done
    return 1
}
recover() {
    [[ -f state/pending ]] || return 0
    read -r old bad < state/pending
    echo "Recovering $old after interrupted/failed release $bad"
    put failed "$bad"
    if [[ "$old" == none ]]; then
        systemctl stop botuth.service
        rm -f backend
    else
        link_release "$old"
        restart
        ready || return 1
    fi
    rm -f state/pending
}
recover
current=$(basename "$(readlink backend || echo none)")
if [[ ${1:-} == rollback ]]; then
    target=${2:?specify release}
    [[ $target =~ ^[0-9]+-[0-9a-f]{40}$ && -f state/good-"$target" && -d releases/"$target" ]]
    put pending "$current ${target#*-}"
    link_release "$target"
    restart
    if ! ready; then recover; exit 1; fi
    put failed "${current#*-}"
    touch state/paused
    rm -f state/pending
    exit 0
fi
[[ ! -e state/paused ]] || exit 0
fetch
sha=$(git_main rev-parse refs/heads/main)
[[ $sha =~ ^[0-9a-f]{40}$ ]]
[[ $sha != "$(cat state/failed 2>/dev/null || :)" ]] || exit 0
tree=$(git_main rev-parse "$sha:backend")
if [[ $current != none && "$tree" == "$(cat "state/good-$current" 2>/dev/null || :)" ]]; then exit 0; fi
name="$(date -u +%Y%m%d%H%M%S)-$sha"
dir="$base/releases/$name"
step=archive
mark=1
finish() {
    code=$?
    trap - EXIT
    if (( code )); then
        echo "Release $sha failed at $step (exit $code)" >&2
        if (( mark )); then put failed "$sha"; fi
        recover
    fi
    if [[ ! -f state/good-$name && ! -f state/pending ]]; then rm -rf -- "$dir"; fi
    exit "$code"
}
trap finish EXIT
trap 'exit 143' TERM INT
echo "Preparing $name"
install -d -m 700 -o botuth-build "$dir"
build() { runuser -u botuth-build -- env -i HOME=/var/lib/botuth-build PATH=/opt/botuth:/usr/bin:/bin UV_LINK_MODE=copy BOTUTH_SCHEDULER=0 "$@"; }
git_main archive "$sha" backend | build tar --no-same-owner -xf - -C "$dir"
step=dependencies
(
    cd "$dir"
    build uv --no-config venv --python /opt/botuth/python311 .venv
    build uv --no-config pip install --only-binary :all: --python .venv/bin/python -r backend/requirements.lock -r backend/requirements.txt --strict
)
step=smoke
(
    cd "$dir"
    build .venv/bin/python -m compileall -q backend
    build .venv/bin/python -c 'from backend.app.main import app,is_postgres
from fastapi.testclient import TestClient
assert not is_postgres
c=TestClient(app)
assert c.get("/api/health").json()["status"]=="healthy"
assert c.get("/api/v1/auth/me").json()["authenticated"] is False'
)
build rm -f "$dir/backend/data/uth_portal.db"
chown -hR root:botuth "$dir"
chmod -R u=rwX,g=rX,o= "$dir"
mark=0
step=preflight
if [[ $current != none ]]; then healthy; fi
fetch
if [[ $(git_main rev-parse refs/heads/main) != "$sha" ]]; then echo "Superseded $sha"; exit 0; fi
step=restart
put pending "$current $sha"
link_release "$name"
restart
step=health
ready
step=observation
pid=$(systemctl show botuth.service -p MainPID --value)
for _ in {1..6}; do
    sleep 5
    healthy
    [[ $(systemctl show botuth.service -p MainPID --value) == "$pid" ]]
done
put "good-$name" "$tree"
rm -f state/pending state/failed
echo "Active $name"
count=1
for path in $(ls -1r state/good-*); do
    release=${path#state/good-}
    [[ $release =~ ^[0-9]+-[0-9a-f]{40}$ && $release != "$name" ]] || continue
    if (( ++count > 5 )); then rm -rf -- "releases/$release"; rm -f "$path"; fi
done
