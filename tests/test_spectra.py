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

# A NumFreq + Raman output: the water fixture as it is, followed by the RAMAN
# SPECTRUM table in the layout and with the numbers the ORCA 7 manual prints
# (5.19.4, Raman Spectra), carrying the water fixture's three modes so the two
# tables describe one run.
RAMAN_TABLE = """ --------------
RAMAN SPECTRUM
--------------
 Mode   freq (cm**-1)   Activity   Depolarization
--------------------------------------------------------------------
  6:      1637.67      0.007372     0.750000
  7:      3787.04      3.043255     0.750000
  8:      3881.99     16.391016     0.707257
"""
NUMFREQ_RAMAN = OPT_FREQ + "\n" + RAMAN_TABLE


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
        self.assertIn("no IR SPECTRUM table", spectrum.caption)
        self.assertAlmostEqual(spectrum.peaks[1].height, 3.043255)
        self.assertEqual(spectrum.quantities, (spectra.RAMAN_ACTIVITY,))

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
        self.assertEqual(len(lines), len(ys) + 1)
        self.assertGreaterEqual(len(ys), 25)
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


class IrAxisTests(unittest.TestCase):
    """The IR y axis and the x axis he can set."""

    def _spectrum(self):
        return spectra.ir_spectrum(orca_parser.parse_frequencies(OPT_FREQ),
                                   orca_parser.parse_ir_spectrum(OPT_FREQ))

    def test_the_axis_starts_at_zero_not_at_a_negative_wavenumber(self):
        spectrum = self._spectrum()
        self.assertEqual(spectrum.x_range[0], 0.0)
        self.assertGreater(spectrum.x_range[1], 3881.99)
        self.assertLess(spectrum.x_range[1], 3881.99 * 1.1)

    def test_an_imaginary_mode_is_named_not_drawn_at_a_negative_axis(self):
        peaks = (spectra.Peak(-254.3, 12.0, "6", True), spectra.Peak(1600.0, 55.0, "7"))
        spectrum = spectra.ir_spectrum(None, [
            type("Row", (), {"mode": 6, "frequency": -254.3, "intensity": 12.0,
                             "epsilon": 0.001})(),
            type("Row", (), {"mode": 7, "frequency": 1600.0, "intensity": 55.0,
                             "epsilon": 0.01})(),
        ])
        self.assertEqual(spectrum.x_range[0], 0.0)
        self.assertTrue(any("imaginary" in note for note in spectrum.notes))
        self.assertTrue(any("-254.3" in note for note in spectrum.notes))

    def test_the_absorption_curve_peaks_at_orcas_own_eps(self):
        spectrum = self._spectrum()
        xs, ys, label, caption = spectra.ir_curve(
            spectrum, spectra.GAUSSIAN, 1.0, spectra.IR_ABSORPTION
        )
        peak = max(ys)
        self.assertAlmostEqual(peak, 0.010942, places=5)
        self.assertIn("L mol", label)
        self.assertIn("eps", caption)

    def test_a_factor_scales_the_absorption_and_is_printed(self):
        spectrum = self._spectrum()
        _, plain, _, _ = spectra.ir_curve(spectrum, spectra.GAUSSIAN, 1.0,
                                          spectra.IR_ABSORPTION)
        _, scaled, _, caption = spectra.ir_curve(spectrum, spectra.GAUSSIAN, 1.0,
                                                 spectra.IR_ABSORPTION, factor=1000.0)
        self.assertAlmostEqual(max(scaled) / max(plain), 1000.0, places=3)
        self.assertIn("1000", caption)

    def test_transmittance_is_beer_lambert_on_that_curve(self):
        spectrum = self._spectrum()
        _, eps, _, _ = spectra.ir_curve(spectrum, spectra.GAUSSIAN, 1.0,
                                        spectra.IR_ABSORPTION)
        _, trans, label, caption = spectra.ir_curve(
            spectrum, spectra.GAUSSIAN, 1.0, spectra.IR_TRANSMITTANCE,
            concentration=1.0, path_cm=10.0,
        )
        self.assertIn("%", label)
        for epsilon, value in list(zip(eps, trans))[:200]:
            self.assertAlmostEqual(value, 100.0 * 10 ** (-epsilon * 10.0), places=6)
        self.assertIn("Beer-Lambert", caption)
        self.assertIn("c = 1", caption)

    def test_the_window_offers_the_three_quantities_and_the_two_numbers(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        app = QApplication.instance() or QApplication([])
        window = SpectrumWindow(self._spectrum())
        self.assertIsNotNone(window.quantity_box)
        # Three IR axes to pick, and Raman named but not pickable: this run has
        # no RAMAN SPECTRUM table.
        self.assertEqual(window.quantity_box.count(), 4)
        self.assertFalse(window.quantity_box.model().item(3).isEnabled())
        self.assertIn("RAMAN SPECTRUM", window.missing_note.text())
        self.assertTrue(window.concentration_spin.isHidden())
        self.assertTrue(window.factor_spin.isHidden())
        window.quantity_box.setCurrentIndex(2)  # transmittance
        self.assertFalse(window.concentration_spin.isHidden())
        self.assertFalse(window.mode_box.isEnabled())
        self.assertIsNotNone(window.plot.y_range)
        window.quantity_box.setCurrentIndex(0)  # back to intensity
        self.assertTrue(window.concentration_spin.isHidden())
        self.assertTrue(window.factor_spin.isHidden())
        self.assertIsNone(window.plot.y_range)
        self.assertTrue(window.mode_box.isEnabled())
        app.processEvents()

    def test_the_window_x_axis_is_editable(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        app = QApplication.instance() or QApplication([])
        window = SpectrumWindow(self._spectrum())
        window.xmin_spin.setValue(-300.0)
        window.xmax_spin.setValue(4000.0)
        self.assertEqual(window.spectrum.x_range, (-300.0, 4000.0))
        self.assertEqual(window.plot.spectrum.x_range, (-300.0, 4000.0))

    def test_the_csv_carries_the_quantity_on_screen(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        app = QApplication.instance() or QApplication([])
        window = SpectrumWindow(self._spectrum())
        window.quantity_box.setCurrentIndex(2)
        header = spectra.csv_text(window.plot.xs, window.plot.ys,
                                  window.spectrum.x_label,
                                  window.spectrum.y_label).splitlines()[0]
        self.assertIn("Transmittance", header)
        self.assertIn("%", header)


class RamanAxisTests(unittest.TestCase):
    """Raman activity as a real y axis in the spectrum window."""

    def setUp(self):
        section = analysis.section(analysis.IR_RAMAN, NUMFREQ_RAMAN)
        self.payload = section.spectrum_payload
        self.frequencies, self.ir_modes, self.raman = self.payload

    def _window(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        app = QApplication.instance() or QApplication([])
        window = SpectrumWindow(spectra.ir_spectrum(*self.payload))
        app.processEvents()
        return window

    def test_the_raman_rows_are_matched_to_the_ir_modes_by_mode_number(self):
        spectrum = spectra.ir_spectrum(*self.payload)
        self.assertEqual(len(spectrum.peaks), 3)
        self.assertAlmostEqual(spectrum.peaks[0].raman, 0.007372)
        self.assertAlmostEqual(spectrum.peaks[1].raman, 3.043255)
        self.assertAlmostEqual(spectrum.peaks[2].raman, 16.391016)
        self.assertEqual(
            spectrum.quantities,
            (spectra.IR_INTENSITY, spectra.IR_ABSORPTION,
             spectra.IR_TRANSMITTANCE, spectra.RAMAN_ACTIVITY),
        )

    def test_the_window_offers_the_raman_axis_and_draws_it(self):
        window = self._window()
        self.assertEqual(window.quantity_box.count(), 4)
        self.assertTrue(window.quantity_box.model().item(3).isEnabled())
        self.assertIsNone(window.missing_note)
        # The IR intensity is what a run with an IR table opens on.
        self.assertEqual(window.quantity(), spectra.IR_INTENSITY)

        window.quantity_box.setCurrentIndex(3)
        self.assertEqual(window.quantity(), spectra.RAMAN_ACTIVITY)
        self.assertEqual(window.windowTitle(), "Raman spectrum")
        self.assertEqual(window.spectrum.y_label, spectra.RAMAN_LABEL)
        self.assertIn("A**4/amu", window.spectrum.y_label)
        self.assertIn("RAMAN SPECTRUM", window.spectrum.caption)
        self.assertIn("not an absorption", window.spectrum.caption)
        self.assertIn("no Beer-Lambert conversion applies", window.spectrum.caption)
        # The factor and the Beer-Lambert numbers belong to eps, not to Raman.
        self.assertTrue(window.factor_spin.isHidden())
        self.assertTrue(window.concentration_spin.isHidden())
        self.assertTrue(window.path_spin.isHidden())
        self.assertTrue(window.mode_box.isEnabled())

    def test_the_raman_curve_peaks_at_the_printed_activity(self):
        spectrum = spectra.ir_spectrum(*self.payload)
        xs, ys, label, caption = spectra.ir_curve(
            spectrum, spectra.GAUSSIAN, 1.0, spectra.RAMAN_ACTIVITY
        )
        self.assertEqual(label, spectra.RAMAN_LABEL)
        self.assertAlmostEqual(max(ys), 16.391016, places=5)
        self.assertAlmostEqual(xs[ys.index(max(ys))], 3881.99, places=2)
        self.assertIn("A**4/amu", caption)

    def test_lorentzian_and_sticks_work_on_the_raman_axis(self):
        window = self._window()
        window.quantity_box.setCurrentIndex(3)
        window.function_box.setCurrentText(spectra.LORENTZIAN)
        self.assertEqual(window.plot.function, spectra.LORENTZIAN)
        window.mode_box.setCurrentText("Sticks")
        self.assertTrue(window.plot.draw_sticks)
        heights = [peak.height for peak in window.plot.spectrum.peaks]
        self.assertAlmostEqual(heights[2], 16.391016)
        window.fwhm_spin.setValue(5.0)
        self.assertAlmostEqual(window.plot.fwhm, 5.0)

    def test_the_csv_names_the_raman_quantity_and_its_units(self):
        window = self._window()
        window.quantity_box.setCurrentIndex(3)
        header = spectra.csv_text(window.plot.xs, window.plot.ys,
                                  window.spectrum.x_label,
                                  window.spectrum.y_label).splitlines()[0]
        self.assertEqual(header, "Wavenumber (cm**-1),Raman activity (A**4/amu)")

    def test_a_run_with_no_raman_table_says_so_instead_of_drawing_an_axis(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        QApplication.instance() or QApplication([])
        spectrum = spectra.ir_spectrum(orca_parser.parse_frequencies(OPT_FREQ),
                                       orca_parser.parse_ir_spectrum(OPT_FREQ))
        window = SpectrumWindow(spectrum)
        self.assertFalse(window.quantity_box.model().item(3).isEnabled())
        self.assertIn("RAMAN SPECTRUM", window.missing_note.text())
        self.assertIn("NumFreq + Raman", window.missing_note.text())
        # A disabled entry cannot be picked, so the axis stays on IR.
        window.quantity_box.setCurrentIndex(3)
        self.assertEqual(window.quantity(), spectra.IR_INTENSITY)

    def test_a_raman_only_run_opens_on_the_raman_axis(self):
        from PySide6.QtWidgets import QApplication

        from orca_workbench.spectrum_window import SpectrumWindow

        QApplication.instance() or QApplication([])
        raman = orca_parser.parse_raman_spectrum(RAMAN_TABLE)
        spectrum = spectra.ir_spectrum((), (), raman)
        window = SpectrumWindow(spectrum)
        self.assertEqual(window.quantity(), spectra.RAMAN_ACTIVITY)
        self.assertEqual(window.windowTitle(), "Raman spectrum")
        self.assertIn("IR SPECTRUM", window.missing_note.text())
        self.assertFalse(window.quantity_box.model().item(0).isEnabled())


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
        self.assertGreaterEqual(len(window.plot.xs), 1200)
        self.assertEqual(len(window.plot.xs), len(window.plot.ys))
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
        self.assertEqual(len(text.strip().splitlines()), len(window.plot.ys) + 1)
        self.assertGreaterEqual(len(window.plot.ys), 1200)


if __name__ == "__main__":
    unittest.main()
