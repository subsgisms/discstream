# discstream

**Play UHD Blu-rays live from a drive in your NAS in Kodi.** Network Blu-ray / 4K UHD Blu-ray
playback from a USB or SATA optical drive on a NAS or home server (Docker) to Kodi on a Fire TV,
Android TV, Nvidia Shield, CoreELEC or PC, with disc menus (BD-J) and Dolby Vision.

Put a disc into the optical drive attached to your NAS. A moment later Kodi on your TV box asks
*"Play with disc menu / Play main movie"*, and the film starts. Nothing has to be ripped first.

*If you searched for one of these, this is it:* stream a Blu-ray from a network drive · play a
UHD disc on Fire TV / Android TV without a Blu-ray player · Kodi play disc from NAS optical drive ·
replacement for MakeMKV's removed streaming server (UPnP) · watch while ripping · decrypted
network mount of a Blu-ray drive · Blu-ray menus (BD-J) in Kodi on Android · Dolby Vision
profile 7 on Fire TV Cube. See the [FAQ](docs/faq.md).


```
 ┌──────────── NAS ─────────────────────────────┐            ┌──── TV box ────┐
 │ UHD drive ──► discstream container            │   SMB      │ Kodi           │
 │ (LibreDrive)  • decrypts on demand (MakeMKV)  │ ─────────► │ + discstream   │
 │               • cache on SSD + read-ahead     │   HTTP     │   add-on       │
 │               • quiet drive speed control     │ ◄────────► │                │
 └───────────────────────────────────────────────┘            └────────────────┘
```

- **UHD Blu-ray, Blu-ray and DVD**, played straight from the disc
- **Instant start:** only what Kodi actually reads is decrypted, plus a read-ahead buffer behind it
- **Disc menus** (HDMV and BD-J/Java) with a Kodi build that supports them, otherwise the main movie
- **Dolby Vision** (incl. profile 7 discs) on a Fire TV Cube with the patched Kodi build, see
  [docs/dolby-vision.md](docs/dolby-vision.md)
- **Quiet:** while a film plays the drive turns at 2x and only speeds up to refill the buffer
- **Same disc, same place:** each disc gets a stable path, so Kodi's resume point works and a
  re-inserted disc starts from the cache
- The tray is never locked: the drive's eject button always works

> This project only plays discs. It does not build a library and keeps no permanent copies: the
> cache is a buffer that is cleaned up automatically.

## What you need

