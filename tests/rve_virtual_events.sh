#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-virtual-events.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
"$ZINC" build --offline --locked "$ROOT/tests/packages/rve-virtual-events" -o "$scratch/app"
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software timeout --kill-after=2s 15s "$scratch/app"
printf '%s\n' 'RVE virtual wheel and keyboard events passed'
