"""LocalDrop - private two-way file transfer between your phone and PC over the local network."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from datetime import datetime
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import sys
import threading
import unicodedata
from pathlib import Path

# Windowed (no-console) builds have no stdout/stderr; make sure nothing crashes on print/log.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

import qrcode
from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.serving import make_server

from PyQt5.QtCore import Qt, pyqtSignal, QObject, QRect, QSize, QStandardPaths, QTimer
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QStyle,
    QSystemTrayIcon, QVBoxLayout, QWidget
)

import netdiag

APP_NAME = "LocalDrop"
APP_VERSION = "0.4.0"

PORT_CANDIDATES = list(range(5000, 5020))   # first free port is used; 0 = let the OS pick
MAX_REQUEST_BYTES = 8 * 1024 * 1024 * 1024  # 8 GB per request
MIN_FREE_BYTES = 50 * 1024 * 1024            # always leave 50 MB free on the disk
APPROVAL_TIMEOUT = 90                        # seconds the phone waits for you to click "Allow"

# Executable / script types are refused so nobody can drop something runnable on your PC.
BLOCKED_EXTENSIONS = {
    ".exe", ".msi", ".msp", ".bat", ".cmd", ".com", ".scr", ".pif", ".cpl",
    ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
    ".lnk", ".reg", ".jar", ".dll", ".appimage", ".desktop",
}


# ----------------------------------------------------------------------------
# Paths, settings, logging
# ----------------------------------------------------------------------------

def resource_path(relative: str) -> Path:
    """Locate bundled files both from source and from a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def config_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME


CONFIG_DIR = config_dir()
SETTINGS_FILE = CONFIG_DIR / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**updates) -> None:
    data = load_settings()
    data.update(updates)
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def setup_logging() -> None:
    # Werkzeug logs every request line (including the secret token) at INFO level.
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=CONFIG_DIR / "localdrop.log",
            level=logging.WARNING,
            format="%(asctime)s %(levelname)s %(message)s",
        )
    except OSError:
        pass


def default_receive_dir() -> Path:
    # Qt resolves the real Desktop folder (including OneDrive-redirected ones).
    desktop = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    base = Path(desktop) if desktop else Path.home() / "Desktop"
    if not base.exists():
        base = Path.home()
    return base / "LocalDrop"


def resolve_receive_dir() -> Path:
    candidates = []
    saved = load_settings().get("receive_dir")
    if saved:
        candidates.append(Path(saved))
    candidates += [default_receive_dir(), Path.home() / "LocalDrop"]
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            continue
    return Path.cwd()


# ----------------------------------------------------------------------------
# Flask server
# ----------------------------------------------------------------------------

TOKEN = secrets.token_urlsafe(20)
SELF_TEST_NONCE = secrets.token_hex(16)

app = Flask(__name__, template_folder=str(resource_path("templates")))
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
app.config["UPLOAD_FOLDER"] = resolve_receive_dir()


class UploadSignals(QObject):
    received = pyqtSignal(str)
    sent = pyqtSignal(str)
    approval_requested = pyqtSignal(str)
    request_seen = pyqtSignal(str, str, str)
    env_probed = pyqtSignal(object, object)
    self_test_done = pyqtSignal(object)
    server_error = pyqtSignal(str)


upload_signals = UploadSignals()


def format_size(num_bytes: int) -> str:
    """Format a byte count into a short human-readable string."""
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


@dataclass
class SharedFile:
    file_id: str
    path: Path
    name: str
    size: int


class SharedFiles:
    """Thread-safe registry of PC files/documents explicitly shared for the phone to download."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, SharedFile] = {}

    def add(self, paths: list[str | Path]) -> list[SharedFile]:
        added: list[SharedFile] = []
        with self._lock:
            existing_paths = {item.path: item for item in self._items.values()}
            for raw in paths:
                try:
                    resolved = Path(raw).resolve()
                    if not resolved.is_file() or not os.access(resolved, os.R_OK):
                        continue
                    size = resolved.stat().st_size
                except OSError:
                    continue

                if resolved in existing_paths:
                    existing_paths[resolved].size = size
                    continue

                file_id = secrets.token_urlsafe(8)
                item = SharedFile(file_id=file_id, path=resolved, name=resolved.name, size=size)
                self._items[file_id] = item
                existing_paths[resolved] = item
                added.append(item)
        return added

    def remove(self, file_id: str) -> bool:
        with self._lock:
            return self._items.pop(file_id, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def get(self, file_id: str) -> SharedFile | None:
        with self._lock:
            item = self._items.get(file_id)
            if item is None:
                return None
            try:
                if not item.path.is_file():
                    self._items.pop(file_id, None)
                    return None
                item.size = item.path.stat().st_size
            except OSError:
                self._items.pop(file_id, None)
                return None
            return item

    def list_items(self) -> list[SharedFile]:
        live: list[SharedFile] = []
        stale: list[str] = []
        with self._lock:
            for file_id, item in self._items.items():
                try:
                    if item.path.is_file():
                        item.size = item.path.stat().st_size
                        live.append(item)
                    else:
                        stale.append(file_id)
                except OSError:
                    stale.append(file_id)
            for file_id in stale:
                self._items.pop(file_id, None)
        return live

    def to_public_list(self) -> list[dict]:
        return [
            {
                "id": item.file_id,
                "name": item.name,
                "size": item.size,
                "size_label": format_size(item.size),
            }
            for item in self.list_items()
        ]


shared_files = SharedFiles()


class RequestTracker:
    """Thread-safe record of the most recent inbound HTTP request (never stores the token)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.last_ip: str | None = None
        self.last_time: str | None = None
        self.last_outcome: str | None = None

    def record(self, ip: str, outcome: str, when: str | None = None) -> tuple[str, str, str]:
        ts = when or datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.last_ip = ip
            self.last_time = ts
            self.last_outcome = outcome
        return ip, ts, outcome

    def snapshot(self) -> tuple[str | None, str | None, str | None]:
        with self._lock:
            return self.last_ip, self.last_time, self.last_outcome


