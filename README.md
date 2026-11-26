# LocalDrop

Send files from your phone to your PC over your local network. No internet, no cloud, no account.

1. Start LocalDrop on the PC.
2. Connect the phone to the same Wi-Fi / hotspot.
3. Scan the QR code, pick files, tap **Send to PC**.

Files go to `Desktop/LocalDrop` by default (change it with **Browse folder**; the choice is remembered).

## Run from source

    pip install -r requirements.txt
    python main.py

## Build real software (installer / AppImage)

    pip install -r requirements-build.txt
    python build.py

| OS | Output in `release/` |
|----|----------------------|
| Windows | `LocalDrop-Setup-<ver>.exe` (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)), plus a portable `.zip` |
| Linux | `LocalDrop-<ver>-<arch>.AppImage` (needs [appimagetool](https://github.com/AppImage/appimagetool/releases) on PATH), plus a `.tar.gz` with `install.sh` |

PyInstaller can't cross-compile, so build on each OS. Pushing a tag like `v1.2.0` (or running the workflow by hand)
makes GitHub Actions build both and attach them as downloadable artifacts. For Linux builds, use an older
distro (the workflow uses Ubuntu 22.04) so the binary runs on more systems.

Your own icon: put `icon.png` and `icon.ico` in `assets/` before building.

## Security model

- Random 160-bit token in the QR code, new on every launch.
- Only private / local-network client addresses are accepted.
- First upload from a new device asks you to **Allow** or **Block** (can be switched off in the app).
- Uploads only: nothing on your PC can be listed or downloaded.
- Program/script file types (`.exe`, `.bat`, `.js`, `.ps1`, ...) are refused. Edit `BLOCKED_EXTENSIONS` in `main.py` to change this.
- Not included: HTTPS. Traffic is plain HTTP, so use it on your own hotspot or home Wi-Fi, not on public networks.

## Troubleshooting

- **Phone can't connect (Windows):**
  - During setup, keep **"Also allow on Public networks (needed for most phone hotspots)"** checked. Windows often marks phone hotspots and new Wi-Fi networks as *Public*.
  - If you skipped it (or dismissed a Windows Firewall prompt), LocalDrop will show a firewall banner with an **Allow on this network** button, or you can switch the Wi-Fi profile to *Private* in **Settings > Network & internet**.
- **Multiple network adapters / VPN / Windows Mobile Hotspot:** if your PC has a VPN, WSL/Hyper-V, or VirtualBox, use the **Address** dropdown in panel 02 (or click **Refresh address**) to switch to your Wi-Fi or Windows Mobile Hotspot (`192.168.137.1`) address.
- **Self-diagnosis:** click **Test connection** to verify both `127.0.0.1` and the selected LAN IP from the PC, and check **Last request seen** to tell whether your phone's packets are reaching the PC at all.
- **Phone-side checks:** turn off any VPN on the phone, disable Android's *"Switch to mobile data automatically"* (or briefly disable mobile data on no-internet hotspots), keep `http://` instead of `https://`, and avoid office/hotel Wi-Fi with AP/client isolation.
- **Phone can't connect (Linux):** `sudo ufw allow 5000:5019/tcp` (or `sudo firewall-cmd --add-port=5000-5019/tcp` for `firewalld`).
- **Windows "protected your PC" (SmartScreen):** the app is unsigned. Click *More info* > *Run anyway*.
- **Log file:** `%APPDATA%\LocalDrop\localdrop.log` (Windows) or `~/.config/LocalDrop/localdrop.log` (Linux).

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes (latest: **1.2.1**).

## License

PyQt5 is GPL-licensed, so release LocalDrop under **GPLv3** (add a `LICENSE` file with the GPLv3 text).
