# ORCA Workbench

One file. Double-click `ORCAWorkbench.exe`. No Python needed.

**Windows will warn the first time**, because the file is not signed with a paid
certificate. Click **More info**, then **Run anyway**.

## What it does

A single window for running ORCA 7 jobs on a molecule you already have as an
.xyz file, with a 3D structure view of its own and Avogadro 2 beside it.

- Open or paste a geometry: .xyz, .mol and .sdf all work, and the atoms and
  coordinates appear in a table.
- Pick a job type from the list of 26, set method, basis, charge, multiplicity
  and any extra keywords. The ORCA input pane shows the exact file that will be
  written, `%`-blocks included, and you can type in it: what is there is what
  runs.
- F5 runs it. ORCA's output streams into the window live, Shift+F5 stops it.
- The summary reads the numbers out of the output, and each job type gets its
  own rows. **Save report…** writes the summary and every output file of the run
  into one text file he can keep.
- **Job → Output analysis** gives five views of the run that is loaded, each a
  sortable table rather than the log scrolled to a place.
- The IR / Raman and NMR views draw the spectrum itself: broadening you control,
  TMS-referenced shifts, and PNG and CSV export.
- The MO Energy view draws the HOMO and the LUMO as pictures: `orca_plot` writes
  a cube from the run's `.gbw` and Avogadro draws the isosurface.
- The **3D structure** tab draws the molecule in the window itself: ball and
  stick, element colours and radii, bonds from the distances when the file does
  not state them, drag to turn, wheel to zoom, shift-drag to move it, Reset view,
  and a background colour of your own that is remembered. **Open larger...** puts
  the same molecule in its own window with a PNG to save, and after a run the
  view switches to the geometry ORCA reported.
- The 3D view drives Avogadro 2 over its own socket: Send to Avogadro pushes the
  geometry across, Take back brings what you edited back into the table and into
  the input, and after a job the coordinates ORCA reports are sent over.
- The window is bold throughout, and it opens at a size that fits the screen it
  launches on, remembering the size and place you leave it at.

## New in 1.8.37: a Presentation button, and the deck travels inside the exe

**Presentation sits in the menu bar beside About.** One click opens the
ten-slide deck that goes with the program: what it is for, what has to be on the
machine before it runs, the molecule and then the job, what comes back from a
run, the 3D view with Avogadro beside it, the twenty-six job types, and where to
download it. The slides carry their speaker notes.

The deck is inside `ORCAWorkbench.exe`, so there is nothing to download and no
file to keep beside it. It is written out to a temporary folder and handed to
whatever program Windows uses for a .pptx. If this build carries no deck, if
the copy cannot be written, or if no program on the machine will open it, the
button says which of those three happened rather than doing nothing.

**The geometry pane shows every button whole at its narrowest width.** The file
name in that row now shortens with an ellipsis when the pane is narrow, so
Open, Paste and Descriptors stay readable at 870 px.

## New in 1.8.27: an Open opens what the file is

**The geometry pane's Open button, and File → Open…, read the file he hands
them.** An ORCA output opens as an output, exactly as File → Open output does,
and the 3D pane then shows that run's final geometry; a chain record opens as a
chain, a logP record as a pair, a geometry as a geometry. No more "use File >
Open output" dead end: the refusal is kept only for a file that is none of those,
and it says what the file actually is and shows how it starts.

The geometry Open dialog lists those files too, so an output or a record can be
picked right there.

## New in 1.8.27: the records are in the Open output list

**File → Open output…** lists a run's record files by default, not only `.out`
and `.log`: the first filter entry is "ORCA output and run records
(*.out *.log *.txt)", so `<job>_esd_chain.txt` and `<job>_logp.txt` appear in the
folder beside the outputs. There is a named entry for the records on their own,
one for the outputs on their own, and All files stays for everything else. No
one has to know to switch the filter to reach the chain or logP record.

## New in 1.8.26: the HOMO and LUMO window at any size

The window is **freely resizable**: the two orbital panes fill it and keep their
proportions, so a large monitor gives large orbitals instead of the same small
pictures in a bigger frame. Its smallest size is the one the control row needs,
so no control is ever drawn over another. A resize redraws at the new size and
never resets the view, the isovalue or which window draws the surfaces, and the
two panes stay on one camera before and after.

Each pane has a **Large** button: it puts that orbital across the whole window
and the button then reads **Both** to bring the other one back. The angle and the
isovalue carry over, because it is the same pane, only wider.

The cube reader no longer complains about a file it can read. It finds the atom
count and origin line instead of assuming it is the second line, so a cube with
an extra comment line (ORCA and other writers do not agree on that) opens
quietly, and the "Line 2 ... should hold the number of atoms and the origin"
message only appears for a file that really has no such line.

## New in 1.8.25: a finished chain, opened again

**Every run gets its own folder.** A run writes into a dated, timed folder under
the run folder (`2026-12-25_0932_14`), and the log, the inputs, the outputs, the
record and the report all go in there. The run folder setting stays the parent,
the window follows the run it just made, and an old set is never replaced.

The caption under a spectrum plot is **as tall as it wraps to** at the window's
width, so a three-line sentence is whole instead of losing its last line, and it
reflows as the window is resized. The same is done for the step labels under the
energy profile, the note on the HOMO/LUMO sheet and the hint on the 3D canvas.

The **orbital level chart** now reads the occupancy column: the HOMO is the last
orbital with occupancy above 0.5 and the LUMO the first below it, so a table
whose core levels sit at -277 eV can no longer be mistaken for the gap. Blank
lines between the rows, the "*Only the first 10 virtual orbitals" note and a
table printed in pieces are all handled, an unrestricted run names the spin it
draws (SPIN UP or SPIN DOWN) rather than mixing the two, and a table whose
occupied levels are all far below zero is refused with a plain sentence instead
of drawn wrongly.

**File → Open output…** now takes the record a finished ESD chain writes,
`<name>_esd_chain.txt`, and rebuilds the whole chain from it: the chooser comes
back with **Whole chain** first and one entry per step file it lists, the chain
summary is the same one the run left behind (per-step rows, the spectrum's own
numbers, and the files in the order the chain wrote them), and the energy profile
across the steps is drawn as before. Every step entry opens with its own summary,
its own geometry and its own charts.

A file the record lists but that is no longer beside it gets its own entry ending
in **(missing)**, and picking it says so plainly instead of the open failing. The
chain itself still opens, and then the summary shows the numbers the chain wrote
down when it finished, with a line naming the files that are gone.

**A finished logP pair opens from its record too.** `<name>_logp.txt` comes back
as the pair view: **Whole pair** first in the chooser, then 1-octanol and water,
each with its own summary and charts, and the pair showing both Gibbs energies,
the transfer dG, logP and the arithmetic it comes from. A solvent output that is
gone shows as **(missing)** and the pair still reports the numbers the record
wrote down.

## New in 1.8.24: the summary as a page, and every vibronic curve

**Open as page**, in the Summary pane's header, shows the whole summary in its
own window: resizable, scrollable, nothing cut off, with **Copy** and
**Save report…** in it. It follows the window while it is open, so a new run
replaces what it shows.

A run that writes several files now gets a **chooser in the Summary pane**: the
whole run first, then every output file. Picking one shows that file's own
summary, and its own pictures follow it: the 3D geometry and every Output
analysis view. Open as page and Save report follow the selection too, so one
step's page saves that step, and the whole-chain entry still saves everything.

The page also carries the **charts** the selected file supports, each with
**Save PNG…**: its SCF convergence from its own iteration table, an orbital level
diagram with the HOMO and LUMO named and the gap in eV, its IR, Raman or vibronic
spectrum, and for the whole chain an energy profile across the steps. A file with
no such table shows no such chart.

**Every split in the window is a draggable handle**: the left column against the
job panel, the geometry table against the 3D views, the log against the summary,
and the top half against the bottom. No pane can be dragged to nothing, each has
a minimum that keeps it usable, and each split is remembered next session.

The vibronic window draws **all three columns** of ORCA's `.spectrum` file on the
same axes, each in its own colour with a legend: `TotalSpectrum`, `IntensityFC`
and `IntensityHT`. A tick box per trace hides any of them, the x range and Full
range work across all three, and Save PNG and Save CSV cover all of them. For a
benzene absorption run the FC curve is flat and the HT curve carries the band.

