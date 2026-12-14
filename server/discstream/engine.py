"""One inserted disc: decrypts on demand into a sparse cache and reads ahead of playback.

Every byte is read from the disc once, decrypted (libmmbd from MakeMKV, AACS unit level) and
written to the cache; Kodi always reads from the cache through the FUSE filesystem.
  - Kodi asks for something not cached yet  -> read right away (demand read)
  - while Kodi plays a stream               -> read ahead of the playback position (buffer)
  - while a disc menu starts up             -> demand reads only, so the drive does not seek
The drive only ever reads one place at a time.
"""
import ctypes
import json
import os
import re
import threading
import time

from . import config, drive
from .util import log

UNIT = 6144                                     # AACS aligned unit
CHUNK = UNIT * 170                              # ~1 MB, always whole units
DVD_BLOCK = 2048
DVD_READ_MENU_VOBS, DVD_READ_TITLE_VOBS = 2, 3


class Decryptor:
    """AACS through MakeMKV's libmmbd (it offers the libaacs API)."""

    def __init__(self):
        self.lib = ctypes.CDLL(config.LIBMMBD)
        self.lib.aacs_open2.restype = ctypes.c_void_p
        self.lib.aacs_open2.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
        self.lib.aacs_decrypt_unit.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.lib.aacs_select_title.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.lib.aacs_close.argtypes = [ctypes.c_void_p]
        self.h = None

    def open(self):
        for n in range(3):                      # AACS sometimes fails right after a drive reset
            err = ctypes.c_int(0)
            t = time.time()
            self.h = self.lib.aacs_open2(config.DISC_MOUNT.encode(), None, ctypes.byref(err))
            log("aacs_open2 -> %s err=%d (%.1fs, try %d)" % (bool(self.h), err.value, time.time() - t, n + 1))
            if self.h:
                break
            time.sleep(3)
        if self.h:
            self.lib.aacs_select_title(self.h, 0xFFFF)
        return bool(self.h)

    def close(self):
        if self.h:
            self.lib.aacs_close(self.h)
            self.h = None

    def decrypt(self, buf):
        """buf: bytearray of whole units, decrypted in place; copy-permission bits cleared."""
        for i in range(0, len(buf) - UNIT + 1, UNIT):
            u = (ctypes.c_char * UNIT).from_buffer(buf, i)
            if not self.lib.aacs_decrypt_unit(self.h, ctypes.addressof(u)):
                raise IOError("decrypt failed")
        for i in range(0, len(buf), 192):
            buf[i] &= 0x3F


