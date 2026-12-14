"""Watches the drive, opens inserted discs, steers the drive speed and keeps the status."""
import os
import socket
import threading
import time

from . import bdmv, config, drive
from .engine import Disc, evict, reader
from .util import log

VERSION = "0.1.0"


def guess_host():
    if config.LIVE_HOST:
        return config.LIVE_HOST
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))             # no traffic, only picks the outgoing interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class Service:
    def __init__(self):
        self.disc = None
        self.state = "starting"                 # nodrive empty open spinup opening ready error
        self.error = ""
        self.insert = 0                         # counts inserts, so clients see a new disc
        self.boot = int(time.time())            # with insert: unique per insert across restarts
        self.info = {}
        self.player = {}                        # last heartbeat from the Kodi add-on
        self.speed = "full"
        self.speed_why = ""
        self.hist = []                          # (t, drive bytes, served bytes)
        self.ts_hist = []
        self.lock = threading.Lock()
        self.eject_requested = False

    # ---- lifecycle --------------------------------------------------------------------------
    def run(self):
        threading.Thread(target=self._speed_loop, daemon=True).start()
        threading.Thread(target=self._sampler, daemon=True).start()
        last = None
        while True:
            try:
                st = drive.state()
                if st != last:
                    log("drive: %s" % st)
                    last = st
                if st == "disc":
                    if self.disc is None and self.state not in ("opening", "error"):
                        self._open()
                else:
                    if self.disc is not None:
                        self._closed(self.disc)
                    drive.umount()
                    self.state, self.error = st, ""
                    self.eject_requested = False
            except Exception as ex:  # noqa: BLE001
                log("service: %s" % ex)
            time.sleep(1)

    def _open(self):
        self.state = "opening"
        self.insert += 1
        t0 = time.time()
        if not drive.mount():
            self._fail("disc could not be mounted (not a video disc?)")
            return
        root = config.DISC_MOUNT
        kind = bdmv.kind(root)
        if not kind:
            self._fail("no BDMV or VIDEO_TS folder on this disc")
            return
        did = bdmv.disc_id(root)
        files = bdmv.listing(root)
        main, minutes = bdmv.main_playlist(root) if kind != "dvd" else (None, 0)
        evict(keep=did)
        disc = Disc(did, files, kind)
        log("disc %s (%s, %.1f GB, %.1f GB cached) - opening decryption" % (did, kind, disc.total / 1e9, disc.cached_bytes() / 1e9))
        if not disc.open_decryptor():
            self._fail("decryption failed: MakeMKV key valid? LibreDrive firmware for UHD?")
            return
        # menu start-up: demand reads only (no read-ahead seeking) until Kodi shows the menu or film,
        # unless everything the menu needed last time is already cached
        if not disc.startup_cached():
            disc.hold_until = time.time() + config.MENU_HOLD_S
        entry = "VIDEO_TS/VIDEO_TS.IFO" if kind == "dvd" else "BDMV/index.bdmv"
        share = "smb://%s/%s/%s/" % (guess_host(), config.SHARE, did)
        self.info = {
            "id": did, "kind": kind, "title": bdmv.title(root, os.path.basename(did)),
            "size_gb": round(disc.total / 1e9, 1), "bdj": bdmv.has_bdj(root) if kind != "dvd" else False,
            "main_minutes": minutes, "share": share, "menu_path": share + entry,
            "main_path": share + main if main else None,
        }
        self.disc = disc
        threading.Thread(target=reader, args=(disc, self._closed), daemon=True).start()
        self.state, self.error = "ready", ""
        log("ready after %.0fs: %s" % (time.time() - t0, self.info["menu_path"]))

    def _fail(self, why):
        log("error: %s" % why)
        self.state, self.error = "error", why
        drive.umount()
        drive.unlock()

    def _closed(self, disc):
        if self.disc is disc:
            disc.close()
            self.disc = None
            self.info = {}
            self.player = {}
            log("disc closed")

    def eject(self):
        d = self.disc
        if d:
            self._closed(d)
        self.eject_requested = True
        return drive.eject()

    # ---- heartbeat from Kodi ----------------------------------------------------------------
    def heartbeat(self, data):
        data = dict(data or {})
        data["at"] = time.time()
        self.player = data
        d = self.disc
        if d and d.id in (data.get("file") or ""):
            if data.get("speed") == 0 and d.play:
                d.play = (d.play[0], d.play[1], time.time())       # paused: keep filling the buffer
            if data.get("stable") and d.hold_until:
                d.release_hold(data.get("why") or "playback stable")

    def _player_on_disc(self):
        p, d = self.player, self.disc
        if not p or not d or time.time() - p.get("at", 0) > config.HEARTBEAT_STALE_S:
            return None
        return p if d.id in (p.get("file") or "") else None

    # ---- drive speed ------------------------------------------------------------------------
    def _speed_loop(self):
        cur, refill = "?", True
        while True:
            time.sleep(3)
            try:
                d = self.disc
                want, why = None, "no disc playing"
                if d and config.QUIET:
                    p = self._player_on_disc()
                    lead = d.lead()
                    if d.holding():
                        why = "disc menu starting"
                    elif p and p.get("speed") == 1 and d.playing():
                        if lead < config.REFILL_LOW_MB * 1e6:
                            refill = True
                        elif lead >= min(config.REFILL_HIGH_MB, config.READ_AHEAD_MB * 0.9) * 1e6:
                            refill = False
                        x = config.SPEED_REFILL_X if refill else config.SPEED_QUIET_X
                        want = x * drive.BD_1X
                        why = "playing, %s %dx, buffer %d MB" % ("refill" if refill else "quiet", x, lead // 1000000)
                    elif p and p.get("speed") == 1:
                        want, why = config.DRIVE_MIN_X * drive.BD_1X, "menu idle, keep spinning"
                        drive.keep_spinning()
                    elif p and p.get("speed") == 0:
                        why = "paused, filling buffer"
                    elif p:
                        why = "seeking"
                state = want or "full"
                self.speed_why = why
                if state != cur and drive.state() == "disc":
                    drive.set_speed(want)
                    self.speed = "full" if not want else "%gx" % round(max(want, config.DRIVE_MIN_X * drive.BD_1X) / drive.BD_1X, 1)
                    log("drive speed -> %s (%s)" % (self.speed, why))
                    cur = state
            except Exception as ex:  # noqa: BLE001
                log("speed control: %s" % ex)
                cur = "?"
                time.sleep(30)

    # ---- numbers for the status -------------------------------------------------------------
    def _sampler(self):
        while True:
            time.sleep(0.5)
            d = self.disc
            if not d:
                self.hist.clear()
                self.ts_hist.clear()
                continue
            self.hist.append((time.time(), d.read_bytes, d.served))
            del self.hist[:-40]
            try:
                v = d.ts_bitrate()
            except Exception:  # noqa: BLE001
                v = None
            if v and 0 < v < 200:
                self.ts_hist.append((time.time(), v))
                del self.ts_hist[:-40]

    def _rate(self, i, sec):
        if len(self.hist) < 2:
            return 0.0
        now = self.hist[-1]
        old = next((h for h in self.hist if now[0] - h[0] <= sec), self.hist[0])
        dt = now[0] - old[0]
        return round((now[i] - old[i]) * 8 / 1e6 / dt, 1) if dt > 0.1 else 0.0

    def status(self):
        d = self.disc
        out = {"version": VERSION, "state": self.state, "error": self.error, "insert": self.insert, "boot": self.boot,
               "disc": dict(self.info) if d else None}
        if d:
            recent = [v for t, v in self.ts_hist if time.time() - t <= 5]
            out["buffer"] = {
                "ahead_mb": d.lead() // 1000000, "read_ahead_mb": config.READ_AHEAD_MB,
                "cached_gb": round(d.cached_bytes() / 1e9, 2), "cached_pct": round(100 * d.cached_bytes() / max(1, d.total), 1),
                "disc_mbit": self._rate(1, 5), "kodi_mbit": self._rate(2, 5),
                "video_mbit": round(sum(recent) / len(recent), 1) if recent else None,
                "speed": self.speed, "speed_reason": self.speed_why,
                "menu_hold": d.holding(), "read_errors": d.errors,
            }
        return out

