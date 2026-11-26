from __future__ import annotations

import io
import secrets
import socket
import threading
from pathlib import Path

import qrcode
from flask import Flask, jsonify, render_template, request
from werkzeug.serving import make_server
from werkzeug.utils import secure_filename

from PyQt5.QtCore import Qt, pyqtSignal, QObject, QSize
from PyQt5.QtGui import QPixmap, QFont
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog,
    QVBoxLayout, QHBoxLayout, QFrame, QMessageBox, QSizePolicy,
    QListWidget, QSystemTrayIcon
)

APP_DIR = Path(__file__).resolve().parent
DEFAULT_RECEIVE_DIR = APP_DIR / "received"
DEFAULT_RECEIVE_DIR.mkdir(parents=True, exist_ok=True)

TOKEN = secrets.token_urlsafe(20)
PORT = 5000

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GB per request
app.config["UPLOAD_FOLDER"] = DEFAULT_RECEIVE_DIR


class UploadSignals(QObject):
    received = pyqtSignal(str)


upload_signals = UploadSignals()


def get_local_ip() -> str:
    """Find the IPv4 address used for outbound LAN traffic; internet is not required."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def authorized(token: str) -> bool:
    return secrets.compare_digest(token or "", TOKEN)


def unique_destination(folder: Path, filename: str) -> Path:
    destination = folder / filename
    if not destination.exists():
        return destination

    stem, suffix = destination.stem, destination.suffix
    counter = 1
    while True:
        candidate = folder / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


@app.route("/")
def home():
    supplied_token = request.args.get("token", "")
    if not authorized(supplied_token):
        return "LocalDrop: access denied. Scan the QR code shown in the desktop app.", 403
    return render_template("index.html", token=TOKEN)


@app.route("/upload/<token>", methods=["POST"])
def upload(token):
    if not authorized(token):
        return jsonify(error="Unauthorized. Scan the current LocalDrop QR code."), 403

    if "files" not in request.files:
        return jsonify(error="No files were included in the upload."), 400

    files = request.files.getlist("files")
    folder = Path(app.config["UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)

    saved = []
    for uploaded_file in files:
        if not uploaded_file or not uploaded_file.filename:
            continue

        safe_name = secure_filename(uploaded_file.filename)
        if not safe_name:
            continue

        destination = unique_destination(folder, safe_name)
        uploaded_file.save(destination)
        saved.append(destination.name)
        upload_signals.received.emit(destination.name)

    if not saved:
        return jsonify(error="No valid files were selected."), 400

    return jsonify(status="success", files=saved)


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Upload is larger than the 1 GB request limit."), 413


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
    padding: 20px;
}
QLabel#qr {
    background: white;
    border-radius: 15px;
}

/* Buttons: primary = .send, secondary = .choose */
QPushButton {
    background: #e63946;
    color: #ffffff;
    border: 0;
    border-radius: 11px;
    padding: 14px 18px;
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


class QRLabel(QLabel):
    """Square QR display that scales cleanly with the available width."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("qr")
        self.setAlignment(Qt.AlignCenter)
        self._source: QPixmap | None = None
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMaximumSize(420, 420)

    def set_source(self, pixmap: QPixmap):
        self._source = pixmap
        self._rescale()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return width

    def sizeHint(self) -> QSize:
        return QSize(320, 320)

    def minimumSizeHint(self) -> QSize:
        return QSize(220, 220)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self):
        if self._source is None:
            return
        side = max(50, min(self.width(), self.height()) - 28)
        self.setPixmap(
            self._source.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )


