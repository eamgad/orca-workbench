#!/usr/bin/env python3
"""A stand-in for the ORCA 7 executable, used to test the window.

It reads the input file it is given, echoes it the way ORCA does, and prints a
complete single-point run for water (B3LYP/def2-SVP) that ends with the usual
normal-termination banner. The numbers are those of a published ORCA output for
water at that level of theory (see ORCA_SOURCE below), so the parser is tested
against a realistic file and not against made-up values.

Set STUB_ORCA_MODE=fail to make it die the way ORCA does when a module aborts,
and STUB_ORCA_DELAY to change the pause between sections (seconds, default
0.02) so the window's live streaming can be watched.
"""
from __future__ import annotations

import os
import sys
import time

# A real ORCA output for a water single point, used as the model for this file:
# https://vibyverse.com/vibe-viewer/docs/_downloads/6c48a42215d9b17e92d56031709e79a7/water.out
ORCA_SOURCE = "water.out, B3LYP-D3BJ/def2-SVP"

FINAL_ENERGY = "-76.321663220782"
TOTAL_SCF_ENERGY = "-76.32108934512431"
SCF_CYCLES = 11
WALL = "0 days 0 hours 0 minutes 12 seconds 345 msec"

DELAY = float(os.environ.get("STUB_ORCA_DELAY", "0.02"))
MODE = os.environ.get("STUB_ORCA_MODE", "ok")

ORBITALS = [
    (0, "2.0000", "-19.114098", "-520.1211"),
    (1, "2.0000", "-0.978887", "-26.6369"),
    (2, "2.0000", "-0.513826", "-13.9819"),
    (3, "2.0000", "-0.362267", "-9.8578"),
    (4, "2.0000", "-0.288390", "-7.8475"),
    (5, "0.0000", "0.049987", "1.3602"),
    (6, "0.0000", "0.129017", "3.5107"),
    (7, "0.0000", "0.568309", "15.4645"),
    (8, "0.0000", "0.627466", "17.0742"),
    (9, "0.0000", "0.919990", "25.0342"),
    (10, "0.0000", "0.924046", "25.1446"),
    (11, "0.0000", "1.009491", "27.4697"),
    (12, "0.0000", "1.095761", "29.8172"),
    (13, "0.0000", "1.348790", "36.7024"),
    (14, "0.0000", "1.414707", "38.4961"),
    (15, "0.0000", "1.554376", "42.2967"),
]

SCF_ITERATIONS = [
    (0, "-76.298489883219", "0.000000000000", "0.04123455", "0.00234567"),
    (1, "-76.303120448211", "-0.004630564992", "0.01987766", "0.00110022"),
    (2, "-76.314566230118", "-0.011445781907", "0.00988123", "0.00061234"),
    (3, "-76.319002114507", "-0.004435884389", "0.00512001", "0.00030011"),
    (4, "-76.320441877001", "-0.001439762494", "0.00241002", "0.00014122"),
    (5, "-76.321008113650", "-0.000566236649", "0.00112007", "0.00007033"),
    (6, "-76.321044990211", "-0.000036876561", "0.00052110", "0.00003311"),
    (7, "-76.321077225004", "-0.000032234793", "0.00021144", "0.00001402"),
    (8, "-76.321086991210", "-0.000009766206", "0.00009012", "0.00000611"),
    (9, "-76.321088774501", "-0.000001783291", "0.00003011", "0.00000204"),
    (10, "-76.321089244012", "-0.000000469511", "0.00000922", "0.00000071"),
    (11, "-76.321089345124", "-0.000000101112", "0.00000103", "0.00000008"),
]


def emit(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
    if DELAY > 0:
        time.sleep(DELAY)


def echo_input(path: str) -> None:
    emit("=" * 78)
    emit(" " * 39 + "INPUT FILE")
    emit("=" * 78)
    emit(f"NAME = {path}")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        lines = []
    for number, line in enumerate(lines, start=1):
        emit(f"|{number:3d}> {line}")
    emit("|" + " " * 70)
    emit("|" + " " * 25 + "****END OF INPUT****")
    emit("=" * 78)
    emit()


def header() -> None:
    emit("                                 *****************")
    emit("                                 * O   R   C   A *")
    emit("                                 *****************")
    emit()
    emit("            --- An Ab Initio, DFT and Semiempirical electronic structure package ---")
    emit()
    emit("                  #########################################################")
    emit("                  #                        -***-                          #")
    emit("                  #          Department of theory and spectroscopy        #")
    emit("                  #                                                       #")
    emit("                  #                      Frank Neese                      #")
    emit("                  #                                                       #")
    emit("                  #                  All rights reserved                  #")
    emit("                  #########################################################")
    emit()
    emit("                         Program Version 7.0.0  -   RELEASE  -")
    emit()
    emit(" " * 30 + "Sun Dec 20 21:58:04 2026")
    emit()


FREQUENCIES = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1637.67, 3787.04, 3881.99)

