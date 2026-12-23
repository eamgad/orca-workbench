"""L or D for amino acids, decided two ways that check each other.

Two independent routes to the same answer. The first is the CIP label RDKit
assigns to the alpha carbon, turned into L or D by a table of residues whose L
configuration has been checked against a source (see _L_CIP below). The second
is the signed scalar triple product of the three bonds about that carbon, which
is the corn rule written as a number and needs no toolkit at all.

The residue is identified from the molecule's own graph where it can be, and
from the file's residue name only when the graph cannot say. A residue that is
in neither gets the CIP label and no L or D: the mapping is defined for the
residues in the table and guessing the rest would put a letter on the page that
nothing supports.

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
    "The CIP route turns the label RDKit assigns into L or D using a table of "
    "residues whose L configuration has been checked: L is (S) for every "
    "proteinogenic amino acid except cysteine and selenocysteine, which are "
    "(R), and pyrrolysine, which is (S). The residue is identified from the "
    "molecule's own side chain, and from the file's residue name only when the "
    "side chain cannot be identified. A residue in neither is given its CIP "
    "label and no L or D, because the mapping is not defined for it."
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
UNKNOWN_RESIDUE_NOTE = (
    "This residue is not in the table of residues whose L configuration is "
    "verified, so only the CIP label is given: the L or D mapping is not "
    "defined for it, and it is not guessed."
)

# The CIP label the L form of each residue carries. Every entry is (S) except
# the three that are not, and each of those three was checked against ChEBI:
#   CYS  L-cysteine is (R): CHEBI:17561, IUPAC name (2R)-2-amino-3-
#        sulfanylpropanoic acid.
#   SEC  L-selenocysteine is (2R): CHEBI:16633, IUPAC name (2R)-2-amino-3-
#        selanylpropanoic acid, SMILES N[C@@H](C[SeH])C(=O)O.
#   PYL  L-pyrrolysine is (2S) at the alpha carbon: CHEBI:21860, synonym
#        "(2S)-2-amino-6-[(2R,3R)-3-methyl-3,4-dihydro-2H-pyrrol-2-ylcarbonyl]
#        aminohexanoic acid".
# The other twenty are the textbook result: every L-amino acid is (S) except
# cysteine. They are listed one by one rather than by a rule so that a residue
# added later has to be checked instead of inherited.
_L_CIP = {
    "ALA": "S", "ARG": "S", "ASN": "S", "ASP": "S", "CYS": "R",
    "GLN": "S", "GLU": "S", "GLY": "S", "HIS": "S", "ILE": "S",
    "LEU": "S", "LYS": "S", "MET": "S", "PHE": "S", "PRO": "S",
    "SER": "S", "THR": "S", "TRP": "S", "TYR": "S", "VAL": "S",
    "SEC": "R", "PYL": "S",
}

# The side chain of each residue, written as a SMILES whose first atom is the
# beta carbon, so the same code can build the comparison key for a reference
# and for the molecule on screen. Proline's side chain closes back onto the
# backbone nitrogen, so its key alone would also match ornithine; the ring is
# checked as well in _identify_residue.
_SIDE_CHAINS = {
    "ALA": "C",
    "ARG": "CCCNC(=N)N",
    "ASN": "CC(N)=O",
    "ASP": "CC(=O)O",
    "CYS": "CS",
    "GLN": "CCC(N)=O",
    "GLU": "CCC(=O)O",
    "HIS": "Cc1c[nH]cn1",
    "ILE": "C(C)CC",
    "LEU": "CC(C)C",
    "LYS": "CCCCN",
    "MET": "CCSC",
    "PHE": "Cc1ccccc1",
    "PRO": "CCCN",
    "SER": "CO",
    "THR": "C(O)C",
    "TRP": "Cc1c[nH]c2ccccc12",
    "TYR": "Cc1ccc(O)cc1",
    "VAL": "C(C)C",
    "SEC": "C[SeH]",
    "PYL": "CCCCNC(=O)C1C(C)CC=N1",
}

_REFERENCE_KEYS: dict[str, str] | None = None


@dataclass(frozen=True)
class Centre:
    """One stereocentre, or one alpha carbon, with both answers."""

    index: int
    symbol: str
    cip: str = ""             # "R", "S", or "" when RDKit could not assign one
    alpha: bool = False
    residue_name: str = ""    # three-letter code, when the residue was identified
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
    def cysteine(self) -> bool:
        return self.residue_name == "CYS"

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


def ld_from_cip(cip: str, residue_name: str) -> str:
    """The L or D a CIP label implies for this residue, or "" when unknown.

    The table holds the CIP label of the L form; anything else with a label is
    its mirror image. A residue that is not in the table gets no answer, which
    is the point: an L/D nobody can justify is worse than a blank.
    """
    if cip not in ("R", "S"):
        return ""
    expected = _L_CIP.get(residue_name.upper())
    if expected is None:
        return ""
    return "L" if cip == expected else "D"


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
    """(side chain atom or None, has an explicit hydrogen, nitrogen) or None."""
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
    return ((others[0] if others else None), bool(hydrogens), nitrogens[0])


def _fragment_key(mol, alpha_index: int, side_index: int, Chem) -> str:
    """A canonical SMILES for the side chain, with a dummy where it was cut.

    RDKit cuts the bond and sanitises the piece itself, which keeps an aromatic
    ring aromatic; building the fragment atom by atom lost the kekulisation of
    histidine and tryptophan and they matched nothing.
    """
    bond = mol.GetBondBetweenAtoms(alpha_index, side_index)
    if bond is None:
        return ""
    try:
        fragmented = Chem.FragmentOnBonds(mol, [bond.GetIdx()], addDummies=True)
        mapping: list[list[int]] = []
        pieces = Chem.GetMolFrags(fragmented, asMols=True, sanitizeFrags=False,
                                  fragsMolAtomMapping=mapping)
    except Exception:  # noqa: BLE001 - a molecule that will not fragment matches nothing
        return ""
    # The piece holding the beta carbon is the side chain; the other one holds
    # the alpha carbon and the backbone. Picking "the piece with a dummy" took
    # the backbone, which is what made every residue match nothing.
    for piece, atoms in zip(pieces, mapping):
        if side_index not in atoms:
            continue
        try:
            Chem.SanitizeMol(piece)
            # FragmentOnBonds labels the dummy with the bond's number; the
            # reference side has a plain dummy, so _clean_key clears the labels.
            return _clean_key(piece, Chem)
        except Exception:  # noqa: BLE001 - a piece that will not sanitise matches nothing
            return ""
    return ""


def _clean_key(molecule, Chem) -> str:
    """The comparison form: no stereochemistry, no bond directions, no labels.

    The question here is which residue the side chain is, not how it is drawn,
    so a threonine beta carbon's chirality and an amidine's double-bond
    direction must not stop a match.
    """
    Chem.RemoveStereochemistry(molecule)
    for bond in molecule.GetBonds():
        bond.SetBondDir(Chem.BondDir.NONE)
    try:
        molecule = Chem.RemoveHs(molecule)
    except Exception:  # noqa: BLE001 - a molecule that will not lose its hydrogens
        pass
    for atom in molecule.GetAtoms():
        atom.SetIsotope(0)
    return Chem.MolToSmiles(molecule)


def _reference_key(smiles: str, Chem) -> str:
    """The same key for a reference side chain, attached to a dummy atom."""
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return ""
    writable = Chem.RWMol(molecule)
    dummy = writable.AddAtom(Chem.Atom(0))
    writable.AddBond(0, dummy, Chem.BondType.SINGLE)
    reference = writable.GetMol()
    try:
        Chem.SanitizeMol(reference)
        return _clean_key(reference, Chem)
    except Exception:  # noqa: BLE001
        return ""


def _reference_keys() -> dict[str, str]:
    """The canonical side-chain key of every residue in the table."""
    global _REFERENCE_KEYS
    if _REFERENCE_KEYS is not None:
        return _REFERENCE_KEYS
    from rdkit import Chem

    keys: dict[str, str] = {}
    for name, smiles in _SIDE_CHAINS.items():
        key = _reference_key(smiles, Chem)
        if key:
            keys[name] = key
    _REFERENCE_KEYS = keys
    return keys


def _side_atoms(mol, alpha_index: int, side_index: int) -> set[int]:
    """The atoms of the side chain: reachable from beta without the alpha."""
    seen: set[int] = set()
    stack = [side_index]
    while stack:
        index = stack.pop()
        if index in seen or index == alpha_index:
            continue
        seen.add(index)
        for neighbour in mol.GetAtomWithIdx(index).GetNeighbors():
            other = neighbour.GetIdx()
            if other != alpha_index and other not in seen:
                stack.append(other)
    return seen


def _ring_size_with(mol, first: int, second: int) -> int:
    """The size of the smallest ring holding both atoms, or 0."""
    sizes = [len(ring) for ring in mol.GetRingInfo().AtomRings()
             if first in ring and second in ring]
    return min(sizes) if sizes else 0


def _identify_residue(mol, alpha_index: int, side_index, nitrogen_index, Chem) -> str:
    """The three-letter code the molecule's own side chain stands for, or ""."""
    if side_index is None:
        return "GLY"
    if _ring_size_with(mol, side_index.GetIdx(), nitrogen_index.GetIdx()) == 5:
        # Proline's side chain closes onto the backbone nitrogen, so it cannot
        # be cut free and compared like the others. A five-membered ring
        # through the nitrogen is proline; the six-membered one is pipecolic
        # acid, which is not in the table and stays unidentified.
        return "PRO"
    key = _fragment_key(mol, alpha_index, side_index.GetIdx(), Chem)
    if not key:
        return ""
    for name, reference in _reference_keys().items():
        if name == "PRO":
            continue
        if reference == key:
            return name
    return ""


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
    chiral = dict(Chem.FindMolChiralCenters(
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

    # A carbon can look like an alpha carbon and be inside another residue's
    # side chain: the ring carbon of pyrrolysine is bonded to a nitrogen and a
    # carbonyl carbon just as an alpha carbon is. Those are demoted to plain
    # stereocentres, because no L or D belongs on them.
    side_sets = {}
    for index, (side, _has_hydrogen, _nitrogen) in alphas.items():
        if side is not None:
            side_sets[index] = _side_atoms(molecule, index, side.GetIdx())
    inside_a_side_chain = set()
    for index in alphas:
        for other, atoms in side_sets.items():
            if other != index and index in atoms:
                inside_a_side_chain.add(index)
                break

    for index in sorted(set(chiral) | set(alphas)):
        atom = molecule.GetAtomWithIdx(index)
        cip = chiral.get(index, "")
        if cip == "?":
            cip = ""
        alpha = index in alphas and index not in inside_a_side_chain
        if index in inside_a_side_chain and not cip:
            continue
        residue_name = ""
        triple = None
        ld_geometry = ""
        note = ""
        if alpha:
            side, has_hydrogen, nitrogen = alphas[index]
            nitrogens = [nitrogen.GetIdx()]
            carbonyls = [n.GetIdx() for n in atom.GetNeighbors()
                         if n.GetAtomicNum() == 6
                         and _is_carbonyl_carbon(n, Chem, single_bonds_only)]
            residue_name = _identify_residue(molecule, index, side, nitrogen, Chem)
            if side is None:
                residue_name = "GLY"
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
            if side is not None and not residue_name:
                note = (note + " " + UNKNOWN_RESIDUE_NOTE).strip()
        elif index in inside_a_side_chain:
            note = ("This carbon sits inside another residue's side chain, so it "
                    "is a stereocentre but not an alpha carbon: its CIP label is "
                    "given and no L or D.")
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
            if not residue_name and alpha:
                # The file's own residue name is used only when the side chain
                # could not be identified, and only when it is in the table.
                claimed = getattr(label, "residue", "") or ""
                if claimed.strip().upper() in _L_CIP:
                    residue_name = claimed.strip().upper()
                    if side is not None:
                        note = (note + " The residue name comes from the file; "
                                "the side chain could not be matched to it.").strip()
        rows.append(Centre(
            index=index, symbol=atom.GetSymbol(), cip=cip, alpha=alpha,
            residue_name=residue_name,
            ld_cip=ld_from_cip(cip, residue_name) if alpha else "",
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
