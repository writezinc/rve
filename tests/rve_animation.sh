#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-animation.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM

"$ZINC" "$ROOT/tests/rve_animation.zn" -o "$scratch/rve-animation"
"$scratch/rve-animation"
