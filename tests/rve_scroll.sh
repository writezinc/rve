#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
PROJECT=$ROOT/tests/packages/rve-scroll
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM

"$ZINC" build --offline --locked "$PROJECT"
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software RVE_SCROLL_SNAPSHOT="$scratch/scroll.bmp" \
    timeout --kill-after=2s 15s "$PROJECT/build/rve-scroll"

python3 - "$scratch/scroll.bmp" <<'PY'
from pathlib import Path
from struct import unpack_from
from sys import argv

image = Path(argv[1]).read_bytes()
offset = unpack_from("<I", image, 10)[0]
width, height, _, bits = unpack_from("<iiHH", image, 18)
assert image[:2] == b"BM" and (width, abs(height)) == (260, 300) and bits in (24, 32)
stride = ((width * bits + 31) // 32) * 4

def rgb(x, y):
    row = height - 1 - y if height > 0 else y
    start = offset + row * stride + x * (bits // 8)
    return tuple(reversed(image[start : start + 3]))

assert rgb(40, 96) == (240, 22, 45), "visible portion of the second button must paint"
assert rgb(40, 106) == (19, 19, 24), "partially visible button must clip at its viewport edge"
assert rgb(40, 140) == (19, 19, 24), "entirely clipped child must not paint over neighboring content"
PY
