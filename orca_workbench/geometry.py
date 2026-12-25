"""Geometries: reading a .xyz file or a pasted block of coordinates.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass

# Element symbols in order of atomic number (Z = 1, 2, 3, ...).
_ELEMENTS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni "
    "Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe "
    "Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg "
    "Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg "
    "Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
).split()

ATOMIC_NUMBER = {symbol: z for z, symbol in enumerate(_ELEMENTS, start=1)}

# Standard atomic weights, in the same order as _ELEMENTS, in u. ORCA prints a
# mode's displacements weighted by 1/sqrt(m_i), so undoing that weight is the
# only way to draw a true Cartesian displacement: the largest entries in a
# printed mode are always the hydrogens, which move furthest for the least mass.
# For elements with no stable isotope the mass number of the longest-lived one
# is used, which is what a calculation uses anyway.
_ATOMIC_MASS = (
    1.008, 4.0026, 6.94, 9.0122, 10.81, 12.011, 14.007, 15.999, 18.998, 20.180,
    22.990, 24.305, 26.982, 28.085, 30.974, 32.06, 35.45, 39.948, 39.098, 40.078,
    44.956, 47.867, 50.942, 51.996, 54.938, 55.845, 58.933, 58.693, 63.546, 65.38,
    69.723, 72.630, 74.922, 78.971, 79.904, 83.798, 85.468, 87.62, 88.906, 91.224,
    92.906, 95.95, 98.0, 101.07, 102.906, 106.42, 107.868, 112.414, 114.818, 118.710,
    121.760, 127.60, 126.904, 131.293, 132.905, 137.327, 138.905, 140.116, 140.908,
    144.242, 145.0, 150.36, 151.964, 157.25, 158.925, 162.500, 164.930, 167.259,
    168.934, 173.045, 174.967, 178.486, 180.948, 183.84, 186.207, 190.23, 192.217,
    195.084, 196.967, 200.592, 204.38, 207.2, 208.980, 209.0, 210.0, 222.0, 223.0,
    226.0, 227.0, 232.038, 231.036, 238.029, 237.0, 244.0, 243.0, 247.0, 247.0,
    251.0, 252.0, 257.0, 258.0, 259.0, 266.0, 267.0, 268.0, 269.0, 270.0, 277.0,
    278.0, 281.0, 282.0, 285.0, 286.0, 289.0, 290.0, 293.0, 294.0, 294.0,
)

ATOMIC_MASS = {symbol: mass for symbol, mass in zip(_ELEMENTS, _ATOMIC_MASS)}


def atomic_mass(symbol: str) -> float | None:
    """The standard atomic weight in u, or None for a symbol we do not know."""
    return ATOMIC_MASS.get(symbol)


class GeometryError(ValueError):
    """The text does not hold a geometry we can read."""


@dataclass(frozen=True)
class Atom:
    symbol: str
    x: float
    y: float
    z: float

    def as_xyz_line(self) -> str:
        return f"{self.symbol:<3s}{self.x:>16.8f}{self.y:>16.8f}{self.z:>16.8f}"


def normalize_symbol(token: str) -> str:
    """'o' -> 'O', 'CL' -> 'Cl'. Raises GeometryError for unknown symbols."""
    if not token or not token[0].isalpha():
        raise GeometryError(f"{token!r} is not an element symbol.")
    symbol = token[0].upper() + token[1:].lower()
    if symbol not in ATOMIC_NUMBER:
        raise GeometryError(f"{token!r} is not an element symbol I know.")
    return symbol


def _is_int(text: str) -> bool:
    try:
        int(text)
    except ValueError:
        return False
    return True


def _atom_from_line(line: str) -> Atom | None:
    parts = line.split()
    if len(parts) < 4:
        return None
    try:
        symbol = normalize_symbol(parts[0])
        x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
    except (GeometryError, ValueError):
        return None
    return Atom(symbol, x, y, z)


def parse_geometry(text: str) -> list[Atom]:
    """Read a geometry from .xyz text or from bare 'Element x y z' lines.

    An optional leading atom count is checked against what was read, and the
    trailing '*' of an ORCA coordinate block is accepted. Anything that is not
    an atom line and not the count or a comment is reported as an error rather
    than skipped, so a mis-paste cannot quietly drop atoms.
    """
    if not text or not text.strip():
        raise GeometryError("There is no geometry text to read.")

    lines = [line.rstrip() for line in text.splitlines()]
    atoms: list[Atom] = []
    declared_count: int | None = None
    seen_atoms = False

    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        if line == "*":
            break
        if not seen_atoms and declared_count is None and _is_int(line):
            declared_count = int(line)
            continue
        atom = _atom_from_line(line)
        if atom is None:
            if not seen_atoms:
                continue  # comment line above the coordinates
            raise GeometryError(
                f"Line {number} is not an atom line: {line!r}. "
                "Expected 'Element x y z'."
            )
        seen_atoms = True
        atoms.append(atom)

    if not atoms:
        raise GeometryError("No atoms were found in that text.")
    if declared_count is not None and declared_count != len(atoms):
        raise GeometryError(
            f"The file says {declared_count} atoms but {len(atoms)} were read."
        )
    return atoms


def format_xyz(atoms: list[Atom], comment: str = "") -> str:
    """Plain .xyz text for a set of atoms."""
    body = "\n".join(atom.as_xyz_line() for atom in atoms)
    return f"{len(atoms)}\n{comment}\n{body}\n"


def read_xyz_file(path: str) -> list[Atom]:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return parse_geometry(handle.read())
