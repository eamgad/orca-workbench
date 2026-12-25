"""Screenshots of the summary as a page, and the pane beside it.

    QT_QPA_PLATFORM=offscreen python3 tests/make_summary_page_shots.py [out folder]

The numbers are the test stand-in's, not ORCA's.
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


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-summary-page")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1500, 1150)
    window = shots.make_window(app, folder, "page", orca_path=shots.STUB_ORCA)
    local = os.path.join(folder, "alanine.xyz")
    shutil.copy(os.path.join(HERE, "data", "alanine.xyz"), local)
    window.load_xyz_file(local)
    window.job_box.setCurrentIndex(window.job_box.findData("esd_chain"))
    window._update_job_fields()
    shots.run_job(app, window)
    shots.pump(app, 0.6)
    # The pane with the two buttons, and the split he can drag.
    shots.grab(app, window, os.path.join(out_dir, "screenshot_summary_pane.png"))

    window.open_summary_page()
    shots.pump(app, 0.5)
    page = window.summary_page
    page.resize(1100, 900)
    shots.pump(app, 0.3)
    shots.grab(app, page, os.path.join(out_dir, "screenshot_summary_page.png"))
    page.close()

    # One step file's own view: its summary and its own charts.
    window.summary.file_box.setCurrentIndex(2)
    shots.pump(app, 0.3)
    window.open_summary_page()
    shots.pump(app, 0.5)
    page = window.summary_page
    page.resize(1100, 980)
    shots.pump(app, 0.3)
    shots.grab(app, page, os.path.join(out_dir, "screenshot_file_charts.png"))
    page.close()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
