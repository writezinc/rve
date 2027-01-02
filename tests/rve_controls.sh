#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
PROJECT=$ROOT/tests/packages/rve-controls

"$ZINC" build --offline --locked "$PROJECT"
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software \
    timeout --kill-after=2s 15s "$PROJECT/build/rve-controls"
