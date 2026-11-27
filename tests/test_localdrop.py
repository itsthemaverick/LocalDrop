"""Unit and integration tests for LocalDrop (works with pytest or unittest; stubs PyQt5 if absent)."""
from __future__ import annotations

import io
import json
import logging
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import netdiag  # noqa: E402


def _install_qt_stub_if_missing() -> bool:
    """Provide a minimal PyQt5 stub when running in a headless environment without Qt."""
    try:
        import PyQt5  # noqa: F401
        return False
    except ImportError:
        pass

    class _FakeSignal:
        def __init__(self, *args):
            self._slots = []

        def connect(self, fn):
            self._slots.append(fn)

        def emit(self, *args):
            for fn in list(self._slots):
                fn(*args)

    class _FakeQObject:
        def __init__(self, *args, **kwargs):
            pass

    class _Dummy:
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, _name):
            return lambda *a, **k: _Dummy()

    qtcore = types.ModuleType("PyQt5.QtCore")
    qtcore.Qt = types.SimpleNamespace(
        AlignCenter=0, AlignHCenter=0, AlignVCenter=0,
        NoPen=0, PointingHandCursor=0, TextSelectableByMouse=0,
        RichText=1, UserRole=256,
        AA_EnableHighDpiScaling=0, AA_UseHighDpiPixmaps=0,
        ScrollBarAlwaysOff=0,
    )
    qtcore.pyqtSignal = lambda *a, **k: _FakeSignal()
    qtcore.QObject = _FakeQObject
    qtcore.QRect = _Dummy
    qtcore.QSize = _Dummy
    qtcore.QTimer = types.SimpleNamespace(singleShot=lambda *a, **k: None)
    qtcore.QStandardPaths = types.SimpleNamespace(
        DesktopLocation=0,
        writableLocation=lambda _loc: tempfile.gettempdir(),
    )

    qtgui = types.ModuleType("PyQt5.QtGui")
    for name in ("QColor", "QFont", "QIcon", "QPainter", "QPixmap"):
        setattr(qtgui, name, _Dummy)

    qtwidgets = types.ModuleType("PyQt5.QtWidgets")
    for name in (
        "QApplication", "QCheckBox", "QComboBox", "QFileDialog", "QFrame",
        "QHBoxLayout", "QLabel", "QListWidget", "QMessageBox", "QPushButton",
        "QScrollArea", "QSizePolicy", "QStyle", "QSystemTrayIcon", "QVBoxLayout", "QWidget",
    ):
        setattr(qtwidgets, name, _Dummy)

    pyqt5 = types.ModuleType("PyQt5")
    pyqt5.QtCore = qtcore
    pyqt5.QtGui = qtgui
    pyqt5.QtWidgets = qtwidgets
    sys.modules["PyQt5"] = pyqt5
    sys.modules["PyQt5.QtCore"] = qtcore
    sys.modules["PyQt5.QtGui"] = qtgui
    sys.modules["PyQt5.QtWidgets"] = qtwidgets
    return True


QT_STUBBED = _install_qt_stub_if_missing()
if not QT_STUBBED:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import main as localdrop  # noqa: E402