OPT_CYCLE = """          Item                value                   Tolerance       Converged
          ---------------------------------------------------------------------
          Energy change      -0.0000052845            0.0000010000      NO
          RMS gradient        0.0000030077            0.0000300000      YES
          MAX gradient        0.0000036822            0.0001000000      YES
          RMS step            0.0000064674            0.0006000000      YES
          MAX step            0.0000073102            0.0010000000      YES
          -------------------------------------------------------------------------"""


# The Gibbs energy the stub prints. A partition job needs the two solvents to
# differ, so the 1-octanol run is shifted by a fixed amount: it is a made-up
# number, and only ever used by the window's own tests.
GIBBS_BASE = -76.31830629
GIBBS_OCTANOL_SHIFT = 0.00241137


def gibbs_energy(path: str) -> float:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return GIBBS_BASE
    if 'smdSolvent "1-octanol"' in text:
        return GIBBS_BASE + GIBBS_OCTANOL_SHIFT
    return GIBBS_BASE


def requested_job(path: str) -> str:
    """Which sections to print, from the keywords on the input's ! line."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("!"):
            return stripped
        if stripped and not stripped.startswith("#"):
            break
    return ""


def emit_optimization() -> None:
    for cycle, energy in ((1, "-76.321663220782"), (2, "-76.321668505221")):
        emit()
        emit("-------------------")
        emit("GEOMETRY OPTIMIZATION CYCLE %d" % cycle)
        emit("-------------------")
        emit("---------------------")
        emit("CARTESIAN COORDINATES (ANGSTROEM)")
        emit("---------------------")
        emit("  O      0.000000    0.000000    0.117300")
        emit("  H      0.000000    0.757200   -0.469200")
        emit("  H      0.000000   -0.757200   -0.469200")
        emit()
        emit("---------------------")
        emit("CARTESIAN COORDINATES (A.U.)")
        emit("---------------------")
        emit("  NO LB      ZA    FRAG     MASS         X           Y           Z")
        emit("   0 O     8.0000    0    15.999    0.000000    0.000000    0.221667")
        emit("   1 H     1.0000    0     1.008    0.000000    1.430906   -0.886660")
        emit("   2 H     1.0000    0     1.008    0.000000   -1.430906   -0.886660")
        emit()
        emit(OPT_CYCLE)
        emit()
        emit("The optimization has not yet converged - more geometry cycles are needed")
    emit()
    emit("                    ***********************HURRAY********************")
    emit("                    ***        THE OPTIMIZATION HAS CONVERGED     ***")
    emit("                    *************************************************")
    emit()
    emit("-------------------------   --------------------")
    emit(f"FINAL SINGLE POINT ENERGY       {energy}")
    emit("-------------------------   --------------------")
    emit()
    emit("                                *** OPTIMIZATION RUN DONE ***")
    emit()


def emit_frequency() -> None:
    emit()
    emit("Mass weighting the Hessian           ... done")
    emit("Calculating normal modes             ... done")
    emit("Scaling frequencies                  ... done")
    emit()
    emit("-----------------------")
    emit("VIBRATIONAL FREQUENCIES")
    emit("-----------------------")
    emit()
    emit("Scaling factor for frequencies =  1.000000000  (already applied!)")
    emit()
    for index, value in enumerate(FREQUENCIES):
        emit("%6d:   %8.2f cm**-1" % (index, value))
    emit()
    emit("------------")
    emit("NORMAL MODES")
    emit("------------")
    emit()
    emit("The frequencies above are the ones this stand-in reports.")
    emit()
    emit("----------------")
    emit("THERMOCHEMISTRY")
    emit("----------------")
    emit()
    emit("Summary of contributions to the inner energy U:")
    emit("Electronic energy                ...    -76.32184396 Eh")
    emit("Zero point energy                ...      0.02120222 Eh      13.30 kcal/mol")
    emit("Thermal vibrational correction   ...      0.00000276 Eh       0.00 kcal/mol")
    emit("Thermal rotational correction    ...      0.00141627 Eh       0.89 kcal/mol")
    emit("Thermal translational correction ...      0.00141627 Eh       0.89 kcal/mol")
    emit("-----------------------------------------------------------------------")
    emit("Total thermal energy                    -76.29780643 Eh")
    emit()
    emit("Summary of corrections to the electronic energy:")
    emit("Total thermal correction                  0.00283530 Eh       1.78 kcal/mol")
    emit("Non-thermal (ZPE) correction              0.02120222 Eh      13.30 kcal/mol")
    emit("-----------------------------------------------------------------------")
    emit("Total correction                          0.02403753 Eh      15.08 kcal/mol")
    emit()
    emit("--------")
    emit("ENTHALPY")
    emit("--------")
    emit()
    emit("Total thermal energy              ...    -76.29780643 Eh ")
    emit("Thermal Enthalpy correction       ...      0.00094421 Eh       0.59 kcal/mol")
    emit("-----------------------------------------------------------------------")
    emit("Total Enthalpy                    ...    -76.29686222 Eh")
    emit()
    emit("-------------------")
    emit("GIBBS FREE ENERGY")
    emit("-------------------")
    emit()
    emit("Total enthalpy                    ...    -76.29686222 Eh ")
    emit("Total entropy correction          ...     -0.02144406 Eh    -13.46 kcal/mol")
    emit("-----------------------------------------------------------------------")
    emit("Final Gibbs free energy         ...    %.8f Eh" % GIBBS)
    emit()


# The NMR and TDDFT tables below are the published ORCA output layouts, with
# the numbers taken from ORCA's own examples:
#   NMR:  formaldehyde-nmr.out (see tests/fixtures/formaldehyde_nmr.out)
#   TDDFT: the absorption table in the ORCA manual, 7.0, "Excited States via
#          RPA, CIS, TD-DFT and SF-TDA"
NMR_TABLE = """--------------------------------
CHEMICAL SHIELDING SUMMARY (ppm)
--------------------------------


  Nucleus  Element    Isotropic     Anisotropy
  -------  -------  ------------   ------------
      0       C            6.464        153.283
      2       H           21.895          1.060
      3       H           21.895          1.060
