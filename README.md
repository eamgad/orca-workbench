# ORCA Workbench

A small desktop window for running ORCA jobs on a molecule you already have as
an .xyz, .mol or .sdf file, with a 3D structure view of its own and Avogadro 2
beside it. It covers single points, optimisations, frequencies, IRC, scans, NMR
shieldings, TDDFT and the ESD rate line, and it reads each job type's own results
back out of the output.

It opens a geometry, writes the ORCA input, runs the executable you point it at,
streams ORCA's output into the window, and reads the important numbers back out
of that output. The structure can be turned in the window itself, with nothing
installed, and it can also go to Avogadro and come back, so what you see in 3D
is what ORCA is given.

![the window with a finished job and Avogadro's view](screenshot_avogadro_working.png)

## Requirements

- Python 3.10 or newer
- PySide6 (`pip install PySide6`)
- ORCA 7 installed somewhere on the machine
- Avogadro 2.1 or newer, if you want the 3D pane

Nothing else. No numpy, no pandas, no extra packages, so the eventual
PyInstaller build stays simple.

## Running it

```
python -m orca_workbench
```

### Every run gets its own folder

A run writes into a folder of its own under the run folder, named with the date
and time it started (`2026-12-25_0932_14`). The input, the log, ORCA's own extra
files, the chain or logP record and the report all go in there, so a second
attempt never piles numbered files beside the first and an old set is never
replaced. The run folder setting stays the parent, and after a run the window is
looking at the folder that run made.

### The run folder has to be writable

Before a job starts, the window writes a file in the run folder, flushes it and
deletes it. If any of that fails it refuses the run, names the folder and
repeats what Windows said, because ORCA writes its input, its `.gbw` and its
scratch files into the folder it runs in and stops in Startup when it cannot.

A folder can refuse a write while looking perfectly ordinary. It may have been
made by another program with permissions that leave this account out; it may be
a junction or a shortcut dressed as a folder; it may be on a removable or
network drive that has gone away. The check does not guess which: it asks the
system, and repeats what the system said, so the reason is the machine's own.
A folder on the Desktop, or any other folder on the local disk, is the way out.

## The Windows exe

Download `ORCAWorkbench.exe` from the release, put it anywhere (for example
`C:\ORCA_Workbench`), and double-click it. No Python needed on the machine.

**Windows will warn the first time**, because the file is not signed with a paid
certificate: click **More info**, then **Run anyway**.

It still needs the two programs it drives: ORCA at `C:\ORCA_7.0\orca.exe`, and
Avogadro 2.1 or newer for the 3D view. **Settings → Programs** points it
anywhere else, and remembers.

The exe is built by GitHub Actions on `windows-latest` with PyInstaller, from
`packaging/orca_workbench.spec`. The workflow runs the tests, builds the exe,
and then starts it with `ORCAWorkbench.exe --selftest`, which builds the real
window, loads a water geometry and prints what came up. The build fails if that
line is not printed. `--selftest` is also there for you: run it from a terminal
if you ever want to see what the program thinks it has.

## Installing Avogadro 2 (Windows)

Download the installer from <https://two.avogadro.cc/>. The 2.1.0 release file is
`Avogadro2-2.1.0-win64.exe`. Install it where the installer offers, then check
the path in **Settings → Programs…**: the default is
`C:\Program Files\Avogadro2\bin\avogadro2.exe`, and *Search this machine* lists
every place the window looks.

Avogadro 2.1 or newer is needed for the 3D pane to do everything: the window
uses `--rpc-name` (so it never disturbs an Avogadro you already have open),
`moleculeInfo`, `renderImage` and `unfocus`, and all of those arrived in 2.1.
With an older copy the window still sends and reads back the geometry, and says
plainly what it cannot do.

## Where the programs are set

**Settings → Programs…** (or the *Programs…* button in the toolbar) holds both
paths, and both are remembered between runs and launches.

ORCA search order when no path is set:

1. `C:\ORCA_7.0\orca.exe` — the install on this machine
2. `orca` on your PATH
3. the usual install folders (`C:\ORCA*\orca.exe`,
   `C:\Program Files\ORCA*\orca.exe`, `/opt/orca*/orca`, `/usr/local/orca*/orca`,
   `~/orca*/orca`, `/Applications/orca*/orca`, …)

Avogadro search order when no path is set:

1. `%ProgramFiles%\Avogadro2\bin\avogadro2.exe`
2. `avogadro2` on your PATH
3. `/Applications/Avogadro2.app/Contents/MacOS/Avogadro2`, `/usr/bin/avogadro2`,
   `/usr/local/bin/avogadro2`, `/opt/avogadro*/usr/bin/avogadro2`, and any
   `*Avogadro*.AppImage` in `/opt` or `~/Applications`

## About this build

**Help → About ORCA Workbench** (or the About menu, which carries the version
this build actually is) opens a page inside the window, not a browser tab: his
portrait, the version, which build is running (the packaged exe or a copy from
source), the Python and Qt it runs on, the author, the licence, what the program
does, and the links as read-only text with a Copy button. Everything on it is in
the build, portrait included, so it reads the same with no internet and no
browser.

The portrait is `orca_workbench/assets/portrait.jpeg`, taken from
eamgad.github.io at the only size the site holds (323x445), drawn at 96 points
wide and built at twice that for a high-DPI screen. It is never upscaled, and
the PyInstaller spec collects the package's data files, so it travels inside the
exe.

The version it shows is `orca_workbench.__version__` from the build that is
running, never a string typed somewhere else. The release workflow refuses to
build a tag whose name disagrees with it, and the exe's own `--selftest` prints
the same number, so a release cannot quietly carry an older version.

## Using the window

0. **File > New** (Ctrl+N) empties the window: no geometry, the job form back to
   its defaults, both panes cleared, and anything loaded from a file, an `.inp`
   or PubChem forgotten. It asks once when there is something to lose, and it
   refuses while a job is running.
1. **Open** or **Paste…** a geometry. It reads `.xyz`, `.mol` and
   `.sdf` (`.sd` too), and a pasted block of `Element x y z` lines. The atoms and
   their coordinates appear in the table. A count line is checked against the
   atoms actually read, and a line that is not an atom is reported rather than
   skipped. A molfile gives the charge it states (from the atom-block charge
   code, `M  CHG` lines or V3000 `CHG=`), and the window says where the charge
   came from; a molfile cannot hold a multiplicity, so that box is left alone
   and the log says so. An SD file with several molecules asks which one to
   load, listing each by title and size. A flat drawing, where every z is 0, is
   loaded but called out, because ORCA needs a geometry rather than a drawing.
2. Fill in the form: method and basis (both free text with common entries
   offered), charge, multiplicity, and any extra keywords for the `!` line. The
   **ORCA input** pane shows the file exactly as it will be written, and it
   can be typed in: what is in it is what Run writes.
3. **Run** (F5) writes `<name>_<job>.inp` in the run folder, starts ORCA, and
   streams its output into the ORCA output pane. **Stop** (Shift+F5) ends the
   job: ORCA is asked to stop, and killed three seconds later if it has not gone.
4. When the job ends, the Summary panel fills in.

![a molfile loaded, with the charge it stated](screenshot_molfile_loaded.png)

### Insert

**Insert > Molecule…** fetches a 3D structure by chemical name from PubChem and
puts it in the table, naming PubChem and the CID on what it loaded. The failures
are separate messages: a name PubChem does not know, a name it knows but holds
only as a 2D record, a busy service, and no connection. An entry with several
records asks which one.

**Insert > SMILES…** turns a string into a 3D molecule with Avogadro, which is
what has the reader for it, so it is enabled only while Avogadro is connected and
says so when it is not. Every load prints the
string typed beside what came back, formula and atom count, because a mistyped
string can still parse: `C(((` comes back as CH4. Avogadro's own error text is
passed through when it refuses a string.

### Opening an ORCA input

**File > Open ORCA input…** reads an `.inp`: the simple line fills the job type,
method, basis and extra keywords where the mapping is clear, the coordinate block
fills the table, and the charge and multiplicity come from that block's header.
A window shows the file as it is on disk with two lists, what was taken into the
form and what was not (`%blocks`, a job the form does not offer, a coordinate
source such as `* xyzfile`).

While the form is untouched, **Run writes your file out byte for byte** and the
input pane shows your own text, so nothing the window could not map is lost. An
edit in the form switches to regenerating the input, and the window lists what
will not survive first. **Go back to the file as it is** returns to the
untouched state. Keywords the form does not model are kept word for word in the
extra keywords box and written back as they were.

### Editing the input by hand

The input pane is the file, so it takes typing. Run writes what is in it, as it
stands, and the window never regenerates over it: change the form afterwards
and the pane keeps your text, with the line underneath saying the two no longer
agree. **Rebuild from the form** puts the form's version back, and a run with
the form changed since you typed asks once which you meant. The checks that
stop a job that cannot work read your text rather than the form: an empty pane,
a non-ASCII character, no coordinate block, an impossible charge or
multiplicity, and `Freq` with RIJCOSX without a `%freq Hess2ElFlags` line are
refused, and the pane is left alone when they are.

![the input file as it is on disk, with what was taken and what was not](screenshot_input_file_dialog.png)

### The 3D structure view

The **3D structure** tab, beside the Avogadro pane, draws the molecule in the
window itself: ball and stick, each atom a shaded sphere at a fraction of its van
der Waals radius, each bond a stick split at the middle and coloured by the atom
on each side. Bonds a file states (.mol, .sdf, PDB) are used as they are, double
and triple bonds drawn as parallel sticks; a geometry that came without them
(.xyz, pasted coordinates, an ORCA output) has them perceived from the distances
against the covalent radii. Nothing external is launched, nothing has to be
installed, and it is CPU painting, so no OpenGL context can fail.

- **Drag** turns the molecule; the vertical drag tilts it up and down.
- **Wheel** zooms between a fifth and eight times.
- **Shift-drag**, **middle-drag** or **right-drag** moves it about the view.
- **Reset view** (or a double-click on the view) puts the angle, the size and the
  position back.
- **Background...** sets the colour behind the molecule, from the view itself.
  The default is a dark slate that keeps grey carbon and white hydrogen readable;
  a light colour works too, and the far side of the molecule is then dimmed
  towards black rather than towards the background. The choice is remembered
  between sessions.
- **Open larger...** gives the same molecule its own resizable window, with
  **Save PNG...** for a picture at twice the size on screen. Both views share one
  camera, so the angle is the same in each.

The view follows the window: it shows whatever geometry is loaded, and after a
finished run it switches to the geometry ORCA reported in the output, which for
an optimisation is the geometry the run ended on rather than the one it started
from. The status line says which of the two is on screen, and the button beside
it goes back to the other one.

![the 3D structure view](screenshot_structure_3d.png)

![the same molecule in its own window](screenshot_structure_3d_window.png)

### One Open for every file

The geometry pane's **Open** and **File → Open…** open whatever they are given
in the view that reads it: an ORCA output as an output (and the 3D pane shows
that run's final geometry), a chain record as a chain, a logP record as a pair, a
geometry as a geometry. Only a file that is none of those is refused, and the
message says what the file is and how it starts.

### Opening a run's record

**File → Open output…** lists the record files with the outputs: the default
filter is "ORCA output and run records (*.out *.log *.txt)", so
`<job>_esd_chain.txt` and `<job>_logp.txt` show beside the `.out` files. Records
and outputs also have named entries of their own, and All files stays for
anything else.

### The HOMO and LUMO window

The window that draws the two orbitals is freely resizable, and the panes fill
it: on a large screen the surfaces are large. Each pane has a **Large** button
that puts one orbital across the whole window (**Both** brings the other back).
Turning, rolling and zooming work the same at any size, a resize never resets the
angle or the isovalue, and the two panes stay on one camera.

### The Avogadro pane

**Open Avogadro** starts an Avogadro 2 of the window's own, on its own socket
name (`orca-workbench` by default), and connects to it. Your own Avogadro
session is left alone, because only one program can own a socket name and this
one takes a different name.

- **Send to Avogadro** pushes the table's geometry into Avogadro and shows the
  picture Avogadro renders.
- **Take back** reads the geometry out of Avogadro and puts it in the table and
  in the input, so what you see is what runs.
- **Refresh picture** asks for a fresh rendering of Avogadro's view.

Rotating and editing happen in Avogadro's own window: Avogadro is a separate
program with its own viewport, and there is no way to draw its viewport inside
another window, so the pane shows a picture of that view instead. After a job,
the coordinates ORCA reports in its output are sent to Avogadro, so the pane
shows what ORCA actually used.

Closing the workbench leaves the Avogadro window open, so nothing you edited
there is lost.

### When Avogadro is not there

Each case gets a red line in the pane saying what is wrong and what to do:

| What happened | What the window says |
| --- | --- |
| Not installed, or the path is wrong | the path it tried, and that 2.1 is available from two.avogadro.cc |
| Not running, and you asked for the geometry back | that it is not running, and to press Open Avogadro |
| Started but the socket does not answer | the socket name and how long it waited |
| Started and then exited | the exit code it returned |
| A version without the calls needed | which call is missing and that it needs 2.1 |

![Avogadro not installed](screenshot_avogadro_not_installed.png)

## Job types

All 26 entries name the manual section they were written from. Every one that
can be written correctly writes real ORCA 7 input, with the `%`-blocks and
keywords that job needs; the one that cannot says so and is greyed:

Single Point · Optimization · Frequency · Opt + Freq · OptTS + Freq · IRC ·
Freq + IRC · OptTS + IRC · OptTS + Freq + IRC · NumFreq + Raman ·
Relaxed Scan · Unrelaxed Scan · ScanTS · ScanTS + Freq · NMR Shielding ·
TDDFT Absorption · TDDFT Fluorescence / S1 Opt · ESD: S0 / S1 / T1 Opt + Hess ·
ESD Absorption · ESD Fluorescence · ESD Phosphorescence · ESD Intersystem
Crossing · Multiscale QM/XTB (ONIOM2) · Optical Rotation / ORD (greyed, with the
reason under it)

A type asks for the extra field it needs and only then, and it refuses to write
the file when a needed field is empty rather than writing half an input:

| Family | What the form asks for |
| --- | --- |
| Scans | the coordinate, for example `B 0 1 = 1.35, 1.10, 12` |
| IRC | the direction: both, forward or backward |
| NMR | the nuclei, for example `all H { shift }` |
| TDDFT | how many excited states, and which one to optimise |
| ESD Opt + Hess | how many excited states; S1 also asks which state |
| ESD Absorption / Fluorescence | how many states, the ground-state and the S1 Hessian files, and whether to include the Herzberg-Teller part |
| ESD Phosphorescence | how many states, the ground-state and the T1 Hessian files, and the Herzberg-Teller part |
| ESD ISC | the two Hessian files, the energy gap in cm**-1 and the SOC matrix element as real and imaginary parts in atomic units |
| ONIOM2 | the high-level atoms, ticked in the QM column of the table; the low-level method; and the charge and multiplicity of the whole system |
| Octanol/water logP | nothing extra: the two runs are written from the form's own settings, one per solvent |
| ESD chain | which spectrum it ends with; the Hessian paths are the chain's own |

Each Hessian picker says which job type produces that file, in its placeholder
and its tooltip: the ground-state Hessian comes from ESD: S0 Opt + Hess, the S1
Hessian from ESD: S1 Opt + Hess, the T1 Hessian from ESD: T1 Opt + Hess.

Two things about provenance, kept in the window rather than in a changelog:

- **Unrelaxed Scan** shows a note under the job type saying that `Scan` is the
  manual's unrelaxed geometry-parameter scan, that the coordinate block is the
  same one the relaxed scan uses, and that the manual shows no worked unrelaxed
  example.
- **ESD ISC** takes the energy gap because ORCA does not compute it for ISC,
  and the SOCME as one complex number because that is the form the manual's
  input takes. Several transitions mean several runs.
- **Optical Rotation / ORD** is greyed with its reason: ORCA 7 cannot compute
  optical rotation or an ORD curve. Its electrical-properties block (5.21), its
  TD-DFT chapter (5.7) and the manual's own index name no optical-rotation,
  specific-rotation or ORD keyword, and its tutorials cover ECD and VCD only.
  What ORCA does print is the rotatory strength of every TD-DFT transition, so
  a TD-DFT run shows each state's R beside its oscillator strength whenever the
  output carries that CD table. The window does not turn R into a specific
  rotation: that would be a number ORCA never computed. ESD runs are the one
  exception: ORCA prints a CD table there too, and a vibronic spectrum is not a
  CD spectrum, so neither an ESD chain nor a standalone ESD job shows R.

### Octanol/water logP (SMD)

One job type, two runs. The molecule is optimised and its frequencies taken in
1-octanol, then the same in water, both with SMD, and the number is the
difference of the two Gibbs energies ORCA prints. The inputs are the method and
basis on the form plus his own keywords:

```
! B3LYP def2-SVP Opt NumFreq D4

%cpcm
  smd true
  smdSolvent "1-octanol"
end
```

and the same with `"water"`. Both files are written from one snapshot of the
form when Run is pressed, so the second run cannot pick up a change made while
the first one was going; the input pane shows both and is not editable for this
job type.

logP = -dG / (2.303 RT), with dG = G(1-octanol) - G(water), 627.5095 kcal/mol per
Hartree and 2.303RT = 1.3643 kcal/mol at 298.15 K. The summary shows both Gibbs
energies, the transfer free energy in Eh and kcal/mol, logP, and the arithmetic
underneath, labelled as a computed estimate from SMD solvation and not a
measured partition coefficient.

When both runs finish and the pairing check passes, the same result is written
beside the two outputs as `<name>_logp.txt`: both Gibbs energies with the run
each came from, the transfer free energy in Eh and kcal/mol, logP, the level of
theory and solvent model, the temperature and the constants, the date, and the
two input file names. An earlier result is never replaced (the next one is
`<name>_logp_2.txt`), and a chain that stopped early writes no file at all. It refuses to show a number when either run did
not finish with thermochemistry, or when the two inputs disagree on method,
basis or geometry.

### ESD chain: Opt + Hess + spectrum

One entry for the whole ESD chain, instead of picking Hessian files by hand
between runs. From one snapshot of the form it runs, in order:

1. the ground-state optimisation with its analytic Hessian (`! <method> <basis> Opt Freq`),
2. the excited-state optimisation with its numerical Hessian (`Opt NumFreq`),
   S1 or T1 or both, depending on the spectrum chosen,
3. the spectrum, with both Hessian paths filled in by the window from the files
   the earlier steps wrote.

Nothing in this entry asks for a Hessian file. The chain owns those paths, and
it stops with a plain reason if a step finishes without writing one rather than
falling back to a picker. The spectrum choice is the one real decision:
absorption or fluorescence (S0 and S1 steps), phosphorescence (S0 and T1), or
intersystem crossing (S1 and T1, and then it asks for the same gap and coupling
the ISC entry does).

The physics is enforced rather than assumed: every step is written from the same
snapshot, so the functional, basis, grid (in the extra keywords), NRoots and
optimised state cannot drift between steps; a change made to the form while the
chain is running reaches none of them, and the spectrum input is given the
ground-state geometry the first step printed, not the form's geometry and not
the S1 one.

At the end the summary is the chain in order, not just the last step: each step's
energy, its lowest mode and how many imaginary ones, the first transition of the
excited-state step's **last** TD-DFT table (the one at the geometry it converged
to) in eV, cm**-1 and nm, then the spectrum's own numbers, then every file the
chain wrote with the step it belongs to. No rotatory strengths: an ESD chain
asks for a vibronic spectrum, never for CD. The files carry the step in their name
(`<name>_esd_1_s0.inp`, `_esd_2_s1.inp`, `_esd_3_spectrum.inp`, and each
Hessian beside its step), and `<name>_esd_chain.txt` records the whole chain in
the same order.

`<name>_esd_chain.txt` is also how a finished chain comes back: **File → Open
output…** takes that record and rebuilds the whole-chain view from it, the
chooser first on the chain and then one entry per step file the record lists,
each opening with its own summary and its own charts. A listed file that is no
longer beside the record shows as **missing** in its entry and says so when
picked; the chain still opens, reporting the numbers it wrote down at the time.

The individual ESD entries stay in the list for when one step is all he wants.

`<name>_logp.txt` is how the pair comes back: **File → Open output…** takes that
record and rebuilds the pair view from it - both solvent outputs in the chooser,
each with its own summary and charts, and the pair entry showing the two Gibbs
energies, the transfer dG, logP and the arithmetic. A solvent output that is no
longer beside the record shows as missing, and the pair still reports the
numbers it wrote down.

### Multiscale QM/XTB (ONIOM2)

The partition belongs to the system, not to a run type: ORCA's own example
(6.2.3) runs a NEB on a QM/XTB potential. So it is a switch over whichever job
type is chosen. Tick **Run this job on a QM/XTB (ONIOM2) multiscale potential**
and the run type stays what you picked, with the partition written in front of
it:

```
! QM/XTB B3LYP def2-SVP Opt
%qmmm
  QMAtoms {0:1} end
  Charge_Total 0
  Mult_Total 1
end
```

- **The QM layer is ticked in the geometry table.** The last column of the atom
  table is `QM`: tick an atom and it is in the high level; everything left
  unticked is treated at the low level. **All** and **None** beside the switch
  mark the whole system or clear it. Consecutive atoms are written as the
  manual's inclusive range (`{0:3}`), scattered ones as its list (`{0:2 27:28}`).
  A new geometry starts with no atoms marked, because the marks belonged to the
  atoms that were there before.
- **The low level** is the manual's Table 6.8: XTB2 (GFN2-xTB), XTB1, XTB0,
  g-XTB, GFN-FF, HF-3c, PBEh-3c, r2SCAN-3C, PM3 and AM1 each carry their own run
  type (`!QM/XTB`, `!QM/XTB1`, `!QM/XTB0`, `!QM/g-XTB`, `!QM/GFN-FF`,
  `!QM/HF-3C`, `!QM/PBEH-3C`, `!QM/R2SCAN-3C`, `!QM/PM3`, `!QM/AM1`). **Another
  method** switches to `!QM/QM2` and writes the method and the basis as the two
  separate keywords 6.2.2.1 names, `QM2CustomMethod "PBE D3BJ"` and
  `QM2CustomBasis "def2-SVP def2/J"`.
- **Two charges, two multiplicities.** The coordinate section carries the charge
  and multiplicity of the QM region, as 6.2.3.1 says; the row under the switch
  carries the whole system's (`Charge_Total`, `Mult_Total`).
- The job refuses to be written without a layer, with an atom the geometry does
  not have, or with a low level that is not one of the manual's.

## Cores and memory

The **Cores** box beside charge and multiplicity is the one place the core
count is set, and it reaches every input the window writes: a single job, each
step of the ESD chain, both solvent runs of the partition job. Each file gets

```
%pal
  nprocs 8
end
%maxcore 6000
```

at the top, before the job's own blocks. `%maxcore` is sized to the machine:
four fifths of the RAM split across the processes, kept between 500 and 6000 MB
per process, so ORCA is never handed a number that would have it swap. The box
shows what will be written beside it, and the input pane shows it in the file.

It starts at every core up to eight, and it is remembered between sessions. A
remembered count larger than this machine's is clamped to the machine's count,
and the box says so ("This machine has N cores, so it uses N") rather than
clamping in silence. The box cannot be set above the machine's core count in the
first place.

## Method and basis lists

The two lists are grouped under headings, and the headings are there to read,
not to pick: they are disabled, they cannot be reached with the keyboard or the
wheel, and a box that somehow receives one puts your last real choice back. An
empty or heading value stops the run with one plain line naming which of the two
is wrong, and no input is ever written with a non-ASCII character in it, because
ORCA rejects those outright. The method and basis the window remembers are
checked the same way when they are restored: a heading or an empty value falls
back to B3LYP and def2-SVP, quietly, while a keyword that is not in the list is
kept as typed.

Both fields are free text, and both offer a list built from the manual's own
tables rather than from memory. The lists are offers: typing anything else is
allowed and is written to the input as typed.

- **Method**: 132 entries in 9 groups, with the keyword column of ORCA 7's
  functional tables: GGA and meta-GGA, global hybrids, range-separated hybrids,
  double hybrids, the 3c composites, wavefunction methods (including DLPNO-MP2,
  DLPNO-CCSD and DLPNO-CCSD(T)), and the semi-empirical methods.
- **Basis**: 308 names in 16 groups from the manual's basis-set sections, plus a
  separate auxiliary group (def2/J, def2/JK, SARC/J, AuxJK, AuxC, AutoAux) for
  the RI and D4 pairings.

Entries that already carry a dispersion correction (`-D3`, `-D3BJ`, `-D4`,
`-D4REV`, `-V`) and the 3c composites are marked so that adding D4 to them is
not offered twice.

## Job → Output analysis

The **Job** menu has an **Output analysis** submenu with five views of the run
that is loaded. Each one is a sortable table, not the log scrolled to the right
place:

| Entry | What it shows |
| --- | --- |
| MO Energy | every orbital ORCA printed, with occupation, energy in Eh and eV, and which one is HOMO and which LUMO |
| IR / Raman Modes | each mode with its wavenumber, and the Raman activity and depolarization when the output has a RAMAN SPECTRUM table |
| Thermodynamic | the thermochemistry block as labelled rows: electronic energy, ZPE, thermal correction, enthalpy, entropy correction and Gibbs free energy |
| TD DFT | the excited states with wavenumbers, wavelengths and oscillator strengths |
| 1H / 13C NMR / J | the shieldings per nucleus with isotropic and anisotropic values, and the spin-spin coupling constants per nucleus pair with the total J and the distance |

With no run loaded the five entries are disabled and the submenu says why. When
the loaded run does not contain the section a view needs, the view says exactly
that and names the job type that would produce it, rather than showing an empty
table.

### Drawing the spectra

The IR / Raman view and the NMR view carry a **Draw spectrum** button:

- **IR**: three choices of y axis, named on the plot. *Intensity (km/mol)* is
  the `Int` column of ORCA's IR SPECTRUM table exactly as printed. *Molar
  absorption (L mol\*\*-1 cm\*\*-1)* is the `eps` column, which is the quantity
  comparable with a measured spectrum. *Transmittance (%)* is computed from that
  absorption curve by Beer-Lambert, T = 100 x 10^(-eps x c x l), with the
  concentration and path length you type in the two boxes that appear beside it
  (1 mol/L and 10 cm to start with). The caption under each plot states which
  number came from where.
- **IR, the axis**: the wavenumber axis starts at 0 and runs high to low, and
  the two ends are editable boxes, so the view can be narrowed to the region you
  care about. An imaginary mode is not drawn at a negative wavenumber: it is
  named in the note under the plot, with its value, and left off the axis.
- **IR, when the run has no IR intensities**: the Raman activity is plotted
  instead and labelled as such. A run with neither says so instead of drawing an
  empty axis.
- **NMR**: ORCA prints absolute shieldings, not shifts, so the window forms the
  shift itself as reference minus shielding. There is a reference box per
  element and a separate trace for each element. The defaults are published TMS
  shieldings at B3LYP/6-311+G(2d,p) GIAO, from the Imperial College ChemWiki NMR
  reference data set; the value used is printed on the axis and in the caption.
  An element with no published TMS value in that set has an empty box, and the
  window refuses to plot that element until a reference is typed in. The note
  under the controls says the way to a shift comparable with a paper: run TMS at
  the same method and basis, read its shielding, and type it in.
- Both: Gaussian or Lorentzian broadening with an editable FWHM, sticks or a
  broadened curve, PNG export, and a CSV of the plotted points. The caption on
  the figure states what was plotted, the broadening used and the reference.

![the IR spectrum as molar absorption, with the quantity and its units on the plot](screenshot_ir_absorption.png)

![the same spectrum as transmittance, with the concentration and path length it used](screenshot_ir_transmittance.png)

### Rotating the orbitals

The HOMO and LUMO panels can be turned in the window itself. **Draw with** picks
the renderer: *This window* (the default) draws the isosurface from the cube with
`cube.py` (the grid), `isosurface.py` (surface nets, one vertex per cell, ~30 ms
at 80 cubed) and `orbital_view.py` (shaded triangles, depth sorted, CPU only, so
no OpenGL is involved). *Avogadro* keeps the older route, which asks Avogadro to
open the cube and render a picture; it is unchanged.

The mode is not remembered: every new window opens on *This window*, so a press
never silently hands back a picture that cannot be turned. In Avogadro mode the
heading says "still picture from Avogadro (cannot be turned here)", each panel
carries the same line under it, clicking the picture explains it, and Reset view
is disabled because it does nothing there.

One camera is shared by both panels, so the HOMO and the LUMO cannot end up at
different angles. Left-drag turns it, shift-drag or middle-drag rolls about the
view axis, the wheel zooms between a quarter and four times, and **Reset view**
puts it back. The molecule is drawn over the surface as a ball-and-stick skeleton,
so the atoms the lobes sit on stay visible. While dragging, the surface is drawn
from every second grid point (faster, same shape); on release it is redrawn at
full resolution. **Save PNG**
composes whatever the panels show at that angle, re-rendered at double size, with
the labels and the isovalue as before. The isovalue box re-extracts the surface
in this mode instead of asking Avogadro.

### Where the window opens

The main window opens at about 50% of the available area of the screen it
launches on, centred, never below 900x640 unless the screen itself is smaller,
and never larger than that screen. The size and place it is left at are stored
(`window/size`, `window/position`) and restored next launch, clamped onto the
screen it opens on. A maximised window is stored at its normal geometry, so it
always comes back unmaximised. The selftest builds its own window and is
untouched by any of this.

### Drawing the HOMO and the LUMO

The MO Energy view carries a **Draw HOMO and LUMO** button. The orbital is not
in the output text, so the picture is a chain of two programs, and the window
says so rather than implying the app drew an orbital:

1. `orca_plot` reads the run's `.gbw` and writes a Gaussian cube for each of the
   two orbitals the table marks, HOMO and LUMO by the rule stated under the
   table. It is driven the documented way, `orca_plot <gbw> <inputfile>` with
   the fixed-syntax input file from manual section 9.2.7.7 ("Running orca_plot
   via input file"): plot type 1, format 7 for a Gaussian cube, the orbital
   number and operator, the output file name, the grid dimensions, the box in
   bohr and the orientation vectors. The box is the atoms plus the manual's 7
   bohr. The interactive menu (`orca_plot <gbw> -i`) is documented as
   interactive only, so the app does not type into it.
2. Avogadro opens that cube and draws its isosurface over RPC (`openFile` then
   `renderCube`), at an isovalue you can change in the window.

Each panel is labelled with the orbital number and its energy, so the two
pictures cannot be confused, and **Save PNG** writes both panels with their
labels and the isovalue on one sheet.

When a step cannot happen the window names it: the `.gbw` missing beside the
output (and where it looked), `orca_plot` missing beside every `orca.exe` the
app knows about (the one in Settings, the one it found itself, the usual install
folders) with each path tried and the `Write a plot job...` route offered, Avogadro not running, an Avogadro older than 2.1 with no
`renderCube`, or `orca_plot` finishing without a cube (with what it printed).

**Write a plot job...** is the other documented route, for when `orca_plot`
cannot produce a cube: it writes `<run>_plots.inp`, a single point on the run's
final geometry with a `%plots` block (`Format Gaussian_Cube` plus one `MO(...)`
line per orbital, manual section 9.1.2) so ORCA writes both cubes itself. The
keyword line and the charge come from the input file ORCA echoes into the
output, with job-type keywords dropped, so it costs one SCF rather than the
whole job. The orbital numbers come from the table; `homo_lumo_indices` can also
derive them from the electron count, which is only sound for a closed-shell
all-electron calculation, and the app says so instead of deriving when the
multiplicity is above one or the count is odd.

Every attempt writes `<run>-orbitals.log` beside the output: the command line,
the working directory, the orca_plot input file, the exit code, orca_plot's
whole stdout and stderr, whether the cube appeared and its size, and each
Avogadro call. That file is what to send when a step fails.

## What the summary shows, and where it comes from

| Row | Source in the output |
| --- | --- |
| Status | `****ORCA TERMINATED NORMALLY****`, or the `error termination` line |
| Final energy (Eh) | the last `FINAL SINGLE POINT ENERGY` line |
| Final energy (kcal/mol) | that same number × 627.5094740631 — no reference energy is subtracted |
| SCF | `SCF CONVERGED AFTER N CYCLES` |
| HOMO-LUMO gap | printed LUMO energy minus printed HOMO energy from the `ORBITAL ENERGIES` table |
| Wall time | the `TOTAL RUN TIME:` line |

Below those rows, **This job's results** shows what that job type reports, read
from the same output:

| Job type | Rows |
| --- | --- |
| Optimization | converged or not, and the final geometry from the last Cartesian block ORCA printed |
| Frequency | modes above zero, imaginary count, lowest and highest; then zero point energy, total thermal correction, enthalpy, entropy correction and final Gibbs free energy |
| IRC and scans | how many geometries were printed, with the first and the last |
| NMR | how many nuclei and the isotropic range, with every nucleus and its anisotropy listed |
| TDDFT | how many states are in the last absorption table and the strongest transition, with the whole table below, and the rotatory strengths of the CD table when the output carries one (never for an ESD job, whose CD table is not about the vibronic spectrum) |
| ESD | the rate constant ORCA_ESD printed, the FC/HT split (from the output's own line, or from the intensities in ORCA's `.spectrum` file when the log has none), the vibronic band maximum from that file in nm, eV and cm**-1, and the file's name |
| NumFreq + Raman | how many Raman lines and the strongest one, with the whole table below |

Two rules hold everywhere in the panel:

- **A number the output does not contain is shown as "not reported".** Never a
  zero, never a guess, never a value carried over from an earlier run.
- **Where a number is derived, the panel says so.** The kcal/mol row is a unit
  conversion of the printed energy; the gap is a subtraction of two printed
  orbital energies. ORCA prints no gap line of its own, and for an open-shell
  run the orbital table is printed per spin, so no single gap is shown there.

If ORCA is missing, or the run dies, the window says which path it tried and
what the process returned (exit code, and the error line ORCA printed), and
every value in the summary reads "not reported".

**The last table is the one that counts.** In an excited-state optimisation ORCA
prints a TD-DFT table at every geometry it tries, and the first of those
describes the geometry the run started from. The summary reads the last table,
the one at the converged geometry, and names its first transition in all three
of the units ORCA prints (eV, cm**-1, nm).

**The vibronic numbers are in ORCA's own file, not in the log.** The FC and HT
shares are the sums of those two intensity columns over the sums of the total
column, and the band maximum is the energy of the largest `TotalSpectrum`. The
same reader that plots the file supplies them, so the picture and the numbers
cannot disagree.

### The vibronic window's x range

ORCA's vibronic grid runs from about 10 800 to 173 000 cm**-1, so a band at
42 000 cm**-1 is a sliver of the full plot. The window opens on a window around
the strongest feature (five per cent of the range either side, never narrower
than 2000 cm**-1), and **Full range** puts the whole file back in one click. The
two boxes take any narrower window, and the line under them says which part of
the file is on screen. The curve itself is never resampled: only the axis
narrows, and the y axis is scaled to what is visible.

Every column of the file is drawn on the same axes, each in its own colour and
named in a legend in the corner: `TotalSpectrum`, `IntensityFC` and
`IntensityHT`. A tick box per trace hides any of them, and the y axis rescales to
what is left. For a benzene absorption run that makes the point at a glance: the
FC curve is flat and the HT curve carries the band.

**Save CSV** writes every column of the file, not just the ones that are drawn:
`Energy,TotalSpectrum,IntensityFC,IntensityHT`, one row per row of the file, so
the FC and HT parts are his as data. The numbers are written at ten significant
digits, so an intensity of 1.2e-09 stays that and does not become 0.000000.

## Saving the report

**Save report…** sits in the top right corner of the Summary pane, and the same
command is in **File → Save report…**. It is enabled only after a run has left
something in the pane: while the window is idle, while a job is running, and
after a run that never started, it is greyed out.

It opens a Save dialog in the run's folder with the name
`<job name>_report.txt`, and asks before replacing a file that is already there.
One file, three parts, in this order:

```
ORCA Workbench report
=====================

Job name        alanine_logp
Job type        Octanol/Water logP (SMD)
Method          B3LYP
Basis           def2-SVP
Extra keywords  none
Cores           8  (%pal nprocs 8 end, %maxcore 1500 MB per process)
Written         2026-12-24 23:10

Summary, as the window shows it
-------------------------------
Status: Terminated normally
... every row, the job's own results, and the note, word for word ...

===== alanine_logp_1-octanol.out =====
... that file, whole ...
===== alanine_logp_water.out =====
... that file, whole ...
===== alanine_logp.txt =====
... that file, whole ...
```

- The header is the form as it stood when the run started, not as it stands
  when Save is pressed, so editing the form afterwards cannot change what the
  report says ran.
- The summary part is `SummaryPanel.as_text()`, the same rows and the same
  wording as the pane, so the file and the window cannot drift apart.
- Every output the run produced follows, each after a line naming it: the single
  `.out` for one job; both solvent outputs and the `..._logp.txt` record for the
  partition job; every step's output in step order and the chain's record for
  the ESD chain. Files that are not there are skipped, never faked.
- Nothing else changes: the automatic `..._logp.txt` and chain record are still
  written as before. The report is an extra file he asks for, not a replacement.

### One summary per output file

A run that writes several files gets a chooser in the Summary pane's header: the
whole run first (`Whole chain`, `Whole logP pair`), then one entry per output
file, in the order the run wrote them. Picking one shows **that file's own
summary**: its status, final energy, SCF, gap and wall time, and the rows its
own job type reports, rather than the run's aggregate. The 3D view and every
**Job → Output analysis** view follow the selection, so the orbital picture, the
vibronic spectrum and the geometry are the selected file's, not the last one
written.

`Open as page` and `Save report…` follow it too: with a step selected, the page
shows that step's summary and charts, and the report carries that file's header,
its summary and that one file. The `Whole chain` entry still saves the chain and
every file it wrote. A single-run job has one file, so the chooser stays hidden
and the pane is that file.

A `.out` opened with **File → Open output…** lands in the same view: one entry,
its own summary, its own rows (the job type is read from the file's keywords and
tables) and its own charts.

### Charts in the page

The page carries the charts the selected file supports, each with its own
**Save PNG…**:

| Chart | From |
| --- | --- |
| SCF convergence | the file's own `SCF ITERATIONS` table, energy against cycle |
| Orbital levels | the `ORBITAL ENERGIES` table, the levels within 6 eV of the gap, HOMO and LUMO named, the gap marked in eV |
| IR or Raman | the file's own IR or `RAMAN SPECTRUM` table, drawn with the plot the analysis views use |
| Vibronic | ORCA's `.spectrum` file, every column in its own colour |
| Energy profile | the `Whole chain` entry: each step's final energy, side by side |

A file with no table of a kind shows no chart of that kind rather than an empty
frame, and the chart itself says why when it has nothing to draw.

### The summary as a page, and a pane you can size

The Summary pane is a column beside the log, and a chain's summary is longer
than a column shows at once. Two ways out of that:

- **Open as page** in the pane's header opens the whole summary in its own
  window: resizable, scrollable, nothing cut off, with **Copy** (the text goes
  to the clipboard exactly as it is there) and **Save report…** (the same report
  the pane's own button writes). While it is open it follows the window: a new
  run replaces what it shows.
- **Every split in the window is a draggable handle**: the left column against
  the job panel, the geometry table against the 3D views, the log against the
  summary, and the top half against the bottom. No pane can be dragged to
  nothing, each has a minimum that keeps it usable, and each split is saved on
  close and put back next session, the way the window's own size and place are.

Both buttons are greyed out until a finished run has left something in the pane.

## Tests

```
python -m unittest discover -s tests -t .
```

305 tests, about 82 seconds. They cover:

- one test per parser function, plus the cases where a value is absent, printed
  twice, or printed per spin. The parsers for optimisation, frequency,
  thermochemistry, NMR and the absorption table are also tested against real
  published ORCA outputs kept in `tests/fixtures/`;
- geometry reading and the input-file builder, including the checks that refuse
  an impossible charge/multiplicity combination;
- the window itself, run headless (`QT_QPA_PLATFORM=offscreen`) against
  `tests/stub_orca.py`, a stand-in for the ORCA 7 executable that prints a
  complete water single point and ends with the normal-termination banner;
- the Avogadro client against `tests/fake_avogadro.py`, a fake peer that speaks
  the same socket protocol, and the 3D pane against it: send, take back, and
  every failure state above.

The stub's numbers are those of a published ORCA output for water
(B3LYP-D3BJ/def2-SVP), so the parser is tested against a realistic file. Set
`STUB_ORCA_MODE=fail` to make the stub die the way ORCA does when a module
aborts, and `STUB_ORCA_DELAY` to slow it down and watch the live streaming.

### Against a real Avogadro

The pane has also been run against Avogadro 2.1.0 itself, headless. On a machine
with a display, point the test at the program:

```
ORCA_WORKBENCH_AVOGADRO=avogadro2 python -m unittest tests.test_avogadro_real -v
```

Without a display, `tests/run_avogadro_headless.sh` runs a real Avogadro under
Xvfb with Mesa's software renderer:

```
AVOGADRO_BIN=/path/to/avogadro2 \
ORCA_WORKBENCH_AVOGADRO=$PWD/tests/run_avogadro_headless.sh \
python -m unittest tests.test_avogadro_real -v
```

That test starts Avogadro, sends water, checks that a real picture came back,
and reads the geometry out again.

### Screenshots

```
QT_QPA_PLATFORM=offscreen python3 tests/make_screenshots.py /path/to/output
```

The stage-two pictures use a real Avogadro when `ORCA_WORKBENCH_AVOGADRO` is
set, and the fake peer otherwise.

## Files

```
orca_workbench/
  app.py             application setup, style, entry point
  main_window.py     the window: geometry, form, input pane, log, summary
  summary.py         the summary panel
  structure_view.py  the 3D structure view: bonds, camera, painting, background
  avogadro_pane.py   the Avogadro pane: buttons, status, the picture
  avogadro_bridge.py starting Avogadro, sending, reading back, rendering
  avogadro_rpc.py    the JSON-RPC client over the local socket
  dialogs.py         paste-geometry and programs dialogs
  geometry.py        reading .xyz and pasted coordinates
  molfiles.py        reading .mol and .sdf (V2000 and V3000, several records)
  orca_inp.py        reading an .inp back into the form, and what it could not map
  pubchem.py         a molecule by name from PubChem's PUG REST service
  orca_input.py      building the single-point input
  parser.py          small functions that read the output
  runner.py          QProcess child, streaming, stop
  settings.py        remembered settings and both executable searches
tests/
  stub_orca.py           the stand-in ORCA executable
  fake_avogadro.py       the stand-in Avogadro peer
  run_avogadro_headless.sh  run a real Avogadro with no display
  test_parser.py         parser, geometry and input tests
  test_structure_view.py the 3D structure view: bonds, camera, background
  test_gui_headless.py   end-to-end window tests
  test_avogadro_rpc.py   the socket protocol
  test_avogadro_pane.py  the 3D pane against the fake peer
  test_avogadro_real.py  the 3D pane against a real Avogadro (opt-in)
  make_screenshots.py    renders the screenshots
  make_structure_shots.py  the 3D structure view's screenshots
  data/water.xyz
  data/caffeine.sdf
```

## Known limits

- One job at a time. Nothing is queued.
- Stop ends the ORCA process; on a parallel run, ORCA's helper processes may
  take a moment to disappear from the process list.
- The Avogadro socket transport for Windows named pipes is written and unit
  tested for its logic, but has not been run on Windows: everything here was
  exercised on Linux against Avogadro 2.1.0.
- The Avogadro pane is a picture of Avogadro's view, not a live embedded
  viewport. Avogadro's own window is where you rotate and edit; the **3D
  structure** tab is the one that turns inside this window.
- The 3D structure view perceives single bonds only: a distance cannot tell a
  double bond from a single one. Bond orders are drawn when the file states
  them.
- The window has not been packaged with PyInstaller yet.
