"""Screenshots of 1.8.15: the multiscale layer, and the rotatory strengths.

    QT_QPA_PLATFORM=offscreen python3 tests/make_multiscale_shots.py [out]

The first picture is a real form: caffeine, two rings ticked into the QM layer,
the input the window writes for it. The second is the summary panel filled from
the TD-DFT example in tests/test_results.py, whose CD table is ORCA's own layout.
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
from orca_workbench import results as orca_results  # noqa: E402
from test_results import CD_EXAMPLE, TDDFT_EXAMPLE  # noqa: E402

CAFFEINE = os.path.join(HERE, "data", "caffeine.sdf")


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    shots.SIZE = (1400, 1180)
    window = shots.make_window(app, folder, "multiscale", orca_path=shots.STUB_ORCA)
    window.load_geometry_file(CAFFEINE)
    window.job_box.setCurrentIndex(window.job_box.findData("oniom2"))
    window.method_box.setEditText("B3LYP")
    window.basis_box.setEditText("def2-TZVP")
    # The purine rings: the first ten atoms of caffeine's SD record.
    window.atom_model.set_qm(range(10))
    window.oniom_level_box.setCurrentIndex(
        window.oniom_level_box.findData("xtb1")
    )
    window._update_job_fields()
    shots.pump(app, 0.4)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_multiscale.png"))
    print(window.qm_layer_label.text())
    print(window.input_preview.toPlainText().splitlines()[:8])
    window.close()
    shots.pump(app, 0.2)

    shots.SIZE = (1800, 1150)
    window = shots.make_window(app, folder, "ord", orca_path=shots.STUB_ORCA)
    window.load_geometry_file(CAFFEINE)
    rows, block, label = orca_results.job_rows(
        "tddft_absorption", TDDFT_EXAMPLE + CD_EXAMPLE
    )
    window.summary.show_job_results(rows, block, label)
    shots.pump(app, 0.4)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_ord_results.png"))
    print(window.summary.job_rows())
    window.close()
    shots.pump(app, 0.2)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
