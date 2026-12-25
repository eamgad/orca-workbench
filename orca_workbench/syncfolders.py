"""Folders a job should not be run in, and why.

ORCA writes its input, its .gbw and its scratch files into the run folder and
reads them back within the same run. A folder a sync client is watching -
OneDrive, Dropbox, Google Drive, iCloud, Box, pCloud, MEGA - is a folder where
those files can be moved, locked or replaced while ORCA is using them, and ORCA
answers that by aborting in Startup, before it reads the molecule. It looks like
a broken input and it is a folder.

The check is a name check plus, on Windows, the file attribute Windows sets on a
file whose contents live in the cloud until something asks for them. No Qt here,
so it can be tested without a window.
"""
from __future__ import annotations

import os
import sys

# A component of the path, compared case-insensitively.
SYNC_FOLDERS = (
    ("onedrive", "OneDrive"),
    ("dropbox", "Dropbox"),
    ("google drive", "Google Drive"),
    ("googledrive", "Google Drive"),
    ("icloud drive", "iCloud Drive"),
    ("iclouddrive", "iCloud Drive"),
    ("box sync", "Box"),
    ("pcloud", "pCloud"),
    ("megasync", "MEGA"),
)

# The environment variables the clients set to their own root.
SYNC_ROOTS = (
    ("OneDrive", "OneDrive"),
    ("OneDriveConsumer", "OneDrive"),
    ("OneDriveCommercial", "OneDrive"),
    ("Dropbox", "Dropbox"),
)

# Windows marks a file whose contents are in the cloud with these.
FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000


def _cloud_placeholder(path: str) -> bool:
    """True when Windows says this folder's files are in the cloud."""
    if sys.platform != "win32":
        return False
    try:
        attributes = os.stat(path).st_file_attributes
    except (OSError, AttributeError):
        return False
    return bool(attributes & (FILE_ATTRIBUTE_OFFLINE
                              | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS))


def synced_reason(path: str) -> str:
    """The sync client watching this folder, or "" when none is.

    The name of the client, not a sentence: the window composes the sentence,
    because only the window knows which folder the job is about to use.
    """
    if not path:
        return ""
    text = str(path)
    for root, name in SYNC_ROOTS:
        base = os.environ.get(root, "")
        if base and os.path.abspath(text).lower().startswith(
                os.path.abspath(base).lower()):
            return name
    parts = [part.strip().lower() for part in
             text.replace("\\", "/").split("/") if part.strip()]
    for part in parts:
        for token, name in SYNC_FOLDERS:
            if token in part:
                return name
    if _cloud_placeholder(text):
        return "a folder whose files are stored in the cloud"
    return ""


def folder_warning(path: str, last_good: str = "") -> str:
    """One sentence about this folder, or "" when there is nothing to say."""
    client = synced_reason(path)
    if not client:
        return ""
    where = path or "the run folder"
    text = (
        f"{where} is inside {client}, which moves and locks the files a job is "
        f"writing. ORCA answers that by aborting in Startup, before it reads "
        f"the molecule. A plain local folder works."
    )
    if last_good and os.path.abspath(last_good) != os.path.abspath(path):
        text += f" The last folder a job ran in was {last_good}."
    return text


def spaced_parts(path: str) -> list[str]:
    """The parts of this path that contain a space, outermost first."""
    if not path:
        return []
    parts = os.path.abspath(path).split(os.sep)
    return [part for part in parts if " " in part]


def without_spaces(path: str) -> str:
    """The same path with every space in a name turned into a hyphen."""
    parts = os.path.abspath(path).split(os.sep)
    return os.sep.join("-".join(part.split(" ")) if " " in part else part
                       for part in parts)


def space_warning(path: str) -> str:
    """One sentence about a space in the run folder's path, or "" when none.

    His machine settled this: the same benzene ran to TERMINATED NORMALLY in
    "OW-Tutorial-1" and died in the launcher in "OW Tutorial-1", five runs out
    of five. The window hands ORCA one intact argument, so the space reaches
    ORCA as its own working directory, and ORCA's launcher rebuilds a command
    line from there without quoting it. ORCA's manual says nothing about it.
    """
    spaced = spaced_parts(path)
    if not spaced:
        return ""
    where = path or "the run folder"
    return (
        f"{where} has a space in its name. ORCA's launcher stops before it reads "
        "the molecule when the folder it runs in has a space in its name, so the "
        "run fails in Startup with a message about the launcher rather than the "
        f"chemistry. Renaming it to {without_spaces(where)} is the way out. The "
        "job can still be run as it is."
    )
