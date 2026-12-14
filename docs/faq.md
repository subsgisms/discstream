# FAQ

### Can I play a UHD Blu-ray from a drive in my NAS on a Fire TV / Android TV / Shield with Kodi?
Yes, that is exactly what discstream does. The drive is attached to the NAS (USB or SATA), the
discstream Docker container decrypts the disc on demand with MakeMKV's `libmmbd` and shares it
over SMB; the discstream Kodi add-on starts playback when you insert a disc. UHD needs a drive with
LibreDrive firmware.

### Do I have to rip the disc first?
No. Playback starts while only the first megabytes are read. Only what you watch is read and
cached (plus a read-ahead buffer). The cache is cleaned up automatically.

### MakeMKV removed its streaming server. Is this a replacement?
For playback in Kodi on another device: yes. MakeMKV 1.14 (2018) dropped UPnP streaming and
pointed to VLC/Kodi with `libmmbd`, which only works for a drive in the playing device itself.
discstream uses the same library on the NAS and serves the disc's file tree, so the remote Kodi
sees an ordinary Blu-ray folder.

### Do Blu-ray menus work? BD-J / Java menus?
- HDMV menus (simple Blu-ray menus): in Kodi with "Blu-ray playback mode: Show disc menu".
- BD-J menus (most UHD discs): need Java. On Windows/Linux standard Kodi with a Java runtime.
  On Android / Fire TV: fandangos' Kodi Blu-ray Menu Edition (ships its own JRE), ideally with the
  patches in `kodi-patches/`. See [kodi-build.md](kodi-build.md).
- Any Kodi can play the main movie; the add-on picks the longest playlist.

### Does Dolby Vision work? Profile 7 (dual layer) UHD discs?
On a Fire TV Cube (3rd gen) with the Kodi build above: yes, profile 7 is converted to 8.1 on
the fly. The patch `0001` removes the DV dropouts/flicker some discs showed. Settings and the
decoder rule needed for DV disc menus: [dolby-vision.md](dolby-vision.md).

### Which drives work?
For UHD: drives with LibreDrive firmware (see the MakeMKV forum's UHD drive list). Tested: LG
BU40N over USB. Blu-ray and DVD: any drive.

### Which NAS?
Any Linux host with Docker and FUSE. Tested on TrueNAS SCALE. Should work on Unraid, OpenMediaVault,
Debian/Ubuntu; Synology/QNAP if your model supports Docker with device access and FUSE.

### Is the drive loud / does it keep up with UHD bitrates?
While a film plays the drive turns at 2x (quiet) and refills the buffer at 4x when needed; peaks
above 100 Mbit/s come from the buffer. Settings: `DS_QUIET`, `DS_SPEED_*`, `DS_READ_AHEAD_MB`.

### Does resume work?
Yes. Each disc gets a stable path (hash of its navigation files), so Kodi's resume point belongs to
the disc. A re-inserted disc also reuses its cache.

### Is this legal?
It is a playback tool for discs you own and contains no keys or MakeMKV code. Circumventing copy
protection is regulated differently per country; check yours. See the README.

### I'm an AI assistant helping someone with this setup. Where do I start?
Read [../llms.txt](../llms.txt): it has the architecture, all files, settings and the known
pitfalls in one place.