request_tracker = RequestTracker()


class DeviceApprovals:
    """Remembers which devices (by IP) the PC owner allowed during this session."""

    def __init__(self):
        self.enabled = True
        self._lock = threading.Lock()
        self._approved: set[str] = set()
        self._pending: dict[str, threading.Event] = {}

    def check(self, ip: str) -> bool:
        if not self.enabled:
            return True
        with self._lock:
            if ip in self._approved:
                return True
            event = self._pending.get(ip)
            owner = event is None
            if owner:
                event = threading.Event()
                self._pending[ip] = event
        if owner:
            upload_signals.approval_requested.emit(ip)
        event.wait(timeout=APPROVAL_TIMEOUT)
        with self._lock:
            return ip in self._approved

    def resolve(self, ip: str, allowed: bool) -> None:
        with self._lock:
            if allowed:
                self._approved.add(ip)
            event = self._pending.pop(ip, None)
        if event:
            event.set()

    def release_all(self) -> None:
        with self._lock:
            events = list(self._pending.values())
            self._pending.clear()
        for event in events:
            event.set()


approvals = DeviceApprovals()


def get_local_ip() -> str:
    """Find the best IPv4 address used for LAN/hotspot traffic; internet is not required."""
    return netdiag.select_best_ip()


_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def is_local_client(address: str) -> bool:
    """Only accept connections coming from private / local-network addresses."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip in _CGNAT


def authorized(token: str) -> bool:
    return secrets.compare_digest(token or "", TOKEN)


_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def safe_filename(name: str) -> str:
    """Make an uploaded name safe on Windows and Linux while keeping non-English letters."""
    name = unicodedata.normalize("NFC", name or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = _ILLEGAL_CHARS.sub("_", name).strip().rstrip(". ").lstrip(".")
    path = Path(name)
    stem, suffix = path.stem, path.suffix[:20]
    if stem.upper() in _RESERVED_NAMES:
        stem = "_" + stem
    while len(stem.encode("utf-8")) > 200:
        stem = stem[:-1]
    result = f"{stem}{suffix}".strip()
    return result or f"file_{secrets.token_hex(3)}"


def is_blocked(filename: str) -> bool:
    return Path(filename).suffix.lower() in BLOCKED_EXTENSIONS


def reserve_destination(folder: Path, filename: str) -> Path:
    """Atomically claim a unique file name (safe with parallel uploads)."""
    path = Path(filename)
    stem, suffix = path.stem, path.suffix
    counter = 0
    while True:
        name = filename if counter == 0 else f"{stem}_{counter}{suffix}"
        candidate = folder / name
        try:
            with open(candidate, "xb"):
                pass
            return candidate
        except FileExistsError:
            counter += 1


def _is_internal_self_test() -> bool:
    return (
        bool(SELF_TEST_NONCE)
        and request.headers.get("X-LocalDrop-SelfTest") == SELF_TEST_NONCE
        and is_local_client(request.remote_addr or "")
    )


def _record_inbound_request(outcome: str) -> None:
    if _is_internal_self_test():
        return
    ip, ts, status = request_tracker.record(request.remote_addr or "unknown", outcome)
    upload_signals.request_seen.emit(ip, ts, status)


@app.before_request
def restrict_to_local_network():
    allowed = is_local_client(request.remote_addr or "")
    _record_inbound_request("allowed" if allowed else "blocked (non-local IP)")
    if not allowed:
        return jsonify(error="LocalDrop only accepts connections from your local network."), 403


@app.after_request
def add_security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/")
def home():
    supplied_token = request.args.get("token", "")
    if not authorized(supplied_token):
        _record_inbound_request("denied (bad token)")
        return "LocalDrop: access denied. Scan the QR code shown in the desktop app.", 403
    try:
        return render_template("index.html", token=TOKEN)
    except Exception:
        logging.exception("Failed to render upload template")
        upload_signals.server_error.emit("Could not render upload page template. Check localdrop.log.")
        return "LocalDrop: could not load upload page template. Check localdrop.log on the PC.", 500


@app.route("/upload/<token>", methods=["POST"])
def upload(token):
    if not authorized(token):
        _record_inbound_request("denied (bad token)")
        return jsonify(error="Unauthorized. Scan the current LocalDrop QR code."), 403

    if not approvals.check(request.remote_addr or ""):
        return jsonify(error="The PC owner did not approve this device."), 403

    folder = Path(app.config["UPLOAD_FOLDER"])
    try:
        folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(folder).free
    except OSError:
        return jsonify(error="The receiving folder on the PC is not accessible."), 500

    if (request.content_length or 0) > free - MIN_FREE_BYTES:
        return jsonify(error="Not enough free disk space on the PC."), 507

    if "files" not in request.files:
        return jsonify(error="No files were included in the upload."), 400

    saved, skipped, failed = [], [], []
    for uploaded_file in request.files.getlist("files"):
        if not uploaded_file or not uploaded_file.filename:
            continue

        name = safe_filename(uploaded_file.filename)
        if is_blocked(name):
            skipped.append(name)
            continue

        try:
            final = reserve_destination(folder, name)
            part = final.with_name(final.name + ".part")
            try:
                uploaded_file.save(part)
                os.replace(part, final)
            except BaseException:
                part.unlink(missing_ok=True)
                final.unlink(missing_ok=True)
                raise
        except OSError:
            logging.exception("Could not save %s", name)
            failed.append(name)
            continue

        saved.append(final.name)
        upload_signals.received.emit(final.name)

    if not saved:
        if skipped:
            message = "Blocked for safety (program/script file types): " + ", ".join(skipped)
        elif failed:
            message = "Could not save: " + ", ".join(failed)
        else:
            message = "No valid files were selected."
        return jsonify(error=message, skipped=skipped, failed=failed), 400

    return jsonify(status="success", files=saved, skipped=skipped, failed=failed)


@app.route("/shared/<token>", methods=["GET"])
def list_shared(token):
    if not authorized(token):
        _record_inbound_request("denied (bad token)")
        return jsonify(error="Unauthorized. Scan the current LocalDrop QR code."), 403
    return jsonify(files=shared_files.to_public_list())


@app.route("/download/<token>/<file_id>", methods=["GET"])
def download_shared(token, file_id):
    if not authorized(token):
        _record_inbound_request("denied (bad token)")
        return jsonify(error="Unauthorized. Scan the current LocalDrop QR code."), 403

    if not approvals.check(request.remote_addr or ""):
        return jsonify(error="The PC owner did not approve this device."), 403

    item = shared_files.get(file_id)
    if item is None:
        return jsonify(error="This file is no longer shared from the PC."), 404

    upload_signals.sent.emit(item.name)
    return send_file(item.path, as_attachment=True, download_name=item.name)


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Upload is larger than the request size limit."), 413


# ----------------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------------

STYLESHEET = """
QWidget {
    background: #101010;
    color: #f5f5f5;
    font-family: "Segoe UI", Arial;
    font-size: 14px;
}
/* Labels must never paint their own background */
QLabel { background: transparent; }

