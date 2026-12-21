"""The spectra: peaks, broadening, the CSV, and the two plot windows."""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from orca_workbench import analysis, spectra  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402

with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
          errors="replace") as handle:
    OPT_FREQ = handle.read()
with open(os.path.join(HERE, "fixtures", "formaldehyde_nmr.out"), encoding="utf-8",
          errors="replace") as handle:
    NMR_OUT = handle.read()


class IrTableTests(unittest.TestCase):
    def test_real_ir_table(self):
        rows = orca_parser.parse_ir_spectrum(OPT_FREQ)
        self.assertIsNotNone(rows)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].mode, 6)
        self.assertAlmostEqual(rows[0].frequency, 1637.67)
        self.assertAlmostEqual(rows[0].intensity, 55.30)

    def test_no_ir_table(self):
        self.assertIsNone(orca_parser.parse_ir_spectrum("VIBRATIONAL FREQUENCIES\n"))


class IrSpectrumTests(unittest.TestCase):
    def setUp(self):
        section = analysis.section(analysis.IR_RAMAN, OPT_FREQ)
        self.frequencies, self.ir_modes, self.raman = section.spectrum_payload

    def test_peaks_come_from_the_printed_intensities(self):
        spectrum = spectra.ir_spectrum(self.frequencies, self.ir_modes, self.raman)
        self.assertIsNotNone(spectrum)
        self.assertEqual(len(spectrum.peaks), 3)
        self.assertAlmostEqual(spectrum.peaks[0].height, 55.30)
        self.assertIn("km/mol", spectrum.y_label)
        self.assertTrue(spectrum.reversed_axis)

    def test_raman_only_is_labelled_as_raman(self):
        raman = orca_parser.parse_raman_spectrum(
            "RAMAN SPECTRUM\n  6:   1278.48      0.007372     0.750000\n"
            "  7:   1397.34      3.043255     0.750000\n"
        )
        spectrum = spectra.ir_spectrum((), (), raman)
        self.assertIsNotNone(spectrum)
        self.assertEqual(spectrum.title, "Raman spectrum")
        self.assertIn("no IR intensity", spectrum.caption)
        self.assertAlmostEqual(spectrum.peaks[1].height, 3.043255)

    def test_no_intensity_at_all_returns_nothing(self):
        self.assertIsNone(spectra.ir_spectrum((1600.0, 3700.0), (), ()))

    def test_imaginary_modes_are_kept_and_marked(self):
        rows = orca_parser.parse_ir_spectrum(
            "IR SPECTRUM\n  6:   -412.31   0.010000   12.00  0.001000\n"
            "  7:   1600.00   0.020000   30.00  0.002000\n"
        )
        spectrum = spectra.ir_spectrum((), rows, ())
        self.assertEqual(len(spectrum.peaks), 2)
        imaginary = [peak for peak in spectrum.peaks if peak.imaginary]
        self.assertEqual(len(imaginary), 1)
        self.assertAlmostEqual(imaginary[0].position, -412.31)
        self.assertTrue(any("imaginary" in note for note in spectrum.notes))


class BroadeningTests(unittest.TestCase):
    def peaks(self):
        return (spectra.Peak(1600.0, 10.0), spectra.Peak(1700.0, 5.0))

    def test_gaussian_peaks_at_the_peak_position(self):
        xs, ys = spectra.broaden(self.peaks(), (1500.0, 1800.0), spectra.GAUSSIAN, 20.0)
        at_peak = ys[min(range(len(xs)), key=lambda i: abs(xs[i] - 1600.0))]
        self.assertAlmostEqual(at_peak, 10.0, places=1)
        self.assertLess(max(ys), 15.5)

    def test_lorentzian_is_wider_in_the_tails(self):
        xs, gauss = spectra.broaden(self.peaks(), (1500.0, 1800.0), spectra.GAUSSIAN, 20.0)
        _, lorentz = spectra.broaden(self.peaks(), (1500.0, 1800.0), spectra.LORENTZIAN, 20.0)
        tail = min(range(len(xs)), key=lambda i: abs(xs[i] - 1640.0))
        self.assertGreater(lorentz[tail], gauss[tail])

    def test_a_wider_fwhm_reaches_further_from_the_peak(self):
        xs, narrow = spectra.broaden(self.peaks(), (1500.0, 1800.0), spectra.GAUSSIAN, 10.0)
        _, wide = spectra.broaden(self.peaks(), (1500.0, 1800.0), spectra.GAUSSIAN, 60.0)
        away = min(range(len(xs)), key=lambda i: abs(xs[i] - 1650.0))
        self.assertGreater(wide[away], narrow[away])

    def test_csv_has_a_header_and_one_row_per_point(self):
        xs, ys = spectra.broaden(self.peaks(), (1500.0, 1800.0), points=25)
        text = spectra.csv_text(xs, ys, "Wavenumber (cm**-1)", "Intensity (km/mol)")
        lines = text.strip().splitlines()
        self.assertEqual(len(lines), 26)
        self.assertIn("Wavenumber", lines[0])
        self.assertEqual(len(lines[1].split(",")), 2)


