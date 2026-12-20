#!/bin/sh
# Run a real Avogadro 2 with no display, for the tests that check the real
# application. Point AVOGADRO_BIN at an avogadro2 binary, or at the AppRun of an
# extracted AppImage, and give this script to the tests as the executable:
#
#   AVOGADRO_BIN=/path/to/AppRun \
#   ORCA_WORKBENCH_AVOGADRO=$PWD/tests/run_avogadro_headless.sh \
#   python -m unittest tests.test_avogadro_real
#
# Avogadro needs an X display and OpenGL; xvfb-run and Mesa's software
# renderer stand in for both.
set -e
: "${AVOGADRO_BIN:?set AVOGADRO_BIN to an avogadro2 binary or an extracted AppImage's AppRun}"
export LIBGL_ALWAYS_SOFTWARE=1
export QT_QPA_PLATFORM=xcb
exec xvfb-run -a -s "-screen 0 1280x1024x24" "$AVOGADRO_BIN" "$@"
