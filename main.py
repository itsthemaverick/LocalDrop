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

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog,
    QVBoxLayout, QHBoxLayout, QFrame, QMessageBox, QSizePolicy
)

APP_DIR = Path(__file__).resolve().parent
DEFAULT_RECEIVE_DIR = APP_DIR / "received"
DEFAULT_RECEIVE_DIR.mkdir(parents=True, exist_ok=True)

TOKEN = secrets.token_urlsafe(20)
PORT = 5000

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GB per request
app.config["UPLOAD_FOLDER"] = DEFAULT_RECEIVE_DIR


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

    if not saved:
        return jsonify(error="No valid files were selected."), 400

    return jsonify(status="success", files=saved)


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Upload is larger than the 1 GB request limit."), 413


class LocalDropWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LocalDrop | Private File Transfer")
        self.setMinimumSize(760, 650)
        self.resize(860, 720)
        self.server = None
        self.server_thread = None
        self.current_ip = get_local_ip()
        self.receive_dir = DEFAULT_RECEIVE_DIR

        self.setStyleSheet("""
            QWidget {
                background: #101010;
                color: #f3f3f3;
                font-family: "Segoe UI", Arial;
                font-size: 14px;
            }
            QLabel#brand {
                color: #e63946;
                font-size: 34px;
                font-weight: 800;
            }
            QLabel#muted { color: #999999; }
            QFrame#panel {
                background: #1b1b1b;
                border: 1px solid #333333;
                border-radius: 16px;
            }
            QLabel#section {
                color: #e63946;
                font-size: 13px;
                font-weight: 800;
                letter-spacing: 1px;
            }
            QLabel#value {
                background: #141414;
                border: 1px solid #383838;
                border-radius: 8px;
                padding: 12px;
                color: #eeeeee;
            }
            QPushButton {
                background: #e63946;
                color: white;
                border: 0;
                border-radius: 8px;
                padding: 11px 16px;
                font-weight: 700;
            }
            QPushButton:hover { background: #c92e3b; }
            QPushButton:pressed { background: #a92330; }
            QPushButton#secondary {
                background: #292929;
                border: 1px solid #444444;
            }
            QPushButton#secondary:hover { background: #383838; }
            QLabel#status {
                color: #55d68b;
                font-weight: 700;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        brand = QLabel("LocalDrop")
        brand.setObjectName("brand")
        subtitle = QLabel("PRIVATE NETWORK FILE TRANSFER")
        subtitle.setObjectName("muted")
        title_box.addWidget(brand)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.status_label = QLabel("● SERVER STARTING")
        self.status_label.setObjectName("status")
        header.addWidget(self.status_label, alignment=Qt.AlignTop)
        root.addLayout(header)

        # Storage panel
        storage_panel = QFrame()
        storage_panel.setObjectName("panel")
        storage_layout = QVBoxLayout(storage_panel)
        storage_layout.setContentsMargins(20, 18, 20, 18)
        storage_layout.setSpacing(12)

        storage_heading = QLabel("01  /  STORAGE DESTINATION")
        storage_heading.setObjectName("section")
        storage_layout.addWidget(storage_heading)

        storage_desc = QLabel("Files received from your phone will be saved here.")
        storage_desc.setObjectName("muted")
        storage_layout.addWidget(storage_desc)

        storage_row = QHBoxLayout()
        self.folder_label = QLabel(str(self.receive_dir))
        self.folder_label.setObjectName("value")
        self.folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.folder_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        storage_row.addWidget(self.folder_label, 1)
        browse_button = QPushButton("Browse folder")
        browse_button.setObjectName("secondary")
        browse_button.clicked.connect(self.choose_folder)
        storage_row.addWidget(browse_button)
        storage_layout.addLayout(storage_row)
        root.addWidget(storage_panel)

        # Connection panel
        connection_panel = QFrame()
        connection_panel.setObjectName("panel")
        connection_layout = QVBoxLayout(connection_panel)
        connection_layout.setContentsMargins(20, 18, 20, 20)
        connection_layout.setSpacing(12)

        connection_heading = QLabel("02  /  CONNECT YOUR DEVICE")
        connection_heading.setObjectName("section")
        connection_layout.addWidget(connection_heading)

        connection_desc = QLabel("Connect your phone to the same Wi-Fi hotspot, then scan this QR code.")
        connection_desc.setObjectName("muted")
        connection_desc.setWordWrap(True)
        connection_layout.addWidget(connection_desc, alignment=Qt.AlignHCenter)

        self.qr_label = QLabel()
        self.qr_label.setFixedSize(230, 230)
        self.qr_label.setAlignment(Qt.AlignCenter)
        self.qr_label.setStyleSheet("background: white; border-radius: 10px; padding: 8px;")
        connection_layout.addWidget(self.qr_label, alignment=Qt.AlignHCenter)

        scan_label = QLabel("SCAN TO CONNECT")
        scan_label.setObjectName("muted")
        connection_layout.addWidget(scan_label, alignment=Qt.AlignHCenter)

        self.url_label = QLabel()
        self.url_label.setObjectName("value")
        self.url_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.url_label.setWordWrap(True)
        connection_layout.addWidget(self.url_label)

        actions = QHBoxLayout()
        copy_button = QPushButton("Copy URL")
        copy_button.setObjectName("secondary")
        copy_button.clicked.connect(self.copy_url)
        open_button = QPushButton("Open upload page")
        open_button.clicked.connect(self.open_url)
        refresh_button = QPushButton("Refresh address")
        refresh_button.setObjectName("secondary")
        refresh_button.clicked.connect(self.refresh_address)
        actions.addWidget(copy_button)
        actions.addWidget(open_button)
        actions.addWidget(refresh_button)
        connection_layout.addLayout(actions)
        root.addWidget(connection_panel)

        footer = QLabel("LOCALDROP V1  •  TRANSFERS STAY ON YOUR LOCAL NETWORK")
        footer.setObjectName("muted")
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
            self.status_label.setText("● SERVER RUNNING")
        except OSError as exc:
            self.status_label.setText("● SERVER ERROR")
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
        self.qr_label.setPixmap(
            pixmap.scaled(214, 214, Qt.KeepAspectRatio, Qt.SmoothTransformation)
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

    def copy_url(self):
        QApplication.clipboard().setText(self.connection_url())
        self.status_label.setText("● URL COPIED")

    def open_url(self):
        import webbrowser
        webbrowser.open(self.connection_url())

    def refresh_address(self):
        self.current_ip = get_local_ip()
        self.update_connection_display()
        self.status_label.setText("● ADDRESS REFRESHED")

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
