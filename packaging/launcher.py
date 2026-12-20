"""Entry point for the frozen (PyInstaller) build.

PyInstaller starts a script, not a package, so the package's __main__ cannot be
used directly: relative imports would have no parent package.
"""
from orca_workbench.app import main

raise SystemExit(main())
