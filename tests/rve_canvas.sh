#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
zinc=${ZINC:-$root/zinc/bin/zinc}
mkdir -p "$root/build"

"$zinc" "$root/tests/rve_canvas_vulkan.zn" -o "$root/build/rve-canvas-test"
"$root/build/rve-canvas-test"
"$zinc" "$root/tests/rve_canvas_scene.zn" -o "$root/build/rve-canvas-scene-test"
"$root/build/rve-canvas-scene-test"