| | |
|---|---|
| NAS / server | Linux with Docker (tested: TrueNAS SCALE). A few GB on an SSD for the cache. |
| Drive | A UHD-capable drive with **LibreDrive** firmware (see the MakeMKV forum's UHD drive list). Tested: **LG BU40N** over USB. For Blu-ray/DVD only, any drive works. |
| MakeMKV | Your own key, or the public beta key (`MAKEMKV_KEY=BETA`). MakeMKV is **not** part of this repo; the image takes it from `jlesage/makemkv` at build time. |
| Kodi | Kodi 21/22 on any device in your LAN. For disc menus incl. BD-J and for Dolby Vision on a Fire TV see [docs/kodi-build.md](docs/kodi-build.md). |

## Quick start

```sh
git clone https://github.com/subsgisms/discstream && cd discstream
cp .env.example .env          # set DS_IP, LAN_*, MAKEMKV_KEY, DS_DEVICE / DS_SG_DEVICE
docker compose up -d --build
```

Check `http://<DS_IP>:8197/` - it shows the drive state. Insert a disc: the state goes
`opening` → `ready` (about 15-25 s for a UHD).

In Kodi: install `kodi-addon/service.discstream` (zip the folder, *Add-ons → Install from zip file*),
open its settings and enter `http://<DS_IP>:8197`. Tick **"This Kodi can show Blu-ray menus"** only
if your Kodi build supports them. Done.

Full guide incl. finding the drive nodes and network options: **[docs/install.md](docs/install.md)**

## Disc menus

| Kodi | HDMV menus (most Blu-rays) | BD-J menus (most UHD, many Blu-rays) |
|---|---|---|
| Standard Kodi on Android / Fire TV | partly | no - use "Play main movie" |
| Standard Kodi on Windows / Linux with a Java runtime | yes | mostly (libbluray BD-J, varies by disc) |
| [fandangos' Kodi Blu-ray Menu Edition](https://github.com/fandangos/Kodi-HDR-Edition) for Android + the patches in `kodi-patches/` | yes | **yes** |

Disc menus with BD-J really work on Android with the right Kodi build: the whole project was built
and tested on a **rooted Fire TV Cube (3rd gen)** with that build, playing UHD discs with their Java
menus and Dolby Vision. With any other Kodi you still get the main movie (the longest playlist on the
disc) in full quality.

## Options

All settings are environment variables in `.env`:

| Variable | Default | |
|---|---|---|
| `DS_READ_AHEAD_MB` | 3000 | How far the drive reads ahead of playback (≈ 4-6 min of UHD) |
| `DS_QUIET` | 1 | Slow the drive down while a film plays (0 = always full speed) |
| `DS_SPEED_QUIET_X` / `DS_SPEED_REFILL_X` | 2 / 4 | Speed while the buffer is full / while it is refilled (1x = 36 Mbit/s) |
| `DS_REFILL_LOW_MB` / `DS_REFILL_HIGH_MB` | 800 / 2700 | Buffer level where refilling starts / stops |
| `DS_DRIVE_MIN_X` | 2 | Lowest speed the drive accepts (LG BU40N ignores less than 2x) |
| `DS_CACHE_MAX_GB` | 150 | Oldest discs are removed from the cache above this |

Kodi add-on settings:

| Setting | Default | |
|---|---|---|
| When a disc is inserted | Ask | *Ask* / *Always play the disc menu* / *Always play the main movie* / *Only show a notification* |
| This Kodi can show Blu-ray menus | off | offers the disc menu in the question |
| Choice closes after | 10 s | then the first entry is played (0 = the question stays open) |
| Disc menu: play the main movie instead after | 30 s | if the menu has not started by then (0 = off) |

Handy for a keymap: `RunScript(service.discstream,eject)`, `RunScript(service.discstream,play)`,
`RunScript(service.discstream,info)` (buffer and bitrates). An example keymap is in
[kodi-config/](kodi-config/).

## Why this exists

MakeMKV used to have a streaming server that served a disc over the network; it was removed in
1.14 (2018), and since then the forum answer to "can I stream my UHD drive to my TV box" has mostly
been "not really - rip it first". VLC/Kodi with `libmmbd` play a disc only from a drive in the
same device. discstream closes that gap: the drive sits in the NAS, any Kodi in the LAN plays the
disc, menus included. It took a lot of trial and error to get there (drive seeking during BD-J
menu start-up, drive speed, Dolby Vision profile 7 flicker, Java menus on Android); the result is
here so the next person does not have to start from zero.

## How it works

[docs/how-it-works.md](docs/how-it-works.md), questions: [docs/faq.md](docs/faq.md), for AI
assistants: [llms.txt](llms.txt). The short version: the container mounts the disc,
opens it with MakeMKV's `libmmbd` and offers the disc's file tree through a FUSE filesystem over
Samba. Every read from Kodi is served from the cache; a missing piece is read from the disc and
decrypted on the spot. While a stream plays, a background reader keeps the buffer filled. While a
disc menu starts up, the reader pauses, so the drive does not seek back and forth.

## Status

First public release (0.1.0). The reading engine, buffer and speed control come from a setup in
daily use (LG BU40N, TrueNAS SCALE, Fire TV Cube 3 over Ethernet, UHD discs with BD-J menus and
Dolby Vision). This packaged, generic version is new: it has automated tests and a verified image
build, but has not yet run on many systems. One drive per container. Reports and pull requests are
welcome.

**About how this was made:** discstream (code, docs and the Kodi patches) was developed with the help of an AI assistant (Claude). It was not just generated and published: every part was checked by a human for function on real hardware - UHD Blu-rays with BD-J menus and Dolby Vision profile 7 on a Fire TV Cube 3 with an LG BU40N drive on a TrueNAS NAS, plus automated tests.

## Legal

This software is a playback tool for discs you own. It contains no decryption keys and no MakeMKV
code; MakeMKV is downloaded by you when you build the image and is used under its own license.
The laws on circumventing copy protection differ between countries (e.g. § 95a UrhG in Germany,
DMCA §1201 in the US). Check yours before you use it. No warranty, see [LICENSE](LICENSE).

## Credits

- [MakeMKV](https://www.makemkv.com/) (GuinpinSoft) - `libmmbd` does the decryption
- [jlesage/docker-makemkv](https://github.com/jlesage/docker-makemkv) - MakeMKV in Docker
- [fandangos/Kodi-HDR-Edition](https://github.com/fandangos/Kodi-HDR-Edition) - Kodi for Android with
  Blu-ray menus (BD-J) and Dolby Vision profile 7 conversion
- libbluray, libdvdread / libdvdcss (VideoLAN), fusepy, Samba

License: GPL-2.0-or-later
