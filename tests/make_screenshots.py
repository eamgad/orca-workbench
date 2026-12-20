"""Render the screenshots used in the README and the hand-over.

    QT_QPA_PLATFORM=offscreen python3 tests/make_screenshots.py [output folder]

The stage-two pictures use a real Avogadro 2 when ORCA_WORKBENCH_AVOGADRO names
one (see tests/run_avogadro_headless.sh for a headless Linux setup). Without it
they fall back to the fake peer in tests/fake_avogadro.py, whose "picture" is a
plain dark rectangle, so the difference is obvious in the image itself.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QEventLoop, QSettings, QTimer  # noqa: E402

from fake_avogadro import FakeAvogadro  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

STUB_ORCA = os.path.join(HERE, "stub_orca.py")
WATER_XYZ = os.path.join(HERE, "data", "water.xyz")
REAL_AVOGADRO = os.environ.get("ORCA_WORKBENCH_AVOGADRO", "")
SIZE = (1400, 900)


def pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def wait_idle(app, window, timeout: float = 120.0) -> bool:
    end = time.time() + timeout
    started = time.time()
    while time.time() < end:
        app.processEvents()
        if not window.avogadro_bridge.is_busy() and time.time() - started > 0.3:
            return True
        time.sleep(0.02)
    return False


def run_job(app, window, timeout: float = 120.0) -> None:
    done = {"finished": False}
    loop = QEventLoop()

    def on_done() -> None:
        done["finished"] = True
        loop.quit()

    window.job_finished.connect(on_done)
    window.run_job()
    if not done["finished"]:
        QTimer.singleShot(int(timeout * 1000), loop.quit)
        loop.exec()
    window.job_finished.disconnect(on_done)


def grab(app, window, path: str) -> None:
    window.resize(*SIZE)
    window.show()
    pump(app, 0.5)
    window.repaint()
    pump(app, 0.3)
    pixmap = window.grab()
    pixmap.save(path, "PNG")
    print(f"wrote {path} ({pixmap.width()}x{pixmap.height()})")


def make_window(app, folder: str, tag: str, orca_path: str = "",
                avogadro_path: str = "", socket_name: str = ""):
    settings = Settings(
        QSettings(os.path.join(folder, f"settings-{tag}.ini"), QSettings.IniFormat)
    )
    if orca_path:
        settings.set_orca_path(orca_path)
    if avogadro_path:
        settings.set_avogadro_path(avogadro_path)
    if socket_name:
        settings.set_avogadro_socket(socket_name)
    settings.set_last_directory(folder)
    window = MainWindow(settings)
    window.avogadro_bridge.start_timeout = 90.0 if REAL_AVOGADRO else 5.0
    window.avogadro_bridge.request_timeout = 20.0 if REAL_AVOGADRO else 2.0
    water = os.path.join(folder, "water.xyz")
    if not os.path.isfile(water):
        shutil.copy(WATER_XYZ, water)
    window.load_xyz_file(water)
    window.show()
    pump(app, 0.2)
    return window


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    app = build_app([])
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="orca-shots-")

    # -- stage one: a finished job --------------------------------------
    window = make_window(app, folder, "finished", orca_path=STUB_ORCA)
    run_job(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_finished_job.png"))
    window.close()
    pump(app, 0.2)

    # -- stage one: ORCA not found --------------------------------------
    window = make_window(app, folder, "no-orca", orca_path="/opt/orca_7_0/orca")
    run_job(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_missing_orca.png"))
    window.close()
    pump(app, 0.2)

    # -- stage two: the 3D pane working ---------------------------------
    socket_name = f"avo-shots-{os.getpid()}"
    peers: list[FakeAvogadro] = []
    if REAL_AVOGADRO:
        avogadro_path = REAL_AVOGADRO
        print("using a real Avogadro:", avogadro_path)
    else:
        avogadro_path = STUB_ORCA  # any runnable file; the peer is already up
        peers.append(FakeAvogadro(socket_name).start())
        print("no ORCA_WORKBENCH_AVOGADRO set: using the fake peer")
    window = make_window(app, folder, "avogadro", orca_path=STUB_ORCA,
                         avogadro_path=avogadro_path, socket_name=socket_name)
    window.avogadro.open_button.click()
    wait_idle(app, window)
    run_job(app, window)          # a finished job also pushes ORCA's coordinates
    wait_idle(app, window)
    pump(app, 0.4)
    grab(app, window, os.path.join(out_dir, "screenshot_avogadro_working.png"))
    window.avogadro_bridge.stop_instance()
    window.close()
    pump(app, 0.3)
    for peer in peers:
        peer.stop()
    peers.clear()

    # -- stage two: Avogadro not installed -------------------------------
    window = make_window(app, folder, "avo-missing", orca_path=STUB_ORCA,
                         avogadro_path=os.path.join(folder, "nowhere", "avogadro2.exe"))
    window.avogadro.send_button.click()
    wait_idle(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_avogadro_not_installed.png"))
    window.close()
    pump(app, 0.2)

    # -- stage two: installed, not running -------------------------------
    window = make_window(app, folder, "avo-idle", orca_path=STUB_ORCA,
                         avogadro_path=REAL_AVOGADRO or STUB_ORCA,
                         socket_name=f"avo-shots-idle-{os.getpid()}")
    window.avogadro.pull_button.click()
    wait_idle(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_avogadro_not_running.png"))
    window.close()
    pump(app, 0.2)

    # -- stage two: the socket does not answer ---------------------------
    silent_name = f"avo-shots-silent-{os.getpid()}"
    silent = FakeAvogadro(silent_name, mode="silent").start()
    window = make_window(app, folder, "avo-silent", orca_path=STUB_ORCA,
                         avogadro_path=STUB_ORCA, socket_name=silent_name)
    window.avogadro.send_button.click()
    wait_idle(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_avogadro_no_answer.png"))
    window.close()
    silent.stop()
    pump(app, 0.2)

    # -- stage two: a version without the calls we need ------------------
    old_name = f"avo-shots-old-{os.getpid()}"
    old = FakeAvogadro(old_name, mode="old").start()
    window = make_window(app, folder, "avo-old", orca_path=STUB_ORCA,
                         avogadro_path=STUB_ORCA, socket_name=old_name)
    window.avogadro.send_button.click()
    wait_idle(app, window)
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_avogadro_old_version.png"))
    window.close()
    old.stop()

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def job_type_shot(out_dir: str) -> None:
    """The job type selector, with a scan's extra field and the input it writes."""
    app = build_app([])
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    window = make_window(app, folder, "jobtypes", orca_path=STUB_ORCA)
    index = window.job_box.findData("relaxed_scan")
    window.job_box.setCurrentIndex(index)
    window.scan_edit.setText("B 0 1 = 1.35, 1.10, 12")
    pump(app, 0.3)
    grab(app, window, os.path.join(out_dir, "screenshot_job_types.png"))
    window.close()
    pump(app, 0.2)