QLabel#brand {
    color: #e63946;
    font-size: 38px;
    font-weight: 800;
}
QLabel#tagline { color: #aaaaaa; font-size: 12px; font-weight: 600; }
QLabel#muted   { color: #aaaaaa; }
QLabel#caption { color: #999999; font-size: 11px; font-weight: 600; }
QLabel#footer  { color: #666666; font-size: 11px; }

/* Status pill: same green "notice" look as the web page */
QLabel#status {
    color: #65d99a;
    background: #15231b;
    border: 1px solid #315b43;
    border-radius: 12px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 800;
}

/* Card */
QFrame#panel {
    background: #1b1b1b;
    border: 1px solid #343434;
    border-radius: 20px;
}
QLabel#section {
    color: #e63946;
    font-size: 12px;
    font-weight: 800;
}

/* Inset fields (same as the web dropzone background) */
QLabel#value {
    background: #151515;
    border: 1px solid #343434;
    border-radius: 10px;
    padding: 12px 14px;
    color: #eeeeee;
}
QLabel#url {
    background: #151515;
    border: 1px solid #343434;
    border-radius: 10px;
    padding: 11px 12px;
    color: #cccccc;
    font-family: Consolas, "Courier New", monospace;
    font-size: 12px;
}
QLabel#empty {
    color: #999999;
    background: #151515;
    border: 1.5px dashed #555555;
    border-radius: 15px;
    padding: 12px 16px;
}

/* Buttons: primary = .send, secondary = .choose */
QPushButton {
    background: #e63946;
    color: #ffffff;
    border: 0;
    border-radius: 11px;
    padding: 13px 18px;
    font-weight: 800;
}
QPushButton:hover   { background: #c92e3b; }
QPushButton:pressed { background: #a92330; }
QPushButton#secondary {
    background: #292929;
    border: 1px solid #555555;
    border-radius: 10px;
    font-weight: 700;
}
QPushButton#secondary:hover   { background: #383838; }
QPushButton#secondary:pressed { background: #202020; }
QPushButton#compact {
    background: #e63946;
    color: #ffffff;
    border: 0;
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#compact:hover   { background: #c92e3b; }
QPushButton#compact:pressed { background: #a92330; }
QPushButton#compactSecondary {
    background: #292929;
    color: #f5f5f5;
    border: 1px solid #555555;
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#compactSecondary:hover   { background: #383838; }
QPushButton#compactSecondary:pressed { background: #202020; }
QPushButton#linkToggle {
    background: transparent;
    color: #aaaaaa;
    border: 0;
    padding: 2px 0;
    font-size: 12px;
    font-weight: 700;
    text-align: left;
}
QPushButton#linkToggle:hover { color: #ffffff; }

QComboBox {
    background: #151515;
    border: 1px solid #343434;
    border-radius: 9px;
    padding: 6px 10px;
    color: #eeeeee;
    font-size: 12px;
}
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView {
    background: #1b1b1b;
    border: 1px solid #343434;
    color: #eeeeee;
    selection-background-color: #e63946;
}

QFrame#alertBanner {
    background: #26181a;
    border: 1px solid #6e2c32;
    border-radius: 10px;
}
QLabel#alertText { color: #ff9aa2; font-size: 12px; }

QFrame#testOk {
    background: #15231b;
    border: 1px solid #315b43;
    border-radius: 10px;
}
QLabel#testOkText { color: #8ce0ac; font-size: 12px; }

