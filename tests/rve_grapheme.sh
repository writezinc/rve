#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-grapheme.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM

"$ZINC" "$ROOT/tests/rve_grapheme.zn" -o "$scratch/rve-grapheme"
"$scratch/rve-grapheme"