## New in 1.8.23: the ESD chain's numbers, read from the right place

Three corrections to what the summary said after an excited-state chain, all
from a real benzene run:

- The excited-state step now names the **first transition of the last TD-DFT
  table**, the one at the geometry the optimisation converged to, in eV, cm**-1
  and nm. It used to report the first table's first row, which is the geometry
  the run started from.
- **No rotatory strengths on an ESD chain.** ORCA prints a CD table in its ESD
  runs too, and the chain was reading it; a vibronic spectrum is not a CD
  spectrum. R is hidden for the chain and for a standalone ESD job, and stays
  exactly as it was everywhere else, TD-DFT absorption included, because R is
  the number an ECD run is read for.
- The **FC / HT share** and the **vibronic band maximum** are read from ORCA's
  own `BASENAME.spectrum` file, where the curve actually is: the shares are the
  two intensity columns' sums against the total, and the band maximum is the
  energy of the largest `TotalSpectrum`, in nm, eV and cm**-1.

The vibronic window also gets an **x range**: it opens on a window around the
strongest feature instead of the whole 10 800-173 000 cm**-1 grid, two boxes take
any window, and **Full range** puts the whole file back. Its **Save CSV** now
writes all four columns ORCA wrote, named as ORCA names them (Energy,
TotalSpectrum, IntensityFC, IntensityHT), every row of the file, instead of the
two columns the plot draws.

## New in 1.8.22: one file to keep for the run

**Save report…**, in the top right corner of the Summary pane and in
**File → Save report…**, writes one text file for the run: a short header (job
name, job type, method, basis, extra keywords, the cores it ran with, the date
and time), then the summary exactly as the pane shows it, then every output file
the run produced, each after a line naming it.

For the octanol/water logP that is both solvent outputs and the `..._logp.txt`
record; for an ESD chain it is every step's output in step order. The name
offered is `<job name>_report.txt` in the run's folder, and an existing file is
not replaced without asking. The button is enabled only when a finished run has
left something in the summary. The files the window writes by itself are
unchanged: this is an extra one he chooses.

## New in 1.8.21: the core count is yours, and it reaches every input

A **Cores** box beside charge and multiplicity. Every input the window writes
carries

```
%pal
  nprocs 8
end
%maxcore 6000
```

at the top, before the job's own blocks: a single job, each step of the ESD
chain, and both solvent runs of the partition job. `%maxcore` is sized to the
machine, four fifths of the RAM split across the processes, kept between 500 and
6000 MB per process.

It starts at every core up to eight, is remembered between sessions, and shows
beside the box exactly what will be written. A remembered count from a bigger
machine is clamped to this one's, and the box says so rather than clamping in
silence; the box cannot be set above the machine's count.

## New in 1.8.20: the ESD chain in one entry

One job type runs the whole ESD chain from one form snapshot: the ground-state
optimisation with its analytic Hessian, then the S1 (or T1, or both) optimisation
with its numerical Hessian, then the spectrum, with the Hessian paths filled in
by the window from the files those steps wrote. Nothing asks for a Hessian file,
and a step that finishes without writing one stops the chain with a reason
instead of falling back to a picker.

Choose what the chain ends with: absorption or fluorescence (S0 and S1),
phosphorescence (S0 and T1), or intersystem crossing (S1 and T1). Every step is
written from the same snapshot, so the functional, basis, grid, NRoots and
optimised state cannot drift, and the spectrum run is given the ground-state
geometry the first step printed.

The summary lays the chain out in order: each step's energy, lowest mode and
imaginary modes, the lowest excitation from the excited-state step, the
spectrum's numbers with its band maximum and the rotatory strengths when ORCA
prints its CD table, then every file with the step it belongs to. Files carry the
step in their names (`<name>_esd_1_s0.inp`, `_esd_2_s1.inp`,
`_esd_3_spectrum.inp`), and `<name>_esd_chain.txt` records the whole chain.

## New in 1.8.19: the logP result is saved beside the outputs

When both runs finish and the pairing check passes, the partition job writes the
result next to the two `.out` files as `<name>_logp.txt`: both Gibbs energies
with the run each came from, the transfer free energy in Eh and kcal/mol, logP,
the level of theory and solvent model, the temperature and the 2.303RT
constant, the date, and the two input file names, in plain text that reads
without the window. It says on its face that the number is a computed estimate
from SMD solvation, not a measured partition coefficient.

An earlier result is never replaced (the next one is `<name>_logp_2.txt`), and a
chain that stopped early, or failed the pairing check, writes no file rather than
a partial one.

## New in 1.8.18: octanol/water logP, from two SMD runs

One job type runs the molecule twice, optimised with its frequencies in
1-octanol and then in water, both with SMD, and computes logP from the two Gibbs
energies:

```
! B3LYP def2-SVP Opt NumFreq D4

%cpcm
  smd true
  smdSolvent "1-octanol"
end
```

Both inputs are written from one snapshot of the form when Run is pressed, so
the second run cannot pick up a change made while the first one was going.

logP = -dG / (2.303 RT), dG = G(1-octanol) - G(water), 627.5095 kcal/mol per
Hartree, 2.303RT = 1.3643 kcal/mol at 298.15 K. The summary shows both Gibbs
energies, the transfer free energy and logP, with the arithmetic underneath, and
says it is a computed estimate from SMD solvation, not a measured partition
coefficient. It shows no number when either run did not finish with
thermochemistry, or when the two inputs disagree on method, basis or geometry.

## New in 1.8.17: his portrait on the About page

The About page now carries his portrait beside the name, taken from
eamgad.github.io at the only size the site holds and built into the program, so
it shows with no network at all. It is drawn 96 points wide and built at twice
that for a high-DPI screen, and never upscaled.

## New in 1.8.16: About is a page in the program

Pressing About used to hand you to a browser tab. It now opens a page inside the
window: the version of the build that is actually running, which build it is
(the packaged exe or a copy from source), the Python and Qt under it, the
author, the licence, a short description of what the tool does, and the links as
read-only text with a Copy button. Nothing is fetched when it opens, so it reads
the same with no internet and no browser.

The version comes from the running build. The release workflow now refuses to
build a tag whose name disagrees with the version in the package, and the exe's
`--selftest` prints `version=` beside `frozen=True`, so a release cannot quietly
carry an older number.

![the About page](screenshot_about.png)

## New in 1.8.15: the multiscale layer you tick, and what ORCA can and cannot do about optical rotation

**Multiscale QM/XTB (ONIOM2), linked to the job.** The last column of the
geometry table is `QM`: tick the atoms ORCA should treat at the high level, and
everything left unticked goes to the low level. `All` and `None` beside the
switch mark the whole system or clear it. Consecutive atoms are written as the
manual's inclusive range (`{0:3}`), scattered ones as its list (`{0:2 27:28}`),
and a new geometry starts with nothing marked.

The partition belongs to the system rather than to a run type, so it is a switch
over whichever job type you picked: ORCA's own example (6.2.3) runs a NEB on a
QM/XTB potential. Tick it on Optimization and the input is `! QM/XTB B3LYP
def2-SVP Opt` with the `%qmmm` block; the "Multiscale QM/XTB (ONIOM2)" entry in
the list is the single point on that potential and turns the switch on for you.

The low level is the manual's Table 6.8: XTB2 (GFN2-xTB), XTB1, XTB0, g-XTB,
GFN-FF, HF-3c, PBEh-3c, r2SCAN-3C, PM3 and AM1, each carrying its own run type,
or "another method" for `! QM/QM2` with `QM2CustomMethod "PBE D3BJ"` and
`QM2CustomBasis "def2-SVP def2/J"` as the two separate keywords 6.2.2.1 names.
The charge and multiplicity on the form are the QM region's, as 6.2.3.1 says;
the row under the switch is the whole system's (`Charge_Total`, `Mult_Total`).
The job refuses to be written without a layer, with an atom the geometry does
not have, or with a low level that is not one of the manual's.

![the multiscale job, with its layer ticked in the table](screenshot_multiscale.png)