class TestAddressSelection(unittest.TestCase):
    def test_filters_loopback_link_local_disconnected_and_prefers_wifi_over_virtual(self):
        records = [
            {"InterfaceIndex": 1, "InterfaceAlias": "Loopback", "IPAddress": "127.0.0.1", "Status": "Up", "AddressState": "Preferred"},
            {"InterfaceIndex": 2, "InterfaceAlias": "Ethernet", "IPAddress": "169.254.88.197", "Status": "Disconnected", "AddressState": "Tentative"},
            {"InterfaceIndex": 3, "InterfaceAlias": "vEthernet (WSL)", "Desc": "Hyper-V Virtual Ethernet Adapter", "IPAddress": "172.24.16.1", "Status": "Up", "AddressState": "Preferred", "Virtual": True},
            {"InterfaceIndex": 4, "InterfaceAlias": "Tailscale", "Desc": "Tailscale Tunnel", "IPAddress": "100.80.12.3", "Status": "Up", "AddressState": "Preferred", "Virtual": False},
            {"InterfaceIndex": 5, "InterfaceAlias": "VirtualBox Host-Only Network", "Desc": "Oracle VM VirtualBox", "IPAddress": "192.168.56.1", "Status": "Up", "AddressState": "Preferred"},
            {"InterfaceIndex": 7, "InterfaceAlias": "Wi-Fi 4", "Desc": "802.11n USB Wireless LAN Card", "IPAddress": "10.192.230.230", "Status": "Up", "AddressState": "Preferred", "Virtual": False},
        ]
        profiles = [
            netdiag.NetworkProfileInfo(name="vivo@2027@79", interface="Wi-Fi 4", interface_index=7, category="Private", ipv4_connectivity="LocalNetwork"),
        ]
        # Even if Tailscale/WSL happened to be the default route, physical Wi-Fi must rank first.
        ranked = netdiag.rank_ipv4_candidates(records, profiles=profiles, default_route_ip="100.80.12.3")
        ips = [c.ip for c in ranked]
        self.assertNotIn("127.0.0.1", ips)
        self.assertNotIn("169.254.88.197", ips)
        self.assertEqual(ips[0], "10.192.230.230")
        self.assertTrue(ranked[1].is_virtual)

    def test_supports_windows_mobile_hotspot_192_168_137_1(self):
        records = [
            {"InterfaceIndex": 10, "InterfaceAlias": "Local Area Connection* 10", "Desc": "Microsoft Wi-Fi Direct Virtual Adapter #2", "IPAddress": "192.168.137.1", "Status": "Up", "AddressState": "Preferred", "Virtual": True},
            {"InterfaceIndex": 12, "InterfaceAlias": "vEthernet (Default Switch)", "Desc": "Hyper-V Virtual Ethernet Adapter", "IPAddress": "172.28.0.1", "Status": "Up", "AddressState": "Preferred", "Virtual": True},
        ]
        ranked = netdiag.rank_ipv4_candidates(records, profiles=[], default_route_ip=None)
        self.assertEqual(ranked[0].ip, "192.168.137.1")
        self.assertTrue(ranked[0].is_hotspot)
        self.assertFalse(ranked[0].is_virtual)
        self.assertIn("Mobile Hotspot", ranked[0].label)


class TestFirewallParsing(unittest.TestCase):
    def test_parse_net_connection_profile_single_object_and_numeric_category(self):
        single = json.dumps({
            "Name": "PhoneHotspot",
            "InterfaceAlias": "Wi-Fi",
            "InterfaceIndex": 7,
            "NetworkCategory": 0,  # Public enum integer
            "IPv4Connectivity": "LocalNetwork",
        })
        profiles = netdiag.parse_net_connection_profile_json(single)
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].category, "Public")
        self.assertEqual(profiles[0].interface, "Wi-Fi")

    def test_windows_public_profile_with_private_only_rule_flags_needs_public_allow(self):
        payload = json.dumps({
            "profiles": [{"Name": "vivo", "InterfaceAlias": "Wi-Fi 4", "InterfaceIndex": 7, "Category": "Public", "IPv4Connectivity": "LocalNetwork"}],
            "current_profiles": 4,
            "firewall_enabled": {"Domain": True, "Private": True, "Public": True},
            "rules": [
                {"Name": "LocalDrop", "App": r"C:\Program Files\LocalDrop\LocalDrop.exe", "Action": 1, "Profiles": 2, "LocalPorts": None, "Protocol": 256},
            ],
        })
        fw = netdiag.parse_windows_network_state(payload, r"C:\Program Files\LocalDrop\LocalDrop.exe", port=5000)
        self.assertTrue(fw.has_public_profile)
        self.assertTrue(fw.allowed_on_private)
        self.assertFalse(fw.allowed_on_public)
        self.assertTrue(fw.needs_public_allow)
        self.assertTrue(fw.needs_attention)
        self.assertFalse(fw.blocked_by_rule)

    def test_windows_public_profile_covered_by_private_public_rule_is_ok(self):
        payload = json.dumps({
            "profiles": [{"Name": "vivo", "InterfaceAlias": "Wi-Fi 4", "InterfaceIndex": 7, "Category": "Public"}],
            "current_profiles": 4,
            "firewall_enabled": {"Domain": True, "Private": True, "Public": True},
            "rules": [
                {"Name": "LocalDrop", "App": r"C:\Program Files\LocalDrop\LocalDrop.exe", "Action": 1, "Profiles": 6, "LocalPorts": "*", "Protocol": 6},
            ],
        })
        fw = netdiag.parse_windows_network_state(payload, r"C:\Program Files\LocalDrop\LocalDrop.exe", port=5000)
        self.assertTrue(fw.allowed_on_public)
        self.assertFalse(fw.needs_attention)

    def test_windows_explicit_block_rule_detected(self):
        payload = json.dumps({
            "profiles": [{"Name": "Home", "InterfaceAlias": "Wi-Fi", "InterfaceIndex": 7, "Category": "Private"}],
            "current_profiles": 2,
            "firewall_enabled": {"Private": True, "Public": True},
            "rules": [
                {"Name": "LocalDrop", "App": r"C:\Program Files\LocalDrop\LocalDrop.exe", "Action": 1, "Profiles": 2, "LocalPorts": "*", "Protocol": 6},
                {"Name": "localdrop", "App": r"C:\Program Files\LocalDrop\LocalDrop.exe", "Action": 0, "Profiles": 6, "LocalPorts": "*", "Protocol": 6},
            ],
        })
        fw = netdiag.parse_windows_network_state(payload, r"C:\Program Files\LocalDrop\LocalDrop.exe", port=5000)
        self.assertTrue(fw.blocked_by_rule)
        self.assertTrue(fw.needs_attention)

    def test_linux_firewall_hints(self):
        ufw = netdiag.parse_linux_firewall_state(ufw_active=True, firewalld_active=False)
        self.assertTrue(ufw.needs_attention)
        self.assertIn("ufw allow 5000:5019/tcp", ufw.summary)
        fwd = netdiag.parse_linux_firewall_state(ufw_active=False, firewalld_active=True)
        self.assertTrue(fwd.needs_attention)
        self.assertIn("firewall-cmd --add-port=5000-5019/tcp", fwd.summary)