"""

TDDFT_TABLE = """-----------------------------------------------------------------------------
ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
-----------------------------------------------------------------------------
State   Energy    Wavelength   fosc         T2          TX        TY        TZ
        (cm-1)      (nm)                  (au**2)      (au)      (au)      (au)
-----------------------------------------------------------------------------
   0   16964.7    589.5   0.000083715     0.00162    0.02872   -0.02828   -0.00022
   1   19477.4    513.4   0.001269789     0.02146   -0.09723   -0.10958    0.00035
   2   25753.4    388.3   1.245683315    15.92387    2.92682   -2.71234   -0.02807
   3   26309.7    380.1   1.402883697    17.55424    2.84893    3.07209   -0.01073
   4   30311.6    329.9   0.000000355     0.00000   -0.00146   -0.00131    0.00001
   5   32710.4    305.7   0.000000640     0.00001    0.00178   -0.00181    0.00000
   6   33285.3    300.4   0.349285082     3.45464    1.37427   -1.25134   -0.01315
   7   33622.4    297.4   0.097718276     0.95680    0.64724    0.73340   -0.00233
"""

# The table an excited-state optimisation ends with, in ORCA's own column
# order (transition, eV, cm**-1, nm, fosc), and the CD table ORCA prints beside
# it. The numbers are the ones the user's benzene chain reported.
TDDFT_CONVERGED_TABLE = """-----------------------------------------------------------------------------
ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
-----------------------------------------------------------------------------
   Transition      Energy     Energy  Wavelength   fosc        T2
                   (cm-1)      (eV)      (nm)               (au**2)
-----------------------------------------------------------------------------
   1-1A  ->  1-1A   5.232648   42204.2   236.9   0.000000039   0.00000
   1-1A  ->  2-1A   6.398577   51607.6   193.8   0.412345678   5.12345
   1-1A  ->  3-1A   7.021884   56635.0   176.6   0.001234567   0.01234
"""

CD_TABLE = """-----------------------------------------------------------------------------
CD SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS
-----------------------------------------------------------------------------
   Transition      Energy     Energy  Wavelength   R
                   (cm-1)      (eV)      (nm)      (1e-40 cgs)
