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
    # ORCA's own molar absorption coefficient for this mode, in L mol**-1
    # cm**-1, taken from the "eps" column of the IR SPECTRUM table. Kept beside
    # the intensity so the absorption axis plots ORCA's number, not one this
    # app worked out.
    epsilon: float = 0.0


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
            Peak(row.frequency, row.intensity, f"{row.mode}", row.frequency < 0,
                 getattr(row, "epsilon", 0.0))
            for row in ir_modes
        )
        # The axis covers the real modes: a negative wavenumber is not a place
        # on a spectrum, so the default range starts at zero rather than
        # following an imaginary mode down to -250 cm**-1.
        real = [peak.position for peak in peaks if peak.position > 0.0]
        if real:
            high = max(real) * 1.06
            low = 0.0
        else:
            low, high = _axis_range([peak.position for peak in peaks])
        imaginary = [peak for peak in peaks if peak.imaginary]
        notes = [
            "Intensities are ORCA's own IR intensities, in km/mol.",
        ]
        if imaginary:
            listed = ", ".join(f"{peak.position:.1f}" for peak in imaginary)
            notes.append(
                f"{len(imaginary)} imaginary mode(s) at {listed} cm**-1: they are "
                "in the table and not drawn on this axis, which starts at 0. Set "
                "the left end below zero to see them."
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
            points: int = 1200, attribute: str = "height"):
    """The broadened curve, as (xs, ys) with xs running low to high."""
    low, high = x_range
    if high <= low:
        high = low + 1.0
    fwhm = max(float(fwhm), 1e-6)
    # A narrow band must not fall between two samples: keep at least eight
    # points across its half width so a sharp line still reaches its height.
    needed = int((high - low) / max(fwhm / 8.0, 1e-9)) + 1
    points = max(int(points), min(needed, 20000))
    xs = [low + (high - low) * index / (points - 1) for index in range(points)]
    # Sample each mode's own position too, so a sharp band reaches the height
    # the calculation gave it instead of whatever the nearest sample allows.
    inside = {round(peak.position, 9) for peak in peaks if low < peak.position < high}
    if inside:
        xs = sorted(set(xs) | inside)
    ys = [0.0] * len(xs)
    for peak in peaks:
        for index, x in enumerate(xs):
            delta = x - peak.position
            height = getattr(peak, attribute)
            if function == LORENTZIAN:
                half = fwhm / 2.0
                ys[index] += height * half * half / (delta * delta + half * half)
            else:
                ys[index] += height * math.exp(
                    -4.0 * math.log(2.0) * (delta / fwhm) ** 2
                )
    return xs, ys


# ----------------------------------------------------------------------
# what the y axis can be, for an IR trace
# ----------------------------------------------------------------------
IR_INTENSITY = "intensity"
IR_ABSORPTION = "absorption"
IR_TRANSMITTANCE = "transmittance"

IR_QUANTITIES = (
    (IR_INTENSITY, "Intensity (km/mol)"),
    (IR_ABSORPTION, "Molar absorption (L mol**-1 cm**-1)"),
    (IR_TRANSMITTANCE, "Transmittance (%)"),
)

# Beer-Lambert needs a concentration and a path length. These are the starting
# values, not measurements of anything: a 0.01 mol/L solution in a 1 mm cell.
DEFAULT_CONCENTRATION = 1.0      # mol/L
DEFAULT_PATH_CM = 10.0           # cm

ABSORPTION_NOTE = (
    "Absorption is ORCA's own eps column, one value per mode, drawn with a "
    "unit-height line shape of the width you chose, so an isolated band peaks at "
    "the printed eps. The app applies no conversion of its own: the factor is "
    "yours to set, and 1 means ORCA's numbers unconverted."
)

TRANSMITTANCE_NOTE = (
    "Transmittance is computed from that absorption curve by Beer-Lambert, "
    "T = 100 x 10**(-eps x c x l), with the concentration and path length you "
    "set. ORCA calculated the intensities; nothing here is measured, and the "
    "band width is the one you chose, not an instrument's."
)


def transmittance(epsilon_ys, concentration: float, path_cm: float):
    """T% = 100 * 10**(-eps * c * l). eps in L mol**-1 cm**-1, c in mol/L."""
    factor = max(float(concentration), 0.0) * max(float(path_cm), 0.0)
    return [100.0 * (10.0 ** (-max(value, 0.0) * factor)) for value in epsilon_ys]


def ir_curve(spectrum, function: str, fwhm: float, quantity: str = IR_INTENSITY,
             concentration: float = DEFAULT_CONCENTRATION,
             path_cm: float = DEFAULT_PATH_CM, points: int = 1200,
             factor: float = 1.0):
    """The curve and the words for one choice of y axis.

    Returns (xs, ys, y_label, caption). The x axis is the spectrum's own range,
    which the window can narrow or widen.
    """
    if quantity == IR_ABSORPTION:
        xs, ys = broaden(spectrum.peaks, spectrum.x_range, function, fwhm,
                         points, attribute="epsilon")
        ys = [value * float(factor) for value in ys]
        return (xs, ys, "Molar absorption (L mol**-1 cm**-1)",
                ABSORPTION_NOTE + f" Factor applied here: {factor:g}.")
    if quantity == IR_TRANSMITTANCE:
        xs, eps = broaden(spectrum.peaks, spectrum.x_range, function, fwhm,
                          points, attribute="epsilon")
        eps = [value * float(factor) for value in eps]
        return (xs, transmittance(eps, concentration, path_cm), "Transmittance (%)",
                TRANSMITTANCE_NOTE
                + f" Here c = {concentration:g} mol/L, l = {path_cm:g} cm, "
                  f"factor {factor:g}.")
    xs, ys = broaden(spectrum.peaks, spectrum.x_range, function, fwhm, points)
    return xs, ys, "Intensity (km/mol)", (
        "Intensity in km/mol, read from the IR SPECTRUM table ORCA printed, and "
        "broadened with the line shape and width you chose."
    )


def csv_rows(xs, ys) -> list[tuple[str, str]]:
    return [(f"{x:.4f}", f"{y:.6f}") for x, y in zip(xs, ys)]


def csv_text(xs, ys, x_label: str, y_label: str) -> str:
    """The plotted points as CSV, with the column names the plot uses."""
    lines = [f"{x_label},{y_label}"]
    lines.extend(f"{x:.4f},{y:.6f}" for x, y in zip(xs, ys))
    return "\n".join(lines) + "\n"
