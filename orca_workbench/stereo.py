"""L or D for amino acids, decided two ways that check each other.

Two independent routes to the same answer. The first is the CIP label RDKit
assigns to the alpha carbon, mapped to L or D by the rule every textbook uses.
The second is the signed scalar triple product of the three bonds about that
carbon, which is the corn rule written as a number and needs no toolkit at all.

Each route can be wrong on its own: a bad bond perception, a geometry that is
not a real conformer, or a residue that is not one of the standard twenty. So
both are shown, and a disagreement is said out loud rather than settled by
preferring one of them.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import descriptors

# What the two routes mean, in the words the page shows.
MAPPING_NOTE = (
    "The CIP route: L is (S) for every proteinogenic amino acid except "
    "cysteine, where L is (R). Cysteine is recognised by its side chain, a "
    "carbon bearing a sulphur, not by the residue's name."
)
CORN_NOTE = (
    "The geometry route, the corn rule as it is computed here: with "
    "a = C(alpha)->N, b = C(alpha)->C(carboxyl) and c = C(alpha)->C(beta), the "
    "signed scalar triple product a.(b x c) is positive for an L centre and "
    "negative for a D centre, and the mirror image flips its sign. Seen from "
    "the hydrogen side that is carboxyl -> side chain -> N running "
    "counterclockwise for L. The convention was checked against L- and "
    "D-alanine, which come out positive and negative, and against L-cysteine, "
    "which is (R) and still positive."
)
NO_HYDROGEN_NOTE = (
    "This geometry carries no hydrogens, so RDKit could not work out the bond "
    "orders: the bonds were read as connectivity alone. That is enough to label "
    "a tetrahedral centre but not to describe the molecule's bonding, and the "
    "corn rule, which sights along the alpha hydrogen, was not applied."
)
ALPHA_NOTE = (
    "An alpha carbon is a carbon bonded to a nitrogen, to a carbonyl carbon "
    "and to one further substituent, so a peptide gives one row per residue."
)
DISAGREEMENT_CAUSE = (
    "A disagreement usually means the bonds were perceived wrongly, the "
    "geometry is not a real conformer, or the residue is not one of the "
    "standard amino acids. Neither answer is picked for you."
)


@dataclass(frozen=True)
class Centre:
    """One stereocentre, or one alpha carbon, with both answers."""

    index: int
    symbol: str
    cip: str = ""             # "R", "S", or "" when RDKit could not assign one
    alpha: bool = False
    cysteine: bool = False
    ld_cip: str = ""          # "L" or "D", from the CIP label
    triple: float | None = None
    ld_geometry: str = ""     # "L" or "D", from the triple product
    note: str = ""
    # What the file said about the atom, when it said anything: a PDB names the
    # atom and its residue, so the row can say "CA of ALA 12 A" instead of
    # leaving the reader to count atoms.
    atom_name: str = ""
    residue: str = ""

    @property
    def disagreement(self) -> bool:
        return bool(self.ld_cip and self.ld_geometry
                    and self.ld_cip != self.ld_geometry)


@dataclass(frozen=True)
class StereoReport:
    centres: tuple[Centre, ...] = ()
    note: str = ""
    problem: str = ""

    @property
    def alpha_centres(self) -> tuple[Centre, ...]:
        return tuple(centre for centre in self.centres if centre.alpha)

    @property
    def disagreements(self) -> tuple[Centre, ...]:
        return tuple(centre for centre in self.centres if centre.disagreement)


# ----------------------------------------------------------------------
# the arithmetic, kept plain so it can be checked by hand
# ----------------------------------------------------------------------
def _sub(first, second):
    return (first[0] - second[0], first[1] - second[1], first[2] - second[2])


def _cross(u, v):
    return (u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0])


def _dot(u, v):
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def triple_product(centre, first, second, third) -> float:
    """a.(b x c) for the three bonds from `centre` to the three atoms given.

    Positive for an L centre in the order N, carboxyl C, side chain; see
    CORN_NOTE for how that sign was fixed.
    """
    a = _sub(first, centre)
    b = _sub(second, centre)
    c = _sub(third, centre)
    return _dot(a, _cross(b, c))


def ld_from_cip(cip: str, cysteine: bool) -> str:
    """The L or D that a CIP label implies, with cysteine's inversion."""
    if cip == "R":
        return "L" if cysteine else "D"
    if cip == "S":
        return "D" if cysteine else "L"
    return ""


def ld_from_triple(value: float | None) -> str:
    """The L or D the triple product's sign implies."""
    if value is None or value == 0.0:
        return ""
    return "L" if value > 0.0 else "D"


