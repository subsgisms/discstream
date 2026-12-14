"""Tests without a drive: navigation parsing, cache engine, filesystem view, status."""
import json
import os
import struct
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def mpls(items):
    """Minimal MPLS: items = [(clip5, seconds, interactive)]."""
    body = bytearray()
    for clip, sec, ig in items:
        it = bytearray(80)
        it[0:5] = clip.encode()
        it[5:9] = b"M2TS"
        it[9] = 0                      # flags (no multi-angle at byte 11 of the item incl. length)
        struct.pack_into(">II", it, 12, 0, int(sec * 45000))
        stn = 32
        it[stn + 7] = 1 if ig else 0
        body += struct.pack(">H", len(it)) + it
    pl = bytearray(10)
    struct.pack_into(">H", pl, 6, len(items))
    head = bytearray(b"MPLS0300") + struct.pack(">I", 40) + bytes(28)
    return bytes(head + pl + body)


@pytest.fixture
def disc_root(tmp_path):
    r = tmp_path / "disc"
    (r / "BDMV" / "PLAYLIST").mkdir(parents=True)
    (r / "BDMV" / "STREAM").mkdir()
    (r / "BDMV" / "BDJO").mkdir()
    (r / "AACS").mkdir()
    (r / "BDMV" / "index.bdmv").write_bytes(b"INDX0300" + bytes(64))
    (r / "BDMV" / "MovieObject.bdmv").write_bytes(b"MOBJ0300" + bytes(64))
    (r / "BDMV" / "PLAYLIST" / "00800.mpls").write_bytes(mpls([("00004", 5895, False)]))
    (r / "BDMV" / "PLAYLIST" / "00001.mpls").write_bytes(mpls([("00003", 123, True)]))
    (r / "BDMV" / "PLAYLIST" / "09999.mpls").write_bytes(mpls([("00005", 11 * 3600, False)]))   # fake
    (r / "BDMV" / "BDJO" / "00000.bdjo").write_bytes(b"BDJO")
    (r / "BDMV" / "STREAM" / "00004.m2ts").write_bytes(os.urandom(3 * 1044480 + 500))
    (r / "AACS" / "Unit_Key_RO.inf").write_bytes(b"x")
    return r


def test_navigation(disc_root):
    from discstream import bdmv
    assert bdmv.kind(str(disc_root)) == "uhd"
    assert bdmv.has_bdj(str(disc_root))
    assert bdmv.main_playlist(str(disc_root)) == ("BDMV/PLAYLIST/00800.mpls", 98)
    assert bdmv.menu_clips(str(disc_root)) == {"00003.m2ts": 123}
    files = bdmv.listing(str(disc_root))
    assert "AACS/Unit_Key_RO.inf" not in files and "BDMV/STREAM/00004.m2ts" in files
    a, b = bdmv.disc_id(str(disc_root)), bdmv.disc_id(str(disc_root))
    assert a == b and a.startswith("disc-") and len(a) == 15


class FakeDec:
    def decrypt(self, buf):
        pass

    def close(self):
        pass


@pytest.fixture
def disc(tmp_path, disc_root, monkeypatch):
    from discstream import bdmv, config, engine
    monkeypatch.setattr(config, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(config, "READ_AHEAD_MB", 4)
    d = engine.Disc("disc-test", bdmv.listing(str(disc_root)), "uhd", source=str(disc_root))
    d.dec = FakeDec()
    return d


def test_demand_read_and_readahead(disc, disc_root):
    rel = "BDMV/STREAM/00004.m2ts"
    src = (disc_root / "BDMV" / "STREAM" / "00004.m2ts").read_bytes()
    assert disc.read_for_kodi(rel, 100, 1000) == src[100:1100]
    assert disc.have[rel][0] == 1 and disc.have[rel][1] == 0
    job = disc.next_job()
    assert job == (rel, 1)                     # reads ahead from the playback position
    disc.fetch(*job)
    assert disc.lead() > 1000000
    disc.hold_until = time.time() + 60         # menu start-up: no read-ahead
    assert disc.next_job() is None
    disc.read_for_kodi("BDMV/index.bdmv", 0, 10)
    disc.read_for_kodi(rel, 0, 10)
    disc.release_hold("menu visible")
    assert disc.next_job() is not None
    assert json.load(open(os.path.join(disc.base, ".ds-startfiles.json"))) == sorted(["BDMV/index.bdmv", rel])
    assert not disc.startup_cached()            # stream only partly cached


def test_state_survives_reinsert(disc):
    from discstream import engine
    disc.read_for_kodi("BDMV/STREAM/00004.m2ts", 0, 10)
    disc.save_state()
    again = engine.Disc("disc-test", disc.files, "uhd", source=disc.source)
    assert again.have["BDMV/STREAM/00004.m2ts"][0] == 1


def test_livefs_view(disc):
    from discstream.livefs import LiveFS

    class Svc:
        pass
    svc = Svc()
    svc.disc = disc
    fs = LiveFS(svc)
    assert "disc-test" in fs.readdir("/", None)
    assert "AACS" not in fs.readdir("/disc-test", None)
    assert fs.getattr("/disc-test/BDMV/STREAM/00004.m2ts")["st_size"] == disc.files["BDMV/STREAM/00004.m2ts"]
    with pytest.raises(OSError):
        fs.getattr("/disc-other/BDMV")
    assert len(fs.read("/disc-test/BDMV/STREAM/00004.m2ts", 4096, 0, None)) == 4096


def test_ts_bitrate(disc):
    rel = "BDMV/STREAM/00004.m2ts"
    # rewrite the cached file with 192-byte packets 0.1 ms apart in 27 MHz ticks
    n = disc.files[rel] // 192
    buf = bytearray(disc.files[rel])
    for i in range(n):
        struct.pack_into(">I", buf, i * 192, (i * 2700) & 0x3FFFFFFF)
    os.makedirs(os.path.dirname(os.path.join(disc.base, rel)), exist_ok=True)
    open(os.path.join(disc.base, rel), "wb").write(buf)
    disc.play = (rel, 3_000_000, time.time())
    mbit = disc.ts_bitrate()
    assert mbit == pytest.approx(192 * 8 / 1e-4 / 1e6, rel=0.01)   # 15.36 Mbit/s


def test_status_and_heartbeat(disc):
    from discstream.service import Service
    s = Service()
    s.disc = disc
    s.info = {"id": disc.id}
    disc.hold_until = time.time() + 60
    s.heartbeat({"file": "smb://x/live/disc-test/BDMV/index.bdmv", "speed": 1, "stable": True, "why": "menu visible"})
    assert not disc.holding()
    st = s.status()
    assert st["disc"]["id"] == "disc-test" and "buffer" in st


def test_evict(tmp_path, monkeypatch):
    from discstream import config, engine
    monkeypatch.setattr(config, "CACHE", str(tmp_path))
    for name, age in (("disc-old", 100), ("disc-new", 10), ("disc-cur", 0)):
        p = tmp_path / name
        p.mkdir()
        (p / "f").write_bytes(os.urandom(2_000_000))
        t = time.time() - age
        os.utime(p, (t, t))
    engine.evict(keep="disc-cur", limit_gb=0.005)      # 5 MB: one folder must go
    assert not (tmp_path / "disc-old").exists()
    assert (tmp_path / "disc-new").exists() and (tmp_path / "disc-cur").exists()
