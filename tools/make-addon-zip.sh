#!/bin/sh
# Builds service.discstream-<version>.zip for "Install from zip file" in Kodi.
cd "$(dirname "$0")/../kodi-addon" || exit 1
v=$(sed -n 's/.*id="service.discstream"[^>]*version="\([^"]*\)".*/\1/p' service.discstream/addon.xml)
rm -f "../service.discstream-$v.zip"
zip -qr "../service.discstream-$v.zip" service.discstream -x '*/__pycache__/*'
echo "service.discstream-$v.zip"