class DvdReader:
    """DVD-Video: CSS-decrypted VOB reads through libdvdread (+ libdvdcss). libdvdread exposes a
    title set's VTS_xx_1..9.VOB as one stream, so a part's offset is the size of the parts before."""

    def __init__(self, files):
        self.files = files
        self.lib = ctypes.CDLL(config.LIBDVDREAD)
        self.lib.DVDOpen.restype = ctypes.c_void_p
        self.lib.DVDOpen.argtypes = [ctypes.c_char_p]
        self.lib.DVDOpenFile.restype = ctypes.c_void_p
        self.lib.DVDOpenFile.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        self.lib.DVDReadBlocks.restype = ctypes.c_ssize_t
        self.lib.DVDReadBlocks.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p]
        self.lib.DVDCloseFile.argtypes = [ctypes.c_void_p]
        self.lib.DVDClose.argtypes = [ctypes.c_void_p]
        self.h, self.handles = None, {}

    def open(self):
        self.h = self.lib.DVDOpen(drive.device().encode())
        return bool(self.h)

    def target(self, rel):
        name = rel.rsplit("/", 1)[-1].upper()
        if name == "VIDEO_TS.VOB":
            return 0, DVD_READ_MENU_VOBS, 0
        m = re.match(r"VTS_(\d\d)_(\d)\.VOB$", name)
        if not m:
            return None
        title, part = int(m.group(1)), int(m.group(2))
        if part == 0:
            return title, DVD_READ_MENU_VOBS, 0
        base = 0
        for k in range(1, part):
            for r, size in self.files.items():
                if r.rsplit("/", 1)[-1].upper() == "VTS_%02d_%d.VOB" % (title, k):
                    base += size
        return title, DVD_READ_TITLE_VOBS, base

    def read(self, rel, off, n):
        title, dom, base = self.target(rel)
        f = self.handles.get((title, dom))
        if not f:
            f = self.lib.DVDOpenFile(self.h, title, dom)
            if not f:
                raise IOError("DVDOpenFile %d/%d failed" % (title, dom))
            self.handles[(title, dom)] = f
        blocks = -(-n // DVD_BLOCK)
        buf = ctypes.create_string_buffer(blocks * DVD_BLOCK)
        got = self.lib.DVDReadBlocks(f, (base + off) // DVD_BLOCK, blocks, buf)
        if got != blocks:
            raise IOError("DVD read %s @%d: %d of %d blocks" % (rel, off, got, blocks))
        return bytearray(buf.raw[:n])

    def close(self):
        for f in self.handles.values():
            self.lib.DVDCloseFile(f)
        self.handles = {}
        if self.h:
            self.lib.DVDClose(self.h)
            self.h = None


class Disc:
    """Cache folder of one disc: <CACHE>/<disc id>/ with the disc's files as sparse files and a
    chunk map (.ds-chunks.json), so a re-inserted disc continues where it was."""

    def __init__(self, did, files, kind, source=None):
        self.id, self.kind = did, kind
        self.base = os.path.join(config.CACHE, did)
        self.files = files
        self.source = source or config.DISC_MOUNT
        self.dirs = {""}
        for k in files:
            parts = k.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                self.dirs.add("/".join(parts[:i]))
        self.nchunks = {k: max(1, -(-v // CHUNK)) for k, v in files.items()}
        self.have = {k: bytearray(n) for k, n in self.nchunks.items()}
        self.total = sum(files.values())
        os.makedirs(self.base, exist_ok=True)
        with open(os.path.join(self.base, ".ds-listing.json"), "w") as f:
            json.dump(files, f)
        os.utime(self.base)                     # last use, for the cache clean-up
        self._load_state()
        self.lock = threading.Lock()            # one read on the drive at a time
        self.dec = None
        self.alive = True
        self.play = None                        # (rel, offset, time) of the last Kodi read
        self.last_stream = ""
        self.read_bytes = self.served = 0
        self.errors = 0
        self.t0 = time.time()
        self.hold_until = 0                     # menu start-up: demand reads only until then
        self.start_files = set()
        self.cache_miss = False

    # ---- persisted chunk map
    def _state(self):
        return os.path.join(self.base, ".ds-chunks.json")

    def _load_state(self):
        try:
            with open(self._state()) as f:
                st = json.load(f)
            for k, hexs in st.items():
                b = bytes.fromhex(hexs)
                if k in self.have and len(b) == len(self.have[k]):
                    self.have[k] = bytearray(b)
        except (OSError, ValueError):
            pass

    def save_state(self):
        tmp = self._state() + ".tmp"
        with open(tmp, "w") as f:
            json.dump({k: bytes(v).hex() for k, v in self.have.items()}, f)
        os.replace(tmp, self._state())

    def cached_bytes(self):
        return sum(min(sum(bits) * CHUNK, self.files[k]) for k, bits in self.have.items())

    def complete(self):
        return all(all(b) for b in self.have.values())

    # ---- start-up: does the cache already hold everything the menu needs?
    def startup_cached(self):
        try:
            with open(os.path.join(self.base, ".ds-startfiles.json")) as f:
                needed = set(json.load(f))
        except (OSError, ValueError):
            return False
        return bool(needed) and all(k in self.have and all(self.have[k]) for k in needed)

    def learn_startfiles(self):
        files = sorted(self.start_files)
        if any(k.lower().endswith((".m2ts", ".vob")) for k in files):
            with open(os.path.join(self.base, ".ds-startfiles.json"), "w") as f:
                json.dump(files, f)

    def holding(self):
        return time.time() < self.hold_until

    def release_hold(self, why):
        if self.hold_until:
            log("start-up hold released: %s" % why)
            if why != "timeout":
                try:
                    self.learn_startfiles()
                except OSError:
                    pass
        self.hold_until = 0

    # ---- disc I/O
    def open_decryptor(self):
        if self.kind == "dvd":
            try:
                d = DvdReader(self.files)
            except OSError as ex:
                log("libdvdread not available: %s" % ex)
                return False
        else:
            try:
                d = Decryptor()
            except OSError as ex:
                log("libmmbd not available (%s): is MakeMKV installed?" % ex)
                return False
        if d.open():
            self.dec = d
            return True
        if self.kind != "dvd":
            log("decryptor failed -> remount and retry")
            drive.umount()
            time.sleep(2)
            if drive.mount() and d.open():
                self.dec = d
                return True
        return False

    def close(self):
        self.alive = False
        with self.lock:
            if self.dec:
                self.dec.close()
                self.dec = None
        try:
            self.save_state()
        except OSError:
            pass

    def fetch(self, rel, c):
        """Read chunk c of rel from the disc, decrypt, write to the cache."""
        if self.have[rel][c]:
            return True
        with self.lock:
            if self.have[rel][c]:
                return True
            if not self.alive or not self.dec:
                return False
            size = self.files[rel]
            off = c * CHUNK
            n = min(CHUNK, size - off)
            if self.kind == "dvd" and self.dec.target(rel) is not None:
                buf = self.dec.read(rel, off, n)
            else:
                with open(os.path.join(self.source, rel), "rb") as f:
                    f.seek(off)
                    buf = bytearray(f.read(n))
            if len(buf) != n:
                raise IOError("short read %s chunk %d" % (rel, c))
            if rel.lower().endswith(".m2ts"):
                self.dec.decrypt(buf)
            dst = os.path.join(self.base, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            fd = os.open(dst, os.O_WRONLY | os.O_CREAT, 0o664)
            try:
                if os.fstat(fd).st_size != size:
                    os.ftruncate(fd, size)
                os.pwrite(fd, buf, off)
            finally:
                os.close(fd)
            self.have[rel][c] = 1
            self.read_bytes += n
            return True

    def lead(self):
        """Bytes cached ahead of Kodi's read position in the file it plays."""
        if not self.play:
            return 0
        rel, off, _ = self.play
        bits = self.have.get(rel)
        if not bits:
            return 0
        gap = bits.find(0, off // CHUNK)
        end = self.files[rel] if gap < 0 else gap * CHUNK
        return max(0, end - off)

    def playing(self):
        return bool(self.play and time.time() - self.play[2] < config.PLAY_IDLE_S)

    def next_job(self):
        """Next (rel, chunk) to read ahead, or None. Like a player's buffer: keep READ_AHEAD_MB
        cached ahead of the playback position, read nothing else."""
        if self.holding() or not self.playing():
            return None
        rel, off, _ = self.play
        if rel not in self.files:
            return None
        bits = self.have[rel]
        first = off // CHUNK
        ahead = max(1, config.READ_AHEAD_MB * 1000000 // CHUNK)
        for c in range(first, min(len(bits), first + ahead)):
            if not bits[c]:
                return rel, c
        return None

    def read_for_kodi(self, rel, offset, size):
        """Serve a read from Kodi: make sure the range is cached, then return it."""
        fsize = self.files[rel]
        if offset >= fsize:
            return b""
        end = min(offset + size, fsize)
        if self.holding():
            self.start_files.add(rel)
            if not self.cache_miss and 0 in self.have[rel][offset // CHUNK:(end - 1) // CHUNK + 1]:
                self.cache_miss = True
        self.play = (rel, end, time.time())
        if rel.lower().endswith((".m2ts", ".vob")):
            self.last_stream = rel
        self.served += end - offset
        for c in range(offset // CHUNK, (end - 1) // CHUNK + 1):
            if not self.fetch(rel, c):
                raise IOError("disc not available")
        with open(os.path.join(self.base, rel), "rb") as f:
            f.seek(offset)
            return f.read(end - offset)

    def ts_bitrate(self, window=3 * 1024 * 1024):
        """Stream bitrate (video + audio, Mbit/s) where Kodi reads, from the 27 MHz arrival
        timestamps of the BD transport stream (192-byte packets). None if unknown."""
        if not self.play or not self.play[0].lower().endswith(".m2ts"):
            return None
        rel, off, _ = self.play
        end = off // 192 * 192
        start = max(0, end - window) // 192 * 192
        if end - start < 192 * 64:
            return None
        try:
            with open(os.path.join(self.base, rel), "rb") as f:
                f.seek(start)
                first = f.read(4)
                f.seek(end - 192)
                last = f.read(4)
        except OSError:
            return None
        if len(first) < 4 or len(last) < 4:
            return None
        a = int.from_bytes(first, "big") & 0x3FFFFFFF
        b = int.from_bytes(last, "big") & 0x3FFFFFFF
        ticks = (b - a) % (1 << 30)
        if ticks <= 0:
            return None
        return (end - 192 - start) * 8 / (ticks / 27e6) / 1e6


def reader(disc, on_gone):
    """Background read-ahead for one disc until it is ejected."""
    last_save = 0
    while disc.alive:
        if drive.state() != "disc":
            log("disc gone -> %s stopped" % disc.id)
            disc.close()
            on_gone(disc)
            return
        if disc.hold_until and not disc.holding():
            disc.release_hold("timeout")
        job = disc.next_job()
        if job is None:
            time.sleep(0.2)
        else:
            try:
                disc.fetch(*job)
            except Exception as ex:  # noqa: BLE001
                disc.errors += 1
                log("read error %s chunk %d: %s" % (job[0], job[1], ex))
                time.sleep(1)
        if time.time() - last_save > 2:
            try:
                disc.save_state()
            except OSError:
                pass
            drive.unlock()
            last_save = time.time()


def evict(keep, limit_gb=None):
    """Remove the least recently used disc folders until the cache is below the limit."""
    limit = (config.CACHE_MAX_GB if limit_gb is None else limit_gb) * 1e9
    if limit <= 0:
        return

    def used(path):
        n = 0
        for dp, _d, names in os.walk(path):
            for x in names:
                try:
                    n += os.stat(os.path.join(dp, x)).st_blocks * 512      # sparse: real usage
                except OSError:
                    pass
        return n

    try:
        folders = [os.path.join(config.CACHE, d) for d in os.listdir(config.CACHE)
                   if d.startswith("disc-") and d != keep]
    except OSError:
        return
    sizes = {f: used(f) for f in folders}
    total = sum(sizes.values()) + used(os.path.join(config.CACHE, keep))
    import shutil
    for f in sorted(folders, key=lambda p: os.path.getmtime(p)):
        if total <= limit:
            break
        log("cache full: removing %s (%.1f GB)" % (os.path.basename(f), sizes[f] / 1e9))
        shutil.rmtree(f, ignore_errors=True)
        total -= sizes[f]
