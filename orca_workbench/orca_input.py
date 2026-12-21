"""Building the ORCA input file for a single-point job.

No Qt in this module.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .geometry import Atom

# Commonly used method and basis keywords, offered as suggestions only.
COMMON_METHODS = (
    "B3LYP", "B3LYP/G", "PBE0", "PBE", "r2SCAN-3c", "wB97X-D3", "M06-2X",
    "TPSS", "HF", "MP2", "DLPNO-CCSD(T)",
)
COMMON_BASES = (
    "def2-SVP", "def2-TZVP", "def2-TZVPP", "def2-QZVP", "6-31G*", "6-311G**",
    "cc-pVDZ", "cc-pVTZ", "ma-def2-SVP",
)


HEADING_MARK = "\u2014"   # the dash the group headings in the lists are made of


def looks_like_heading(text: str) -> bool:
    """True for a group heading such as "— GGA —", which is not a keyword."""
    stripped = text.strip()
    return (stripped.startswith(HEADING_MARK)
            and stripped.endswith(HEADING_MARK)
            and len(stripped) > 1)


def check_method_and_basis(method: str, basis: str) -> None:
    """Neither the method nor the basis may be empty or a group heading."""
    for label, value in (("method", method), ("basis", basis)):
        if not value or not value.strip():
            raise InputError(
                f"The {label} is empty, so there is nothing to write on the ! line. "
                f"Choose a {label} from the list, or type the keyword ORCA expects."
            )
        if looks_like_heading(value):
            raise InputError(
                f"The {label} box holds a group heading ({value.strip()}), which is "
                f"not an ORCA keyword. Choose a {label} from under that heading."
            )


def first_non_ascii(text: str) -> tuple[int, str] | None:
    """The first non-ASCII character in the text, with the line it is on."""
    for number, line in enumerate(text.splitlines(), start=1):
        for character in line:
            if ord(character) > 127:
                return number, character
    return None


def require_ascii(text: str) -> None:
    """ORCA refuses any input holding a non-ASCII character, so refuse first."""
    found = first_non_ascii(text)
    if found is None:
        return
    number, character = found
    raise InputError(
        f"The input would hold a non-ASCII character on line {number}: "
        f"{character!r} (U+{ord(character):04X}). ORCA rejects any input with one, "
        "so nothing was written."
    )


def ascii_only(text: str) -> str:
    """The same text with every non-ASCII character replaced by '?'."""
    return "".join(character if ord(character) < 128 else "?" for character in text)


class InputError(ValueError):
    """The form values cannot make a valid ORCA input."""


@dataclass
class SinglePointJob:
    """The form of a single-point calculation."""

    method: str = "B3LYP"
    basis: str = "def2-SVP"
    charge: int = 0
    multiplicity: int = 1
    extra_keywords: str = ""
    atoms: list[Atom] = field(default_factory=list)

    def keyword_line(self) -> str:
        keywords = [self.method.strip(), self.basis.strip()]
        extra = " ".join(self.extra_keywords.split())
        if extra:
            keywords.append(extra)
        return "! " + " ".join(keywords)

    def validate(self) -> None:
        if not self.method.strip():
            raise InputError("The method field is empty.")
        if not self.basis.strip():
            raise InputError("The basis field is empty.")
        check_method_and_basis(self.method, self.basis)
        if not self.atoms:
            raise InputError("There is no geometry loaded, so there is nothing to run.")
        if self.multiplicity < 1:
            raise InputError("The multiplicity must be 1 or more.")
        # Electrons = sum(Z) - charge; multiplicity and electron count must
        # have the same parity or the job is physically impossible.
        from .geometry import ATOMIC_NUMBER

        electrons = sum(ATOMIC_NUMBER[atom.symbol] for atom in self.atoms) - self.charge
        if electrons <= 0:
            raise InputError(
                f"A charge of {self.charge} leaves {electrons} electrons, "
                "so the job cannot run."
            )
        unpaired = self.multiplicity - 1
        if (electrons - unpaired) % 2 != 0:
            raise InputError(
                f"{electrons} electrons with a multiplicity of {self.multiplicity} "
                "is not possible: the number of unpaired electrons (multiplicity "
                "minus one) has to match the parity of the electron count."
            )

    def input_text(self, comment: str = "") -> str:
        """The ORCA input file, exactly as it will be written."""
        self.validate()
        lines = [self.keyword_line(), ""]
        if comment:
            for part in comment.splitlines():
                lines.append("# " + part.strip())
            lines.append("")
        lines.append(f"* xyz {self.charge} {self.multiplicity}")
        lines.extend(atom.as_xyz_line() for atom in self.atoms)
        lines.append("*")
        text = "\n".join(lines) + "\n"
        require_ascii(text)
        return text


def safe_stem(name: str) -> str:
    """A file stem ORCA and the shell will not trip over."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return stem or "job"