QFrame#tipsBox {
    background: #151515;
    border: 1px solid #343434;
    border-radius: 10px;
}
QLabel#tipsText { color: #cccccc; font-size: 12px; }

QCheckBox { spacing: 10px; color: #cccccc; background: transparent; }
QCheckBox::indicator {
    width: 18px; height: 18px;
    border: 1px solid #555555;
    border-radius: 5px;
    background: #151515;
}
QCheckBox::indicator:checked { background: #e63946; border: 1px solid #e63946; }

/* Received list: each row looks like the web page's .notice */
QListWidget {
    background: transparent;
    border: 0;
    padding: 0;
    outline: 0;
}
QListWidget::item {
    background: #15231b;
    border: 1px solid #315b43;
    border-radius: 10px;
    color: #8ce0ac;
    padding: 10px 12px;
    margin: 0 0 8px 0;
}
QListWidget::item:selected { background: #15231b; color: #8ce0ac; }
QListWidget#sharedList::item {
    background: #151515;
    border: 1px solid #383838;
    border-radius: 10px;
    color: #f0f0f0;
    padding: 9px 12px;
    margin: 0 0 6px 0;
}
QListWidget#sharedList::item:selected {
    background: #241719;
    border: 1px solid #e63946;
    color: #ffffff;
}
QPushButton#compactSecondary:disabled {
    opacity: 0.45;
    color: #777777;
}
QScrollArea { background: transparent; border: 0; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #444444; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def spaced(label: QLabel, px: float) -> QLabel:
    """QSS has no letter-spacing, so set it on the font (matches web letter-spacing)."""
    font = label.font()
    font.setLetterSpacing(QFont.AbsoluteSpacing, px)
    label.setFont(font)
    return label


class QRWidget(QWidget):
    """Draws the QR code on a white rounded square that grows and shrinks with the window."""

    MAX_SIDE = 420

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source: QPixmap | None = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(130, 130)

    def set_source(self, pixmap: QPixmap):
        self._source = pixmap
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(260, 260)

    def paintEvent(self, _event):
        if self._source is None:
            return
        side = min(self.width(), self.height(), self.MAX_SIDE)
        x = (self.width() - side) // 2
        y = (self.height() - side) // 2
        pad = max(10, int(side * 0.06))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(x, y, side, side, 15, 15)
        painter.drawPixmap(QRect(x + pad, y + pad, side - 2 * pad, side - 2 * pad), self._source)
        painter.end()


def make_panel(heading: str, description: str | None = None):
    """Create a styled panel and return (frame, layout)."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 20, 24, 22)
    layout.setSpacing(10)

    heading_label = QLabel(heading)
    heading_label.setObjectName("section")
    spaced(heading_label, 1.6)
    layout.addWidget(heading_label)

    if description:
        desc = QLabel(description)
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        layout.addWidget(desc)
    return frame, layout


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


class LocalDropWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LocalDrop | Private File Transfer")
        self.server = None
        self.server_thread = None
        self.port = PORT_CANDIDATES[0]
        initial_ip = netdiag.probe_default_route_ip() or "127.0.0.1"
        self.candidates = [netdiag.AddressCandidate(ip=initial_ip)]
        self.current_ip = initial_ip
        self._user_picked_ip = False
        self.receive_dir = Path(app.config["UPLOAD_FOLDER"])

        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1180, int(screen.width() * 0.92)), min(780, int(screen.height() * 0.92)))
        self.setAcceptDrops(True)

        self.setStyleSheet(STYLESHEET)

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 22, 36, 16)
        root.setSpacing(14)

        # ---- Header ----------------------------------------------------
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        brand = QLabel("LocalDrop")
        brand.setObjectName("brand")
        spaced(brand, -1.5)
        subtitle = QLabel("PRIVATE NETWORK FILE TRANSFER")
        subtitle.setObjectName("tagline")
        spaced(subtitle, 1.5)
        title_box.addWidget(brand)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.status_label = QLabel("●  SERVER STARTING")
        self.status_label.setObjectName("status")
        spaced(self.status_label, 0.8)
        header.addWidget(self.status_label, alignment=Qt.AlignVCenter)
        root.addLayout(header)

        # ---- Body: two columns ----------------------------------------
        body = QHBoxLayout()
        body.setSpacing(20)
        root.addLayout(body, 1)

        left = QVBoxLayout()
        left.setSpacing(18)
        right = QVBoxLayout()
        right.setSpacing(18)
        body.addLayout(left, 6)
        body.addLayout(right, 5)

        # Storage panel (left, top)
        storage_panel, storage_layout = make_panel(
            "01  /  STORAGE DESTINATION",
            "Files received from your phone will be saved here.",
        )
        storage_row = QHBoxLayout()
        storage_row.setSpacing(10)
        self.folder_label = QLabel(str(self.receive_dir))
        self.folder_label.setObjectName("value")
        self.folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.folder_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.folder_label.setToolTip(str(self.receive_dir))
        storage_row.addWidget(self.folder_label, 1)
        browse_button = QPushButton("Browse folder")
        browse_button.setObjectName("secondary")
        browse_button.setCursor(Qt.PointingHandCursor)
        browse_button.clicked.connect(self.choose_folder)
        storage_row.addWidget(browse_button)
        storage_layout.addLayout(storage_row)
        left.addWidget(storage_panel)

        # Send-to-phone panel (left, middle)
        send_panel, send_layout = make_panel(
            "03  /  SEND TO PHONE",
            "Pick or drop documents/files here for your phone to download.",
        )
        send_actions = QHBoxLayout()
        send_actions.setSpacing(8)
        add_share_button = QPushButton("Add files to send")
        add_share_button.setObjectName("compact")
        add_share_button.setCursor(Qt.PointingHandCursor)
        add_share_button.clicked.connect(self.choose_shared_files)
        self.remove_share_button = QPushButton("Remove")
        self.remove_share_button.setObjectName("compactSecondary")
        self.remove_share_button.setCursor(Qt.PointingHandCursor)
        self.remove_share_button.setEnabled(False)
        self.remove_share_button.clicked.connect(self.remove_selected_shared_file)
        self.clear_share_button = QPushButton("Clear")
        self.clear_share_button.setObjectName("compactSecondary")
        self.clear_share_button.setCursor(Qt.PointingHandCursor)
        self.clear_share_button.setEnabled(False)
        self.clear_share_button.clicked.connect(self.clear_shared_files)
        send_actions.addWidget(add_share_button)
        send_actions.addStretch()
        send_actions.addWidget(self.remove_share_button)
        send_actions.addWidget(self.clear_share_button)
        send_layout.addLayout(send_actions)

        self.shared_list = QListWidget()
        self.shared_list.setObjectName("sharedList")
        self.shared_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.shared_list.setMinimumHeight(64)
        self.shared_list.setVisible(False)
        self.shared_list.itemSelectionChanged.connect(self._update_share_buttons)
        send_layout.addWidget(self.shared_list, 1)

        self.shared_empty_label = QLabel(
            "No documents shared yet.\nClick 'Add files to send' or drag files here."
        )
        self.shared_empty_label.setObjectName("empty")
        self.shared_empty_label.setAlignment(Qt.AlignCenter)
        self.shared_empty_label.setWordWrap(True)
        self.shared_empty_label.setMinimumHeight(64)
        send_layout.addWidget(self.shared_empty_label, 1)
        left.addWidget(send_panel, 1)

        # Received files panel (left, bottom)
        received_panel, received_layout = make_panel(
            "04  /  RECEIVED FILES",
            "Each completed file transfer from your phone will appear here.",
        )
        self.received_list = QListWidget()
        self.received_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.received_list.setMinimumHeight(64)
        self.received_list.setVisible(False)
        received_layout.addWidget(self.received_list, 1)
        self.empty_label = QLabel(
            "No files received yet.\nScan the QR code to get started."
        )
        self.empty_label.setObjectName("empty")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.setMinimumHeight(64)
        received_layout.addWidget(self.empty_label, 1)
        left.addWidget(received_panel, 1)

        # Connection panel (right, full height)
        connection_panel, connection_outer = make_panel(
            "02  /  CONNECT YOUR DEVICE",
            "Connect your phone to the same Wi-Fi hotspot, then scan this QR code.",
        )
        connection_panel.setMinimumWidth(420)

        conn_scroll = QScrollArea()
        conn_scroll.setWidgetResizable(True)
        conn_scroll.setFrameShape(QFrame.NoFrame)
        conn_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        conn_scroll.setMinimumHeight(340)
        conn_body = QWidget()
        connection_layout = QVBoxLayout(conn_body)
        connection_layout.setContentsMargins(0, 0, 2, 0)
        connection_layout.setSpacing(8)
        conn_scroll.setWidget(conn_body)
        connection_outer.addWidget(conn_scroll, 1)

        # Firewall / error banner (hidden unless needed)
        self.firewall_banner = QFrame()
        self.firewall_banner.setObjectName("alertBanner")
        fw_layout = QVBoxLayout(self.firewall_banner)
        fw_layout.setContentsMargins(12, 9, 12, 9)
        fw_layout.setSpacing(6)
        self.firewall_text = QLabel()
        self.firewall_text.setObjectName("alertText")
        self.firewall_text.setWordWrap(True)
        fw_layout.addWidget(self.firewall_text)
        fw_actions = QHBoxLayout()
        fw_actions.setSpacing(8)
        self.fw_allow_btn = QPushButton("Allow on this network")
        self.fw_allow_btn.setObjectName("compact")
        self.fw_allow_btn.setCursor(Qt.PointingHandCursor)
        self.fw_allow_btn.clicked.connect(self.on_allow_firewall)
        self.fw_settings_btn = QPushButton("Network settings")
        self.fw_settings_btn.setObjectName("compactSecondary")
        self.fw_settings_btn.setCursor(Qt.PointingHandCursor)
        self.fw_settings_btn.clicked.connect(self.on_open_network_settings)
        fw_actions.addWidget(self.fw_allow_btn)
        fw_actions.addWidget(self.fw_settings_btn)
        fw_actions.addStretch()
        fw_layout.addLayout(fw_actions)
        self.firewall_banner.setVisible(False)
        connection_layout.addWidget(self.firewall_banner)

        self.qr_label = QRWidget()
        connection_layout.addWidget(self.qr_label, 1)

        # Address picker (shown when more than one usable IPv4 address exists)
        self.address_row = QWidget()
        addr_layout = QHBoxLayout(self.address_row)
        addr_layout.setContentsMargins(0, 0, 0, 0)
        addr_layout.setSpacing(8)
        addr_lbl = QLabel("ADDRESS")
        addr_lbl.setObjectName("caption")
        spaced(addr_lbl, 1.2)
        self.ip_combo = QComboBox()
        self.ip_combo.currentIndexChanged.connect(self.on_address_selected)
        addr_layout.addWidget(addr_lbl)
        addr_layout.addWidget(self.ip_combo, 1)
        self.address_row.setVisible(False)
        connection_layout.addWidget(self.address_row)

        scan_label = QLabel("SCAN TO CONNECT")
        scan_label.setObjectName("caption")
        spaced(scan_label, 1.6)
        connection_layout.addWidget(scan_label, alignment=Qt.AlignHCenter)

        self.url_label = QLabel()
        self.url_label.setObjectName("url")
        self.url_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.url_label.setWordWrap(True)
        self.url_label.setAlignment(Qt.AlignCenter)
        self.url_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        connection_layout.addWidget(self.url_label)

        open_button = QPushButton("Open upload page")
        open_button.setCursor(Qt.PointingHandCursor)
        open_button.clicked.connect(self.open_url)
        connection_layout.addWidget(open_button)

        secondary_row = QHBoxLayout()
        secondary_row.setSpacing(8)
        copy_button = QPushButton("Copy URL")
        copy_button.setObjectName("compactSecondary")
        copy_button.setCursor(Qt.PointingHandCursor)
        copy_button.clicked.connect(self.copy_url)
        refresh_button = QPushButton("Refresh address")
        refresh_button.setObjectName("compactSecondary")
        refresh_button.setCursor(Qt.PointingHandCursor)
        refresh_button.clicked.connect(self.refresh_address)
        self.test_button = QPushButton("Test connection")
        self.test_button.setObjectName("compactSecondary")
        self.test_button.setCursor(Qt.PointingHandCursor)
        self.test_button.clicked.connect(self.run_self_test)
        secondary_row.addWidget(copy_button)
        secondary_row.addWidget(refresh_button)
        secondary_row.addWidget(self.test_button)
        connection_layout.addLayout(secondary_row)

        self.last_request_label = QLabel("Last request seen: none yet")
        self.last_request_label.setObjectName("caption")
        self.last_request_label.setWordWrap(True)
        connection_layout.addWidget(self.last_request_label)

        self.test_banner = QFrame()
        self.test_banner.setObjectName("testOk")
        test_layout = QVBoxLayout(self.test_banner)
        test_layout.setContentsMargins(10, 7, 10, 7)
        self.test_label = QLabel()
        self.test_label.setObjectName("testOkText")
        self.test_label.setWordWrap(True)
        test_layout.addWidget(self.test_label)
        self.test_banner.setVisible(False)
        connection_layout.addWidget(self.test_banner)

        self.tips_toggle = QPushButton("▸  Can't open the page on your phone?")
        self.tips_toggle.setObjectName("linkToggle")
        self.tips_toggle.setCursor(Qt.PointingHandCursor)
        self.tips_toggle.clicked.connect(self.toggle_tips)
        connection_layout.addWidget(self.tips_toggle)

        self.tips_box = QFrame()
        self.tips_box.setObjectName("tipsBox")
        tips_layout = QVBoxLayout(self.tips_box)
        tips_layout.setContentsMargins(11, 8, 11, 8)
        tips_text = QLabel(
            "• Use the exact same Wi-Fi or hotspot on both devices (turn off VPNs).\n"
            "• If your hotspot has no internet, disable 'Switch to mobile data' or turn off cellular data briefly.\n"
            "• Keep http:// (not https://) if your phone browser upgrades the link.\n"
            "• Office/hotel Wi-Fi often blocks device-to-device traffic — use a phone hotspot instead.\n"
            "• If an Address list appears above, try switching to another address."
        )
        tips_text.setObjectName("tipsText")
        tips_text.setWordWrap(True)
        tips_layout.addWidget(tips_text)
        self.tips_box.setVisible(False)
        connection_layout.addWidget(self.tips_box)

        self.approval_check = QCheckBox("Ask me before allowing a new device")
        self.approval_check.setCursor(Qt.PointingHandCursor)
        self.approval_check.setChecked(bool(load_settings().get("require_approval", True)))
        approvals.enabled = self.approval_check.isChecked()
        self.approval_check.toggled.connect(self.on_approval_toggled)
        connection_layout.addWidget(self.approval_check)
        right.addWidget(connection_panel, 1)

        # ---- Tray ------------------------------------------------------
        self.tray = QSystemTrayIcon(self)
        icon = QApplication.windowIcon()
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.SP_ComputerIcon)
        self.tray.setIcon(icon)
        self.tray.setToolTip("LocalDrop")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        upload_signals.received.connect(self.on_file_received)
        upload_signals.sent.connect(self.on_file_sent)
        upload_signals.approval_requested.connect(self.on_approval_requested)
        upload_signals.request_seen.connect(self.on_request_seen)
        upload_signals.env_probed.connect(self.on_env_probed)
        upload_signals.self_test_done.connect(self.on_self_test_done)
        upload_signals.server_error.connect(self.on_server_error)

        # ---- Footer ----------------------------------------------------
        footer = QLabel(
            f'LOCALDROP V{APP_VERSION}  ·  TRANSFERS STAY ON YOUR LOCAL NETWORK  ·  '
            f'BY <a href="https://github.com/itsthemaverick" style="color: #888888; text-decoration: none;">github.com/itsthemaverick</a>'
        )
        footer.setObjectName("footer")
        footer.setTextFormat(Qt.RichText)
        footer.setOpenExternalLinks(True)
        spaced(footer, 0.8)
        footer.setAlignment(Qt.AlignCenter)
        root.addWidget(footer)

        self.start_server()
        self.update_connection_display()
        self.refresh_environment()

    # ---- server ------------------------------------------------------
    def start_server(self):
        template_file = resource_path("templates/index.html")
        if not template_file.exists():
            msg = f"Missing upload template: {template_file}"
            logging.error(msg)
            self.on_server_error(msg)

        last_error = None
        for port in PORT_CANDIDATES + [0]:
            if port and not port_is_free(port):
                continue
            try:
                self.server = make_server("0.0.0.0", port, app, threaded=True)
                break
            except OSError as exc:
                last_error = exc

        if self.server is None:
            logging.error("Could not start local server: %s", last_error)
            self.status_label.setText("●  SERVER ERROR")
            self.on_server_error(f"Could not start server ({last_error}). See localdrop.log.")
            QMessageBox.critical(
                self, "LocalDrop could not start",
                f"Could not start the local server.\n\n"
                f"Another application may be blocking the network ports.\n\n{last_error}"
            )
            return

        self.port = self.server.server_port
        self.server_thread = threading.Thread(target=self._serve_forever_safe, daemon=True)
        self.server_thread.start()
        self.status_label.setText("●  SERVER RUNNING")

    def _serve_forever_safe(self):
        try:
            self.server.serve_forever()
        except Exception as exc:
            logging.exception("Server thread crashed")
            upload_signals.server_error.emit(f"Server stopped unexpectedly: {exc}")

    def connection_url(self) -> str:
        return f"http://{self.current_ip}:{self.port}/?token={TOKEN}"

    def update_connection_display(self):
        self.url_label.setText(self.connection_url())

        qr = qrcode.QRCode(box_size=12, border=1)
        qr.add_data(self.connection_url())
        qr.make(fit=True)
        qr_image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        buffer = io.BytesIO()
        qr_image.save(buffer, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(buffer.getvalue(), "PNG")
        self.qr_label.set_source(pixmap)

    # ---- diagnostics & environment -----------------------------------
    def refresh_environment(self):
        port = self.port
        threading.Thread(
            target=lambda: upload_signals.env_probed.emit(*netdiag.probe_environment(port=port)),
            daemon=True,
        ).start()

    def on_env_probed(self, candidates: list, fw_status: netdiag.FirewallStatus):
        if candidates:
            self.candidates = candidates
            self.ip_combo.blockSignals(True)
            self.ip_combo.clear()
            for cand in candidates:
                self.ip_combo.addItem(cand.label, cand.ip)
            idx = 0
            if self._user_picked_ip:
                found = self.ip_combo.findData(self.current_ip)
                if found >= 0:
                    idx = found
            self.ip_combo.setCurrentIndex(idx)
            self.current_ip = self.ip_combo.currentData() or candidates[0].ip
            self.ip_combo.blockSignals(False)
            self.address_row.setVisible(len(candidates) > 1)
            self.update_connection_display()

        self._apply_firewall_banner(fw_status)
        if self.server is not None and self.status_label.text() in ("●  REFRESHING", "●  UPDATING FIREWALL"):
            self.status_label.setText("●  SERVER RUNNING")

    def _apply_firewall_banner(self, fw: netdiag.FirewallStatus):
        if not fw.needs_attention:
            self.firewall_banner.setVisible(False)
            return
        self.firewall_text.setText(fw.summary)
        is_win = sys.platform.startswith("win")
        self.fw_allow_btn.setVisible(is_win)
        self.fw_settings_btn.setVisible(is_win)
        self.firewall_banner.setVisible(True)

    def on_address_selected(self, index: int):
        if index < 0:
            return
        chosen = self.ip_combo.itemData(index)
        if chosen and chosen != self.current_ip:
            self._user_picked_ip = True
            self.current_ip = chosen
            self.update_connection_display()

    def on_allow_firewall(self):
        try:
            ok = netdiag.allow_firewall_windows_elevated(profiles="private,public")
        except Exception as exc:
            logging.exception("Failed to launch elevated firewall command")
            QMessageBox.warning(self, "Firewall update failed", str(exc))
            return
        if ok:
            self.status_label.setText("●  UPDATING FIREWALL")
            QTimer.singleShot(2000, self.refresh_environment)
        else:
            self.on_open_network_settings()

    def on_open_network_settings(self):
        if not netdiag.open_windows_network_settings():
            QMessageBox.information(
                self, "Network settings",
                "Open Windows Settings > Network & internet, then set your Wi-Fi network profile to Private."
            )

    def on_request_seen(self, ip: str, ts: str, outcome: str):
        self.last_request_label.setText(f"Last request seen: {ip} at {ts} ({outcome})")

    def run_self_test(self):
        if self.server is None:
            self.on_server_error("Server is not running.")
            return
        self.test_button.setEnabled(False)
        self.test_button.setText("Testing...")
        ip, port = self.current_ip, self.port
        threading.Thread(
            target=lambda: upload_signals.self_test_done.emit(
                netdiag.run_connection_self_test(ip, port, TOKEN, SELF_TEST_NONCE)
            ),
            daemon=True,
        ).start()

    def on_self_test_done(self, result: netdiag.SelfTestResult):
        self.test_button.setEnabled(True)
        self.test_button.setText("Test connection")
        ok = result.loopback_ok and result.lan_ok
        self.test_banner.setObjectName("testOk" if ok else "alertBanner")
        self.test_label.setObjectName("testOkText" if ok else "alertText")
        self.test_banner.style().unpolish(self.test_banner)
        self.test_banner.style().polish(self.test_banner)
        self.test_label.style().unpolish(self.test_label)
        self.test_label.style().polish(self.test_label)
        self.test_label.setText(f"{result.summary} {result.next_step}")
        self.test_banner.setVisible(True)

    def on_server_error(self, message: str):
        self.status_label.setText("●  SERVER ERROR")
        self.firewall_text.setText(message)
        self.fw_allow_btn.setVisible(False)
        self.fw_settings_btn.setVisible(False)
        self.firewall_banner.setVisible(True)

    def toggle_tips(self):
        shown = not self.tips_box.isVisible()
        self.tips_box.setVisible(shown)
        self.tips_toggle.setText(
            ("▾" if shown else "▸") + "  Can't open the page on your phone?"
        )

    # ---- slots -------------------------------------------------------
    def on_file_received(self, filename: str):
        self.empty_label.setVisible(False)
        self.received_list.setVisible(True)
        self.received_list.insertItem(0, f"✓  Received: {filename}")
        while self.received_list.count() > 30:
            self.received_list.takeItem(self.received_list.count() - 1)
        self.status_label.setText("●  FILE RECEIVED")
        if self.tray.isVisible():
            self.tray.showMessage(
                "LocalDrop — File received", filename,
                QSystemTrayIcon.Information, 5000
            )

    def on_file_sent(self, filename: str):
        self.status_label.setText("●  FILE SENT TO PHONE")
        if self.tray.isVisible():
            self.tray.showMessage(
                "LocalDrop — Sent to phone", filename,
                QSystemTrayIcon.Information, 5000
            )

    def choose_shared_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose documents or files to send to your phone"
        )
        if paths:
            self.add_shared_paths(paths)

    def add_shared_paths(self, paths: list[str | Path]):
        added = shared_files.add(paths)
        self.refresh_shared_list()
        if added:
            count = len(added)
            self.status_label.setText(
                f"●  SHARED {count} FILE" + ("S" if count != 1 else "")
            )

    def refresh_shared_list(self):
        items = shared_files.list_items()
        self.shared_list.clear()
        for entry in items:
            row = QListWidgetItem(f"📄  {entry.name}  ({format_size(entry.size)})")
            row.setData(Qt.UserRole, entry.file_id)
            row.setToolTip(str(entry.path))
            self.shared_list.addItem(row)
        has_items = bool(items)
        self.shared_list.setVisible(has_items)
        self.shared_empty_label.setVisible(not has_items)
        self._update_share_buttons()

    def _update_share_buttons(self):
        has_items = self.shared_list.count() > 0
        has_selection = bool(self.shared_list.selectedItems())
        self.clear_share_button.setEnabled(has_items)
        self.remove_share_button.setEnabled(has_selection)

    def remove_selected_shared_file(self):
        for item in self.shared_list.selectedItems():
            file_id = item.data(Qt.UserRole)
            if file_id:
                shared_files.remove(file_id)
        self.refresh_shared_list()

    def clear_shared_files(self):
        shared_files.clear()
        self.refresh_shared_list()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            local_files = [
                u.toLocalFile() for u in event.mimeData().urls()
                if u.isLocalFile() and Path(u.toLocalFile()).is_file()
            ]
            if local_files:
                self.add_shared_paths(local_files)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def on_approval_requested(self, ip: str):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

        box = QMessageBox(self)
        box.setWindowTitle("New device")
        box.setIcon(QMessageBox.Question)
        box.setText(f"A device at {ip} wants to transfer files with this PC.")
        box.setInformativeText("Only allow it if it is your own phone or someone you trust.")
        allow = box.addButton("Allow", QMessageBox.AcceptRole)
        block = box.addButton("Block", QMessageBox.RejectRole)
        block.setObjectName("secondary")
        box.setDefaultButton(block)
        box.exec_()
        approvals.resolve(ip, box.clickedButton() is allow)

    def on_approval_toggled(self, checked: bool):
        approvals.enabled = checked
        save_settings(require_approval=checked)

    def choose_folder(self):
        selected = QFileDialog.getExistingDirectory(
            self, "Choose LocalDrop receiving folder", str(self.receive_dir)
        )
        if not selected:
            return
        chosen = Path(selected)
        try:
            chosen.mkdir(parents=True, exist_ok=True)
            probe = chosen / ".localdrop_write_test"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as exc:
            QMessageBox.warning(self, "Folder not writable", f"LocalDrop can't write to that folder.\n\n{exc}")
            return
        self.receive_dir = chosen
        app.config["UPLOAD_FOLDER"] = chosen
        self.folder_label.setText(str(chosen))
        self.folder_label.setToolTip(str(chosen))
        save_settings(receive_dir=str(chosen))

    def copy_url(self):
        QApplication.clipboard().setText(self.connection_url())
        self.status_label.setText("●  URL COPIED")

    def open_url(self):
        import webbrowser
        webbrowser.open(self.connection_url())

    def refresh_address(self):
        self._user_picked_ip = False
        self.status_label.setText("●  REFRESHING")
        self.refresh_environment()

    def closeEvent(self, event):
        approvals.release_all()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        event.accept()


def main():
    setup_logging()

    if sys.platform.startswith("win"):
        try:  # own taskbar identity so the icon isn't grouped under python.exe
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LocalDrop.App")
        except Exception:
            pass

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(APP_NAME)

    icon_path = resource_path("assets/icon.png")
    if icon_path.exists():
        qt_app.setWindowIcon(QIcon(str(icon_path)))

    window = LocalDropWindow()
    window.show()
    sys.exit(qt_app.exec_())


if __name__ == "__main__":
    main()
