# Dolby Vision and disc menus on a Fire TV Cube

discstream itself only delivers the disc's data. Whether you see **Dolby Vision** and the **disc
menu** depends on the Kodi build on your player. This page is the setup the project was built and
tested on. It is not the only way, but it is a combination that works for UHD discs with BD-J
menus and Dolby Vision profile 7.

## Test system

| | |
|---|---|
| Player | **Amazon Fire TV Cube, 3rd generation** (model AFTGAZL, Amlogic SoC), Fire OS 7 (Android 9), **rooted** (Magisk), wired Ethernet via USB adapter |
| Kodi | fandangos' **Kodi Blu-ray Menu Edition** for Android (Kodi 22 Beta 1, `armeabi-v7a`), rebuilt with the patches in [../kodi-patches/](../kodi-patches/), package name `org.xbmc.fandangos.dvfix` so it installs next to normal Kodi |
| Drive / NAS | LG BU40N (LibreDrive) over USB on TrueNAS SCALE, cache on an SSD, NAS on 2.5 GbE |
| TV / audio | Dolby Vision TV over HDMI, 5.1 receiver |

Root is **only** needed for the optional JIT patch (smoother BD-J menus). Everything else works on
a stock Fire TV with a sideloaded APK.

## Why a special Kodi build

- **BD-J menus** (almost every UHD disc) are Java programs. libbluray runs them in a Java VM.
  Kodi for Android normally has no Java; fandangos' build ships a JRE inside the APK and wires
  libbluray to it.
- **Dolby Vision profile 7** (dual layer, on most UHD discs): Android decoders on the Fire TV
  only accept single-layer profiles. The build merges the enhancement layer's metadata (RPU) into
  the base layer and converts it to **profile 8.1** on the fly (`videoplayer.convertdovi`).

## The patches (in `kodi-patches/`)

| Patch | Fixes |
|---|---|
| `0001-dovi-p7-rpu-pairing-and-carry-forward.patch` | **Dolby Vision flicker on profile 7 discs**: black flashes / the TV dropping out of DV and back in, mostly right after a title starts. Cause: base-layer frames left the demuxer without their RPU (timestamps compared with exact equality; queue of 8 frames too short for the disc's interleave). Fix: match timestamps within 5 ms, queue up to 24 frames, and never send a DV frame without metadata - reuse the last RPU instead. Tested with Fargo (UHD, profile 7). |
| `0002-bdj-menu-state-and-gui-frame-clock.patch` | 1) **OK lands in an invisible menu**: some BD-J discs blank their menu plane once when the film starts and never flush again, so Kodi thought the menu was still open for the whole film. The "menu visible" state is now released by time as well, and logged (`disc menu visible/hidden`). Found with The Thing. 2) **GUI stutter**: Kodi's frame clock advanced in whole milliseconds per frame (16 ms instead of 16.68 at 59.94 Hz) and caught up with a double step every ~24 frames. Now it uses the real clock. |
| `patch-xint.py` | **Sluggish BD-J menus**: the build starts the Java VM with `-Xint` (interpreter only); one CPU core sits at 100 %. The script replaces the option in `libkodi.so` so the JIT compiler runs. Menus react much faster (tested: American Pie, Alien). Binary patch, needs root, see [kodi-build.md](kodi-build.md). |

## Kodi settings

*Settings → Player*, expert level. These are the values in use:

| Setting | Value | Why |
|---|---|---|
| Videos → Allowed HDR dynamic metadata formats | **Dolby Vision, HDR10+** (`videoplayer.allowedhdrformats` = 0,1) | DV is preferred |
| Videos → Convert Dolby Vision profile 7 (`videoplayer.convertdovi`) | **On** | P7 disc → P8.1 for the Fire TV's DV decoder |
| Videos → Use MediaCodec / MediaCodec (Surface) | **On** / **On** | hardware decoding, needed for HDR/DV |
| Videos → Use decoder filter (`videoplayer.usedecoderfilter`) | **On** | together with the rule below |
| Videos → Adjust display refresh rate | **On start/stop** | 23.976 Hz films |
| Discs → Blu-ray playback mode (`disc.playback`) | **Show disc menu** (2) | otherwise Kodi shows its playlist chooser |
| Discs → Blu-ray region code | your disc region (B for Europe) | |
| Discs → Cache menu assets | **On**, limit 30 | faster menus over the network |
| Audio → Passthrough | your choice (tested: **off**, Kodi decodes, 8 channels PCM) | |

**Decoder filter** - important for disc menus: allow the hardware decoders for "stills".
Blu-ray menus flag their video as stills; with the default rule (`stills-allowed` = false) Kodi
refuses the hardware decoder for the menu video and falls back to software decoding:

- Dolby Vision / HEVC menus (UHD discs): the app dies.
- H.264 menus (most 1080p Blu-rays): the menu stays **black** but still reacts to OK.
  The debug log shows `CDVDVideoCodecAndroidMediaCodec::Open Failed to create Android MediaCodec`
  after only the DV/HEVC decoders were tested.

Merge [../kodi-config/decoderfilter-firetv-cube3.xml](../kodi-config/decoderfilter-firetv-cube3.xml)
(DV, HEVC and AVC rules) into `userdata/decoderfilter.xml` (Kodi creates the file after the first
playback) and restart Kodi.

## What to expect

- Start: tray closed → menu or film in roughly 25-45 s for a UHD (drive spin-up, MakeMKV opening
  the disc, Java VM start for BD-J). A disc inserted again starts faster, the menu's files are
  then cached.
- **One HDR mode switch at the start is normal**: many discs play the intro and menu in HDR10 and
  the film in Dolby Vision. The TV switches modes once (short black). Only avoidable by giving up
  DV (allow HDR10 only).
- Profile 7 **FEL** discs: the conversion to 8.1 keeps the dynamic metadata, the full
  enhancement layer itself is not decoded (the Fire TV's decoder only takes single-layer DV).
- Fire OS renders Kodi's GUI at 1080p; films play in 2160p.
- Audio track: with disc menus the disc decides the initial audio track. Kodi's preferred
  language setting is not reliably applied when a BD-J menu starts the film; change it in the disc
  menu or in Kodi's OSD.

## Other players

Not tested by the author, reports welcome:

- **Nvidia Shield** and other Android TV boxes: the same build should run (`arm64-v8a` or
  `armeabi-v7a`); DV support depends on the device's decoders.
- **CoreELEC** devices: Kodi on Linux. BD-J needs a Java runtime; DV P7 support depends on the
  CoreELEC build. discstream works the same, the share is plain SMB.
- **Windows/Linux PC**: standard Kodi + Java runtime plays BD-J menus.
