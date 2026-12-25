"""Screenshots of the vibronic window: the default window, and the full grid.

    QT_QPA_PLATFORM=offscreen python3 tests/make_vibronic_shots.py [out folder]

The curve is a stand-in shaped like the benzene run's, not ORCA's own output.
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


def write_spectrum(path: str) -> None:
    peak_cm, width = 42204.2, 700.0
    grid = sorted({float(value) for value in range(10800, 173001, 1000)} | {peak_cm})
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("#  Energy(cm-1)   TotalSpectrum   IntensityFC   IntensityHT\n")
        for energy in grid:
            total = 1.0e-3 * 2.718281828 ** (-0.5 * ((energy - peak_cm) / width) ** 2)
            handle.write(f"{energy:12.1f} {total:16.8e} {0.62 * total:16.8e} "
                         f"{0.38 * total:16.8e}\n")


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-vibronic")
    os.makedirs(folder, exist_ok=True)
    write_spectrum(os.path.join(folder, "benzene_esd_3_spectrum.spectrum"))
    app = build_app([])
    text = ("The absorption spectrum was saved in "
            "benzene_esd_3_spectrum.spectrum\n")
    section = analysis.section(analysis.VIBRONIC, text)
    dialog = AnalysisDialog(section,
                            output_path=os.path.join(folder, "benzene_esd_3_spectrum.out"),
                            output_text=text)
    window = dialog.make_spectrum_file_window()
    window.resize(1000, 700)
    window.show()
    shots.pump(app, 0.4)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_vibronic_window.png"))
    window.show_full_range()
    shots.pump(app, 0.3)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_vibronic_full.png"))
    # The FC curve flat and the HT curve carrying the band, at a glance.
    window.show_full_range()
    window.xmin_box.setValue(40000.0)
    window.xmax_box.setValue(44500.0)
    shots.pump(app, 0.3)
    shots.grab(app, window, os.path.join(out_dir, "screenshot_vibronic_curves.png"))
    window.close()
    dialog.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