class NmrSpectrumTests(unittest.TestCase):
    def setUp(self):
        self.shieldings = orca_parser.parse_nmr_shieldings(NMR_OUT)

    def test_shift_is_reference_minus_shielding(self):
        spectrum = spectra.nmr_spectrum(self.shieldings, "H", spectra.TMS_REFERENCES["H"])
        positions = sorted(round(peak.position, 3) for peak in spectrum.peaks)
        expected = round(spectra.TMS_REFERENCES["H"] - 21.895, 3)
        self.assertEqual(positions, [expected, expected])

    def test_the_defaults_carry_their_level_of_theory_and_source(self):
        self.assertIn("B3LYP", spectra.TMS_LEVEL)
        self.assertIn("chemwiki", spectra.TMS_SOURCE)
        self.assertAlmostEqual(spectra.TMS_REFERENCES["H"], 31.8821)
        self.assertAlmostEqual(spectra.TMS_REFERENCES["C"], 182.4656)

    def test_the_caption_names_the_reference_used(self):
        spectrum = spectra.nmr_spectrum(self.shieldings, "C", 182.5)
        self.assertIn("182.5", spectrum.caption)
        self.assertIn("reference", spectrum.x_label)

    def test_no_reference_means_no_shift_to_plot(self):
        self.assertIsNone(spectra.nmr_spectrum(self.shieldings, "C", None))
        self.assertIn("absolute shieldings", spectra.NO_REFERENCE_MESSAGE)

    def test_tms_defaults_and_an_element_without_one(self):
        references = spectra.element_references(["C", "H", "F"])
        self.assertAlmostEqual(references["H"], spectra.TMS_REFERENCES["H"])
        self.assertAlmostEqual(references["C"], spectra.TMS_REFERENCES["C"])
        self.assertIsNone(references["F"])

    def test_an_element_that_is_not_there_returns_nothing(self):
        self.assertIsNone(spectra.nmr_spectrum(self.shieldings, "N", 0.0))


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app
        cls.app = build_app([])
        cls.windows = []

    def keep(self, window):
        self.windows.append(window)
        return window

    def test_ir_window_draws_and_can_change_broadening(self):
        from orca_workbench.spectrum_window import SpectrumWindow
        section = analysis.section(analysis.IR_RAMAN, OPT_FREQ)
        frequencies, ir_modes, raman = section.spectrum_payload
        spectrum = spectra.ir_spectrum(frequencies, ir_modes, raman)
        window = self.keep(SpectrumWindow(spectrum))
        self.assertEqual(len(window.plot.xs), 1200)
        before = list(window.plot.ys)
        window.fwhm_spin.setValue(60.0)
        # a wider line reaches further from the peak, so more of the axis is
        # off zero than with the narrow one
        self.assertGreater(sum(1 for y in window.plot.ys if y > 0.1),
                           sum(1 for y in before if y > 0.1))
        window.mode_box.setCurrentIndex(1)  # sticks
        self.assertTrue(window.plot.draw_sticks)

    def test_nmr_window_switches_element_and_reference(self):
        from orca_workbench.analysis_view import AnalysisDialog  # noqa: F401
        section = analysis.section(analysis.NMR, NMR_OUT)
        dialog = self.keep(AnalysisDialog(section))
        window = self.keep(dialog.make_spectrum_window())
        self.assertEqual(window.element, "C")
        self.assertAlmostEqual(float(window.reference_spin.text()),
                               spectra.TMS_REFERENCES["C"], places=3)
        window.element_box.setCurrentText("H")
        self.assertAlmostEqual(float(window.reference_spin.text()),
                               spectra.TMS_REFERENCES["H"], places=3)
        self.assertAlmostEqual(
            window.plot.spectrum.peaks[0].position,
            spectra.TMS_REFERENCES["H"] - 21.895, places=3)
        window.reference_spin.setText("30.0")
        self.assertAlmostEqual(window.references["H"], 30.0)

    def test_no_intensity_says_so_in_the_window(self):
        from orca_workbench.analysis_view import AnalysisDialog
        text = "VIBRATIONAL FREQUENCIES\n\n     6:    1637.67 cm**-1\n"
        dialog = self.keep(AnalysisDialog(analysis.section(analysis.IR_RAMAN, text)))
        self.assertIsNone(dialog.make_spectrum_window())
        self.assertIn("no intensity column", dialog.spectrum_message.text())

    def test_an_element_without_a_default_refuses_to_plot(self):
        from orca_workbench.analysis_view import AnalysisDialog
        text = (
            "CHEMICAL SHIELDING SUMMARY (ppm)\n\n"
            "  Nucleus  Element    Isotropic     Anisotropy\n"
            "  -------  -------  ------------   ------------\n"
            "      0       F           -12.480         41.220\n"
        )
        section = analysis.section(analysis.NMR, text)
        dialog = self.keep(AnalysisDialog(section))
        window = self.keep(dialog.make_spectrum_window())
        self.assertEqual(window.element, "F")
        self.assertEqual(window.reference_spin.text(), "")
        self.assertIn("No reference shielding", window.plot.message)
        window.reference_spin.setText("190.0")
        self.assertNotIn("No reference shielding", window.plot.message)
        self.assertAlmostEqual(window.plot.spectrum.peaks[0].position, 190.0 + 12.480)

    def test_csv_of_the_plotted_points(self):
        from orca_workbench.spectrum_window import SpectrumWindow
        section = analysis.section(analysis.IR_RAMAN, OPT_FREQ)
        spectrum = spectra.ir_spectrum(*section.spectrum_payload)
        window = self.keep(SpectrumWindow(spectrum))
        text = spectra.csv_text(window.plot.xs, window.plot.ys,
                                spectrum.x_label, spectrum.y_label)
        self.assertEqual(len(text.strip().splitlines()), 1201)


if __name__ == "__main__":
    unittest.main()