class TestSecurityAndFlask(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.prev_folder = localdrop.app.config["UPLOAD_FOLDER"]
        localdrop.app.config["UPLOAD_FOLDER"] = Path(self.tmpdir.name)
        localdrop.approvals.enabled = False
        self.client = localdrop.app.test_client()

    def tearDown(self):
        localdrop.app.config["UPLOAD_FOLDER"] = self.prev_folder
        localdrop.approvals.enabled = True
        self.tmpdir.cleanup()

    def test_is_local_client(self):
        for addr in ("127.0.0.1", "10.254.127.230", "172.16.5.4", "192.168.1.42", "169.254.1.2", "100.64.0.5", "::ffff:192.168.1.10"):
            self.assertTrue(localdrop.is_local_client(addr), addr)
        for addr in ("8.8.8.8", "1.1.1.1", "2001:4860:4860::8888", "not-an-ip", ""):
            self.assertFalse(localdrop.is_local_client(addr), addr)

    def test_request_recording_without_token_leakage(self):
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        root_logger = logging.getLogger()
        root_logger.addHandler(handler)
        try:
            # Valid request
            resp = self.client.get(f"/?token={localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "10.192.230.15"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(localdrop.request_tracker.snapshot()[0], "10.192.230.15")
            self.assertEqual(localdrop.request_tracker.snapshot()[2], "allowed")

            # Bad token request
            resp_bad = self.client.get("/?token=wrong-token-123", environ_base={"REMOTE_ADDR": "10.192.230.16"})
            self.assertEqual(resp_bad.status_code, 403)
            self.assertEqual(localdrop.request_tracker.snapshot()[0], "10.192.230.16")
            self.assertEqual(localdrop.request_tracker.snapshot()[2], "denied (bad token)")

            # Non-local IP request (must still be recorded as blocked)
            resp_ext = self.client.get(f"/?token={localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "8.8.8.8"})
            self.assertEqual(resp_ext.status_code, 403)
            self.assertEqual(localdrop.request_tracker.snapshot()[0], "8.8.8.8")
            self.assertEqual(localdrop.request_tracker.snapshot()[2], "blocked (non-local IP)")

            # Internal self-test must NOT overwrite external last_request
            resp_self = self.client.get(
                f"/?token={localdrop.TOKEN}",
                headers={"X-LocalDrop-SelfTest": localdrop.SELF_TEST_NONCE},
                environ_base={"REMOTE_ADDR": "127.0.0.1"},
            )
            self.assertEqual(resp_self.status_code, 200)
            self.assertEqual(localdrop.request_tracker.snapshot()[0], "8.8.8.8")

            # Verify token never appears in logs or tracker snapshot
            self.assertNotIn(localdrop.TOKEN, log_stream.getvalue())
            self.assertNotIn(localdrop.TOKEN, str(localdrop.request_tracker.snapshot()))
        finally:
            root_logger.removeHandler(handler)

    def test_approval_flow(self):
        mgr = localdrop.DeviceApprovals()
        mgr.enabled = True
        results = {}

        def worker(ip):
            results[ip] = mgr.check(ip)

        t1 = threading.Thread(target=worker, args=("192.168.1.50",))
        t1.start()
        # Wait briefly for pending registration then allow
        for _ in range(50):
            if "192.168.1.50" in mgr._pending:
                break
            threading.Event().wait(0.01)
        mgr.resolve("192.168.1.50", True)
        t1.join(timeout=2)
        self.assertTrue(results["192.168.1.50"])
        self.assertTrue(mgr.check("192.168.1.50"))  # remembered in session

        t2 = threading.Thread(target=worker, args=("192.168.1.51",))
        t2.start()
        for _ in range(50):
            if "192.168.1.51" in mgr._pending:
                break
            threading.Event().wait(0.01)
        mgr.resolve("192.168.1.51", False)
        t2.join(timeout=2)
        self.assertFalse(results["192.168.1.51"])

    def test_safe_filename_regression(self):
        self.assertEqual(localdrop.safe_filename("../../etc/passwd"), "passwd")
        self.assertEqual(localdrop.safe_filename(r"C:\folder\sub\name?.jpg"), "name_.jpg")
        self.assertEqual(localdrop.safe_filename('bad<>:"|?*name.jpg'), "bad_______name.jpg")
        self.assertEqual(localdrop.safe_filename("CON.txt"), "_CON.txt")
        self.assertEqual(localdrop.safe_filename("café_résumé.pdf"), "café_résumé.pdf")
        long_stem = "あ" * 120 + ".txt"
        sanitized = localdrop.safe_filename(long_stem)
        self.assertTrue(sanitized.endswith(".txt"))
        self.assertLessEqual(len(Path(sanitized).stem.encode("utf-8")), 200)
        self.assertTrue(localdrop.safe_filename("...").startswith("file_"))

    def test_blocked_extensions_regression_and_upload_api(self):
        self.assertTrue(localdrop.is_blocked("payload.EXE"))
        self.assertTrue(localdrop.is_blocked("run.ps1"))
        self.assertFalse(localdrop.is_blocked("photo.jpg"))

        data = {
            "files": [
                (io.BytesIO(b"hello"), "hello.txt"),
                (io.BytesIO(b"mz"), "bad.exe"),
            ]
        }
        resp = self.client.post(
            f"/upload/{localdrop.TOKEN}",
            data=data,
            content_type="multipart/form-data",
            environ_base={"REMOTE_ADDR": "192.168.1.25"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["files"], ["hello.txt"])
        self.assertEqual(body["skipped"], ["bad.exe"])
        self.assertEqual(body["failed"], [])
        self.assertTrue((Path(self.tmpdir.name) / "hello.txt").exists())
        self.assertFalse((Path(self.tmpdir.name) / "bad.exe").exists())

    def test_pc_to_phone_share_list_download_and_auth(self):
        localdrop.shared_files.clear()
        doc_path = Path(self.tmpdir.name) / "notes_resume.pdf"
        doc_bytes = b"%PDF-1.4\nhello localdrop\n"
        doc_path.write_bytes(doc_bytes)

        try:
            added = localdrop.shared_files.add([doc_path, doc_path])
            self.assertEqual(len(added), 1)
            file_id = added[0].file_id

            # Bad token must be denied
            bad_list = self.client.get("/shared/wrong-token", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(bad_list.status_code, 403)
            bad_dl = self.client.get(f"/download/wrong-token/{file_id}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(bad_dl.status_code, 403)

            # Valid listing does not leak full filesystem path
            ok_list = self.client.get(f"/shared/{localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(ok_list.status_code, 200)
            payload = ok_list.get_json()
            self.assertEqual(len(payload["files"]), 1)
            entry = payload["files"][0]
            self.assertEqual(entry["name"], "notes_resume.pdf")
            self.assertEqual(entry["size"], len(doc_bytes))
            self.assertNotIn(str(self.tmpdir.name), ok_list.get_data(as_text=True))

            # Home page renders both Send and Receive UI and author attribution
            page = self.client.get(f"/?token={localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(page.status_code, 200)
            html = page.get_data(as_text=True)
            self.assertIn("Receive from PC", html)
            self.assertIn("/shared/", html)
            self.assertIn("/download/", html)
            self.assertIn("github.com/itsthemaverick", html)

            # Valid download returns exact bytes
            with self.client.get(
                f"/download/{localdrop.TOKEN}/{file_id}",
                environ_base={"REMOTE_ADDR": "192.168.1.25"},
            ) as dl_resp:
                self.assertEqual(dl_resp.status_code, 200)
                self.assertEqual(dl_resp.data, doc_bytes)
                self.assertIn("attachment", dl_resp.headers.get("Content-Disposition", ""))

            # Disconnected / deleted file is automatically pruned
            doc_path.unlink()
            after_delete = self.client.get(f"/shared/{localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(after_delete.get_json()["files"], [])
            missing_dl = self.client.get(f"/download/{localdrop.TOKEN}/{file_id}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
            self.assertEqual(missing_dl.status_code, 404)
        finally:
            localdrop.shared_files.clear()

    def test_window_fits_1366x768_when_qt_available(self):
        if QT_STUBBED:
            self.skipTest("PyQt5 not installed in this environment")
        from PyQt5.QtWidgets import QApplication
        app_qt = QApplication.instance() or QApplication([])
        win = localdrop.LocalDropWindow()
        try:
            win.resize(1180, 669)
            win.tips_box.setVisible(True)
            win.firewall_banner.setVisible(True)
            win.test_banner.setVisible(True)
            win.address_row.setVisible(True)
            app_qt.processEvents()
            min_sz = win.minimumSizeHint()
            self.assertLessEqual(min_sz.width(), 1366)
            self.assertLessEqual(min_sz.height(), 728)

            # Verify desktop Send-to-Phone list operations
            sample = Path(self.tmpdir.name) / "report.txt"
            sample.write_text("hi", encoding="utf-8")
            win.add_shared_paths([sample])
            self.assertEqual(win.shared_list.count(), 1)
            self.assertTrue(win.clear_share_button.isEnabled())
            win.clear_shared_files()
            self.assertEqual(win.shared_list.count(), 0)
            self.assertFalse(win.clear_share_button.isEnabled())
        finally:
            localdrop.shared_files.clear()
            win.close()

    def test_reserve_destination_unique_suffixing(self):
        folder = Path(self.tmpdir.name)
        first = localdrop.reserve_destination(folder, "photo.jpg")
        second = localdrop.reserve_destination(folder, "photo.jpg")
        third = localdrop.reserve_destination(folder, "photo.jpg")
        self.assertEqual(first.name, "photo.jpg")
        self.assertEqual(second.name, "photo_1.jpg")
        self.assertEqual(third.name, "photo_2.jpg")

    def test_upload_no_files_returns_400(self):
        resp = self.client.post(
            f"/upload/{localdrop.TOKEN}",
            data={},
            content_type="multipart/form-data",
            environ_base={"REMOTE_ADDR": "192.168.1.25"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("No files", resp.get_json()["error"])

    def test_upload_insufficient_disk_space_returns_507(self):
        from unittest import mock
        fake_usage = type("Usage", (), {"total": 1000, "used": 990, "free": 10})()
        with mock.patch("main.shutil.disk_usage", return_value=fake_usage):
            resp = self.client.post(
                f"/upload/{localdrop.TOKEN}",
                data={"files": (io.BytesIO(b"hello"), "hello.txt")},
                content_type="multipart/form-data",
                environ_base={"REMOTE_ADDR": "192.168.1.25"},
            )
        self.assertEqual(resp.status_code, 507)
        self.assertIn("disk space", resp.get_json()["error"].lower())

    def test_upload_too_large_returns_413(self):
        prev_max = localdrop.app.config["MAX_CONTENT_LENGTH"]
        localdrop.app.config["MAX_CONTENT_LENGTH"] = 64
        try:
            resp = self.client.post(
                f"/upload/{localdrop.TOKEN}",
                data={"files": (io.BytesIO(b"x" * 256), "big.bin")},
                content_type="multipart/form-data",
                environ_base={"REMOTE_ADDR": "192.168.1.25"},
            )
            self.assertEqual(resp.status_code, 413)
        finally:
            localdrop.app.config["MAX_CONTENT_LENGTH"] = prev_max

    def test_device_approvals_release_all(self):
        mgr = localdrop.DeviceApprovals()
        mgr.enabled = True
        outcome = {}

        def waiter():
            outcome["allowed"] = mgr.check("192.168.1.99")

        t = threading.Thread(target=waiter)
        t.start()
        for _ in range(50):
            if "192.168.1.99" in mgr._pending:
                break
            threading.Event().wait(0.01)
        mgr.release_all()
        t.join(timeout=2)
        self.assertFalse(outcome.get("allowed", True))

    def test_security_headers_present(self):
        resp = self.client.get(f"/?token={localdrop.TOKEN}", environ_base={"REMOTE_ADDR": "192.168.1.25"})
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
        self.assertEqual(resp.headers.get("Referrer-Policy"), "no-referrer")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")


if __name__ == "__main__":
    unittest.main()
