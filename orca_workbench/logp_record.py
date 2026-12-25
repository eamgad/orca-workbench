"""The record a finished octanol/water logP pair writes, read back.

``<job>_logp.txt`` names both solvent outputs and holds the two Gibbs energies
with the arithmetic that turns them into logP, so opening it can rebuild the
pair view the run left behind even when one of the outputs is gone.
"""

from __future__ import annotations

from dataclasses import dataclass
import re


HEADER = "Octanol/water partition coefficient (logP)"

_RE_MOLECULE = re.compile(r"^Molecule\s+(.*?)(?:\s+\((\d+)\s+atoms?\))?\s*$")
_RE_LEVEL = re.compile(r"^Level\s+(.*\S)\s*$")
_RE_GIBBS = re.compile(r"^\s+(1-octanol|water)\s+(-?\d+\.\d+)\s+Eh\s+\((.*?)\)\s*$")
_RE_INPUT = re.compile(r"^\s{2}(\S.*\.inp)\s*$")


@dataclass
class LogpRecord:
    molecule: str = ""
    atoms: int | None = None
    level: str = ""
    method: str = ""
    basis: str = ""
    g_octanol: float | None = None
    g_water: float | None = None
    octanol_out: str = ""
    water_out: str = ""
    inputs: list[str] = None

    def __post_init__(self) -> None:
        if self.inputs is None:
            self.inputs = []


def is_logp_record(text: str) -> bool:
    """True when this text is the logP record and not an ORCA output."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return len(lines) >= 2 and lines[0] == HEADER and set(lines[1]) == {"="}


def parse_logp_record(text: str) -> LogpRecord:
    """Read the pair's record: the two energies, their files and the level."""
    record = LogpRecord()
    section = ""
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("Gibbs energies"):
            section = "gibbs"
            continue
        if stripped.startswith("Transfer free energy"):
            section = "transfer"
            continue
        if stripped.startswith("Inputs"):
            section = "inputs"
            continue
        if stripped.startswith("Written "):
            break
        if section == "gibbs":
            match = _RE_GIBBS.match(line)
            if match:
                name, value, source = match.groups()
                if name == "1-octanol":
                    record.g_octanol = float(value)
                    record.octanol_out = source.strip()
                else:
                    record.g_water = float(value)
                    record.water_out = source.strip()
            continue
        if section == "inputs":
            match = _RE_INPUT.match(line)
            if match:
                record.inputs.append(match.group(1))
            continue
        if section:
            continue
        molecule = _RE_MOLECULE.match(stripped)
        if molecule:
            record.molecule = molecule.group(1).strip()
            if molecule.group(2):
                record.atoms = int(molecule.group(2))
            continue
        level = _RE_LEVEL.match(stripped)
        if level:
            record.level = level.group(1).strip()
            parts = record.level.split()
            if parts:
                record.method = parts[0]
            if len(parts) > 1:
                record.basis = parts[1]
    return record
