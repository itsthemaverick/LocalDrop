# LocalDrop V1

A local-network file transfer desktop app. The desktop runs a Flask server and displays a QR code in a PyQt5 window.

## Windows
1. Install Python 3 (enable "Add Python to PATH").
2. Double-click `run_windows.bat`.
3. On first launch, the script creates `.venv` and installs dependencies.
4. Connect your phone to the same Wi-Fi hotspot as the PC.
5. Scan the QR code displayed in the desktop app.

## Linux
1. Install Python 3, pip, venv support, and the Qt system libraries required by your distribution.
2. Make the launcher executable: `chmod +x run_linux.sh`
3. Run `./run_linux.sh`.
4. Connect your phone to the same Wi-Fi network and scan the QR code.

On Debian/Ubuntu, if venv support is missing, install `python3-venv`. If the PyQt5 window cannot initialize due to missing Qt/X11 libraries, install your distribution's PyQt5/Qt runtime packages.

## Features
- Choose the receiving folder through the desktop file manager.
- QR code and local URL generated automatically.
- Copy URL or open the upload page on the desktop.
- Flask server runs in the background while the desktop window is open.
- Multiple-file uploads and browser upload progress.
- Access token required for the upload page and upload endpoint.
- Duplicate filenames are saved with a numbered suffix.
- 1 GB maximum per upload request.

## Network and safety notes
- Both devices must be connected to the same local Wi-Fi/hotspot.
- The app listens on port 5000 on all network interfaces.
- Allow Python through the firewall only on trusted Private networks.
- Do not port-forward port 5000 to the internet or share your QR code publicly.
- Closing the desktop window stops the local server.
- This is a V1 prototype, not a hardened public-facing file server.

## V1.1 polish
- Desktop window opens maximized with a larger 360 px QR display.
- Desktop shows a live list of the latest 30 received files.
- Each saved file triggers a Windows/Linux system-tray notification when the desktop environment supports tray notifications.
- Phone page has a custom file picker, drag-and-drop area, cleaner styling, upload progress, and a separate success notice for each received file.
