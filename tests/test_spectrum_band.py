"""The band maximum is the band's peak, not the edge of ORCA's grid.

ORCA's vibronic file spans far more than the band - his tyrosine file runs to
134335 cm**-1 for a band at 41110 - and the TotalSpectrum column's largest
value sat on the last row. The summary reported that edge as the band maximum
and the plot opened on it, so the window showed a flat line at 16.65 eV. These
tests hold the rule: a local maximum, never the first or last row, the one
nearest the run's own 0-0 transition when there is one within reach, and a
sentence instead of a number when the file has no peak at all.
"""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench import results, spectra  # noqa: E402
from orca_workbench.spectrum_window import SpectrumWindow  # noqa: E402

ORIGIN_CM = 41110.0

# A grid like ORCA writes: a band at the origin, then a long tail whose last
# value is the largest in the file.
GRID = [8399.0, 30000.0, 40000.0, ORIGIN_CM, 43000.0, 60000.0, 134334.5]
BAND = [0.0002, 0.05, 0.9, 1.0, 0.7, 0.02, 8.0]


def esd_text(ev: float, cm: float, nm: float) -> str:
    return (
        "The absorption spectrum was saved in tyrosine_esd_3_spectrum.spectrum\n"
        "\n"
        "                     ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS\n"
        "--------------------------------------------------------------------------------\n"
        "     Transition      Energy     Energy  Wavelength fosc(D2)\n"
        "                      (eV)      (cm-1)    (nm)\n"
        "--------------------------------------------------------------------------------\n"
        f"  0-1A  ->  1-1A    {ev:.6f}   {cm:.1f}   {nm:.1f}   0.000000033\n"
        "\n"
    )


def spectrum_file(unit: str = "cm**-1") -> "orca_parser.EsdSpectrum":
    return orca_parser.EsdSpectrum(
        path="/tmp/tyrosine.spectrum",
        header=("Energy(cm-1)", "TotalSpectrum", "IntensityFC", "IntensityHT"),
        unit=unit,
        columns=[list(GRID), list(BAND), [v / 2 for v in BAND],
                 [v / 2 for v in BAND]],
        labels=("Energy(cm-1)", "TotalSpectrum", "IntensityFC", "IntensityHT"),
    )


class BandPeakTests(unittest.TestCase):
    """band_peak: which point in the file is the band."""

    def test_the_edge_of_the_grid_is_never_the_band(self):
        peak, reason = orca_parser.band_peak(GRID, BAND, "cm**-1", ORIGIN_CM)
        self.assertEqual(reason, "")
        self.assertAlmostEqual(peak.cm, ORIGIN_CM, places=1)
        self.assertNotAlmostEqual(peak.cm, GRID[-1], places=1)

    def test_the_rule_says_it_looked_near_the_origin(self):
        peak, _ = orca_parser.band_peak(GRID, BAND, "cm**-1", ORIGIN_CM)
        self.assertIn("nearest the 0-0 transition", peak.rule)
        self.assertIn("41110", peak.rule)

    def test_without_an_origin_the_largest_peak_wins(self):
        peak, _ = orca_parser.band_peak(GRID, BAND)
        self.assertAlmostEqual(peak.cm, ORIGIN_CM, places=1)
        self.assertIn("largest peak in the file", peak.rule)

    def test_a_peak_far_from_the_origin_says_so(self):
        peak, _ = orca_parser.band_peak(GRID, BAND, "cm**-1", 90000.0)
        self.assertIn("none lies within", peak.rule)

    def test_a_monotone_column_has_no_band_and_says_why(self):
        peak, reason = orca_parser.band_peak(GRID, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 8.0])
        self.assertIsNone(peak)
        self.assertIn("no peak", reason)
        self.assertIn("edge of the grid", reason)

    def test_a_file_too_short_to_hold_a_peak(self):
        peak, reason = orca_parser.band_peak([1.0, 2.0], [1.0, 2.0])
        self.assertIsNone(peak)
        self.assertIn("fewer than three rows", reason)

    def test_a_file_in_nanometres_is_read_the_right_way_round(self):
        xs = [1.0e7 / value for value in GRID]
        peak, _ = orca_parser.band_peak(xs, BAND, "nm", ORIGIN_CM)
        self.assertAlmostEqual(peak.cm, ORIGIN_CM, places=1)


