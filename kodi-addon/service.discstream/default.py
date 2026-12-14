"""RunScript(service.discstream[,play|eject|info]) - for keymaps, favourites and the add-on list."""
import os
import sys

import xbmcgui

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "lib"))
import dsclient as ds  # noqa: E402

action = sys.argv[1] if len(sys.argv) > 1 else ""
if action == "play":
    ds.play_current()
elif action == "eject":
    ds.eject()
elif action == "info":
    ds.info()
else:
    i = xbmcgui.Dialog().select("discstream", [ds.tr(30100) + " / " + ds.tr(30101), ds.tr(30108), "Status"])
    if i == 0:
        ds.play_current()
    elif i == 1:
        ds.eject()
    elif i == 2:
        ds.info()
