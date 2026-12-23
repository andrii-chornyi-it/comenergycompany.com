#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
base=/srv/comenergy
web=/var/www/comenergycompany.com
test "$(id -u)" = 0
test -f "$web/index.html"
if [ ! -L "$web" ]; then
    grep -qi 'website under construction' "$web/index.html"
    test "$(find "$web" -mindepth 1 -maxdepth 1 | wc -l)" = 1
    test ! -e "$web.placeholder"
else
    test "$(readlink "$web")" = "$base/current"
fi
if ! id -u cecdeploy >/dev/null 2>&1; then
    useradd --system --user-group --home-dir "$base" --shell /usr/sbin/nologin cecdeploy
fi
test "$(id -u cecdeploy)" != 0
install -d -o cecdeploy -g cecdeploy -m 755 "$base"
install -m 755 sync.sh /usr/local/bin/comenergy-sync
cat > /etc/systemd/system/comenergy.service <<'UNIT'
[Unit]
Description=Fetch prebuilt Com Energy landing page
Wants=network-online.target
After=network-online.target
[Service]
Type=oneshot
User=cecdeploy
Group=cecdeploy
ExecStart=/usr/local/bin/comenergy-sync
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
NoNewPrivileges=true
ReadWritePaths=/srv/comenergy
TimeoutStartSec=180
UNIT
cat > /etc/systemd/system/comenergy.timer <<'UNIT'
[Unit]
Description=Check Com Energy releases every five minutes
[Timer]
OnBootSec=90
OnUnitInactiveSec=5min
Unit=comenergy.service
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl start comenergy.service
test -s "$base/current/index.html"
nginx -t
if [ ! -L "$web" ]; then
    mv -T "$web" "$web.placeholder"
    ln -s "$base/current" "$web" || { mv -T "$web.placeholder" "$web"; exit 1; }
    if ! curl -fsS --max-time 10 --resolve comenergycompany.com:443:127.0.0.1 https://comenergycompany.com/ | cmp - "$base/current/index.html"; then
        unlink "$web"
        mv -T "$web.placeholder" "$web"
        echo "Origin check failed. Restored placeholder."
        exit 1
    fi
fi
systemctl enable --now comenergy.timer
echo "Com Energy is live on the origin."
