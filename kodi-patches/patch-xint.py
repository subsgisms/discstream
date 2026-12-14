#!/usr/bin/env python3
"""Make BD-J (Java) disc menus fluid: let the menu's Java VM use its JIT compiler.

The Android Blu-ray menu builds of Kodi start the BD-J Java VM with a hard-coded "-Xint"
(interpreter only). On a Fire TV Cube the menu thread then sits at 100 % of one core and menus
react slowly. This replaces every "-Xint" option string in libkodi.so with the harmless
"-Dx=y" (same length), which enables the C1 JIT. Tested with American Pie, Alien, The Thing, Fargo.

    python3 patch-xint.py libkodi.so            # writes libkodi.so.patched, keeps the original

Then copy it back (root needed), see docs/kodi-build.md. A Kodi update brings "-Xint" back.
"""
import shutil
import sys


def main(path):
    data = bytearray(open(path, "rb").read())
    hits, i = [], 0
    while True:
        i = data.find(b"-Xint", i)
        if i < 0:
            break
        hits.append(i)
        data[i:i + 5] = b"-Dx=y"
        i += 5
    if not hits:
        print("no -Xint found (already patched or a different build)")
        return 1
    out = path + ".patched"
    shutil.copyfile(path, out)
    open(out, "wb").write(data)
    print("patched %d place(s) at %s -> %s" % (len(hits), ", ".join(hex(h) for h in hits), out))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