class BandRowTests(unittest.TestCase):
    """The summary row, and the check that refuses a number that cannot be true."""

    def test_the_row_names_the_rule_and_the_file(self):
        text = esd_text(5.0966, 41110.0, 243.3)
        states = orca_parser.parse_tddft_states(text)
        parts = results._esd_spectrum_parts(spectrum_file(), states)
        self.assertAlmostEqual(parts["cm"], ORIGIN_CM, places=1)
        self.assertIn("nearest the 0-0 transition", parts["rule"])

    def test_a_peak_above_every_printed_state_is_refused(self):
        # The spectrum cannot peak at 16.65 eV when the run's own absorption
        # table stops at 5.1 eV.
        text = esd_text(5.0966, 41110.0, 243.3)
        states = orca_parser.parse_tddft_states(text)
        data = spectrum_file()
        data.columns[1] = [0.0002, 0.05, 0.9, 1.0, 0.7, 0.02, 8.0]
        parts = results._esd_spectrum_parts(data, states)
        self.assertNotIn("problem", parts)
        # Now a file whose largest peak really is at 16.65 eV.
        data.columns[0] = [8399.0, 30000.0, 40000.0, 43000.0, 60000.0,
                           100000.0, 134334.5]
        # A real local maximum, at 100000 cm**-1 = 12.4 eV, well above the
        # 5.1 eV the run's own absorption table stops at.
        data.columns[1] = [0.1, 0.2, 0.3, 0.4, 0.5, 0.9, 0.1]
        parts = results._esd_spectrum_parts(data, states)
        self.assertIn("problem", parts)
        self.assertIn("above the highest excitation", parts["problem"])
        self.assertIn("tyrosine.spectrum", parts["problem"])

    def test_a_file_with_no_peak_reports_the_reason(self):
        data = spectrum_file()
        data.columns[1] = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 8.0]
        parts = results._esd_spectrum_parts(data, None)
        self.assertNotIn("cm", parts)
        self.assertIn("no peak", parts["reason"])


class SpectrumWindowAxisTests(unittest.TestCase):
    """The window opens on the band, and both axes can be scaled."""

    app = None

    @classmethod
    def setUpClass(cls):
        from orca_workbench.app import build_app
        cls.app = build_app([])

    def window(self, xs=None, ys=None, origin=ORIGIN_CM, fit=True):
        xs = list(GRID) if xs is None else xs
        ys = list(BAND) if ys is None else ys
        spectrum = spectra.Spectrum(
            title="ESD vibronic spectrum", x_label="Energy (cm**-1)",
            y_label="intensity", peaks=(), x_range=(min(xs), max(xs)),
            caption="ORCA's own spectrum file.",
        )
        return SpectrumWindow(
            spectrum, None, fixed_curve=(xs, ys),
            fixed_columns=[("Energy(cm-1)", xs), ("TotalSpectrum", ys)],
            band_origin_cm=origin, fit_y_default=fit,
        )

    def test_it_opens_on_the_band_not_the_edge(self):
        window = self.window()
        try:
            low, high = window.xmin_box.value(), window.xmax_box.value()
            self.assertLess(low, ORIGIN_CM + 1)
            self.assertGreater(high, ORIGIN_CM - 1)
            self.assertLess(high, GRID[-1])
        finally:
            window.close()

    def test_a_file_with_no_peak_opens_on_the_whole_range_and_says_so(self):
        flat = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 8.0]
        window = self.window(ys=flat)
        try:
            self.assertAlmostEqual(window.xmin_box.value(), min(GRID), places=1)
            self.assertAlmostEqual(window.xmax_box.value(), max(GRID), places=1)
            self.assertIn("no peak", window.range_note.text())
        finally:
            window.close()

    def test_y_fits_the_visible_data_when_it_is_asked_to(self):
        window = self.window()
        try:
            self.assertTrue(window.fit_y_box.isChecked())
            self.assertEqual(window.plot.y_mode, "fit")
        finally:
            window.close()

    def test_a_y_range_typed_by_hand_is_kept_and_auto_lets_it_go(self):
        window = self.window()
        try:
            window.ymin_box.setValue(0.5)
            window.ymax_box.setValue(1.2)
            self.assertEqual(window.plot.y_range, (0.5, 1.2))
            window.y_auto_button.click()
            self.assertIsNone(window.plot.y_range)
        finally:
            window.close()

    def test_log_intensity_reaches_the_plot_and_the_caption(self):
        window = self.window()
        try:
            window.log_y_box.setChecked(True)
            self.assertTrue(window.plot.log_y)
            window.plot.log_floor = 1e-6
            self.assertIn("log scale", window.plot.caption_text())
            self.assertIn("floor", window.plot.caption_text())
            self.assertAlmostEqual(window.plot.plotted_y(1.0, 1e-6), 0.0, places=6)
            self.assertAlmostEqual(window.plot.plotted_y(0.0, 1e-6), -6.0, places=6)
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
