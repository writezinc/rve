#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
SMOKE=$ROOT/tests/packages/rve-smoke
DEMO=$ROOT/examples/rve-order

"$ZINC" check --offline "$ROOT"
"$ZINC" build --offline --locked "$SMOKE"
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software timeout --kill-after=2s 15s "$SMOKE/build/rve-smoke"

"$ZINC" build --offline --locked "$DEMO"
shot=$DEMO/build/order.bmp
inspection=$DEMO/build/inspect.txt
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software RVE_ORDER_SNAPSHOT="$shot" \
    RVE_INSPECT_PATH="$inspection" \
    timeout --kill-after=2s 15s "$DEMO/build/rve-order"
test -s "$shot"
grep -F 'derived inputs=#' "$inspection" >/dev/null
grep -F 'label="Project name"' "$inspection" >/dev/null
