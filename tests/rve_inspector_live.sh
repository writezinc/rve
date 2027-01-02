#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
"$ZINC" build --offline --locked "$ROOT/tests/packages/rve-inspection-live"
"$ROOT/tests/packages/rve-inspection-live/build/rve-inspection-live" "$scratch/watch" "$scratch/replacement"
"$ZINC" build --offline --locked "$ROOT/examples/rve-inspector" -o "$scratch/inspector"

python3 - "$scratch" <<'PY'
from pathlib import Path
from sys import argv

root = Path(argv[1])
header = b'RVE-INSPECTION\t1\n'
fields = [b'1', b'0', b'6', b'20', b'20', b'200', b'38',
          b'0', b'0', b'0', b'0', b'0', b'0']

def snapshot(source):
    text = [b'heading', b'Live test', b'', source]
    return header + b'\t'.join(fields + [str(len(s)).encode() + b':' + s for s in text]) + b'\n'

(root / 'active').write_bytes(snapshot(b'initial.zn:1'))
(root / 'updated').write_bytes(snapshot(b'updated.zn:2'))
PY

cat > "$scratch/observe.c" <<'C'
#define _GNU_SOURCE
#include <SDL3/SDL.h>
#include <pango/pango.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int ready;
static int updated;

void pango_layout_set_text(PangoLayout *layout, const char *text, int length)
{
    void (*next)(PangoLayout *, const char *, int) = dlsym(RTLD_NEXT, "pango_layout_set_text");
    if (text && strstr(text, "updated.zn:2")) updated = 1;
    next(layout, text, length);
}

bool SDL_RenderPresent(SDL_Renderer *renderer)
{
    bool (*next)(SDL_Renderer *) = dlsym(RTLD_NEXT, "SDL_RenderPresent");
    bool result = next(renderer);
    if (!ready) {
        ready = 1;
        FILE *marker = fopen(getenv("RVE_LIVE_READY"), "w");
        if (!marker) exit(2);
        fclose(marker);
        SDL_Event ignored;
        SDL_zero(ignored);
        ignored.type = SDL_EVENT_KEY_UP;
        ignored.key.windowID = SDL_GetWindowID(SDL_GetRenderWindow(renderer));
        ignored.key.key = SDLK_A;
        if (!SDL_PushEvent(&ignored)) exit(3);
    }
    if (updated) {
        FILE *marker = fopen(getenv("RVE_LIVE_UPDATED"), "w");
        if (!marker) exit(4);
        fclose(marker);
        SDL_Event quit;
        SDL_zero(quit);
        quit.type = SDL_EVENT_QUIT;
        if (!SDL_PushEvent(&quit)) exit(5);
        updated = 0;
    }
    return result;
}
C
${CC:-cc} -Wall -Wextra -shared -fPIC "$scratch/observe.c" -o "$scratch/observe.so" \
    $(pkg-config --cflags sdl3 pango) -ldl

SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software LD_PRELOAD="$scratch/observe.so" \
    RVE_LIVE_READY="$scratch/ready" RVE_LIVE_UPDATED="$scratch/seen" \
    timeout --kill-after=2s 12s "$scratch/inspector" --live "$scratch/active" &
inspector=$!
attempt=0
while [ ! -f "$scratch/ready" ]; do
    kill -0 "$inspector"
    attempt=$((attempt + 1))
    [ "$attempt" -lt 100 ]
    sleep 0.05
done
mv "$scratch/updated" "$scratch/active"
wait "$inspector"
test -f "$scratch/seen"
printf '%s\n' 'RVE live Inspector updates passed'
