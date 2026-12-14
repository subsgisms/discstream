"""Reads the unencrypted navigation files of a disc: identity, kind, main playlist, menu clips.
Works on the mounted disc or on a cache folder (same layout)."""
import hashlib
import os
import struct


def mpls_items(data):
    """[(clip_name, seconds, has_interactive_graphics)] of an MPLS playlist, [] if invalid."""
    if data[:4] != b"MPLS":
        return []
    out = []
    start = struct.unpack_from(">I", data, 8)[0]
    n = struct.unpack_from(">H", data, start + 6)[0]
    pos = start + 10
    for _ in range(n):
        size = struct.unpack_from(">H", data, pos)[0]
        tin, tout = struct.unpack_from(">II", data, pos + 14)
        stn = pos + 34
        if data[pos + 11] & 16:                 # multi-angle
            stn += 2 + 10 * (data[stn] - 1)
        ig = stn + 7 < pos + 2 + size and data[stn + 7] > 0
        out.append((data[pos + 2:pos + 7].decode("ascii", "replace") + ".m2ts", (tout - tin) / 45000.0, ig))
        pos += 2 + size
    return out


def mpls_seconds(path):
    try:
        with open(path, "rb") as f:
            return sum(s for _c, s, _i in mpls_items(f.read()))
    except (OSError, struct.error, IndexError):
        return 0.0


def main_playlist(root):
    """('BDMV/PLAYLIST/xxxxx.mpls', minutes) - the longest playlist up to 4 h (discs with
    obfuscation carry fake 10-15 h playlists), or (None, 0)."""
    folder = os.path.join(root, "BDMV", "PLAYLIST")
    if not os.path.isdir(folder):
        return None, 0
    best = None
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".mpls"):
            continue
        sec = mpls_seconds(os.path.join(folder, name))
        if sec <= 4 * 3600 and (best is None or round(sec) > round(best[1])):
            best = (name, sec)
    if best and best[1] > 20 * 60:
        return "BDMV/PLAYLIST/" + best[0], round(best[1] / 60)
    return None, 0


def menu_clips(root):
    """{clip.m2ts: seconds} of short playlists with interactive graphics (HDMV menus)."""
    clips = {}
    folder = os.path.join(root, "BDMV", "PLAYLIST")
    if not os.path.isdir(folder):
        return clips
    for name in os.listdir(folder):
        if not name.lower().endswith(".mpls"):
            continue
        try:
            with open(os.path.join(folder, name), "rb") as f:
                items = mpls_items(f.read())
        except (OSError, struct.error, IndexError):
            continue
        total = sum(s for _c, s, _i in items)
        if 0 < total < 1200:
            clips.update((c, round(total)) for c, _s, ig in items if ig)
    return clips


def kind(root):
    """'uhd', 'bd', 'dvd' or None."""
    idx = os.path.join(root, "BDMV", "index.bdmv")
    if os.path.isfile(idx):
        try:
            with open(idx, "rb") as f:
                head = f.read(8)
        except OSError:
            head = b""
        return "uhd" if head[4:8] == b"0300" else "bd"
    if os.path.isdir(os.path.join(root, "VIDEO_TS")):
        return "dvd"
    return None


def has_bdj(root):
    folder = os.path.join(root, "BDMV", "BDJO")
    try:
        return any(n.lower().endswith(".bdjo") for n in os.listdir(folder))
    except OSError:
        return False


def disc_id(root):
    """Stable id of a disc title: the same disc gets the same id on every insert (so Kodi keeps
    its resume point and the cache is reused). Hash of the navigation files."""
    h = hashlib.sha1()
    names = []
    for sub in ("BDMV", os.path.join("BDMV", "PLAYLIST"), "VIDEO_TS"):
        d = os.path.join(root, sub)
        if os.path.isdir(d):
            names += [os.path.join(sub, n) for n in sorted(os.listdir(d))
                      if n.lower().endswith((".bdmv", ".mpls", ".ifo"))]
    for rel in names:
        try:
            with open(os.path.join(root, rel), "rb") as f:
                h.update(rel.replace(os.sep, "/").encode())
                h.update(f.read(4 << 20))
        except OSError:
            pass
    return "disc-" + h.hexdigest()[:10]


def title(root, fallback):
    """Disc title from BDMV/META/DL/bdmt_eng.xml if present."""
    meta = os.path.join(root, "BDMV", "META", "DL")
    try:
        for n in sorted(os.listdir(meta)):
            if n.lower().startswith("bdmt_") and n.lower().endswith(".xml"):
                with open(os.path.join(meta, n), "rb") as f:
                    txt = f.read().decode("utf-8", "replace")
                a = txt.find("<di:name>")
                b = txt.find("</di:name>")
                if 0 <= a < b:
                    return txt[a + 9:b].strip() or fallback
    except OSError:
        pass
    return fallback


def listing(root, skip=("AACS/",)):
    """{relative path: size} of every file on the disc (AACS data is hidden: Kodi treats a folder
    with an AACS directory as encrypted)."""
    files = {}
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if rel.upper().startswith(tuple(s.upper() for s in skip)):
                continue
            try:
                files[rel] = os.path.getsize(p)
            except OSError:
                pass
    return files
