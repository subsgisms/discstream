"""python3 -m discstream  -  drive watcher + HTTP API + FUSE filesystem at DS_LIVE."""
import os
import threading

try:
    from fuse import FUSE
except ImportError:
    from fusepy import FUSE                     # Debian's python3-fusepy

from . import api, config
from .livefs import LiveFS
from .service import VERSION, Service
from .util import log


def main():
    log("discstream %s - drive %s, cache %s, share //%s/%s" % (VERSION, config.DEVICE, config.CACHE,
                                                                config.LIVE_HOST or "<auto>", config.SHARE))
    os.makedirs(config.CACHE, exist_ok=True)
    os.makedirs(config.LIVE, exist_ok=True)
    svc = Service()
    threading.Thread(target=svc.run, daemon=True).start()
    threading.Thread(target=api.serve, args=(svc,), daemon=True).start()
    FUSE(LiveFS(svc), config.LIVE, foreground=True, nothreads=False, allow_other=True, ro=True)


if __name__ == "__main__":
    main()
