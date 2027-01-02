#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-virtual.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
"$ZINC" build --offline --locked "$ROOT/examples/rve-virtual" -o "$scratch/app"
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software RVE_VIRTUAL_CAPTURE="$scratch/virtual.bmp" \
    timeout --kill-after=2s 15s "$scratch/app"
test -s "$scratch/virtual.bmp"
printf '%s\n' 'RVE virtual list example passed'
