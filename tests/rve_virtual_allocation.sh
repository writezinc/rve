#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINCC=${ZINCC:-$ROOT/zinc/build/zincc}
CLANG=${CLANG:-clang}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rve-virtual-alloc.XXXXXX")
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
# This counts the library's own allocations, so no temp blocks are added.
ZINC_AUTO_TEMP=0 "$ZINCC" "$ROOT/tests/rve_virtual_allocation.zn" "$scratch/fixture.ll"
"$CLANG" -Wno-override-module -O0 "$scratch/fixture.ll" "$ROOT/tests/rve_fault_alloc.c" \
    "$ROOT/zinc/runtime/zinc_runtime.ll" "$ROOT/zinc/runtime/zinc_bytes.ll" \
    "$ROOT/zinc/runtime/zinc_fs.ll" "$ROOT/zinc/runtime/zinc_fs_posix.ll" \
    "$ROOT/zinc/runtime/zinc_path.ll" "$ROOT/zinc/runtime/zinc_process_posix.ll" \
    -Wl,--wrap=malloc -lm -o "$scratch/fixture"
"$scratch/fixture"
printf '%s\n' 'RVE virtual pool allocation failure rollback passed'
