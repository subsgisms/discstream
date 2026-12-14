"""Background service: notices inserted discs and reports playback to the server."""
import os
import sys

import xbmc
import xbmcgui
import xbmcvfs

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "lib"))
import dsclient as ds  # noqa: E402

STABLE = "Player.HasVideo + !Player.Caching + Window.IsActive(fullscreenvideo)"


class Service(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.seen_file = os.path.join(xbmcvfs.translatePath(ds.ADDON.getAddonInfo("profile")), "last_insert")
        os.makedirs(os.path.dirname(self.seen_file), exist_ok=True)
        self.stable_since = None
        self.last_error = ""

    def handled(self, key):
        try:
            with open(self.seen_file) as f:
                return f.read().strip() == key
        except OSError:
            return False

    def mark(self, key):
        with open(self.seen_file, "w") as f:
            f.write(key)

    def on_status(self, st):
        disc = st.get("disc")
        if st.get("state") == "error" and st.get("error") != self.last_error:
            self.last_error = st.get("error")
            xbmcgui.Dialog().notification(ds.tr(30107), self.last_error, xbmcgui.NOTIFICATION_WARNING, 8000)
        if st.get("state") != "error":
            self.last_error = ""
        if st.get("state") != "ready" or not disc:
            return
        key = "%s|%s|%s" % (st.get("boot"), st.get("insert"), disc["id"])
        if self.handled(key):
            return
        self.mark(key)
        mode = int(ds.ADDON.getSetting("on_insert") or 0)
        if mode == 3:
            xbmcgui.Dialog().notification(ds.tr(30103), ds.heading(disc), xbmcgui.NOTIFICATION_INFO, 6000)
            return
        if mode == 1:                                   # always the disc menu
            path = disc["menu_path"]
        elif mode == 2:                                 # always the main movie
            path = disc.get("main_path") or disc["menu_path"]
        else:
            path = ds.ask(disc)
        if path:
            ds.play(disc, path)

    def heartbeat(self, disc):
        """Tell the server what Kodi does with its disc (drive speed, read-ahead, menu start-up)."""
        f = ds.playing_file()
        data = {"file": f if disc and disc["id"] in f else ""}
        if data["file"]:
            pid = ds.video_player()
            props = ds.rpc("Player.GetProperties", playerid=pid, properties=["speed", "time", "totaltime"]) if pid is not None else None
            if props:
                data["speed"] = props.get("speed")
                sec = lambda t: t["hours"] * 3600 + t["minutes"] * 60 + t["seconds"]  # noqa: E731
                data["time"], data["total"] = sec(props["time"]), sec(props["totaltime"])
            menu = xbmc.getCondVisibility("VideoPlayer.HasMenu")
            ok = xbmc.getCondVisibility(STABLE) and (data.get("time", 0) >= 2 or menu)
            if ok:
                if self.stable_since is None:
                    self.stable_since = self.clock
                if self.clock - self.stable_since >= 2:
                    data["stable"] = True
                    data["why"] = "disc menu visible" if menu and data.get("total", 0) < 1200 else "film playing"
            else:
                self.stable_since = None
        ds.api("/api/player", data, timeout=2)

    def run(self):
        ds.log("service started, server %s" % ds.server())
        self.clock = 0
        tick = 0
        st = None
        while not self.abortRequested():
            if tick % 2 == 0:
                st = ds.api("/api/status", timeout=2)
                if st:
                    try:
                        self.on_status(st)
                    except Exception as e:  # noqa: BLE001
                        ds.log("status handling: %s" % e)
            if st and st.get("disc"):
                try:
                    self.heartbeat(st["disc"])
                except Exception as e:  # noqa: BLE001
                    ds.log("heartbeat: %s" % e)
            if self.waitForAbort(1 if st and st.get("disc") else 2):
                break
            tick += 1
            self.clock += 1


if __name__ == "__main__":
    Service().run()