# ----------------------------------------------------------------------
# what the molecule is made of
# ----------------------------------------------------------------------
def _is_carbonyl_carbon(atom, Chem, single_bonds_only: bool = False) -> bool:
    """A carbon carrying an oxygen the way a carboxyl or amide carbon does.

    With bond orders present the double bond is the test. Without them, as in a
    hydrogen-suppressed geometry read as connectivity alone, the shape of the
    atom has to stand in for it: a carbon with an oxygen and two further heavy
    neighbours is a carboxyl, amide or ketone carbon, and an alcohol carbon has
    only one heavy neighbour besides the oxygen.
    """
    if atom.GetSymbol() != "C":
        return False
    oxygens = [n for n in atom.GetNeighbors() if n.GetAtomicNum() == 8]
    if not oxygens:
        return False
    if single_bonds_only:
        return atom.GetDegree() >= 3
    return any(bond.GetBondType() == Chem.BondType.DOUBLE
               and bond.GetOtherAtom(atom).GetAtomicNum() == 8
               for bond in atom.GetBonds())


def _alpha_carbon(atom, Chem, single_bonds_only: bool = False):
    """(side chain atom or None, has an explicit hydrogen) when it is one."""
    if atom.GetSymbol() != "C":
        return None
    nitrogens, carbonyls, others, hydrogens = [], [], [], []
    for neighbour in atom.GetNeighbors():
        number = neighbour.GetAtomicNum()
        if number == 1:
            hydrogens.append(neighbour)
        elif number == 7:
            nitrogens.append(neighbour)
        elif number == 6 and _is_carbonyl_carbon(neighbour, Chem, single_bonds_only):
            carbonyls.append(neighbour)
        else:
            others.append(neighbour)
    if len(nitrogens) != 1 or len(carbonyls) != 1 or len(others) > 1:
        return None
    return (others[0] if others else None), bool(hydrogens)


def _from_connectivity(atoms, charge: int):
    """A molecule from connectivity alone, for a geometry with no hydrogens.

    RDKit's DetermineBonds needs the hydrogens to work out the valences, so a
    heavy-atom-only geometry fails there. Bonds are read from the distances
    instead and the valences are filled in implicitly; bond orders stay single,
    which is enough for the CIP priorities at a tetrahedral carbon and is said
    on the page.
    """
    from rdkit import Chem
    from rdkit.Chem import rdDetermineBonds

    writable = Chem.RWMol()
    for atom in atoms:
        writable.AddAtom(Chem.Atom(atom.symbol))
    conformer = Chem.Conformer(len(atoms))
    conformer.Set3D(True)
    for index, atom in enumerate(atoms):
        conformer.SetAtomPosition(index, (float(atom.x), float(atom.y), float(atom.z)))
    writable.AddConformer(conformer, assignId=True)
    molecule = writable.GetMol()
    rdDetermineBonds.DetermineConnectivity(molecule)
    for atom in molecule.GetAtoms():
        # DetermineConnectivity assumes every hydrogen is explicit; clearing the
        # flag lets the valences be filled in for a hydrogen-suppressed file.
        atom.SetNoImplicit(False)
    molecule.UpdatePropertyCache(strict=False)
    Chem.SanitizeMol(molecule)
    return molecule


def _is_cysteine_side_chain(atom, Chem) -> bool:
    """A carbon whose other heavy neighbour is a sulphur: CH2-SH."""
    if atom is None or atom.GetSymbol() != "C":
        return False
    return any(neighbour.GetAtomicNum() == 16
               and neighbour.GetIdx() != atom.GetIdx()
               for neighbour in atom.GetNeighbors())


