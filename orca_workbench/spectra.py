"""Spectra built from a run: the IR trace and the NMR trace.

Nothing here draws. It turns printed numbers into peaks, broadens them into a
curve, and writes the numbers out, so the plotting widget and the CSV carry the
same data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

GAUSSIAN = "Gaussian"
LORENTZIAN = "Lorentzian"
FUNCTIONS = (GAUSSIAN, LORENTZIAN)

DEFAULT_FWHM = 20.0


@dataclass(frozen=True)
class Peak:
    position: float
    height: float
    label: str = ""
    imaginary: bool = False


@dataclass(frozen=True)
class Spectrum:
    """A set of peaks plus everything needed to draw and describe them."""

    title: str
    x_label: str
    y_label: str
    peaks: tuple[Peak, ...]
    x_range: tuple[float, float]
    caption: str
    reversed_axis: bool = False
    notes: tuple[str, ...] = ()
    # A sensible line width for this axis: cm**-1 and ppm are not the same
    # scale, so a frequency trace and a shift trace cannot share a default.
    default_fwhm: float = DEFAULT_FWHM

    @property
    def empty(self) -> bool:
        return not self.peaks


def _axis_range(positions, margin: float = 0.08) -> tuple[float, float]:
    low = min(positions)
    high = max(positions)
    if math.isclose(low, high):
        low -= 1.0
        high += 1.0
    pad = (high - low) * margin
    return low - pad, high + pad


def ir_spectrum(frequencies, ir_modes, raman_modes=None) -> Spectrum | None:
    """The IR trace from ORCA's own table, or Raman activity when that is all
    the run has. Returns None when there is nothing with an intensity."""
    if ir_modes:
        peaks = tuple(
            Peak(row.frequency, row.intensity, f"{row.mode}", row.frequency < 0)
            for row in ir_modes
        )
        low, high = _axis_range([peak.position for peak in peaks])
        imaginary = [peak for peak in peaks if peak.imaginary]
        notes = [
            "Intensities are ORCA's own IR intensities, in km/mol.",
        ]
        if imaginary:
            notes.append(
                f"{len(imaginary)} imaginary mode(s) are drawn at their negative "
                "wavenumber, in red, so they are visible and not dropped."
            )
        caption = (
            "IR intensities in km/mol, read from the IR SPECTRUM table ORCA "
            "printed."
        )
        return Spectrum(
            title="IR spectrum",
            x_label="Wavenumber (cm**-1)",
            y_label="Intensity (km/mol)",
            peaks=peaks,
            x_range=(low, high),
            caption=caption,
            reversed_axis=True,
            notes=tuple(notes),
        )

    if raman_modes:
        peaks = tuple(
            Peak(row.frequency, row.activity, f"{row.mode}", row.frequency < 0)
            for row in raman_modes
            if row.frequency > 0.0
        )
        if not peaks:
            return None
        low, high = _axis_range([peak.position for peak in peaks])
        return Spectrum(
            title="Raman spectrum",
            x_label="Wavenumber (cm**-1)",
            y_label="Raman activity",
            peaks=peaks,
            x_range=(low, high),
            caption=(
                "Raman activity as ORCA printed it, in the units of the RAMAN "
                "SPECTRUM table. This run has no IR intensity column."
            ),
            reversed_axis=True,
            notes=("Raman activity is not km/mol, so this is not an IR trace.",),
        )

    return None


def _shift(element: str, shielding: float, reference: float) -> float:
    """The chemical shift ORCA does not print: reference minus shielding."""
    return reference - shielding


# TMS shieldings at one named level of theory, so the defaults have a source
# rather than a memory. This program computes none of these numbers; they are
# published values for the reference compound, and the window lets him replace
# them with TMS computed at his own method and basis.
#
# Source: the Imperial College ChemWiki NMR reference data set, entries
# "TMS B3LYP/6-311+G(2d,p) GIAO":
#   https://chemwiki.ch.ic.ac.uk/images/c/c3/Nmr.data
# H 31.8821, C 182.4656, Si 327.3890 ppm. The same file lists other levels, and
# the values differ between them (H ranges 31.73 to 31.97 across the B3LYP
# entries alone), which is why the window says which value it used and offers
# the box.
TMS_LEVEL = "B3LYP/6-311+G(2d,p) GIAO"
TMS_SOURCE = (
    "Imperial College ChemWiki NMR reference data set, "
    "https://chemwiki.ch.ic.ac.uk/images/c/c3/Nmr.data"
)
TMS_REFERENCES = {
    "H": 31.8821,
    "C": 182.4656,
    "Si": 327.3890,
}

TMS_NOTE = (
    f"The defaults are published TMS shieldings at {TMS_LEVEL} ({TMS_SOURCE}). "
    "For a shift comparable with a paper, compute TMS at this run's own method "
    "and basis, read its shielding from the CHEMICAL SHIELDING SUMMARY, and "
    "type it in the box. An element with no default here has no published TMS "
    "value in the set, so its box is empty until you fill it."
)

NO_REFERENCE_MESSAGE = (
    "No reference shielding is set for {element}, so a shift cannot be formed: "
    "ORCA prints absolute shieldings, and a shift is reference minus shielding. "
    "Type the TMS shielding at this run's level of theory in the reference box."
)


def element_references(elements) -> dict[str, float | None]:
    """A starting reference per element: the published TMS value, or None."""
    return {element: TMS_REFERENCES.get(element) for element in elements}


def nmr_spectrum(shieldings, element: str, reference: float | None) -> Spectrum | None:
    """One element's trace: shift = reference - shielding, in ppm.

    With no reference there is no shift to plot, so this returns None and the
    window says why rather than drawing an axis with an invented origin.
    """
    if reference is None:
        return None
    rows = [row for row in shieldings or [] if row.element == element]
    if not rows:
        return None
    peaks = tuple(
        Peak(_shift(row.element, row.isotropic, reference), 1.0, f"{row.element}{row.index}")
        for row in rows
    )
    low, high = _axis_range([peak.position for peak in peaks], margin=0.12)
    reference_text = (
        f"{reference:g} ppm"
        if reference
        else "0 ppm (no reference set for this element)"
    )
    caption = (
        f"Shift = reference - shielding, with the reference {reference_text}. "
        "ORCA prints absolute shieldings, not shifts; the subtraction is done "
        "here."
    )
    return Spectrum(
        title=f"{element} NMR spectrum",
        x_label=f"Chemical shift (ppm), reference {reference_text}",
        y_label="Intensity (arbitrary)",
        peaks=peaks,
        x_range=(low, high),
        caption=caption,
        reversed_axis=True,
        default_fwhm=0.1,
        notes=(
            "All peaks are drawn with the same height: ORCA's shielding summary "
            "has no intensities.",
        ),
    )


def broaden(peaks, x_range, function: str = GAUSSIAN, fwhm: float = DEFAULT_FWHM,
            points: int = 1200):
    """The broadened curve, as (xs, ys) with xs running low to high."""
    low, high = x_range
    if high <= low:
        high = low + 1.0
    fwhm = max(float(fwhm), 1e-6)
    xs = [low + (high - low) * index / (points - 1) for index in range(points)]
    ys = [0.0] * points
    for peak in peaks:
        for index, x in enumerate(xs):
            delta = x - peak.position
            if function == LORENTZIAN:
                half = fwhm / 2.0
                ys[index] += peak.height * half * half / (delta * delta + half * half)
            else:
                ys[index] += peak.height * math.exp(
                    -4.0 * math.log(2.0) * (delta / fwhm) ** 2
                )
    return xs, ys


def csv_rows(xs, ys) -> list[tuple[str, str]]:
    return [(f"{x:.4f}", f"{y:.6f}") for x, y in zip(xs, ys)]


def csv_text(xs, ys, x_label: str, y_label: str) -> str:
    """The plotted points as CSV, with the column names the plot uses."""
    lines = [f"{x_label},{y_label}"]
    lines.extend(f"{x:.4f},{y:.6f}" for x, y in zip(xs, ys))
    return "\n".join(lines) + "\n"
