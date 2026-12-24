"""Screenshots of the partition job: both inputs, and the summary after a run.

    QT_QPA_PLATFORM=offscreen python3 tests/make_logp_shots.py [out folder]

The numbers in the summary come from tests/stub_orca.py, which shifts the
1-octanol Gibbs energy by a fixed amount so the two runs differ; they are the
stand-in's, not ORCA's, and the picture is of the window, not of a result.
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1400, 1180)
    window = shots.make_window(app, folder, "logp", orca_path=shots.STUB_ORCA)
    if os.path.exists(ALANINE):
        window.load_xyz_file(ALANINE)
    window.job_box.setCurrentIndex(window.job_box.findData("logp"))
    window.method_box.setEditText("B3LYP")
    window.basis_box.setEditText("def2-SVP")
    window._update_job_fields()
    shots.pump(app, 0.4)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_logp_job.png"))
    print(window.preview_message.text())
    print(window.input_preview.toPlainText()[:120].replace("\n", " | "))

    shots.SIZE = (1600, 1200)
    shots.run_job(app, window)
    shots.pump(app, 0.5)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_logp_results.png"))
    print(window.summary.job_rows())
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
