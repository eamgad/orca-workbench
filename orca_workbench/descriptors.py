"""Molecular descriptors for the loaded molecule, and the quantum ones from a run.

No Qt in this module. RDKit does the chemistry; this file decides which
descriptors are asked for, in what order, with what unit and with what source,
so the page, the CSV export and the tests all read one table.

Two rules run through it:

* A number that cannot be computed honestly is not printed. A molecule whose
  bonds cannot be got is reported with the reason instead of a table of
  plausible values, and a quantum number that no run has produced is empty.
* Every quantum value says what it is: these are Koopmans-style numbers taken
  from ORCA's printed orbital energies, not measured ionisation potentials.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

CONSTITUTIONAL = "constitutional"
TOPOLOGICAL = "topological"
GEOMETRICAL = "geometrical"
ELECTROSTATIC = "electrostatic"
SURFACE = "surface"
QUANTUM = "quantum"

GROUPS = (
    (CONSTITUTIONAL, "Constitutional"),
    (TOPOLOGICAL, "Topological"),
    (GEOMETRICAL, "Geometrical"),
    (ELECTROSTATIC, "Electrostatic"),
    (SURFACE, "Surface area (VSA)"),
    (QUANTUM, "Quantum"),
)

# The fixed seed a generated conformation is embedded with, so the same flat
# geometry always gives the same geometrical numbers.
EMBED_SEED = 0xF00D

SURFACE_NOTE = (
    "This group is RDKit's VSA family: the molecular surface area split into bins "
    "by each atom's contribution to logP (SlogP_VSA) and to molar refractivity "
    "(SMR_VSA), plus Labute's approximate surface area. The charge-binned "
    "PEOE_VSA family sits under Electrostatic, beside the charges it is computed "
    "from. The classic Stanton-Smith CPSA set is not in RDKit, so it is not here, "
    "and nothing in this group is labelled as if it were."
)

# Hartree to kcal/mol, the CODATA value ORCA itself prints with
# (1 Eh = 627.5094740631 kcal/mol).
EH_TO_KCAL = 627.5094740631


@dataclass(frozen=True)
class Descriptor:
    """One row: what it is called, its value, and where the number came from."""

    name: str
    value: float | int | str | None
    group: str
    unit: str = ""
    source: str = ""

    @property
    def empty(self) -> bool:
        return self.value is None or self.value == ""


@dataclass
class Prepared:
    """The molecule RDKit will work on, or why there is not one."""

    mol: object = None
    bonds_from: str = ""          # "the file" or "the coordinates"
    note: str = ""                # one plain sentence, shown on the page
    problem: str = ""             # set when there is no usable molecule


@dataclass
class DescriptorSet:
    """The rows for one molecule, plus the notes the page has to show."""

    rows: list[Descriptor] = field(default_factory=list)
    bonds_from: str = ""
    note: str = ""
    problem: str = ""
    molecule_name: str = ""
    # Which conformation the geometrical descriptors describe: the loaded one, or
    # one generated here because the geometry was flat.
    geometry_note: str = ""
    # Set when a run's output is there but belongs to another geometry, so the
    # page can say why the quantum columns are empty rather than show one
    # molecule's structure beside another's orbital energies.
    quantum_note: str = ""

    def of(self, group: str) -> list[Descriptor]:
        return [row for row in self.rows if row.group == group]

    @property
    def usable(self) -> bool:
        return not self.problem

    def quantum_rows(self) -> list[Descriptor]:
        return self.of(QUANTUM)

    @property
    def quantum_empty(self) -> bool:
        return all(row.empty for row in self.quantum_rows())


# ----------------------------------------------------------------------
# the molecule
# ----------------------------------------------------------------------
PERCEPTION_FAILED = (
    "The bonds could not be worked out from these coordinates, so no "
    "descriptors are shown: a descriptor computed on a wrong bond graph would be "
    "a wrong number that looks right. Check the charge in the job form and that "
    "the geometry is a real 3D structure, or load a .mol or .sdf file, which "
    "states its own bonds."
)


def _rdkit():
    """RDKit, imported here so a missing install names itself once."""
    from rdkit import Chem
    from rdkit.Chem import rdDetermineBonds

    return Chem, rdDetermineBonds


def molecule_from(atoms, bonds=None, charge: int = 0) -> Prepared:
    """An RDKit molecule from the atoms on screen.

    The bonds the file stated are used when they are there, because a molfile
    or an SD file knows its own bond orders and aromaticity. Without them, as
    with an .xyz or pasted coordinates, they are perceived from the geometry
    with RDKit's rdDetermineBonds, using the charge from the job form. When
    neither works the result carries the reason and no molecule.
    """
    if not atoms:
        return Prepared(problem="There is no geometry loaded, so there is nothing "
                               "to describe.")
    try:
        Chem, rdDetermineBonds = _rdkit()
    except Exception:  # noqa: BLE001 - a missing RDKit is a fact to report
        return Prepared(problem="RDKit is not available in this build, so the "
                               "descriptors cannot be computed.")

    molecule = Chem.RWMol()
    for atom in atoms:
        try:
            rd_atom = Chem.Atom(atom.symbol)
        except Exception:  # noqa: BLE001 - an element RDKit does not know
            return Prepared(
                problem=f"RDKit does not know the element {atom.symbol!r}, so the "
                        "molecule cannot be built from this geometry."
            )
        molecule.AddAtom(rd_atom)

    conformer = Chem.Conformer(len(atoms))
    conformer.Set3D(True)
    for index, atom in enumerate(atoms):
        conformer.SetAtomPosition(index, (float(atom.x), float(atom.y), float(atom.z)))
    molecule.AddConformer(conformer, assignId=True)

    used_file_bonds = False
    if bonds:
        try:
            _add_bonds(Chem, molecule, bonds, len(atoms))
            Chem.SanitizeMol(molecule)
            used_file_bonds = True
        except Exception:  # noqa: BLE001 - fall back to perception, say so
            molecule = _without_bonds(Chem, atoms)

    if used_file_bonds:
        return Prepared(
            mol=molecule.GetMol(),
            bonds_from="the file",
            note="Bonds, bond orders and aromaticity are the ones the file "
                 "states; nothing was perceived.",
        )

    prepared = _perceive(Chem, rdDetermineBonds, molecule, charge)
    if prepared.mol is not None and bonds:
        prepared.note = (
            "The bonds the file states did not make a valid molecule, so they "
            "were perceived from the coordinates instead. "
            + prepared.note
        )
    return prepared


def _without_bonds(Chem, atoms):
    molecule = Chem.RWMol()
    for atom in atoms:
        molecule.AddAtom(Chem.Atom(atom.symbol))
    conformer = Chem.Conformer(len(atoms))
    conformer.Set3D(True)
    for index, atom in enumerate(atoms):
        conformer.SetAtomPosition(index, (float(atom.x), float(atom.y), float(atom.z)))
    molecule.AddConformer(conformer, assignId=True)
    return molecule


def _add_bonds(Chem, molecule, bonds, atom_count: int) -> None:
    orders = {
        1: Chem.BondType.SINGLE,
        2: Chem.BondType.DOUBLE,
        3: Chem.BondType.TRIPLE,
        4: Chem.BondType.AROMATIC,
    }
    for first, second, order in bonds:
        if not (0 <= first < atom_count and 0 <= second < atom_count):
            raise ValueError("a bond names an atom that is not there")
        bond_type = orders.get(int(order))
        if bond_type is None:
            raise ValueError(f"bond order {order} is not one ORCA or a molfile uses")
        molecule.AddBond(int(first), int(second), bond_type)
        if bond_type == Chem.BondType.AROMATIC:
            # A molfile's order 4 marks an aromatic bond; RDKit wants the atoms
            # flagged as well before it will sanitise the ring.
            for index in (int(first), int(second)):
                molecule.GetAtomWithIdx(index).SetIsAromatic(True)


def _perceive(Chem, rdDetermineBonds, molecule, charge: int) -> Prepared:
    try:
        rdDetermineBonds.DetermineBonds(molecule, charge=int(charge))
    except Exception as error:  # noqa: BLE001 - RDKit raises many types here
        detail = str(error).strip().splitlines()[0] if str(error).strip() else ""
        return Prepared(
            problem=PERCEPTION_FAILED,
            note=(f"RDKit said: {detail}" if detail else ""),
        )
    return Prepared(
        mol=molecule.GetMol(),
        bonds_from="the coordinates",
        note=("This geometry came without bonds, so they were perceived from the "
              "coordinates with RDKit's rdDetermineBonds at the charge in the job "
              "form."),
    )


# ----------------------------------------------------------------------
# the descriptors
# ----------------------------------------------------------------------
ELEMENTS = ("C", "H", "N", "O", "S", "P", "F", "Cl", "Br", "I")


def constitutional(mol) -> list[Descriptor]:
    """What the formula and the connectivity alone say."""
    from rdkit.Chem import Crippen, Descriptors, rdMolDescriptors

    rows: list[Descriptor] = []

    def add(name, value, unit=""):
        rows.append(Descriptor(name, value, CONSTITUTIONAL, unit, "RDKit"))

    add("Molecular formula", rdMolDescriptors.CalcMolFormula(mol))
    add("Molecular weight", round(Descriptors.MolWt(mol), 4), "g/mol")
    add("Exact molecular weight", round(Descriptors.ExactMolWt(mol), 6), "g/mol")

    counts = _element_counts(mol)
    for symbol in ELEMENTS:
        add(f"{symbol} atoms", counts.get(symbol, 0))
    heavy = mol.GetNumHeavyAtoms()
    add("Heavy atoms", heavy)
    add("Heteroatoms", heavy - counts.get("C", 0))

    bond_counts = _bond_counts(mol)
    add("Bonds", mol.GetNumBonds())
    add("Single bonds", bond_counts.get("single", 0))
    add("Double bonds", bond_counts.get("double", 0))
    add("Triple bonds", bond_counts.get("triple", 0))
    add("Aromatic bonds", bond_counts.get("aromatic", 0))

    add("Rings", rdMolDescriptors.CalcNumRings(mol))
    add("Aromatic rings", rdMolDescriptors.CalcNumAromaticRings(mol))
    add("Aliphatic rings", rdMolDescriptors.CalcNumAliphaticRings(mol))
    add("H-bond donors (Lipinski)", rdMolDescriptors.CalcNumHBD(mol))
    add("H-bond acceptors (Lipinski)", rdMolDescriptors.CalcNumHBA(mol))
    add("Rotatable bonds", rdMolDescriptors.CalcNumRotatableBonds(mol))
    add("TPSA", round(Descriptors.TPSA(mol), 4), "A**2")
    add("Crippen logP", round(Crippen.MolLogP(mol), 4))
    add("Crippen molar refractivity", round(Crippen.MolMR(mol), 4), "cm**3/mol")
    add("Fraction Csp3", round(rdMolDescriptors.CalcFractionCSP3(mol), 4))

    from rdkit import Chem

    centres = Chem.FindMolChiralCenters(mol, includeUnassigned=True,
                                        useLegacyImplementation=False)
    defined = sum(1 for _index, label in centres if label != "?")
    add("Stereocentres (defined)", defined)
    add("Stereocentres (undefined)", len(centres) - defined)
    return rows


def topological(mol) -> list[Descriptor]:
    """The graph indices, RDKit's own where it has one, worked out here where not."""
    from rdkit.Chem import Descriptors

    rows: list[Descriptor] = []

    def add(name, value, source="RDKit"):
        rows.append(Descriptor(name, value, TOPOLOGICAL, "", source))

    add("Wiener index", wiener_index(mol), "worked out here from the distance matrix")
    add("Zagreb M1", zagreb_m1(mol), "worked out here from the atom degrees")
    add("Zagreb M2", zagreb_m2(mol), "worked out here from the bond degrees")
    add("Balaban J", round(Descriptors.BalabanJ(mol), 4))
    add("Bertz complexity", round(Descriptors.BertzCT(mol), 4))
    add("Hall-Kier alpha", round(Descriptors.HallKierAlpha(mol), 4))
    for number in (1, 2, 3):
        add(f"Kappa {number}",
            round(getattr(Descriptors, f"Kappa{number}")(mol), 4))
    for number in range(5):
        add(f"Chi {number}", round(chi_index(mol, number), 4),
            "worked out here: Kier-Hall paths of that length")
        add(f"Chi {number}v",
            round(getattr(Descriptors, f"Chi{number}v")(mol), 4))
        add(f"Kier shape chi {number}",
            round(getattr(Descriptors, f"Chi{number}n")(mol), 4))
    add("E-state index (sum)", round(e_state_sum(mol), 4),
        "worked out here: the sum of RDKit's per-atom E-state values")
    return rows


