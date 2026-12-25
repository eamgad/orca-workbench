"""Screenshots of a finished chain opened again from its record.

    QT_QPA_PLATFORM=offscreen python3 tests/make_chain_record_shots.py [out folder]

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
    folder = os.path.join(os.path.expanduser("~"), "orca-chain-record")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1500, 1150)
    window = shots.make_window(app, folder, "record", orca_path=shots.STUB_ORCA)
    local = os.path.join(folder, "alanine.xyz")
    shutil.copy(os.path.join(HERE, "data", "alanine.xyz"), local)
    window.load_xyz_file(local)
    window.job_box.setCurrentIndex(window.job_box.findData("esd_chain"))
    window._update_job_fields()
    shots.run_job(app, window)
    shots.pump(app, 0.6)
    record = sorted(
        os.path.join(folder, name) for name in os.listdir(folder)
        if name.endswith("_esd_chain.txt")
    )[0]
    window.close()

    # A new window, as he would open the record tomorrow.
    reopened = shots.make_window(app, folder, "record2", orca_path=shots.STUB_ORCA)
    shots.pump(app, 0.3)
    reopened.load_output_file(record)
    shots.pump(app, 0.5)
    shots.grab(app, reopened, os.path.join(out_dir, "screenshot_chain_reopened.png"))

    reopened.open_summary_page()
    shots.pump(app, 0.5)
    page = reopened.summary_page
    page.resize(1100, 980)
    shots.pump(app, 0.3)
    shots.grab(app, page, os.path.join(out_dir, "screenshot_chain_record_page.png"))
    page.close()

    # One step of the chain, opened from the record, with its own charts.
    reopened.summary.file_box.setCurrentIndex(2)
    shots.pump(app, 0.3)
    reopened.open_summary_page()
    shots.pump(app, 0.5)
    page = reopened.summary_page
    page.resize(1100, 980)
    shots.pump(app, 0.3)
    shots.grab(app, page, os.path.join(out_dir, "screenshot_chain_step.png"))
    page.close()

    # And a record whose step file is gone.
    gone = os.path.join(os.path.expanduser("~"), "orca-chain-record-gone")
    os.makedirs(gone, exist_ok=True)
    for name in os.listdir(folder):
        if name.startswith("alanine"):
            shutil.copy(os.path.join(folder, name), os.path.join(gone, name))
    missing = os.path.join(gone, "alanine_esd_2_s1.out")
    if os.path.exists(missing):
        os.remove(missing)
    third = shots.make_window(app, gone, "record3", orca_path=shots.STUB_ORCA)
    shots.pump(app, 0.3)
    third.load_output_file(os.path.join(gone, os.path.basename(record)))
    shots.pump(app, 0.4)
    third.summary.file_box.setCurrentIndex(2)
    shots.pump(app, 0.3)
    shots.grab(app, third, os.path.join(out_dir, "screenshot_chain_missing.png"))
    third.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
