"""A molecule by name, from PubChem.

PubChem's PUG REST service answers
    https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/<name>/SDF?record_type=3d
with a molfile (an SD file, more than one record for some entries) that holds
3D coordinates, or with a 404 whose body says which kind of nothing it is:
the name is unknown, or the name resolves to a record that has no 3D conformer.

Its usage policy asks for no more than five requests a second and offers no API
key, which one lookup per button press is far inside. PubChem's own download
page says it is "a free to use database" and that content comes from many
contributors with their own licences, so the window names PubChem and the CID
on whatever it loads.

No Qt in this module, so it can be tested on its own.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .molfiles import MolRecord, parse_molfile

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
SDF_URL = BASE + "/compound/name/{name}/SDF?record_type=3d"
LOOKUP_URL = BASE + "/compound/name/{name}/cids/JSON"

UNKNOWN_NAME = "unknown-name"
NO_3D = "no-3d"
BUSY = "busy"
UNREACHABLE = "unreachable"
UNREADABLE = "unreadable"

MESSAGES = {
    UNKNOWN_NAME: (
        "PubChem does not know the name \"{name}\". Check the spelling, or try a "
        "systematic name or a common synonym."
    ),
    NO_3D: (
        "PubChem knows \"{name}\" but holds no 3D structure for it, only a 2D "
        "record. A drawing is not a geometry: try a different name, or build the "
        "molecule from a 3D file."
    ),
    BUSY: (
        "PubChem is busy and answered {status}. Nothing was loaded; try again in a "
        "moment."
    ),
    UNREACHABLE: (
        "PubChem could not be reached: {detail}. Check the internet connection, "
        "then try again."
    ),
    UNREADABLE: (
        "PubChem answered, but what came back could not be read as a molfile: "
        "{detail}"
    ),
}


class PubchemError(Exception):
    """A lookup that did not produce a structure, with a plain reason."""

    def __init__(self, kind: str, **fields) -> None:
        self.kind = kind
        self.fields = fields
        self.message = MESSAGES.get(kind, "{detail}").format(**fields)
        super().__init__(self.message)


@dataclass(frozen=True)
class Lookup:
    """What PubChem gave back: the CID, where it came from, and the records."""

    name: str
    cid: str
    url: str
    records: tuple[MolRecord, ...]

    @property
    def source_line(self) -> str:
        return f"PubChem, CID {self.cid} (pubchem.ncbi.nlm.nih.gov)"


def _request(url: str, timeout: float) -> tuple[int, str]:
    request = urllib.request.Request(
        url, headers={"User-Agent": "ORCA-Workbench (molecule by name)"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.getcode(), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        body = ""
        try:
            body = error.read().decode("utf-8", "replace")
        except Exception:
            pass
        return error.code, body
    except urllib.error.URLError as error:
        raise PubchemError(UNREACHABLE, detail=str(error.reason)) from None
    except (TimeoutError, OSError) as error:
        raise PubchemError(UNREACHABLE, detail=str(error)) from None


def _first_cid(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and stripped.isdigit():
            return stripped
    return ""


def fetch_by_name(name: str, timeout: float = 20.0) -> Lookup:
    """A 3D structure for a chemical name, or a PubchemError saying why not."""
    cleaned = name.strip()
    if not cleaned:
        raise PubchemError(UNKNOWN_NAME, name="")
    quoted = urllib.parse.quote(cleaned, safe="")
    url = SDF_URL.format(name=quoted)
    status, body = _request(url, timeout)

    if status == 200 and body.strip():
        cid = _first_cid(body)
        try:
            records = tuple(parse_molfile(body))
        except Exception as error:
            raise PubchemError(UNREADABLE, detail=str(error)) from None
        if not records:
            raise PubchemError(UNREADABLE, detail="the file held no molecule")
        return Lookup(cleaned, cid, url, records)

    if status == 404:
        if "No CID found" in body:
            raise PubchemError(UNKNOWN_NAME, name=cleaned)
        if "No records found" in body:
            raise PubchemError(NO_3D, name=cleaned)
        raise PubchemError(UNKNOWN_NAME, name=cleaned)
    if status in (429, 500, 502, 503, 504):
        raise PubchemError(BUSY, status=status)
    raise PubchemError(UNREACHABLE, detail=f"PubChem answered {status}")


def cid_for_name(name: str, timeout: float = 20.0) -> str:
    """The CID a name resolves to, or '' when PubChem does not know it."""
    quoted = urllib.parse.quote(name.strip(), safe="")
    status, body = _request(LOOKUP_URL.format(name=quoted), timeout)
    if status != 200:
        return ""
    try:
        data = json.loads(body)
        return str(data["IdentifierList"]["CID"][0])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""
