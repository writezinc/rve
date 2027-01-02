#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

export SDL_VIDEO_DRIVER=dummy SDL_RENDER_DRIVER=software SDL_AUDIO_DRIVER=dummy
"$ZINC" "$ROOT/tests/rve_stage.zn" -O3 -o "$OUT/stage"
RVE_STAGE_TEST_SHOT="$OUT/test.bmp" timeout --kill-after=2s 60s "$OUT/stage"
env -u SDL_RENDER_DRIVER RVE_STAGE_LIGHT=1 RVE_STAGE_TEST_SHOT="$OUT/light.bmp" timeout --kill-after=2s 60s "$OUT/stage"

"$ZINC" build --offline "$ROOT/examples/rve-stage"
RVE_STAGE_SHOT="$OUT/page.bmp" timeout --kill-after=2s 30s "$ROOT/examples/rve-stage/build/rve-stage"
test -s "$OUT/page.bmp"
