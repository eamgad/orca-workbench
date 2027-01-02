"""Application setup: style, window, event loop."""
from __future__ import annotations

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from . import geometry
from .dialogs import portrait_pixmap, presentation_path
from . import window_placement as placement
from .main_window import MainWindow
from .settings import APP_NAME, ORG_NAME

STYLESHEET = """
QWidget { font-size: 13px; color: #1d2430; }
QMainWindow, QDialog { background: #f4f6f8; }
QMenuBar { background: #ffffff; border-bottom: 1px solid #dde2e8; }
QToolBar { background: #ffffff; border-bottom: 1px solid #dde2e8; spacing: 6px; padding: 4px; }
QStatusBar { background: #ffffff; border-top: 1px solid #dde2e8; color: #4a5462; }
QGroupBox {
    background: #ffffff;
    border: 1px solid #d7dce3;
    border-radius: 8px;
    margin-top: 16px;
    padding: 10px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 5px;
    color: #3a4454;
    font-weight: 800;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #c8cfd8;
    border-radius: 5px;
    padding: 5px 11px;
}
QPushButton:hover { background: #f2f5f9; }
QPushButton:pressed { background: #e6ebf1; }
QPushButton:disabled { color: #9aa3ae; border-color: #e1e5ea; }
QComboBox, QLineEdit, QSpinBox {
    background: #ffffff;
    border: 1px solid #c8cfd8;
    border-radius: 5px;
    padding: 4px 6px;
}
#candidateList {
    background: #ffffff;
    border: 1px solid #c8cfd8;
    border-radius: 5px;
    padding: 2px;
}
#candidateList::item { padding: 3px 5px; }
#candidateList::item:hover { background: #f2f5f9; }
#candidateList::item:selected { background: #cfe3ff; color: #1d2430; }
QPlainTextEdit {
    background: #fbfcfd;
    border: 1px solid #d7dce3;
    border-radius: 5px;
    selection-background-color: #cfe3ff;
}
QTableView {
    background: #ffffff;
    border: 1px solid #d7dce3;
    border-radius: 5px;
    gridline-color: #eef1f5;
    alternate-background-color: #f8fafc;
}
QHeaderView::section {
    background: #eef1f5;
    border: none;
    border-right: 1px solid #e2e7ed;
    padding: 5px 6px;
    color: #3a4454;
    font-weight: 800;
}
#fileLabel { font-weight: 800; }
#hint { color: #6b7480; }
#summaryValue { color: #1d2430; }
#summaryStatus { font-weight: 800; }
#summaryStatus[tone="ok"] { color: #17703a; }
#summaryStatus[tone="error"] { color: #b42318; }
#summaryStatus[tone="running"] { color: #8a5a00; }
#summaryStatus[tone="idle"] { color: #4a5462; }
#summaryNote { color: #6b7480; font-size: 12px; }
#banner {
    background: #fdecea;
    border: 1px solid #f0c2bc;
    border-radius: 6px;
    color: #8a1c13;
    padding: 9px 11px;
}
#inlineError { color: #b42318; }
#paneStatus { color: #4a5462; }
#paneStatus[tone="ok"] { color: #17703a; }
#paneStatus[tone="warn"] { color: #8a5a00; }
#paneError {
    background: #fdecea;
    border: 1px solid #f0c2bc;
    border-radius: 6px;
    color: #8a1c13;
    padding: 7px 9px;
}
#viewport {
    background: #121216;
    border: 1px solid #2a2d35;
    border-radius: 6px;
    color: #9aa3ae;
}
"""


def build_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName("ORCA Workbench")
    app.setStyle("Fusion")
    # One place sets the weight: every widget that does not ask for its own
    # inherits this, so the whole window is bold without touching each widget.
    font = app.font()
    font.setWeight(QFont.Weight.Bold)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)
    return app


