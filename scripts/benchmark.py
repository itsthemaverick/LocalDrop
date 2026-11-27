#!/usr/bin/env python3
"""Reproducible local HTTP transfer benchmark for LocalDrop.

Starts LocalDrop's real Flask/Werkzeug threaded server on loopback (127.0.0.1)
and measures end-to-end multipart upload (Phone -> PC path) and file download
(PC -> Phone path) throughput across configurable payload sizes and repetitions.

Note: Loopback measurements exercise LocalDrop's HTTP stack, multipart parsing,
and disk I/O without physical Wi-Fi (IEEE 802.11) airtime or phone hardware
bottlenecks. They are NOT a guarantee of real-world wireless transfer speeds.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import sys
import tempfile
import threading
import time
import types
import uuid

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ensure_qt_stub() -> None:
    """Allow importing main.py in headless environments without a Qt display."""
    try:
        import PyQt5  # noqa: F401
        return
    except ImportError:
        pass

    class _Dummy:
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, _name):
            return lambda *a, **k: _Dummy()

    qtcore = types.ModuleType("PyQt5.QtCore")
    qtcore.Qt = types.SimpleNamespace(
        AlignCenter=0, AlignHCenter=0, AlignVCenter=0, NoPen=0,
        PointingHandCursor=0, TextSelectableByMouse=0, RichText=1, UserRole=256,
        AA_EnableHighDpiScaling=0, AA_UseHighDpiPixmaps=0, ScrollBarAlwaysOff=0,
    )
    qtcore.pyqtSignal = lambda *a, **k: types.SimpleNamespace(connect=lambda fn: None, emit=lambda *a: None)
    qtcore.QObject = _Dummy
    qtcore.QRect = _Dummy
    qtcore.QSize = _Dummy
    qtcore.QTimer = types.SimpleNamespace(singleShot=lambda *a, **k: None)
    qtcore.QStandardPaths = types.SimpleNamespace(DesktopLocation=0, writableLocation=lambda _loc: tempfile.gettempdir())
    qtgui = types.ModuleType("PyQt5.QtGui")
    for name in ("QColor", "QFont", "QIcon", "QPainter", "QPixmap"):
        setattr(qtgui, name, _Dummy)
    qtwidgets = types.ModuleType("PyQt5.QtWidgets")
    for name in (
        "QApplication", "QCheckBox", "QComboBox", "QFileDialog", "QFrame",
        "QHBoxLayout", "QLabel", "QListWidget", "QListWidgetItem", "QMessageBox",
        "QPushButton", "QScrollArea", "QSizePolicy", "QStyle", "QSystemTrayIcon",
        "QVBoxLayout", "QWidget",
    ):
        setattr(qtwidgets, name, _Dummy)
    pyqt5 = types.ModuleType("PyQt5")
    sys.modules.update({
        "PyQt5": pyqt5,
        "PyQt5.QtCore": qtcore,
        "PyQt5.QtGui": qtgui,
        "PyQt5.QtWidgets": qtwidgets,
    })


def _get_ram_gb() -> str:
    if sys.platform.startswith("win"):
        class _MemStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        mem = _MemStatus()
        mem.dwLength = ctypes.sizeof(_MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            return f"{mem.ullTotalPhys / (1024 ** 3):.1f} GiB"
    elif Path("/proc/meminfo").exists():
        for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return f"{kb / (1024 ** 2):.1f} GiB"
    return "Unknown"


def _multipart_body(filename: str, payload: bytes) -> tuple[bytes, str]:
    boundary = f"----LocalDropBench{uuid.uuid4().hex}"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + payload + tail, f"multipart/form-data; boundary={boundary}"


def run_benchmark(sizes_mb: list[int], reps: int) -> dict:
    _ensure_qt_stub()
    from werkzeug.serving import make_server
    import main as localdrop

    localdrop.setup_logging()
    tmpdir = Path(tempfile.mkdtemp(prefix="localdrop_bench_"))
    prev_folder = localdrop.app.config["UPLOAD_FOLDER"]
    prev_approval = localdrop.approvals.enabled
    localdrop.app.config["UPLOAD_FOLDER"] = tmpdir / "received"
    localdrop.approvals.enabled = False
    localdrop.shared_files.clear()

    server = make_server("127.0.0.1", 0, localdrop.app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    results: list[dict] = []
    try:
        for size_mb in sizes_mb:
            num_bytes = size_mb * 1024 * 1024
            payload = os.urandom(num_bytes)

            # Upload benchmark (POST /upload/<token>)
            body, content_type = _multipart_body(f"bench_{size_mb}mb.bin", payload)
            upload_durations: list[float] = []
            for _ in range(reps):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                t0 = time.perf_counter()
                conn.request(
                    "POST",
                    f"/upload/{localdrop.TOKEN}",
                    body=body,
                    headers={"Content-Type": content_type},
                )
                resp = conn.getresponse()
                resp.read()
                t1 = time.perf_counter()
                conn.close()
                if resp.status != 200:
                    raise RuntimeError(f"Upload failed with HTTP {resp.status}")
                upload_durations.append(t1 - t0)

            # Download benchmark (GET /download/<token>/<file_id>)
            src_file = tmpdir / f"share_{size_mb}mb.bin"
            src_file.write_bytes(payload)
            added = localdrop.shared_files.add([src_file])
            file_id = added[0].file_id

            download_durations: list[float] = []
            for _ in range(reps):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                t0 = time.perf_counter()
                conn.request("GET", f"/download/{localdrop.TOKEN}/{file_id}")
                resp = conn.getresponse()
                received_bytes = resp.read()
                t1 = time.perf_counter()
                conn.close()
                if resp.status != 200 or len(received_bytes) != num_bytes:
                    raise RuntimeError(f"Download failed: HTTP {resp.status}, bytes={len(received_bytes)}")
                download_durations.append(t1 - t0)

            localdrop.shared_files.clear()

            for direction, durs in (("upload", upload_durations), ("download", download_durations)):
                mean_s = statistics.mean(durs)
                median_s = statistics.median(durs)
                mib_s = (num_bytes / (1024 * 1024)) / mean_s
                mb_s = (num_bytes / 1_000_000) / mean_s
                results.append({
                    "direction": direction,
                    "size_mib": size_mb,
                    "bytes": num_bytes,
                    "repetitions": reps,
                    "durations_s": [round(d, 4) for d in durs],
                    "mean_s": round(mean_s, 4),
                    "median_s": round(median_s, 4),
                    "mean_mib_per_s": round(mib_s, 2),
                    "mean_mb_per_s": round(mb_s, 2),
                })
    finally:
        server.shutdown()
        server.server_close()
        localdrop.app.config["UPLOAD_FOLDER"] = prev_folder
        localdrop.approvals.enabled = prev_approval
        localdrop.shared_files.clear()
        shutil.rmtree(tmpdir, ignore_errors=True)

    return {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "app_version": localdrop.APP_VERSION,
        "network_type": "Loopback (127.0.0.1) — localhost TCP socket; no physical Wi-Fi airtime",
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "processor": platform.processor() or "Unknown",
        "cpu_count": os.cpu_count(),
        "ram": _get_ram_gb(),
        "python": platform.python_version(),
        "limitations": [
            "Runs over 127.0.0.1 loopback on a single machine; excludes IEEE 802.11 Wi-Fi airtime, router/hotspot latency, and mobile browser overhead.",
            "Payload is generated in RAM before timing upload; disk write speed (atomic .part + os.replace) is included in upload timing.",
            "Device approval prompts were disabled during the automated run.",
        ],
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark LocalDrop local HTTP upload/download throughput.")
    parser.add_argument("--sizes-mb", type=int, nargs="+", default=[1, 10, 50], help="Payload sizes in MiB (default: 1 10 50)")
    parser.add_argument("--reps", type=int, default=3, help="Repetitions per size and direction (default: 3)")
    parser.add_argument("--json-out", type=Path, help="Optional path to save JSON results")
    args = parser.parse_args()

    report = run_benchmark(args.sizes_mb, args.reps)
    print(f"LocalDrop Benchmark ({report['date']})")
    print(f"OS: {report['os']} | Arch: {report['machine']} | CPUs: {report['cpu_count']} | RAM: {report['ram']} | Python: {report['python']}")
    print(f"Network: {report['network_type']}")
    print()
    print(f"{'Direction':<10} {'Size (MiB)':>10} {'Reps':>6} {'Mean (s)':>10} {'Median (s)':>10} {'MiB/s':>10} {'MB/s':>10}")
    print("-" * 72)
    for row in report["results"]:
        print(
            f"{row['direction']:<10} {row['size_mib']:>10} {row['repetitions']:>6} "
            f"{row['mean_s']:>10.4f} {row['median_s']:>10.4f} {row['mean_mib_per_s']:>10.2f} {row['mean_mb_per_s']:>10.2f}"
        )
    print("\nLimitations:")
    for note in report["limitations"]:
        print(f"  - {note}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved JSON report to {args.json_out}")


if __name__ == "__main__":
    main()