def make_panel(heading: str, description: str | None = None):
    """Create a styled panel and return (frame, layout)."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(24, 22, 24, 24)
    layout.setSpacing(12)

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


class LocalDropWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LocalDrop | Private File Transfer")
        self.setMinimumSize(980, 640)
        self.resize(1180, 760)
        self.server = None
        self.server_thread = None
        self.current_ip = get_local_ip()
        self.receive_dir = DEFAULT_RECEIVE_DIR

        self.setStyleSheet(STYLESHEET)

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 28, 36, 20)
        root.setSpacing(20)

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
        left.setSpacing(20)
        right = QVBoxLayout()
        right.setSpacing(20)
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

        # Received files panel (left, fills remaining height)
        received_panel, received_layout = make_panel(
            "03  /  RECEIVED FILES",
            "Each completed file transfer will appear here.",
        )
        self.received_list = QListWidget()
        self.received_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.received_list.setVisible(False)
        received_layout.addWidget(self.received_list, 1)
        self.empty_label = QLabel("No files received yet.\nScan the QR code to get started.")
        self.empty_label.setObjectName("empty")
        self.empty_label.setAlignment(Qt.AlignCenter)
        received_layout.addWidget(self.empty_label, 1)
        left.addWidget(received_panel, 1)

        # Connection panel (right, full height)
        connection_panel, connection_layout = make_panel(
            "02  /  CONNECT YOUR DEVICE",
            "Connect your phone to the same Wi-Fi hotspot, then scan this QR code.",
        )
        connection_panel.setMinimumWidth(440)

        self.qr_label = QRLabel()
        connection_layout.addWidget(self.qr_label, 1, alignment=Qt.AlignHCenter)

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
        secondary_row.setSpacing(10)
        copy_button = QPushButton("Copy URL")
        copy_button.setObjectName("secondary")
        copy_button.setCursor(Qt.PointingHandCursor)
        copy_button.clicked.connect(self.copy_url)
        refresh_button = QPushButton("Refresh address")
        refresh_button.setObjectName("secondary")
        refresh_button.setCursor(Qt.PointingHandCursor)
        refresh_button.clicked.connect(self.refresh_address)
        secondary_row.addWidget(copy_button)
        secondary_row.addWidget(refresh_button)
        connection_layout.addLayout(secondary_row)
        right.addWidget(connection_panel, 1)

        # ---- Tray ------------------------------------------------------
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self.style().standardIcon(self.style().SP_ComputerIcon))
        self.tray.setToolTip("LocalDrop")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        upload_signals.received.connect(self.on_file_received)

        # ---- Footer ----------------------------------------------------
        footer = QLabel("LOCALDROP V1.1  ·  TRANSFERS STAY ON YOUR LOCAL NETWORK")
        footer.setObjectName("footer")
        spaced(footer, 0.8)
        footer.setAlignment(Qt.AlignCenter)
        root.addWidget(footer)

        self.start_server()
        self.update_connection_display()

    def start_server(self):
        try:
            self.server = make_server("0.0.0.0", PORT, app, threaded=True)
            self.server_thread = threading.Thread(
                target=self.server.serve_forever, daemon=True
            )
            self.server_thread.start()
            self.status_label.setText("●  SERVER RUNNING")
        except OSError as exc:
            self.status_label.setText("●  SERVER ERROR")
            QMessageBox.critical(
                self, "LocalDrop could not start",
                f"Could not start the local server on port {PORT}.\n\n"
                f"Another application may already be using this port.\n\n{exc}"
            )

    def connection_url(self) -> str:
        return f"http://{self.current_ip}:{PORT}/?token={TOKEN}"

    def update_connection_display(self):
        self.url_label.setText(self.connection_url())

        qr_image = qrcode.make(self.connection_url()).convert("RGB")
        buffer = io.BytesIO()
        qr_image.save(buffer, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(buffer.getvalue(), "PNG")
        self.qr_label.set_source(pixmap)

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

    def choose_folder(self):
        selected = QFileDialog.getExistingDirectory(
            self, "Choose LocalDrop receiving folder", str(self.receive_dir)
        )
        if selected:
            self.receive_dir = Path(selected)
            self.receive_dir.mkdir(parents=True, exist_ok=True)
            app.config["UPLOAD_FOLDER"] = self.receive_dir
            self.folder_label.setText(str(self.receive_dir))
            self.folder_label.setToolTip(str(self.receive_dir))

    def copy_url(self):
        QApplication.clipboard().setText(self.connection_url())
        self.status_label.setText("●  URL COPIED")

    def open_url(self):
        import webbrowser
        webbrowser.open(self.connection_url())

    def refresh_address(self):
        self.current_ip = get_local_ip()
        self.update_connection_display()
        self.status_label.setText("●  ADDRESS REFRESHED")

    def closeEvent(self, event):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        event.accept()


if __name__ == "__main__":
    import sys
    qt_app = QApplication(sys.argv)
    window = LocalDropWindow()
    window.show()
    sys.exit(qt_app.exec_())