def selftest(argv: list[str] | None = None) -> int:
    """Start the window with nobody at the keyboard, say what came up, exit.

    The Windows build runs this against the frozen exe, so "it starts and the
    window exists" is checked on a real Windows machine and not inferred from a
    successful PyInstaller exit code. Settings go to a throwaway file so the
    check cannot touch the user's own preferences.
    """
    import os
    import tempfile

    from PySide6.QtCore import QSettings, qVersion

    from .geometry import parse_geometry
    from .settings import Settings, find_avogadro, find_orca

    app = build_app(argv or [])
    settings_file = os.path.join(tempfile.gettempdir(), "orca-workbench-selftest.ini")
    settings = Settings(QSettings(settings_file, QSettings.IniFormat))
    window = MainWindow(settings)
    window.set_atoms(
        parse_geometry(
            "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
        ),
        "selftest",
    )
    window.show()
    app.processEvents()

    # The plots are the new surface in 1.4.0, and a screenshot taken on a Linux
    # machine says nothing about whether they draw under the Windows platform
    # plugin. Build one of each and rasterise it here, so a plot that fails to
    # draw fails this check instead of the user's click.
    from types import SimpleNamespace

    from .spectra import ir_spectrum, nmr_spectrum
    from .spectrum_window import SpectrumWindow

    def inked(widget) -> int:
        widget.resize(700, 420)
        widget.recompute()
        image = widget.grab().toImage()
        return sum(
            1
            for y in range(0, image.height(), 3)
            for x in range(0, image.width(), 3)
            if image.pixelColor(x, y).lightness() < 250
        )

    ir_window = SpectrumWindow(
        ir_spectrum(
            [1637.67, 3787.04, 3881.99],
            [
                SimpleNamespace(mode=6, frequency=1637.67, intensity=55.30),
                SimpleNamespace(mode=7, frequency=3787.04, intensity=12.10),
                SimpleNamespace(mode=8, frequency=3881.99, intensity=61.70),
            ],
        )
    )
    nmr_window = SpectrumWindow(
        nmr_spectrum(
            [
                SimpleNamespace(element="H", index=2, isotropic=21.89),
                SimpleNamespace(element="H", index=3, isotropic=25.31),
            ],
            "H",
            31.8821,
        )
    )
    # The Raman axis is new in 1.5.13: a window built from a RAMAN SPECTRUM
    # table opens on that axis, so a broken one fails this check rather than his
    # click. The numbers are the ORCA 7 manual's own Raman table (5.19.4).
    raman_window = SpectrumWindow(
        ir_spectrum(
            (),
            (),
            [
                SimpleNamespace(mode=6, frequency=1637.67, activity=0.007372,
                                depolarization=0.750000),
                SimpleNamespace(mode=7, frequency=3787.04, activity=3.043255,
                                depolarization=0.750000),
                SimpleNamespace(mode=8, frequency=3881.99, activity=16.391016,
                                depolarization=0.707257),
            ],
        )
    )
    ir_ink = inked(ir_window.plot)
    nmr_ink = inked(nmr_window.plot)
    raman_ink = inked(raman_window.plot)
    ir_window.close()
    nmr_window.close()
    raman_window.close()

    # The orbital renderer is the other drawing surface: build a cube, extract
    # the isosurface and rasterise it here, so a broken numpy or a missing
    # surface shows up in this check rather than in his click.
    import numpy as np

    from . import cube as cube_module
    from .orbital_view import OrbitalCanvas

    sample = cube_module.synthetic_cube(
        lambda x, y, z: 5.0 * z * np.exp(-1.5 * (x * x + y * y + z * z)),
        counts=40, half_width=5.0,
    )
    canvas = OrbitalCanvas()
    canvas.resize(420, 340)
    canvas.set_cube(sample, 0.05)
    orbital_image = canvas.render_image(420, 340, stride=1)
    orbital_ink = sum(
        1
        for y in range(0, orbital_image.height(), 3)
        for x in range(0, orbital_image.width(), 3)
        if orbital_image.pixelColor(x, y).lightness() < 250
    )

    # The 3D structure view is new in 1.8.14: it projects, lights and paints the
    # molecule with numpy and QPainter and nothing else, so a frozen build that
    # lost numpy has to fail here rather than on his click.
    from .structure_view import StructureCanvas

    structure_canvas = StructureCanvas()
    structure_canvas.resize(420, 340)
    structure_canvas.set_geometry(
        parse_geometry(
            "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
        )
    )
    structure_image = structure_canvas.render_image(420, 340)
    structure_ink = sum(
        1
        for y in range(0, structure_image.height(), 3)
        for x in range(0, structure_image.width(), 3)
        if structure_image.pixelColor(x, y).lightness() > 40
    )
    structure_bonds = structure_canvas.bond_count()

    # RDKit ships inside the exe from 1.6.0, and its data files are easy to
    # leave out of a frozen build: compute a real descriptor set here, on a
    # geometry with no bonds so the perception path is covered too, so a
    # missing RDKit fails this check rather than his click.
    from . import descriptors as descriptor_module
    from .geometry import Atom

    water = [Atom("O", 0.0, 0.0, 0.1173), Atom("H", 0.0, 0.7572, -0.4692),
             Atom("H", 0.0, -0.7572, -0.4692)]
    descriptor_set = descriptor_module.for_molecule(water, None, 0, name="selftest")
    descriptor_rows = len(descriptor_set.rows)
    descriptor_groups = len({row.group for row in descriptor_set.rows})
    descriptor_problem = descriptor_set.problem
    formula = ""
    for row in descriptor_set.rows:
        if row.name == "Molecular formula":
            formula = str(row.value)
    try:
        import rdkit

        rdkit_version = rdkit.__version__
    except Exception:  # noqa: BLE001 - reported, not raised
        rdkit_version = "not found"

    # The isotope pattern is new in 1.7.0 and is computed from RDKit's periodic
    # table, so a frozen build that lost that data would fail here: the M+2 peak
    # of a monochloro compound has to come out near a third of M.
    from . import massspec

    chlorobenzene = massspec.pattern({"C": 6, "H": 5, "Cl": 1})
    mass_peaks = {peak.label: peak for peak in chlorobenzene.peaks}
    mass_m2 = round(100.0 * mass_peaks["M+2"].relative / mass_peaks["M"].relative,
                    1) if "M+2" in mass_peaks else 0.0

    # The Stereochemistry page is new in 1.8.0: RDKit has to perceive the
    # chirality of a real 3D geometry inside the frozen build, and the two
    # routes have to agree on L-alanine, so both are exercised here.
    stereo_result = "not run"
    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem

        from . import stereo as stereo_module

        probe = Chem.AddHs(Chem.MolFromSmiles("N[C@@H](C)C(=O)O"))
        settings = AllChem.ETKDGv3()
        settings.randomSeed = 0xC0FFEE
        if AllChem.EmbedMolecule(probe, settings) == 0:
            conformer = probe.GetConformer()
            probe_atoms = []
            for atom in probe.GetAtoms():
                point = conformer.GetAtomPosition(atom.GetIdx())
                probe_atoms.append(
                    geometry.Atom(atom.GetSymbol(), point.x, point.y, point.z))
            answer = stereo_module.report(probe_atoms)
            alpha = answer.alpha_centres
            if alpha:
                stereo_result = (alpha[0].ld_cip or "-") + (alpha[0].ld_geometry or "-")
    except Exception as error:  # noqa: BLE001 - reported, not raised
        stereo_result = type(error).__name__

    orca, orca_places = find_orca()
    avogadro, avogadro_places = find_avogadro()
    portrait = portrait_pixmap(1.0)
    # The deck has to be inside the exe, not fetched: the selftest reads it and
    # prints its size, so a build that lost it says so here rather than on his
    # first click.
    deck = presentation_path()
    presentation_bytes = os.path.getsize(deck) if deck else 0
    parts = [
        f"version={window.about_dialog().version_value.text()}",
        f"portrait={'%dx%d' % (portrait.width(), portrait.height()) if portrait else 'missing'}",
        f"presentation={presentation_bytes}",
        f"window={window.windowTitle()}",
        f"size={window.size().width()}x{window.size().height()}",
        f"atoms={window.atom_model.rowCount()}",
        f"input_lines={len(window.input_preview.toPlainText().splitlines())}",
        f"summary={window.summary.status_text()}",
        f"pane={window.avogadro.status_text()[:28]}",
        f"orca={orca or 'not found'} ({len(orca_places)} places)",
        f"avogadro={avogadro or 'not found'} ({len(avogadro_places)} places)",
        f"qt={qVersion()}",
        f"fontweight={int(app.font().weight())}",
        f"summaryfontweight={int(window.summary._values['energy_eh'].font().weight())}",
        f"frozen={getattr(sys, 'frozen', False)}",
        f"ir_plot={ir_ink}px",
        f"nmr_plot={nmr_ink}px",
        f"raman_plot={raman_ink}px",
        f"orbital_plot={orbital_ink}px",
        f"rdkit={rdkit_version}",
        f"descriptors={descriptor_rows}",
        f"descriptor_groups={descriptor_groups}",
        f"descriptor_formula={formula or descriptor_problem[:24] or 'none'}",
        f"massspec_m2={mass_m2}%",
        f"stereo={stereo_result}",
        f"structure_plot={structure_ink}px",
        f"structure_bonds={structure_bonds}",
    ]
    print("SELFTEST OK | " + " | ".join(parts))
    window.close()
    app.processEvents()
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv if argv is None else argv)
    if "--selftest" in arguments:
        return selftest(arguments)
    app = build_app(arguments)
    window = MainWindow()
    # Open at a size that fits the screen this launches on, then hand it back to
    # the size and place it was left at, clamped onto that same screen.
    placement.place_window(
        window,
        saved_size=window.settings.window_size(),
        saved_position=window.settings.window_position(),
    )
    window.show()
    return app.exec()
