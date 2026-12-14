"""Optical drive access: state, mount, eject, tray lock, read speed (SET STREAMING)."""
import ctypes
import fcntl
import os
import stat
import subprocess

from . import config
from .util import log

CDROMEJECT = 0x5309
CDROM_LOCKDOOR = 0x5329
CDROM_DRIVE_STATUS = 0x5326
CDS_NO_DISC, CDS_TRAY_OPEN, CDS_DRIVE_NOT_READY, CDS_DISC_OK = 1, 2, 3, 4
BD_1X = 4496                                    # kB/s
SG_IO, SG_DXFER_TO_DEV = 0x2285, -2

_device = {"node": config.DEVICE}


def device():
    return _device["node"]


def state():
    """'nodrive', 'empty', 'open', 'spinup', 'disc' or 'unknown'."""
    try:
        fd = os.open(device(), os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return "nodrive"
    try:
        st = fcntl.ioctl(fd, CDROM_DRIVE_STATUS, 0)
        return {CDS_DISC_OK: "disc", CDS_NO_DISC: "empty", CDS_TRAY_OPEN: "open",
                CDS_DRIVE_NOT_READY: "spinup"}.get(st, "unknown")
    except OSError:
        return "unknown"
    finally:
        os.close(fd)


def resolve_device():
    """Use the drive's real kernel name: libmmbd maps the mount back to the drive by that name, so
    an alias node (sr1 renamed to sr0 after a USB reset) makes aacs_open2 fail. Only touches
    nodes inside the container."""
    try:
        names = sorted(n for n in os.listdir("/sys/block") if n.startswith("sr"))
    except OSError:
        return
    if not names:
        return
    n = names[0]
    try:
        ma, mi = open("/sys/block/%s/dev" % n).read().strip().split(":")
        node, want = "/dev/" + n, os.makedev(int(ma), int(mi))
        if not (os.path.exists(node) and os.stat(node).st_rdev == want):
            if os.path.exists(node):
                os.remove(node)
            os.mknod(node, 0o660 | stat.S_IFBLK, want)
        if node != _device["node"]:
            log("drive node %s -> %s" % (_device["node"], node))
            umount()
        _device["node"] = node
    except (OSError, ValueError) as e:
        log("resolve_device: %s" % e)


def unlock():
    """Never keep the tray locked: the eject button on the drive must always work."""
    try:
        fd = os.open(device(), os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return
    try:
        fcntl.ioctl(fd, CDROM_LOCKDOOR, 0)
    except OSError:
        pass
    finally:
        os.close(fd)


def mount():
    resolve_device()
    if os.path.ismount(config.DISC_MOUNT):
        return True
    os.makedirs(config.DISC_MOUNT, exist_ok=True)
    ok = False
    for fs in ("udf", "iso9660"):
        r = subprocess.run(["mount", "-t", fs, "-o", "ro,nosuid,nodev,noexec", device(), config.DISC_MOUNT],
                           capture_output=True, text=True)
        if r.returncode == 0:
            ok = True
            break
    if not ok:
        log("mount failed: %s" % r.stderr.strip())
    unlock()
    return ok


def umount():
    if os.path.ismount(config.DISC_MOUNT):
        subprocess.run(["umount", "-l", config.DISC_MOUNT], capture_output=True)


def eject():
    umount()
    unlock()
    try:
        fd = os.open(device(), os.O_RDONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(fd, CDROMEJECT, 0)
        finally:
            os.close(fd)
        return True
    except OSError as e:
        log("eject: %s" % e)
        return False


class _SgIoHdr(ctypes.Structure):
    _fields_ = [("interface_id", ctypes.c_int), ("dxfer_direction", ctypes.c_int),
                ("cmd_len", ctypes.c_ubyte), ("mx_sb_len", ctypes.c_ubyte), ("iovec_count", ctypes.c_ushort),
                ("dxfer_len", ctypes.c_uint), ("dxferp", ctypes.c_void_p), ("cmdp", ctypes.c_void_p),
                ("sbp", ctypes.c_void_p), ("timeout", ctypes.c_uint), ("flags", ctypes.c_uint),
                ("pack_id", ctypes.c_int), ("usr_ptr", ctypes.c_void_p), ("status", ctypes.c_ubyte),
                ("masked_status", ctypes.c_ubyte), ("msg_status", ctypes.c_ubyte), ("sb_len_wr", ctypes.c_ubyte),
                ("host_status", ctypes.c_ushort), ("driver_status", ctypes.c_ushort), ("resid", ctypes.c_int),
                ("duration", ctypes.c_uint), ("info", ctypes.c_uint)]


def set_speed(kbs):
    """SET STREAMING (MMC 0xB6): read speed in kB/s for the whole disc; None = drive default."""
    fd = os.open(device(), os.O_RDWR | os.O_NONBLOCK)
    try:
        last = max(0, os.lseek(fd, 0, os.SEEK_END) // 2048 - 1)
        d = bytearray(28)
        if kbs is None:
            d[0] = 0x04                         # RDD: restore drive defaults
            kbs = 0xFFFFFFF
        else:
            kbs = max(kbs, config.DRIVE_MIN_X * BD_1X)
        d[8:12] = last.to_bytes(4, "big")
        d[12:16] = kbs.to_bytes(4, "big")
        d[16:20] = (1000).to_bytes(4, "big")
        d[20:24] = kbs.to_bytes(4, "big")
        d[24:28] = (1000).to_bytes(4, "big")
        cdb = bytearray(12)
        cdb[0], cdb[10] = 0xB6, len(d)
        data = (ctypes.c_ubyte * 28).from_buffer(d)
        cmd = (ctypes.c_ubyte * 12).from_buffer(cdb)
        sense = (ctypes.c_ubyte * 32)()
        h = _SgIoHdr(interface_id=ord("S"), dxfer_direction=SG_DXFER_TO_DEV, cmd_len=12, mx_sb_len=32,
                     dxfer_len=28, dxferp=ctypes.addressof(data), cmdp=ctypes.addressof(cmd),
                     sbp=ctypes.addressof(sense), timeout=10000)
        fcntl.ioctl(fd, SG_IO, h)
        if h.status or h.host_status or h.driver_status:
            raise IOError("SET STREAMING status %d sense %s" % (h.status, bytes(sense[:h.sb_len_wr]).hex()))
    finally:
        os.close(fd)


_keep = {"off": 1 << 30}


def keep_spinning():
    """While a menu sits idle (Kodi reads nothing) read 64 kB every few seconds, so the drive does
    not spin down and the film starts without a new spin-up."""
    try:
        fd = os.open(device(), os.O_RDONLY | os.O_NONBLOCK)
        try:
            os.pread(fd, 65536, _keep["off"])
            os.posix_fadvise(fd, _keep["off"], 65536, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
        _keep["off"] += 2 << 20
        if _keep["off"] > 20 << 30:
            _keep["off"] = 1 << 30
    except OSError:
        pass
