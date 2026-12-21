"""Screenshots of the five Output analysis views, and of the absent case.

    QT_QPA_PLATFORM=offscreen python3 tests/make_analysis_shots.py [out]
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
from orca_workbench import analysis  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402


def run(app, folder, key, tag):
    window = shots.make_window(app, folder, tag, orca_path=shots.STUB_ORCA)
    window.job_box.setCurrentIndex(window.job_box.findData(key))
    shots.pump(app, 0.2)
    shots.run_job(app, window)
    shots.pump(app, 0.3)
    text = window._last_result.output_text
    window.close()
    shots.pump(app, 0.2)
    return text


def shot(app, out_dir, name, section):
    dialog = AnalysisDialog(section)
    dialog.resize(820, 600)
    dialog.show()
    shots.pump(app, 0.5)
    dialog.repaint()
    shots.pump(app, 0.2)
    path = os.path.join(out_dir, name)
    dialog.grab().save(path, "PNG")
    print(name, "| present:", section.present, "| rows:", len(section.rows),
          len(section.second_rows))
    dialog.close()
    shots.pump(app, 0.2)


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    freq_text = run(app, folder, "frequency", "an-freq")
    tddft_text = run(app, folder, "tddft_absorption", "an-tddft")
    nmr_text = run(app, folder, "nmr", "an-nmr")
    sp_text = run(app, folder, "single_point", "an-sp")

    shot(app, out_dir, "screenshot_analysis_mo_energy.png",
         analysis.section(analysis.MO_ENERGY, freq_text))
    shot(app, out_dir, "screenshot_analysis_ir_raman.png",
         analysis.section(analysis.IR_RAMAN, freq_text))
    shot(app, out_dir, "screenshot_analysis_thermodynamic.png",
         analysis.section(analysis.THERMODYNAMIC, freq_text))
    shot(app, out_dir, "screenshot_analysis_td_dft.png",
         analysis.section(analysis.TD_DFT, tddft_text))
    shot(app, out_dir, "screenshot_analysis_nmr.png",
         analysis.section(analysis.NMR, nmr_text))
    # A single point has no excited states: this is the absent case.
    shot(app, out_dir, "screenshot_analysis_absent.png",
         analysis.section(analysis.TD_DFT, sp_text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
