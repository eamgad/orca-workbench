# ORCA Workbench

A small desktop window for running a single-point ORCA job on a molecule you
already have as an .xyz file, with Avogadro 2 as the 3D view.

It opens a geometry, writes the ORCA input, runs the executable you point it at,
streams ORCA's output into the window, and reads the important numbers back out
of that output. The geometry can go to Avogadro and come back, so what you see
in 3D is what ORCA is given.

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

## Using the window

1. **Open .xyz…** or **Paste…** a geometry. The atoms and their coordinates
   appear in the table. A pasted block can be bare `Element x y z` lines or a
   whole .xyz file; a count line is checked against the atoms actually read, and
   a line that is not an atom is reported rather than skipped.
2. Fill in the form: method and basis (both free text with common entries
   offered), charge, multiplicity, and any extra keywords for the `!` line. The
   **ORCA input** pane shows the file exactly as it will be written.
3. **Run** (F5) writes `<name>_sp.inp` in the run folder, starts ORCA, and
   streams its output into the ORCA output pane. **Stop** (Shift+F5) ends the
   job: ORCA is asked to stop, and killed three seconds later if it has not gone.
4. When the job ends, the Summary panel fills in.

### The 3D view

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

## What the summary shows, and where it comes from

| Row | Source in the output |
| --- | --- |
| Status | `****ORCA TERMINATED NORMALLY****`, or the `error termination` line |
| Final energy (Eh) | the last `FINAL SINGLE POINT ENERGY` line |
| Final energy (kcal/mol) | that same number × 627.5094740631 — no reference energy is subtracted |
| SCF | `SCF CONVERGED AFTER N CYCLES` |
| HOMO-LUMO gap | printed LUMO energy minus printed HOMO energy from the `ORBITAL ENERGIES` table |
| Wall time | the `TOTAL RUN TIME:` line |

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

## Tests

```
python -m unittest discover -s tests -t .
```

78 tests, about 30 seconds. They cover:

- one test per parser function, plus the cases where a value is absent, printed
  twice, or printed per spin;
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
  avogadro_pane.py   the 3D pane: buttons, status, the picture
  avogadro_bridge.py starting Avogadro, sending, reading back, rendering
  avogadro_rpc.py    the JSON-RPC client over the local socket
  dialogs.py         paste-geometry and programs dialogs
  geometry.py        reading .xyz and pasted coordinates
  orca_input.py      building the single-point input
  parser.py          small functions that read the output
  runner.py          QProcess child, streaming, stop
  settings.py        remembered settings and both executable searches
tests/
  stub_orca.py           the stand-in ORCA executable
  fake_avogadro.py       the stand-in Avogadro peer
  run_avogadro_headless.sh  run a real Avogadro with no display
  test_parser.py         parser, geometry and input tests
  test_gui_headless.py   end-to-end window tests
  test_avogadro_rpc.py   the socket protocol
  test_avogadro_pane.py  the 3D pane against the fake peer
  test_avogadro_real.py  the 3D pane against a real Avogadro (opt-in)
  make_screenshots.py    renders the screenshots
  data/water.xyz
```

## Known limits

- One job at a time. Nothing is queued.
- Stop ends the ORCA process; on a parallel run, ORCA's helper processes may
  take a moment to disappear from the process list.
- The Avogadro socket transport for Windows named pipes is written and unit
  tested for its logic, but has not been run on Windows: everything here was
  exercised on Linux against Avogadro 2.1.0.
- The 3D pane is a picture of Avogadro's view, not a live embedded viewport.
  Avogadro's own window is where you rotate and edit.
- The window has not been packaged with PyInstaller yet.
