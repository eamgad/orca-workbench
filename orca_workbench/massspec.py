"""The isotope pattern of a molecular formula, computed here.

ORCA prints no mass spectrum, so this module builds one: the monoisotopic mass,
the average mass, and the abundance of every nominal mass from M upwards. The
isotope masses and abundances are RDKit's periodic table data (which follows the
IUPAC values), not numbers typed in from memory, and nothing here is read from
an ORCA output.

No Qt in this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# How far above M the envelope is followed before it is cut off. M+5 is enough
# to show the shape for any organic molecule, and for a formula with several
# chlorines or bromines the peaks that matter are M, M+2 and M+4.
MAX_SHIFT = 5


@dataclass(frozen=True)
class Isotopologue:
    """One nominal mass in the envelope, with what makes it up."""

    shift: int                 # 0 for M, 1 for M+1, and so on
    label: str                 # "M", "M+1", ...
    mass: float                # exact mass of the lightest combination there
    abundance: float           # fraction of the molecules, 0 to 1
    relative: float            # per cent of the base peak, 0 to 100


@dataclass
class Pattern:
    """The envelope for one formula."""

    formula: str
    counts: dict[str, int]
    monoisotopic: float
    average: float
    peaks: list[Isotopologue] = field(default_factory=list)
    note: str = ""

    @property
    def base_peak(self) -> Isotopologue | None:
        return max(self.peaks, key=lambda peak: peak.abundance) if self.peaks else None


def _table():
    from rdkit import Chem

    return Chem.GetPeriodicTable()


def element_isotopes(symbol: str) -> list[tuple[int, float, float]]:
    """(mass number, abundance in per cent, exact mass) for one element."""
    table = _table()
    try:
        number = table.GetAtomicNumber(symbol)
    except Exception:  # noqa: BLE001 - an unknown element is reported, not guessed
        return []
    isotopes = []
    for mass_number in range(number, 3 * number + 3):
        try:
            abundance = table.GetAbundanceForIsotope(number, mass_number)
            mass = table.GetMassForIsotope(number, mass_number)
        except Exception:  # noqa: BLE001 - that mass number does not exist
            continue
        if abundance > 1e-6:
            isotopes.append((mass_number, abundance, mass))
    return isotopes


def element_average_mass(symbol: str) -> float:
    return float(_table().GetAtomicWeight(_table().GetAtomicNumber(symbol)))


def _element_distribution(symbol: str) -> dict[int, float]:
    """The nominal-mass offsets of one element and their abundances.

    The offset is counted from the element's lightest isotope, which is the one
    in the monoisotopic peak, so carbon contributes at 0 and +1 and chlorine at
    0 and +2.
    """
    isotopes = element_isotopes(symbol)
    if not isotopes:
        return {0: 1.0}
    lightest = min(mass_number for mass_number, _abundance, _mass in isotopes)
    distribution: dict[int, float] = {}
    for mass_number, abundance, _mass in isotopes:
        offset = mass_number - lightest
        distribution[offset] = distribution.get(offset, 0.0) + abundance / 100.0
    return distribution


def _convolve(first: dict[int, float], second: dict[int, float],
              limit: int) -> dict[int, float]:
    result: dict[int, float] = {}
    for offset_a, weight_a in first.items():
        for offset_b, weight_b in second.items():
            offset = offset_a + offset_b
            if offset > limit:
                continue
            result[offset] = result.get(offset, 0.0) + weight_a * weight_b
    return result


def counts_from_symbols(symbols) -> dict[str, int]:
    counts: dict[str, int] = {}
    for symbol in symbols:
        counts[symbol] = counts.get(symbol, 0) + 1
    return counts


def formula_text(counts: dict[str, int]) -> str:
    """A formula in the usual order: C, then H, then the rest alphabetically."""
    order = sorted(counts, key=lambda symbol: (symbol != "C", symbol != "H", symbol))
    parts = []
    for symbol in order:
        count = counts[symbol]
        if count <= 0:
            continue
        parts.append(symbol if count == 1 else f"{symbol}{count}")
    return "".join(parts)


def pattern(counts: dict[str, int], limit: int = MAX_SHIFT) -> Pattern:
    """The isotope envelope for a formula given as element counts."""
    counts = {symbol: count for symbol, count in counts.items() if count > 0}
    if not counts:
        return Pattern("", {}, 0.0, 0.0,
                       note="There is no formula to build a mass spectrum from.")

    unknown = [symbol for symbol in counts if not element_isotopes(symbol)]
    if unknown:
        return Pattern(
            formula_text(counts), counts, 0.0, 0.0,
            note=("No isotope data for "
                  + ", ".join(sorted(unknown))
                  + ", so no pattern is shown rather than one that would be "
                    "wrong."),
        )

    monoisotopic = 0.0
    average = 0.0
    distribution: dict[int, float] = {0: 1.0}
    for symbol, count in counts.items():
        isotopes = element_isotopes(symbol)
        lightest = min(mass_number for mass_number, _a, _m in isotopes)
        lightest_mass = next(mass for mass_number, _a, mass in isotopes
                             if mass_number == lightest)
        monoisotopic += count * lightest_mass
        average += count * element_average_mass(symbol)
        for _ in range(count):
            distribution = _convolve(distribution, _element_distribution(symbol),
                                     limit)

    total = sum(distribution.values())
    if total <= 0:
        return Pattern(formula_text(counts), counts, monoisotopic, average,
                       note="The isotope abundances do not add up, so no "
                            "pattern is shown.")

    # The exact mass of each nominal peak: the monoisotopic mass plus the mass
    # difference of the isotope that makes it up. For the peaks the envelope
    # actually shows, that is the lightest combination at that offset, which is
    # what a mass spectrometer's resolution would separate.
    exact = {0: monoisotopic}
    for shift in range(1, limit + 1):
        exact[shift] = monoisotopic + _shift_mass(counts, shift)

    peaks = []
    for shift in range(0, limit + 1):
        abundance = distribution.get(shift, 0.0) / total
        peaks.append(Isotopologue(shift, "M" if shift == 0 else f"M+{shift}",
                                  round(exact.get(shift, monoisotopic), 6),
                                  abundance, 0.0))
    base = max(peaks, key=lambda peak: peak.abundance).abundance or 1.0
    peaks = [Isotopologue(peak.shift, peak.label, peak.mass, peak.abundance,
                          round(100.0 * peak.abundance / base, 4)) for peak in peaks]

    return Pattern(
        formula=formula_text(counts),
        counts=counts,
        monoisotopic=round(monoisotopic, 6),
        average=round(average, 6),
        peaks=peaks,
        note=("Computed here from the molecular formula and the natural isotope "
              "abundances in RDKit's periodic table. ORCA prints no mass "
              "spectrum, so this is not read from the output."),
    )


def _shift_mass(counts: dict[str, int], shift: int) -> float:
    """The mass added by the cheapest way to raise the nominal mass by `shift`.

    One neutron is 1.00335 u for the 13C/12C pair, 0.99703 for 2H/1H and
    1.99705 for 18O/16O, so M+1 and M+2 do not sit at exact integers. This takes
    the lightest combination that reaches the shift, element by element, which
    is the one the peak is built on.
    """
    options: list[tuple[float, int]] = []
    for symbol, count in counts.items():
        isotopes = element_isotopes(symbol)
        if not isotopes:
            continue
        lightest = min(mass_number for mass_number, _a, _m in isotopes)
        lightest_mass = next(mass for mass_number, _a, mass in isotopes
                             if mass_number == lightest)
        for mass_number, _abundance, mass in isotopes:
            delta = mass_number - lightest
            if delta == 0:
                continue
            options.append((mass - lightest_mass, delta))
    # A small dynamic programme over the nominal shift, keeping the lightest
    # mass that reaches each offset.
    best = [float("inf")] * (shift + 1)
    best[0] = 0.0
    for _ in range(shift):
        updated = list(best)
        for offset in range(shift + 1):
            if best[offset] == float("inf"):
                continue
            for delta_mass, delta_nominal in options:
                target = offset + delta_nominal
                if target > shift:
                    continue
                candidate = best[offset] + delta_mass
                if candidate < updated[target]:
                    updated[target] = candidate
        best = updated
    return 0.0 if best[shift] == float("inf") else best[shift]


def pattern_for_symbols(symbols, limit: int = MAX_SHIFT) -> Pattern:
    return pattern(counts_from_symbols(symbols), limit)
