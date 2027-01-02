"""The main window: geometry on the left, the job form and input on the right,
ORCA's log at the bottom with the parsed summary beside it.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QAction, QFont, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMenu,
    QSizePolicy,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStyle,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from . import orbitals
from . import parser as orca_parser
from .avogadro_bridge import AvogadroBridge
from .avogadro_pane import AvogadroPane
from .dialogs import (
    AboutDialog,
    InputFileDialog,
    PasteGeometryDialog,
    SettingsDialog,
    TextInputDialog,
    open_presentation,
)
from .geometry import Atom, GeometryError, parse_geometry, read_xyz_file
from .molfiles import MolRecord, read_mol_file
from .pdb import PdbModel, read_pdb_file
from . import orca_inp
from . import pubchem
from .jobtypes import (
    JOB_TYPES,
    MULTISCALE_LEVELS,
    NOT_GROUNDED,
    JobOptions,
    job_type,
    ESD_CHAIN_SPECTRA,
    ESD_CHAIN_SPECTRUM_LABELS,
    ESD_CHAIN_STEP_LABELS,
    esd_chain_roles,
    esd_chain_same_level,
    esd_chain_spectrum_input,
    esd_chain_step_input,
    logp_inputs,
    logp_same_level,
)
from . import descriptors as descriptors_module
from . import stereo as stereo_module
from .descriptors_view import DescriptorsDialog
from .stereo_view import StereoDialog
from .jobtypes import input_text as job_input_text
from .lists import basis_groups, method_groups_with_d4
from .orca_input import (
    InputError,
    SinglePointJob,
    ascii_only,
    looks_like_heading,
    safe_stem,
)
from .runner import OrcaRunner, RunResult
from .settings import (
    KEY_BASIS,
    KEY_CHARGE,
    KEY_CORES,
    KEY_EXTRA,
    KEY_METHOD,
    KEY_MULTIPLICITY,
    cpu_count,
    default_cores,
    maxcore_for,
    Settings,
    describe_tried,
    find_orca,
    is_runnable,
)
from . import analysis
from . import spectra
from . import syncfolders
from . import window_placement
from .analysis_view import AnalysisDialog
from .results import job_key_from_output
from . import chain_record as chain_record_module
from . import logp_record as logp_record_module
from .results import job_rows as job_results
from .results import logp_report_text as logp_report
from .results import esd_chain_rows as chain_results
from .results import logp_rows as logp_results
from .results import logp_from_gibbs, LOGP_KCAL_PER_EH, LOGP_2_303_RT
from .charts import (
    OrbitalChart, ProfileChart, ScfChart, SeriesChart, SpectrumChart,
)
from .summary import SummaryPanel
from .summary_page import SummaryPage
from .structure_view import StructurePane

# Where the split between the log and the summary pane is left. A plain string
# key rather than a constant in settings.py: the Linux port is editing that file
# and this needs nothing from it.
KEY_SUMMARY_SPLIT = "layout/summary_split"
KEY_VERTICAL_SPLIT = "layout/vertical_split"
KEY_TOP_SPLIT = "layout/top_split"
KEY_GEOMETRY_SPLIT = "layout/geometry_split"

COLUMNS = ("Element", "Z", "x", "y", "z", "QM")
# The multiscale QM layer: one tick per atom, which is what the %qmmm block's
# QMAtoms line is built from.
QM_COLUMN = len(COLUMNS) - 1

SP_MediaPlay = QStyle.StandardPixmap.SP_MediaPlay
SP_MediaStop = QStyle.StandardPixmap.SP_MediaStop
SP_DialogOpenButton = QStyle.StandardPixmap.SP_DialogOpenButton


def mono_font() -> QFont:
    """The monospaced face for the input preview and the log, at the weight
    the rest of the window uses."""
    font = QFont("DejaVu Sans Mono", 10)
    font.setWeight(QFont.Weight.Bold)
    return font


def is_heading_item(box: QComboBox, index: int) -> bool:
    """True when the item at index is one of the group headings."""
    if index < 0:
        return False
    item = box.model().item(index)
    if item is None:
        return False
    return not bool(item.flags() & Qt.ItemFlag.ItemIsEnabled)


def restore_real_text(box: QComboBox) -> None:
    """Put back the last real entry, so a heading never displaces his choice."""
    remembered = getattr(box, "_last_real_text", "")
    if remembered:
        index = box.findText(remembered)
        if index >= 0:
            box.setCurrentIndex(index)
        else:
            box.setCurrentText(remembered)
        return
    for candidate in range(box.count()):
        if not is_heading_item(box, candidate):
            box.setCurrentIndex(candidate)
            return


def set_combo_text(box: QComboBox, text: str) -> None:
    """Set an editable box to a real entry, keeping its index honest too."""
    index = box.findText(text)
    if index >= 0 and not is_heading_item(box, index):
        box.setCurrentIndex(index)
    else:
        box.setCurrentText(text)


def remember_real_text(box: QComboBox, text: str) -> None:
    if text and not looks_like_heading(text):
        box._last_real_text = text


def leave_heading(box: QComboBox, index: int) -> None:
    """A heading may never stay the current item: step to the nearest real one.

    A disabled item is skipped by the keyboard and cannot be clicked, but the
    wheel and a programmatic setCurrentIndex can still land on one, and a
    heading that stays in the box is a heading that gets written into the input.
    """
    if not is_heading_item(box, index):
        return
    restore_real_text(box)


def leave_heading_text(box: QComboBox, text: str) -> None:
    """An editable box must not keep a heading in its line edit either."""
    if not looks_like_heading(text):
        return
    restore_real_text(box)


def fill_grouped(box: QComboBox, groups) -> None:
    """Fill a combo box with a heading per group, which cannot be picked."""
    for label, entries in groups:
        box.addItem(f"— {label} —")
        item = box.model().item(box.count() - 1)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        box.addItems(list(entries))
    box.currentTextChanged.connect(lambda text: remember_real_text(box, text))
    box.currentIndexChanged.connect(lambda index: leave_heading(box, index))
    box.editTextChanged.connect(lambda text: leave_heading_text(box, text))


def _formula_text(symbols: list[str]) -> str:
    """A short formula for a list of element symbols, for a plain sentence."""
    counts: dict[str, int] = {}
    for symbol in symbols:
        counts[symbol] = counts.get(symbol, 0) + 1
    order = sorted(counts, key=lambda symbol: (symbol != "C", symbol != "H", symbol))
    parts = []
    for symbol in order:
        count = counts[symbol]
        parts.append(symbol if count == 1 else f"{symbol}{count}")
    return "".join(parts) if parts else "no atoms"


class AtomTableModel(QAbstractTableModel):
    """The atoms of the loaded geometry, one row each.

    The last column is the multiscale QM layer. It is a tick in the table he
    already has rather than a text box of indices, so the layer is chosen by
    looking at the atoms that go into it.
    """

    layer_changed = Signal()

    def __init__(self, atoms: list[Atom] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._atoms: list[Atom] = list(atoms or [])
        self._qm: set[int] = set()

    def set_atoms(self, atoms: list[Atom]) -> None:
        self.beginResetModel()
        self._atoms = list(atoms)
        # A new geometry has no layer marked: the marks belonged to the atoms
        # that were there before.
        self._qm = set()
        self.endResetModel()
        self.layer_changed.emit()

    def qm_indices(self) -> list[int]:
        return sorted(self._qm)

    def set_qm(self, indices) -> None:
        self._qm = {
            int(index) for index in indices if 0 <= int(index) < len(self._atoms)
        }
        if self._atoms:
            self.dataChanged.emit(
                self.index(0, QM_COLUMN), self.index(len(self._atoms) - 1, QM_COLUMN),
                [Qt.CheckStateRole],
            )
        self.layer_changed.emit()

    def mark_all(self) -> None:
        self.set_qm(range(len(self._atoms)))

    def mark_none(self) -> None:
        self.set_qm(())

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._atoms)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def flags(self, index: QModelIndex):
        base = super().flags(index)
        if index.isValid() and index.column() == QM_COLUMN:
            return base | Qt.ItemIsUserCheckable
        return base

    def setData(self, index: QModelIndex, value, role=Qt.EditRole) -> bool:
        if role != Qt.CheckStateRole or not index.isValid() \
                or index.column() != QM_COLUMN:
            return False
        row = index.row()
        if value == Qt.Checked:
            self._qm.add(row)
        else:
            self._qm.discard(row)
        self.dataChanged.emit(index, index, [Qt.CheckStateRole])
        self.layer_changed.emit()
        return True

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        atom = self._atoms[index.row()]
        column = index.column()
        if column == QM_COLUMN:
            if role == Qt.CheckStateRole:
                return Qt.Checked if index.row() in self._qm else Qt.Unchecked
            if role == Qt.ToolTipRole:
                return (
                    "Tick this atom into the QM layer; every atom left unticked "
                    "is treated at the low level."
                )
            if role == Qt.TextAlignmentRole:
                return int(Qt.AlignCenter)
            return None
        if role == Qt.DisplayRole:
            if column == 0:
                return atom.symbol
            if column == 1:
                from .geometry import ATOMIC_NUMBER

                return ATOMIC_NUMBER[atom.symbol]
            return f"{atom.x if column == 2 else atom.y if column == 3 else atom.z:.6f}"
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter) if column else int(
                Qt.AlignLeft | Qt.AlignVCenter
            )
        return None

    def headerData(self, section: int, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                return COLUMNS[section]
            return section + 1
        if role == Qt.ToolTipRole and orientation == Qt.Horizontal \
                and section == QM_COLUMN:
            return "The multiscale QM layer: tick the atoms ORCA treats at the high level."
        return None


# One filter for every Open in the window. Its first entry lists every file the
# readers accept, so no dialog can hide a file another dialog would open; the
# narrower entries follow, and "All files" stays last as it always is.
OPEN_FILTER = (
    "Everything ORCA Workbench opens "
    "(*.out *.log *.txt *.inp *.xyz *.mol *.sdf *.sd *.pdb *.ent *.spectrum "
    "*.cube *.hess *.gbw);;"
    "ORCA output and run records (*.out *.log *.txt);;"
    "Geometries (*.xyz *.mol *.sdf *.sd *.pdb *.ent);;"
    "ORCA input (*.inp);;"
    "All files (*)"
)


class ElidedLabel(QLabel):
    """A label that shortens its own text rather than being cut in half.

    The Geometry row carries the file name and three buttons, and the column can
    be 380 px wide. The name is the one thing in that row that is not a button,
    so it is what gives way: the text is elided with an ellipsis, and text()
    still returns the whole string, so nothing downstream ever sees a shortened
    file name.
    """

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt's own name
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt's own name
        painter = QPainter(self)
        shown = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width())
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.rect(), int(self.alignment()), shown)


class MainWindow(QMainWindow):
    """One window, one job at a time."""

    job_finished = Signal()

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self.settings = settings or Settings()
        self.atoms: list[Atom] = []
        # The bonds the loaded file stated, (first, second, order) counting from
        # zero, or () when the geometry came without them (.xyz, pasted text,
        # Avogadro). The descriptors page uses them when they are here and
        # perceives them from the coordinates when they are not.
        self.bonds: tuple[tuple[int, int, int], ...] = ()
        # What a PDB says about each atom beyond its coordinates: atom name,
        # residue name, residue number and chain. Empty for every other format.
        self.atom_labels: tuple = ()
        self.source_name = ""
        self.folder = self.settings.last_directory()
        # The folder the run folder setting names. Every run makes its own
        # dated folder under it, and self.folder follows that run, so the
        # window is looking at what just ran while the setting stays put.
        self.parent_folder = self.folder
        # An ORCA input that was opened: its own bytes, the form it filled, and
        # the text the form would write. While those two agree, Run writes his
        # file out unchanged.
        self.opened_input = None
        self.opened_mapping = None
        self.opened_signature = None
        self.opened_path = ""
        # The input pane is the file itself, and it can be typed in. These keep
        # track of which text the window put there, so his own typing is never
        # mistaken for the window's and never written over by it.
        self.preview_written = ""
        self._writing_preview = False
        self._editing = False
        self.edited_signature = None
        self._conflict_settled = None
        self.runner = OrcaRunner(self)
        self._last_result: RunResult | None = None
        # A partition job is two runs; this holds the pair while it is going.
        self._logp: dict | None = None
        # The ESD chain is two or three runs and then the spectrum.
        self._chain: dict | None = None
        # The output the analysis views are describing: the file it came from,
        # when it was opened rather than run here.
        self._output_path = ""
        # The files this run produced, in the order they were produced, and the
        # form values it ran with: a saved report is written from these, not
        # from the form as it stands when he clicks Save.
        self._report_files: list[str] = []
        self._report_header: dict = {}
        # Every output file of the run, the whole run first, and which one the
        # pane, the pictures and the report are showing.
        # Every draggable split in the window, by the key its sizes are saved
        # under.
        self._splitters: dict = {}
        self._file_entries: list[dict] = []
        self._selected_file = 0
        self._aggregate: dict = {}
        # The last folder a job ran in to completion: the warning about a
        # synced folder points at it rather than at nothing.
        self._last_good_folder = ""
        self.avogadro = AvogadroPane()
        self.avogadro_bridge = AvogadroBridge(self.settings, self)
        # The window's own 3D view, beside the Avogadro pane: Avogadro is a
        # separate program with its own viewport, so this is the one that can be
        # turned here, with nothing installed and nothing launched.
        self.structure = StructurePane(self.settings)

        self.setWindowTitle("ORCA Workbench")
        self.resize(1400, 900)
        self._build_ui()
        self._connect_runner()
        self._connect_avogadro()
        self._restore_form()
        self._update_job_fields()
        self._fresh_form = self.form_state()
        self._update_orca_label()
        self._refresh_preview()

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(12, 10, 12, 8)
        outer.setSpacing(8)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setObjectName("banner")
        self.banner.hide()
        outer.addWidget(self.banner)

        vertical = QSplitter(Qt.Vertical)
        vertical.addWidget(self._build_top())
        vertical.addWidget(self._build_bottom())
        vertical.setStretchFactor(0, 4)
        vertical.setStretchFactor(1, 5)
        self._track_splitter(KEY_VERTICAL_SPLIT, vertical, [490, 410],
                             minimums=[(0, "height", 260), (1, "height", 200)])
        outer.addWidget(vertical, 1)

        self.setCentralWidget(central)
        self._build_actions()
        self._build_statusbar()

    def _build_top(self) -> QWidget:
        top = QSplitter(Qt.Horizontal)
        top.addWidget(self._build_geometry_group())
        top.addWidget(self._build_job_group())
        top.setStretchFactor(0, 4)
        top.setStretchFactor(1, 5)
        # The geometry column holds the button strip at 380 and it is laid out
        # to fit there. The job column's form needs a little more than that to
        # keep every label and spin box whole, so it stops at 460; when it is
        # short it scrolls rather than squeezing the fields.
        self._track_splitter(KEY_TOP_SPLIT, top, [520, 720],
                             minimums=[(0, "width", 380), (1, "width", 460)])
        return top

    def _build_geometry_group(self) -> QWidget:
        group = QGroupBox("Geometry")
        layout = QVBoxLayout(group)

        row = QHBoxLayout()
        self.file_label = ElidedLabel("No file loaded")
        self.file_label.setObjectName("fileLabel")
        open_button = QPushButton("Open")
        open_button.setToolTip(
            "Read a geometry from .xyz, .mol or .sdf (an SD file may hold several "
            "molecules; you are asked which one)."
        )
        open_button.clicked.connect(self.open_geometry_dialog)
        paste_button = QPushButton("Paste…")
        paste_button.clicked.connect(self.paste_geometry_dialog)
        self.show_input_button = QPushButton("Input…")
        self.show_input_button.setToolTip(
            "The ORCA input file as it is on disk, with what was taken from it "
            "and what was not."
        )
        self.show_input_button.clicked.connect(self.show_input_dialog)
        self.show_input_button.hide()
        self.descriptors_button = QPushButton("Descriptors…")
        self.descriptors_button.setMinimumWidth(0)
        self.descriptors_button.setToolTip(
            "The loaded molecule as numbers: constitutional, topological and, "
            "once a job has run, quantum descriptors, with a QSPR row to export."
        )
        self.descriptors_button.clicked.connect(self.open_descriptors)
        row.addWidget(self.file_label, 1)
        row.addWidget(self.show_input_button)
        row.addWidget(open_button)
        row.addWidget(paste_button)
        row.addWidget(self.descriptors_button)
        layout.addLayout(row)

        self.atom_model = AtomTableModel()
        self.atoms_table = QTableView()
        self.atoms_table.setModel(self.atom_model)
        self.atoms_table.verticalHeader().setDefaultSectionSize(22)
        header = self.atoms_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        for column in (2, 3, 4):
            header.setSectionResizeMode(column, QHeaderView.Stretch)
        header.setSectionResizeMode(QM_COLUMN, QHeaderView.ResizeToContents)
        header.setMinimumSectionSize(78)
        self.atoms_table.setMinimumWidth(400)
        self.atoms_table.setMinimumHeight(110)
        self.atoms_table.setAlternatingRowColors(True)
        self.atoms_table.setEditTriggers(QTableView.NoEditTriggers)
        self.atoms_table.setSelectionBehavior(QTableView.SelectRows)

        split = QSplitter(Qt.Vertical)
        split.addWidget(self.atoms_table)
        self.view_tabs = QTabWidget()
        self.view_tabs.setObjectName("viewTabs")
        self.view_tabs.setDocumentMode(True)
        self.view_tabs.addTab(self.structure, "3D structure")
        self.view_tabs.addTab(self.avogadro, "Avogadro 2")
        self.view_tabs.setTabToolTip(
            0,
            "The loaded structure drawn in this window: drag to turn it, wheel "
            "to zoom, shift-drag or middle-drag to move it.",
        )
        self.view_tabs.setTabToolTip(
            1,
            "Avogadro's own window, as a picture: send the geometry over, edit "
            "there, and take it back.",
        )
        split.addWidget(self.view_tabs)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        # The 3D pane keeps enough height for its two button rows and the
        # caption; the canvas is what gives way first.
        self._track_splitter(KEY_GEOMETRY_SPLIT, split, [150, 340],
                             minimums=[(0, "height", 80), (1, "height", 170)])
        layout.addWidget(split, 1)

        self.atom_count_label = QLabel("0 atoms")
        self.atom_count_label.setObjectName("hint")
        layout.addWidget(self.atom_count_label)
        # Which output Job > Output analysis is describing. A run fills it, and
        # so does File > Open output, so the views never describe a file the
        # window does not name.
        self.output_label = QLabel("Output: none yet")
        self.output_label.setObjectName("hint")
        self.output_label.setWordWrap(True)
        layout.addWidget(self.output_label)
        return group

    def _build_job_group(self) -> QWidget:
        group = QGroupBox("Job")
        outer = QVBoxLayout(group)
        outer.setContentsMargins(4, 4, 4, 4)
        # The form is taller than the pane once the window is short: scroll it
        # rather than let Qt squeeze every field down to a sliver.
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setFrameShape(QScrollArea.NoFrame)
        scroller.setWidget(body)
        scroller.setMinimumHeight(120)
        outer.addWidget(scroller)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(6)

        self.job_box = QComboBox()
        self.job_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.job_box.setMinimumContentsLength(8)
        for job in JOB_TYPES:
            self.job_box.addItem(job.label, job.key)
            if job.status == NOT_GROUNDED:
                item = self.job_box.model().item(self.job_box.count() - 1)
                item.setEnabled(False)
                item.setToolTip(f"Not available yet: {job.reason}")
        self.job_box.setToolTip("What ORCA should do with this geometry.")
        form.addRow("Job type", self.job_box)

        # Where the chosen job type's input comes from, when that needs saying.
        self.job_note = QLabel("")
        self.job_note.setObjectName("hint")
        self.job_note.setWordWrap(True)
        self.job_note.hide()

        self.method_box = QComboBox()
        self.method_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.method_box.setMinimumContentsLength(8)
        self.method_box.setEditable(True)
        fill_grouped(self.method_box, method_groups_with_d4())
        self.method_box.setToolTip("ORCA method keyword, for example B3LYP or PBE0.")
        form.addRow("Method", self.method_box)

        self.basis_box = QComboBox()
        self.basis_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.basis_box.setMinimumContentsLength(8)
        self.basis_box.setEditable(True)
        fill_grouped(self.basis_box, basis_groups())
        self.basis_box.setToolTip("Basis set keyword, for example def2-SVP.")
        form.addRow("Basis", self.basis_box)

        numbers = QHBoxLayout()
        self.charge_spin = QSpinBox()
        self.charge_spin.setRange(-9, 9)
        self.charge_spin.setToolTip("Total charge of the molecule.")
        self.mult_spin = QSpinBox()
        self.mult_spin.setRange(1, 10)
        self.mult_spin.setToolTip("Multiplicity: 1 for a closed shell, 2 for a doublet.")
        numbers.addWidget(QLabel("Charge"))
        numbers.addWidget(self.charge_spin)
        numbers.addSpacing(12)
        numbers.addWidget(QLabel("Multiplicity"))
        numbers.addWidget(self.mult_spin)
        numbers.addSpacing(12)
        self.cores_spin = QSpinBox()
        self.cores_spin.setRange(1, max(1, cpu_count()))
        self.cores_spin.setToolTip(
            "How many cores ORCA may use. Every input this window writes gets "
            "%pal nprocs with this number and a %maxcore sized to the machine."
        )
        numbers.addStretch(1)
        form.addRow("", numbers)
        # Cores and the sentence about what is written sit on their own rows so
        # that every field keeps a usable width when the column is dragged to
        # its minimum; the sentence wraps instead of squeezing the spin boxes.
        cores_row = QHBoxLayout()
        cores_row.addWidget(QLabel("Cores"))
        cores_row.addWidget(self.cores_spin)
        cores_row.addStretch(1)
        form.addRow("", cores_row)
        for spin in (self.charge_spin, self.mult_spin, self.cores_spin):
            spin.setMinimumWidth(58)
        self.cores_hint = QLabel("")
        self.cores_hint.setObjectName("hint")
        self.cores_hint.setWordWrap(True)
        form.addRow("", self.cores_hint)

        self.extra_edit = QLineEdit()
        self.extra_edit.setPlaceholderText("optional, for example TightSCF RIJCOSX def2/J")
        self.extra_edit.setToolTip("Anything else to add to the ! line, as written.")
        form.addRow("Extra keywords", self.extra_edit)
        layout.addLayout(form)
        layout.addWidget(self.job_note)

        # Values only some job types need. Each row is hidden unless the chosen
        # job type asks for it, so the form never shows a field that is ignored.
        self.scan_edit = QLineEdit()
        self.scan_edit.setPlaceholderText("B 0 1 = 1.35, 1.10, 12")
        self.scan_edit.setToolTip(
            "The coordinate to scan: B, A, D or G, the atom indices counting from "
            "zero, then = start, end, steps."
        )
        self.irc_box = QComboBox()
        self.irc_box.addItems(["both", "forward", "backward"])
        self.irc_box.setToolTip("Both is ORCA's default and writes no Direction line.")
        self.roots_spin = QSpinBox()
        self.roots_spin.setRange(1, 100)
        self.roots_spin.setValue(10)
        self.root_spin = QSpinBox()
        self.root_spin.setRange(1, 100)
        self.root_spin.setValue(1)
        self.nuclei_edit = QLineEdit("all H { shift }; all C { shift }")
        self.nuclei_edit.setToolTip("Separate several selections with a semicolon.")
        self.hessian_check = QCheckBox("Hessian for the transition state")
        self.hessian_check.setChecked(True)

        # Multiscale (ONIOM2). The partition belongs to the system, not to a
        # run type, so it is a switch over whichever job type is chosen: the
        # manual's own example runs a NEB on it. The "Multiscale QM/XTB
        # (ONIOM2)" entry in the job list is the single point on that potential
        # and turns this on.
        self.multiscale_check = QCheckBox("Run on a QM/XTB (ONIOM2) potential")
        self.multiscale_check.setToolTip(
            "The atoms ticked in the QM column of the table are the high level, "
            "and everything left unticked is treated at the low level. The "
            "charge and multiplicity on the form above then describe the QM "
            "region; the row below is the whole system."
        )
        self.qm_layer_label = QLabel("no atoms marked")
        self.qm_layer_label.setObjectName("hint")
        self.qm_layer_label.setToolTip(
            "The atoms in the QM layer, ticked in the QM column of the table."
        )
        self.qm_all_button = QPushButton("All")
        self.qm_all_button.setToolTip("Put every atom in the QM layer.")
        self.qm_all_button.clicked.connect(self.atom_model.mark_all)
        self.qm_none_button = QPushButton("None")
        self.qm_none_button.setToolTip("Clear the QM layer, to mark atoms again.")
        self.qm_none_button.clicked.connect(self.atom_model.mark_none)
        qm_row = QWidget()
        qm_layout = QHBoxLayout(qm_row)
        qm_layout.setContentsMargins(0, 0, 0, 0)
        qm_layout.addWidget(self.qm_layer_label, 1)
        qm_layout.addWidget(self.qm_all_button)
        qm_layout.addWidget(self.qm_none_button)

        self.oniom_level_box = QComboBox()
        for key, run_type, label in MULTISCALE_LEVELS:
            self.oniom_level_box.addItem(f"{label}  ({run_type})", key)
        self.oniom_level_box.setToolTip(
            "The low level for everything outside the QM layer, from the "
            "manual's Table 6.8. XTB2 (GFN2-xTB) is the method ORCA writes as "
            "XTB; the others each have their own run type."
        )
        self.oniom_method_edit = QLineEdit()
        self.oniom_method_edit.setPlaceholderText("PBE D3BJ")
        self.oniom_method_edit.setToolTip(
            "The low-level method, written as QM2CustomMethod: method keywords "
            "only, for example 'PBE D3BJ'. Used when the low level is another "
            "method."
        )
        self.oniom_basis_edit = QLineEdit()
        self.oniom_basis_edit.setPlaceholderText("def2-SVP def2/J")
        self.oniom_basis_edit.setToolTip(
            "The low-level basis, written as QM2CustomBasis, for example "
            "'def2-SVP def2/J'."
        )
        oniom_level_row = QWidget()
        oniom_level_layout = QHBoxLayout(oniom_level_row)
        oniom_level_layout.setContentsMargins(0, 0, 0, 0)
        oniom_level_layout.addWidget(self.oniom_level_box, 2)
        oniom_level_layout.addWidget(self.oniom_method_edit, 1)
        oniom_level_layout.addWidget(self.oniom_basis_edit, 1)
        self.total_charge_spin = QSpinBox()
        self.total_charge_spin.setRange(-9, 9)
        self.total_mult_spin = QSpinBox()
        self.total_mult_spin.setRange(1, 10)
        self.total_charge_spin.setToolTip(
            "Charge of the whole system. The charge on the form above is the "
            "high-level region's."
        )
        self.total_mult_spin.setToolTip(
            "Multiplicity of the whole system, which can differ from the "
            "high-level region's."
        )
        oniom_totals_row = QWidget()
        oniom_totals_layout = QHBoxLayout(oniom_totals_row)
        oniom_totals_layout.setContentsMargins(0, 0, 0, 0)
        oniom_totals_layout.addWidget(QLabel("charge"))
        oniom_totals_layout.addWidget(self.total_charge_spin)
        oniom_totals_layout.addSpacing(10)
        oniom_totals_layout.addWidget(QLabel("multiplicity"))
        oniom_totals_layout.addWidget(self.total_mult_spin)
        oniom_totals_layout.addStretch(1)

        # ESD: the Hessian files, each with the job type that makes it
        self.gs_hessian_edit, gs_row = self._hessian_row(
            "made by ESD: S0 Opt + Hess", "the ground-state Hessian"
        )
        self.es_hessian_edit, es_row = self._hessian_row(
            "made by ESD: S1 Opt + Hess", "the excited-state (S1) Hessian"
        )
        self.ts_hessian_edit, ts_row = self._hessian_row(
            "made by ESD: T1 Opt + Hess", "the triplet (T1) Hessian"
        )
        self.isc_i_hessian_edit, isc_i_row = self._hessian_row(
            "made by ESD: S1 Opt + Hess", "the Hessian of the state the molecule starts in"
        )
        self.isc_f_hessian_edit, isc_f_row = self._hessian_row(
            "made by ESD: T1 Opt + Hess", "the Hessian of the state it ends in"
        )
        self.dele_edit = QLineEdit()
        self.dele_edit.setPlaceholderText("11548")
        self.dele_edit.setToolTip(
            "The energy of the starting state minus the energy of the final "
            "state, in cm**-1. ORCA does not compute it for ISC."
        )
        self.socme_re_edit = QLineEdit()
        self.socme_re_edit.setPlaceholderText("0.0")
        self.socme_im_edit = QLineEdit()
        self.socme_im_edit.setPlaceholderText("1.45e-5")
        socme_row = QWidget()
        socme_layout = QHBoxLayout(socme_row)
        socme_layout.setContentsMargins(0, 0, 0, 0)
        socme_layout.addWidget(QLabel("real"))
        socme_layout.addWidget(self.socme_re_edit)
        socme_layout.addSpacing(8)
        socme_layout.addWidget(QLabel("imaginary"))
        socme_layout.addWidget(self.socme_im_edit)
        socme_layout.addStretch(1)
        self.doht_check = QCheckBox("Include the Herzberg-Teller part (DOHT)")
        self.doht_check.setChecked(True)

        # The chain's one real decision: which spectrum it ends with. It decides
        # which excited-state step the chain runs (S1, or T1, or both).
        self.esd_spectrum_box = QComboBox()
        for key, label in ESD_CHAIN_SPECTRUM_LABELS.items():
            self.esd_spectrum_box.addItem(label, key)
        self.esd_spectrum_box.setToolTip(
            "What the chain ends with. Absorption and fluorescence need the S1 "
            "step, phosphorescence needs the T1 step, and intersystem crossing "
            "needs both; the chain adds only what the choice needs."
        )

        self._extra_rows: dict[str, QWidget] = {}
        for name, text, widget in (
            ("scan", "Scan coordinate", self.scan_edit),
            ("irc_direction", "IRC direction", self.irc_box),
            ("roots", "Excited states", self.roots_spin),
            ("excited_root", "Optimise state", self.root_spin),
            ("nuclei", "Nuclei", self.nuclei_edit),
            ("hessian", "Hessian", self.hessian_check),
            ("multiscale", "", self.multiscale_check),
            ("qm_atoms", "QM layer", qm_row),
            ("oniom_level", "Low level", oniom_level_row),
            ("oniom_totals", "Whole system", oniom_totals_row),
            ("gs_hessian", "Ground Hessian", gs_row),
            ("es_hessian", "S1 Hessian", es_row),
            ("ts_hessian", "T1 Hessian", ts_row),
            ("isc_i_hessian", "Start Hessian", isc_i_row),
            ("isc_f_hessian", "Final Hessian", isc_f_row),
            ("dele", "Energy gap (cm**-1)", self.dele_edit),
            ("socme", "SOCME (a.u.)", socme_row),
            ("doht", "Herzberg-Teller", self.doht_check),
            ("esd_chain", "Spectrum", self.esd_spectrum_box),
        ):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            # A row without a label gets the whole width for its widget instead
            # of a blank column that clips the text at the minimum width.
            if text:
                label = QLabel(text)
                label.setMinimumWidth(104)
                row_layout.addWidget(label)
            row_layout.addWidget(widget, 1)
            layout.addWidget(row)
            row.hide()
            self._extra_rows[name] = row

        folder_row = QHBoxLayout()
        self.folder_label = QLabel("")
        self.folder_label.setObjectName("hint")
        # a long folder path must not decide how wide the pane has to be; it
        # is shown in full in its tooltip
        self.folder_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        change_folder = QPushButton("Change…")
        change_folder.clicked.connect(self.choose_folder_dialog)
        folder_row.addWidget(QLabel("Run folder"))
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(change_folder)
        layout.addLayout(folder_row)

        self.input_path_label = QLabel("")
        self.input_path_label.setObjectName("hint")
        # two long paths: wrap rather than letting them set the window's width
        self.input_path_label.setWordWrap(True)
        self.input_path_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        layout.addWidget(self.input_path_label)

        preview_box = QGroupBox("ORCA input")
        preview_layout = QVBoxLayout(preview_box)
        self.input_preview = QPlainTextEdit()
        self.input_preview.setReadOnly(False)
        self.input_preview.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.input_preview.setFont(mono_font())
        self.input_preview.setMinimumHeight(110)
        self.input_preview.setToolTip(
            "This is the file that will be written, and it can be edited here. "
            "Run writes exactly what this pane holds. \"Rebuild from the form\" "
            "puts the form's own input back."
        )
        self.input_preview.textChanged.connect(self._on_preview_edited)
        # a wide monospaced line must not decide how wide the window is: the
        # box scrolls, so its content width is not a minimum
        self.input_preview.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
        )
        preview_layout.addWidget(self.input_preview)
        self.preview_message = QLabel("")
        self.preview_message.setWordWrap(True)
        self.preview_message.setObjectName("inlineError")
        preview_layout.addWidget(self.preview_message)
        self.restore_button = QPushButton("Go back to the file as it is")
        self.restore_button.setToolTip(
            "Puts the form back to what the opened input file said, so Run writes "
            "your file out unchanged again."
        )
        self.restore_button.clicked.connect(self.restore_opened_input)
        self.restore_button.hide()
        self.rebuild_button = QPushButton("Rebuild from the form")
        self.rebuild_button.setToolTip(
            "Replaces what you typed with the input the form writes, so the two "
            "agree again. Nothing is run."
        )
        self.rebuild_button.clicked.connect(self.rebuild_from_form)
        self.rebuild_button.hide()
        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.addWidget(self.restore_button)
        button_row.addWidget(self.rebuild_button)
        button_row.addStretch(1)
        preview_layout.addLayout(button_row)
        layout.addWidget(preview_box, 1)
        return group

    def _build_bottom(self) -> QWidget:
        bottom = QSplitter(Qt.Horizontal)
        bottom.setChildrenCollapsible(False)

        log_box = QGroupBox("ORCA output")
        log_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_view.setMaximumBlockCount(20000)
        self.log_view.setFont(mono_font())
        self.log_view.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
        )
        log_layout.addWidget(self.log_view)
        bottom.addWidget(log_box)

        self.summary = SummaryPanel()
        self.summary.setMinimumWidth(380)
        bottom.addWidget(self.summary)
        bottom.setStretchFactor(0, 3)
        bottom.setStretchFactor(1, 2)
        # The summary grew when bold text and the job rows arrived; without the
        # default split the log would be squeezed to a strip.
        self.bottom_splitter = bottom
        self._track_splitter(KEY_SUMMARY_SPLIT, bottom, [830, 520],
                             minimums=[(0, "width", 300), (1, "width", 380)])
        return bottom

    def _build_actions(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        new_action = QAction("&New", self)
        new_action.setShortcut(QKeySequence.New)
        new_action.setToolTip(
            "Empty the window: no geometry, the job form back to its defaults, and "
            "nothing left from the last run."
        )
        new_action.triggered.connect(self.new_job)
        file_menu.addAction(new_action)
        open_action = QAction("&Open…", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self.open_geometry_dialog)
        paste_action = QAction("&Paste geometry…", self)
        paste_action.triggered.connect(self.paste_geometry_dialog)
        self.open_output_action = QAction("Open &output…", self)
        open_output_action = self.open_output_action
        open_output_action.setToolTip(
            "Read a finished ORCA .out: the summary and every Job > Output "
            "analysis view work from it exactly as they do after a run."
        )
        open_output_action.triggered.connect(self.open_output_dialog)
        # It asks for a file and then lets him choose a record from it, so a
        # document already being open in the window is no reason to grey it out:
        # a .txt record or an opened output is exactly when he wants this.
        open_output_action.setEnabled(True)
        self.recent_menu = QMenu("Recent &runs", self)
        self.recent_menu.setToolTip(
            "The ORCA outputs opened or run most recently, newest first."
        )
        open_input_action = QAction("Open ORCA &input…", self)
        open_input_action.setToolTip(
            "Read an existing .inp: the form fills where the mapping is clear, and "
            "the file is run unchanged until you edit something."
        )
        open_input_action.triggered.connect(self.open_input_dialog)
        save_action = QAction("Save input &as…", self)
        save_action.triggered.connect(self.save_input_as)
        self.save_report_action = QAction("Save &report…", self)
        self.save_report_action.setToolTip(
            "One text file for the run in this window: a short header, the "
            "summary exactly as it stands, then every output file the run "
            "produced, each after a line naming it."
        )
        self.save_report_action.setEnabled(False)
        self.save_report_action.triggered.connect(self.save_report)
        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence.Quit)
        quit_action.triggered.connect(self.close)
        for action in (open_action, open_output_action, paste_action,
                       open_input_action, save_action):
            file_menu.addAction(action)
        file_menu.addAction(self.save_report_action)
        self.summary.contentChanged.connect(self.save_report_action.setEnabled)
        self.summary.save_button.clicked.connect(self.save_report)
        self.summary.page_button.clicked.connect(self.open_summary_page)
        self.summary.file_box.currentIndexChanged.connect(self.show_file_entry)
        self.summary.contentChanged.connect(self._refresh_summary_page)
        file_menu.addMenu(self.recent_menu)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        job_menu = self.menuBar().addMenu("&Job")
        self.run_action = QAction("&Run", self)
        self.run_action.setShortcut(QKeySequence("F5"))
        self.run_action.triggered.connect(self.run_job)
        self.stop_action = QAction("&Stop", self)
        self.stop_action.setShortcut(QKeySequence("Shift+F5"))
        self.stop_action.setEnabled(False)
        self.stop_action.triggered.connect(self.stop_job)
        job_menu.addAction(self.run_action)
        job_menu.addAction(self.stop_action)

        job_menu.addSeparator()
        self.analysis_menu = job_menu.addMenu("&Output analysis")
        self.analysis_hint = QAction("Run a job first: there is no output to analyse", self)
        self.analysis_hint.setEnabled(False)
        self.analysis_menu.addAction(self.analysis_hint)
        self.analysis_menu.addSeparator()
        self.analysis_actions: dict[str, QAction] = {}
        for key in analysis.MENU_ORDER:
            action = QAction(analysis.MENU_LABELS[key], self)
            action.triggered.connect(lambda checked=False, name=key: self.open_analysis(name))
            self.analysis_menu.addAction(action)
            self.analysis_actions[key] = action
        self._update_analysis_actions()
        self._update_recent_menu()

        settings_menu = self.menuBar().addMenu("&Settings")
        exe_action = QAction("&Programs (ORCA, Avogadro)…", self)
        exe_action.triggered.connect(self.open_settings_dialog)
        settings_menu.addAction(exe_action)

        insert_menu = self.menuBar().addMenu("&Insert")
        molecule_action = QAction("&Molecule…", self)
        molecule_action.setToolTip(
            "Fetch a 3D structure by chemical name from PubChem."
        )
        molecule_action.triggered.connect(self.insert_molecule_dialog)
        insert_menu.addAction(molecule_action)
        self.smiles_action = QAction("&SMILES…", self)
        self.smiles_action.triggered.connect(
            lambda: self.insert_string_dialog("smi", "SMILES")
        )
        insert_menu.addAction(self.smiles_action)
        self._update_insert_actions()

        self.descriptors_menu = self.menuBar().addMenu("&Descriptors")
        self.show_descriptors_action = QAction("&Show descriptors…", self)
        self.show_descriptors_action.setShortcut(QKeySequence("Ctrl+D"))
        self.show_descriptors_action.setToolTip(
            "Every descriptor for the loaded molecule, by group, with the QSPR row "
            "export."
        )
        self.show_descriptors_action.triggered.connect(self.open_descriptors)
        self.export_qspr_action = QAction("&Export QSPR row as CSV…", self)
        self.export_qspr_action.setToolTip(
            "Write this molecule's descriptor row, quantum columns last and blank "
            "where no job has filled them."
        )
        self.export_qspr_action.triggered.connect(self.export_qspr_row)
        self.show_stereo_action = QAction("&Stereochemistry\u2026", self)
        self.show_stereo_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        self.show_stereo_action.setToolTip(
            "Every stereocentre with its R or S, and for each amino acid alpha "
            "carbon the L or D from the CIP label and from the corn rule."
        )
        self.show_stereo_action.triggered.connect(self.open_stereo)
        self.descriptors_menu.addAction(self.show_descriptors_action)
        self.descriptors_menu.addAction(self.show_stereo_action)
        self.descriptors_menu.addAction(self.export_qspr_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About ORCA Workbench", self)
        about_action.setToolTip(
            "What this build is, in the window itself: version, author, licence "
            "and the links as text you can copy."
        )
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

        # The About menu says which build is running, from the version this
        # build carries, and opens the same page. Nothing here reaches for a
        # browser: the page is in the program.
        about_menu = self.menuBar().addMenu("&About")
        version_action = QAction(f"ORCA Workbench {__version__}", self)
        version_action.setToolTip("Open the About page.")
        version_action.triggered.connect(self.show_about)
        about_menu.addAction(version_action)
        author_action = QAction("By Elshafie A.M Gad", self)
        author_action.setToolTip("The author, on the same About page.")
        author_action.triggered.connect(self.show_about)
        about_menu.addAction(author_action)

        # Presentation sits in the menu bar beside About, as a button rather
        # than a menu: one click opens the deck that ships inside this build,
        # with no network and nothing to download.
        presentation_action = QAction("&Presentation", self)
        presentation_action.setToolTip(
            "The deck that goes with the program, carried inside this build: "
            "it opens in whatever program this machine uses for a .pptx."
        )
        presentation_action.triggered.connect(self.show_presentation)
        self.presentation_action = presentation_action
        self.menuBar().addAction(presentation_action)

        toolbar = self.addToolBar("Main")
        toolbar.setMovable(False)
        toolbar.addAction(open_action)
        toolbar.addAction(paste_action)
        toolbar.addSeparator()
        toolbar.addAction(self.run_action)
        toolbar.addAction(self.stop_action)
        toolbar.addSeparator()
        exe_button = QAction("Programs…", self)
        exe_button.triggered.connect(self.open_settings_dialog)
        toolbar.addAction(exe_button)
        self.run_action.setIcon(self.style().standardIcon(SP_MediaPlay))
        self.stop_action.setIcon(self.style().standardIcon(SP_MediaStop))
        open_action.setIcon(self.style().standardIcon(SP_DialogOpenButton))

    def _build_statusbar(self) -> None:
        self.orca_status = QLabel("")
        self.statusBar().addPermanentWidget(self.orca_status)
        self.state_label = QLabel("Ready")
        self.statusBar().addWidget(self.state_label)

    def _remembered_keyword(self, key: str, fallback: str) -> str:
        """A saved method or basis, but only if it can be a real keyword.

        An older version could save a group heading ("— GGA —") into the
        settings. Restoring that would leave a heading in the box, which is not
        an ORCA keyword, so the input would refuse to build. A heading, or an
        empty value, falls back to the default instead, quietly.
        """
        stored = str(self.settings.value(key, fallback) or "").strip()
        if not stored or looks_like_heading(stored):
            return fallback
        return stored

    def _update_cores_hint(self) -> None:
        """What the block will say, and why, beside the control."""
        cores = self.cores_spin.value()
        text = (f"%pal nprocs {cores}, %maxcore {maxcore_for(cores)} MB per process")
        note = getattr(self, "_cores_note", "")
        self.cores_hint.setText(f"{note} {text}".strip())

    def _restore_form(self) -> None:
        set_combo_text(self.method_box, self._remembered_keyword(KEY_METHOD, "B3LYP"))
        set_combo_text(self.basis_box, self._remembered_keyword(KEY_BASIS, "def2-SVP"))
        # Belt and braces: whatever route put a heading in a box, it does not
        # stay there.
        for box in (self.method_box, self.basis_box):
            if looks_like_heading(box.currentText()):
                restore_real_text(box)
        self.charge_spin.setValue(int(self.settings.value(KEY_CHARGE, 0) or 0))
        self.mult_spin.setValue(int(self.settings.value(KEY_MULTIPLICITY, 1) or 1))
        # A remembered core count from a bigger machine is clamped to this one,
        # and the clamp is said out loud beside the box rather than applied in
        # silence.
        remembered = int(self.settings.value(KEY_CORES, default_cores()) or default_cores())
        limit = max(1, cpu_count())
        self._cores_note = ""
        if remembered > limit:
            remembered = limit
            self._cores_note = f"This machine has {limit} cores, so it uses {limit}."
        elif remembered < 1:
            remembered = default_cores()
        self.cores_spin.setValue(remembered)
        self._update_cores_hint()
        self.extra_edit.setText(str(self.settings.value(KEY_EXTRA, "") or ""))
        self.job_box.currentIndexChanged.connect(self._update_job_fields)
        for widget in (
            self.method_box,
            self.basis_box,
            self.charge_spin,
            self.mult_spin,
            self.extra_edit,
        ):
            signal = (
                widget.currentTextChanged
                if isinstance(widget, QComboBox)
                else widget.valueChanged
                if isinstance(widget, QSpinBox)
                else widget.textChanged
            )
            signal.connect(self._refresh_preview)

        for signal in (
            self.scan_edit.textChanged,
            self.irc_box.currentTextChanged,
            self.roots_spin.valueChanged,
            self.root_spin.valueChanged,
            self.nuclei_edit.textChanged,
            self.hessian_check.toggled,
            self.oniom_method_edit.textChanged,
            self.oniom_basis_edit.textChanged,
            self.total_charge_spin.valueChanged,
            self.total_mult_spin.valueChanged,
            self.cores_spin.valueChanged,
            self.esd_spectrum_box.currentIndexChanged,
            self.cores_spin.valueChanged,
            self.atom_model.layer_changed,
        ):
            signal.connect(self._refresh_preview)
        # These two change which rows the form shows, so they re-run the row
        # logic rather than only the preview.
        self.multiscale_check.toggled.connect(self._update_job_fields)
        self.oniom_level_box.currentIndexChanged.connect(self._update_job_fields)
        self.atom_model.layer_changed.connect(self._update_layer_label)

    def _connect_avogadro(self) -> None:
        self.avogadro.open_requested.connect(self.avogadro_bridge.start)
        self.avogadro.send_requested.connect(self._send_to_avogadro)
        self.avogadro.pull_requested.connect(self.avogadro_bridge.pull)
        self.avogadro.refresh_requested.connect(self._refresh_avogadro_picture)
        self.avogadro_bridge.state.connect(self.avogadro.set_status)
        self.avogadro_bridge.state.connect(lambda *_args: self._update_insert_actions())
        self.avogadro_bridge.inserted.connect(self._on_inserted)
        self.avogadro_bridge.problem.connect(self._on_avogadro_problem)
        self.avogadro_bridge.picture.connect(self.avogadro.set_picture)
        self.avogadro_bridge.pulled.connect(self._on_geometry_pulled)
        self.avogadro_bridge.busy.connect(self.avogadro.set_busy)

    def _send_to_avogadro(self) -> None:
        if not self.atoms:
            self.avogadro.show_problem(
                "There is no geometry to send yet. Open an .xyz file or paste one."
            )
            return
        self.avogadro.clear_problem()
        width, height = self.avogadro.picture_size()
        self.avogadro_bridge.push(
            self.atoms,
            f"from ORCA Workbench: {self.source_name or 'geometry'}",
            width,
            height,
        )

    def _refresh_avogadro_picture(self) -> None:
        self.avogadro.clear_problem()
        width, height = self.avogadro.picture_size()
        self.avogadro_bridge.refresh_picture(width, height)

    def _on_avogadro_problem(self, message: str) -> None:
        self.avogadro.show_problem(message)
        self.log_view.appendPlainText(f"--- Avogadro: {message}")

    def _on_geometry_pulled(self, atoms) -> None:
        self.atoms = list(atoms)
        self.atom_model.set_atoms(self.atoms)
        self.atom_count_label.setText(f"{len(self.atoms)} atoms")
        if self.source_name:
            self.file_label.setText(f"{self.source_name} (edited in Avogadro)")
        self.avogadro.clear_problem()
        self._hide_banner()
        self._refresh_preview()
        self.log_view.appendPlainText(
            f"--- geometry taken back from Avogadro: {len(self.atoms)} atoms"
        )

    def _connect_runner(self) -> None:
        self.runner.started.connect(self._on_started)
        self.runner.output_received.connect(self._on_output)
        self.runner.finished.connect(self._on_finished)
        self.runner.failed_to_start.connect(self._on_failed_to_start)

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # a new job
    # ------------------------------------------------------------------
    def form_state(self) -> dict:
        """Every value in the job form that a run depends on."""
        widgets = [
            self.job_box, self.method_box, self.basis_box, self.extra_edit,
            self.charge_spin, self.mult_spin, self.scan_edit, self.irc_box,
            self.roots_spin, self.root_spin, self.nuclei_edit,
            self.hessian_check, self.multiscale_check, self.oniom_level_box,
            self.oniom_method_edit, self.oniom_basis_edit,
            self.total_charge_spin, self.total_mult_spin,
            self.gs_hessian_edit, self.es_hessian_edit, self.ts_hessian_edit,
            self.isc_i_hessian_edit, self.isc_f_hessian_edit, self.dele_edit,
            self.socme_re_edit, self.socme_im_edit, self.doht_check,
            self.esd_spectrum_box, self.cores_spin,
        ]
        state = {}
        for widget in widgets:
            if isinstance(widget, QComboBox):
                state[id(widget)] = (widget.currentText() if widget.isEditable()
                                     else widget.currentIndex())
            elif isinstance(widget, QSpinBox):
                state[id(widget)] = widget.value()
            elif isinstance(widget, QLineEdit):
                state[id(widget)] = widget.text()
            elif isinstance(widget, QCheckBox):
                state[id(widget)] = widget.isChecked()
        # The QM layer is part of the job: two states that differ only in it do
        # not describe the same input.
        state["qm_layer"] = tuple(self.atom_model.qm_indices())
        return state

    def set_form_state(self, state: dict) -> None:
        widgets = [
            self.job_box, self.method_box, self.basis_box, self.extra_edit,
            self.charge_spin, self.mult_spin, self.scan_edit, self.irc_box,
            self.roots_spin, self.root_spin, self.nuclei_edit,
            self.hessian_check, self.multiscale_check, self.oniom_level_box,
            self.oniom_method_edit, self.oniom_basis_edit,
            self.total_charge_spin, self.total_mult_spin,
            self.gs_hessian_edit, self.es_hessian_edit, self.ts_hessian_edit,
            self.isc_i_hessian_edit, self.isc_f_hessian_edit, self.dele_edit,
            self.socme_re_edit, self.socme_im_edit, self.doht_check,
            self.esd_spectrum_box, self.cores_spin,
        ]
        for widget in widgets:
            if id(widget) not in state:
                continue
            value = state[id(widget)]
            if isinstance(widget, QComboBox):
                if widget.isEditable():
                    set_combo_text(widget, str(value))
                else:
                    widget.setCurrentIndex(int(value))
            elif isinstance(widget, QSpinBox):
                widget.setValue(int(value))
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
        if "qm_layer" in state:
            self.atom_model.set_qm(state["qm_layer"])

    def new_job(self) -> None:
        """File > New: an empty window with nothing left from the last one."""
        if self.runner.is_running():
            self.show_problem(
                "A job is running, so this window cannot be emptied. Stop it with "
                "Shift+F5 first, then File > New."
            )
            return
        has_run = getattr(self, "_last_result", None) is not None
        if self.atoms or has_run:
            answer = QMessageBox.question(
                self,
                "Start a new job?",
                "This clears the geometry, the job form and everything from the "
                "last run, and forgets any file you opened. Anything not saved is "
                "lost.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        self._clear_for_new()

    def _clear_for_new(self) -> None:
        self.atoms = []
        self.bonds = ()
        self.source_name = ""
        self.atom_model.set_atoms([])
        self.atom_count_label.setText("0 atoms")
        self.file_label.setText("No file loaded")
        self.setWindowTitle("ORCA Workbench")
        self.set_form_state(getattr(self, "_fresh_form", {}))
        self.opened_input = None
        self.opened_mapping = None
        self.opened_signature = None
        self.opened_path = ""
        self._editing = False
        self.edited_signature = None
        self._conflict_settled = None
        self._update_opened_controls()
        self._last_result = None
        self._output_path = ""
        self._report_files = []
        self._report_header = {}
        self._file_entries = []
        self._selected_file = 0
        self._aggregate = {}
        self.summary.set_files([])
        self._update_analysis_actions()
        self.log_view.clear()
        self._write_preview("")
        self._set_preview_message("")
        self.summary.show_idle()
        self.avogadro.clear_problem()
        self.avogadro.clear_picture()
        self.structure.clear()
        self._hide_banner()
        self.state_label.setText("Ready")
        self._refresh_preview()

    def open_geometry_dialog(self) -> None:
        start = self.folder or self.settings.last_directory() or os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open a geometry",
            start,
            OPEN_FILTER,
        )
        if path:
            self.open_any(path)

    # What a file with no extension of its own can still be, read from its text.
    GEOMETRY_EXTENSIONS = (".xyz", ".mol", ".sdf", ".sd", ".pdb", ".ent")

    def open_any(self, path: str) -> bool:
        """Open whatever he hands the window, in the view that can read it.

        The geometry pane's Open button, File > Open… and every other path come
        here first: an ORCA output opens as an output (and the pane shows that
        run's final geometry), a chain record as a chain, a logP record as a
        pair, a geometry as a geometry. Nothing tells him to go to another menu
        for a file this window can already read.
        """
        extension = os.path.splitext(path)[1].lower()
        if extension in self.GEOMETRY_EXTENSIONS:
            return self.load_geometry_file(path)
        if extension == ".inp":
            return self.load_orca_input(path)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            self.show_problem(f"{path} could not be read: {error}")
            return False
        if chain_record_module.is_chain_record(text):
            return self.load_chain_record(path, text)
        if logp_record_module.is_logp_record(text):
            return self.load_logp_record(path, text)
        if any(marker in text for marker in self.OUTPUT_MARKERS):
            return self.load_output_file(path)
        self.show_problem(self._what_this_file_is(path, text))
        return False

    # What a Gaussian cube says about itself on its first two lines.
    CUBE_MARKERS = ("Cube data generated by", "GAUSSIAN CUBE")

    def is_cube(self, path: str, text: str) -> bool:
        """A Gaussian cube, which this window draws in the HOMO and LUMO window.

        Recognised here rather than in each loader, because a cube can be
        offered to every entry that takes a file and none of them may accept it
        as a document: it has no banner, no run and no orbital energies.
        """
        if os.path.splitext(path)[1].lower() == ".cube":
            return True
        return any(marker in text[:400] for marker in self.CUBE_MARKERS)

    def _what_this_file_is(self, path: str, text: str) -> str:
        """The refusal, naming what the file actually holds."""
        name = os.path.basename(path)
        if self.is_cube(path, text):
            # A cube is a file this app reads, but not as a geometry or an
            # output: its orbitals are drawn in the HOMO and LUMO window, from
            # the run they belong to. Calling it "text" was the app refusing a
            # file it understands.
            return (
                f"{name} is an ORCA cube: a grid of orbital values, not a "
                "geometry or an output. Cubes are drawn in the HOMO and LUMO "
                "window, which reads the run's own cube for each orbital "
                "(Job > Output, then Orbitals)."
            )
        head = " ".join(text.split()[:6])[:80]
        kind = "empty" if not text.strip() else "text"
        return (
            f"{name} is {kind}, not an ORCA output, a run record or a geometry: "
            f"there is no ORCA banner, no chain or logP record header and no "
            f"coordinate block in it. It starts: \"{head}\"."
        )

    def load_geometry_file(self, path: str) -> bool:
        """Read .xyz, .mol, .sdf or .pdb, choosing the extension's reader."""
        extension = os.path.splitext(path)[1].lower()
        if extension not in self.GEOMETRY_EXTENSIONS:
            # An output or a record handed to a geometry path: open it as what
            # it is rather than refusing it.
            return self.open_any(path)
        if extension in (".mol", ".sdf", ".sd"):
            return self.load_mol_file(path)
        if extension in (".pdb", ".ent"):
            return self.load_pdb_file(path)
        return self.load_xyz_file(path)

    def load_pdb_file(self, path: str, skip_waters: bool = False) -> bool:
        """A PDB file: the atoms, their residues, and the bonds it states."""
        try:
            models = read_pdb_file(path, skip_waters=skip_waters)
        except GeometryError as error:
            self.show_problem(str(error))
            return False
        if not models:
            self.show_problem(
                f"{path} holds no readable atoms. A PDB needs ATOM or HETATM "
                "records with an element in columns 77-78 or an atom name the "
                "element can be read from, and three coordinates in columns "
                "31-54."
            )
            return False
        index = 0
        model = models[0]
        if len(models) > 1:
            chosen = self.choose_record(path, models)
            if chosen is None:
                return False
            index, model = chosen
        if model.waters and not skip_waters and self.ask_keep_waters(model):
            self.log_view.appendPlainText(
                "--- the waters were kept, as they were when the question was "
                "asked."
            )
        elif model.waters and not skip_waters:
            return self.load_pdb_file(path, skip_waters=True)
        self.folder = os.path.dirname(os.path.abspath(path)) or self.folder
        self.parent_folder = self.folder
        self.settings.set_last_directory(self.folder)
        self.set_atoms(list(model.atoms), os.path.basename(path),
                       model.bond_list, model.labels)
        self.log_view.appendPlainText(
            f"--- PDB, model {index + 1} of {len(models)}: {model.atom_count} "
            f"atoms, {len(model.bond_list)} bonds"
            + (" from CONECT" if model.from_conect else " perceived later")
            + (f", {model.waters} water atoms" if model.waters else "")
        )
        for note in model.notes:
            self.log_view.appendPlainText(f"--- {note}")
        if model.from_conect:
            self.log_view.appendPlainText(
                "--- CONECT states which atoms are bonded, not the bond orders, "
                "so every bond is single here. ORCA works the orders out itself."
            )
        return True

    # ------------------------------------------------------------------
    # a finished ORCA output, opened
    # ------------------------------------------------------------------
    # What an ORCA output carries and a geometry file does not. A file with
    # none of these is refused rather than shown as an empty run.
    # Every Open uses the one filter above, so the dialog and the dispatch that
    # opens whatever the file is agree by construction.
    OUTPUT_DIALOG_FILTER = OPEN_FILTER

    OUTPUT_MARKERS = (
        "O   R   C   A",
        "ORCA TERMINATED NORMALLY",
        "CARTESIAN COORDINATES (ANGSTROEM)",
        "ORCA INPUT",
    )

    def open_output_dialog(self) -> None:
        start = self.folder or self.settings.last_directory() or os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self, "Open an output", start, self.OUTPUT_DIALOG_FILTER
        )
        if path:
            self.load_output_file(path)

    def load_output_file(self, path: str) -> bool:
        """Read a finished .out and make the window describe it, as a run does."""
        extension = os.path.splitext(path)[1].lower()
        if extension in (".xyz", ".mol", ".sdf", ".sd", ".pdb", ".ent"):
            self.show_problem(
                f"{os.path.basename(path)} is a geometry file, not an ORCA "
                "output. Use File > Open… to load it."
            )
            return False
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError as error:
            self.show_problem(f"{path} could not be read: {error}")
            return False
        if self.is_cube(path, text):
            # Before anything is read into the window: a cube is not an output,
            # and an empty document with every field "not reported" is worse
            # than a refusal.
            self.show_problem(self._what_this_file_is(path, text))
            return False
        if chain_record_module.is_chain_record(text):
            return self.load_chain_record(path, text)
        if logp_record_module.is_logp_record(text):
            return self.load_logp_record(path, text)
        if not any(marker in text for marker in self.OUTPUT_MARKERS):
            self.show_problem(
                f"{os.path.basename(path)} does not look like an ORCA output: "
                "there is no ORCA banner, input echo or CARTESIAN COORDINATES "
                "block in it. If it is a geometry, use File > Open… instead."
            )
            return False

        self._last_result = RunResult(
            executable="", input_path="", exit_code=None,
            exit_status="opened from a file", stopped_by_user=False,
            elapsed_seconds=0.0, output_text=text, log_path=path,
        )
        self._output_path = path
        self._report_files = [path] if os.path.exists(path) else []
        self._snapshot_report_header(os.path.splitext(os.path.basename(path))[0])
        self.folder = os.path.dirname(os.path.abspath(path)) or self.folder
        self.parent_folder = self.folder
        self.settings.set_last_directory(self.folder)

        # The opened file lands in the same view a run's files do: its own
        # summary, its own rows, its own pictures, and the chooser showing it.
        self.set_file_entries([{
            "label": os.path.basename(path),
            "kind": "file",
            "path": path,
            "text": text,
            "job": job_key_from_output(text),
            "end_line": f"Read from {os.path.basename(path)}.",
            "header": self._file_header(path, ""),
        }])
        self.log_view.clear()
        self.log_view.appendPlainText(
            f"--- read {path}\n--- this is the output the window is describing; "
            "Job > Output analysis works from it."
        )
        self.log_view.appendPlainText(text)
        self.state_label.setText("Output opened")
        self._fill_atoms_from_output(text, os.path.basename(path))
        self._update_analysis_actions()
        self._remember_output(path)
        return True

    def load_chain_record(self, path: str, text: str) -> bool:
        """A finished chain's record: the whole chain, and every file it names.

        The record is the chain's own account of itself, so opening it rebuilds
        the view a finished chain leaves behind: the whole chain first in the
        chooser, then one entry per step file that is still beside the record.
        A file the record names but that is gone gets its own entry saying so,
        rather than the open failing.
        """
        record = chain_record_module.parse_chain_record(text)
        folder = os.path.dirname(os.path.abspath(path)) or self.folder
        entries = [{"label": "Whole chain", "kind": "aggregate"}]
        files = [path]
        step_texts: list[tuple[str, str]] = []
        for step in record.steps:
            name = step.output_name
            output_path = os.path.join(folder, name) if name else ""
            step_text = ""
            if output_path and os.path.exists(output_path):
                try:
                    with open(output_path, "r", encoding="utf-8",
                              errors="replace") as handle:
                        step_text = handle.read()
                except OSError:
                    step_text = ""
            step_texts.append((step.label, step_text))
            missing = not step_text
            label = f"{step.number}. {step.label}"
            entry = {
                "label": f"{label} (missing)" if missing else label,
                "kind": "file",
                "path": output_path,
                "input": (os.path.join(folder, step.input_name)
                          if step.input_name else ""),
                "text": step_text,
                "job": job_key_from_output(step_text) if step_text else "",
                "end_line": (
                    f"The chain record lists {name or 'this step'}, and it is "
                    f"not in {folder}." if missing else
                    f"Step {step.number} of {len(record.steps)} of the chain, "
                    f"read from {name}."
                ),
                "header": self._file_header(output_path, step.label),
            }
            if missing:
                entry["missing"] = True
                entry["missing_name"] = name or "this step"
            else:
                files.append(output_path)
            entries.append(entry)

        spectrum_text = step_texts[-1][1] if step_texts else ""
        spectrum_key = ""
        for key, label in ESD_CHAIN_SPECTRUM_LABELS.items():
            if label == record.spectrum:
                spectrum_key = ESD_CHAIN_SPECTRA[key][0]
                break
        if not spectrum_key and spectrum_text:
            spectrum_key = job_key_from_output(spectrum_text)
        if spectrum_text and all(found for _label, found in step_texts):
            # Every step file is here, so the chain reads exactly as it did
            # when it finished, per-step rows and all.
            spectrum_path = ""
            if record.steps:
                spectrum_path = os.path.join(folder, record.steps[-1].output_name)
            rows, block, block_label = chain_results(
                step_texts[:-1], spectrum_key, spectrum_text,
                self._record_files(record),
                spectrum_file=self._spectrum_beside(spectrum_text, spectrum_path),
            )
        else:
            # Something the record names is gone: show the numbers it wrote
            # down rather than a chain with holes in it.
            rows, block, block_label = list(record.rows), "", ""
            missing = [step.label for step, (_label, found)
                       in zip(record.steps, step_texts) if not found]
            if missing:
                block = ("Files missing beside the record: " + ", ".join(missing)
                         + "\nThese are the numbers the chain wrote down when it "
                           "finished.")
                block_label = "What the record holds"

        summary = orca_parser.summarize(spectrum_text)
        end_line = f"Read from {os.path.basename(path)}."
        if record.spectrum:
            end_line += f" {record.spectrum}"
        if record.level:
            end_line += f" at {record.level}."
        self._last_result = RunResult(
            executable="", input_path="", exit_code=None,
            exit_status="a chain record, opened", stopped_by_user=False,
            elapsed_seconds=0.0, output_text=spectrum_text, log_path=path,
        )
        self._output_path = path
        self.folder = folder
        self.settings.set_last_directory(folder)
        self._report_files = files
        self._snapshot_report_header(os.path.splitext(os.path.basename(path))[0])
        aggregate = {
            "summary": summary, "end_line": end_line, "rows": rows,
            "block": block, "block_label": block_label,
            "result": self._last_result, "path": path, "files": files,
            "header": dict(self._report_header), "record": record,
        }
        if not spectrum_text:
            aggregate["problem"] = (
                "The spectrum output is not beside the record, so this is what "
                "the chain wrote down when it finished, not a fresh read of it."
            )
        self.set_file_entries(entries, aggregate)
        self.log_view.clear()
        self.log_view.appendPlainText(
            f"--- read {path}\n--- the chain record: {len(record.steps)} steps, "
            f"{len(files) - 1} of their files beside it."
        )
        self.log_view.appendPlainText(text)
        self.state_label.setText("Chain opened")
        self._fill_atoms_from_output(spectrum_text, os.path.basename(path))
        self._update_analysis_actions()
        self._remember_output(path)
        return True

    def load_logp_record(self, path: str, text: str) -> bool:
        """The octanol/water pair's record: both outputs, and the logP arithmetic.

        Same rules as the chain record: the pair first in the chooser, one entry
        per solvent output, and a file the record names but that is gone gets an
        entry saying so. When an output is missing the numbers come from the
        record, which wrote them down when the pair finished.
        """
        record = logp_record_module.parse_logp_record(text)
        folder = os.path.dirname(os.path.abspath(path)) or self.folder
        pairs = [
            ("1. 1-octanol", record.octanol_out),
            ("2. water", record.water_out),
        ]
        entries = [{"label": "Whole pair", "kind": "aggregate"}]
        files = [path]
        texts: dict[str, str] = {}
        for label, name in pairs:
            output_path = os.path.join(folder, name) if name else ""
            found = ""
            if output_path and os.path.exists(output_path):
                try:
                    with open(output_path, "r", encoding="utf-8",
                              errors="replace") as handle:
                        found = handle.read()
                except OSError:
                    found = ""
            texts[name] = found
            missing = not found
            entry = {
                "label": f"{label} (missing)" if missing else label,
                "kind": "file",
                "path": output_path,
                "input": "",
                "text": found,
                "job": job_key_from_output(found) if found else "",
                "end_line": (
                    f"The logP record lists {name or 'this output'}, and it is "
                    f"not in {folder}." if missing else
                    f"Read from {name}."
                ),
                "header": self._file_header(output_path, label),
            }
            if missing:
                entry["missing"] = True
                entry["missing_name"] = name or "this output"
            else:
                files.append(output_path)
            entries.append(entry)

        octanol_text = texts.get(record.octanol_out, "")
        water_text = texts.get(record.water_out, "")
        if octanol_text and water_text:
            rows, block, block_label = logp_results(
                octanol_text, water_text, record.method, record.basis
            )
        else:
            rows, block, block_label = self._logp_rows_from_record(record)
        summary = orca_parser.summarize(octanol_text or water_text)
        end_line = f"Read from {os.path.basename(path)}."
        if record.molecule:
            end_line += f" {record.molecule}"
        self._last_result = RunResult(
            executable="", input_path="", exit_code=None,
            exit_status="a logP record, opened", stopped_by_user=False,
            elapsed_seconds=0.0, output_text=octanol_text or water_text,
            log_path=path,
        )
        self._output_path = path
        self.folder = folder
        self.settings.set_last_directory(folder)
        self._report_files = files
        self._snapshot_report_header(os.path.splitext(os.path.basename(path))[0])
        aggregate = {
            "summary": summary, "end_line": end_line, "rows": rows,
            "block": block, "block_label": block_label,
            "result": self._last_result, "path": path, "files": files,
            "header": dict(self._report_header), "record": record,
        }
        if not (octanol_text and water_text):
            aggregate["problem"] = (
                "One of the two solvent outputs is not beside the record, so "
                "this is the arithmetic the pair wrote down, not a fresh read "
                "of both files."
            )
        self.set_file_entries(entries, aggregate)
        self.log_view.clear()
        self.log_view.appendPlainText(
            f"--- read {path}\n--- the logP record: 2 outputs, "
            f"{len(files) - 1} of them beside it."
        )
        self.log_view.appendPlainText(text)
        self.state_label.setText("logP opened")
        self._update_analysis_actions()
        self._remember_output(path)
        return True

    def _logp_rows_from_record(self, record):
        """The pair's rows from the numbers the record wrote down."""
        result = logp_from_gibbs(record.g_octanol, record.g_water)
        rows: list[tuple[str, str | None]] = [
            ("Gibbs energy, 1-octanol",
             None if result.g_octanol is None else f"{result.g_octanol:.8f} Eh"),
            ("Gibbs energy, water",
             None if result.g_water is None else f"{result.g_water:.8f} Eh"),
        ]
        if result.logp is None:
            rows.append(("Transfer dG (octanol - water)", None))
            rows.append(("logP (computed estimate)", None))
            rows.append(("Why no logP", result.reason))
            return rows, "", ""
        rows.append((
            "Transfer dG (octanol - water)",
            f"{result.delta_eh:+.8f} Eh = {result.delta_kcal:+.4f} kcal/mol",
        ))
        rows.append(("logP (computed estimate)", f"{result.logp:+.2f}"))
        rows.append((
            "What it rests on",
            f"{record.level or 'the level in the record'}, "
            f"{record.molecule or 'the molecule'}. A computed estimate, not a "
            "measured partition coefficient.",
        ))
        block = "\n".join([
            f"Gibbs energy, 1-octanol   {result.g_octanol:18.8f} Eh"
            f"   ({record.octanol_out})",
            f"Gibbs energy, water       {result.g_water:18.8f} Eh"
            f"   ({record.water_out})",
            f"dG = G(octanol) - G(water) = {result.delta_eh:+.8f} Eh",
            f"   = {result.delta_eh:+.8f} x {LOGP_KCAL_PER_EH} "
            f"= {result.delta_kcal:+.4f} kcal/mol",
            f"logP = -dG / (2.303 RT) = -({result.delta_kcal:+.4f}) / "
            f"{LOGP_2_303_RT} = {result.logp:+.2f}",
        ])
        return rows, block, "The arithmetic, from the record"

    def _record_files(self, record) -> list[tuple[str, str]]:
        """The files the record names, in the order the chain wrote them."""
        files: list[tuple[str, str]] = []
        for step in record.steps:
            for what, name in (("input", step.input_name),
                               ("output", step.output_name),
                               ("Hessian", step.hessian_name)):
                if name:
                    files.append((f"step {step.number} {what}", name))
        return files

    def _show_run_geometry(self, text: str, label: str = ""):
        """Draw the geometry the run ended with, matched to the one it started from.

        The atom table is the run's own input geometry, so its element sequence
        is what a final geometry has to agree with. A block that does not is
        another molecule's (an ESD file prints a fragment too), and drawing it
        would show one atom where the run had twelve: the pane then says why
        instead. Returns the atoms drawn, or None.
        """
        expected = [atom.symbol for atom in self.atoms] or None
        atoms, problem = orca_parser.pick_run_geometry(text or "", expected)
        if atoms:
            declared = orca_parser.parse_atom_count(text or "")
            if declared is not None and len(atoms) != declared:
                # A partial read of a coordinate block draws part of a molecule
                # and builds a job that cannot start from it, so it is said
                # rather than shown.
                self.structure.set_run_problem(
                    f"The output says the run had {declared} atoms, but only "
                    f"{len(atoms)} could be read from its coordinate block. The "
                    "geometry is not drawn and no job is built from it: "
                    "the file needs reading again."
                )
                return None
            if not self.atoms:
                # Nothing was loaded, so the table would read "0 atoms" beside a
                # drawn molecule. It gets the same atoms the pane draws, named
                # as the output they came from, so the two always agree.
                self.set_atoms(list(atoms), label or "the run's output")
            else:
                self.follow_the_run_geometry(list(atoms), label)
            self.structure.set_run_geometry(list(atoms), label)
            if problem:
                # The output is about another molecule than the table held. It
                # is what he opened, so it is drawn, but the pane says which
                # molecule it is: a table that quietly becomes a different one
                # is how the next job gets set up for the wrong molecule.
                self.structure.set_run_problem(problem)
                # The table is where he looks, so its own label carries the same
                # fact: the file he opened replaced the molecule that was there.
                held = _formula_text([symbol.capitalize()
                                      for symbol in (expected or [])])
                now = _formula_text([atom.symbol.capitalize() for atom in atoms])
                self.file_label.setText(
                    f"{label or 'the output'} (the output's molecule, {now}; "
                    f"the table held {held})"
                )
                self.file_label.setToolTip(
                    problem + " Go back to the file as it is restores the file "
                    "you opened."
                )
            self.show_structure_page()
            return list(atoms)
        if problem:
            self.structure.set_run_problem(problem)
        return None

    def follow_the_run_geometry(self, atoms, label: str) -> None:
        """The table follows the geometry the run ended on, named as its source.

        Pressing Run again is how a frequency job is started, and the picture in
        front of him then has to be the geometry that job starts from: after an
        optimisation the starting geometry is the wrong answer, and it looks
        right because the pane showed the optimised one. So the table takes the
        run's geometry, the label above it names the output it came from, and
        the input pane's own comment names the same file.

        The file he opened is not thrown away. The 3D pane keeps it behind its
        "Loaded geometry" button, and "Go back to the file as it is" puts the
        table, the label and the pane back to the file exactly as it was.
        """
        name = label or "the run's output"
        self.atoms = list(atoms)
        self.bonds = ()
        self.atom_labels = ()
        self.source_name = name
        self.atom_model.set_atoms(self.atoms)
        self.atom_count_label.setText(f"{len(self.atoms)} atoms")
        self.file_label.setText(f"{name} (the geometry this run ended on)")
        self.file_label.setToolTip(
            "This run started from the geometry you loaded and ended on this "
            "one. The table, the picture and the next job all use it. "
            "Go back to the file as it is restores the file you opened."
        )
        self.setWindowTitle(f"ORCA Workbench - {name}")
        self._refresh_preview()

    def show_mode_displacements(self, mode: int) -> None:
        """Draw one normal mode on the atoms, or say in one sentence why not.

        The vectors come from the NORMAL MODES block of the output whose table
        he picked the mode in, and they are the Cartesian displacements: ORCA
        prints them weighted by 1/sqrt(m_i), and the weight is undone here so an
        arrow is a real displacement and not a hydrogen-shaped exaggeration.
        """
        result = getattr(self, "_last_result", None)
        text = (result.output_text if result is not None else "") or ""
        modes = orca_parser.parse_normal_modes(text)
        if modes is None:
            self.structure.set_mode_problem(
                "This output has no NORMAL MODES block, so it does not say how "
                "the atoms move in each mode. Nothing is drawn."
            )
            return
        if not self.atoms:
            self.structure.set_mode_problem(
                "There is no geometry on screen for the arrows to sit on. Open "
                "the output's geometry first."
            )
            return
        if modes.atom_count != len(self.atoms):
            self.structure.set_mode_problem(
                f"This output's mode vectors are for {modes.atom_count} atoms and "
                f"the geometry on screen has {len(self.atoms)}. Nothing is drawn."
            )
            return
        symbols = [atom.symbol for atom in self.atoms]
        vectors, exact = orca_parser.cartesian_displacements(modes, mode, symbols)
        if vectors is None:
            self.structure.set_mode_problem(
                f"This output's NORMAL MODES block does not hold mode {mode} in "
                "full. Nothing is drawn."
            )
            return
        frequencies = orca_parser.parse_frequencies(text)
        value = None
        if frequencies is not None and 0 <= mode < len(frequencies.values):
            value = frequencies.values[mode]
        self.structure.show_mode(vectors, self._mode_caption(mode, value, exact))

    def _mode_caption(self, mode: int, value, exact: bool) -> str:
        """One sentence: which mode, what it is, and what the arrows measure."""
        if value is None:
            head = f"Mode {mode}."
        elif value < 0:
            head = (
                f"Mode {mode} at {value:.2f} cm**-1 is imaginary: this is the "
                "saddle's reaction coordinate, the direction the molecule comes "
                "apart along."
            )
        else:
            head = f"Mode {mode} at {value:.2f} cm**-1."
        if exact:
            how = ("Arrows are the Cartesian displacements, ORCA's 1/sqrt(m) "
                   "weighting removed; the longest is drawn about one and a "
                   "half times the molecule's size so it clears the atoms.")
        else:
            how = ("Arrows are the vectors as ORCA printed them, weighted by "
                   "1/sqrt(m), because a mass for one of these atoms is not "
                   "known here; the longest is drawn about one and a half times "
                   "the molecule's size.")
        return f"{head} {how}"

    def _fill_atoms_from_output(self, text: str, name: str) -> None:
        """Put the run's own geometry in the table, when the table is empty."""
        if self.atoms:
            return
        atoms = orca_parser.parse_cartesian_coordinates(text)
        if not atoms:
            return
        declared = orca_parser.parse_atom_count(text)
        if declared is not None and len(atoms) != declared:
            self.log_view.appendPlainText(
                f"--- the output says the run had {declared} atoms but only "
                f"{len(atoms)} could be read from its coordinate block, so the "
                "table is left empty."
            )
            return
        self.set_atoms(list(atoms), name)
        self.log_view.appendPlainText(
            f"--- the geometry this output used is in the atom table "
            f"({len(atoms)} atoms)."
        )

    # -- the recent runs list ------------------------------------------
    def _remember_output(self, path: str) -> None:
        target = os.path.abspath(path)
        recent = [item for item in self.settings.recent_outputs()
                  if os.path.abspath(item) != target]
        recent.insert(0, target)
        self.settings.set_recent_outputs(recent[:8])
        self._update_recent_menu()

    def _update_recent_menu(self) -> None:
        self.recent_menu.clear()
        recent = self.settings.recent_outputs()
        if not recent:
            empty = self.recent_menu.addAction("No outputs opened yet")
            empty.setEnabled(False)
            return
        for path in recent:
            exists = os.path.exists(path)
            name = os.path.basename(path) or path
            action = self.recent_menu.addAction(
                name if exists else f"{name} (missing)")
            action.setToolTip(path if exists else f"{path} is no longer there")
            if exists:
                action.triggered.connect(
                    lambda checked=False, target=path: self._open_recent(target))
            else:
                # A file that has gone does nothing when clicked, rather than
                # failing with an error about a path he may have deleted.
                action.setEnabled(False)
        self.recent_menu.addSeparator()
        clear = self.recent_menu.addAction("Clear the list")
        clear.triggered.connect(self._clear_recent)

    def _open_recent(self, path: str) -> None:
        if not os.path.exists(path):
            self.show_problem(
                f"{path} is no longer there, so it cannot be opened.")
            self._update_recent_menu()
            return
        self.load_output_file(path)

    def _clear_recent(self) -> None:
        self.settings.set_recent_outputs([])
        self._update_recent_menu()

    def ask_keep_waters(self, model: PdbModel) -> bool:
        """Whether to keep the water atoms; keeping them is the default."""
        answer = QMessageBox.question(
            self,
            "Waters in this file",
            f"{model.title.strip() or 'This file'} holds {model.waters} water "
            "atoms. Keep them?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        return answer == QMessageBox.StandardButton.Yes

    def load_mol_file(self, path: str) -> bool:
        """A molfile or an SD file: one molecule, or a choice of several."""
        try:
            records = read_mol_file(path)
        except (OSError, GeometryError) as error:
            self.show_problem(f"{path} could not be read: {error}")
            return False
        if not records:
            self.show_problem(f"{path} holds no molecules.")
            return False
        index = 0
        record = records[0]
        if len(records) > 1:
            chosen = self.choose_record(path, records)
            if chosen is None:
                return False
            index, record = chosen
        self.folder = os.path.dirname(os.path.abspath(path)) or self.folder
        self.parent_folder = self.folder
        self.settings.set_last_directory(self.folder)
        self.set_atoms(list(record.atoms), os.path.basename(path),
                       record.bond_list)
        self._apply_record(record, len(records), index)
        return True

    def choose_record(self, path: str,
                      records: list[MolRecord]) -> tuple[int, MolRecord] | None:
        """Ask which molecule of a multi-record file to load; None if cancelled."""
        items = [f"{number}. {record.describe()}"
                 for number, record in enumerate(records, start=1)]
        title, accepted = QInputDialog.getItem(
            self,
            "Which molecule?",
            f"{path} holds {len(records)} molecules. "
            "Choose the one to load:",
            items,
            0,
            False,
        )
        if not accepted:
            return None
        index = items.index(title)
        return index, records[index]

    def _apply_record(self, record: MolRecord, total: int, index: int = 0) -> None:
        """Say what the file stated, and set the charge it gave."""
        where = f"record {index + 1} of {total}" if total > 1 else "one record"
        self.log_view.appendPlainText(
            f"--- {record.version} molfile, {where}: {record.atom_count} atoms, "
            f"{record.bonds} bonds"
        )
        if record.charge is None:
            self.log_view.appendPlainText(
                "--- the file states no charge, so the charge box is unchanged."
            )
        else:
            self.charge_spin.setValue(max(-9, min(9, record.charge)))
            self.log_view.appendPlainText(
                f"--- charge {record.charge:+d} taken from the file's own charge "
                "records."
            )
        self.log_view.appendPlainText(
            "--- a molfile has no multiplicity, so the multiplicity box is "
            "unchanged; check it against the charge before running."
        )
        if record.flat:
            self.show_problem(
                "Every z in this file is 0, so it is a flat drawing rather than a "
                "3D structure. ORCA needs a geometry, not a drawing: run a "
                "geometry optimization (or fix the z values) before a single point."
            )
        if record.radicals:
            self.log_view.appendPlainText(
                f"--- the file marks {record.radicals} atom(s) as radical centres."
            )

    # ------------------------------------------------------------------
    # an ORCA input file, opened
    # ------------------------------------------------------------------
    def open_input_dialog(self) -> None:
        start = self.folder or self.settings.last_directory() or os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self, "Open ORCA input", start, OPEN_FILTER
        )
        if path:
            self.load_orca_input(path)

    def load_orca_input(self, path: str) -> bool:
        """Read an .inp, fill the form where it is clear, and report the rest."""
        try:
            data = orca_inp.read_input_file(path)
        except (OSError, GeometryError) as error:
            self.show_problem(f"{path} could not be read: {error}")
            return False
        mapping = orca_inp.map_to_form(data, JOB_TYPES)
        self.folder = os.path.dirname(os.path.abspath(path)) or self.folder
        self.parent_folder = self.folder
        self.settings.set_last_directory(self.folder)
        self.opened_input = data
        self.opened_mapping = mapping
        self.opened_path = path
        # A file he opens replaces whatever he had typed in the pane.
        self.preview_written = self.input_preview.toPlainText()
        self._editing = False
        self.edited_signature = None
        self._conflict_settled = None
        if data.coord.inline:
            self.set_atoms(list(data.coord.atoms), os.path.basename(path))
        else:
            self.file_label.setText(os.path.basename(path))
            self.setWindowTitle(f"ORCA Workbench - {os.path.basename(path)}")
        self._fill_from_mapping(mapping)
        self.opened_signature = self._signature()
        self._update_opened_controls()
        self.log_view.clear()
        self.log_view.appendPlainText(f"--- opened {path}")
        for item in mapping.recognised:
            self.log_view.appendPlainText(f"--- recognised: {item}")
        for item in mapping.not_mapped:
            self.log_view.appendPlainText(f"--- not carried: {item}")
        self.log_view.appendPlainText(
            "--- Run writes your file out unchanged until you edit the form."
        )
        self.show_input_dialog()
        self._refresh_preview()
        return True

    def _fill_from_mapping(self, mapping) -> None:
        """Put the mapped values into the form without firing needless work."""
        if mapping.job_key:
            index = self.job_box.findData(mapping.job_key)
            if index >= 0:
                self.job_box.setCurrentIndex(index)
        if mapping.method:
            set_combo_text(self.method_box, mapping.method)
        if mapping.basis:
            set_combo_text(self.basis_box, mapping.basis)
        self.extra_edit.setText(mapping.extra)
        if mapping.charge is not None:
            self.charge_spin.setValue(max(-9, min(9, mapping.charge)))
        if mapping.multiplicity is not None:
            self.mult_spin.setValue(max(1, min(9, mapping.multiplicity)))

    def _signature(self) -> str | None:
        """The input text the form would write now, or None if it cannot."""
        try:
            return self.build_input_text()
        except InputError:
            return None

    def form_changed(self) -> bool:
        """True when the form no longer says what the opened file said."""
        if self.opened_input is None:
            return True
        return self._signature() != self.opened_signature

    def using_opened_input(self) -> bool:
        """True when Run will write the opened file out byte for byte."""
        return (self.opened_input is not None and not self.form_changed()
                and not self.preview_edited())

    def _update_opened_controls(self) -> None:
        opened = self.opened_input is not None
        edited = self.preview_edited()
        self.show_input_button.setVisible(opened)
        self.restore_button.setVisible(opened and (self.form_changed() or edited))
        self.rebuild_button.setVisible(edited)

    def show_input_dialog(self) -> None:
        if self.opened_input is None:
            return
        mapping = self.opened_mapping
        dialog = InputFileDialog(
            self.opened_path,
            self.opened_input.text,
            mapping.recognised if mapping else (),
            mapping.not_mapped if mapping else (),
            self,
        )
        dialog.exec()

    def restore_opened_input(self) -> None:
        """Put the form back to what the file said, so Run uses it unchanged."""
        if self.opened_input is None or self.opened_mapping is None:
            return
        # Whatever he typed in the pane goes with it: this button is the way
        # back to the file, and the file is what it puts there.
        self.preview_written = self.input_preview.toPlainText()
        self._editing = False
        self.edited_signature = None
        self._conflict_settled = None
        self._fill_from_mapping(self.opened_mapping)
        if self.opened_input.coord.inline:
            self.set_atoms(list(self.opened_input.coord.atoms),
                           os.path.basename(self.opened_path))
        self._update_opened_controls()
        self._refresh_preview()

    def load_xyz_file(self, path: str) -> bool:
        try:
            atoms = read_xyz_file(path)
        except (OSError, GeometryError) as error:
            self.show_problem(f"{path} could not be read: {error}")
            return False
        self.folder = os.path.dirname(os.path.abspath(path)) or self.folder
        self.parent_folder = self.folder
        self.settings.set_last_directory(self.folder)
        self.set_atoms(atoms, os.path.basename(path))
        return True

    def _update_insert_actions(self) -> None:
        """SMILES needs Avogadro, and says so when it is not there."""
        connected = self.avogadro_bridge.is_connected()
        for action, label in ((self.smiles_action, "SMILES"),):
            action.setEnabled(connected)
            action.setToolTip(
                f"Turn a {label} string into a 3D molecule with Avogadro."
                if connected else
                f"{label} needs Avogadro: it is what turns a {label} string into "
                "a structure. Connect it in the 3D view first."
            )

    def insert_molecule_dialog(self) -> None:
        dialog = TextInputDialog(
            "Molecule by name",
            "A chemical name, as PubChem knows it: a common name, a systematic "
            "name, or a synonym. The 3D structure comes from PubChem.",
            "caffeine",
            self,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        name = dialog.text()
        if not name:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found = pubchem.fetch_by_name(name)
        except pubchem.PubchemError as error:
            QApplication.restoreOverrideCursor()
            self.show_problem(error.message)
            self.log_view.appendPlainText(f"--- PubChem, \"{name}\": {error.message}")
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
        records = list(found.records)
        index = 0
        record = records[0]
        if len(records) > 1:
            chosen = self.choose_record(found.source_line, records)
            if chosen is None:
                return
            index, record = chosen
        self.set_atoms(list(record.atoms), f"{name} (PubChem CID {found.cid})",
                       record.bond_list)
        self._apply_record(record, len(records), index)
        self.log_view.appendPlainText(
            f"--- loaded {name} from {found.source_line}: {record.atom_count} atoms, "
            f"{record.bonds} bonds, {record.version}"
        )
        self.state_label.setText("Ready")

    def insert_string_dialog(self, fmt: str, label: str) -> None:
        if not self.avogadro_bridge.is_connected():
            self.show_problem(
                f"{label} needs Avogadro. It is what turns a {label} string into a "
                "structure, and it is not connected: press Open Avogadro in the 3D "
                "view, then try again."
            )
            return
        dialog = TextInputDialog(
            f"{label} to a 3D molecule",
            f"The {label} string. Avogadro reads it and adds the hydrogens and the "
            "3D geometry, and the window says what came back so a mistyped string "
            "is visible.",
            "CCO",
            self,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        text = dialog.text()
        if not text:
            return
        self.log_view.appendPlainText(f"--- {label}: {text}")
        self.avogadro_bridge.insert_string(text, fmt, text)

    def _on_inserted(self, atoms: list[Atom], message: str,
                     short_name: str = "") -> None:
        self.set_atoms(list(atoms), short_name or "from Avogadro")
        self.log_view.appendPlainText(f"--- {message}")
        self.state_label.setText("Ready")

    def show_structure_page(self) -> None:
        """The geometry just loaded is on the 3D structure page, in front.

        The Avogadro page is a separate program's picture of the same molecule
        and sits empty until Avogadro is started. Leaving the user looking at
        it after a geometry arrives reads as the 3D view being broken, which is
        exactly what happened: the molecule was drawn one tab behind an empty
        page headed "3D view - Avogadro 2". A picture already there is his to
        keep, so that page is left alone when it has one.
        """
        tabs = getattr(self, "view_tabs", None)
        if tabs is None:
            return
        if tabs.currentWidget() is self.structure:
            return
        if self.avogadro.has_picture():
            return
        tabs.setCurrentWidget(self.structure)

    def paste_geometry_dialog(self) -> None:
        dialog = PasteGeometryDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            atoms = parse_geometry(dialog.geometry_text())
        except GeometryError as error:
            self.show_problem(str(error))
            return
        self.set_atoms(atoms, "pasted geometry")

    def set_atoms(self, atoms: list[Atom], source_name: str,
                  bonds: tuple[tuple[int, int, int], ...] | None = None,
                  labels: tuple = ()) -> None:
        if self.opened_input is not None and source_name != os.path.basename(
                self.opened_path):
            # A different file: the opened input no longer describes the job.
            self.opened_input = None
            self.opened_mapping = None
            self.opened_signature = None
            self.opened_path = ""
            self._update_opened_controls()
        self.atoms = list(atoms)
        self.bonds = tuple(bonds or ())
        self.atom_labels = tuple(labels or ())
        self.source_name = source_name
        self.atom_model.set_atoms(self.atoms)
        self.structure.set_geometry(self.atoms, self.bonds, source_name)
        self.show_structure_page()
        self.atom_count_label.setText(f"{len(self.atoms)} atoms")
        self.file_label.setText(source_name)
        self.setWindowTitle(f"ORCA Workbench - {source_name}")
        self._hide_banner()
        self._refresh_preview()

    def choose_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Folder to run in", self.folder or os.getcwd()
        )
        if folder:
            self.folder = folder
            self.parent_folder = folder
            self.settings.set_last_directory(folder)
            self._refresh_preview()
            # Say it while he is choosing, not after the job has died.
            self.warn_about_run_folder()

    # ------------------------------------------------------------------
    # the job
    # ------------------------------------------------------------------
    def current_job_type(self):
        return job_type(self.job_box.currentData())

    def _hessian_row(self, provenance: str, what: str):
        """A file box for a Hessian, saying which job type produces it."""
        edit = QLineEdit()
        edit.setPlaceholderText(provenance)
        edit.setToolTip(
            f"Path to {what}. {provenance[0].upper()}{provenance[1:]}. "
            "The window checks the file is there, is an ORCA Hessian and has "
            "this geometry's atom count; it cannot check which geometry, "
            "method and basis wrote it."
        )
        choose = QPushButton("Choose…")
        choose.clicked.connect(lambda: self._choose_hessian(edit, what))
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addWidget(edit, 1)
        row_layout.addWidget(choose)
        return edit, row

    def _choose_hessian(self, edit: QLineEdit, what: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, f"Choose {what}", self.folder or "", "Hessian files (*.hess);;All files (*)"
        )
        if path:
            edit.setText(path)

    def current_options(self) -> JobOptions:
        nuclei = [part.strip() for part in self.nuclei_edit.text().split(";")]
        return JobOptions(
            scan_coordinate=self.scan_edit.text(),
            irc_direction=self.irc_box.currentText(),
            roots=self.roots_spin.value(),
            excited_root=self.root_spin.value(),
            nuclei=[part for part in nuclei if part],
            hessian=self.hessian_check.isChecked(),
            cores=self.cores_spin.value(),
            maxcore=maxcore_for(self.cores_spin.value()),
            multiscale=self.multiscale_on(),
            qm_atoms=self.atom_model.qm_indices(),
            oniom_low_level=self.oniom_level_box.currentData(),
            oniom_custom_method=self.oniom_method_edit.text(),
            oniom_custom_basis=self.oniom_basis_edit.text(),
            total_charge=self.total_charge_spin.value(),
            total_multiplicity=self.total_mult_spin.value(),
            gs_hessian=self.gs_hessian_edit.text(),
            es_hessian=self.es_hessian_edit.text(),
            ts_hessian=self.ts_hessian_edit.text(),
            isc_i_hessian=self.isc_i_hessian_edit.text(),
            isc_f_hessian=self.isc_f_hessian_edit.text(),
            dele=self.dele_edit.text(),
            socme_re=self.socme_re_edit.text(),
            socme_im=self.socme_im_edit.text(),
            doht=self.doht_check.isChecked(),
        )

    def multiscale_on(self) -> bool:
        """True when this job runs on the QM/XTB (ONIOM2) potential."""
        return (self.multiscale_check.isChecked()
                or self.current_job_type().key == "oniom2")

    def _update_layer_label(self) -> None:
        marked = len(self.atom_model.qm_indices())
        total = len(self.atoms)
        if not total:
            text = "no geometry loaded"
        elif not marked:
            text = f"none of {total} atoms marked"
        elif marked == total:
            text = f"all {total} atoms, nothing left to the low level"
        else:
            text = f"{marked} of {total} atoms"
        self.qm_layer_label.setText(text)

    def _update_job_fields(self, *_args) -> None:
        if getattr(self, "_updating_fields", False):
            return
        self._updating_fields = True
        try:
            job = self.current_job_type()
            # The multiscale switch is offered for every job type, because the
            # partition and the run type are independent in ORCA.
            multiscale = job.key == "oniom2" or self.multiscale_check.isChecked()
            if job.key == "oniom2" and not self.multiscale_check.isChecked():
                self.multiscale_check.setChecked(True)
            self.multiscale_check.setEnabled(job.key != "oniom2")
            for name, row in self._extra_rows.items():
                if name in ("multiscale", "qm_atoms", "oniom_level", "oniom_totals"):
                    continue
                row.setVisible(name in job.needs)
            self._extra_rows["multiscale"].setVisible(True)
            for name in ("qm_atoms", "oniom_level", "oniom_totals"):
                self._extra_rows[name].setVisible(multiscale)
            # The chain asks for the same two numbers the ISC entry does, and
            # only when it ends with ISC.
            if job.key == "esd_chain" and self.esd_spectrum_box.currentData() == "isc":
                for name in ("dele", "socme"):
                    self._extra_rows[name].setVisible(True)
            custom = self.oniom_level_box.currentData() == "custom"
            self.oniom_method_edit.setEnabled(custom)
            self.oniom_basis_edit.setEnabled(custom)
            # A partition job writes two files, so the pane is not the file
            # here: it shows both, and it is not editable.
            two_files = job.key in ("logp", "esd_chain")
            self.input_preview.setReadOnly(two_files)
            if two_files and self.preview_edited():
                self.rebuild_from_form()
        finally:
            self._updating_fields = False
        self._update_layer_label()
        note = job.note or ""
        self.job_note.setText(note)
        self.job_note.setVisible(bool(note))
        self._refresh_preview()

    def current_job(self) -> SinglePointJob:
        return SinglePointJob(
            method=self.method_box.currentText(),
            basis=self.basis_box.currentText(),
            charge=self.charge_spin.value(),
            multiplicity=self.mult_spin.value(),
            extra_keywords=self.extra_edit.text(),
            atoms=list(self.atoms),
        )

    def charge_suffix(self) -> str:
        """What the charge adds to the log name: nothing, _cat, _an, _q+2."""
        charge = int(self.charge_spin.value())
        if charge == 0:
            return ""
        if charge == 1:
            return "_cat"
        if charge == -1:
            return "_an"
        return f"_q{charge:+d}"

    def free_pair(self, folder: str, base: str) -> tuple[str, str, bool]:
        """The first input/log pair in `folder` that is free, numbered if needed.

        The two names always carry the same number, so a run's input and its
        output stay together and neither one replaces a file that is there.
        """
        for index in (None, *range(2, 1000)):
            tail = "" if index is None else f"_{index}"
            input_name = f"{base}{tail}.inp"
            log_name = f"{base}{tail}.out"
            if (not os.path.exists(os.path.join(folder, input_name))
                    and not os.path.exists(os.path.join(folder, log_name))):
                return input_name, log_name, index is not None
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return (f"{base}_{stamp}.inp", f"{base}_{stamp}.out", True)

    def free_text_name(self, folder: str, base: str) -> str:
        """The first free .txt name for a result, numbered rather than replaced."""
        for index in (None, *range(2, 1000)):
            tail = "" if index is None else f"_{index}"
            name = f"{base}{tail}.txt"
            if not os.path.exists(os.path.join(folder, name)):
                return name
        return f"{base}_{time.strftime('%Y%m%d-%H%M%S')}.txt"

    def new_run_folder(self) -> str:
        """A folder of this run's own, under the run folder, dated and timed.

        Repeated attempts at one job stop piling numbered files into a single
        directory: each run writes into its own folder, named with the date and
        time it started, and the run folder setting stays the parent. Nothing
        already written is ever replaced.
        """
        parent = self.parent_folder or self.folder or os.getcwd()
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        candidate = os.path.join(parent, stamp)
        index = 2
        while os.path.exists(candidate):
            candidate = os.path.join(parent, f"{stamp}_{index}")
            index += 1
        try:
            os.makedirs(candidate, exist_ok=True)
        except OSError:
            # A folder that cannot be made leaves the run in the run folder,
            # where free_pair still refuses to replace anything.
            return parent
        self.folder = candidate
        return candidate

    def input_base(self) -> str:
        """The name this job's input and log share, without the extension."""
        stem = safe_stem(os.path.splitext(self.source_name)[0]) if self.source_name else "job"
        if not self.atoms:
            stem = "job"
        suffix = "sp" if self.job_box.currentData() == "single_point" else str(
            self.job_box.currentData()
        )
        # The charge is in both names, so the neutral, the cation and the anion
        # of one input cannot overwrite each other, and ORCA's own output file,
        # which takes its name from the input, carries the charge too.
        return f"{stem}_{suffix}{self.charge_suffix()}"

    def job_paths(self) -> tuple[str, str, str]:
        folder = self.folder or self.settings.last_directory() or os.getcwd()
        base = self.input_base()
        input_name, log_name, taken = self.free_pair(folder, base)
        self.log_name_plain = f"{base}.inp"
        self.log_name_taken = taken
        return (
            folder,
            os.path.join(folder, input_name),
            os.path.join(folder, log_name),
        )

    def build_input_text(self, job: SinglePointJob | None = None) -> str:
        """The input file for the form as it stands, or an InputError."""
        job = job or self.current_job()
        kind = self.current_job_type()
        # The comment is this window's own text, so a file name with an accent
        # in it must not be able to make the input non-ASCII. The name is still
        # shown in full in the window itself.
        label = ascii_only(self.source_name or "no file")
        if kind.key == "esd_chain":
            # The chain's files, in the order they run, with the Hessian paths
            # the window fills in itself: he never picks one.
            spectrum = self.esd_spectrum_box.currentData()
            roles = esd_chain_roles(spectrum)
            stem = safe_stem(os.path.splitext(self.source_name)[0]) if self.source_name else "job"
            suffix = self.charge_suffix()
            options = self.current_options()
            total = len(roles) + 1
            hessian_paths: dict[str, str] = {}
            parts = []
            for number, role in enumerate(roles, start=1):
                name = f"{stem}_esd_{number}_{role}{suffix}"
                hessian_paths[role] = name + ".hess"
                text = esd_chain_step_input(
                    role, job.method, job.basis, job.extra_keywords, job.charge,
                    job.multiplicity, job.atoms, options,
                    comment=f"{ESD_CHAIN_STEP_LABELS[role]} - {label}",
                )
                parts.append(
                    f"# === step {number} of {total}: {ESD_CHAIN_STEP_LABELS[role]} ===\n{text}"
                )
            spectrum_text = esd_chain_spectrum_input(
                spectrum, job.method, job.basis, job.extra_keywords, job.charge,
                job.multiplicity, job.atoms, options, hessian_paths,
                comment=f"{ESD_CHAIN_SPECTRUM_LABELS[spectrum]} - {label}",
            )
            parts.append(
                f"# === step {total} of {total}: "
                f"{ESD_CHAIN_SPECTRUM_LABELS[spectrum]} ===\n{spectrum_text}"
            )
            return "\n".join(parts)
        if kind.key == "logp":
            # Two files, not one: the pane shows both, each with its own header.
            parts = []
            for solvent, text in logp_inputs(
                job.method, job.basis, job.charge, job.multiplicity, job.atoms,
                job.extra_keywords, comment=f"{kind.label} - {label}",
                options=self.current_options(),
            ):
                parts.append(
                    f"# === {solvent}: this file is written and run on its own ===\n{text}"
                )
            return "\n".join(parts)
        return job_input_text(
            kind, job.method, job.basis, job.extra_keywords, job.charge,
            job.multiplicity, job.atoms, self.current_options(),
            comment=f"{kind.label} - {label}",
        )

    def preview_edited(self) -> bool:
        """True when the input pane holds text the window did not put there."""
        return self.input_preview.toPlainText() != self.preview_written

    def _write_preview(self, text: str) -> None:
        """Put the window's own text in the pane, not counting it as an edit."""
        self._writing_preview = True
        try:
            self.input_preview.setPlainText(text)
        finally:
            self._writing_preview = False
        self.preview_written = text

    def _on_preview_edited(self) -> None:
        """He typed in the input: from here it is his text, and Run writes it."""
        if self._writing_preview:
            return
        if not self.preview_edited():
            return
        if not self._editing:
            # What the form wrote when he started typing, so a change in the
            # form afterwards can be told apart from no change at all.
            self._editing = True
            self.edited_signature = self._signature()
            self._conflict_settled = None
        self._refresh_edited_preview()

    def _refresh_edited_preview(self) -> None:
        """The pane is his own text: say what it is, and judge the text itself."""
        self._update_opened_controls()
        self.preview_message.setToolTip("")
        problem = orca_inp.refusal_for_input_text(self.input_preview.toPlainText())
        if problem is not None:
            self._set_preview_message(problem, error=True)
            self.run_action.setEnabled(False)
            return
        if self._signature() != self.edited_signature:
            self._set_preview_message(
                "The form has changed since you edited the input, so the two no "
                "longer agree. Run writes your text as it stands; \"Rebuild from "
                "the form\" replaces it with the form's version.",
                error=True,
            )
        else:
            self._set_preview_message(
                "This is your own text: Run writes it exactly as it stands, and "
                "the form does not change it. \"Rebuild from the form\" puts the "
                "form's input back."
            )
        self.run_action.setEnabled(not self.runner.is_running())

    def rebuild_from_form(self) -> None:
        """Throw away what he typed and write the form's input in its place."""
        self.preview_written = self.input_preview.toPlainText()
        self._editing = False
        self.edited_signature = None
        self._conflict_settled = None
        self._refresh_preview()

    def _refresh_preview(self, *_args) -> None:
        folder = self.folder or self.parent_folder or os.getcwd()
        parent = self.parent_folder or folder
        base = self.input_base()
        self.folder_label.setText(folder)
        self.folder_label.setToolTip(
            f"{folder}\nEvery run writes into its own folder under {parent}, "
            "named with the date and time it started."
        )
        # True before and after a run: the next run makes its own folder, so
        # the name here is the name inside that folder.
        note = f"   (the next run makes a new dated folder under {parent})"
        self.input_path_label.setText(
            f"Input file: {base}.inp   ·   log: {base}.out{note}")
        self.input_path_label.setToolTip(
            f"{os.path.join(folder, base)}.inp\n"
            f"{os.path.join(folder, base)}.out"
        )
        self._update_opened_controls()
        if self.preview_edited():
            # Nothing regenerates over text he typed: the pane is the file.
            self._refresh_edited_preview()
            return
        if self.opened_input is not None:
            self._update_opened_controls()
            if self.using_opened_input():
                self._write_preview(self.opened_input.text)
                self._set_preview_message(
                    "Run writes your input file out unchanged. Edit anything in "
                    "the form and it is regenerated instead."
                )
                self.run_action.setEnabled(not self.runner.is_running())
                return
        job = self.current_job()
        try:
            job.validate()
            text = self.build_input_text(job)
        except InputError as error:
            self._write_preview(f"# This job cannot run yet.\n# {error}\n")
            message = str(error)
            mapping = self.opened_mapping
            if self.opened_input is not None and mapping is not None \
                    and mapping.not_mapped:
                message += "\nAlso, these parts of your file will not survive the " \
                           "regenerated input:\n" + "\n".join(
                               f"  \u2022 {item}" for item in mapping.not_mapped)
            self._set_preview_message(message, error=True)
            self.run_action.setEnabled(False)
            return
        self._write_preview(text)
        if self.current_job_type().key == "logp":
            self._set_preview_message(
                "Two files, 1-octanol then water, both written from these "
                "settings when you press Run. Not editable for this job."
            )
        elif self.current_job_type().key == "esd_chain":
            self._set_preview_message(
                "The chain's files, in order, with the Hessian paths filled in "
                "from the steps before. Not editable for this job."
            )
        else:
            self._set_preview_message("")
        if self.opened_input is not None:
            self._say_what_will_not_survive()
        self.run_action.setEnabled(not self.runner.is_running())

    def _style_message(self, name: str) -> None:
        """Switch the preview message between the neutral and the error style."""
        if self.preview_message.objectName() != name:
            self.preview_message.setObjectName(name)
            self.preview_message.style().unpolish(self.preview_message)
            self.preview_message.style().polish(self.preview_message)

    def _set_preview_message(self, text: str, error: bool = False) -> None:
        """Set the line under the input pane, reserving the room it needs.

        A wrapped QLabel does not always claim its wrapped height inside this
        layout, so the height is measured here and set as a minimum.
        """
        self._style_message("inlineError" if error else "hint")
        self.preview_message.setText(text)
        width = max(240, self.preview_message.width())
        rect = self.preview_message.fontMetrics().boundingRect(
            QRect(0, 0, width - 8, 10000), Qt.TextWordWrap, text
        )
        self.preview_message.setMinimumHeight(rect.height() + 6)

    def _say_what_will_not_survive(self) -> None:
        """The plain list of what the regenerated input drops, before it runs."""
        mapping = self.opened_mapping
        if mapping is None:
            return
        if not mapping.not_mapped:
            self._set_preview_message(
                "Edited, so the input is regenerated. Nothing from your file is "
                "dropped: every line of it was mapped onto the form."
            )
            return
        count = len(mapping.not_mapped)
        plural = "thing" if count == 1 else "things"
        self._set_preview_message(
            f"Edited, so the input is regenerated. {count} {plural} from your file "
            "will not survive; they are listed in the output pane below, and "
            "\"Go back to the file as it is\" runs your own file instead.",
            error=True,
        )
        self.preview_message.setToolTip("\n".join(mapping.not_mapped))
        self.log_view.appendPlainText(
            f"--- edited: the input is regenerated, and {count} {plural} from your "
            "file will not survive:"
        )
        for item in mapping.not_mapped:
            self.log_view.appendPlainText(f"---   not carried: {item}")

    def _settle_edited_conflict(self) -> bool:
        """Ask once when the form and the edited input no longer agree.

        Nothing is thrown away either way: Run writes his text, and the form's
        version is one button away. The question is here because a long job on
        the method he did not mean costs hours and says nothing until it ends.
        """
        signature = self._signature()
        if signature == self.edited_signature:
            return True
        text = self.input_preview.toPlainText()
        if self._conflict_settled == (text, signature):
            return True
        box = QMessageBox(self)
        box.setWindowTitle("The form and the input disagree")
        box.setIcon(QMessageBox.Question)
        box.setText(
            "You edited the input, and the form has changed since. Run writes "
            "the text in the pane, not the form."
        )
        box.setInformativeText(
            "\"Run my text\" uses what is in the pane. \"Rebuild from the "
            "form\" replaces it with the form's version and runs nothing."
        )
        run_button = box.addButton("Run my text", QMessageBox.AcceptRole)
        rebuild = box.addButton("Rebuild from the form", QMessageBox.DestructiveRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is rebuild:
            self.rebuild_from_form()
            return False
        if clicked is run_button:
            self._conflict_settled = (text, signature)
            return True
        return False

    def run_job(self) -> None:
        if self.runner.is_running():
            return
        # Before anything is written: ask the operating system whether this
        # folder takes a file. A folder ORCA cannot write to aborts it in
        # Startup, and that is what his Downloads folder did.
        problem = self.check_run_folder(self.folder)
        if problem:
            self.show_problem(problem)
            self.log_view.appendPlainText(f"--- {problem}")
            self.job_finished.emit()
            return
        # Advisory, and after the refusal: a folder a sync client watches is
        # worth saying out loud, but a folder that cannot be written is a stop.
        self.warn_about_run_folder()
        # A new run starts a new report: nothing from the last one carries over.
        self._report_files = []
        if self.current_job_type().key == "logp":
            self._run_logp()
            return
        if self.current_job_type().key == "esd_chain":
            self._run_esd_chain()
            return
        untouched = self.using_opened_input()
        edited = self.preview_edited()
        job = self.current_job()
        typed = ""
        if edited:
            # His text is the file, so it is judged on what it says: the form's
            # own refusals are about a job the form would write, not this one.
            typed = self.input_preview.toPlainText()
            problem = orca_inp.refusal_for_input_text(typed)
            if problem is not None:
                self.show_problem(f"This job cannot run yet: {problem}")
                self.job_finished.emit()
                return
            if not self._settle_edited_conflict():
                self.job_finished.emit()
                return
        elif not untouched:
            try:
                job.validate()
            except InputError as error:
                self.show_problem(f"This job cannot run yet: {error}")
                self.job_finished.emit()
                return

        executable, problem = self._resolve_executable()
        if executable is None:
            self.show_problem(problem, state="ORCA not found")
            self.log_view.clear()
            self.log_view.appendPlainText("--- nothing was started.")
            self.log_view.appendPlainText(f"--- {problem}")
            self.job_finished.emit()
            return

        # Every run writes into a folder of its own, so a second attempt never
        # piles numbered files beside the first.
        self.new_run_folder()
        folder, input_path, log_path = self.job_paths()
        self._snapshot_report_header(
            os.path.splitext(os.path.basename(input_path))[0]
        )
        try:
            os.makedirs(folder, exist_ok=True)
            if untouched:
                # His file, byte for byte: nothing the window could not map is
                # dropped, because nothing is rewritten at all.
                with open(input_path, "wb") as handle:
                    handle.write(self.opened_input.raw)
            elif edited:
                # What he typed, exactly as it stands: no newline translation
                # and no line of it rewritten.
                with open(input_path, "w", encoding="utf-8", newline="") as handle:
                    handle.write(typed)
            else:
                with open(input_path, "w", encoding="utf-8") as handle:
                    handle.write(self.build_input_text(job))
        except OSError as error:
            self.show_problem(f"The input file could not be written to {input_path}: {error}")
            self.job_finished.emit()
            return

        self.settings.set_value(KEY_METHOD, job.method.strip())
        self.settings.set_value(KEY_BASIS, job.basis.strip())
        self.settings.set_value(KEY_CHARGE, job.charge)
        self.settings.set_value(KEY_MULTIPLICITY, job.multiplicity)
        self.settings.set_value(KEY_EXTRA, job.extra_keywords)
        self.settings.set_value(KEY_CORES, self.cores_spin.value())
        self.settings.sync()

        self.log_view.clear()
        self.log_view.appendPlainText(f"--- running: {executable} {input_path}")
        self.log_view.appendPlainText(f"--- folder: {folder}")
        if untouched:
            self.log_view.appendPlainText(
                f"--- input written to: {input_path} (your file, unchanged)"
            )
        elif edited:
            self.log_view.appendPlainText(
                f"--- input written to: {input_path} (your own text, as it stands)"
            )
        else:
            self.log_view.appendPlainText(f"--- input written to: {input_path}")
            if self.opened_input is not None and self.opened_mapping is not None:
                for item in self.opened_mapping.not_mapped:
                    self.log_view.appendPlainText(
                        f"--- not carried from your file: {item}"
                    )
        self.log_view.appendPlainText("")

        self._hide_banner()
        self.summary.show_running()
        self.state_label.setText("Running")
        started = self.runner.start(executable, input_path, folder, log_path)
        if started:
            self._show_run_folder_advisory()
        if not started:
            # failed_to_start has already reported the reason.
            return

    def _run_logp(self) -> None:
        """Start the partition job: two runs, one per solvent.

        The settings are read once, here, and both inputs are written from that
        snapshot before the first run starts, so the second run cannot pick up a
        change made to the form while the first one was going.
        """
        job = self.current_job()
        try:
            job.validate()
            inputs = logp_inputs(
                job.method, job.basis, job.charge, job.multiplicity, job.atoms,
                job.extra_keywords,
                comment=f"Octanol/water logP - {ascii_only(self.source_name or 'no file')}",
                options=self.current_options(),
            )
        except InputError as error:
            self.show_problem(f"This job cannot run yet: {error}")
            self.job_finished.emit()
            return

        executable, problem = self._resolve_executable()
        if executable is None:
            self.show_problem(problem, state="ORCA not found")
            self.log_view.clear()
            self.log_view.appendPlainText("--- nothing was started.")
            self.log_view.appendPlainText(f"--- {problem}")
            self.job_finished.emit()
            return

        folder = self.new_run_folder()
        stem = safe_stem(os.path.splitext(self.source_name)[0]) if self.source_name else "job"
        if not self.atoms:
            stem = "job"
        paths = {}
        for solvent, text in inputs:
            base = f"{stem}_logp_{safe_stem(solvent)}{self.charge_suffix()}"
            input_name, log_name, _taken = self.free_pair(folder, base)
            paths[solvent] = (
                os.path.join(folder, input_name),
                os.path.join(folder, log_name),
                text,
            )
        self._logp = {
            "order": [solvent for solvent, _ in inputs],
            "stage": 0,
            "runs": {},
            "paths": paths,
            "inputs": {solvent: text for solvent, text in inputs},
            "executable": executable,
            "folder": folder,
            "method": job.method.strip(),
            "basis": job.basis.strip(),
            "report_base": f"{stem}_logp{self.charge_suffix()}",
            "molecule": self.source_name or "no file",
            "atoms": len(self.atoms),
        }
        self._snapshot_report_header(self._logp["report_base"])
        self.settings.set_value(KEY_METHOD, job.method.strip())
        self.settings.set_value(KEY_BASIS, job.basis.strip())
        self.settings.set_value(KEY_CHARGE, job.charge)
        self.settings.set_value(KEY_MULTIPLICITY, job.multiplicity)
        self.settings.set_value(KEY_EXTRA, job.extra_keywords)
        self.settings.set_value(KEY_CORES, self.cores_spin.value())
        self.settings.sync()
        self.log_view.clear()
        self.log_view.appendPlainText(
            f"--- octanol/water logP: two runs, {self._logp['method']}/"
            f"{self._logp['basis']} Opt NumFreq D4, SMD"
        )
        self.log_view.appendPlainText(f"--- folder: {folder}")
        self.log_view.appendPlainText("")
        self._hide_banner()
        self.summary.show_running()
        self._logp_start()

    def _logp_start(self) -> None:
        """Write and start the next of the two runs."""
        state = self._logp
        if state is None:
            return
        solvent = state["order"][state["stage"]]
        input_path, log_path, text = state["paths"][solvent]
        try:
            os.makedirs(state["folder"], exist_ok=True)
            with open(input_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            self._logp = None
            self.show_problem(
                f"The input file could not be written to {input_path}: {error}"
            )
            self.job_finished.emit()
            return
        state["runs"][solvent] = {"input": input_path, "log": log_path}
        self.log_view.appendPlainText(
            f"--- run {state['stage'] + 1} of 2, in {solvent}: {input_path}"
        )
        self.log_view.appendPlainText("")
        self.state_label.setText(f"Running {state['stage'] + 1} of 2 ({solvent})")
        self.run_action.setEnabled(False)
        self.stop_action.setEnabled(True)
        if not self.runner.start(
            state["executable"], input_path, state["folder"], log_path
        ):
            self._logp = None
        else:
            self._show_run_folder_advisory()

    def _logp_finished(self, result: RunResult) -> None:
        """One of the two runs came back: carry on, or do the arithmetic."""
        state = self._logp
        if state is None:
            return
        solvent = state["order"][state["stage"]]
        self._last_result = result
        self._output_path = result.log_path or ""
        if result.log_path and os.path.exists(result.log_path):
            self._remember_output(result.log_path)
        self._note_report_file(result.log_path)
        summary = orca_parser.summarize(result.output_text)
        thermochemistry = orca_parser.parse_thermochemistry(result.output_text)
        state["runs"][solvent]["gibbs"] = thermochemistry.gibbs
        state["runs"][solvent]["text"] = result.output_text
        end_line = result.describe_end()
        self.run_action.setEnabled(True)
        self.stop_action.setEnabled(False)
        self._update_analysis_actions()

        problem = ""
        if result.stopped_by_user:
            problem = f"The {solvent} run was stopped, so there is no logP."
        elif not summary.terminated_normally:
            problem = (
                f"The {solvent} run did not finish normally, so there is no logP. "
                f"{end_line}"
            )
        elif thermochemistry.gibbs is None:
            problem = (
                f"The {solvent} run reported no Gibbs free energy, so there is "
                "no logP. A partition job needs Opt NumFreq in both solvents: "
                "without the frequencies ORCA prints no thermochemistry."
            )
        if problem:
            self._logp = None
            self.summary.show_summary(summary, end_line)
            self.summary.show_job_results(
                [
                    (f"Gibbs energy, {solvent}",
                     None if thermochemistry.gibbs is None
                     else f"{thermochemistry.gibbs:.8f} Eh"),
                    ("logP (computed estimate)", None),
                    ("Why no logP", problem),
                ]
            )
            self.show_banner(problem)
            self.state_label.setText("Stopped" if result.stopped_by_user else "Failed")
            self.job_finished.emit()
            return

        if state["stage"] == 0:
            state["stage"] = 1
            self.summary.show_summary(summary, end_line)
            self.log_view.appendPlainText(
                f"--- {solvent}: Gibbs energy {thermochemistry.gibbs:.8f} Eh"
            )
            self.log_view.appendPlainText("")
            self._logp_start()
            return

        # Both runs are in. They have to be at the same level, or the difference
        # between them is not a transfer free energy at all.
        first_text = state["inputs"][state["order"][0]]
        second_text = state["inputs"][state["order"][1]]
        if not logp_same_level(first_text, second_text):
            self._logp = None
            self.summary.show_summary(summary, end_line)
            self.summary.show_job_results(
                [
                    ("Gibbs energy, 1-octanol", None),
                    ("Gibbs energy, water", None),
                    ("logP (computed estimate)", None),
                    (
                        "Why no logP",
                        "The two inputs do not agree on method, basis or "
                        "geometry, so their difference is not a transfer free "
                        "energy.",
                    ),
                ]
            )
            self.state_label.setText("Refused")
            self.job_finished.emit()
            return

        octanol_run = state["runs"][state["order"][0]]
        water_run = state["runs"][state["order"][1]]
        rows, block, label = logp_results(
            octanol_run["text"], water_run["text"],
            state["method"], state["basis"],
        )
        # The number goes beside the two outputs as well as into the panel, so
        # it can be read later without the window. Written only here, after both
        # runs and the pairing check: a chain that stopped early leaves no file.
        saved = self._write_logp_report(state, octanol_run, water_run)
        self._note_report_file(saved)
        if saved:
            rows.append(("Saved to", saved))
        self._logp = None
        self.summary.show_summary(summary, end_line)
        self.summary.show_job_results(rows, block, label)
        entries = [{"label": "Whole logP pair", "kind": "aggregate"}]
        for solvent in state["order"]:
            run = state["runs"][solvent]
            entries.append({
                "label": f"{solvent} output",
                "kind": "file",
                "path": run.get("log", ""),
                "input": run.get("input", ""),
                "text": run.get("text", ""),
                "job": "opt_freq",
                "end_line": f"The {solvent} run of the pair.",
                "header": self._file_header(run.get("log", ""),
                                            f"logP, {solvent} solvent"),
            })
        self.set_file_entries(entries, {
            "summary": summary, "end_line": end_line, "rows": rows,
            "block": block, "block_label": label, "result": result,
            "path": result.log_path or "", "files": list(self._report_files),
            "header": dict(self._report_header),
        })
        self.state_label.setText("Finished")
        self.log_view.appendPlainText("")
        self.log_view.appendPlainText(f"--- {end_line}")
        self.job_finished.emit()

    def _run_esd_chain(self) -> None:
        """Start the ESD chain: the Hessian steps, then the spectrum.

        Everything is taken from one snapshot of the form here, and every input
        is written from that snapshot, so a change made while the chain runs
        cannot reach a later step. The Hessian paths belong to the chain: they
        are derived from the step files, never picked.
        """
        job = self.current_job()
        spectrum = self.esd_spectrum_box.currentData()
        options = self.current_options()
        try:
            job.validate()
            roles = esd_chain_roles(spectrum)
        except InputError as error:
            self.show_problem(f"This job cannot run yet: {error}")
            self.job_finished.emit()
            return

        executable, problem = self._resolve_executable()
        if executable is None:
            self.show_problem(problem, state="ORCA not found")
            self.log_view.clear()
            self.log_view.appendPlainText("--- nothing was started.")
            self.log_view.appendPlainText(f"--- {problem}")
            self.job_finished.emit()
            return

        folder = self.new_run_folder()
        stem = safe_stem(os.path.splitext(self.source_name)[0]) if self.source_name else "job"
        if not self.atoms:
            stem = "job"
        label = ascii_only(self.source_name or "no file")
        steps = []
        hessian_paths: dict[str, str] = {}
        try:
            for number, role in enumerate(roles, start=1):
                base = f"{stem}_esd_{number}_{role}{self.charge_suffix()}"
                input_name, log_name, _taken = self.free_pair(folder, base)
                input_path = os.path.join(folder, input_name)
                hessian = os.path.join(folder, os.path.splitext(input_name)[0] + ".hess")
                text = esd_chain_step_input(
                    role, job.method, job.basis, job.extra_keywords, job.charge,
                    job.multiplicity, job.atoms, options,
                    comment=f"{ESD_CHAIN_STEP_LABELS[role]} - {label}",
                )
                steps.append({
                    "role": role,
                    "job": "esd_" + role + "_opt",
                    "text": text,
                    "input": input_path,
                    "log": os.path.join(folder, log_name),
                    "hessian": hessian,
                })
                hessian_paths[role] = hessian
        except InputError as error:
            self.show_problem(f"This job cannot run yet: {error}")
            self.job_finished.emit()
            return

        self._chain = {
            "spectrum": spectrum,
            "steps": steps,
            "hessian_paths": hessian_paths,
            "stage": 0,
            "executable": executable,
            "folder": folder,
            "method": job.method.strip(),
            "basis": job.basis.strip(),
            "roots": options.roots,
            "excited_root": options.excited_root,
            "options": options,
            "job": job,
            "molecule": self.source_name or "no file",
            "atoms": len(self.atoms),
            "report_base": f"{stem}_esd_chain{self.charge_suffix()}",
            "stem": stem,
            "suffix": self.charge_suffix(),
            "s0_atoms": None,
            "total": len(roles) + 1,
        }
        self._snapshot_report_header(self._chain["report_base"])
        self.settings.set_value(KEY_METHOD, job.method.strip())
        self.settings.set_value(KEY_BASIS, job.basis.strip())
        self.settings.set_value(KEY_CHARGE, job.charge)
        self.settings.set_value(KEY_MULTIPLICITY, job.multiplicity)
        self.settings.set_value(KEY_EXTRA, job.extra_keywords)
        self.settings.set_value(KEY_CORES, self.cores_spin.value())
        self.settings.sync()
        self.log_view.clear()
        self.log_view.appendPlainText(
            f"--- ESD chain ending with {ESD_CHAIN_SPECTRUM_LABELS[spectrum]}"
        )
        self.log_view.appendPlainText(
            "--- steps: " + ", ".join(ESD_CHAIN_STEP_LABELS[role] for role in roles)
            + ", then the spectrum"
        )
        self.log_view.appendPlainText(f"--- folder: {folder}")
        self.log_view.appendPlainText("")
        self._hide_banner()
        self.summary.show_running()
        self._chain_start()

    def _chain_start(self) -> None:
        """Write and start the next run of the chain."""
        state = self._chain
        if state is None:
            return
        total = state["total"]
        if state["stage"] < state["total"] - 1:
            step = state["steps"][state["stage"]]
            text, input_path, log_path = step["text"], step["input"], step["log"]
            what = ESD_CHAIN_STEP_LABELS[step["role"]]
        else:
            try:
                text = esd_chain_spectrum_input(
                    state["spectrum"], state["job"].method, state["job"].basis,
                    state["job"].extra_keywords, state["job"].charge,
                    state["job"].multiplicity,
                    state["s0_atoms"] or state["job"].atoms,
                    state["options"], state["hessian_paths"],
                    comment=f"{ESD_CHAIN_SPECTRUM_LABELS[state['spectrum']]} - "
                            f"{ascii_only(state['molecule'])}",
                )
            except InputError as error:
                self._chain = None
                self.show_problem(f"The spectrum cannot be written: {error}")
                self.job_finished.emit()
                return
            base = (f"{state['stem']}_esd_{state['total']}_spectrum"
                    f"{state['suffix']}")
            input_name, log_name, _taken = self.free_pair(state["folder"], base)
            input_path = os.path.join(state["folder"], input_name)
            log_path = os.path.join(state["folder"], log_name)
            state["steps"].append({
                "role": "spectrum",
                "job": ESD_CHAIN_SPECTRA[state["spectrum"]][0],
                "text": text,
                "input": input_path,
                "log": log_path,
                "hessian": "",
            })
            what = ESD_CHAIN_SPECTRUM_LABELS[state["spectrum"]]
        try:
            os.makedirs(state["folder"], exist_ok=True)
            with open(input_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            self._chain = None
            self.show_problem(f"The input file could not be written to {input_path}: {error}")
            self.job_finished.emit()
            return
        self.log_view.appendPlainText(
            f"--- step {state['stage'] + 1} of {total}, {what}: {input_path}"
        )
        self.log_view.appendPlainText("")
        self.state_label.setText(f"Running {state['stage'] + 1} of {total} ({what})")
        self.run_action.setEnabled(False)
        self.stop_action.setEnabled(True)
        if not self.runner.start(state["executable"], input_path, state["folder"], log_path):
            self._chain = None
        else:
            self._show_run_folder_advisory()

    def _chain_finished(self, result: RunResult) -> None:
        """One run of the chain came back: carry on, or report the spectrum."""
        state = self._chain
        if state is None:
            return
        step = state["steps"][state["stage"]]
        self._last_result = result
        self._output_path = result.log_path or ""
        if result.log_path and os.path.exists(result.log_path):
            self._remember_output(result.log_path)
        self._note_report_file(result.log_path)
        summary = orca_parser.summarize(result.output_text)
        end_line = result.describe_end()
        step["output"] = result.output_text
        self.run_action.setEnabled(True)
        self.stop_action.setEnabled(False)
        self._update_analysis_actions()
        what = (ESD_CHAIN_STEP_LABELS.get(step["role"])
                or ESD_CHAIN_SPECTRUM_LABELS[state["spectrum"]])

        problem = ""
        if result.stopped_by_user:
            problem = f"The chain was stopped at {what}, so there is no result."
        elif not summary.terminated_normally:
            problem = f"{what} did not finish normally, so the chain stopped. {end_line}"
        elif step["hessian"] and not os.path.exists(step["hessian"]):
            problem = (
                f"{what} finished but wrote no Hessian at {step['hessian']}, so "
                "the chain cannot go on: it will not guess a Hessian for the "
                "next step."
            )
        if problem:
            self._chain = None
            self.summary.show_summary(summary, end_line)
            self.summary.show_job_results([
                ("Chain", f"stopped at {what}"),
                ("Why it stopped", problem),
            ])
            self.show_banner(problem)
            self.state_label.setText("Stopped" if result.stopped_by_user else "Failed")
            self.job_finished.emit()
            return

        if step["role"] == "s0":
            # The spectrum run is given the ground state's own geometry, not the
            # one the form held when the chain started.
            atoms = orca_parser.parse_cartesian_coordinates(result.output_text)
            if not atoms:
                self._chain = None
                self.summary.show_summary(summary, end_line)
                self.summary.show_job_results([
                    ("Chain", "stopped at S0 Opt + Hess"),
                    ("Why it stopped",
                     "The ground-state optimisation printed no coordinates, so "
                     "there is no ground-state geometry to hand to the spectrum."),
                ])
                self.state_label.setText("Failed")
                self.job_finished.emit()
                return
            state["s0_atoms"] = list(atoms)

        state["stage"] += 1
        if state["stage"] < state["total"]:
            self.summary.show_summary(summary, end_line)
            self.log_view.appendPlainText(
                f"--- {what} finished" + (f", Hessian {step['hessian']}"
                                          if step["hessian"] else "")
            )
            self.log_view.appendPlainText("")
            self._chain_start()
            return

        # The spectrum is in: the whole chain, in order, then the spectrum's own
        # numbers, then every file it produced with the step each belongs to.
        step_outputs = [
            (ESD_CHAIN_STEP_LABELS.get(run["role"])
             or ESD_CHAIN_SPECTRUM_LABELS[state["spectrum"]], run.get("output", ""))
            for run in state["steps"][:-1]
        ]
        files = self._chain_files(state)
        rows, block, block_label = chain_results(
            step_outputs, step["job"], result.output_text, files,
            spectrum_file=self._esd_spectrum_file(result, state["folder"]),
        )
        saved = self._write_esd_report(state, step, result, rows)
        self._note_report_file(saved)
        if saved:
            rows = list(rows) + [("Saved to", saved)]
        entries = [{"label": "Whole chain", "kind": "aggregate"}]
        for number, run in enumerate(state["steps"], start=1):
            label = (ESD_CHAIN_STEP_LABELS.get(run["role"])
                     or ESD_CHAIN_SPECTRUM_LABELS[state["spectrum"]])
            entries.append({
                "label": f"{number}. {label}",
                "kind": "file",
                "path": run.get("log", ""),
                "input": run.get("input", ""),
                "text": run.get("output", ""),
                # A chain's Hessian steps are Opt + Freq/NumFreq jobs, so that
                # is the job their own file is read as.
                "job": ("opt_freq" if run["role"] in ("s0", "s1", "t1")
                        else run.get("job", "")),
                "end_line": f"Step {number} of {len(state['steps'])} of the chain.",
                "header": self._file_header(run.get("log", ""), label),
            })
        self._chain = None
        self.summary.show_summary(summary, end_line)
        self.summary.show_job_results(rows, block, block_label)
        self.set_file_entries(entries, {
            "summary": summary, "end_line": end_line, "rows": rows,
            "block": block, "block_label": block_label, "result": result,
            "path": result.log_path or "", "files": list(self._report_files),
            "header": dict(self._report_header),
        })
        self.state_label.setText("Finished")
        self.log_view.appendPlainText("")
        self.log_view.appendPlainText(f"--- {end_line}")
        self.job_finished.emit()

    def _esd_spectrum_file(self, result: RunResult, folder: str):
        """ORCA's own .spectrum file beside the output, read as columns.

        The FC/HT shares and the vibronic band maximum are in that file, not in
        the log, and the same reader the vibronic window plots is used here.
        """
        reference = orca_parser.parse_esd_spectrum_reference(result.output_text)
        if reference is None:
            return None
        path = reference[1]
        if not os.path.isabs(path):
            path = os.path.join(folder or "", os.path.basename(path))
        return orca_parser.read_esd_spectrum(path)

    def _chain_files(self, state: dict) -> list[tuple[str, str]]:
        """Every file the chain wrote, in order, with the step it belongs to."""
        files: list[tuple[str, str]] = []
        for number, run in enumerate(state["steps"], start=1):
            short = (run["role"] if run["role"] != "spectrum" else "spectrum")
            files.append((f"step {number} {short} input",
                          os.path.basename(run["input"])))
            files.append((f"step {number} {short} output",
                          os.path.basename(run["log"])))
            if run["hessian"]:
                files.append((f"step {number} {short} Hessian",
                              os.path.basename(run["hessian"])))
        return files

    def _write_esd_report(self, state: dict, step: dict, result: RunResult,
                          rows) -> str:
        """The chain's plain-text record, beside the inputs and outputs."""
        name = self.free_text_name(state["folder"], state["report_base"])
        path = os.path.join(state["folder"], name)
        lines = [
            "ESD chain",
            "=========",
            "",
            f"Spectrum      {ESD_CHAIN_SPECTRUM_LABELS[state['spectrum']]}",
            f"Molecule      {state['molecule']} ({state['atoms']} atoms)",
            f"Level         {state['method']} {state['basis']}",
            f"Excited states NRoots {state['roots']}, state {state['excited_root']} "
            "optimised",
            "",
            "Steps, in order",
        ]
        for index, run in enumerate(state["steps"], start=1):
            label = (ESD_CHAIN_STEP_LABELS.get(run["role"])
                     or ESD_CHAIN_SPECTRUM_LABELS[state["spectrum"]])
            lines.append(f"  {index}. {label}")
            lines.append(f"     input  {os.path.basename(run['input'])}")
            lines.append(f"     output {os.path.basename(run['log'])}")
            if run["hessian"]:
                lines.append(f"     Hessian {os.path.basename(run['hessian'])}")
        lines.extend(["", "Hessians used by the spectrum"])
        for role, hessian in state["hessian_paths"].items():
            lines.append(f"  {ESD_CHAIN_STEP_LABELS[role]:16s} {os.path.basename(hessian)}")
        lines.extend(["", "Results, as ORCA printed them"])
        for title, value in rows:
            lines.append(f"  {title:24s} {'not reported' if value is None else value}")
        lines.extend([
            "",
            f"Written {time.strftime('%Y-%m-%d %H:%M')} by ORCA Workbench {__version__}.",
            "",
        ])
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
        except OSError as error:
            self.log_view.appendPlainText(
                f"--- the chain record could not be written to {path}: {error}"
            )
            return ""
        self.log_view.appendPlainText(f"--- chain record written to: {path}")
        return path

    def _write_logp_report(self, state: dict, octanol_run: dict,
                           water_run: dict) -> str:
        """The plain-text result beside the two .out files, or "" on failure."""
        thermochemistry = [
            orca_parser.parse_thermochemistry(octanol_run["text"]).gibbs,
            orca_parser.parse_thermochemistry(water_run["text"]).gibbs,
        ]
        if any(value is None for value in thermochemistry):
            return ""
        name = self.free_text_name(state["folder"], state["report_base"])
        path = os.path.join(state["folder"], name)
        text = logp_report(
            thermochemistry[0], thermochemistry[1],
            os.path.basename(octanol_run["log"]), os.path.basename(water_run["log"]),
            os.path.basename(octanol_run["input"]), os.path.basename(water_run["input"]),
            method=state["method"], basis=state["basis"],
            molecule=state["molecule"], atoms=state["atoms"],
            written=time.strftime("%Y-%m-%d %H:%M"), version=__version__,
        )
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            self.log_view.appendPlainText(
                f"--- the logP result could not be written to {path}: {error}"
            )
            return ""
        self.log_view.appendPlainText(f"--- logP result written to: {path}")
        return path

    # ------------------------------------------------------------------
    # the report he saves
    # ------------------------------------------------------------------
    def _snapshot_report_header(self, name: str) -> None:
        """The form as it stands at the start of a run, for the saved report."""
        try:
            label = self.current_job_type().label
        except InputError:
            label = self.job_box.currentText()
        options = self.current_options()
        self._report_header = {
            "name": name,
            "job": label,
            "method": self.method_box.currentText().strip(),
            "basis": self.basis_box.currentText().strip(),
            "extra": self.extra_edit.text().strip(),
            "cores": int(getattr(options, "cores", 0) or 0),
            "maxcore": int(getattr(options, "maxcore", 0) or 0),
        }

    def _note_report_file(self, path: str) -> None:
        """Remember a file this run produced, in the order it was produced."""
        if not path or not os.path.exists(path):
            return
        if path not in self._report_files:
            self._report_files.append(path)

    # ------------------------------------------------------------------
    # one summary per output file
    # ------------------------------------------------------------------
    def _track_splitter(self, key: str, splitter, default_sizes,
                        minimums=()) -> None:
        """One draggable, remembered handle, with nothing collapsing to nothing.

        The sizes are saved on close under this key and put back next session,
        so every pane in the window is his to size and stays where he left it.
        """
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        for index, axis, size in minimums:
            widget = splitter.widget(index)
            if widget is None:
                continue
            if axis == "width":
                widget.setMinimumWidth(max(widget.minimumWidth(), size))
            else:
                widget.setMinimumHeight(max(widget.minimumHeight(), size))
        saved = self.settings.value(key, None)
        sizes = ([int(value) for value in saved]
                 if isinstance(saved, (list, tuple)) else [])
        if len(sizes) == splitter.count() and all(size > 0 for size in sizes):
            splitter.setSizes(sizes)
        else:
            splitter.setSizes(list(default_sizes))
        self._splitters[key] = splitter

    def _save_splitters(self) -> None:
        for key, splitter in getattr(self, "_splitters", {}).items():
            sizes = [int(size) for size in splitter.sizes()]
            if sizes and all(size > 0 for size in sizes):
                self.settings.set_value(key, sizes)

    def _file_header(self, path: str, label: str) -> dict:
        """The run's header, renamed for one of its files."""
        header = dict(self._report_header)
        stem = os.path.splitext(os.path.basename(path or ""))[0]
        if stem:
            header["name"] = stem
        if label:
            header["job"] = label
        return header

    def _spectrum_beside(self, text: str, path: str):
        """ORCA's .spectrum file named in this output, read as columns."""
        reference = orca_parser.parse_esd_spectrum_reference(text)
        if reference is None:
            return None
        folder = os.path.dirname(path or "") or self.folder
        return orca_parser.read_esd_spectrum(
            os.path.join(folder, os.path.basename(reference[1]))
        )

    def set_file_entries(self, entries, aggregate=None) -> None:
        """Offer the run's output files, the whole run first, and show one."""
        self._file_entries = list(entries)
        self._aggregate = dict(aggregate or {})
        self._selected_file = 0
        self.summary.set_files([entry["label"] for entry in entries], 0)
        self.show_file_entry(0)

    def show_file_entry(self, index: int) -> None:
        """Show one file's own summary, and its own pictures with it."""
        if not self._file_entries:
            return
        index = max(0, min(index, len(self._file_entries) - 1))
        self._selected_file = index
        entry = self._file_entries[index]
        if entry.get("kind") == "aggregate":
            self._show_aggregate()
        else:
            self._show_one_file(entry)

    def _show_aggregate(self) -> None:
        stored = self._aggregate
        if not stored:
            return
        if stored.get("problem"):
            self.summary.show_problem(stored["problem"], finished=True)
        else:
            self.summary.show_summary(stored["summary"], stored.get("end_line", ""))
        self.summary.show_job_results(
            stored.get("rows", []), stored.get("block", ""),
            stored.get("block_label", ""),
        )
        result = stored.get("result")
        if result is not None:
            self._last_result = result
            self._show_run_geometry(result.output_text or "",
                                    os.path.basename(result.log_path or ""))
        if stored.get("path"):
            self._output_path = stored["path"]
        self._report_files = list(stored.get("files", []))
        if stored.get("header"):
            self._report_header = dict(stored["header"])
        self._update_analysis_actions()
        self._refresh_summary_page()

    def _show_one_file(self, entry: dict) -> None:
        if entry.get("missing"):
            name = (entry.get("missing_name")
                    or os.path.basename(entry.get("path", "")) or "this file")
            self.summary.show_problem(f"{name} is not beside the record")
            self.summary.show_job_results([
                ("File", name),
                ("State", "missing, so this step has no numbers to show"),
                ("Chain record", os.path.basename(self._output_path or "")),
            ])
            self._last_result = None
            self._report_files = []
            self._update_analysis_actions()
            self._refresh_summary_page()
            return
        text = entry.get("text", "") or ""
        path = entry.get("path", "") or ""
        summary = orca_parser.summarize(text)
        rows, block, block_label = job_results(
            entry.get("job", "") or "", text,
            spectrum=self._spectrum_beside(text, path),
        )
        self.summary.show_summary(summary, entry.get("end_line", ""))
        self.summary.show_job_results(rows, block, block_label)
        self._last_result = RunResult(
            executable="", input_path=entry.get("input", ""), exit_code=None,
            exit_status="one file of the run", stopped_by_user=False,
            elapsed_seconds=0.0, output_text=text, log_path=path,
        )
        self._output_path = path
        self._report_files = [path] if path and os.path.exists(path) else []
        if entry.get("header"):
            self._report_header = dict(entry["header"])
        # The pictures follow the file: its own geometry goes to the 3D view,
        # and the analysis views read this file's text from here on.
        self._show_run_geometry(text, os.path.basename(path))
        self._update_analysis_actions()
        self._refresh_summary_page()

    def charts_for_file(self, text: str, path: str) -> list:
        """The charts this one file supports, in a fixed order."""
        charts = []
        cycles = orca_parser.parse_scf_cycles(text)
        if len(cycles) >= 2:
            charts.append(ScfChart(cycles))
        orbitals = orca_parser.parse_orbital_tables(text)
        if orbitals:
            charts.append(OrbitalChart(orbitals))
        spectrum = self._spectrum_beside(text, path)
        if spectrum is not None and len(spectrum.columns) > 1:
            labels = list(spectrum.labels[1:]) or [
                f"column {index + 2}" for index in range(len(spectrum.columns) - 1)
            ]
            charts.append(SeriesChart(spectrum.columns, labels,
                                      title="Vibronic spectrum"))
        else:
            frequencies = orca_parser.parse_frequencies(text)
            ir_modes = orca_parser.parse_ir_spectrum(text)
            raman_modes = orca_parser.parse_raman_spectrum(text)
            if frequencies is not None and (ir_modes or raman_modes):
                drawn = spectra.ir_spectrum(frequencies, ir_modes or (),
                                            raman_modes)
                if drawn is not None:
                    charts.append(SpectrumChart(drawn))
        return charts

    def charts_for_chain(self, entries) -> list:
        """The chain's own chart: each step's final energy, side by side.

        A step whose file is gone still has its number when the record it was
        opened from states one, so the profile comes from the record then and
        the picture is not lost with the file.
        """
        record = (self._aggregate or {}).get("record")
        points = []
        for entry in entries:
            if entry.get("kind") != "file":
                continue
            text = entry.get("text", "") or ""
            energy = orca_parser.parse_final_energy_eh(text) if text else None
            if energy is None and record is not None:
                energy = chain_record_module.energy_for(record, entry["label"])
            points.append((entry["label"], energy))
        return [ProfileChart(points)] if len(points) >= 2 else []

    def charts_for_selection(self) -> list:
        if not self._file_entries:
            return []
        entry = self._file_entries[self._selected_file]
        if entry.get("kind") == "aggregate":
            if len(self._file_entries) > 1:
                return self.charts_for_chain(self._file_entries)
            result = self._aggregate.get("result")
            if result is None:
                return []
            return self.charts_for_file(result.output_text or "",
                                        result.log_path or "")
        return self.charts_for_file(entry.get("text", "") or "",
                                    entry.get("path", "") or "")

    def open_summary_page(self) -> None:
        """The whole summary in its own window, scrollable and resizable."""
        if not self.summary.has_content():
            return
        page = getattr(self, "summary_page", None)
        if page is None:
            # A lambda, not the bound method: the page then calls whatever
            # save_report is at the moment he presses the button.
            page = SummaryPage(self.summary.as_text(), self,
                               save=lambda: self.save_report())
            self.summary_page = page
        else:
            page.set_text(self.summary.as_text())
        page.set_charts(self.charts_for_selection())
        page.show()
        page.raise_()
        page.activateWindow()

    def _refresh_summary_page(self, _has_content: bool = False) -> None:
        """Keep an open page in step with the pane it copies."""
        page = getattr(self, "summary_page", None)
        if page is None:
            return
        if self.summary.has_content():
            page.set_text(self.summary.as_text())
            page.set_charts(self.charts_for_selection())

    def report_text(self) -> str:
        """The whole report: header, the summary as shown, then the outputs."""
        header = self._report_header or {}
        lines = ["ORCA Workbench report", "=====================", ""]

        def row(title: str, value: str) -> None:
            lines.append(f"{title:<15} {value}")

        row("Job name", header.get("name") or "job")
        row("Job type", header.get("job") or "not known")
        row("Method", header.get("method") or "not set")
        row("Basis", header.get("basis") or "not set")
        row("Extra keywords", header.get("extra") or "none")
        cores = int(header.get("cores") or 0)
        if cores:
            maxcore = int(header.get("maxcore") or 0)
            row("Cores", f"{cores}  (%pal nprocs {cores} end, "
                         f"%maxcore {maxcore} MB per process)")
        row("Written", time.strftime("%Y-%m-%d %H:%M"))

        lines.extend([
            "",
            "Summary, as the window shows it",
            "-------------------------------",
            self.summary.as_text(),
            "",
        ])
        for path in self._report_files:
            name = os.path.basename(path)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    body = handle.read()
            except OSError as error:
                body = f"(this file could not be read: {error})"
            lines.append(f"===== {name} =====")
            lines.append(body.rstrip("\n"))
            lines.append("")
        return "\n".join(lines) + "\n"

    def save_report(self) -> None:
        """Save the run as one text file, beside the outputs he already has."""
        if not self.summary.has_content():
            return
        folder = self.folder or self.settings.last_directory() or os.getcwd()
        name = (self._report_header.get("name") or "job") + "_report.txt"
        start = os.path.join(folder, name)
        chosen, _chosen_filter = QFileDialog.getSaveFileName(
            self, "Save report", start, "Text files (*.txt);;All files (*)"
        )
        if not chosen:
            return
        if os.path.exists(chosen):
            answer = QMessageBox.question(
                self,
                "Replace this file?",
                f"{os.path.basename(chosen)} is already in that folder. "
                "Replace it?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        text = self.report_text()
        try:
            with open(chosen, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            problem = f"The report could not be written to {chosen}: {error}"
            self.show_banner(problem)
            self.log_view.appendPlainText(f"--- {problem}")
            return
        self.log_view.appendPlainText(f"--- report written to: {chosen}")

    def stop_job(self) -> None:
        if self.runner.is_running():
            self.state_label.setText("Stopping")
            self.runner.stop()

    def _resolve_executable(self) -> tuple[str | None, str]:
        configured = self.settings.orca_path().strip()
        if configured:
            if is_runnable(configured):
                return configured, ""
            return None, (
                f"ORCA was not found at {configured}. That file is not there, or it "
                "is there and cannot be run. Set the right path in "
                "Settings > ORCA executable."
            )
        found, tried = find_orca()
        if found:
            return found, ""
        return None, (
            "ORCA was not found. I looked for it at "
            + describe_tried(tried)
            + ", and on your PATH. Set the path to orca.exe in "
            "Settings > ORCA executable."
        )

    # ------------------------------------------------------------------
    # runner signals
    # ------------------------------------------------------------------
    def _on_started(self, command: str) -> None:
        self.run_action.setEnabled(False)
        self.stop_action.setEnabled(True)
        self.state_label.setText("Running")

    def _on_output(self, text: str) -> None:
        cursor = self.log_view.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(text)
        self.log_view.setTextCursor(cursor)
        self.log_view.ensureCursorVisible()

    def _on_finished(self, result: RunResult) -> None:
        if self._logp is not None:
            self._logp_finished(result)
            return
        if self._chain is not None:
            self._chain_finished(result)
            return
        self._last_result = result
        self._output_path = result.log_path or ""
        if result.log_path and os.path.exists(result.log_path):
            self._remember_output(result.log_path)
        self._note_report_file(result.log_path)
        self._update_analysis_actions()
        self.run_action.setEnabled(True)
        self.stop_action.setEnabled(False)
        self.state_label.setText("Finished")

        summary = orca_parser.summarize(result.output_text)
        end_line = result.describe_end()
        if result.stopped_by_user:
            self.summary.show_summary(summary, end_line)
            self.state_label.setText("Stopped")
        elif summary.terminated_normally:
            self.summary.show_summary(summary, end_line)
            # A job that finished in this folder is the one worth pointing at
            # next time a folder looks like the reason a job died.
            if self.folder:
                self._last_good_folder = self.folder
        else:
            rejection = orca_parser.parse_input_rejection(result.output_text)
            if rejection:
                # The run never started, so the summary would only say "did not
                # terminate normally", which is true and useless.
                self.summary.show_problem(rejection)
                self.show_banner(f"{rejection} {end_line}")
                self.state_label.setText("Input rejected")
            else:
                self.summary.show_summary(summary, end_line)
                headline = self._failure_headline(result, summary)
                self.show_banner(headline)

        rows, block, block_label = [], "", ""
        if not result.stopped_by_user and summary.terminated_normally:
            folder = (os.path.dirname(self._output_path)
                      if self._output_path else "")
            rows, block, block_label = job_results(
                self.job_box.currentData(), result.output_text,
                spectrum=self._esd_spectrum_file(result, folder),
            )
            self.summary.show_job_results(rows, block, block_label)
        else:
            self.summary.clear_job_results()
        # One output file: the pane is that file's summary, and the chooser
        # stays out of the way until a run has more than one file.
        self.set_file_entries(
            [{"label": os.path.basename(result.log_path) if result.log_path
              else "this run", "kind": "aggregate"}],
            {
                "summary": summary, "end_line": end_line, "rows": rows,
                "block": block, "block_label": block_label, "result": result,
                "path": result.log_path or "",
                "files": list(self._report_files),
                "header": dict(self._report_header),
            },
        )

        self.log_view.appendPlainText("")
        self.log_view.appendPlainText(f"--- {end_line}")
        if result.log_path:
            self.log_view.appendPlainText(f"--- output kept in: {result.log_path}")

        # The geometry ORCA says it used. The window's own 3D view follows the
        # run: after an optimisation the geometry it drew on the way in is not
        # the geometry the run ended on, and the second one is what matters.
        final_atoms = None
        if summary.terminated_normally:
            final_atoms = self._show_run_geometry(
                result.output_text,
                os.path.basename(result.log_path) if result.log_path else "",
            )
        # Avogadro gets the same geometry, when it is up.
        if final_atoms and self.avogadro_bridge.is_connected() \
                and not self.avogadro_bridge.is_busy():
            width, height = self.avogadro.picture_size()
            self.avogadro_bridge.push(
                final_atoms, "coordinates ORCA reported for this run", width, height
            )
        self._update_analysis_actions()
        self.job_finished.emit()

    def _update_analysis_actions(self) -> None:
        """The analysis views need a finished run; say so when there is none."""
        text = getattr(self, "_last_result", None)
        loaded = bool(text is not None and (text.output_text or "").strip())
        if loaded:
            name = (os.path.basename(self._output_path) if self._output_path
                    else "the run in this window")
            self.output_label.setText(f"Output: {name}")
        else:
            self.output_label.setText(
                "Output: none yet. Run a job, or use File > Open output…")
        self.analysis_hint.setVisible(not loaded)
        for action in self.analysis_actions.values():
            action.setEnabled(loaded)

    def orca_search_paths(self) -> list[str]:
        """Every orca.exe worth looking beside, in the order the app uses them.

        The runner takes the configured path when it is set, otherwise whatever
        find_orca() turns up; orca_plot sits in that same folder, so the
        orbital window has to look in the same places the runs actually use.
        """
        paths: list[str] = []
        configured = self.settings.orca_path().strip()
        if configured:
            paths.append(configured)
        found, tried = find_orca()
        if found:
            paths.append(found)
        paths.extend(tried)
        return paths

    # ------------------------------------------------------------------
    # descriptors
    # ------------------------------------------------------------------
    def descriptor_set(self):
        """Every descriptor for the molecule on screen, and the last run's.

        Built fresh each time: the geometry, the charge and the last output are
        all things that change while the window is open, and a descriptor table
        that lagged behind them would be a table of the wrong molecule.
        """
        result = getattr(self, "_last_result", None)
        text = (result.output_text if result is not None else "") or ""
        orbitals = orca_parser.parse_orbital_energies(text) if text else None
        gap = orca_parser.parse_homo_lumo_gap(text) if text else None
        energy = orca_parser.parse_final_energy_eh(text) if text else None
        dipole = orca_parser.parse_dipole_moment(text) if text else None
        quantum_note = ""
        if text and self.atoms:
            # The output carries the geometry ORCA actually used. If its atoms
            # are not this molecule's, its orbital energies are not this
            # molecule's either, so they are left out and the reason is said.
            used = orca_parser.parse_cartesian_coordinates(text)
            if used:
                here = [atom.symbol for atom in self.atoms]
                there = [atom.symbol for atom in used]
                if here != there:
                    orbitals = gap = energy = dipole = None
                    quantum_note = (
                        f"The last run was on a different molecule ({len(there)} "
                        f"atoms: {_formula_text(there)}), so its quantum numbers "
                        f"are not shown against this one ({len(here)} atoms: "
                        f"{_formula_text(here)}). Run this geometry to fill them."
                    )
        return descriptors_module.for_molecule(
            list(self.atoms),
            self.bonds or None,
            int(self.charge_spin.value()),
            orbitals=orbitals,
            gap=gap,
            energy_eh=energy,
            dipole=dipole,
            name=self.source_name or "the loaded geometry",
            quantum_note=quantum_note,
        )

    def _descriptors_dialog(self) -> DescriptorsDialog:
        stem = os.path.splitext(os.path.basename(self.source_name))[0] or "molecule"
        return DescriptorsDialog(
            self.descriptor_set, self,
            molecule_name=self.source_name, stem=stem,
        )

    def open_descriptors(self) -> None:
        if not self.atoms:
            self.show_problem(
                "There is no geometry loaded, so there is nothing to describe. Open "
                "a file, paste coordinates, or insert a molecule first."
            )
            return
        dialog = self._descriptors_dialog()
        dialog.exec()

    def stereo_report(self):
        """Both answers for the molecule on screen, built fresh each time."""
        return stereo_module.report(
            list(self.atoms), self.bonds or None, int(self.charge_spin.value()),
            atom_labels=self.atom_labels or None,
        )

    def open_stereo(self) -> None:
        if not self.atoms:
            self.show_problem(
                "There is no geometry loaded, so there is no stereochemistry to "
                "read. Open a file, paste coordinates, or insert a molecule first."
            )
            return
        StereoDialog(self.stereo_report, self,
                     molecule_name=self.source_name or "the loaded geometry").exec()

    def export_qspr_row(self) -> None:
        """The Descriptors page's own export, reachable from the menu."""
        if not self.atoms:
            self.show_problem(
                "There is no geometry loaded, so there is no row to export."
            )
            return
        dialog = self._descriptors_dialog()
        dialog.export_csv()
        dialog.close()

    def open_analysis(self, key: str) -> None:
        result = getattr(self, "_last_result", None)
        text = result.output_text if result is not None else ""
        dialog = AnalysisDialog(
            analysis.section(key, text or ""), self,
            output_path=getattr(result, "log_path", None),
            orca_paths=self.orca_search_paths(),
            bridge=self.avogadro_bridge,
            output_text=text or "",
            load_geometry=self._load_geometry_from_view,
            orbital_output_path=self.orbital_output_path(),
        )
        # A mode picked in the IR/Raman table is drawn on the atoms behind the
        # dialog, so closing it leaves the figure he asked for on screen.
        dialog.mode_chosen.connect(self.show_mode_displacements)
        dialog.exec()

    def orbital_output_path(self) -> str | None:
        """The run whose orbitals these are, not the record that names it.

        Orbital data lives in a run's .gbw, written beside that run's own
        output. A chain record is assembled from several runs and no run writes
        a .gbw named after the chain, so asking for one beside the record finds
        nothing while the step's own file sits in the same folder. The record
        resolves to its steps: the first step whose .gbw is there wins, and when
        none is, the first step is named, so the message points at a path a run
        could actually have written.
        """
        result = getattr(self, "_last_result", None)
        path = getattr(result, "log_path", None)
        if not path:
            return None
        if orbitals.gbw_path(path):
            return path
        others = [entry.get("path") or "" for entry in
                  getattr(self, "_file_entries", [])]
        others = [candidate for candidate in others
                  if candidate and os.path.abspath(candidate) != os.path.abspath(path)]
        for candidate in others:
            if orbitals.gbw_path(candidate):
                return candidate
        if others:
            return others[0]
        return path

    def _load_geometry_from_view(self, atoms, label: str) -> None:
        """A geometry handed over by an analysis view, such as one conformer."""
        self.set_atoms(list(atoms), label)

    def _on_failed_to_start(self, message: str) -> None:
        self.run_action.setEnabled(True)
        self.stop_action.setEnabled(False)
        self.state_label.setText("Not started")
        self.show_problem(message)
        self.log_view.appendPlainText("--- nothing was started.")
        self.log_view.appendPlainText(f"--- {message}")
        self.job_finished.emit()

    def _failure_headline(self, result: RunResult, summary: orca_parser.Summary) -> str:
        rejection = orca_parser.parse_input_rejection(result.output_text)
        if rejection:
            return f"{rejection} {result.describe_end()}"
        if "error termination in startup" in (result.output_text or "").lower():
            return self._startup_failure(result)
        if summary.error_line:
            return (
                f"ORCA stopped with an error: {summary.error_line}. "
                f"{result.describe_end()} Nothing in the summary below is usable."
            )
        return (
            "ORCA did not print its normal-termination banner, so this run did not "
            f"finish cleanly. {result.describe_end()}"
        )

    def _startup_failure(self, result: RunResult) -> str:
        """ORCA aborted before it read the molecule: say where and what to check.

        His own job aborted this way in a Downloads folder and ran in a Desktop
        folder, same input and same settings, so the folder leads the message.
        """
        folder = self.folder or "the run folder"
        return (
            "ORCA stopped before it read the molecule: it aborted in its startup "
            "phase, which is its launcher and its working folder rather than the "
            f"chemistry. The run folder was {folder}. A folder a sync client "
            "watches (OneDrive, Dropbox, Google Drive, iCloud) is the usual "
            "cause: it moves or locks the files while ORCA writes them, and the "
            "same job in a plain local folder runs. Check too that ORCA can start "
            "the number of processes asked for, and that the memory per process is "
            "memory this machine has. The output's first lines name the command it "
            f"tried. {result.describe_end()}"
        )

    def check_run_folder(self, folder: str) -> str:
        """Write a file in the run folder and delete it; "" when that worked.

        ORCA writes its input, its .gbw and its scratch files into the folder it
        runs in, and aborts in Startup when it cannot. Asking the operating
        system, rather than a list of folder names, catches what actually
        happens: a read-only folder, a permission the account lacks, a policy, a
        full disk, a path that is a reparse point. His own folder aborted in
        Startup and the folder beside it did not, with the same input.
        """
        where = folder or ""
        if not where:
            return ""
        name = os.path.join(where, ".orca-workbench-write-test")
        try:
            os.makedirs(where, exist_ok=True)
            with open(name, "w", encoding="utf-8") as handle:
                handle.write("ORCA Workbench writes this file and deletes it "
                             "to check that a job can run here.\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.remove(name)
        except OSError as error:
            reason = error.strerror or str(error)
            code = f" (error {error.errno})" if error.errno else ""
            system = "Windows" if os.name == "nt" else "The system"
            return (
                f"This run folder cannot be written to: {where}. {system} "
                f"said: {reason}{code}. ORCA writes its input, its .gbw and its "
                "scratch files into the folder it runs in, and it stops in "
                "Startup when it cannot. A folder can refuse a write while "
                "looking ordinary: it may have been made by another program "
                "with permissions that leave this account out, it may be a "
                "junction or a shortcut dressed as a folder, or it may be on a "
                "removable or network drive that has gone away. Choose a folder "
                "on the local disk instead, such as a new folder on your "
                "Desktop, and run the job there."
            )
        return ""

    def warn_about_run_folder(self) -> bool:
        """Say it before the job aborts, not after. False when there is nothing."""
        message = " ".join(part for part in (
            syncfolders.folder_warning(self.folder, self._last_good_folder),
            syncfolders.space_warning(self.folder),
        ) if part)
        # Kept, because the run itself clears the banner: an advisory that the
        # job removes the moment it starts is an advisory nobody reads.
        self._run_folder_advisory = message
        if not message:
            return False
        self.show_banner(message)
        self.state_label.setText("Run folder")
        return True

    def _show_run_folder_advisory(self) -> None:
        """Put the run folder's advisory back after the run cleared the banner."""
        message = getattr(self, "_run_folder_advisory", "")
        if message:
            self.show_banner(message)
            self.state_label.setText("Run folder")

    # ------------------------------------------------------------------
    # messages
    # ------------------------------------------------------------------
    def show_banner(self, text: str) -> None:
        self.banner.setText(text)
        self.banner.show()

    def _hide_banner(self) -> None:
        self.banner.clear()
        self.banner.hide()

    def show_problem(self, message: str, state: str = "Problem") -> None:
        """One place for every plain-language problem in the window."""
        self.show_banner(message)
        self.summary.show_problem(message.split(".")[0])
        self.state_label.setText(state)

    # ------------------------------------------------------------------
    # settings and misc
    # ------------------------------------------------------------------
    def orca_executable(self) -> str:
        return self.settings.orca_path()

    def set_orca_executable(self, path: str) -> None:
        self.settings.set_orca_path(path)
        self._update_orca_label()

    def _update_orca_label(self) -> None:
        path = self.settings.orca_path().strip()
        if path:
            self.orca_status.setText(f"ORCA: {path}")
        else:
            found, _ = find_orca()
            self.orca_status.setText(
                f"ORCA: {found} (found automatically)" if found else "ORCA: not set"
            )

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(
            self.settings.orca_path(),
            self.settings.avogadro_path(),
            self.settings.avogadro_socket(),
            self,
        )
        if dialog.exec() == QDialog.Accepted:
            self.set_orca_executable(dialog.chosen_path())
            self.settings.set_avogadro_path(dialog.chosen_avogadro_path())
            self.settings.set_avogadro_socket(dialog.chosen_socket_name())

    def save_input_as(self) -> None:
        text = self.input_preview.toPlainText()
        folder, suggested, _ = self.job_paths()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the ORCA input", os.path.join(folder, suggested),
            "ORCA input (*.inp);;All files (*)",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as error:
            self.show_problem(f"The input file could not be written to {path}: {error}")
            return
        self.input_path_label.setText(f"Input file: {path}")


    def about_dialog(self) -> AboutDialog:
        """The About page, built from what is in this build."""
        return AboutDialog(self)

    def show_about(self) -> None:
        dialog = self.about_dialog()
        self._about = dialog
        dialog.exec()

    def show_presentation(self) -> None:
        """Open the deck carried inside this build, or say why it cannot."""
        path, problem = open_presentation()
        if not problem:
            return
        if problem == "missing":
            said = ("This build does not carry the presentation file, so there "
                    "is nothing to open.")
        elif problem == "copy":
            said = ("The presentation could not be written to a temporary "
                    "folder, so it could not be opened.")
        else:
            said = ("The presentation was written to\n" + path +
                    "\nbut this machine has no program set to open a .pptx.")
        QMessageBox.warning(self, "Presentation", said)

    def closeEvent(self, event) -> None:
        if self.runner.is_running():
            self.runner.stop()
        # Remember the size and place to come back to, taking the normal
        # geometry so a maximised window still remembers a sane one.
        self._save_splitters()
        self.settings.set_window_size(window_placement.remembered_size(self))
        self.settings.set_window_position(window_placement.remembered_position(self))
        self.settings.sync()
        super().closeEvent(event)
