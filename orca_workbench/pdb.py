"""PDB files: the atoms, their residues, and the bonds the file states.

A PDB is a fixed-column format with a lot of history in it. The three things
that go wrong in a careless reader are handled here on purpose:

* The element is taken from columns 77-78 when the file fills them, and from
  the atom name when it does not. An atom name is not an element name: ``CA``
  is a carbon alpha in an amino acid and a calcium ion in a HETATM, so the
  residue decides which reading is meant.
* Alternate locations: only the blank and ``A`` conformers are kept, and the
  ones that were dropped are named rather than lost silently.
* Models: a multi-model file (an NMR ensemble, or a trajectory written out)
  gives one model per MODEL/ENDMDL block, and the caller opens the first and
  offers the rest, the way the SD picker does.

Waters and hydrogens are kept. ``skip_waters`` is the only thing removed, it is
off by default, and it is a visible choice in the window rather than a default
nobody can see.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from .geometry import Atom, GeometryError, normalize_symbol

# Residues in which an atom name such as CA, CD, NE or OG means a carbon,
# nitrogen or oxygen and never a two-letter element. The twenty amino acids,
# the common modified ones, and the nucleic acid residues.
_STANDARD_RESIDUES = {
    "ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE",
    "LEU", "LYS", "MET", "PHE", "PRO", "SER", "THR", "TRP", "TYR", "VAL",
    "MSE", "SEC", "PYL", "HYP", "CSO", "SEP", "TPO", "PTR", "MLY", "KCX",
    "A", "C", "G", "U", "I", "DA", "DC", "DG", "DT", "DI", "ADE", "CYT",
    "GUA", "THY", "URA",
}

_WATER_RESIDUES = {"HOH", "WAT", "H2O", "DOD", "TIP", "TIP3"}

# Columns, counting from zero, as the PDB format defines them.
_RECORD = slice(0, 6)
_SERIAL = slice(6, 11)
_NAME = slice(12, 16)
_ALT_LOC = slice(16, 17)
_RESIDUE = slice(17, 20)
_CHAIN = slice(21, 22)
_RESIDUE_NUMBER = slice(22, 26)
_X = slice(30, 38)
_Y = slice(38, 46)
_Z = slice(46, 54)
_ELEMENT = slice(76, 78)


@dataclass(frozen=True)
class AtomLabel:
    """What the file says about an atom beyond its coordinates."""

    name: str = ""
    residue: str = ""
    number: str = ""
    chain: str = ""

    @property
    def residue_text(self) -> str:
        """'ALA 12 A', or as much of that as the file gave."""
        parts = [part for part in (self.residue, self.number, self.chain) if part]
        return " ".join(parts)

    def describe(self) -> str:
        """'CA of ALA 12 A', for a row in a table."""
        if self.name and self.residue_text:
            return f"{self.name} of {self.residue_text}"
        return self.name or self.residue_text


@dataclass(frozen=True)
class PdbModel:
    """One model read out of a PDB file."""

    title: str
    atoms: tuple[Atom, ...]
    labels: tuple[AtomLabel, ...]
    bond_list: tuple[tuple[int, int, int], ...] = ()
    from_conect: bool = False
    waters: int = 0
    dropped_alt_locations: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def atom_count(self) -> int:
        return len(self.atoms)

    def describe(self) -> str:
        parts = [f"{self.title.strip() or '(no title)'} ({self.atom_count} atoms"]
        if self.bond_list:
            parts.append(f", {len(self.bond_list)} bonds from CONECT")
        if self.waters:
            parts.append(f", {self.waters} water atoms")
        parts.append(")")
        return "".join(parts)


def _element_from_name(name: str, residue: str) -> str:
    """The element an atom name stands for, when the file left it blank.

    An atom name is right-justified in four columns, and for a one-letter
    element the first character is usually a space. The two-letter reading is
    only tried where it is meant: outside the standard residues, where ``CA``
    is a calcium rather than a carbon alpha.
    """
    stripped = name.strip()
    if not stripped:
        return ""
    letters = "".join(character for character in stripped if character.isalpha())
    if not letters:
        return ""
    if residue.strip().upper() in _STANDARD_RESIDUES:
        return letters[0].upper()
    # A name that starts with a digit or a space in the first column is a
    # one-letter element with the rest of the name after it ("1HG1").
    if name[:1] in (" ", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
        return letters[0].upper()
    if len(letters) >= 2:
        try:
            return normalize_symbol(letters[:2])
        except GeometryError:
            pass
    return letters[0].upper()


def _float_or_none(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _atom_line(line: str, number: int):
    """(Atom, AtomLabel, altLoc, residue name) from an ATOM or HETATM line."""
    name = line[_NAME]
    residue = line[_RESIDUE].strip()
    element = line[_ELEMENT].strip()
    if element:
        try:
            symbol = normalize_symbol(element)
        except GeometryError as error:
            raise GeometryError(
                f"line {number}: the element columns say {element!r}, which is "
                "not an element symbol."
            ) from error
    else:
        symbol = _element_from_name(name, residue)
        if not symbol:
            raise GeometryError(
                f"line {number}: no element in the element columns and none to "
                f"be read from the atom name {name!r}."
            )
        symbol = normalize_symbol(symbol)
    x = _float_or_none(line[_X])
    y = _float_or_none(line[_Y])
    z = _float_or_none(line[_Z])
    if x is None or y is None or z is None:
        raise GeometryError(
            f"line {number}: the coordinates are not three numbers: "
            f"{line[_X]!r} {line[_Y]!r} {line[_Z]!r}."
        )
    label = AtomLabel(name=name.strip(), residue=residue,
                      number=line[_RESIDUE_NUMBER].strip(),
                      chain=line[_CHAIN].strip())
    return Atom(symbol, x, y, z), label, line[_ALT_LOC].strip(), residue


def _conect_pairs(line: str) -> list[tuple[int, int]]:
    """The serial pairs a CONECT line states, one-based."""
    pairs = []
    try:
        first = int(line[_SERIAL])
    except ValueError:
        return pairs
    for start in range(11, len(line.rstrip("\n")), 5):
        chunk = line[start:start + 5].strip()
        if not chunk:
            continue
        try:
            second = int(chunk)
        except ValueError:
            continue
        if second != first:
            pairs.append((first, second))
    return pairs


def parse_pdb(text: str, skip_waters: bool = False) -> list[PdbModel]:
    """Every model in the text, in file order. Empty when there are no atoms."""
    models: list[list] = []
    current: list = []
    in_model = False
    conect: list[tuple[int, int]] = []
    dropped: dict[str, int] = {}
    skipped_waters = 0
    title = ""
    atom_lines = 0

    def close_model() -> None:
        nonlocal current
        if current:
            models.append(current)
        current = []

    for number, line in enumerate(text.splitlines(), start=1):
        record = line[_RECORD].strip().upper()
        if record == "TITLE" and not title:
            title = line[10:].strip()
            continue
        if record == "MODEL":
            close_model()
            in_model = True
            continue
        if record == "ENDMDL":
            close_model()
            in_model = False
            continue
        if record == "CONECT":
            conect.extend(_conect_pairs(line))
            continue
        if record not in ("ATOM", "HETATM"):
            continue
        atom_lines += 1
        atom, label, alt, residue = _atom_line(line, number)
        if alt and alt not in ("A",):
            dropped[alt] = dropped.get(alt, 0) + 1
            continue
        if skip_waters and residue.upper() in _WATER_RESIDUES:
            skipped_waters += 1
            continue
        current.append((atom, label, residue))
    close_model()
    if not models:
        if atom_lines and skipped_waters:
            return []
        return []

    notes: list[str] = []
    if dropped:
        described = ", ".join(f"{alt} ({count} atoms)"
                              for alt, count in sorted(dropped.items()))
        notes.append(
            f"Alternate locations {described} were dropped; the blank and A "
            "conformers are the ones kept."
        )
    if skipped_waters:
        notes.append(f"{skipped_waters} water atoms were skipped, as asked.")

    result: list[PdbModel] = []
    for index, atoms_and_labels in enumerate(models, start=1):
        atoms = tuple(entry[0] for entry in atoms_and_labels)
        labels = tuple(entry[1] for entry in atoms_and_labels)
        waters = sum(1 for entry in atoms_and_labels
                     if entry[2].upper() in _WATER_RESIDUES)
        # CONECT is per file, not per model, so it is used for the first model
        # only; a multi-model file's later models would get bonds that may not
        # be theirs.
        bonds: tuple[tuple[int, int, int], ...] = ()
        from_conect = False
        if conect and index == 1:
            bonds, from_conect = _bonds_from_conect(conect, len(atoms))
        model_notes = list(notes)
        if len(models) > 1:
            model_notes.insert(0, f"Model {index} of {len(models)}.")
        if conect and index == 1 and not from_conect:
            model_notes.append(
                "The CONECT records name atoms this model does not have, so the "
                "bonds they state are not used."
            )
        if not bonds:
            model_notes.append(
                "This file states no usable CONECT bonds, so the bonds are "
                "perceived from the coordinates when the molecule is built."
            )
        result.append(PdbModel(
            title=title if len(models) == 1 else f"{title} - model {index}".strip(),
            atoms=atoms, labels=labels, bond_list=bonds, from_conect=from_conect,
            waters=waters, dropped_alt_locations=tuple(sorted(dropped)),
            notes=tuple(model_notes),
        ))
    return result


def _bonds_from_conect(pairs: list[tuple[int, int]], atom_count: int):
    """(bond list, whether every serial named an atom of this model)."""
    seen = set()
    bonds = []
    for first, second in pairs:
        if not (1 <= first <= atom_count and 1 <= second <= atom_count):
            return (), False
        key = (min(first, second), max(first, second))
        if key in seen:
            continue
        seen.add(key)
        # CONECT does not state bond orders, so every bond is single here and
        # the note says so rather than inventing orders.
        bonds.append((first - 1, second - 1, 1))
    return tuple(bonds), True


def read_pdb_file(path: str, skip_waters: bool = False) -> list[PdbModel]:
    """Every model in a PDB file, or GeometryError with the reason."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as error:
        raise GeometryError(f"{path} could not be read: {error}") from error
    return parse_pdb(text, skip_waters=skip_waters)
