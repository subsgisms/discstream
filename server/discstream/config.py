"""All settings come from environment variables (see .env.example)."""
import os


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _bool(name, default):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


DEVICE = os.environ.get("DS_DEVICE", "/dev/sr0")           # optical drive (block device)
DISC_MOUNT = os.environ.get("DS_DISC_MOUNT", "/disc")      # where the disc is mounted read-only
CACHE = os.environ.get("DS_CACHE", "/cache")               # SSD/HDD folder for decrypted data
LIVE = os.environ.get("DS_LIVE", "/live")                  # FUSE mount, shared by Samba
API_PORT = _int("DS_API_PORT", 8197)
LIVE_HOST = os.environ.get("DS_LIVE_HOST", "")             # address Kodi uses for the share
SHARE = os.environ.get("DS_SHARE_NAME", "live")
LIBMMBD = os.environ.get("DS_LIBMMBD", "/opt/makemkv/lib/libmmbd.so.0")
LIBDVDREAD = os.environ.get("DS_LIBDVDREAD", "libdvdread.so.8")

# buffer: how far ahead of the playback position the drive reads (MB)
READ_AHEAD_MB = _int("DS_READ_AHEAD_MB", 3000)
REFILL_LOW_MB = _int("DS_REFILL_LOW_MB", 800)              # below this: read faster (refill)
REFILL_HIGH_MB = _int("DS_REFILL_HIGH_MB", 2700)           # above this: back to quiet speed

# drive speed control (quiet playback). 1x = 4496 kB/s (Blu-ray 1x)
QUIET = _bool("DS_QUIET", True)
SPEED_QUIET_X = _int("DS_SPEED_QUIET_X", 2)
SPEED_REFILL_X = _int("DS_SPEED_REFILL_X", 4)
DRIVE_MIN_X = _int("DS_DRIVE_MIN_X", 2)                    # LG BU40N ignores anything below 2x

CACHE_MAX_GB = _int("DS_CACHE_MAX_GB", 150)                # older discs are removed above this
MENU_HOLD_S = _int("DS_MENU_HOLD_S", 180)                  # max. time read-ahead waits for the menu
PLAY_IDLE_S = 20                                           # no read for this long = not playing
HEARTBEAT_STALE_S = 10
