"""Screenshots of the ESD chain: the three inputs, and the summary after it.

    QT_QPA_PLATFORM=offscreen python3 tests/make_chain_shots.py [out folder]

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
    folder = os.path.join(os.path.expanduser("~"), "orca-chain")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1400, 1340)
    window = shots.make_window(app, folder, "chain", orca_path=shots.STUB_ORCA)
    # Run in the scratch folder, so nothing lands beside the repository's data.
    local = os.path.join(folder, "alanine.xyz")
    shutil.copy(ALANINE, local)
    window.load_xyz_file(local)
    window.job_box.setCurrentIndex(window.job_box.findData("esd_chain"))
    window._update_job_fields()
    shots.pump(app, 0.4)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_esd_chain_job.png"))
    print(window.preview_message.text())
    # The pane scrolls: the last step, where the Hessian paths are filled in.
    from PySide6.QtGui import QTextCursor
    text = window.input_preview.toPlainText()
    cursor = window.input_preview.textCursor()
    cursor.setPosition(max(0, text.find("%esd")))
    window.input_preview.setTextCursor(cursor)
    window.input_preview.centerCursor()
    shots.pump(app, 0.3)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_esd_chain_hessians.png"))

    shots.SIZE = (1600, 1250)
    shots.run_job(app, window)
    shots.pump(app, 0.5)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_esd_chain_results.png"))
    print(window.summary.job_rows())
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
