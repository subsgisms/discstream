"""Read-only FUSE filesystem: /<disc id>/BDMV/... backed by the engine of the inserted disc."""
import errno
import stat
import time

try:
    from fuse import FuseOSError, Operations
except ImportError:
    try:
        from fusepy import FuseOSError, Operations       # Debian's python3-fusepy
    except ImportError:                         # tests run without fusepy
        class Operations:                       # noqa: D401
            pass

        class FuseOSError(OSError):
            def __init__(self, e):
                super().__init__(e, "")

from .util import log


class LiveFS(Operations):
    def __init__(self, service):
        self.svc = service
        self.t0 = time.time()

    def _disc(self, path):
        parts = path.strip("/").split("/", 1)
        d = self.svc.disc
        if not d or parts[0] != d.id:
            raise FuseOSError(errno.ENOENT)
        return d, (parts[1] if len(parts) > 1 else "")

    def getattr(self, path, fh=None):
        base = dict(st_uid=0, st_gid=0, st_atime=self.t0, st_mtime=self.t0, st_ctime=self.t0, st_nlink=2)
        if path == "/":
            return dict(base, st_mode=stat.S_IFDIR | 0o555)
        d, rel = self._disc(path)
        if rel in d.files:
            return dict(base, st_mode=stat.S_IFREG | 0o444, st_size=d.files[rel], st_nlink=1)
        if rel in d.dirs:
            return dict(base, st_mode=stat.S_IFDIR | 0o555)
        raise FuseOSError(errno.ENOENT)

    def readdir(self, path, fh):
        out = [".", ".."]
        if path == "/":
            d = self.svc.disc
            return out + ([d.id] if d else [])
        d, rel = self._disc(path)
        if rel not in d.dirs:
            raise FuseOSError(errno.ENOENT)
        pre = rel + "/" if rel else ""
        names = {k[len(pre):].split("/")[0] for k in list(d.files) + list(d.dirs)
                 if k and k.startswith(pre) and k != rel}
        return out + sorted(names)

    def open(self, path, flags):
        import os
        if flags & (os.O_WRONLY | os.O_RDWR):
            raise FuseOSError(errno.EROFS)
        return 0

    def read(self, path, size, offset, fh):
        d, rel = self._disc(path)
        if rel not in d.files:
            raise FuseOSError(errno.ENOENT)
        try:
            return d.read_for_kodi(rel, offset, size)
        except Exception as ex:  # noqa: BLE001
            d.errors += 1
            log("read error %s @%d: %s" % (rel, offset, ex))
            raise FuseOSError(errno.EIO)

    def statfs(self, path):
        return dict(f_bsize=131072, f_frsize=131072, f_blocks=1 << 24, f_bfree=0, f_bavail=0,
                    f_files=1 << 20, f_ffree=0, f_namemax=255)