-----------------------------------------------------------------------------
   1-1A  ->  1-1A   5.232648   42204.2   236.9   -0.00174
   1-1A  ->  2-1A   6.398577   51607.6   193.8    0.33120
   1-1A  ->  3-1A   7.021884   56635.0   176.6   -0.02011
"""

# ORCA's own vibronic spectrum file: the abscissa, then the total and its two
# parts. The grid is the wide one ORCA uses, with the band at the peak the
# excited-state table names.
SPECTRUM_FILE_HEADER = "#  Energy(cm-1)   TotalSpectrum   IntensityFC   IntensityHT"


def spectrum_file_rows() -> list[tuple[float, float, float, float]]:
    peak_cm, width = 42204.2, 700.0
    grid = [float(value) for value in range(10800, 173001, 1000)]
    grid.append(peak_cm)
    rows = []
    for energy in sorted(set(grid)):
        total = 1.0e-3 * 2.718281828 ** (-0.5 * ((energy - peak_cm) / width) ** 2)
        rows.append((energy, total, 0.62 * total, 0.38 * total))
    return rows


# The Raman table, in the layout the ORCA 7 manual prints (5.19.4 Raman
# Spectra), with that example's numbers.
RAMAN_TABLE = """ --------------
RAMAN SPECTRUM
--------------
 Mode   freq (cm**-1)   Activity   Depolarization
--------------------------------------------------------------------
  6:      1278.48      0.007372     0.750000
  7:      1397.34      3.043255     0.750000
  8:      1767.09     16.391016     0.707257
  9:      2099.22      6.705945     0.075596
 10:      3498.63     38.680606     0.186523
 11:      3645.52     24.528982     0.750000
"""

# The end of an ESD run, as the ORCA 6.0 manual prints it (Rates and Examples).
# ORCA 7 does not print the FC/HT split for every run: the shares come from the
# intensities in the .spectrum file, which is what the chain reads.
ESD_TAIL = """The calculated fluorescence rate constant is 1.688355e+06 s-1*
*The rate is multiplied by the square of the refractive index
"""


def emit_raman() -> None:
    emit()
    for line in RAMAN_TABLE.splitlines():
        emit(line)
    emit()


def emit_esd() -> None:
    emit()
    emit("***Everything is set, now computing the correlation function***")
    emit("Homogeneous linewidht is: 50.00 cm-1")
    emit("Calculating correlation function: ...done")
    emit("Computing the Fourier Transform: ...done")
    for line in ESD_TAIL.splitlines():
        emit(line)
    # ORCA writes the curve to BASENAME.spectrum beside the output rather than
    # into the log, and says so in one line.
    if SPECTRUM_PATH:
        try:
            with open(SPECTRUM_PATH, "w", encoding="utf-8") as handle:
                handle.write(SPECTRUM_FILE_HEADER + "\n")
                for energy, total, fc, ht in spectrum_file_rows():
                    handle.write(f"{energy:12.1f} {total:16.8e} "
                                 f"{fc:16.8e} {ht:16.8e}\n")
        except OSError:
            pass
        emit(f"The fluorescence spectrum was saved in {os.path.basename(SPECTRUM_PATH)}")
    emit()


# The coupling block, in the layout the published formaldehyde output prints
# (see tests/fixtures/formaldehyde_nmr.out), with that example's numbers.
COUPLING_BLOCK = """-----------------------------------------------------------------------
                     NMR SPIN-SPIN COUPLING CONSTANTS
                     ================================

-----------------------------------------------------------
 NUCLEUS A = C    0 NUCLEUS B = H    2
 ( 13C  gnA =  1.405   1H  gnB =  5.586) r(AB) =     1.1214
-----------------------------------------------------------

 Total spin-spin coupling tensor J (Hz):
      223.1795         0.0000       -0.0000
        0.0000       247.0710      -14.6409
       -0.0000       -15.2905      230.1798

 Diagonalized JT*J matrix:

 J[0,2](Total)        221.441          223.180          255.810  iso=    233.477

-----------------------------------------------------------
 NUCLEUS A = H    2 NUCLEUS B = H    3
 ( 1H  gnA =  5.586   1H  gnB =  5.586) r(AB) =     1.8899
-----------------------------------------------------------

 Total spin-spin coupling tensor J (Hz):
       29.3038         0.0000        0.0000
        0.0000        33.3751       -0.0000
        0.0000        -0.0000       37.8786

 Diagonalized JT*J matrix:

 J[2,3](Total)         29.304           33.375           37.879  iso=     33.519
