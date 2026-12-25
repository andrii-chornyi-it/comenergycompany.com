#!/bin/bash
set -euo pipefail
umask 022
cd /srv/comenergy
repo=https://github.com/andrii-chornyi-it/comenergycompany.com.git
export GIT_TERMINAL_PROMPT=0
test -d mirror.git || git init --bare -q mirror.git
git --git-dir=mirror.git fetch -q --depth=1 --no-tags "$repo" refs/heads/site-live
revision=$(git --git-dir=mirror.git rev-parse --verify 'FETCH_HEAD^{commit}')
assets=/var/lib/comenergy-credits/current
version=$(cat "$assets/version")
[[ "$version" =~ ^[a-zA-Z0-9]{8}$ ]]
target="releases/$revision-$version"
if [ "$(readlink current || true)" = "$target" ]; then exit 0; fi
mkdir -p releases
if [ ! -d "$target" ]; then
    stage=$(mktemp -d releases/.incoming.XXXXXXXX)
    trap 'rm -rf -- "$stage"' EXIT
    git --git-dir=mirror.git ls-tree -r "$revision" | awk '$1 != "100644" {exit 1}'
    git --git-dir=mirror.git archive "$revision" | tar -xf - -C "$stage" --no-same-owner
    test -s "$stage/index.html" && test -s "$stage/styles.css" || exit 1
    test -s "$stage/script-min.js"
    /usr/bin/python3 -I /usr/local/lib/comenergy-credits/apply.py apply "$stage" "$assets"
    chmod 755 "$stage"
    mv -T "$stage" "$target"
    trap - EXIT
fi
if [ -L current ]; then
    ln -sfn "$(readlink current)" previous.tmp
    mv -Tf previous.tmp previous
fi
ln -sfn "$target" current.tmp
mv -Tf current.tmp current
echo "Published $revision"
for dir in releases/*; do
    [[ "$dir" =~ ^releases/[a-f0-9]{40}(-[a-zA-Z0-9]{8})?$ ]] || continue
    [ "$dir" = "$target" ] || [ "$dir" = "$(readlink previous || true)" ] || rm -rf -- "$dir"
done
