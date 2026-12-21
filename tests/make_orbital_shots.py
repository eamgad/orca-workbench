"""Screenshots of the HOMO/LUMO window and its two refusal states.

Run from the project folder:  python tests/make_orbital_shots.py /downloads

There is no Avogadro and no ORCA on the machine that takes these, so the two
panels are filled with a plainly-labelled stand-in picture. The layout, the
labels, the isovalue and the sentences are the real ones.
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

from PySide6.QtCore import QObject, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from orca_workbench import analysis, orbitals  # noqa: E402
from orca_workbench import parser as orca_parser  # noqa: E402
from orca_workbench.analysis_view import AnalysisDialog  # noqa: E402
from orca_workbench.orbital_window import OrbitalWindow  # noqa: E402

HOMO = orbitals.Orbital("HOMO", 4, -0.288390, -7.8475)
LUMO = orbitals.Orbital("LUMO", 5, 0.049987, 1.3602)


def stand_in(path: str) -> str:
    image = QImage(520, 440, QImage.Format.Format_ARGB32)
    image.fill(QColor("#f4f4f4"))
    painter = QPainter(image)
    font = QFont()
    font.setPointSize(11)
    painter.setFont(font)
    painter.setPen(QColor("#555555"))
    painter.drawText(
        image.rect(), Qt.AlignmentFlag.AlignCenter,
        "Stand-in for the Avogadro view\n\nno Avogadro and no ORCA\non the machine "
        "that took this screenshot",
    )
    painter.end()
    image.save(path)
    return path


class FakeBridge(QObject):
    cube_rendered = Signal(str, str)
    problem = Signal(str)

    def __init__(self, image: str) -> None:
        super().__init__()
        self.image = image

    def is_connected(self) -> bool:
        return True

    def render_cube(self, cube_path: str, isovalue: float, width: int = 0,
                    height: int = 0) -> None:
        self.cube_rendered.emit(cube_path, self.image)


def main(out_dir: str) -> None:
    app = QApplication.instance() or QApplication([])
    folder = tempfile.mkdtemp()
    out = os.path.join(folder, "water_optfreq.out")
    open(out, "w").close()
    open(os.path.join(folder, "water_optfreq.gbw"), "w").close()
    open(os.path.join(folder, "orca_plot.exe"), "w").close()
    cubes = []
    for index in (4, 5):
        path = os.path.join(folder, f"water_optfreq.mo{index}a.cube")
        open(path, "w").close()
        cubes.append(path)

    image = stand_in(os.path.join(folder, "stand-in.png"))

    with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
              errors="replace") as handle:
        water_text = handle.read()
    atoms = orca_parser.parse_cartesian_coordinates(water_text) or []
    window = OrbitalWindow(
        HOMO, LUMO, out, os.path.join(folder, "orca.exe"),
        bridge=FakeBridge(image),
        plotter=lambda: [(HOMO, cubes[0]), (LUMO, cubes[1])],
        atoms=atoms, output_text=water_text,
    )
    window.resize(860, 700)
    window.show()
    window.draw()
    window.wait_for_plots()
    app.processEvents()
    window.grab().save(os.path.join(out_dir, "screenshot_orbitals_window.png"))

    # No .gbw beside the output.
    bare = os.path.join(tempfile.mkdtemp(), "water.out")
    open(bare, "w").close()
    missing = OrbitalWindow(HOMO, LUMO, bare, os.path.join(folder, "orca.exe"))
    missing.resize(760, 420)
    missing.show()
    missing.draw()
    app.processEvents()
    missing.grab().save(os.path.join(out_dir, "screenshot_orbitals_no_gbw.png"))

    # A .gbw, but no orca_plot beside orca: a folder with orca.exe only.
    lonely_folder = tempfile.mkdtemp()
    lonely = os.path.join(lonely_folder, "water.out")
    open(lonely, "w").close()
    open(os.path.join(lonely_folder, "water.gbw"), "w").close()
    open(os.path.join(lonely_folder, "orca.exe"), "w").close()
    no_plot = OrbitalWindow(HOMO, LUMO, lonely,
                            os.path.join(lonely_folder, "orca.exe"))
    no_plot.resize(760, 420)
    no_plot.show()
    no_plot.draw()
    app.processEvents()
    no_plot.grab().save(os.path.join(out_dir, "screenshot_orbitals_no_orca_plot.png"))

    # The MO Energy view with the button that opens it.
    with open(os.path.join(HERE, "fixtures", "water_optfreq.out"), encoding="utf-8",
              errors="replace") as handle:
        text = handle.read()
    dialog = AnalysisDialog(analysis.mo_energy(text), None, output_path=out,
                            orca_path=os.path.join(folder, "orca.exe"))
    dialog.resize(820, 520)
    dialog.show()
    app.processEvents()
    dialog.grab().save(os.path.join(out_dir, "screenshot_orbitals_mo_view.png"))

    for name in ("screenshot_orbitals_window.png", "screenshot_orbitals_no_gbw.png",
                 "screenshot_orbitals_no_orca_plot.png",
                 "screenshot_orbitals_mo_view.png"):
        path = os.path.join(out_dir, name)
        print(name, QImage(path).size().toTuple())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