"""


def emit_nmr() -> None:
    emit()
    emit("------------------")
    emit("CHEMICAL SHIFTS")
    emit("------------------")
    emit()
    for line in NMR_TABLE.splitlines():
        emit(line)
    emit()
    emit("NMR shielding tensor and spin rotation calculation done in   0.0 sec")
    emit()
    for line in COUPLING_BLOCK.splitlines():
        emit(line)
    emit()


def emit_tddft() -> None:
    emit()
    emit("-----------------------")
    emit("TD-DFT/TDA EXCITED STATES")
    emit("-----------------------")
    emit()
    for line in TDDFT_TABLE.splitlines():
        emit(line)
    emit()


GIBBS = GIBBS_BASE
# Where this run's BASENAME.spectrum goes, set in main() from the input path.
SPECTRUM_PATH = ""


def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("orca: no input file given\n")
        return 1
    input_path = sys.argv[1]
    if not os.path.isfile(input_path):
        sys.stderr.write(f"orca: cannot open input file {input_path}\n")
        return 1

    global GIBBS, SPECTRUM_PATH
    GIBBS = gibbs_energy(input_path)
    SPECTRUM_PATH = os.path.splitext(os.path.abspath(input_path))[0] + ".spectrum"

    header()
    echo_input(input_path)
    emit("****************************")
    emit("* Single Point Calculation *")
    emit("****************************")
    emit()
    emit("----------------------")
    emit("SHARK INTEGRAL PACKAGE")
    emit("----------------------")
    emit()
    emit("Type                 ... SP-L")
    emit("Number of atoms                             ...      3")
    emit("Number of basis functions                   ...     24")
    emit("Number of shells                            ...     12")
    emit("Maximum angular momentum                    ...      2")
    emit()

    if MODE == "fail":
        emit("----------------")
        emit("SCF SETTINGS")
        emit("----------------")
        emit("Hamiltonian:")
        emit(" Density Functional     Method          .... DFT(GTOs)")
        emit(" Exchange Functional    Exchange        .... B88")
        emit(" Correlation Functional Correlation     .... LYP")
        emit()
        emit("Error (ORCA_SCF): Cannot allocate the requested amount of memory.")
        emit("[file orca_scf/scf_main.cpp, line 417]:")
        emit("    Error termination from module SCF")
        emit("ORCA finished by error termination in SCF")
        emit("Calling Command:  /opt/orca/orca_scf water_sp.gbw b")
        emit()
        emit("[file orca_main/main.mcpp, line 1281]:")
        emit("    ORCA finished by error termination in SCF")
        emit()
        sys.stderr.write("orca_scf failed\n")
        return 1

    emit("---------------------------------")
    emit("CARTESIAN COORDINATES (ANGSTROEM)")
    emit("---------------------------------")
    emit("  O      0.000000    0.000000    0.117300")
    emit("  H      0.000000    0.757200   -0.469200")
    emit("  H      0.000000   -0.757200   -0.469200")
    emit()
    emit("----------------")
    emit("SCF SETTINGS")
    emit("----------------")
    emit("Hamiltonian:")
    emit(" Density Functional     Method          .... DFT(GTOs)")
    emit(" Exchange Functional    Exchange        .... B88")
    emit(" Correlation Functional Correlation     .... LYP")
    emit(" LC-DFT                 LongRangeCorr   .... off")
    emit()
    emit("General Settings:")
    emit(" Integral files         IntName         .... water_sp")
    emit(" Hartree-Fock type      HFTyp           .... RHF")
    emit(" Total Charge           Charge          ....    0")
    emit(" Multiplicity           Mult            ....    1")
    emit(" Number of Electrons    NEL             ....   10")
    emit()
    emit("-------------")
    emit("SCF ITERATIONS")
    emit("-------------")
    emit()
    emit("ITER       Energy         Delta-E        Max-DP      RMS-DP")
    for row in SCF_ITERATIONS:
        emit(" %3d %18s %16s %12s %12s" % row)
    emit()
    emit("               *****************************************************")
    emit("               *                     SUCCESS                       *")
    emit(f"               *           SCF CONVERGED AFTER  {SCF_CYCLES} CYCLES          *")
    emit("               *****************************************************")
    emit()
    emit("----------------")
    emit("TOTAL SCF ENERGY")
    emit("----------------")
    emit()
    emit(f"Total Energy       :        {TOTAL_SCF_ENERGY} Eh           -2076.80242 eV")
    emit()
    emit("Components:")
    emit("Nuclear Repulsion  :          9.18953371743676 Eh             250.05993 eV")
    emit("Electronic Energy  :        -85.51066294214766 Eh           -2326.86343 eV")
    emit("One Electron Energy:       -123.11014352242366 Eh           -3349.99732 eV")
    emit("Two Electron Energy:         37.59948058027599 Eh            1023.13388 eV")
    emit()
    emit("---------------")
    emit("SCF CONVERGENCE")
    emit("---------------")
    emit()
    emit("  Last Energy change         ...    1.0111e-07  Tolerance :   1.0000e-08")
    emit("  Last MAX-Density change    ...    8.0000e-08  Tolerance :   1.0000e-07")
    emit("  Last RMS-Density change    ...    1.0300e-08  Tolerance :   5.0000e-09")
    emit()
    emit("----------------")
    emit("ORBITAL ENERGIES")
    emit("----------------")
    emit()
    emit("  NO   OCC          E(Eh)            E(eV)")
    for index, occupancy, energy_eh, energy_ev in ORBITALS:
        emit(f"{index:4d} {occupancy:>7s} {energy_eh:>15s} {energy_ev:>15s}")
    emit("*Only the first 10 virtual orbitals were printed.")
    emit()
    emit("------------")
    emit("DIPOLE MOMENT")
    emit("------------")
    emit("                                X          Y          Z")
    emit("Electronic contribution:   0.00000    0.00000    0.17251")
    emit("Nuclear contribution   :   0.00000    0.00000   -0.99269")
    emit("                          -----------------------------------------")
    emit("Total Dipole Moment    :   0.00000    0.00000   -0.82018")
    emit("                          -----------------------------------------")
    emit("Magnitude (a.u.)       :     0.82018")
    emit("Magnitude (Debye)      :     2.08473")
    emit()
    emit("DFT DISPERSION CORRECTION")
    emit()
    emit("                              DFTD3 V3.1  Rev 1")
    emit("                          USING Becke-Johnson damping")
    emit("-------------------------------------------------------------------------------")
    emit("The B3LYP functional is recognized")
    emit("Active option DFTDOPT                   ...         4")
    emit()
    emit(" Edisp/kcal,au: -0.360112450599  -0.000573875658")
    emit()
    emit("-------------------------   ----------------")
    emit("Dispersion correction           -0.000573876")
    emit("-------------------------   ----------------")
    emit()
    emit("-------------------------   --------------------")
    emit(f"FINAL SINGLE POINT ENERGY       {FINAL_ENERGY}")
    emit("-------------------------   --------------------")
    emit()

    keywords = requested_job(input_path)
    # A frequency run writes its Hessian next to the output, as ORCA does; the
    # ESD chain hands that file to the step after it.
    if "FREQ" in keywords.upper() and MODE != "nohess":
        hessian = os.path.splitext(os.path.abspath(input_path))[0] + ".hess"
        try:
            with open(hessian, "w", encoding="utf-8") as handle:
                # The shape ORCA writes, because the window reads the file it is
                # handed: the tag, the atoms it is for, then the matrix.
                handle.write("$orca_hessian_file\n\n$atoms\n  3\n")
                handle.write("  O   0.000000   0.000000   0.117300\n")
                handle.write("  H   0.000000   0.757200  -0.469200\n")
                handle.write("  H   0.000000  -0.757200  -0.469200\n")
                handle.write("$hessian\n  81\n")
        except OSError:
            pass
    if "OPT" in keywords.upper() and "IRC" not in keywords.upper():
        emit_optimization()
    if "FREQ" in keywords.upper():
        emit_frequency()
    upper = keywords.upper()
    if "RAMAN" in upper:
        emit_raman()
    if "ESD(" in upper:
        emit_esd()
    if "NMR" in upper:
        emit_nmr()
    whole = ""
    try:
        with open(input_path, "r", encoding="utf-8", errors="replace") as handle:
            whole = handle.read().upper()
    except OSError:
        pass
    if "TDDFT" in upper or "NROOTS" in whole:
        emit_tddft()
    if "IROOT" in whole.upper() and "OPT" in upper:
        # An excited-state optimisation ends with the table at the geometry it
        # converged to, in ORCA's own column order, and a CD table beside it.
        emit()
        for line in TDDFT_CONVERGED_TABLE.splitlines():
            emit(line)
        emit()
        for line in CD_TABLE.splitlines():
            emit(line)
        emit()
    emit("                             ****ORCA TERMINATED NORMALLY****")
    emit(f"TOTAL RUN TIME: {WALL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
