"""The stage-three pictures: the summary panel after a real optimisation and
after a frequency job, both run against tests/stub_orca.py.

    QT_QPA_PLATFORM=offscreen python3 tests/make_stage_three_shots.py [out]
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

# Taller than the default picture size: the summary panel carries six extra
# rows for a frequency job and they have to be legible in the image.
shots.SIZE = (1400, 1080)
from orca_workbench.app import build_app  # noqa: E402


def shot(app, out_dir: str, key: str, filename: str) -> None:
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    window = shots.make_window(app, folder, f"results-{key}", orca_path=shots.STUB_ORCA)
    window.job_box.setCurrentIndex(window.job_box.findData(key))
    shots.pump(app, 0.2)
    shots.run_job(app, window)
    shots.pump(app, 0.4)
    print(key, "->", window.summary.job_rows())
    shots.grab(app, window, os.path.join(out_dir, filename))
    window.close()
    shots.pump(app, 0.2)


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    app = build_app([])
    shot(app, out_dir, "optimization", "screenshot_opt_results.png")
    shot(app, out_dir, "frequency", "screenshot_freq_results.png")
    shot(app, out_dir, "nmr", "screenshot_nmr_results.png")
    shot(app, out_dir, "tddft_absorption", "screenshot_tddft_results.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