**Optical Rotation / ORD is greyed, with the reason under it.** ORCA 7 cannot
compute optical rotation or an ORD curve: its electrical-properties block (5.21),
its TD-DFT chapter (5.7) and the manual's own index name no optical-rotation,
specific-rotation or ORD keyword, and its tutorials cover ECD and VCD only. The
window will not write an input that claims to compute one. What ORCA does print
is the rotatory strength of every TD-DFT transition, so **TDDFT Absorption** now
reads the CD spectrum table beside the absorption table and shows each state's R
next to its oscillator strength, with the largest |R| in the summary. It does not
convert R into a specific rotation.

![the TDDFT summary with the rotatory strengths](screenshot_ord_results.png)

## New in 1.8.14: the structure in 3D, in this window

The structure now has a view of its own inside the window, so turning a molecule
no longer means leaving the program. It is the **3D structure** tab, beside the
Avogadro pane, and it opens on that tab.

- **Ball and stick.** Each atom is a shaded sphere sized from its van der Waals
  radius and coloured the way a chemist expects: oxygen red, nitrogen blue,
  sulphur yellow, carbon grey rather than black so it stays visible, hydrogen
  white. Each bond is a stick split at the middle and coloured by the atom on
  each side.
- **Bonds come from the file when it states them.** A .mol, .sdf or PDB has its
  own bond list, double and triple bonds drawn as parallel sticks. An .xyz,
  pasted coordinates or an ORCA output has no bond list at all, so the bonds are
  perceived from the distances against the covalent radii: a hydrogen bond at
  1.9 A is left out, and so are two atoms sitting on top of each other. A
  distance cannot tell a double bond from a single one, so perceived bonds are
  drawn single, and the status line says the bonds came from the distances.
- **Drag to turn it.** Left-drag turns the molecule, and the vertical part of the
  drag tilts it. The wheel zooms between a fifth and eight times. Shift-drag,
  middle-drag or right-drag moves it about the view. **Reset view**, or a
  double-click on the view, puts the angle, the size and the position back.
- **The background is yours.** **Background...** opens a colour picker. The
  default is a dark slate that keeps grey carbon and white hydrogen readable on
  it; a light colour works too, and the far side of the molecule is then dimmed
  towards black instead of towards the background, so nothing washes out. The
  colour is remembered the next time the window opens.
- **It follows the run.** After a finished job the view switches to the geometry
  ORCA printed in its output, which for an optimisation is the geometry the run
  ended on rather than the one it started from. The status line says which of the
  two is on screen and the button beside it goes back to the other.
- **Open larger...** gives the molecule its own resizable window with **Save
  PNG...**, at twice the size on screen. Both views share one camera, so they
  never end up at different angles.
- Nothing is launched and nothing else has to be installed: the drawing is
  numpy and Qt painting, so no OpenGL context can fail, and it is checked in the
  build by `--selftest` along with the rest.

## New in 1.8.13: the input pane is yours to edit

The ORCA input pane used to be a preview. It is now the file itself: click in
it and type, and Run writes exactly what it holds, character for character,
with no newline translation and no line rewritten.

- **Nothing is regenerated over your text.** Change the job type, the method,
  the basis, the charge, or load a different geometry, and the pane keeps what
  you wrote. The line under it says the form has moved on, so the two
  disagreeing is something you see before a long run shows it to you.
- **Your text and the form are never silently merged.** The window does not
  rewrite your lines and does not splice the form's keywords into them.
  **Rebuild from the form** puts the form's own input back in one click, and
  **Go back to the file as it is** puts an opened file back.
- **A run uses your text.** Edit an opened file and Run writes your version,
  not the bytes on disk. If the form has changed since you edited, Run asks
  once which of the two you meant: your text, or a rebuild. Nothing is thrown
  away either way.
- **The refusals still apply, and they read your text.** An empty pane, a
  non-ASCII character, no coordinate block, a charge that leaves no electrons
  or a multiplicity whose parity cannot match them, and `Freq` with RIJCOSX
  without a `%freq Hess2ElFlags` line are all refused in the same plain words,
  and nothing is written. A refusal never clears the pane.
- **The generated keyword lines are not forced on you.** Once you type, the
  `!` line is yours; the window's version is one button away instead of being
  merged in.
- **One refusal narrows because of this.** An analytic Hessian with RIJCOSX is
  now allowed when you write the `%freq Hess2ElFlags 1,2,2,1` line yourself:
  the reason the window refused it was that it never wrote that block, and you
  can. Without the line it is refused exactly as before.

## New in 1.8.12: an excited state's Hessian is numerical, and RIJCOSX with an analytic one is refused

An ESD: S1 Opt + Hess run written as "Opt Freq" died in ORCA before it reached
the SCF, with nothing in the output but the basis set information.

- ESD: S1 Opt + Hess and ESD: T1 Opt + Hess now write "Opt NumFreq": the
  Hessian is numerical, taken from the excited state's analytic gradients. The
  manual allows an analytic Hessian for SCF methods and only for certain
  excited-state methods under their own restrictions, and it points at a
  numerical frequency calculation to verify an excited-state stationary point.
- ESD: S0 Opt + Hess keeps "Opt Freq": the ground state's analytic Hessian is
  supported and much cheaper, and that is the one the ESD runs need from it.
- TDDFT Fluorescence / S1 Opt is unchanged: it is an optimization and asks for
  no frequency at all; the excited-state Hessian comes from the job above.
- A job that asks for an analytic Hessian while RIJCOSX is on the extra
  keywords is now refused, in the same plain style as the other refusals: an
  analytic Hessian with RIJCOSX needs a "%freq Hess2ElFlags" line in the input,
  which this window does not write, and NumFreq is the way. Nothing is written
  for it, so ORCA is not started on an input that cannot work.

## New in 1.8.11: all three states are found, and every one is named

The indices are measured from the neutral, and until now the neutral was
whatever run happened to be open in the window, so an anion opened last made
every calculation refuse. The folder search now looks for all three states: a
charge 0 output with this molecule's atoms, a charge +1 one and a charge -1 one,
offered the same way.

- The run in the window stays the neutral when it is itself charge 0.
- When it is not, a single charge 0 output in the folder is used as the neutral
  and named: "The neutral is aa_sp.out (charge +0, multiplicity 1), found in the
  folder."
- When several charge 0 outputs are there, they are listed and one is chosen by
  clicking it; nothing is picked for him.
- When none is there, the line says so and the run in the window stays the
  neutral, with the refusal naming the charge that run states.
- Every state is a list of its own, so the neutral, the cation and the anion are
  all visible and all correctable, and the line above the table names the three
  files with their charge and multiplicity, before and after Calculate.

## New in 1.8.10: the neutral has to be the neutral, and a refusal names what it compared

The indices are measured from the neutral, so the run in the window must be the
charge 0 run. A run at any other charge is now refused, in words that say what
that file states: "The run in this window states charge +1 and multiplicity 2,
so it is not the neutral state."

The refusal for two runs that print one table also says which two and what each
file claims to be, instead of a bare "two of the three runs print the same
charges". A copy of a run saved under another name, or the same job run twice,
is what that refusal usually means, and the line now shows the matching
charges, the first three atoms of them, and the charge and multiplicity each of
the three files states.

## New in 1.8.9: a calculation that cannot finish says so, and never shows half a table

The Fukui table is either the whole answer or nothing. Before this, a failure
while working the indices out stopped part-way and left the columns that had
already been filled on screen, which reads as a result that is missing its
numbers rather than as a failure. A windowed program shows no console, so the
error itself was invisible.

- The eight columns are worked out first and put on the table only when all of
  them are ready. If anything goes wrong, the table is cleared and the window
  says so: what failed, in what way, and how many atoms were read from each of
  the three files.
- If one of the three files holds no Mulliken table, the table is cleared and
  the line names what each file gave, instead of leaving an earlier pair's
  table in place.
- Choosing a cation or an anion whose atoms do not line up with the run in the
  window says so at once: "holds 2 atoms where this run has 3, so the indices
  cannot be worked out from it". It can still be loaded, but the reason it will
  not compute is on screen from the moment it is chosen.
- A finished calculation states how many atoms it used: "Calculated from three
  states, 20 atoms in each."

