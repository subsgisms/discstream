# Building the patched Kodi for Android

**You probably don't need this.** For "main movie only" any Kodi works. This page is for BD-J
disc menus on Android and for the Dolby Vision / menu fixes listed in
[../kodi-patches/README.md](../kodi-patches/README.md). First check whether a current release of
fandangos' build already contains them (they were offered upstream as pull requests).

## Option A: fandangos' release as it is

[fandangos/Kodi-HDR-Edition releases](https://github.com/fandangos/Kodi-HDR-Edition/releases):
the Android Blu-ray menu build (tested: `android-bluray-menu-2026-v4`, Kodi 22 Beta 1). It
installs next to normal Kodi. BD-J menus and DV profile 7 conversion work; without the patches below
you may see DV flicker on some profile 7 discs and slow menus.

## Option B: rebuild with the patches

Current source (rebased patches, `git am` keeps the commit messages):

```sh
git clone -b android-bluray-disc-menus https://github.com/fandangos/Kodi-HDR-Edition kodi && cd kodi
git am ../discstream/kodi-patches/current-branch/*.patch
```

Only the Dolby Vision fix? Apply just the first file. The tested originals for the
`android-bluray-menu-2026-v4` source are `kodi-patches/0001-*.patch` and `0002-*.patch`
(`git apply`); on newer sources they need `patch -p1 -F3`.

Build with the Android build container in the source tree (`tools/docker/android-builder`, see
its README). For a Fire TV Cube 3 (32-bit userspace) use `armeabi-v7a`:

```sh
docker build -t kodi-android-builder:armeabi-v7a \
  --build-arg KODI_ARCH=armeabi-v7a tools/docker/android-builder
docker run --rm -v "$PWD/..":/data -e KODI_DATA=/data \
  -e KODI_ARCH=armeabi-v7a -e KODI_APP_PACKAGE=org.xbmc.fandangos.dvfix \
  -e KODI_BUILD_CONFIG=Release -e KODI_ALLOW_DEBUG_KEY=1 \
  kodi-android-builder:armeabi-v7a
```

The APK (~136 MB, with the JRE inside) lands in
the release folder. A different `KODI_APP_PACKAGE` lets it live next to other Kodi installs; note
that a new package name starts with an empty Kodi profile.

Install: `adb install -r kodi-....apk`. Start it once, then set the options in
[dolby-vision.md](dolby-vision.md).

## Optional: JIT for BD-J menus (root)

```sh
# on the Fire TV (root): find the library
adb shell su -c 'ls /data/app/org.xbmc.fandangos.dvfix*/lib/arm/libkodi.so'
adb shell su -c 'cp /data/app/org.xbmc.fandangos.dvfix*/lib/arm/libkodi.so /data/local/tmp/' 
adb pull /data/local/tmp/libkodi.so
python3 kodi-patches/patch-xint.py libkodi.so          # -> libkodi.so.patched
adb push libkodi.so.patched /data/local/tmp/
adb shell am force-stop org.xbmc.fandangos.dvfix
adb shell su -c 'cat /data/local/tmp/libkodi.so.patched > /data/app/org.xbmc.fandangos.dvfix*/lib/arm/libkodi.so'
```

Keep `libkodi.so` as your backup; writing it back the same way undoes the patch. Every Kodi update
replaces the library, so patch again after updates.