def geometrical(mol) -> list[Descriptor]:
    """The shape of the 3D conformer: its inertia, its spread, its flatness."""
    from rdkit.Chem import Descriptors3D, rdMolDescriptors

    rows: list[Descriptor] = []
    source = "RDKit, measured on the 3D conformer"

    def add(name, value, unit=""):
        rows.append(Descriptor(name, value, GEOMETRICAL, unit, source))

    add("PMI1", round(Descriptors3D.PMI1(mol), 6), "amu A**2")
    add("PMI2", round(Descriptors3D.PMI2(mol), 6), "amu A**2")
    add("PMI3", round(Descriptors3D.PMI3(mol), 6), "amu A**2")
    add("NPR1", round(Descriptors3D.NPR1(mol), 6))
    add("NPR2", round(Descriptors3D.NPR2(mol), 6))
    add("Radius of gyration", round(Descriptors3D.RadiusOfGyration(mol), 6), "A")
    add("Asphericity", round(Descriptors3D.Asphericity(mol), 6), "A**2")
    add("Eccentricity", round(Descriptors3D.Eccentricity(mol), 6))
    add("Spherocity index", round(Descriptors3D.SpherocityIndex(mol), 6))
    add("Inertial shape factor", round(Descriptors3D.InertialShapeFactor(mol), 6))
    add("PBF (plane of best fit)", round(Descriptors3D.PBF(mol), 6), "A")

    # RDKit returns the 3D autocorrelation as one vector and publishes no name
    # per element, so the elements are numbered rather than given names that
    # would suggest DRAGON's MORSE ones.
    values = rdMolDescriptors.CalcAUTOCORR3D(mol)
    for index, value in enumerate(values, start=1):
        rows.append(Descriptor(
            f"AUTOCORR3D {index:02d}", round(float(value), 6), GEOMETRICAL, "",
            "RDKit's AUTOCORR3D vector, in RDKit's own order",
        ))
    return rows


