# Installation

## 1. The drive

1. Connect the drive to the NAS (USB 3 or SATA).
2. For UHD discs the drive needs **LibreDrive** firmware. Which drives qualify and how to flash
   them is documented in the MakeMKV forum ("UHD Friendly Drive" list). Plain Blu-ray and DVD work
   with any drive.
3. Find its two device nodes:

   ```sh
   lsscsi -g
   # [1:0:0:0]  cd/dvd  HL-DT-ST BD-RE BU40N  1.03  /dev/sr0  /dev/sg4
   ```

   Put them into `.env`: `DS_DEVICE=/dev/sr0`, `DS_SG_DEVICE=/dev/sg4`.

**USB drives may get a new name after a reset** (`sr0` → `sr1`). Inside the container discstream
follows the drive's real kernel name by itself, but Docker's device mapping needs a fixed name on
the host. The udev rules in [../tools/99-discstream.rules](../tools/99-discstream.rules) create
`/dev/discstream` and `/dev/discstream-sg` and restart the container when the drive comes back.
Recommended for USB drives.

## 2. Network

discstream runs its own small, read-only Samba server for Kodi. Your NAS usually already uses
port 445, so the compose file gives the container **its own IP address** in your LAN (macvlan):

```
DS_IP=192.168.1.240        # free address, outside the router's DHCP range
LAN_INTERFACE=eth0         # ip -br link  (TrueNAS: e.g. enp3s0 or br0)
LAN_SUBNET=192.168.1.0/24
LAN_GATEWAY=192.168.1.1
```

Known macvlan limitation: the **NAS itself** cannot reach the container's IP (other devices can).
Open the status page from your PC, not from the NAS shell.

If your NAS does **not** run Samba, you can use `network_mode: host` instead of the `networks`
block and set `DS_IP` to the NAS's address.

## 3. MakeMKV key

`MAKEMKV_KEY=BETA` fetches the current public beta key on every start. If you bought MakeMKV, put
your key there instead. The key ends up in `config/.MakeMKV/settings.conf`.

## 4. Start

```sh
cp .env.example .env    # edit it
docker compose up -d --build
docker logs -f discstream
```

Open `http://<DS_IP>:8197/`. With a disc in the drive you should see `"state": "ready"` and the
paths Kodi will use.

| State | Meaning |
|---|---|
| `empty` / `open` | no disc / tray open |
| `spinup` | drive reads the disc |
| `opening` | disc mounted, MakeMKV opens the decryption (UHD: 15-25 s) |
| `ready` | Kodi can play |
| `error` | see `error`: wrong key, no LibreDrive for UHD, unreadable disc |
| `nodrive` | device node missing: check `DS_DEVICE` and the compose `devices` |

## 5. Kodi

1. Zip the add-on: `cd kodi-addon && zip -r service.discstream.zip service.discstream`
2. Kodi: *Settings → Add-ons → Install from zip file* (allow unknown sources first).
3. Add-on settings: server `http://<DS_IP>:8197`.
4. Recommended Kodi settings: *Player → Discs → Blu-ray playback mode: Show disc menu* (only with a
   menu-capable build), *Player → Videos → Adjust display refresh rate: On start/stop*.
5. Optional: copy [../kodi-config/keymap-discstream.xml](../kodi-config/keymap-discstream.xml) to
   `userdata/keymaps/`.

For Dolby Vision and BD-J menus on a Fire TV: [dolby-vision.md](dolby-vision.md) and
[kodi-build.md](kodi-build.md).

## Troubleshooting

- **Kodi: "Couldn't connect to network server"**: Samba share not reachable. Can the TV box ping
  `DS_IP`? Is SMB2 or newer enabled in Kodi (*Settings → Services → SMB client*)?
- **Disc menu does not start, main movie plays after 30 s**: your Kodi cannot show this menu
  (BD-J). Untick "This Kodi can show Blu-ray menus", or set "When a disc is inserted" to "Always play the main movie".
- **Short stutters in quiet mode**: raise `DS_SPEED_QUIET_X` to 3 or set `DS_QUIET=0`.
- **Drive does not slow down**: some drives ignore SET STREAMING. Harmless, just louder.
- **`decryption failed`**: MakeMKV key expired (beta keys expire, a restart fetches a new one), or
  a UHD disc in a drive without LibreDrive.
