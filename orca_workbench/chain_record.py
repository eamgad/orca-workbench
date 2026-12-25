"""The record a finished ESD chain writes, read back.

``<job>_esd_chain.txt`` is the one file that names everything a chain produced:
the spectrum it ended with, the level, every step with its input, output and
Hessian, and the results as ORCA printed them. Opening that file has to give
the same window a finished chain leaves behind, so the record is parsed here
and the window builds the whole-chain view from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import re


HEADER = "ESD chain"

_STEP = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$")
_MOLECULE = re.compile(r"^(.*\S)\s+\((\d+)\s+atoms?\)$")
_ROOTS = re.compile(r"NRoots\s+(\d+)\s*,\s*state\s+(\d+)")
_RESULT = re.compile(r"^\s{2}(.+?)\s{2,}(\S.*?)\s*$")
_NOT_REPORTED = "not reported"


@dataclass
class ChainStep:
    """One run of the chain, as the record names its three files."""

    number: int
    label: str
    input_name: str = ""
    output_name: str = ""
    hessian_name: str = ""


@dataclass
class ChainRecord:
    """Everything the record says, in the order it says it."""

    spectrum: str = ""
    molecule: str = ""
    atoms: int | None = None
    level: str = ""
    roots: int | None = None
    excited_root: int | None = None
    steps: list[ChainStep] = field(default_factory=list)
    hessians: list[tuple[str, str]] = field(default_factory=list)
    rows: list[tuple[str, str | None]] = field(default_factory=list)
    written: str = ""

    def paths(self, folder: str) -> list[str]:
        """Every file the record names, made absolute against its folder."""
        names: list[str] = []
        for step in self.steps:
            for name in (step.input_name, step.output_name, step.hessian_name):
                if name:
                    names.append(os.path.join(folder, name))
        for _label, name in self.hessians:
            if name:
                names.append(os.path.join(folder, name))
        return names


_ENERGY = re.compile(r"E\s*=\s*(-?\d+\.\d+)\s*Eh")


def energy_for(record: ChainRecord, label: str) -> float | None:
    """The energy the record states for one step, from its Results section.

    A step whose output file is gone still has its number: the record wrote
    "E = -231.93071947 Eh" down for it, so the profile across the chain is
    drawn from the record rather than lost with the file.
    """
    wanted = (label or "").replace(" (missing)", "").strip()
    for title, value in record.rows:
        if value is None:
            continue
        if title.strip() == wanted:
            match = _ENERGY.search(value)
            if match:
                return float(match.group(1))
    return None


def is_chain_record(text: str) -> bool:
    """True when this text is a chain record and not an ORCA output."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return len(lines) >= 2 and lines[0] == HEADER and set(lines[1]) == {"="}


def parse_chain_record(text: str) -> ChainRecord:
    """Read the record the chain writes, keeping its order and its wording."""
    record = ChainRecord()
    section = ""
    current: ChainStep | None = None
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == HEADER or set(stripped) == {"="}:
            continue
        if stripped.startswith("Written "):
            record.written = stripped
            break
        if stripped == "Steps, in order":
            section = "steps"
            continue
        if stripped == "Hessians used by the spectrum":
            section = "hessians"
            continue
        if stripped == "Results, as ORCA printed them":
            section = "results"
            continue
        if section == "steps":
            match = _STEP.match(line)
            if match:
                current = ChainStep(int(match.group(1)), match.group(2))
                record.steps.append(current)
                continue
            if current is not None:
                head, _, rest = stripped.partition(" ")
                if head in ("input", "output", "Hessian"):
                    name = rest.strip()
                    if head == "input":
                        current.input_name = name
                    elif head == "output":
                        current.output_name = name
                    else:
                        current.hessian_name = name
            continue
        if section == "hessians":
            label, _, name = stripped.rpartition(" ")
            if name:
                record.hessians.append((label.strip(), name))
            continue
        if section == "results":
            match = _RESULT.match(line)
            if match:
                title, value = match.group(1).strip(), match.group(2).strip()
                record.rows.append(
                    (title, None if value == _NOT_REPORTED else value)
                )
            continue
        # The block at the top: one label and its value per line.
        label, _, value = stripped.partition(" ")
        value = value.strip()
        if label == "Spectrum":
            record.spectrum = value
        elif label == "Molecule":
            match = _MOLECULE.match(value)
            if match:
                record.molecule = match.group(1)
                record.atoms = int(match.group(2))
            else:
                record.molecule = value
        elif label == "Level":
            record.level = value
        elif label == "Excited":
            match = _ROOTS.search(value)
            if match:
                record.roots = int(match.group(1))
                record.excited_root = int(match.group(2))
    return record
