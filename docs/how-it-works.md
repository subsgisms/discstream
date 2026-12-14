# How it works

## Inserting a disc

1. The service polls the drive (`CDROM_DRIVE_STATUS`). A disc → it is mounted read-only (UDF).
2. The navigation files (`index.bdmv`, `MovieObject.bdmv`, playlists; on DVD the IFOs) are hashed:
   that is the **disc id** (`disc-1a2b3c4d5e`). The same disc always gets the same id, so its path
   in Kodi stays the same (resume points work) and its cache folder is reused.
3. The longest playlist up to 4 h is the **main movie** (discs with obfuscated playlists carry
   fake playlists of 10+ hours).
4. MakeMKV's `libmmbd` opens the disc through the libaacs API (`aacs_open2`). That takes most of
   the start time for a UHD (15-25 s).
5. State `ready`: the Kodi add-on asks and opens either `smb://<ip>/live/<id>/BDMV/index.bdmv`
   (disc menu) or `.../BDMV/PLAYLIST/<main>.mpls` (main movie).

## Reading

The disc's file tree is offered by a FUSE filesystem (`/live/<id>/...`) and shared read-only by
Samba. Behind each file is a **sparse file in the cache** and a chunk map (1 chunk = 170 AACS
units ≈ 1 MB).

- **Kodi reads a range that is cached** → served from the SSD.
- **Kodi reads a range that is not cached** → those chunks are read from the disc, decrypted
  (`aacs_decrypt_unit`, then the copy-permission bits are cleared like MakeMKV does) and written
  to the cache, then served. This is the *demand read*.
- **While a stream plays** a background reader fills the cache ahead of the playback position up
  to `DS_READ_AHEAD_MB`. The drive reads one place at a time, so it streams sequentially.
- **While a disc menu starts** (BD-J: the Java VM loads its classes, the menu reads several small
  clips) the background reader is held back: read-ahead would make the drive seek between the
  menu's files and the film. The hold ends when the add-on reports a stable menu or film, at the
  latest after `DS_MENU_HOLD_S`. The files the menu needed are remembered; if they are all cached
  on the next insert, there is no hold at all.
- Paused: the reader keeps filling the buffer at full speed.

AACS data is hidden from Kodi: Kodi treats a Blu-ray folder with an `AACS` directory as
encrypted.

## Drive speed

The drive is set with the MMC command *SET STREAMING*. While a film plays:

- buffer below `DS_REFILL_LOW_MB` → `DS_SPEED_REFILL_X` (default 4x ≈ 140 Mbit/s),
- buffer above `DS_REFILL_HIGH_MB` → `DS_SPEED_QUIET_X` (2x ≈ 70 Mbit/s, quiet),
- menu idle → minimum speed, plus a tiny read every few seconds so the drive does not spin down,
- paused, seeking, nothing playing → drive default (full speed).

UHD video peaks above 100 Mbit/s, so 2x alone would not keep up during peaks; the buffer covers
them and is refilled at 4x. Measured with an LG BU40N: 2x ≈ 63-72, 4x ≈ 139-149,
full ≈ 206-212 Mbit/s.

## Status API

`GET /api/status` (JSON), `GET /` (same, as a page), `POST /api/player` (heartbeat from Kodi:
file, speed, time, whether the menu/film is stable), `POST /api/eject`.

`buffer.video_mbit` is the real stream bitrate where Kodi reads, from the 27 MHz arrival
timestamps of the BD transport stream packets (video + audio).

## Cache

`DS_CACHE_MAX_GB` limits the cache. When a new disc is opened, the least recently used disc
folders are removed until the cache is below the limit. Usage is counted in real blocks (the
files are sparse). Only what was played is ever cached.
