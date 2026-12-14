"""Runs the add-on against a real discstream API with Kodi's modules replaced by fakes."""
import importlib
import os
import sys
import threading
import time
import types

import itertools

import pytest

PORTS = itertools.count(18200 + os.getpid() % 500 * 3)

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "..", "service.discstream")
SERVER = os.path.join(HERE, "..", "..", "server")


class FakeKodi:
    def __init__(self, tmp):
        self.settings = {"server": "", "on_insert": "0", "menus": True, "ask_seconds": 10, "menu_fallback": 30}
        self.played, self.notes, self.select_answer, self.playing = [], [], 0, ""
        self.tmp = tmp

    def install(self):
        k = self
        xbmc = types.ModuleType("xbmc")
        xbmc.LOGINFO = 1
        xbmc.log = lambda *a: None
        xbmc.sleep = lambda ms: None
        xbmc.executeJSONRPC = lambda q: '{"result": [{"type": "video", "playerid": 1}]}' if "GetActivePlayers" in q else \
            '{"result": {"speed": 1, "time": {"hours":0,"minutes":0,"seconds":5}, "totaltime": {"hours":1,"minutes":38,"seconds":15}}}'
        xbmc.getCondVisibility = lambda c: True

        class Player:
            def play(self, p):
                k.played.append(p)
                k.playing = p

            def stop(self):
                k.playing = ""

            def isPlaying(self):
                return bool(k.playing)

            def isPlayingVideo(self):
                return bool(k.playing)

            def getPlayingFile(self):
                return k.playing

        class Monitor:
            def abortRequested(self):
                return False

            def waitForAbort(self, s=0):
                return False
        xbmc.Player, xbmc.Monitor = Player, Monitor
        xbmcaddon = types.ModuleType("xbmcaddon")

        class Addon:
            def __init__(self, *a):
                pass

            def getSetting(self, n):
                return str(k.settings[n])

            def getSettingBool(self, n):
                return bool(k.settings[n])

            def getSettingInt(self, n):
                return int(k.settings[n])

            def getLocalizedString(self, i):
                return "S%d" % i

            def getAddonInfo(self, n):
                return k.tmp
        xbmcaddon.Addon = Addon
        xbmcgui = types.ModuleType("xbmcgui")
        xbmcgui.NOTIFICATION_INFO = xbmcgui.NOTIFICATION_WARNING = xbmcgui.NOTIFICATION_ERROR = "i"

        class Dialog:
            def select(self, heading, labels, autoclose=0, preselect=0):
                k.labels = labels
                return k.select_answer

            def notification(self, *a):
                k.notes.append(a)
        xbmcgui.Dialog = Dialog
        xbmcvfs = types.ModuleType("xbmcvfs")
        xbmcvfs.translatePath = lambda p: p
        sys.modules.update(xbmc=xbmc, xbmcaddon=xbmcaddon, xbmcgui=xbmcgui, xbmcvfs=xbmcvfs)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    sys.path.insert(0, SERVER)
    sys.path.insert(0, os.path.join(SERVER, "tests"))
    sys.path.insert(0, os.path.join(ADDON, "resources", "lib"))
    sys.path.insert(0, ADDON)
    from discstream import api, config, engine, service
    port = next(PORTS)
    monkeypatch.setattr(config, "API_PORT", port)
    monkeypatch.setattr(config, "CACHE", str(tmp_path / "cache"))
    svc = service.Service()
    d = engine.Disc("disc-abc", {"BDMV/index.bdmv": 10}, "uhd", source=str(tmp_path))
    svc.disc, svc.state, svc.insert = d, "ready", 1
    share = "smb://10.0.0.5/live/disc-abc/"
    svc.info = {"id": d.id, "kind": "uhd", "title": "Fargo", "size_gb": 84.2, "bdj": False, "main_minutes": 98,
                "share": share, "menu_path": share + "BDMV/index.bdmv", "main_path": share + "BDMV/PLAYLIST/00004.mpls"}
    threading.Thread(target=api.serve, args=(svc,), daemon=True).start()
    time.sleep(0.3)
    k = FakeKodi(str(tmp_path / "profile"))
    k.settings["server"] = "http://127.0.0.1:%d" % port
    k.install()
    for m in ("dsclient", "service"):
        sys.modules.pop(m, None)
    ds = importlib.import_module("dsclient")
    srvmod = importlib.import_module("service")
    return svc, k, ds, srvmod


def test_insert_asks_and_plays_menu(setup):
    svc, k, ds, srvmod = setup
    s = srvmod.Service()
    st = ds.api("/api/status")
    assert st["disc"]["id"] == "disc-abc"
    s.on_status(st)
    assert k.labels == ["S30100", "S30101", "S30102"]
    assert k.played == ["smb://10.0.0.5/live/disc-abc/BDMV/index.bdmv"]
    s.on_status(st)                                     # same insert: no second question
    assert len(k.played) == 1


def test_main_movie_only_without_menu_support(setup):
    svc, k, ds, srvmod = setup
    k.settings["menus"] = False
    k.settings["on_insert"] = "2"                      # always the main movie, no question
    srvmod.Service().on_status(ds.api("/api/status"))
    assert k.played == ["smb://10.0.0.5/live/disc-abc/BDMV/PLAYLIST/00004.mpls"]
    assert not hasattr(k, "labels")


def test_always_menu_without_question(setup):
    svc, k, ds, srvmod = setup
    k.settings["on_insert"] = "1"
    k.settings["menu_fallback"] = 0                    # fallback off: menu stays even if it fails
    srvmod.Service().on_status(ds.api("/api/status"))
    assert k.played == ["smb://10.0.0.5/live/disc-abc/BDMV/index.bdmv"]
    assert not hasattr(k, "labels")


def test_menu_fallback_to_main_movie(setup):
    svc, k, ds, srvmod = setup
    k.settings["on_insert"] = "1"
    import xbmc
    orig_play = xbmc.Player.play

    def failing_play(self, p):                         # the disc menu dies right away
        orig_play(self, p)
        if p.endswith("index.bdmv"):
            k.playing = ""
    xbmc.Player.play = failing_play
    ds.video_player = lambda: None
    srvmod.Service().on_status(ds.api("/api/status"))
    assert k.played == ["smb://10.0.0.5/live/disc-abc/BDMV/index.bdmv",
                        "smb://10.0.0.5/live/disc-abc/BDMV/PLAYLIST/00004.mpls"]


def test_heartbeat_releases_menu_hold(setup):
    svc, k, ds, srvmod = setup
    svc.disc.hold_until = time.time() + 100
    k.playing = "smb://10.0.0.5/live/disc-abc/BDMV/index.bdmv"
    s = srvmod.Service()
    s.clock = 0
    s.heartbeat(svc.info)
    assert svc.disc.holding()                           # needs 2 s of stable playback
    s.clock = 3
    s.heartbeat(svc.info)
    assert not svc.disc.holding()
    assert svc.player["speed"] == 1 and svc.player["total"] == 5895