def electrostatic(mol) -> list[Descriptor]:
    """The Gasteiger charges, and the surface area binned by them."""
    from rdkit import Chem
    from rdkit.Chem import AllChem, rdMolDescriptors

    rows: list[Descriptor] = []
    source = "RDKit, Gasteiger charges"

    def add(name, value, unit=""):
        rows.append(Descriptor(name, value, ELECTROSTATIC, unit, source))

    charged = Chem.Mol(mol)
    try:
        AllChem.ComputeGasteigerCharges(charged)
        charges = []
        for atom in charged.GetAtoms():
            try:
                value = atom.GetDoubleProp("_GasteigerCharge")
            except KeyError:
                continue
            if math.isfinite(value):
                charges.append(float(value))
    except Exception:  # noqa: BLE001 - reported as an empty group, not a crash
        charges = []

    if charges:
        add("Gasteiger charge, minimum", round(min(charges), 6), "e")
        add("Gasteiger charge, maximum", round(max(charges), 6), "e")
        add("Gasteiger charge, mean", round(sum(charges) / len(charges), 6), "e")
        add("Gasteiger charge, mean absolute",
            round(sum(abs(value) for value in charges) / len(charges), 6), "e")
    else:
        for name in ("Gasteiger charge, minimum", "Gasteiger charge, maximum",
                     "Gasteiger charge, mean", "Gasteiger charge, mean absolute"):
            add(name, None, "e")

    # PEOE_VSA: the surface area in bins of the Gasteiger charge of the atom it
    # belongs to. This RDKit exposes the family as one vector, not as PEOE_VSA1
    # and so on, so the bins are numbered here in the order RDKit returns them.
    try:
        bins = list(rdMolDescriptors.PEOE_VSA_(charged))
    except Exception:  # noqa: BLE001
        bins = []
    for index in range(14):
        value = round(float(bins[index]), 6) if index < len(bins) else None
        rows.append(Descriptor(f"PEOE_VSA{index + 1}", value, ELECTROSTATIC, "A**2",
                               "RDKit, surface area in Gasteiger-charge bins"))
    return rows


