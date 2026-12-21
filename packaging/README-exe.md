# ORCA Workbench 1.1.0

One file. Double-click `ORCAWorkbench.exe`. No Python needed.

**Windows will warn the first time**, because the file is not signed with a paid
certificate. Click **More info**, then **Run anyway**.

## What it does

A single window for running ORCA 7 jobs on a molecule you already have as an
.xyz file, with Avogadro 2 as the 3D view.

- Open or paste a geometry: the atoms and coordinates appear in a table.
- Pick a job type from the list of 25, set method, basis, charge, multiplicity
  and any extra keywords. The ORCA input pane shows the exact file that will be
  written, `%`-blocks included.
- F5 runs it. ORCA's output streams into the window live, Shift+F5 stops it.
- The summary reads the numbers out of the output, and each job type gets its
  own rows: optimisation convergence and the final geometry, frequencies with
  thermochemistry, IRC and scan endpoints, NMR shieldings, TDDFT states with
  oscillator strengths, the ESD rate line. A number the output does not contain
  is shown as "not reported", never as a zero.
- The 3D view drives Avogadro 2 over its own socket: Send to Avogadro pushes the
  geometry across, Take back brings what you edited back into the table and into
  the input, and after a job the coordinates ORCA reports are sent over.
- The window is bold throughout.

## The job types

Fifteen run today:

Single Point · Optimization · Frequency · Opt + Freq · OptTS + Freq · IRC ·
Freq + IRC · OptTS + IRC · OptTS + Freq + IRC · Relaxed Scan · ScanTS ·
ScanTS + Freq · NMR Shielding · TDDFT Absorption · TDDFT Fluorescence / S1 Opt

Ten more are listed but greyed, with the reason in the tooltip, because their
ORCA 7 keyword is not confirmed in the manual and it is not guessed at:

- **NumFreq + Raman**: the Raman switch is not confirmed, and a numerical
  frequency job that silently drops intensities would be worse than no button.
- **Unrelaxed Scan**: the rigid-scan keyword is not confirmed.
- **ESD: S0 Opt + Hess, S1 Opt + Hess, T1 Opt + Hess, Absorption,
  Fluorescence, Phosphorescence**: the ESD job keywords beyond `ESD(ISC)` are
  not confirmed.
- **ESD Intersystem Crossing**: `ESD(ISC)` is confirmed, but it needs two
  Hessian files and a SOCME that the form does not collect yet.
- **Multiscale QM/XTB (ONIOM2)**: the ONIOM2 layer block is not confirmed, and a
  layer definition guessed wrong runs the wrong chemistry.

## The method and basis lists

Both fields stay free text, and both offer a list built from the manual's own
tables: 132 method entries in 9 groups (GGA and meta-GGA, global hybrids,
range-separated hybrids, double hybrids, 3c composites, wavefunction methods,
semi-empirical), and 308 basis names in 16 groups plus an auxiliary group
(def2/J, def2/JK, SARC/J, AuxJK, AuxC, AutoAux) for the RI and D4 pairings.
Typing anything else is allowed and is written as typed.

## What it needs on the machine

- ORCA 7 at `C:\ORCA_7.0\orca.exe` (found automatically), and
- Avogadro 2.1 or newer for the 3D view: <https://two.avogadro.cc/>, the
  Windows installer `Avogadro2-2.1.0-win64.exe`, installed to
  `C:\Program Files\Avogadro2`.

**Settings → Programs** points either path anywhere else, and remembers it.
When a program is missing, the window says which path it tried and what to do
about it, rather than showing an empty pane.

## What is not done yet

- The ten greyed job types above cannot run. That is a limit of what has been
  confirmed from the manual, not of the window.
- IRC and scan results show the first and the last geometry that was printed,
  not a parsed reaction path or scan coordinate.
- The ESD results parser has only been tested against the printed example in
  ORCA's manual, because no ESD job can be run from the window yet.

## If something looks wrong

Run it from a terminal with `ORCAWorkbench.exe --selftest`. It builds the
window, loads a water geometry, and prints what came up: the window, the atom
count, the input pane, the summary and 3D pane state, the font weight, and every
place the ORCA and Avogadro searches looked.