# ----------------------------------------------------------------------
# the report
# ----------------------------------------------------------------------
def report(atoms, bonds=None, charge: int = 0, atom_labels=None) -> StereoReport:
    """Both answers for every stereocentre and every alpha carbon."""
    if not atoms:
        return StereoReport(problem=(
            "There is no geometry loaded, so there is no stereochemistry to "
            "read. Open a file, paste coordinates, or insert a molecule first."
        ))
    from rdkit import Chem

    prepared = descriptors.molecule_from(atoms, bonds, charge)
    fallback_note = ""
    single_bonds_only = False
    if prepared.mol is not None:
        molecule = Chem.Mol(prepared.mol)
        graph_note = prepared.note
    else:
        has_hydrogen = any(atom.symbol == "H" for atom in atoms)
        if has_hydrogen or bonds:
            detail = " ".join(part for part in (prepared.problem, prepared.note)
                              if part)
            return StereoReport(problem=(
                "The molecule could not be built from this geometry, so its "
                "stereochemistry cannot be read. " + detail
            ).strip())
        try:
            molecule = _from_connectivity(atoms, charge)
        except Exception as error:  # noqa: BLE001 - RDKit raises many types here
            detail = str(error).strip().splitlines()
            return StereoReport(problem=(
                "The bonds could not be read from this geometry even as "
                "connectivity, so no stereochemistry can be assigned."
                + (f" RDKit said: {detail[0]}" if detail else "")
            ))
        fallback_note = NO_HYDROGEN_NOTE
        graph_note = ""
        single_bonds_only = True
    # The geometry is the authority here: the loaded coordinates are what the
    # question is about, so the labels are taken from them and not from any
    # SMILES the file may also have carried.
    Chem.AssignStereochemistryFrom3D(molecule)
    Chem.AssignStereochemistry(molecule, cleanIt=True, force=True)
    labels = dict(Chem.FindMolChiralCenters(
        molecule, includeUnassigned=True, useLegacyImplementation=False))
    conformer = molecule.GetConformer()

    def position(index):
        point = conformer.GetAtomPosition(index)
        return (point.x, point.y, point.z)

    rows: list[Centre] = []
    alphas = {}
    for atom in molecule.GetAtoms():
        found = _alpha_carbon(atom, Chem, single_bonds_only)
        if found is not None:
            alphas[atom.GetIdx()] = found

    for index in sorted(set(labels) | set(alphas)):
        atom = molecule.GetAtomWithIdx(index)
        cip = labels.get(index, "")
        if cip == "?":
            cip = ""
        alpha = index in alphas
        cysteine = False
        triple = None
        ld_geometry = ""
        note = ""
        if alpha:
            side, has_hydrogen = alphas[index]
            cysteine = _is_cysteine_side_chain(side, Chem)
            nitrogens = [n.GetIdx() for n in atom.GetNeighbors()
                         if n.GetAtomicNum() == 7]
            carbonyls = [n.GetIdx() for n in atom.GetNeighbors()
                         if n.GetAtomicNum() == 6
                         and _is_carbonyl_carbon(n, Chem, single_bonds_only)]
            if side is None:
                note = ("Achiral: this alpha carbon carries two hydrogens, so "
                        "there is no stereocentre and no L or D to assign.")
            elif not has_hydrogen:
                note = ("The corn rule sights along the alpha carbon's hydrogen "
                        "and this geometry has none, so only the CIP answer is "
                        "given here.")
            else:
                value = triple_product(position(index), position(nitrogens[0]),
                                       position(carbonyls[0]), position(side.GetIdx()))
                triple = value
                ld_geometry = ld_from_triple(value)
                if not ld_geometry:
                    note = ("The three bonds about this carbon are coplanar, so "
                            "the triple product is zero and says nothing.")
        elif not cip:
            if atom.GetSymbol() == "C" and any(
                    neighbour.GetAtomicNum() == 8 for neighbour in atom.GetNeighbors()):
                # A carbon bonded to oxygen with no label is a carbonyl carbon
                # read as a candidate only because a heavy-atom geometry has no
                # bond orders. It is not a stereocentre and is not listed.
                continue
            note = ("RDKit found this atom as a possible stereocentre but could "
                    "not assign R or S from the geometry.")
        atom_name = ""
        residue = ""
        if atom_labels is not None and index < len(atom_labels):
            label = atom_labels[index]
            atom_name = getattr(label, "name", "") or ""
            residue = getattr(label, "residue_text", "") or ""
        rows.append(Centre(
            index=index, symbol=atom.GetSymbol(), cip=cip, alpha=alpha,
            cysteine=cysteine, ld_cip=ld_from_cip(cip, cysteine) if alpha else "",
            triple=triple, ld_geometry=ld_geometry, note=note,
            atom_name=atom_name, residue=residue,
        ))

    if not rows:
        return StereoReport(problem=(
            "RDKit found no stereocentre and no alpha carbon in this molecule, "
            "so there is nothing to assign. A molecule with no tetrahedral "
            "carbon carrying four different groups has none."
        ))

    note_parts = [MAPPING_NOTE, CORN_NOTE, ALPHA_NOTE]
    if not any(row.alpha for row in rows):
        note_parts.insert(0, (
            "No alpha carbon was found in this molecule, so there is no L or D "
            "to assign; the stereocentres above are the general ones, with "
            "their R and S."
        ))
    note_parts.append(graph_note)
    note_parts.append(fallback_note)
    return StereoReport(centres=tuple(rows),
                        note=" ".join(part for part in note_parts if part))
