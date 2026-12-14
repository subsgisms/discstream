"""discstream add-on: talking to the server and starting playback."""
import json
import time
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon("service.discstream")


def tr(i):
    return ADDON.getLocalizedString(i)


def log(msg):
    xbmc.log("[discstream] %s" % msg, xbmc.LOGINFO)


def server():
    return (ADDON.getSetting("server") or "").rstrip("/")


def api(path, data=None, timeout=4):
    """GET (data None) or POST json to the server. None if unreachable."""
    url = server() + path
    try:
        if data is None:
            req = urllib.request.Request(url)
        else:
            req = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log("api %s: %s" % (path, e))
        return None


def rpc(method, **params):
    try:
        r = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
        return r.get("result")
    except Exception:  # noqa: BLE001
        return None


def video_player():
    for p in rpc("Player.GetActivePlayers") or []:
        if p.get("type") == "video":
            return p["playerid"]
    return None


def playing_file():
    try:
        p = xbmc.Player()
        return p.getPlayingFile() if p.isPlayingVideo() else ""
    except RuntimeError:
        return ""


def menus_enabled():
    return ADDON.getSettingBool("menus")


def choices(disc):
    """[(label, path)] offered for this disc."""
    out = []
    if disc["kind"] == "dvd":
        out.append((tr(30100), disc["menu_path"]))
    else:
        if menus_enabled():
            out.append((tr(30100), disc["menu_path"]))
        if disc.get("main_path"):
            out.append((tr(30101), disc["main_path"]))
        elif not out:
            out.append((tr(30100), disc["menu_path"]))    # no long playlist found: let Kodi decide
    return out


def heading(disc):
    size = disc.get("size_gb")
    kind = {"uhd": "UHD Blu-ray", "bd": "Blu-ray", "dvd": "DVD"}.get(disc.get("kind"), "Disc")
    return "%s: %s%s" % (kind, disc.get("title") or disc.get("id"), (" (%s GB)" % size) if size else "")


def ask(disc):
    """Returns the chosen path or None."""
    opts = choices(disc)
    labels = [o[0] for o in opts] + [tr(30102)]
    secs = ADDON.getSettingInt("ask_seconds")
    t0 = time.time()
    i = xbmcgui.Dialog().select(heading(disc), labels, autoclose=secs * 1000 if secs else 0, preselect=0)
    if i < 0 and secs and time.time() - t0 >= secs - 0.5:
        i = 0                                   # timed out: default choice
    if i < 0 or i >= len(opts):
        return None
    return opts[i][1]


def _stop_others():
    """Stop what plays and give the video decoder a moment to come free. On Android devices a
    disc menu otherwise fails right after a stopped video ("InstanceGuard locked")."""
    if xbmc.Player().isPlaying():
        xbmc.Player().stop()
        for _ in range(16):
            if not xbmc.Player().isPlaying():
                break
            xbmc.sleep(500)
        xbmc.sleep(2000)


def play(disc, path):
    """Play path; if it is the disc menu and Kodi gives up on it, play the main movie."""
    _stop_others()
    log("play %s" % path)
    xbmc.Player().play(path)
    limit = ADDON.getSettingInt("menu_fallback")
    if not path.endswith("index.bdmv") or not disc.get("main_path") or limit <= 0:
        return                                  # 0 = no fallback: leave the disc menu alone
    mon = xbmc.Monitor()
    seen = gone = 0
    for sec in range(limit):
        if mon.waitForAbort(1):
            return
        if disc["id"] in playing_file():
            seen += 1
            gone = 0
            if seen >= 8:
                return
        elif video_player() is None:
            gone += 1
            if gone >= 6 and (seen or sec > 20):
                break
        else:
            return                              # something else plays now (user's choice)
    if disc["id"] in playing_file():
        return
    st = api("/api/status") or {}
    if (st.get("disc") or {}).get("id") != disc["id"]:
        return                                  # disc was taken out
    log("disc menu failed -> main movie")
    xbmcgui.Dialog().notification("discstream", tr(30104), xbmcgui.NOTIFICATION_INFO, 5000)
    _stop_others()
    xbmc.Player().play(disc["main_path"])


def play_current():
    st = api("/api/status")
    if st is None:
        xbmcgui.Dialog().notification("discstream", tr(30105), xbmcgui.NOTIFICATION_ERROR, 5000)
        return
    disc = st.get("disc")
    if not disc:
        msg = st.get("error") or tr(30106)
        xbmcgui.Dialog().notification("discstream", msg, xbmcgui.NOTIFICATION_WARNING, 5000)
        return
    path = ask(disc)
    if path:
        play(disc, path)


def eject():
    r = api("/api/eject", {})
    if r is None:
        xbmcgui.Dialog().notification("discstream", tr(30105), xbmcgui.NOTIFICATION_ERROR, 5000)


def info():
    """One-line buffer info (map it to a key, see README)."""
    st = api("/api/status") or {}
    b = st.get("buffer")
    if not b:
        xbmcgui.Dialog().notification("discstream", st.get("error") or tr(30106), xbmcgui.NOTIFICATION_INFO, 3000)
        return
    video = ("%s Mbit/s" % b["video_mbit"]) if b.get("video_mbit") else "-"
    line = "Buffer %d MB | Video %s | Drive %s Mbit/s (%s)" % (b["ahead_mb"], video, b["disc_mbit"], b["speed"])
    xbmcgui.Dialog().notification("discstream", line, xbmcgui.NOTIFICATION_INFO, 4000)
