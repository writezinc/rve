#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ZINC=${ZINC:-$ROOT/zinc/bin/zinc}
DEMO=$ROOT/examples/rve-order
INSPECTOR=$ROOT/examples/rve-inspector
scratch=$(mktemp -d "${TMPDIR:-/tmp}/zinc-rve-inspector.XXXXXX")
trap 'find "$scratch" -mindepth 1 -maxdepth 1 -type f -delete; rmdir "$scratch"' EXIT

"$ZINC" build --offline --locked "$DEMO" -o "$scratch/rve-order"
"$ZINC" build --offline --locked "$INSPECTOR" -o "$scratch/rve-inspector"
export SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software
timeout --kill-after=2s 15s env -u RVE_INSPECT_PATH \
    RVE_ORDER_SNAPSHOT="$scratch/order.bmp" RVE_INSPECT_SNAPSHOT="$scratch/order.inspect" \
    "$scratch/rve-order"
RVE_INSPECTOR_CAPTURE="$scratch/order-inspector.bmp" \
    timeout --kill-after=2s 15s "$scratch/rve-inspector" "$scratch/order.inspect"

# Keep two exported siblings and give their detail-only source fields unique
# values. Reordering the siblings exposes a reload that restores an index.
python3 - "$scratch" <<'PY'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
snapshot = (root / 'order.inspect').read_bytes()
export_header = b'RVE-INSPECTION\t2\n'
assert snapshot.startswith(export_header)
metadata_end = snapshot.index(b'\n', len(export_header))
pending, last = snapshot[len(export_header):metadata_end].split(b'\t')
assert 0 <= int(pending) <= 63 and 0 <= int(last) <= 63
position = metadata_end + 1
header = b'RVE-INSPECTION\t1\n'
assert b'Project name' in snapshot
assert b'Reset estimate' in snapshot
records = []
while position < len(snapshot):
    # Each record has 13 tab-terminated numbers and four length-prefixed strings.
    fields = []
    for _ in range(13):
        stop = snapshot.index(b'\t', position)
        fields.append(snapshot[position:stop])
        position = stop + 1
    values = []
    for index in range(4):
        colon = snapshot.index(b':', position)
        length = int(snapshot[position:colon])
        stop = colon + 1 + length
        values.append(snapshot[colon + 1:stop])
        separator = b'\n' if index == 3 else b'\t'
        assert snapshot[stop:stop + 1] == separator
        position = stop + 1
    if int(fields[1]) == 0:
        records.append((fields, values))

def record(index, source):
    fields, values = records[index]
    payloads = values[:3] + [source]
    encoded = [str(len(text)).encode() + b':' + text for text in payloads]
    return b'\t'.join(fields + encoded) + b'\n'

assert len(records) >= 2
(root / 'active.inspect').write_bytes(
    header + record(0, b'rve-test-initial.zn:101') + record(1, b'rve-test-selected.zn:102')
)
(root / 'updated.inspect').write_bytes(
    header + record(1, b'rve-test-reloaded.zn:103') + record(0, b'rve-test-retained.zn:104')
)
(root / 'invalid.inspect').write_bytes(header + b'999\t')
PY

cat > "$scratch/drive.c" <<'C'
#define _GNU_SOURCE
#include <SDL3/SDL.h>
#include <dlfcn.h>
#include <pango/pango.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *const frames[] = {"initial", "selected", "reloaded", "failed", "retained"};
/* The two-row fixture tabs through Reload, the first row, and the second row. */
static const int targets[] = {2, 0, 0, 2};
static int phase;
static int focus = -1;
static SDL_WindowID window_id;

static void fail(const char *operation)
{
    fprintf(stderr, "Inspector test driver: %s (%s)\n", operation, SDL_GetError());
    exit(1);
}

static void path(char *dest, size_t capacity, const char *name, const char *extension)
{
    int size = snprintf(dest, capacity, "%s/%s%s", getenv("RVE_INSPECTOR_TEST_DIR"), name, extension);
    if (size < 0 || (size_t)size >= capacity) {
        fail("temporary path is too long");
    }
}

static void replace_snapshot(const char *name)
{
    char active[4096], replacement[4096];
    path(active, sizeof(active), "active", ".inspect");
    path(replacement, sizeof(replacement), name, ".inspect");
    if (rename(replacement, active) != 0) {
        perror("replace Inspector snapshot");
        exit(1);
    }
}

