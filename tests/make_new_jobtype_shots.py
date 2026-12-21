"""Screenshots of the ten job types that used to be greyed, plus two results.

    QT_QPA_PLATFORM=offscreen python3 tests/make_new_jobtype_shots.py [out]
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

shots.SIZE = (1400, 1080)
RESULTS_SIZE = (1400, 1180)

# What each form is filled with, so the picture shows a complete job.
FIELDS = {
    "unrelaxed_scan": {"scan_edit": "B 0 1 = 1.35, 1.10, 12"},
    "esd_absorption": {
        "gs_hessian_edit": "water_gs.hess", "es_hessian_edit": "water_s1.hess",
    },
    "esd_fluorescence": {
        "gs_hessian_edit": "water_gs.hess", "es_hessian_edit": "water_s1.hess",
    },
    "esd_phosphorescence": {
        "gs_hessian_edit": "water_gs.hess", "ts_hessian_edit": "water_t1.hess",
    },
    "esd_isc": {
        "isc_i_hessian_edit": "water_s1.hess", "isc_f_hessian_edit": "water_t1.hess",
        "dele_edit": "11548", "socme_re_edit": "0.0", "socme_im_edit": "1.45e-5",
    },
    "oniom2": {
        "qm_atoms_edit": "{0:3}", "oniom_method_edit": "PBE D3BJ DEF2-SVP",
    },
}


def window_for(app, folder, tag):
    window = shots.make_window(app, folder, tag, orca_path=shots.STUB_ORCA)
    return window


def show(app, out_dir, folder, key, filename, run=False, method="", basis=""):
    window = window_for(app, folder, f"jt-{key}")
    if method:
        window.method_box.setEditText(method)
    if basis:
        window.basis_box.setEditText(basis)
    window.job_box.setCurrentIndex(window.job_box.findData(key))
    for attribute, value in FIELDS.get(key, {}).items():
        getattr(window, attribute).setText(value)
    window._update_job_fields()
    shots.pump(app, 0.3)
    if run:
        shots.SIZE = RESULTS_SIZE
        shots.run_job(app, window)
        shots.pump(app, 0.4)
        print(key, "->", window.summary.job_rows())
    shots.grab(app, window, os.path.join(out_dir, filename))
    window.close()
    shots.pump(app, 0.2)


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    for key in (
        "numfreq_raman", "unrelaxed_scan", "esd_s0_opt", "esd_s1_opt",
        "esd_t1_opt", "esd_absorption", "esd_fluorescence",
        "esd_phosphorescence", "esd_isc", "oniom2",
    ):
        show(app, out_dir, folder, key, f"screenshot_jobtype_{key}.png",
             method="BP86" if key == "oniom2" else "",
             basis="def2-TZVP" if key == "oniom2" else "")

    show(app, out_dir, folder, "numfreq_raman", "screenshot_raman_results.png",
         run=True)
    show(app, out_dir, folder, "esd_fluorescence", "screenshot_esd_results.png",
         run=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
