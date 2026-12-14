# Kodi patches

For fandangos' Kodi Blu-ray Menu Edition for Android (Kodi 22 Beta 1, release
`android-bluray-menu-2026-v4`). What they fix and how to build: [../docs/dolby-vision.md](../docs/dolby-vision.md),
[../docs/kodi-build.md](../docs/kodi-build.md).

| File | |
|---|---|
| `0001-dovi-p7-rpu-pairing-and-carry-forward.patch` | Dolby Vision profile 7: no more DV dropouts/flicker from frames without RPU |
| `0002-bdj-menu-state-and-gui-frame-clock.patch` | correct "menu visible" state on BD-J discs; smooth GUI frame clock |
| `patch-xint.py` | binary patch for `libkodi.so`: JIT for the BD-J Java VM (faster menus), needs root |

Kodi is GPL-2.0-or-later; so are these patches.