bool SDL_RenderPresent(SDL_Renderer *renderer)
{
    bool (*present)(SDL_Renderer *) = dlsym(RTLD_NEXT, "SDL_RenderPresent");
    SDL_WindowID current = SDL_GetWindowID(SDL_GetRenderWindow(renderer));
    if (current != window_id) {
        window_id = current;
        focus = -1;
    }
    char output[4096];
    path(output, sizeof(output), frames[phase], ".bmp");
    SDL_Surface *image = SDL_RenderReadPixels(renderer, NULL);
    if (!image || !SDL_SaveBMP(image, output)) {
        fail("capture a rendered frame");
    }
    SDL_DestroySurface(image);
    return present(renderer);
}

bool SDL_WaitEvent(SDL_Event *event)
{
    bool (*wait)(SDL_Event *) = dlsym(RTLD_NEXT, "SDL_WaitEvent");
    SDL_Event input;
    SDL_zero(input);
    if (phase == (int)SDL_arraysize(targets)) {
        input.type = SDL_EVENT_QUIT;
    } else {
        if (!window_id) {
            fail("no rendered Inspector window before input");
        }
        input.type = SDL_EVENT_KEY_DOWN;
        input.key.windowID = window_id;
        input.key.down = true;
        int target = targets[phase];
        if (focus != target) {
            input.key.key = SDLK_TAB;
            if (focus > target) {
                input.key.mod = SDL_KMOD_SHIFT;
                focus--;
            } else {
                focus++;
            }
        } else {
            input.key.key = SDLK_RETURN;
            if (phase == 1) replace_snapshot("updated");
            if (phase == 2) replace_snapshot("invalid");
            phase++;
        }
    }

    if (!SDL_PushEvent(&input)) {
        fail("queue an Inspector keyboard event");
    }
    while (wait(event)) {
        if (event->type == input.type &&
            (input.type == SDL_EVENT_QUIT ||
             (event->key.windowID == window_id && event->key.key == input.key.key))) {
            return true;
        }
    }
    return false;
}

void pango_layout_set_text(PangoLayout *layout, const char *text, int length)
{
    void (*set_text)(PangoLayout *, const char *, int) = dlsym(RTLD_NEXT, "pango_layout_set_text");
    if (text) {
        size_t count = length < 0 ? strlen(text) : (size_t)length;
        if (phase == 3 || memmem(text, count, "rve-test-", sizeof("rve-test-") - 1)) {
            printf("%d\t%.*s\n", phase, (int)count, text);
        }
    }
    set_text(layout, text, length);
}
C

"${CC:-cc}" -Wall -Wextra -shared -fPIC -o "$scratch/drive.so" "$scratch/drive.c" \
    $(pkg-config --cflags --libs sdl3 pango) -ldl
timeout --kill-after=2s 15s env -u RVE_INSPECTOR_CAPTURE \
    RVE_INSPECTOR_TEST_DIR="$scratch" LD_PRELOAD="$scratch/drive.so" \
    "$scratch/rve-inspector" "$scratch/active.inspect" \
    >"$scratch/render.log"

python3 - "$scratch" <<'PY'
import pathlib
import struct
import sys

root = pathlib.Path(sys.argv[1])
captures = ['order-inspector', 'initial', 'selected', 'reloaded', 'failed', 'retained']

def image(name):
    bmp = (root / f'{name}.bmp').read_bytes()
    assert bmp.startswith(b'BM'), name
    offset = struct.unpack_from('<I', bmp, 10)[0]
    width, height = struct.unpack_from('<ii', bmp, 18)
    assert width >= 200 and height >= 150 and 54 <= offset < len(bmp), name
    return (width, height), bmp[offset:]

images = {name: image(name) for name in captures}
assert len({size for size, _ in images.values()}) == 1
for before, after in zip(captures[1:-1], captures[2:]):
    assert images[before][1] != images[after][1], (before, after)

trace = (root / 'render.log').read_text()
expected = {
    0: 'rve-test-initial.zn:101',
    1: 'rve-test-selected.zn:102',
    2: 'rve-test-reloaded.zn:103',
    3: 'Reload failed. Showing the previous snapshot.',
    4: 'rve-test-retained.zn:104',
}
for phase, source in expected.items():
    assert any(line.startswith(f'{phase}\t') and source in line for line in trace.splitlines()), (phase, source, trace)
PY

printf '%s\n' 'RVE graphical Inspector smoke passed'
