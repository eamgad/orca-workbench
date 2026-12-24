"""Screenshot of the About page, which is now a page in the program.

    QT_QPA_PLATFORM=offscreen python3 tests/make_about_shot.py [out folder]
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import make_screenshots as shots  # noqa: E402
from orca_workbench.app import build_app  # noqa: E402


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    folder = os.path.join(os.path.expanduser("~"), "orca-work")
    os.makedirs(folder, exist_ok=True)
    app = build_app([])

    window = shots.make_window(app, folder, "about", orca_path=shots.STUB_ORCA)
    dialog = window.about_dialog()
    dialog.resize(660, 560)
    dialog.show()
    shots.pump(app, 0.5)
    path = os.path.join(out_dir, "screenshot_about.png")
    pixmap = dialog.grab()
    pixmap.save(path, "PNG")
    print(f"wrote {path} ({pixmap.width()}x{pixmap.height()})")
    print(dialog.text())
    dialog.close()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
