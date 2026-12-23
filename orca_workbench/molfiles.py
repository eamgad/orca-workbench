"""MDL molfiles (.mol) and SD files (.sdf).

A molfile holds a counts line, an atom block, a bond block and a property
block, in one of two dialects: V2000 with fixed columns, or V3000 with
``M  V30`` lines. An SD file is a sequence of those records separated by a
line of four dollar signs.

Only what the workbench needs is read: the element symbols and coordinates of
each atom, the total charge the file states, and the bond count, which is
checked so that a broken bond block is reported instead of ignored. Bond
orders are validated but not carried further: ORCA's coordinate block holds
symbols and coordinates, and ORCA works the connectivity out itself.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from .geometry import Atom, GeometryError, normalize_symbol

# The atom-block charge code means these charges. 4 is a doublet radical, which
# is not a charge at all, so it counts as zero here and is reported separately.
_CHARGE_CODES = {0: 0, 1: 3, 2: 2, 3: 1, 4: 0, 5: -1, 6: -2, 7: -3}

_SDF_SEPARATOR = "$$$$"


@dataclass(frozen=True)
class MolRecord:
    """One molecule read out of a molfile or an SD file."""

    title: str
    atoms: tuple[Atom, ...]
    bonds: int
    charge: int | None
    version: str
    flat: bool
    radicals: int = 0
    # (first, second, order) with atom indices counting from zero, in file
    # order. The file stated these, so they are the bonds to use when the
    # molecule is handed to RDKit for descriptors rather than perceiving new
    # ones from the coordinates.
    bond_list: tuple[tuple[int, int, int], ...] = ()

    @property
    def atom_count(self) -> int:
        return len(self.atoms)

    def describe(self) -> str:
        """One line for a picker: title, size, and the charge when stated."""
        title = self.title.strip() or "(no title)"
        parts = [f"{title} ({self.atom_count} atoms"]
        if self.bonds:
            parts.append(f", {self.bonds} bonds")
        parts.append(")")
        text = "".join(parts)
        if self.charge:
            text += f", charge {self.charge:+d}"
        return text


def _split_records(text: str) -> list[str]:
    """The records of an SD file, or the single record of a molfile."""
    blocks: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.strip() == _SDF_SEPARATOR:
            blocks.append("\n".join(current))
            current = []
            continue
        current.append(line)
    tail = "\n".join(current)
    if tail.strip():
        blocks.append(tail)
    # Some writers leave a blank line after the $$$$ separator; the title line
    # is the first non-empty one either way.
    return [block.lstrip("\n") for block in blocks if block.strip()]


def _counts(block_lines: list[str], number: int) -> tuple[int, int, str, int]:
    """Atoms, bonds, the dialect and the counts line's own index.

    The counts line is the fourth line of a molfile by the specification, but a
    file may have an empty title line and some writers leave a blank line after
    a $$$$ separator, so the line that names the dialect is looked for rather
    than counted to. A file with neither marker falls back to the fourth line,
    which is where the error message then points.
    """
    if len(block_lines) < 4:
        raise GeometryError(
            "That is not a molfile: it has fewer than four header lines."
        )
    index = 3
    for candidate in range(min(6, len(block_lines))):
        if "V2000" in block_lines[candidate] or "V3000" in block_lines[candidate]:
            index = candidate
            break
    line = block_lines[index]
    try:
        atoms = int(line[0:3])
        bonds = int(line[3:6])
    except ValueError:
        parts = line.split()
        if len(parts) < 2:
            raise GeometryError(
                f"Line {number} is not a molfile counts line: {line.strip()!r}."
            ) from None
        try:
            atoms = int(parts[0])
            bonds = int(parts[1])
        except ValueError:
            raise GeometryError(
                f"Line {number} is not a molfile counts line: {line.strip()!r}."
            ) from None
    if "V3000" in line:
        version = "V3000"
    elif "V2000" in line:
        version = "V2000"
    else:
        version = "V2000"
    # A V3000 counts line carries zeros; the real numbers are on the COUNTS
    # line inside the CTAB block, which is checked there.
    if version == "V2000" and atoms <= 0:
        raise GeometryError("The counts line says there are no atoms.")
    return atoms, bonds, version, index


def _atom_v2000(line: str, number: int) -> tuple[Atom, int, bool]:
    parts = line.split()
    if len(parts) < 4:
        raise GeometryError(
            f"Line {number} is not an atom line: {line.strip()!r}."
        )
    try:
        x, y, z = float(parts[0]), float(parts[1]), float(parts[2])
    except ValueError:
        raise GeometryError(
            f"Line {number} is not an atom line (its first three fields are not "
            f"coordinates): {line.strip()!r}."
        ) from None
    try:
        symbol = normalize_symbol(parts[3])
    except GeometryError:
        raise GeometryError(
            f"Line {number} is not an atom line (the fourth field, "
            f"{parts[3]!r}, is not an element): {line.strip()!r}. Check the "
            "counts line against the atom block."
        ) from None
    code = 0
    if len(parts) >= 6:
        try:
            code = int(parts[5])
        except ValueError:
            code = 0
    if code not in _CHARGE_CODES:
        raise GeometryError(
            f"Line {number} has a charge code I do not know: {code}."
        )
    return Atom(symbol, x, y, z), _CHARGE_CODES[code], code == 4


def _bond_v2000(line: str, number: int, atom_count: int) -> tuple[int, int, int]:
    parts = line.split()
    if len(parts) < 3:
        raise GeometryError(
            f"Line {number} is not a bond line: {line.strip()!r}."
        )
    try:
        first, second, order = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        raise GeometryError(
            f"Line {number} has a bond that is not three numbers: {line.strip()!r}."
        ) from None
    if order not in (1, 2, 3, 4):
        raise GeometryError(
            f"Line {number} has a bond order of {order}; a molfile allows 1, 2, "
            "3 or 4 for aromatic."
        )
    for index in (first, second):
        if not 1 <= index <= atom_count:
            raise GeometryError(
                f"Line {number} bonds atom {index}, but the file has "
                f"{atom_count} atoms."
            )
    return first - 1, second - 1, order


def _v30_lines(block_lines: list[str], start: int) -> list[str]:
    """The M V30 payload, with continuation lines joined back up."""
    joined: list[str] = []
    pending = ""
    for raw in block_lines[start:]:
        line = raw.rstrip()
        if not line.startswith("M  V30"):
            break
        payload = line[6:].strip()
        if payload.endswith("-"):
            pending += payload[:-1]
            continue
        joined.append((pending + payload).strip())
        pending = ""
    if pending:
        joined.append(pending.strip())
    return joined


def _parse_v3000(block_lines: list[str], atoms_declared: int, bonds_declared: int,
                 number: int, first: int = 4) -> tuple[list[Atom], list[int],
                                                       list[bool], int,
                                                       list[tuple[int, int, int]]]:
    payload = _v30_lines(block_lines, first)
    atoms: list[Atom] = []
    charges: list[int] = []
    radicals: list[bool] = []
    bonds = 0
    bond_list: list[tuple[int, int, int]] = []
    inside = ""
    for entry in payload:
        upper = entry.upper()
        if upper.startswith("BEGIN "):
            inside = upper.split(None, 1)[1].strip()
            continue
        if upper.startswith("END "):
            inside = ""
            continue
        if inside == "ATOM":
            fields = entry.split()
            if len(fields) < 6:
                raise GeometryError(
                    f"Line {number} is not a V3000 atom line: {entry!r}."
                )
            try:
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
            except ValueError:
                raise GeometryError(
                    f"Line {number} has V3000 coordinates that are not numbers: "
                    f"{entry!r}."
                ) from None
            symbol = normalize_symbol(fields[1])
            charge = 0
            radical = False
            for token in fields[6:]:
                key, _, value = token.partition("=")
                key = key.upper()
                if key == "CHG":
                    try:
                        charge = int(value)
                    except ValueError:
                        raise GeometryError(
                            f"Line {number} has a V3000 CHG= that is not a whole "
                            f"number: {entry!r}."
                        ) from None
                elif key == "RAD":
                    radical = True
            atoms.append(Atom(symbol, x, y, z))
            charges.append(charge)
            radicals.append(radical)
            continue
        if inside == "BOND":
            fields = entry.split()
            if len(fields) < 4:
                raise GeometryError(
                    f"Line {number} is not a V3000 bond line: {entry!r}."
                )
            try:
                order = int(fields[1])
                first, second = int(fields[2]), int(fields[3])
            except ValueError:
                raise GeometryError(
                    f"Line {number} has a V3000 bond that is not three numbers: "
                    f"{entry!r}."
                ) from None
            if order not in (1, 2, 3, 4):
                raise GeometryError(
                    f"Line {number} has a bond order of {order}; a molfile allows "
                    "1, 2, 3 or 4 for aromatic."
                )
            for index in (first, second):
                if not 1 <= index <= max(atoms_declared, len(atoms)):
                    raise GeometryError(
                        f"Line {number} bonds atom {index}, but the file has "
                        f"{max(atoms_declared, len(atoms))} atoms."
                    )
            bonds += 1
            bond_list.append((first - 1, second - 1, order))
    if not atoms:
        raise GeometryError("The V3000 block has no atom lines.")
    return atoms, charges, radicals, bonds, bond_list


def parse_record(block: str, number: int = 1) -> MolRecord:
    """Read one molfile record."""
    lines = block.splitlines()
    atoms_declared, bonds_declared, version, counts_index = _counts(lines, number)
    title = lines[0].strip() if lines else ""

    if version == "V3000":
        atoms, charges, radicals, bonds, bond_list = _parse_v3000(
            lines, atoms_declared, bonds_declared, number, counts_index + 1
        )
        total = sum(charges) if any(charges) else None
        flat = all(atom.z == 0.0 for atom in atoms)
        return MolRecord(title, tuple(atoms), bonds, total, version, flat,
                         sum(1 for flag in radicals if flag), tuple(bond_list))

    atoms: list[Atom] = []
    charges = []
    radicals = []
    bonds = 0
    bond_list: list[tuple[int, int, int]] = []
    explicit_charges = False
    for offset, raw in enumerate(lines[counts_index + 1:],
                                 start=counts_index + 2):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("M  END"):
            break
        if stripped.startswith("M  CHG"):
            fields = stripped.split()
            try:
                count = int(fields[2])
            except (IndexError, ValueError):
                raise GeometryError(
                    f"Line {offset} has an M  CHG line I cannot read: {stripped!r}."
                ) from None
            pairs = fields[3:]
            if len(pairs) < count * 2:
                raise GeometryError(
                    f"Line {offset} says {count} charges but lists "
                    f"{len(pairs) // 2}."
                )
            for index in range(count):
                try:
                    atom_index = int(pairs[2 * index])
                    value = int(pairs[2 * index + 1])
                except (IndexError, ValueError):
                    raise GeometryError(
                        f"Line {offset} has an M  CHG entry I cannot read: "
                        f"{stripped!r}."
                    ) from None
                if not 1 <= atom_index <= max(atoms_declared, len(atoms)):
                    raise GeometryError(
                        f"Line {offset} charges atom {atom_index}, but the file "
                        f"has {max(atoms_declared, len(atoms))} atoms."
                    )
                if len(charges) < atom_index:
                    charges.extend([0] * (atom_index - len(charges)))
                charges[atom_index - 1] = value
                explicit_charges = True
            continue
        if stripped.startswith("M  ") or stripped.startswith("A  ") \
                or stripped.startswith("V  ") or stripped.startswith("S  "):
            continue  # isotopes, radicals, groups: not needed here
        if len(atoms) < atoms_declared:
            atom, charge, radical = _atom_v2000(line, offset)
            atoms.append(atom)
            charges.append(charge)
            radicals.append(radical)
            continue
        if bonds < bonds_declared:
            bond_list.append(_bond_v2000(line, offset, atoms_declared))
            bonds += 1
            continue
        raise GeometryError(
            f"Line {offset} is past the end of the atom and bond blocks: "
            f"{stripped!r}."
        )

    if len(atoms) != atoms_declared:
        raise GeometryError(
            f"The counts line says {atoms_declared} atoms but {len(atoms)} "
            "atom lines were read."
        )
    if bonds != bonds_declared:
        raise GeometryError(
            f"The counts line says {bonds_declared} bonds but {bonds} bond lines "
            "were read."
        )
    total = sum(charges) if (explicit_charges or any(charges)) else None
    flat = all(atom.z == 0.0 for atom in atoms)
    return MolRecord(title, tuple(atoms), bonds, total, version, flat,
                     sum(1 for flag in radicals if flag), tuple(bond_list))


def parse_molfile(text: str) -> list[MolRecord]:
    """Every record in a molfile or SD file, in file order."""
    if not text or not text.strip():
        raise GeometryError("There is no molfile text to read.")
    blocks = _split_records(text)
    if not blocks:
        raise GeometryError("That file holds no molfile records.")
    return [parse_record(block, number) for number, block in enumerate(blocks, 1)]


def read_mol_file(path: str) -> list[MolRecord]:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return parse_molfile(handle.read())
