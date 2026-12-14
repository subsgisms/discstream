#!/bin/sh
# discstream entrypoint: MakeMKV key, FUSE filesystem + API, Samba share
set -e
CFG=/config/.MakeMKV/settings.conf
mkdir -p /config/.MakeMKV "${DS_CACHE:-/cache}" "${DS_LIVE:-/live}" /var/log/samba
touch "$CFG"
if [ "${MAKEMKV_KEY:-}" = "BETA" ]; then
  echo "discstream: fetching the current MakeMKV beta key"
  /opt/makemkv/bin/makemkv-update-beta-key "$CFG" || echo "discstream: beta key update failed"
elif [ -n "${MAKEMKV_KEY:-}" ]; then
  grep -v '^app_Key' "$CFG" > "$CFG.tmp" || true
  echo "app_Key = \"$MAKEMKV_KEY\"" >> "$CFG.tmp"
  mv "$CFG.tmp" "$CFG"
else
  echo "discstream: MAKEMKV_KEY is not set - set it to your key or to BETA"
fi
python3 -u -m discstream &
sleep 2
sed -i "s/^\[live\]/[${DS_SHARE_NAME:-live}]/; s#^   path = .*#   path = ${DS_LIVE:-/live}#" /etc/samba/smb.conf
exec smbd --foreground --no-process-group --debug-stdout