The folder search reads every `.out` file in the folder, not the first two
hundred: a cation that sorts late is found in a big folder. Only a file over
64 MB is skipped, and the note says so, since a single-point output is a few
hundred kilobytes. The search note also stays on the page: choosing a file by
hand no longer replaces it, so what the folder held is still readable after a
file has been picked.

## New in 1.8.8: the candidates are a list you can click, and the search says what it left out and why

**The cation and anion candidates are on the page.** They used to sit behind a
drop-down, and a drop-down whose popup does not appear leaves nothing to click.
Each side is now a short list of its own, one row per file, always open while
there is something in it: one candidate is one row, three or more scroll inside
three rows. Clicking a row uses that file, and the row in use is highlighted.
An empty side shows no list.

**The search says what it left out and why.** A folder holding two charge +1
outputs used to report only "found 1 cation candidate", and nothing said what
happened to the other one. The search now
counts both sides, including a side that found nothing, and names every file it
did not offer with the reason:

- "1 cation candidate of 2 outputs that read charge +1: aa_sp_cat_2.out has no
  MULLIKEN ATOMIC CHARGES table, and the file looks half written: it stops
  mid-line and has no ORCA TERMINATED NORMALLY line, so re-run that job."
- "No anion candidate, though 1 output read charge -1: aa_sp_an.out holds 19
  atoms where this run has 20, so it is a different molecule."

Each reason is in plain words: no charge table, a different atom list (with the
count or the first atom that differs), a different charge, the run already open
in the window, a file that could not be read. Only the first two files are
named, then "and N more". The same sentence goes on the window's own status
line, so it is still readable after the search note is hidden.

A file with no charge table is now also described: whether it looks half
written, which is what an interrupted write leaves behind and means the job
should be run again, or whether it ends with ORCA TERMINATED NORMALLY, which
means that run simply printed no population analysis and another file has to be
chosen. The search rules themselves are unchanged.

## New in 1.8.7: the spin-population table reads, one writer per log, and a refusal that says why

Three fixes that came out of a cation and an anion that would not load.

**A doublet reads as a state again.** A cation and an anion are open shell, and
ORCA heads their table "MULLIKEN ATOMIC CHARGES AND SPIN POPULATIONS" and
prints a spin population after each charge. The reader wanted exactly one
number per atom, so it found no table at all and refused both states. It now
accepts either header and takes the first number on the row, the charge, and
ignores the spin population. The atoms are still checked against the neutral
run, so three different molecules are still refused.

**The log is written once.** ORCA writes an output file of its own, named after
its input, and since 1.8.6 that name is the same as the log this window keeps.
Two programs writing one file is how a log comes out garbled or half written.
The window now captures the run's stream beside the log and keeps exactly one
of the two at the end: ORCA's own file when ORCA wrote one, the captured stream
when it did not. Whichever it is, there is one complete file per run, and the
`.stream` file is gone by the time the run ends.

**A refusal says why.** When a chosen cation or anion output holds no Mulliken
charges, the window now reads that file and says what it found instead of only
saying the table is missing:

- if ORCA terminated normally, it says so, and that the population analysis was
  switched off or the job prints no SCF;
- if it did not, it quotes the line ORCA printed about it, preferring the
  specific complaint over the generic closing line, so an SCF that did not
  converge or a charge and multiplicity error appears in the message;
- an empty file is reported as empty.

The same sentence appears on the window's own line, so it is still there after
the message box is dismissed.

## New in 1.8.6: the log name carries the charge

The neutral, the cation and the anion of one molecule used to write the same
`job_sp.out`, so each run replaced the last and only one output was left. The
log name now carries the charge of the run in the form:

- charge 0 keeps the plain name: `aa_opt_freq_sp.inp` and `aa_opt_freq_sp.out`
- charge +1: `aa_opt_freq_sp_cat.inp` and `aa_opt_freq_sp_cat.out`
- charge -1: `aa_opt_freq_sp_an.inp` and `aa_opt_freq_sp_an.out`
- any other charge appends the signed charge: `aa_opt_freq_sp_q+2.inp` and
  `aa_opt_freq_sp_q+2.out`

Both names carry the tag, so one state is one input and one output, and the
output ORCA writes itself, named from its input, carries the charge too.

A run never replaces a file that is already there. When the plain name is taken,
the window says so on the line that names the files and writes the next free
number instead, `aa_opt_freq_sp_cat_2.inp` with `aa_opt_freq_sp_cat_2.out` and
then `_3` and so on, so an earlier run is kept. The two names always carry the
same number.

The log name is shown in the same line as the input file, before Run is pressed,
so it is clear which file the run will write. The Fukui window reads the charge
from inside each output, so it finds these whatever they are called.

## New in 1.8.5: the cation and the anion are found for you

The Fukui Indices window used to ask for two files with nothing to tell them
apart. Now, when the neutral run is opened, it searches the neutral's own folder
for the other two states and offers them.

- A file is a cation candidate when its own output says charge +1, and an anion
  candidate when it says charge -1, and in both cases only when its atoms match
  the neutral run atom for atom. A different molecule sitting in the same folder
  is not offered.
- When exactly one of each is found, both are filled in and Calculate is ready,
  with each one's charge and multiplicity written beside its name.
- When there are several, they are listed in a drop-down beside each picker so
  he chooses, rather than the program guessing.
- When none is found, the window says what it looked for and where, and the two
  pickers stay manual.
- The charge and multiplicity come from the last SCF settings block in the file,
  or from the echoed `* xyz <charge> <multiplicity>` line when the run stopped
  before the SCF.
- Calculate refuses when the cation's charge is not +1 or the anion's is not -1,
  naming the charge it found. Multiplicity is shown but never tested: a
  protonated amine cation is a legitimate singlet. A file that states no charge
  is shown as "charge not stated in this file" and is not refused on that basis.

## New in 1.8.4: open a finished output, and get back to it

**File → Open output…** reads a finished ORCA .out, and the window then behaves
exactly as it does after a run: the summary fills, the geometry the output used
goes into the atom table when the table is empty, the raw output goes in the log
pane, and every Job → Output analysis view works from it. A line under the atom
table names the output being described, so the views never describe a file the
window does not name.

**File → Recent runs** lists the outputs opened or run most recently, newest
first. Each entry reopens that .out the same way. The list is remembered between
sessions, and an entry whose file has since been deleted shows as "(missing)"
and does nothing when clicked rather than failing.

The two routes are kept apart on purpose: a geometry file chosen through Open
output is refused and told to use File → Open…, and an .out chosen through
File → Open… is refused and told to use File → Open output…. A file with no ORCA
banner, input echo or CARTESIAN COORDINATES block is refused rather than shown
as an empty run.

## New in 1.8.3: Fukui asks before it computes

The Fukui Indices window now has a **Calculate** button. Choosing the cation and
the anion outputs no longer fills the table on its own: the table waits for the
button, and the line above it says what is chosen and what is still missing.

The button refuses, in words on the page, three cases that can only produce a
table of zeros:

- the cation and the anion are the same file;
- the cation, or the anion, is the file already open in the window, so that
  state would be the neutral run;
- two of the three runs print the same Mulliken charges, which is what happens
  when a copy of one output is picked for another state.

Files are compared by their real path and by their contents, so a copy under
another name is caught as well. The yellow tie marking and the explanation line
under the table are unchanged.

## New in 1.8.2: the L or D mapping is a table, not a guess

The Stereochemistry page used to say "L is (S) except cysteine". That is right
for the twenty proteinogenic amino acids and wrong for selenocysteine, which is
(2R) like cysteine: the old rule would have called L-selenocysteine D and shown
a red disagreement with the geometry.

So the mapping is now a table of residues whose L configuration has been
checked, each with the CIP label the L form carries: the twenty proteinogenic
amino acids, selenocysteine (R, ChEBI:16633) and pyrrolysine (S, ChEBI:21860).
Cysteine (R) is ChEBI:17561. Every entry is written out rather than inherited
from a rule, so a residue added later has to be checked.

- The residue is identified from the molecule's own side chain: the side chain
  is cut off at the alpha-beta bond and compared with a reference for each
  residue. The file's residue name is used only when the side chain cannot be
  identified, and only when that name is in the table.
- Proline's side chain closes onto the backbone nitrogen, so it cannot be cut
  free; it is recognised by the five-membered ring through that nitrogen. The
  six-membered ring is pipecolic acid, which is not in the table.
