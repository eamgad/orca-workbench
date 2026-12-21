"""Screenshots of the drawn spectra and the two cases with nothing to draw.

    QT_QPA_PLATFORM=offscreen python3 tests/make_spectrum_shots.py [out]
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
from orca_workbench import analysis, spectra  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402
from orca_workbench.spectrum_window import SpectrumWindow  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    OPT_FREQ = handle.read()
with open(os.path.join(HERE, "fixtures", "formaldehyde_nmr.out"), encoding="utf-8",
          errors="replace") as handle:
    NMR_OUT = handle.read()

# A shielding summary for a nucleus with no TMS value in the program, so the
# no-reference case can be seen.
FLUORINE = """--------------------------------
CHEMICAL SHIELDING SUMMARY (ppm)
--------------------------------

  Nucleus  Element    Isotropic     Anisotropy
  -------  -------  ------------   ------------
      0       F           -12.480         41.220
      1       F           -45.910         33.004
"""


def grab(app, widget, path, size):
    widget.resize(*size)
    widget.show()
    shots.pump(app, 0.6)
    widget.repaint()
    shots.pump(app, 0.3)
    widget.grab().save(path, "PNG")
    print(os.path.basename(path), size)


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    app = build_app([])

    section = analysis.section(analysis.IR_RAMAN, OPT_FREQ)
    ir = spectra.ir_spectrum(*section.spectrum_payload)
    window = SpectrumWindow(ir)
    grab(app, window, os.path.join(out_dir, "screenshot_spectrum_ir.png"), (900, 640))
    window.close()

    nmr_section = analysis.section(analysis.NMR, NMR_OUT)
    shieldings, references = nmr_section.spectrum_payload
    window = SpectrumWindow(
        spectra.nmr_spectrum(shieldings, "H", references["H"]),
        elements=sorted(references), references=references,
        builder=lambda element, reference: spectra.nmr_spectrum(shieldings, element, reference),
        shieldings=shieldings,
    )
    window.element_box.setCurrentText("H")
    grab(app, window, os.path.join(out_dir, "screenshot_spectrum_nmr.png"), (900, 640))
    window.close()

    # No intensity column: the stub's frequency run prints wavenumbers only.
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    runner = shots.make_window(app, folder, "spec-no-intensity", orca_path=shots.STUB_ORCA)
    runner.job_box.setCurrentIndex(runner.job_box.findData("frequency"))
    shots.pump(app, 0.2)
    shots.run_job(app, runner)
    shots.pump(app, 0.3)
    text = runner._last_result.output_text
    runner.close()
    shots.pump(app, 0.2)
    dialog = AnalysisDialog(analysis.section(analysis.IR_RAMAN, text))
    dialog.make_spectrum_window()
    grab(app, dialog, os.path.join(out_dir, "screenshot_spectrum_no_intensity.png"),
         (820, 620))
    dialog.close()

    # No reference for the element: fluorine has no TMS value built in.
    dialog = AnalysisDialog(analysis.section(analysis.NMR, FLUORINE))
    window = dialog.make_spectrum_window()
    grab(app, window, os.path.join(out_dir, "screenshot_spectrum_no_reference.png"),
         (900, 640))
    window.close()
    dialog.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
