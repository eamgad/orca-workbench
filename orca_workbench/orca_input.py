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
        return "\n".join(lines) + "\n"


def safe_stem(name: str) -> str:
    """A file stem ORCA and the shell will not trip over."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return stem or "job"
