"""Screenshots of the 3D structure view.

Run from the project folder:  python tests/make_structure_shots.py /downloads

The molecule is caffeine, read from the .sdf in tests/data, so the picture is of
a real molecule with its real bonds rather than of a stand-in. Nothing external
is used: this is the window's own renderer.
"""
from __future__ import annotations

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench.main_window import MainWindow  # noqa: E402
from orca_workbench.settings import Settings  # noqa: E402

CAFFEINE_SDF = os.path.join(HERE, "data", "caffeine.sdf")
SIZE = (1400, 900)


def pump(app, seconds: float = 0.4) -> None:
    import time

    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def main(out_dir: str) -> None:
    app = QApplication.instance() or QApplication([])
    folder = tempfile.mkdtemp()
    settings = Settings(QSettings(os.path.join(folder, "settings.ini"),
                                  QSettings.IniFormat))
    window = MainWindow(settings)
    window.resize(*SIZE)
    window.show()
    app.processEvents()
    if not window.load_mol_file(CAFFEINE_SDF):
        raise SystemExit("the caffeine .sdf could not be read")
    window.view_tabs.setCurrentIndex(0)
    window.structure.canvas.camera.yaw = 0.85
    window.structure.canvas.camera.pitch = 0.38
    window.structure.canvas.camera.zoom = 1.30
    pump(app, 0.6)
    window.grab().save(os.path.join(out_dir, "screenshot_structure_3d.png"))

    # The window of its own, turned and zoomed the way a drag and the wheel
    # leave it, on the default background.
    big = window.structure.open_window()
    big.resize(950, 760)
    big.show()
    app.processEvents()
    big.canvas.camera.yaw = 2.35
    big.canvas.camera.pitch = -0.45
    big.canvas.camera.zoom = 1.0
    pump(app, 0.6)
    big.grab().save(os.path.join(out_dir, "screenshot_structure_3d_window.png"))

    # The same window on a light background, to show the colour is his to set.
    window.structure.set_background(QColor("#f4f6f8"))
    pump(app, 0.5)
    big.grab().save(os.path.join(out_dir, "screenshot_structure_3d_light.png"))
    big.close()
    window.close()
    app.processEvents()


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else ROOT
    main(target)
    print("written to", target)
