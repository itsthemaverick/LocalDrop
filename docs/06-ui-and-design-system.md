# User Interface and Design System

This document details LocalDrop's desktop (PyQt5) and mobile browser (`templates/index.html`) visual design, shared color tokens, layout structure, responsive behavior, and the verified screenshot gallery.

---

## 1. Shared Design System & Visual Consistency

LocalDrop deliberately aligns its desktop QSS stylesheet ([`STYLESHEET`](../main.py#L538-L742)) and mobile web CSS ([templates/index.html](../templates/index.html#L10-L362)) around the same dark palette, typography weights, corner radii, and status feedback language.

### Color Palette

| Role | Hex Token | Desktop Usage (`main.py`) | Mobile Web Usage (`index.html`) |
|---|---|---|---|
| **App canvas** | `#101010` | `QWidget` root background | `body` background |
| **Card / panel surface** | `#1b1b1b` | `QFrame#panel` | `.card` |
| **Inset surface** | `#151515` | `#value`, `#url`, `#empty`, `QComboBox`, `#sharedList::item`, `#tipsBox` | `.dropzone`, `.shared-empty`, `.shared-item` |
| **Panel & field border** | `#343434` | `QFrame#panel`, `#value`, `#url`, `QComboBox` | `.card`, `.shared-item` |
| **Primary accent** | `#e63946` | `#brand`, `#section`, primary `QPushButton`, checked checkbox | `.brand`, `.eyebrow`, `.tab.active`, `.send`, `.download-btn`, `.bar` |
| **Primary hover / pressed** | `#c92e3b` / `#a92330` | `QPushButton:hover` / `:pressed` | — |
| **Secondary button** | `#292929` (border `#555555`) | `#secondary`, `#compactSecondary` | `.choose`, `.refresh-btn` |
| **Success surface / text** | `#15231b` / `#315b43` / `#65d99a` / `#8ce0ac` | `#status` pill, `#testOk`, `QListWidget::item` | `.badge`, `.status.success`, `.notice` |
| **Alert / error surface** | `#26181a` / `#6e2c32` / `#ff9aa2` / `#ff7777` | `#alertBanner`, `#alertText` | `.status.error` |
| **Primary / muted text** | `#f5f5f5` / `#aaaaaa` / `#999999` / `#666666` | Body text, `#tagline`, `#caption`, `#footer` | Body text, `.subtitle`, `.hint`, `.footer` |

### Typography, Spacing, and Radii
- **Font stack:** `"Segoe UI", Arial` (`14px` base) on desktop; `system-ui, -apple-system, "Segoe UI", sans-serif` on mobile; `Consolas, "Courier New", monospace` (`12px`) for `#url`.
- **Brand title:** `38px`, weight `800`/`850`, `-1.5px` letter spacing (via `spaced(brand, -1.5)` on desktop to match CSS `letter-spacing: -1.5px`).
- **Section eyebrows:** `12px`, uppercase, `#e63946`, weight `800`, `+1.6px` letter spacing.
- **Radii:** `20px` cards, `15px` dropzone / QR frame, `10px`–`12px` buttons and list items, `9px`–`12px` status pills/tabs.

---

## 2. Desktop Interface (`LocalDropWindow`)

The desktop window (`min(1180, 92% screen width)` × `min(780, 92% screen height)`) uses a two-column layout (`6:5` stretch ratio) inside a top header and bottom attribution footer:

- **Header:** `LocalDrop` wordmark + `PRIVATE NETWORK FILE TRANSFER` tagline on the left; live status pill (`● SERVER RUNNING`, `● FILE RECEIVED`, `● SHARED N FILE(S)`, `● FILE SENT TO PHONE`, `● SERVER ERROR`) on the right.
- **Left Column (File Workflows):**
  - `01 / STORAGE DESTINATION`: Selectable path box (`#value`) showing the active `receive_dir` and a **Browse folder** button calling `QFileDialog.getExistingDirectory`.
  - `03 / SEND TO PHONE`: **Add files to send**, **Remove**, and **Clear** controls over a `QListWidget#sharedList` (supports drag-and-drop onto the window via `dragEnterEvent`/`dropEvent`).
  - `04 / RECEIVED FILES`: Live feed prepending the latest 30 received filenames in green `.notice`-style rows, plus OS system-tray toast notifications (`QSystemTrayIcon.showMessage`) when supported.
- **Right Column (`02 / CONNECT YOUR DEVICE`):**
  - Scrollable `QScrollArea` holding optional firewall/error banner (`#alertBanner` with **Allow on this network** and **Network settings**), custom-painted `QRWidget` (white rounded square scaling between `130px` and `420px`), conditional **Address** `QComboBox` (shown when >1 usable IPv4 candidate exists), selectable URL box, **Open upload page**, **Copy URL**, **Refresh address**, **Test connection**, `Last request seen` line, collapsible **Can't open the page on your phone?** guide, and the **"Ask me before allowing a new device"** checkbox.
- **Footer:** Version, local-network guarantee, and clickable `github.com/itsthemaverick` attribution link.

---

## 3. Mobile Browser Interface (`templates/index.html`)

- **Layout:** Centered single-column `.container` (`max-width: 520px`, `24px` body padding) adapted cleanly for narrow phone viewports.
- **Two-Tab Switcher:** Accessible `role="tablist"` toggling between **Send to PC** and **Receive from PC** (with a live green count badge `#sharedBadge` updated by 3.5-second `fetch('/shared/' + tokenParam)` polling whenever `!document.hidden`).
- **Send to PC Panel:** Dashed `.dropzone` supporting drag-and-drop and a visually hidden `<input type="file" id="files" multiple>` triggered by a custom `+ Choose files` `<label>`, file-count/name summary (`#selectedFiles`), primary **Send to PC** button, animated progress bar (`#progressSection`), `aria-live="polite"` status text, and per-file `.notice` confirmation cards.
- **Receive from PC Panel:** **Refresh** button and `.shared-list` rendering each shared PC item with filename, formatted size, and one-tap `Download` anchor (`download` attribute).

---

## 4. Complete Screenshot Gallery

### Desktop Main Window
![LocalDrop desktop main window showing storage destination, Send to Phone file list, empty Received Files panel, QR code, and github.com/itsthemaverick footer](assets/screenshots/desktop-main-window.png)  
*Figure 1: Main LocalDrop desktop window (`v0.4.0`) with a shared file queued in `03 / SEND TO PHONE` and QR pairing panel in `02 / CONNECT YOUR DEVICE` (URL redacted for privacy).*

### Desktop File Received Activity
![LocalDrop desktop window after receiving meeting_notes.pdf and sunset_photo.jpg with FILE RECEIVED status pill](assets/screenshots/desktop-file-received.png)  
*Figure 2: Desktop window after receiving two files via local HTTP upload, showing green confirmation rows in `04 / RECEIVED FILES` and the updated `● FILE RECEIVED` header pill.*

### Mobile Landing Page (Physical Android Phone, No Internet)
![LocalDrop mobile landing page on Android Chrome showing No internet connection banner, Send to PC tab, and Receive from PC badge](assets/screenshots/mobile-homepage.jpg)  
*Figure 3: Actual mobile landing page captured on Android while connected to a hotspot with no internet access (URL bar IP masked).*

### Mobile File Selection
![LocalDrop mobile web UI showing two selected files ready to upload](assets/screenshots/mobile-file-selection.png)  
*Figure 4: Mobile viewport (`390×844`) displaying `2 files selected · vacation_photo.jpg, field_report.pdf` inside the custom dropzone.*

### Mobile Upload Progress
![LocalDrop mobile web UI showing active XHR upload progress bar at 26%](assets/screenshots/mobile-upload-progress.png)  
*Figure 5: Live `XMLHttpRequest` upload progress state (`26%`) with the disabled `Sending files...` button and animated progress bar.*

### Mobile Upload Success
![LocalDrop mobile web UI showing 100% completion and two green received file notices](assets/screenshots/mobile-upload-success.png)  
*Figure 6: Completed transfer state showing `Successfully received 2 file(s) on your PC.` and individual confirmation notices.*

### Mobile Receive from PC Tab (Physical Android Phone)
![LocalDrop mobile Receive from PC tab on Android showing pfp.jpg available to download](assets/screenshots/mobile-receive-tab.jpg)  
*Figure 7: `Receive from PC` tab on Android listing a shared PC file (`pfp.jpg`, `700.9 KB`) with a one-tap **Download** button.*

### Workflow Demonstration GIF
![Animated demonstration showing Desktop QR window, mobile selection, upload progress, upload success, and desktop received list](assets/demos/localdrop-workflow.gif)  
*Figure 8: End-to-end transfer sequence assembled from real desktop and mobile captures.*

---

## 5. Remaining Manual Capture Checklist

The following two screens require interactive native OS / installer windows and remain uncaptured in this repository (also listed in [open-items.md](open-items.md)):

| Target File | Exact Screen & State Needed | Suggested Capture Method |
|---|---|---|
| `docs/assets/screenshots/desktop-folder-selection.png` | Desktop window with native OS folder picker dialog open from clicking **Browse folder** (ensure no personal username appears in path) | Run `python main.py`, click **Browse folder**, capture window + dialog (`Win+Shift+S`), crop cleanly |
| `docs/assets/screenshots/windows-installer.png` | Inno Setup wizard (`LocalDrop-Setup-0.4.0.exe`) on the **Select Additional Tasks** screen showing the checked **"Also allow on Public networks"** task | Launch `release/LocalDrop-Setup-0.4.0.exe` on Windows, advance to Tasks step, capture dialog |

---

**Next:** [Build & Packaging](07-build-and-packaging.md) · [Open Items](open-items.md)  
**Related code:** [main.py](../main.py#L538-L1457) · [templates/index.html](../templates/index.html)
