"""Reading an ORCA input file back into the form.

An input file holds a simple line (`! B3LYP def2-SVP Opt`), optional %blocks,
comment lines, and a coordinate block (`* xyz 0 1 ... *`). Opening one here
does two things: it fills the form where the mapping is unambiguous, and it
reports, in plain words, everything it recognised and everything it could not
map. Nothing is dropped quietly.

The file itself is never rewritten by this module. The window keeps the bytes
it read, and when the form has not been touched since the file was opened the
window writes those bytes out again unchanged. A change in the form switches
the window to regenerating the input, and then the list of what will not
survive is shown first. Text typed straight into the input pane is neither
kept as bytes nor regenerated: it is the file, and the window writes it out
as it stands.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import lists
from .geometry import ATOMIC_NUMBER, Atom, GeometryError, parse_geometry
from .orca_input import first_non_ascii

INLINE = "xyz"
_EXTERNAL = {
    "xyzfile": "an external .xyz file",
    "gzmtfile": "an external Gaussian Z-matrix file",
    "ctfile": "an external .mol or .sdf file",
    "pdbfile": "an external .pdb file",
}
_INTERNAL = {"int": "internal coordinates (a Z-matrix)", "internal": "internal coordinates",
             "gzmt": "a Gaussian Z-matrix"}


@dataclass(frozen=True)
class CoordBlock:
    kind: str
    charge: int | None
    multiplicity: int | None
    atoms: tuple[Atom, ...] = ()
    filename: str = ""

    @property
    def inline(self) -> bool:
        return self.kind == INLINE and bool(self.atoms)

    def describe(self) -> str:
        if self.inline:
            return (f"* {self.kind} {self.charge} {self.multiplicity}, "
                    f"{len(self.atoms)} atoms")
        if self.kind in _EXTERNAL:
            return f"* {self.kind} ... {self.filename}".strip()
        if self.kind in _INTERNAL:
            return f"* {self.kind}"
        return "no coordinate block"


@dataclass(frozen=True)
class OrcaInput:
    raw: bytes
    text: str
    keywords: tuple[str, ...] = ()
    blocks: tuple[tuple[str, str], ...] = ()
    coord: CoordBlock = field(default_factory=lambda: CoordBlock("", None, None))
    comments: tuple[str, ...] = ()
    unterminated: tuple[str, ...] = ()


@dataclass(frozen=True)
class Mapping:
    """What the form took from the file, and what it could not."""

    job_key: str | None = None
    method: str = ""
    basis: str = ""
    extra: str = ""
    charge: int | None = None
    multiplicity: int | None = None
    recognised: tuple[str, ...] = ()
    not_mapped: tuple[str, ...] = ()


def _clean(token: str) -> str:
    return token.strip().strip(",")


def parse_input(text: str, raw: bytes = b"") -> OrcaInput:
    """Read an ORCA input file: keywords, %blocks, comments and coordinates."""
    if not text or not text.strip():
        raise GeometryError("There is no ORCA input text to read.")

    lines = text.splitlines()
    keywords: list[str] = []
    blocks: list[tuple[str, str]] = []
    unterminated: list[str] = []
    comments: list[str] = []
    coord = CoordBlock("", None, None)

    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            index += 1
            continue
        if stripped.startswith("!"):
            keywords.extend(
                _clean(token) for token in stripped.lstrip("!").split() if _clean(token)
            )
            index += 1
            continue
        if stripped.startswith("#"):
            comments.append(stripped.lstrip("#").strip())
            index += 1
            continue
        if stripped.startswith("%"):
            name = stripped[1:].split()[0] if stripped[1:].split() else ""
            body: list[str] = [stripped]
            index += 1
            words = stripped.split()
            # "%pal nprocs 8 end" closes on its own line, and a block that was
            # never closed must not swallow the rest of the file.
            closed = bool(words) and words[-1].lower() == "end"
            while not closed and index < len(lines):
                inner = lines[index].strip()
                if inner.startswith(("%", "*", "!")):
                    unterminated.append(name)
                    break
                body.append(lines[index])
                index += 1
                if inner.lower() == "end":
                    closed = True
            blocks.append((name, "\n".join(body)))
            continue
        if stripped.startswith("*"):
            header = stripped.lstrip("*").split()
            kind = header[0].lower() if header else ""
            charge = multiplicity = None
            filename = ""
            if len(header) >= 2:
                try:
                    charge = int(header[1])
                except ValueError:
                    charge = None
            if len(header) >= 3:
                try:
                    multiplicity = int(header[2])
                except ValueError:
                    multiplicity = None
            if len(header) >= 4:
                filename = " ".join(header[3:])
            body_lines: list[str] = []
            index += 1
            while index < len(lines):
                inner = lines[index]
                if inner.strip().startswith("*") or inner.strip() == "*":
                    index += 1
                    break
                body_lines.append(inner)
                index += 1
            atoms: tuple[Atom, ...] = ()
            if kind == INLINE and body_lines:
                try:
                    atoms = tuple(parse_geometry("\n".join(body_lines)))
                except GeometryError as error:
                    raise GeometryError(
                        "The coordinate block could not be read: " + str(error)
                    ) from None
            coord = CoordBlock(kind, charge, multiplicity, atoms, filename)
            continue
        index += 1

    if not keywords and not blocks and not coord.kind:
        raise GeometryError(
            "That does not look like an ORCA input: it has no ! line, no %block "
            "and no coordinate block."
        )
    return OrcaInput(raw or text.encode("utf-8"), text, tuple(keywords),
                     tuple(blocks), coord, tuple(comments), tuple(unterminated))


def read_input_file(path: str) -> OrcaInput:
    with open(path, "rb") as handle:
        raw = handle.read()
    return parse_input(raw.decode("utf-8", errors="replace"), raw)


def _method_names() -> dict[str, str]:
    names: dict[str, str] = {}
    for _label, entries in lists.method_groups_with_d4():
        for entry in entries:
            names.setdefault(entry.upper(), entry)
    return names


def _basis_names() -> dict[str, str]:
    names: dict[str, str] = {}
    for _label, entries in lists.basis_groups():
        for entry in entries:
            names.setdefault(entry.upper(), entry)
    return names


def _job_candidates(job_types, tokens: list[str]):
    """Job types whose keyword set is fully present, longest match first."""
    upper = [token.upper() for token in tokens]
    found = []
    for job in job_types:
        if not job.keywords:
            continue
        if job.status not in ("ready", "needs-input"):
            continue
        if all(keyword.upper() in upper for keyword in job.keywords):
            found.append(job)
    found.sort(key=lambda job: len(job.keywords), reverse=True)
    return found


def map_to_form(data: OrcaInput, job_types) -> Mapping:
    """Match the file's simple line onto the form, and say what did not fit."""
    tokens = list(data.keywords)
    recognised: list[str] = []
    not_mapped: list[str] = []

    candidates = _job_candidates(job_types, tokens)
    job = candidates[0] if candidates else None
    if job is not None:
        used = {keyword.upper() for keyword in job.keywords}
        tokens = [token for token in tokens if token.upper() not in used]
        recognised.append(f"job type: {job.label}")
    else:
        job_words = [token for token in tokens if token.upper() not in
                     {k.upper() for kind in job_types for k in kind.keywords}]
        if job_words:
            not_mapped.append(
                "the job on the simple line (" + " ".join(job_words) + ") is not one "
                "of the job types the form offers"
            )
        else:
            not_mapped.append(
                "the job on the simple line is not one of the job types the form "
                "offers"
            )

    methods = _method_names()
    bases = _basis_names()
    method = ""
    basis = ""
    rest: list[str] = []
    for token in tokens:
        upper = token.upper()
        if not method and upper in methods:
            method = methods[upper]
            continue
        if not basis and upper in bases:
            basis = bases[upper]
            continue
        rest.append(token)
    if method:
        recognised.append(f"method: {method}")
    if basis:
        recognised.append(f"basis: {basis}")
    if rest:
        recognised.append("other keywords kept word for word: " + " ".join(rest))

    charge = data.coord.charge
    multiplicity = data.coord.multiplicity
    if charge is not None and multiplicity is not None:
        recognised.append(
            f"charge {charge} and multiplicity {multiplicity}, from the coordinate "
            "block"
        )
    elif charge is not None:
        recognised.append(f"charge {charge}, from the coordinate block")

    if data.coord.inline:
        recognised.append(
            f"{len(data.coord.atoms)} atoms of coordinates from the coordinate block"
        )
    elif data.coord.kind:
        where = (_EXTERNAL.get(data.coord.kind) or _INTERNAL.get(data.coord.kind)
                 or f"* {data.coord.kind}")
        not_mapped.append(
            f"the coordinates come from {where} ({data.coord.describe()}), which this "
            "window does not read, so the geometry table is left as it was"
        )

    for name, body in data.blocks:
        first = body.splitlines()[0].strip()
        if name.lower() in ("pal", "maxcore"):
            # The Cores box writes its own parallel block into every input, so
            # the numbers in his file are not what a regenerated input runs
            # with. Say that plainly instead of leaving him to notice.
            not_mapped.append(
                f"the %{name} block ({first}) is not carried; the Cores box "
                "writes %pal nprocs and %maxcore for the run"
            )
            continue
        not_mapped.append(
            f"the %{name} block ({first}) is not carried into a regenerated input"
        )

    return Mapping(
        job_key=job.key if job is not None else None,
        method=method,
        basis=basis,
        extra=" ".join(rest),
        charge=charge,
        multiplicity=multiplicity,
        recognised=tuple(recognised),
        not_mapped=tuple(not_mapped),
    )


