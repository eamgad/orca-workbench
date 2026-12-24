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
    # ORCA's Raman activity for the same mode, in A**4/amu, from the RAMAN
    # SPECTRUM table. Zero when that table is not in the output, which is what
    # tells the window the Raman axis has nothing to draw.
    raman: float = 0.0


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
    # Which y axes this run can actually draw, in menu order. Empty for a
    # trace that has only one ordinate, such as an NMR spectrum.
    quantities: tuple[str, ...] = ()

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
    """One set of modes, with every ordinate the run printed for them.

    The peaks are ORCA's own modes, each carrying the IR intensity, the molar
    absorption coefficient and the Raman activity that were printed for it, so
    the window can switch the y axis without anything being rebuilt or
    re-read. Returns None when the output has neither an IR SPECTRUM table nor
    a RAMAN SPECTRUM table, because then there is no height to draw.
    """
    raman_by_mode = {row.mode: row for row in (raman_modes or ())}
    ir_modes = tuple(ir_modes or ())

    if ir_modes:
        # The IR table is the fuller one: it is what carries the frequencies
        # and the imaginary modes, and the Raman rows are matched to it by
        # mode number, the numbering both tables share.
        peaks = tuple(
            Peak(row.frequency, row.intensity, f"{row.mode}", row.frequency < 0,
                 getattr(row, "epsilon", 0.0),
                 getattr(raman_by_mode.get(row.mode), "activity", 0.0))
            for row in ir_modes
        )
    elif raman_modes:
        # A Raman run with no IR intensities at all: the Raman rows are the
        # only heights there are, so they are the peaks.
        peaks = tuple(
            Peak(row.frequency, row.activity, f"{row.mode}", row.frequency < 0,
                 raman=row.activity)
            for row in raman_modes
            if row.frequency > 0.0
        )
        if not peaks:
            return None
    else:
        return None

    # The axis covers the real modes: a negative wavenumber is not a place on a
    # spectrum, so the default range starts at zero rather than following an
    # imaginary mode down to -250 cm**-1.
    real = [peak.position for peak in peaks if peak.position > 0.0]
    if real:
        low, high = 0.0, max(real) * 1.06
    else:
        low, high = _axis_range([peak.position for peak in peaks])

    notes = []
    imaginary = [peak for peak in peaks if peak.imaginary]
    if imaginary:
        listed = ", ".join(f"{peak.position:.1f}" for peak in imaginary)
        notes.append(
            f"{len(imaginary)} imaginary mode(s) at {listed} cm**-1: they are "
            "in the table and not drawn on this axis, which starts at 0. Set "
            "the left end below zero to see them."
        )

    # Which y axes this run can honestly offer. An axis is offered only when
    # the table behind it was printed, so a run without a RAMAN SPECTRUM block
    # cannot be switched to an empty Raman axis.
    quantities = []
    if ir_modes:
        quantities.append(IR_INTENSITY)
        if any(peak.epsilon > 0.0 for peak in peaks):
            quantities.extend((IR_ABSORPTION, IR_TRANSMITTANCE))
    if raman_modes:
        quantities.append(RAMAN_ACTIVITY)

    if ir_modes:
        title = "IR spectrum"
        y_label = "Intensity (km/mol)"
        caption = (
            "IR intensities in km/mol, read from the IR SPECTRUM table ORCA "
            "printed."
        )
        notes.insert(0, "Intensities are ORCA's own IR intensities, in km/mol.")
    else:
        title = "Raman spectrum"
        y_label = RAMAN_LABEL
        caption = (
            "Raman activity as ORCA printed it, in A**4/amu, from the RAMAN "
            "SPECTRUM table. This output has no IR SPECTRUM table."
        )
        notes.append("Raman activity is not km/mol, so this is not an IR trace.")

    return Spectrum(
        title=title,
        x_label="Wavenumber (cm**-1)",
        y_label=y_label,
        peaks=peaks,
        x_range=(low, high),
        caption=caption,
        reversed_axis=True,
        notes=tuple(notes),
        quantities=tuple(quantities),
    )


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

# Raman activity is ORCA's own number for the mode, in A**4/amu. It is a
# scattering activity, not an absorption, so it has no Beer-Lambert form and is
# never drawn on the absorption or transmittance axes.
RAMAN_ACTIVITY = "raman"
RAMAN_LABEL = "Raman activity (A**4/amu)"

IR_QUANTITIES = (
    (IR_INTENSITY, "Intensity (km/mol)"),
    (IR_ABSORPTION, "Molar absorption (L mol**-1 cm**-1)"),
    (IR_TRANSMITTANCE, "Transmittance (%)"),
    (RAMAN_ACTIVITY, RAMAN_LABEL),
)

# Why a quantity cannot be offered, in the words the window shows when the
# output does not have the table behind it.
NO_IR_TABLE = (
    "This output has no IR SPECTRUM table, so there is no IR intensity or "
    "absorption to plot."
)
NO_RAMAN_TABLE = (
    "This output has no RAMAN SPECTRUM table, so there is no Raman activity to "
    "plot. A NumFreq + Raman job prints one."
)
NO_TABLE = {
    IR_INTENSITY: NO_IR_TABLE,
    IR_ABSORPTION: NO_IR_TABLE,
    IR_TRANSMITTANCE: NO_IR_TABLE,
    RAMAN_ACTIVITY: NO_RAMAN_TABLE,
}


def quantity_title(quantity: str) -> str:
    """The window and plot title for one choice of y axis."""
    return "Raman spectrum" if quantity == RAMAN_ACTIVITY else "IR spectrum"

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

RAMAN_NOTE = (
    "Raman activity is ORCA's own number from the RAMAN SPECTRUM table, in "
    "A**4/amu. It is a scattering activity, not an absorption, so it is not "
    "comparable with the km/mol intensities and no Beer-Lambert conversion "
    "applies to it."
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
    if quantity == RAMAN_ACTIVITY:
        xs, ys = broaden(spectrum.peaks, spectrum.x_range, function, fwhm, points,
                         attribute="raman")
        return xs, ys, RAMAN_LABEL, RAMAN_NOTE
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


def csv_table_text(columns) -> str:
    """Every column of a table as CSV, header first, every row kept.

    ``columns`` is [(name, values)]. The numbers are written as they were read,
    without rounding: this is the data, not the picture of it.
    """
    names = [name.replace(",", " ") for name, _values in columns]
    length = max((len(values) for _name, values in columns), default=0)
    lines = [",".join(names)]
    for index in range(length):
        cells = []
        for _name, values in columns:
            # Ten significant digits, no rounding to zero: an intensity of
            # 1.2e-09 is data, and "0.000000" would lose it.
            cells.append("" if index >= len(values) else f"{values[index]:.10g}")
        lines.append(",".join(cells))
    return "\n".join(lines) + "\n"
