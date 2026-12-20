# ORCA Workbench

One file. Double-click `ORCAWorkbench.exe`. No Python needed.

**Windows will warn the first time**, because the file is not signed with a paid
certificate. Click **More info**, then **Run anyway**.

## What it does

A single window for running an ORCA single point on a molecule you already have
as an .xyz file, with Avogadro 2 as the 3D view.

- Open or paste a geometry: the atoms and coordinates appear in a table.
- Set method, basis, charge, multiplicity and any extra keywords. The ORCA
  input pane shows the exact file that will be written.
- F5 runs it. ORCA's output streams into the window live, Shift+F5 stops it.
- The summary reads the numbers out of the output: terminated normally, the
  final single point energy in Eh and kcal/mol, the SCF convergence and cycles,
  the HOMO-LUMO gap, and the wall time. A number the output does not contain is
  shown as "not reported", never as a zero.
- The 3D view drives Avogadro 2 over its own socket: Send to Avogadro pushes the
  geometry across, Take back brings what you edited back into the table and into
  the input, and after a job the coordinates ORCA reports are sent over.

## What it needs on the machine

- ORCA 7 at `C:\ORCA_7.0\orca.exe` (found automatically), and
- Avogadro 2.1 or newer for the 3D view: <https://two.avogadro.cc/>, the
  Windows installer `Avogadro2-2.1.0-win64.exe`, installed to
  `C:\Program Files\Avogadro2`.

**Settings → Programs** points either path anywhere else, and remembers it.
When a program is missing, the window says which path it tried and what to do
about it, rather than showing an empty pane.

## If something looks wrong

Run it from a terminal with `ORCAWorkbench.exe --selftest`. It builds the
window, loads a water geometry, and prints what came up: the window, the atom
count, the input pane, the summary and 3D pane state, and every place the ORCA
and Avogadro searches looked.
