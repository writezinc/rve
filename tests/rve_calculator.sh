#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-calculator.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
"$ZINC" "$ROOT/tests/rve_calculator.zn" -o "$scratch/core"
"$scratch/core"
"$ZINC" "$ROOT/tests/rve_calculator_format.zn" -o "$scratch/format"
"$scratch/format"
"$ZINC" "$ROOT/tests/rve_calculator_history.zn" -o "$scratch/history"
"$scratch/history"
"$ZINC" build --offline --locked "$ROOT/examples/rve-calculator" -o "$scratch/calculator"
export SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software
RVE_CALCULATOR_CAPTURE="$scratch/calculator.bmp" timeout --kill-after=2s 15s "$scratch/calculator"
test -s "$scratch/calculator.bmp"
${CC:-cc} -Wall -Wextra -shared -fPIC -o "$scratch/events.so" "$ROOT/tests/rve_calculator_events.c" \
    $(pkg-config --cflags --libs sdl3 pango) -ldl
LD_PRELOAD="$scratch/events.so" timeout --kill-after=2s 15s "$scratch/calculator"
RVE_CALCULATOR_SHORTCUT_TEST=1 LD_PRELOAD="$scratch/events.so" \
    timeout --kill-after=2s 15s "$scratch/calculator"
RVE_CALCULATOR_HISTORY_TEST=1 LD_PRELOAD="$scratch/events.so" \
    timeout --kill-after=2s 15s "$scratch/calculator"
printf '%s\n' 'Zinc calculator expression, rendering and keyboard passed'
