"""Screenshots of the Save report button, and the report it writes.

    QT_QPA_PLATFORM=offscreen python3 tests/make_report_shots.py [out folder]

The numbers are the test stand-in's, not ORCA's: the picture is of the window,
not of a calculation.
"""
from __future__ import annotations

import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("STUB_ORCA_DELAY", "0.002")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import make_screenshots as shots  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402

ALANINE = os.path.join(HERE, "data", "alanine.xyz")


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-report")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1500, 1150)
    window = shots.make_window(app, folder, "report", orca_path=shots.STUB_ORCA)
    local = os.path.join(folder, "alanine.xyz")
    shutil.copy(ALANINE, local)
    window.load_xyz_file(local)
    window.job_box.setCurrentIndex(window.job_box.findData("logp"))
    window._update_job_fields()
    shots.pump(app, 0.4)
    shots.run_job(app, window)
    shots.pump(app, 0.6)
    # The pane is scrolled to the top, where the button and the first rows are.
    shots.grab(app, window, os.path.join(out_dir, "screenshot_report_save.png"))

    path = os.path.join(folder, "alanine_logp_report.txt")
    from unittest import mock
    from orca_workbench import main_window as mw
    with mock.patch.object(mw.QFileDialog, "getSaveFileName",
                           return_value=(path, "Text files (*.txt)")):
        window.save_report()
    shots.pump(app, 0.3)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_report_saved.png"))

    target = os.path.join(out_dir, "example_report_logp.txt")
    shutil.copy(path, target)
    print("report:", target, os.path.getsize(target), "bytes")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
