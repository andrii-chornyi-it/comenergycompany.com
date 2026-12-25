#!/bin/bash
set -Eeuo pipefail
umask 022
cd "$(dirname "$0")"
base=/srv/comenergy
host=comenergycompany.com
lib=/usr/local/lib/comenergy-credits
cache=/var/lib/comenergy-credits
sync=/usr/local/bin/comenergy-sync
cfg=$(readlink -f "/etc/nginx/sites-enabled/$host")
[[ $EUID = 0 && -L $base/current && -f $sync && -f $cfg ]]
systemctl is-active --quiet comenergy.timer
backup=$(mktemp -d /root/cec-credits.XXXXXXXX)
echo "Backup $backup"
install -d -m755 "$lib" "$cache"
install -m640 -g cecdeploy /etc/stock-photos/registry.json "$lib/licenses.json"
install -m644 landing.py credits.py apply.py "$lib/"
work=$(mktemp -d /var/tmp/cec.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
chmod 711 "$work"
install -d -m700 -o cecdeploy "$work/job"
install -d -m700 -o cecdeploy "$work/job/input"
python3 - "$work/job/input" "$lib" <<'PY'
import os,sys,shutil,pwd
from pathlib import Path
sys.path.insert(0,sys.argv[2])
from landing import labels
found={}
for base in ('/srv','/root','/opt','/var/backups','/var/lib/comenergy'):
    for path,dirs,files in os.walk(base):
        dirs[:]=[d for d in dirs if not d.startswith('.') and d not in ('node_modules','releases','mirror.git','current','previous','web','public') and path.count('/')<7]
        if 'main-photo.jpg' not in files or 'comenergy' not in path.lower():continue
        count=sum(name+'.jpg' in files for name in labels)
        if count>=6:found[path]=count
if len(found)>1:sys.exit('Multiple folders found. Check private master folder before publishing.')
if not found:sys.exit('No matching private master folder. Com Energy unchanged.')
src=Path(max(found,key=found.get))
print('Master directory',src)
for name in labels:
    f=src/(name+'.jpg')
    if f.is_symlink() or not f.is_file() or f.stat().st_size>60*1024**2:continue
    dest=Path(sys.argv[1])/f.name
    shutil.copyfile(f,dest)
    os.chmod(dest,0o400)
    os.chown(dest,pwd.getpwnam('cecdeploy').pw_uid,-1)
PY
runuser -u cecdeploy -- /usr/bin/python3 -E -s "$lib/landing.py" prepare "$work/job/input" "$work/job/assets"
version=$(basename "$work" | cut -d. -f2)
dest="$cache/$version"
mkdir "$dest"
test -z "$(find "$work/job" -type l -print -quit)"
install -m600 "$work/job/inventory.json" "$backup/inventory.json"
install -m644 "$work/job/assets/"*.webp "$work/job/assets/manifest.json" "$dest/"
echo "$version" > "$dest/version"
cp -p "$cfg" "$backup/nginx"
cp -p "$sync" "$backup/sync"
oldAssets=$(readlink "$cache/current" || true)
old=$(readlink "$base/current")
echo "$old" >"$backup/old"
rollback(){
 trap - ERR HUP INT TERM
 set +e
 cp -p "$backup/sync" "$sync"
 cp -p "$backup/nginx" "$cfg"
 nginx -t && systemctl reload nginx
 if [[ -n "$oldAssets" ]]; then ln -sfn "$oldAssets" "$cache/current"; else unlink "$cache/current"; fi
 runuser -u cecdeploy -- ln -sfn "$old" "$base/current"
 systemctl start comenergy.timer
 echo "Com Energy sync restored"
 exit 1
}
trap rollback ERR HUP INT TERM
systemctl stop comenergy.timer
if systemctl is-active --quiet comenergy.service; then systemctl start comenergy.service; fi
old=$(readlink "$base/current")
python3 - "$cfg" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
anchor='root /var/www/comenergycompany.com;'
if 'location ^~ /img/credited/' not in s and 'noimageindex' in Path('/srv/comenergy/current/index.html').read_text():
    if s.count(anchor)!=1:sys.exit('Check Com Energy root')
    p.write_text(s.replace(anchor,anchor+'\n    location ^~ /img/credited/ { add_header X-Robots-Tag "noindex" always; try_files $uri =404; }'))
PY
nginx -t
systemctl reload nginx
ln -sfn "$dest" "$cache/current"
install -m755 sync-credits.sh "$sync"
systemctl start comenergy.service
grep -q 'ImageObject' "$base/current/index.html"
curl --noproxy '*' -fsS --resolve "$host:443:127.0.0.1" "https://$host/" >"$backup/home"
grep -q 'Image credits' "$backup/home"
systemctl start comenergy.timer
trap - ERR HUP INT TERM
echo 'COM ENERGY CREDITS OK'