# ----------------------------------------------------------------------
# an input typed straight into the window
# ----------------------------------------------------------------------
def _simple_line_words(text: str) -> list[str]:
    """Every word on every ! line, upper-cased, the way ORCA reads them."""
    words: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("!"):
            continue
        for token in stripped.lstrip("!").split():
            word = _clean(token).upper()
            if word:
                words.append(word)
    return words


def _charge_is_impossible(coord: CoordBlock) -> str | None:
    """The electron count a hand-written coordinate block would give ORCA."""
    if not coord.inline or coord.charge is None or coord.multiplicity is None:
        return None
    try:
        electrons = sum(ATOMIC_NUMBER[atom.symbol] for atom in coord.atoms) - coord.charge
    except KeyError:
        return None
    if electrons <= 0:
        return (f"The coordinate block states charge {coord.charge}, which leaves "
                f"{electrons} electrons, so the job cannot run.")
    if (electrons - (coord.multiplicity - 1)) % 2 != 0:
        return (f"The coordinate block states {electrons} electrons with a "
                f"multiplicity of {coord.multiplicity}, which is not possible: the "
                "number of unpaired electrons (multiplicity minus one) has to match "
                "the parity of the electron count.")
    return None


def refusal_for_input_text(text: str) -> str | None:
    """Why an input typed into the window cannot run, in plain words, or None.

    The pane is the person's own file once he edits it, so nothing here is
    judged from the form beside it: these are the things ORCA itself would
    refuse, read out of the text. What the window merely would not have written
    is left alone, because he is allowed to write it.
    """
    if not text.strip():
        return ("The input pane is empty, so there is nothing to run. Type the "
                "input, or rebuild it from the form.")
    found = first_non_ascii(text)
    if found is not None:
        number, character = found
        return (f"The input holds a non-ASCII character on line {number}: "
                f"{character!r} (U+{ord(character):04X}). ORCA rejects any input "
                "with one, so nothing was written.")
    try:
        data = parse_input(text)
    except GeometryError as error:
        return f"That is not an ORCA input yet: {error}"

    if not data.coord.kind:
        return ("There is no coordinate block in the input, so ORCA would have no "
                "geometry to work on. A block starts with a line such as "
                "\"* xyz 0 1\", holds the atoms, and ends with a line holding \"*\".")

    impossible = _charge_is_impossible(data.coord)
    if impossible is not None:
        return impossible

    words = _simple_line_words(text)
    analytic = "FREQ" in words
    rijc = any(word.startswith("RIJCOSX") for word in words)
    if analytic and rijc:
        freq_body = " ".join(
            body for name, body in data.blocks if name.lower() == "freq"
        ).lower()
        if "hess2elflags" not in freq_body:
            return ("This input asks for an analytic Hessian (Freq) with RIJCOSX, "
                    "and ORCA needs a \"%freq Hess2ElFlags 1,2,2,1\" line with it. "
                    "Add that block, or write NumFreq instead of Freq.")
    return None