- A residue that is in neither the table nor the file gets its CIP label and no
  L or D, with a line saying the mapping is not defined for it. The CIP label
  and the L or D stay in separate columns, so no letter appears that the
  program cannot justify.
- The measured route, the triple product, is independent of the table and still
  answers for any residue; the two are only compared when both have an answer.
- A carbon that looks like an alpha carbon but sits inside another residue's
  side chain (pyrrolysine's ring carbon is one) is shown as a plain stereocentre
  with its CIP label and no L or D.

## New in 1.8.1: PDB files

**File → Open** now reads .pdb as well, and does it honestly rather than
optimistically.

- The element comes from columns 77-78 when the file fills them, and from the
  atom name when it does not. An atom name is not an element name: CA is a
  carbon alpha in an amino acid and a calcium ion in a HETATM, so the residue
  decides which reading is meant.
- Alternate locations: the blank and A conformers are kept, and the log names
  the ones that were dropped.
- A file with several models opens the first and offers the rest, the way an
  SD file does.
- Bonds come from CONECT when the file has them. Where it has none, they are
  perceived from the coordinates the way the .xyz path does, and the log says
  which route was used. CONECT states which atoms are bonded, not the bond
  orders, so those bonds are single and the log says that too.
- Waters and hydrogens are kept. When a file holds waters you are asked, with
  keeping them as the answer that happens if you just press Return.
- The chain, residue name, residue number and atom name are kept per atom, so
  the Stereochemistry page names a residue ("CA of ALA 1 A") instead of showing
  an atom number.
- A PDB whose atoms cannot be read says why rather than opening an empty
  window.

## New in 1.8.0: L or D for every amino acid, decided two ways

**Descriptors → Stereochemistry** lists every stereocentre RDKit finds in the
loaded molecule with its R or S, and for each alpha carbon of an amino acid the
L or D that follows from that label. Alongside it, the same page works the
answer out a second, independent way: the signed scalar triple product of the
three bonds about the alpha carbon, which is the corn rule written as a number.

- The CIP route maps the label to L or D with the rule every textbook uses:
  L is (S) for every proteinogenic amino acid except cysteine, where L is (R).
  Cysteine is recognised by its side chain, a carbon bearing a sulphur.
- The geometry route takes a = C(alpha)->N, b = C(alpha)->C(carboxyl) and
  c = C(alpha)->C(beta), and computes a.(b x c). Positive is L, negative is D,
  and the mirror image flips the sign. The page says so, and the convention was
  checked against L- and D-alanine and against L-cysteine.
- A peptide gives one row per residue, because an alpha carbon is found by its
  bonds (to a nitrogen, to a carbonyl carbon and to one further substituent),
  not by the molecule's name.
- When the two routes disagree the row is red and the page says so in words:
  a disagreement means the bonds were perceived wrongly, the geometry is not a
  real conformer, or the residue is not one of the standard amino acids.
  Neither answer is picked for you.
- Glycine, or any alpha carbon with two identical substituents, is reported as
  achiral rather than given a label.
- A geometry with no hydrogens cannot use the corn rule, which sights along the
  alpha hydrogen, so that row gives the CIP answer and says why the second
  answer is missing. RDKit cannot work out bond orders without hydrogens
  either, so such a geometry is read as connectivity alone and the page says so.
- A molecule with no amino acid at all still lists its stereocentres with R and
  S, and says there is no alpha carbon to assign L or D to.

## New in 1.7.0: four more analysis views, and one ORCA cannot give

**Job → Output analysis** now holds nine views. The new ones:

- **Mass Spectroscopy.** ORCA prints no mass spectrum, so this one is computed
  here from the molecular formula in the output's own coordinate block:
  monoisotopic mass, average mass, and the M, M+1, M+2 envelope with real
  natural abundances, drawn as a stick spectrum. A chlorine gives M+2 at about
  a third of M and a bromine gives two peaks of nearly equal height, which is
  what the pattern should do.
- **Conformer Analysis.** From a GOAT run: the conformers it found, their
  relative energies, degeneracies and ORCA's own shares, plus the Boltzmann
  populations computed here at a temperature you set (298.15 K to start).
  **Load the selected conformer** reads that conformer's geometry out of the
  ensemble file GOAT wrote beside the output and puts it in the atom table.
- **Fukui Indices.** f- = q(N) - q(N-1), f+ = q(N+1) - q(N), f0 = (f+ + f-)/2,
  from the Mulliken charges of three runs. The run in the window is the neutral
  state; choose the cation's and the anion's output files and the table fills.
  The largest value in each column is marked, and three files that do not hold
  the same atoms in the same order are refused rather than combined.
- **ESD Vibronic.** ORCA writes a vibronic spectrum to `BASENAME.spectrum`
  beside the output rather than printing the curve, so this view plots that
  file as it stands, with the line shape and width ORCA itself used, and saves
  it as PNG or CSV.

**Optical rotation is not here**, and the reason is worth stating: ORCA 7 does
not compute it. Its manual has no optical-rotation keyword or section, in the
electrical properties chapter or anywhere else, and the ESD module prints no
such tensor. What ORCA does print for chirality is CD and MCD transition
strengths. So rather than a view that would show an empty table, this release
says so.

Every view says which output section it needed and which job produces it, and a
number ORCA did not print is shown as not reported rather than guessed.

## New in 1.6.1: geometrical, electrostatic and surface descriptors

The Descriptors page now carries all seven of the usual descriptor families, in
six selectable groups. The three new ones:

- **Geometrical**, from the 3D shape: PMI1, PMI2, PMI3 and their ratios NPR1 and
  NPR2, radius of gyration, asphericity, eccentricity, spherocity index,
  inertial shape factor, PBF (plane of best fit), and RDKit's 3D autocorrelation
  vector (80 values, numbered because RDKit publishes no name for each).
- **Electrostatic**: the Gasteiger partial charge, with its minimum, maximum,
  mean and mean absolute value, and the PEOE_VSA family, which is the molecular
  surface area in bins of that charge.
- **Surface area (VSA)**: the SlogP_VSA and SMR_VSA families, which are the same
  surface area binned by each atom's contribution to logP and to molar
  refractivity, plus Labute's approximate surface area.

Two things are said on the page rather than left to be assumed:

- **Which conformation the geometrical numbers describe.** A real 3D geometry is
  measured as it stands. A flat drawing (every z is 0) has no shape to measure,
  so a conformation is generated with ETKDG at a fixed seed, hydrogens added,
  and the page says so in a line of its own. The same flat geometry always gives
  the same numbers.
- **What the surface group actually contains.** RDKit has no Stanton-Smith CPSA
  set, so the group is not called that; it holds RDKit's VSA families and
  Labute's approximate area, and the page says so in one line.

The QSPR export carries the new columns in the same single row, in group order,
and a molecule with no 3D coordinates still exports its 2D and charge
descriptors. Nothing else in the program changed.

## New in 1.6.0: molecular descriptors, and a QSPR row to export

A new **Descriptors** page (the **Descriptors** menu, Ctrl+D, or the
**Descriptors…** button above the atom table) turns the loaded molecule into
numbers, in three groups you can filter and a table you can sort and search:

- **Constitutional:** formula, average and exact molecular weight, atom counts
  for C H N O S P F Cl Br I, heavy atoms, heteroatoms, bonds by type, rings with
  the aromatic and aliphatic split, Lipinski H-bond donors and acceptors,
  rotatable bonds, TPSA, Crippen logP and molar refractivity, fraction Csp3, and
  defined and undefined stereocentres.
- **Topological:** Wiener index, Zagreb M1 and M2, Balaban J, Bertz complexity,
  Hall-Kier alpha, Kappa 1 to 3, connectivity chi 0 to 4 in plain and valence
  form, the Kier shape indices, and the E-state index.
- **Quantum**, from the output of the run in this window: total energy in Eh and
  kcal/mol, E(HOMO), E(LUMO), the HOMO-LUMO gap, and the ionisation potential,
  electron affinity, absolute hardness, softness, electronegativity and Parr
  electrophilicity index derived from those, plus the dipole moment when ORCA
  printed one. They are Koopmans-style numbers taken from the printed orbital
  energies, and the table says so.

**Export QSPR row as CSV…** writes one row: the descriptor names as the header,
the values underneath, the quantum columns last, and a blank field wherever a
quantum number does not exist because no job has run. The page says which job
fills them rather than showing a zero.

RDKit now does the chemistry inside the exe, so nothing else has to be
installed. Two things are said plainly rather than guessed:

- A geometry with no bonds in it (an .xyz, pasted coordinates) has its bonds
  perceived from the coordinates at the charge in the job form. A .mol, .sdf or
  PubChem structure states its own bonds, and those are used unchanged.
- When the bonds cannot be worked out, the page says so and shows no
  descriptors. A descriptor computed on a wrong bond graph is a wrong number
  that looks right.

The download grows with RDKit; that is the price of having it inside one file.

## New in 1.5.14: an NMR job starts now

ORCA 7 refused every NMR Shielding job this program wrote, with

```
Error in [EPRNMR] block: nuclear properties are requested but no coordinates
have been read! Please put the coordinates input before the [EPRNMR] block
```

The `%eprnmr` block selects nuclei by element ("all H"), so ORCA has nothing to
match until it has read the atoms, and it stopped with exit code 55 before the
calculation began. The block is now written **after** the coordinate block, in
the order the ORCA 7 NMR tutorial shows:

```
! PBE def2-SVP NMR D4

* xyz 0 1
...
*

%eprnmr
  Nuclei = all H { shift }
  Nuclei = all C { shift }
end
```

The input pane shows that order, and the file written is that same text.

No other block moved. `%eprnmr` is the only block ORCA reads after the
coordinates: the ORCA 7 EPR tutorial says so in as many words, and OPI's block
model marks `eprnmr`, and no other block, as after-coordinate. `%geom`,
`%scan`, `%irc`, `%tddft`, `%qmmm` and `%esd` stay before the coordinates,
which is where the manual's own examples put them.

Nothing else in the program changed.

## New in 1.5.13: Raman activity is a plot, not only a column

The spectrum window's **Y axis** list has a fourth choice: **Raman activity
(A\*\*4/amu)**, ORCA's own number from the RAMAN SPECTRUM table. It is drawn
with the same line shape, the same editable width and the same broadened curve
or sticks choice as the IR traces, and the x range is the same editable range.
Save PNG and Save CSV work on it exactly as they do on the others, and the CSV
column names the quantity and its units.

Raman activity is a scattering activity, not an absorption, so the factor box
and the Beer-Lambert numbers are not offered with it, and the caption says so
rather than implying it is comparable with the km/mol intensities.

A run with no RAMAN SPECTRUM table shows the choice greyed out, with a line
under the controls naming the table it is missing and the job that prints one,
so it cannot be picked and no empty axis is ever drawn. A run that has only a
Raman table now opens on the Raman axis with the same window, one behaviour
rather than two.

Nothing else in the program changed.

## New in 1.5.12: his name on the About button

The button in the About menu is labelled **By Elshafie A.M Gad** instead of the
site's address. It still opens his site, at the same address as before. Nothing
else in the About box and nothing else in the program changed.

## New in 1.5.11: a saved heading can no longer stop the window building an input

1.5.10 made group headings unselectable, and it left one hole: an older version
could save a heading as the remembered method or basis, and restoring it put the
heading straight back in the box. Opening a geometry then produced no input at
all, with the pane saying the method was a heading. Nothing bad was written, but
nothing could be run either, for a value nobody chose.

The remembered method and basis are now checked before they are used. Only a real
keyword is restored; a heading, or an empty value, falls back to the default
(B3LYP and def2-SVP) quietly, with nothing said in the window. A keyword that is
simply not in the list is still kept exactly as you typed it, because that is a
real method you chose. Both boxes are also checked after they are filled, so a
heading cannot survive in them whatever route put it there.

Nothing else changed.

## New in 1.5.10: group headings can never reach the input, and no non-ASCII text either

A heading in the Method or Basis list could be selected, and the app then wrote
it into the `!` line. His run died on it: `! — GGA — — Pople — D4`, and ORCA
refused the file with "non-ASCII character(s) found in words on line 1", exit
code 50, before anything started.

- **Headings are not items you can land on.** They are drawn in the lists but
  they are disabled and unselectable, and both boxes now refuse to keep one: if
  a heading arrives by the wheel, by the keyboard or from a program, the box puts
  back the method or basis you last had, rather than jumping to the top of the
  list.
- **An empty or heading value stops the run.** The window says which of the two
  is wrong in one line, in the pane where the input is shown, and Run stays
  disabled.
- **No non-ASCII character can reach the input file.** The check runs on the
  finished text, so it covers the simple line, the `%` blocks and the
  coordinates, and it names the line and the character (for example `'—'`
  U+2014) instead of writing a file ORCA will reject. The one place the window
  writes text of its own, the comment line, is made ASCII first, so a file name
  with an accent in it cannot block a run: the name is still shown in full in the
  window.
- **A rejected input is reported as a rejected input.** When ORCA refuses the
  file, the summary and the banner now say that the input was rejected and which
  line ORCA named, instead of "did not terminate normally" with an exit code for
  a run that never began. ORCA's own words are used.

Nothing else changed.

## New in 1.5.9: File > New

**File > New** (Ctrl+N) empties the window and puts it back to the state it opens
in: no geometry in the table, the job form back to its defaults, the ORCA input
pane and the output pane cleared, the summary back to "No job has run yet", and
the Avogadro picture gone.

It also forgets everything a later run could have picked up: the opened `.inp`
and its mapping, the remembered "run it unchanged" state, the last run's output,
and the file name in the title bar. After New there is nothing left to inherit.

- If there is a geometry in the table or a run in the window, it asks once before
  discarding anything, and says what will be lost. An empty window is emptied
  without a question.
- If a job is running it refuses, in one line, and tells you to stop it with
  Shift+F5 first. It never kills a running job.

Nothing else changed.

## New in 1.5.8: an Insert menu, and Open is just Open

**Open** is what the button and File menu now say, instead of "Open geometry".

**Insert** sits between Settings and Help and holds three things:

- **Molecule...** fetches a 3D structure by chemical name from PubChem, in the
  window itself, with no Avogadro needed. Common names, systematic names and
  synonyms all work; the window names PubChem and the CID of what it loaded, so
  the provenance is on screen. The four ways it can fail each say what happened:
  PubChem does not know the name, PubChem knows it but holds only a 2D record,
  PubChem is busy, and PubChem could not be reached. A 2D record, if one ever
  arrives, is caught by the same flat-drawing warning as any other drawing, and
  an entry with several records asks which one.
- **SMILES...** turns a string into a 3D molecule using Avogadro, which already
  has Open Babel inside it. It is enabled only while Avogadro is connected, and
  its tooltip says plainly that it needs Avogadro and why. After every load the window prints the string you typed beside what
  came back, formula and atom count, because a string that is nearly right can
  read as something else entirely: "C(((" comes back as CH4, and that line is
  what makes it visible. If Avogadro's reader refuses a string, its own words
  are passed through rather than summarised.

Nothing else in the menu. Peptide, DNA/RNA and Polymer are not there: they need
residue templates this program does not ship, and the honest route for them
today is Avogadro's own Insert menu and then Take back.

Nothing else changed.

## New in 1.5.7: open an ORCA input file

**File > Open ORCA input...** reads an existing `.inp`. The form fills where the
mapping is clear, the coordinate block goes into the geometry table, and the
window tells you exactly what it took and what it did not. A window shows your
file as it is on disk, with those two lists above it, so you can read what was
read.

**Until you change anything in the form, Run writes your file out byte for byte.**
No line of it is rewritten, so a `%pal`, `%scf` or `%rel` block, a compound job
line like `! Opt Freq`, an unusual method, or a coordinate source this window
does not read all survive because nothing is regenerated. The input pane shows
your own text and says so, so you always know which of the two is about to run.

**The moment you edit anything, the input is regenerated**, and the window lists
what will not survive before you press Run:

- `%blocks` of every kind, which the window does not write itself;
- a job on the simple line that is not one of the job types the form offers;
- coordinate sources such as `* xyzfile`, `* ctfile`, `* int` or `* gzmt`, which
  the window does not read, so the geometry table keeps whatever it had;
- and any keyword the form does not model is not lost: it goes into the extra
  keywords box word for word, and is written back to the simple line as it was.

**Go back to the file as it is** puts the form back to what the file said, so Run
uses your file unchanged again. Loading a different geometry forgets the opened
input, because it no longer describes the job.

Nothing else changed.

## New in 1.5.6: open .mol and .sdf as well as .xyz

**Open geometry...** now reads MDL molfiles (`.mol`) and SD files (`.sdf`, `.sd`)
alongside `.xyz`. Both molfile dialects are read, V2000 with its fixed columns
and V3000 with `M  V30` lines, and a molfile's own numbers are checked rather
than trusted: if the counts line disagrees with the atom or bond block, the
window says which line and stops instead of loading a molecule that is not
there.

- **Charge**: read from whichever place the file states it (the atom-block
  charge code, `M  CHG` lines, or `CHG=` on V3000 atoms), summed, and put in the
  Charge box. The log says the charge came from the file. When the file states
  no charge, the box is left exactly as it was and the log says that instead.
- **Multiplicity**: a molfile cannot hold one, so it is not guessed. The box is
  left alone and the log says to check it against the charge.
- **Several molecules in one SD file**: you are asked which one, with a list of
  titles and sizes, so nothing is chosen silently. Cancelling loads nothing.
- **A flat drawing** (every z is 0, which is what most 2D drawing programs
  export) loads, and the window says plainly that it is a drawing rather than a
  geometry and that a geometry optimization is needed first. No z value is
  invented.
- **Bond orders** are read and checked (1 to 4, where 4 is aromatic) so a broken
  bond block is reported, but they are not carried into the ORCA input: ORCA's
  coordinate block is symbols and coordinates, and ORCA works out connectivity
  itself. If you ever want the file's connectivity to reach ORCA, its own
  `* ctfile` input does that.

Nothing else changed.

## New in 1.5.5: the IR y axis, a wavenumber axis that starts at zero, and no fake that turns

**The IR spectrum can now show three quantities**, picked from a **Y axis** box,
and whichever you pick is named on the plot and on the CSV:

- *Intensity (km/mol)*: the `Int` column of ORCA's IR SPECTRUM table, exactly as
  ORCA printed it, broadened with the line shape and width you chose. Nothing is
  converted.
- *Molar absorption (L mol\*\*-1 cm\*\*-1)*: ORCA's own `eps` column, one value per
  mode, drawn with a unit-height line shape of the width you chose, so an
  isolated band peaks at the printed eps. This is the quantity you compare with
  a measured spectrum. Nothing in this path is a computed band profile: the
  height is ORCA's number for that mode and the shape is the line shape you
  choose, not a band contour the program worked out. The app applies no
  conversion of its own: the **eps factor** box multiplies eps before drawing,
  and 1 means ORCA's numbers unconverted. Use it if your own convention differs,
  and the factor used is printed on the plot.
- *Transmittance (%)*: computed from that absorption curve by Beer-Lambert,
  T = 100 x 10^(-eps x c x l). The two numbers it needs are boxes that appear
  when you pick it: **c (mol/L)**, starting at 1, and **l (cm)**, starting at 10.
  Nothing is assumed behind your back, and the caption repeats the values used.

The caption under the plot says which column was read, what was done to it and
with what width, and that ORCA calculated the intensities rather than measuring
them. In transmittance mode the Draw control is disabled, because a transmission
curve is not a sum of peak heights, and its tooltip says so.

**The wavenumber axis starts at 0.** It used to pad around the data, which on a
run with an imaginary mode left the axis running to a negative wavenumber where
there is nothing to show. Now the axis covers the real modes and the two ends
are editable boxes (**x from**, **to**), like the other fields. An imaginary mode
is named in the note under the plot with its value instead of being drawn on an
axis where it has no meaning.

**The HOMO and LUMO panels never pretend to turn.** If you pick *Avogadro* as the
renderer, the picture is a still image from Avogadro's own window, and the panel
now says so in plain words: the heading reads "still picture from Avogadro
(cannot be turned here)", each panel carries the same line under it, clicking
the picture explains it, and **Reset view** is disabled because it does nothing
there. The renderer is also no longer remembered between windows: every new
window opens on *This window*, where dragging really does turn the orbitals.

## New in 1.5.4: turn the orbitals with the mouse

The HOMO and LUMO panels are interactive now. Drag inside a panel with the left
button to turn the orbitals, shift-drag or middle-drag to roll about the view
axis, and use the wheel to zoom. Both panels share one camera, so the HOMO and
the LUMO always keep the same orientation, and **Reset view** puts them back.
**Save PNG** writes the panels at the angle on screen, re-rendered at double
size, with the orbital numbers, the energies and the isovalue as before. The
isovalue box still works and redraws both surfaces as you change it.

**The app draws the orbitals itself in the default mode.** A new **Draw with**
selector offers *This window* (the default) and *Avogadro*:

- *This window* reads the cube orca_plot wrote and draws the isosurface in the
  app: surface nets on the grid, shaded triangles, CPU only. Nothing in this
  path uses OpenGL, so it cannot fail the way Avogadro's graphics just did on
  your machine.
- *Avogadro* is the route that worked in 1.5.3, unchanged: Avogadro opens the
  cube and sends a picture back. It is there when you want its look or its own
  window.

Either way the molecule is drawn over the surface as a ball-and-stick skeleton,
so you can see which atoms the lobes sit on, and the line under the panels says
which of the two drew what you are looking at.

**The download grows.** This version needs numpy for the surface calculation, so
the one-file exe goes from about 46 MB to about 63 MB. That is the price of a
renderer that is self-contained and cannot be broken by a graphics driver.

## New in 1.5.3: finding orca_plot, and a message that helps

In 1.5.2 the orbital button looked for `orca_plot` only in the folder named in
Settings > Programs. With that setting empty, the window said "orca_plot was not
found beside orca: looked for no ORCA path is set", which is not a sentence and
did not say what to do.

- **It now looks where your runs actually get ORCA from.** First beside the
  `orca.exe` set in Settings > Programs when one is set, then beside the ORCA
  this app found by itself, then in the usual install folders (including
  `C:\ORCA_7.0`). The window says which path it used.
- **The message names every place it looked**, in the order it looked, and the
  one setting that would fix it, in plain words.
- **When `orca_plot` really is absent it offers the other route in the same
  message**: press **Write a plot job...** instead, which has ORCA write both
  cubes itself during a single-point run and needs no `orca_plot` at all.

Nothing else changed.

## New in 1.5.2: the window opens at a size that fits the screen

The window used to open at a fixed 1400x900, which on a small or scaled display
ran off the edge. It now opens at about 50% of the area of the screen it
launches on, centred there, and never smaller than a size the panes fit in.

The size and place you leave it at are remembered, so the next launch opens
where you had it, clamped back onto whatever screen it lands on: a window left
on a large monitor opens fitting a smaller one, and a window left half off the
edge comes back fully on screen. A maximised window is remembered at its normal
size, because the window does not open maximised.

This version changes nothing else.

## New in 1.5.1: HOMO and LUMO pictures, and what 1.5.0 got wrong

The MO Energy view has a **Draw HOMO and LUMO** button, as it did in 1.5.0. How
it gets the cubes is what changed.

**What was wrong in 1.5.0.** The button drove `orca_plot` through its interactive
menu (`orca_plot file.gbw -i`) and typed the answers into the program's prompts.
The ORCA 7.0 manual documents that menu as interactive only and says nothing
about feeding it scripted answers; it is my mistake that 1.5.0 shipped on an
undocumented form, and on your machine it did not produce a cube. This version
does not use the menu.

**What it does now.** The orbital is still not in the output text: ORCA keeps the
wavefunction in the `.gbw` file beside the input. Two documented routes, both
here:

1. **Draw both** runs `orca_plot <gbw> <inputfile>`, the batch form from manual
   section 9.2.7.7 ("Running orca_plot via input file"). The input file is
   written from the manual's own example: plot type 1, format 7 for a Gaussian
   cube, the orbital number and operator, the cube name, the grid, and a box
   that is the atoms plus the manual's 7 bohr. Avogadro then opens each cube and
   draws its isosurface at the isovalue in the window (0.03 to start).
2. **Write a plot job...** writes `<run>_plots.inp`: a single point on the run's
   final geometry with a `%plots` block (`Format Gaussian_Cube` and one `MO(...)`
   line per orbital, manual section 9.1.2), so ORCA writes both cubes itself
   during that run. The keyword line and the charge come from the input file
   ORCA echoes at the top of the output, with job-type keywords removed, so it
   is one SCF at your own method and basis rather than the whole job. Run it,
   open that run, and press Draw both there.

Each panel is labelled with the orbital number and its energy, Save PNG writes
both panels with their labels and the isovalue on one sheet, and the window says
when a piece is missing: no `.gbw` beside the output (with the path it looked
for), no `orca_plot` beside `orca.exe` (with the paths tried), Avogadro not
running, an Avogadro older than 2.1 with no `renderCube`, or `orca_plot`
finishing without a cube.

**Every press now writes `<run>-orbitals.log`** beside the output: the exact
command line, the working directory, the whole `orca_plot` input file, the exit
code, everything `orca_plot` printed, whether the cube appeared and its size,
and each Avogadro call. If a step fails, the window names that file; sending it
is enough to see what happened.

## New in 1.4.0: Drawing the spectra

The IR / Raman Modes view and the NMR view each carry a **Draw spectrum**
button, which plots what the loaded output already holds.

- **IR**: intensity in km/mol, read from the IR SPECTRUM table ORCA printed, on
  a wavenumber axis that runs high to low. A run that has Raman activity but no
  IR intensities is plotted as Raman activity, and the axis and caption say so.
  Imaginary modes are drawn at their negative wavenumber and marked, never
  dropped.
- **NMR**: peaks on a ppm axis, one element at a time, so 1H and 13C never share
  an axis.

**The shift is the app's subtraction, not a number ORCA prints.** ORCA reports
absolute shieldings; the window forms the shift as reference minus shielding.
The reference sits in an editable box per element, and the value actually used
is printed on the axis and in the caption, so the axis can always be traced back
to the reference behind it.

The defaults are published TMS shieldings at **B3LYP/6-311+G(2d,p) GIAO**, taken
from the Imperial College ChemWiki NMR reference data set
(<https://chemwiki.ch.ic.ac.uk/images/c/c3/Nmr.data>): H 31.8821, C 182.4656 and
Si 327.3890 ppm. That set gives H values from 31.7337 to 31.9656 across its
B3LYP entries, which is why the box is editable rather than fixed. An element
with no published value there starts with an empty box, and the window refuses
to plot that element until a reference is typed in.

**A shift is only comparable to a paper when the reference was computed at the
same method and basis.** The way there: run TMS with the settings your job used,
read its shielding out of the CHEMICAL SHIELDING SUMMARY, and type it into the
box. One line under the controls in the window says exactly that.

Both plots give you Gaussian or Lorentzian broadening with an editable FWHM,
sticks or a broadened curve, **Save PNG**, **Save CSV** of the plotted points,
and a caption on the figure that states what was plotted, the broadening used
and the reference.

## New in 1.3.0: Output analysis

**Job → Output analysis** holds five entries:

| Entry | What it shows |
| --- | --- |
| MO Energy | every orbital ORCA printed: index, occupation, energy in Eh and eV, and which one is HOMO and which is LUMO |
| IR / Raman Modes | each mode with its wavenumber, and Raman activity and depolarization when the output has a RAMAN SPECTRUM table |
| Thermodynamic | the thermochemistry block as labelled rows, in the order ORCA prints them |
| TD DFT | the excited states with wavenumbers, wavelengths and oscillator strengths |
| 1H / 13C NMR / J | the shieldings per nucleus with isotropic and anisotropic values, and the spin-spin coupling constants per nucleus pair |

Two parsers are new in this release:

- **Orbital table.** HOMO and LUMO are marked by the rule the view states under
  the table: HOMO is the highest orbital printed with an occupation above zero,
  LUMO the lowest with an occupation of zero. ORCA prints no gap line of its
  own, and nothing here invents one.
- **Spin-spin coupling constants.** One row per nucleus pair: the isotropic J,
  the three principal values of the total J tensor, and the distance between the
  two nuclei. This was checked against a published ORCA output for formaldehyde,
  where the C0-H2 coupling comes out at 233.477 Hz and H2-H3 at 33.519 Hz.

With no run loaded the five entries are disabled and the submenu says why. When
the loaded run has no such section, the view says exactly that and names the job
type that would produce it, rather than showing an empty table.

## The job types that write input, and the one that cannot

**Fifteen types are proved against the manual and exercised in the test suite**
against a stand-in ORCA that prints what the manual documents:

Single Point · Optimization · Frequency · Opt + Freq · OptTS + Freq · IRC ·
Freq + IRC · OptTS + IRC · OptTS + Freq + IRC · Relaxed Scan · ScanTS ·
ScanTS + Freq · NMR Shielding · TDDFT Absorption · TDDFT Fluorescence / S1 Opt

**Ten types have input taken from the manual, but no real ORCA run of any of
them has ever happened.** Treat these as unproven until your own run of each one
works:

- **NumFreq + Raman**: `!NumFreq Raman`.
- **Unrelaxed Scan**: `!Scan` with the `%geom Scan` block. The run type is in
  the manual's keyword table, but the manual shows no worked unrelaxed example,
  and the window says so under the job type.
- **ESD: S0 Opt + Hess**: `!Opt Freq`, the ground state's analytic Hessian.
- **ESD: S1 Opt + Hess, T1 Opt + Hess**: `!Opt NumFreq`, the excited state's
  numerical Hessian, with `IRoot` or `IRootMult TRIPLET` in `%tddft`.
- **ESD Absorption, Fluorescence, Phosphorescence**: `ESD(ABS)`, `ESD(FLUOR)`,
  `ESD(PHOSP)`, with the Hessian files named in `%esd`.
- **ESD Intersystem Crossing**: `ESD(ISC)` with two Hessian files, the energy
  gap (`DELE`) and the spin-orbit coupling matrix element.
- **Multiscale QM/XTB (ONIOM2)**: `!QM/XTB` (or the run type of the low level
  you picked) with a `%qmmm` block whose `QMAtoms` is the layer you ticked in
  the table. 6.2.2.1 and Table 6.8 are the source for the levels, 6.2.3 for the
  block and the two charge pairs.

**The ESD spectroscopy jobs need Hessian files first.** Absorption and
fluorescence want the ground-state Hessian and the S1 Hessian; phosphorescence
wants the ground-state and the T1 Hessian; ISC wants the Hessians of the two
states it connects. Each picker in the form names the job type that produces
that file: ESD: S0 Opt + Hess, ESD: S1 Opt + Hess, ESD: T1 Opt + Hess. Run those
first, then point the picker at the `.hess` file.

**The ESD results panel has only ever been shown the manual's own printed
example**, not a real ESD run. If the rate line is not in your output, the panel
says "not reported" rather than guessing.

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

## What is still not done

- IRC and scan results show the first and the last geometry that was printed,
  not a parsed reaction path or scan coordinate.
- The TMS reference defaults are literature values at B3LYP/6-311+G(2d,p) GIAO,
  not numbers computed from your run. Until you replace one with TMS at your own
  method and basis, the shift axis is that literature level's, not yours.
- The plotted curve is the app's own Gaussian or Lorentzian broadening of the
  sticks, not a spectrum ORCA simulated.
- The HOMO/LUMO pictures have still never been drawn from a real `.gbw` on a
  real ORCA and Avogadro pair. Both ends are documented (the manual's input-file
  form for `orca_plot`, the Avogadro 2.1 `renderCube` command) and the chain is
  tested against a stand-in `orca_plot`, but whether your ORCA 7 takes that
  input file exactly as the manual prints it is the one thing still unproven.
  The log written on each press will show it in one line.
- Nothing here has been run against a real ORCA 7 except the single-point path
  that earlier releases were built around.

## If something looks wrong

Run it from a terminal with `ORCAWorkbench.exe --selftest`. It builds the
window, loads a water geometry, and prints what came up: the window, the atom
count, the input pane, the summary and 3D pane state, the font weight, and every
place the ORCA and Avogadro searches looked.
