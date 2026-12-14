# Kodi patches

**Most people do not need these.** discstream works with any Kodi; without a special build you
get the main movie in full quality. You only need this folder if you want **BD-J disc menus and
Dolby Vision on an Android box** (tested: Fire TV Cube 3rd gen) and see one of these problems:

| Symptom | Fix |
|---|---|
| Dolby Vision drops out / black flash with DV logo on some profile 7 UHD discs | `0001` DoVi patch |
| On some BD-J discs, OK during the film goes to an invisible menu instead of the OSD | `0002` |
| Kodi's lists scroll with small jerks | `0002` |
| BD-J menus react slowly | `patch-xint.py` (binary, root) |

The patches are for fandangos' Kodi Blu-ray Menu Edition for Android
([Kodi-HDR-Edition](https://github.com/fandangos/Kodi-HDR-Edition)):

| Folder | Applies to |
|---|---|
| `./0001-*.patch`, `./0002-*.patch` | release `android-bluray-menu-2026-v4` (Kodi 22 Beta 1) - **tested** on a Fire TV Cube 3 |
| `current-branch/` | branch `android-bluray-disc-menus` as of commit `a1cade7` (Nov 2026) - same changes, rebased, built by nobody yet |

They have also been offered to fandangos as pull requests ([#25](https://github.com/fandangos/Kodi-HDR-Edition/pull/25) Dolby Vision, [#26](https://github.com/fandangos/Kodi-HDR-Edition/pull/26) menu state / frame clock); if they are merged, a current release
of his build already contains them and you need nothing from here.

How to apply and build: [../docs/kodi-build.md](../docs/kodi-build.md). What they change:
[../docs/dolby-vision.md](../docs/dolby-vision.md).

Kodi is GPL-2.0-or-later; so are these patches.