def surface(mol) -> list[Descriptor]:
    """The rest of RDKit's VSA family, and Labute's approximate surface area."""
    from rdkit.Chem import rdMolDescriptors

    rows: list[Descriptor] = []

    def add(name, value, where):
        rows.append(Descriptor(name, value, SURFACE, "A**2", where))

    for family, count, where in (
        ("SlogP_VSA", 12, "RDKit, surface area in bins of the atom's logP contribution"),
        ("SMR_VSA", 10, "RDKit, surface area in bins of the atom's molar refractivity"),
    ):
        function = getattr(rdMolDescriptors, f"{family}_", None)
        bins = []
        if function is not None:
            try:
                bins = list(function(mol))
            except Exception:  # noqa: BLE001
                bins = []
        for index in range(count):
            value = round(float(bins[index]), 6) if index < len(bins) else None
            add(f"{family}{index + 1}", value, where)

    try:
        asa = round(float(rdMolDescriptors.CalcLabuteASA(mol)), 6)
    except Exception:  # noqa: BLE001
        asa = None
    rows.append(Descriptor("Labute ASA", asa, SURFACE, "A**2",
                           "RDKit, Labute's approximate surface area"))
    return rows


def _embedded(mol):
    """A conformer generated here, or None when RDKit cannot make one."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    try:
        work = Chem.AddHs(Chem.Mol(mol))
        params = AllChem.ETKDGv3()
        params.randomSeed = EMBED_SEED
        if AllChem.EmbedMolecule(work, params) != 0:
            return None
        return work
    except Exception:  # noqa: BLE001 - a geometry that cannot be embedded is a fact
        return None


def geometry_rows(mol, atoms) -> tuple[list[Descriptor], str]:
    """The geometrical rows, and the sentence saying which conformation they mean.

    A flat geometry (every z is 0, which is what a drawing looks like) has no
    shape to measure, so a conformation is generated at a fixed seed and the
    note says so. A real 3D geometry is measured as it stands. The two are never
    mixed silently: whichever it is, the page says which.
    """
    has_3d = any(abs(float(atom.z)) > 0.0 for atom in atoms)
    if has_3d:
        return geometrical(mol), (
            "The geometrical descriptors are measured on the 3D geometry as it is "
            "in the table, not on an optimised structure."
        )
    work = _embedded(mol)
    if work is None:
        return [], (
            "The geometrical descriptors are missing: this geometry has no 3D "
            "coordinates (every z is 0) and RDKit could not generate a "
            "conformation from it."
        )
    return geometrical(work), (
        "This geometry has no 3D coordinates (every z is 0), so the geometrical "
        "descriptors were computed on a conformation generated here with ETKDG at "
        f"a fixed seed ({EMBED_SEED:#x}), hydrogens added. They describe that "
        "generated conformation, not a geometry you loaded."
    )


def quantum(orbitals=None, gap=None, energy_eh=None, dipole=None) -> list[Descriptor]:
    """The quantum descriptors, from what the run printed.

    Every value here is Koopmans-style: the orbital energies ORCA printed are
    taken as minus the ionisation potential and minus the electron affinity.
    Nothing here is a measured quantity, and nothing is filled in when the run
    did not print the number it comes from.
    """
    rows: list[Descriptor] = []
    source = "ORCA output"

    def add(name, value, unit=""):
        rows.append(Descriptor(name, value, QUANTUM, unit, source))

    add("Total energy", None if energy_eh is None else round(energy_eh, 8), "Eh")
    add("Total energy",
        None if energy_eh is None else round(energy_eh * EH_TO_KCAL, 4), "kcal/mol")

    homo = lumo = None
    if orbitals:
        for index, occupancy, energy_eh_value, energy_ev in orbitals:
            if occupancy >= 0.5:
                homo = (energy_eh_value, energy_ev)
            elif homo is not None:
                lumo = (energy_eh_value, energy_ev)
                break
    if gap is not None and homo is None:
        # A gap without the pair it came from says nothing about the orbitals.
        homo = lumo = None

    add("E(HOMO)", None if homo is None else round(homo[1], 4), "eV")
    add("E(LUMO)", None if lumo is None else round(lumo[1], 4), "eV")
    add("HOMO-LUMO gap", None if gap is None else round(gap.ev, 4), "eV")

    if homo is not None and lumo is not None:
        ionisation = -homo[1]
        affinity = -lumo[1]
        hardness = (ionisation - affinity) / 2.0
        rows.extend([
            Descriptor("Ionisation potential", round(ionisation, 4), QUANTUM, "eV",
                       source + ", Koopmans: minus E(HOMO)"),
            Descriptor("Electron affinity", round(affinity, 4), QUANTUM, "eV",
                       source + ", Koopmans: minus E(LUMO)"),
            Descriptor("Absolute hardness", round(hardness, 4), QUANTUM, "eV",
                       source + ": (IP - EA) / 2"),
            Descriptor("Absolute softness",
                       None if hardness == 0 else round(1.0 / (2.0 * hardness), 6),
                       QUANTUM, "eV**-1", source + ": 1 / (2 x hardness)"),
            Descriptor("Electronegativity", round((ionisation + affinity) / 2.0, 4),
                       QUANTUM, "eV", source + ": (IP + EA) / 2"),
            Descriptor("Electrophilicity index",
                       None if hardness == 0 else round(
                           ((ionisation + affinity) / 2.0) ** 2 / (2.0 * hardness), 6),
                       QUANTUM, "eV", source + ": chi**2 / (2 x hardness)"),
        ])
    else:
        for name, unit, how in (
            ("Ionisation potential", "eV", "Koopmans: minus E(HOMO)"),
            ("Electron affinity", "eV", "Koopmans: minus E(LUMO)"),
            ("Absolute hardness", "eV", "(IP - EA) / 2"),
            ("Absolute softness", "eV**-1", "1 / (2 x hardness)"),
            ("Electronegativity", "eV", "(IP + EA) / 2"),
            ("Electrophilicity index", "eV", "chi**2 / (2 x hardness)"),
        ):
            rows.append(Descriptor(name, None, QUANTUM, unit, source + ", " + how))

    add("Dipole moment", None if dipole is None else round(dipole.debye, 6), "Debye")
    add("Dipole moment", None if dipole is None else round(dipole.au, 6), "a.u.")
    return rows


def for_molecule(atoms, bonds=None, charge: int = 0, orbitals=None, gap=None,
                 energy_eh=None, dipole=None, name: str = "",
                 quantum_note: str = "") -> DescriptorSet:
    """Every descriptor for the atoms on screen, with the notes the page shows."""
    prepared = molecule_from(atoms, bonds, charge)
    result = DescriptorSet(
        bonds_from=prepared.bonds_from, note=prepared.note,
        problem=prepared.problem, molecule_name=name, quantum_note=quantum_note,
    )
    if prepared.mol is None:
        # The quantum numbers do not depend on the bond graph, so they are still
        # offered when a run has produced them.
        result.rows = quantum(orbitals, gap, energy_eh, dipole)
        return result
    shape_rows, shape_note = geometry_rows(prepared.mol, atoms)
    result.geometry_note = shape_note
    result.rows = (constitutional(prepared.mol)
                   + topological(prepared.mol)
                   + shape_rows
                   + electrostatic(prepared.mol)
                   + surface(prepared.mol)
                   + quantum(orbitals, gap, energy_eh, dipole))
    return result


# ----------------------------------------------------------------------
# the two indices RDKit does not have
# ----------------------------------------------------------------------
def wiener_index(mol) -> int:
    """Sum of the shortest-path distances over every pair of atoms.

    The Wiener index of a connected graph: for every unordered pair of atoms,
    the number of bonds on the shortest path between them, added up. Hydrogens
    count, because they are vertices of the graph.
    """
    from rdkit import Chem

    if mol.GetNumAtoms() == 0:
        return 0
    distances = Chem.GetDistanceMatrix(mol)
    total = 0
    count = mol.GetNumAtoms()
    for first in range(count):
        for second in range(first + 1, count):
            total += int(distances[first][second])
    return total


def chi_index(mol, order: int) -> float:
    """The Kier-Hall connectivity chi of that order, on the whole graph.

    chi_t is the sum, over every path of t bonds, of 1 / sqrt(product of the
    degrees of its atoms). RDKit ships chi_0 and chi_1 and the valence and
    shape families, but not the plain chi_2 to chi_4, so they are worked out
    here from RDKit's own path enumeration. Hydrogens count: they are vertices
    of the graph, and the published values are for the hydrogen-filled graph.
    """
    from rdkit import Chem

    order = int(order)
    if order < 0:
        raise ValueError("a chi order cannot be negative")
    if order == 0:
        return sum(1.0 / math.sqrt(atom.GetDegree()) for atom in mol.GetAtoms())
    total = 0.0
    for path in Chem.FindAllPathsOfLengthN(mol, order, useBonds=True, useHs=True):
        # A path of t bonds visits t+1 atoms, and the atoms in the middle of it
        # are in two bonds: each atom's degree counts once, not once per bond.
        atoms = set()
        for bond_index in path:
            bond = mol.GetBondWithIdx(int(bond_index))
            atoms.add(bond.GetBeginAtomIdx())
            atoms.add(bond.GetEndAtomIdx())
        product = 1.0
        for atom_index in atoms:
            product *= mol.GetAtomWithIdx(atom_index).GetDegree()
        if product > 0:
            total += 1.0 / math.sqrt(product)
    return total


def zagreb_m1(mol) -> int:
    """The first Zagreb index: the sum of the squared atom degrees."""
    return sum(atom.GetDegree() ** 2 for atom in mol.GetAtoms())


def zagreb_m2(mol) -> int:
    """The second Zagreb index: the sum of degree x degree over every bond."""
    total = 0
    for bond in mol.GetBonds():
        total += (bond.GetBeginAtom().GetDegree()
                  * bond.GetEndAtom().GetDegree())
    return total


def e_state_sum(mol) -> float:
    """The molecule's E-state, as the sum of RDKit's per-atom values.

    RDKit computes an E-state value per atom (Kier-Hall); a molecule needs one
    number here, and the sum is the one this program prints, named as such.
    """
    from rdkit.Chem import EState

    values = list(EState.EStateIndices(mol))
    return float(sum(values)) if values else 0.0


def _element_counts(mol) -> dict[str, int]:
    counts: dict[str, int] = {}
    for atom in mol.GetAtoms():
        symbol = atom.GetSymbol()
        counts[symbol] = counts.get(symbol, 0) + 1
    return counts


def _bond_counts(mol) -> dict[str, int]:
    from rdkit import Chem

    counts: dict[str, int] = {}
    names = {
        Chem.BondType.SINGLE: "single",
        Chem.BondType.DOUBLE: "double",
        Chem.BondType.TRIPLE: "triple",
        Chem.BondType.AROMATIC: "aromatic",
    }
    for bond in mol.GetBonds():
        key = names.get(bond.GetBondType())
        if key is not None:
            counts[key] = counts.get(key, 0) + 1
    return counts


# ----------------------------------------------------------------------
# the export
# ----------------------------------------------------------------------
def qspr_columns(rows: list[Descriptor]) -> list[Descriptor]:
    """The columns of the QSPR row, in the order the groups are listed."""
    order = {key: index for index, (key, _label) in enumerate(GROUPS)}
    indexed = list(enumerate(rows))
    indexed.sort(key=lambda pair: (order.get(pair[1].group, 9), pair[0]))
    return [row for _index, row in indexed]


def csv_header(rows: list[Descriptor], name: str = "Molecule") -> str:
    """The header line: the molecule's name first, then every descriptor."""
    columns = [name] + [_column_title(row) for row in qspr_columns(rows)]
    return ",".join(_quote(value) for value in columns)


def csv_row(rows: list[Descriptor], molecule_name: str = "") -> str:
    """One row: the molecule's name, then one value per descriptor.

    A descriptor with no value is written as nothing between the commas, so a
    blank in the table is a blank in the file rather than a zero.
    """
    values = [molecule_name] + [_format_value(row) for row in qspr_columns(rows)]
    return ",".join(_quote(value) for value in values)


def csv_text(rows: list[Descriptor], molecule_name: str = "") -> str:
    return csv_header(rows) + "\n" + csv_row(rows, molecule_name) + "\n"


def _column_title(row: Descriptor) -> str:
    return f"{row.name} ({row.unit})" if row.unit else row.name


def _format_value(row: Descriptor) -> str:
    if row.empty:
        return ""
    value = row.value
    if isinstance(value, float):
        if value == 0.0:
            # A charge of -0 and a charge of 0 are the same number; only one of
            # them reads like a number on a page.
            value = 0.0
        return f"{value:.6g}"
    return str(value)


def _quote(value: str) -> str:
    if any(character in value for character in ',"\n'):
        return '"' + value.replace('"', '""') + '"'
    return value
