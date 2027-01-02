![RVE — Reactive View Engine for Zinc](assets/rve-banner.png)

# RVE

RVE is a native reactive UI library for Zinc. This first prototype supports a single resizable desktop window on Linux and Windows, a retained view tree, and an SDL3 event loop. Pango and Cairo shape and rasterize Unicode text. SDL renders the scene with its selected renderer, including software fallback. `show` opens the window, `render_frame` presents a frame, `step` processes one event, and `next_action` waits for a button activation or window close. `run` blocks until close or error. Integer state transitions can be animated and are scheduled by the event loop.

An experimental Vulkan canvas is available in [`canvas.zn`](src/canvas.zn), on
Linux. The regular RVE renderer continues to use SDL's selected renderer.

## Use it

Install [Zinc](https://github.com/writezinc/Zinc#readme), then clone RVE next to
your project:

```sh
git clone https://github.com/writezinc/rve
```

Add the local dependency to your project's `zinc.toml`, adjusting the path if
needed:

```toml
[dependencies]
rve = { path = "../rve", version = "^0.1.0" }
```

In the project directory, run `zinc install`, then `zinc build`.

### Linux

You need SDL 3.2 or newer, Pango with Cairo support, GObject, Fontconfig and
their development files, on a 64-bit little-endian system.

### Windows

Install [MSYS2](https://www.msys2.org), run this in its terminal, and put
`C:\msys64\clang64\bin` on your `PATH`:

```sh
pacman -S mingw-w64-clang-x86_64-{clang,lld,llvm-tools,sdl3,pango,cairo,fontconfig,glib2}
```

A built program needs those libraries' DLLs on the `PATH` or beside it. The
accessibility adapter and the Vulkan canvas are Linux only.

## Work on RVE itself

Put Zinc in a `zinc` folder here and build it first:

```sh
git clone https://github.com/writezinc/Zinc zinc
make -C zinc compiler
zinc/bin/zinc build --offline examples/rve-order
```

On Windows, `tests/windows.ps1` builds every example and test with an installed
Zinc and runs them without a screen.

The [examples](examples/) show the library in use. Two apps built with it live in
their own repositories: [Galva](https://github.com/writezinc/galva), a motion
graphics editor, and [Stub](https://github.com/writezinc/stub), a notes app.

## Run the order estimate

With Zinc in the `zinc` folder, run these commands from the root of this repository. The example uses system fonts. On Linux it works with a Wayland or X11 session supported by SDL.

```sh
zinc/bin/zinc build --offline --locked examples/rve-order
examples/rve-order/build/rve-order
```

Change the quantity using the slider or arrow keys. Enter a project name, toggle the theme, or reset the estimate. Use Tab and Shift+Tab to move between controls and Enter or Space to activate a focused button.

The executable needs access to the desktop session. The ordinary `zinc run` package sandbox strips the display environment and sockets.

## Use RVE in a package

Add the local dependency to your project's `zinc.toml`. Adjust the path relative to your project.

```toml
[dependencies]
rve = { path = "../rve", version = "^0.1.0" }
```

```zn
use 'rve' as ui

fn main [] int [
    if [not ui.window 'Estimate', 440, 300] [ = 1 ]
    int quantity = ui.state_int 1
    int price = ui.state_int 1500
    int total = ui.derive_mul price, quantity

    ui.heading 'Estimate'
    ui.text 'Quantity'
    ui.slider quantity, 1, 10
    ui.number total

    int status = ui.run []
    ui.close []
    = status
]
```

To handle button actions, store the handle returned by `ui.button`, call `ui.show []`, and process `ui.next_action []` until it returns zero. Each positive return is the activated button's handle. `ui.error []` reports a native failure when the loop returns zero. Close the app with `ui.close []` after use. The view tree and state graph are single-threaded and owned by the package. Close invalidates their handles.

For event-by-event handling, call `step []` and read `last_key []` immediately afterwards. It reports the key code for the last key-down event and zero for other events. `focus_element handle` requests focus for a currently visible, focusable element. The calculator example uses these APIs to submit an expression when Enter is pressed in its input.

## Layout, styling and state

- Use `scroll height` and `end []` to create a vertical viewport. The wheel scrolls the innermost region under the pointer, and Page Up/Page Down scroll the focused region. Fractional wheel movement is retained for the current viewport and cleared when the target changes, focus is lost, or the pointer leaves the window. Drag the scrollbar thumb or click its track to change position. Tab reveals controls as they receive focus. `scroll_by id, pixels` and `scroll_offset id` control and inspect the offset.
- `visible_rows total, row_height, offset, viewport_height, overscan` calculates a zero-based, half-open range of fixed-height list rows, including an optional number of extra rows on each side. `visible_slot_row range, capacity, slot` maps a fixed pool slot to a row, or returns `-1` for an unused slot or invalid range. Rows that remain visible keep the same slot as the range moves. Applications still create and update their own pool of view nodes; these helpers do not automate node recycling or scrolling. The retained tree has a 1,024-node limit.
- `virtual_window total, capacity, first` calculates the clamped range for a fixed row pool. When the item count changes, `set_virtual_scroll_count viewport, total, capacity` derives the maximum first row and clamps the position; negative totals and nonpositive capacities are rejected.
- `update_virtual_text bindings, capacity, values, count` updates a fixed pool of text bindings from a borrowed array of strings and clears unused slots. Invalid or duplicate handles and allocation failures leave the pool unchanged. Input strings may borrow existing values from the pool. It does not create nodes or call a data provider.
- `update_virtual_text_rows bindings, capacity, rows, total, first` reads a window directly from an existing array of `total` strings, starting at `first`; fewer remaining rows clear the unused bindings. The array and its strings are borrowed only for the call. This helper is suitable when the application already holds the row data in memory.
- `virtual_range_delta previous, current` returns the added and removed half-open row ranges around their overlap. Applications can use this to load or evict row data as the viewport moves. It reports invalid ranges using `valid`; it does not reposition view nodes or detect changes to the contents of retained rows.
- The root stacks elements vertically. Use `row`, `column`, or `panel` to open a nested container and `end []` to close it. Rows split the available width equally. View builders return positive stable handles or zero on failure.
- `grid columns, column_count, rows, row_count, height` opens a layout with up to 16 tracks per axis. Nonnegative tracks are drawable pixels and negative tracks are fractional weights. Use `cell col, row, col_span, row_span` for non-overlapping regions and close each cell with `end []`. Grid copies the provided arrays. Track indices are zero-based. Overflow content is clipped to its allocated space. `flex_grid` accepts arrays of `Track` values made with `fixed_track` or `flex_track`; tracks specify minimum, optional maximum (`-1` means unbounded), and growth weight. `align_rect` and the `align_start`, `align_center`, `align_end`, and `align_stretch` constants help place a preferred-size rectangle within bounds.
- `dark []` and `light []` return editable `Theme` values for `set_theme`. Use `font` for the system font family and `set_button_style` with a custom `Style` or the `primary` and `secondary` presets.
- `state_int` and `state_text` create observables. `derive_add`, `derive_sub`, `derive_mul`, `derive_div`, `derive_mod`, `derive_min`, `derive_max`, and the comparison operations create read-only integer bindings. `number`, `text_from`, `slider`, and `input` bind directly to state handles. Source values update immediately. Derived values flush once at the outermost `end_batch []`. Values and arithmetic follow Zinc’s 32-bit integer semantics. Strings returned by `get_text` are borrowed until the value changes or the app closes.
- `checkbox label, state` and `switch label, state` bind writable integer state, treating zero as off and nonzero as on. `tab` and `tab_page` share an integer selection binding to switch visible page subtrees. These controls return their handle when activated by pointer or keyboard.
- `textarea state, placeholder, height` creates a multiline text field. Single-line inputs and textareas accept committed UTF-8 and show SDL IME preedit with a positioned candidate window. Left and Right, Home, End, and Shift select or move the caret by grapheme cluster. Backspace and Delete remove the selection or adjacent grapheme cluster. New text is limited to 1,024 bytes per input event.
- Call `animate_int binding, target, duration_ms, curve, now_ms` on a writable integer binding to start a timed transition. The `linear`, `ease_in`, `ease_out`, and `ease_in_out` curve constants are available. `cancel` stops a transition, and `set_reduced_motion true` completes active and future transitions immediately. `ui.step` and `ui.run` advance transitions and wait for animation frames. Duration is in milliseconds; pass `ui.ticks []` as `now_ms` so it uses the same clock as the event loop.
- Call `cancel_all []` to stop all transitions at their last published values; it returns the number stopped and preserves the reduced-motion setting.
- The tree and state graph each support up to 1,024 nodes. Layout and pointer hit testing share SDL’s drawable coordinate space. Bound revisions and layout changes determine when a frame is needed; each requested frame composites the current viewport. Color values use packed RGB.
- `pending_repaint_reasons []` and `last_frame_reasons []` expose diagnostic bitmasks. Check bits using `repaint_view`, `repaint_binding`, `repaint_layout`, `repaint_invalidate`, `repaint_interaction`, and `repaint_manual`. The view bit is a broad indication of a pending view change; multiple reasons can occur together. Manual rendering and snapshot capture set the manual bit. These describe scheduling causes, not whether the pixels changed.

The [Zinc Calculator](examples/rve-calculator/README.md) example combines expression input, keyboard submission and a keypad with an independently implemented Zinc evaluator.

The `examples/rve-virtual` package demonstrates a fixed pool of eight text nodes browsing 10,000 logical rows, changing the list size and updating row data without scrolling. Build it with `zinc/bin/zinc build --offline --locked examples/rve-virtual` and run `examples/rve-virtual/build/rve-virtual`. `virtual_scroll height, first_row_state, maximum_first_row, row_height` creates a viewport whose wheel, Page Up/Down and `scroll_by` update the writable row state. Home and End move a focused viewport to its bounds; text fields keep their normal editing keys. Each virtual viewport needs its own first-row state; other controls may share that state. `set_virtual_scroll_max viewport, maximum_first_row` changes the limit and clamps the state when the list changes; invalid limits leave the viewport unchanged. External out-of-range state writes are clamped before bound views are synchronized. The application updates its pool when state or data changes; this viewport does not automatically create or bind rows. Click the viewport to focus it for keyboard scrolling.

If the state graph is reset separately from the view, an old virtual viewport's binding becomes invalid. It no longer scrolls or accepts limit changes; after the next layout it is not focusable and shows no scrollbar. Create a new view and binding to use the list again.

Use `set_virtual_scroll_row viewport, row` to jump directly to a logical row; it clamps the row to the current limit and returns whether the state changed. Up and Down move a focused virtual viewport by one row, or a regular viewport by 40 pixels. `virtual_scroll_row viewport` and `virtual_scroll_max viewport` read the current clamped row and limit immediately, returning `-1` for invalid or stale viewports. Pixel geometry and `scroll_offset` still reflect the most recent layout.

`scroll_virtual_rows viewport, amount` moves by a signed number of logical rows. `scroll_to viewport, pixels` jumps to a pixel offset, snapping down to a row in a virtual viewport; `scroll_max viewport` reports the maximum pixel offset or `-1` for an invalid viewport. Ordinary viewport extents use the most recent layout. Both movement functions return whether the position changed.

## Stage: draw the whole window yourself

A stage is a window without widgets, for editors and other tools with an interface of their own. The application draws every frame, and RVE takes care of the window, input, text, pictures, pointers, the clipboard and sound.

```zn
use 'rve' as ui

fn main [] int [
    if [not ui.stage_open 'Hello', 640, 400] [ = 1 ]
    while [true] [
        int event = ui.stage_wait 1000
        if [event eq ui.stage_quit] [ break ]
        ui.stage_begin 1710618
        ui.paint_round 20, 20, 160, 36, 8, 9346047, 255
        ui.paint_text 36, 29, 'Rounded and sharp', 13, 500, 1710618, 255
        ui.stage_end []
    ]
    = ui.stage_close []
]
```

- Positions and sizes are floats in logical pixels. `stage_scale` is the scale of the display times `stage_zoom`. Boxes, text and straight lines are fitted to real pixels; slanted lines, dots and polygons keep their fractions. Colors are 0xRRGGBB, alpha is 0 to 255.
- `stage_wait ms` returns the next event, or zero. Read its details with `stage_x`, `stage_code`, `stage_input` and the others right after it. Take all waiting events with `stage_wait 0` before drawing. Mouse moves and wheel steps in a row arrive as one.
- Shapes: `paint_fill`, `paint_round`, `paint_ring`, `paint_shadow`, `paint_gradient`, `paint_gradient_alpha`, `paint_line`, `paint_poly`, `paint_shape`, `paint_dot`. `paint_clip` and `paint_unclip` come in pairs.
- Text: `paint_text`, `paint_text_fit`, `text_measure`, `text_caret`, `text_at`, `text_line`, `text_numbers`. `stage_font_file` adds a font file and `stage_font` picks a family. Set fonts before `stage_begin`.
- Paragraphs: `prose_new` makes one and `prose_text` gives it words, a font, a line height and a width to wrap in. `prose_weigh`, `prose_lean` and `prose_face` change a part of it, by bytes. `paint_prose` draws it. `prose_at` finds the byte under a point, `prose_caret` and `prose_row` say where a byte stands, `prose_parts` where a selection lies, and `prose_step` where the caret goes next. `prose_print` draws a row with cairo, for PDF. `text_words` counts words.
- Layers: what is drawn between `paint_layer` and `paint_layer_end` fades, grows and moves as one. When `paint_layer` returns false, draw without it. Layers do not go inside of each other.
- `paint_icon` draws SVG path data in a box of 24 by 24. Parts are separated by `|` and can start with `s2.5` for a round stroke and `o40` for 40 percent: `'s2 M4 12h16|o40 M3 3h6v6H3z'`.
- `image_new`, `image_put` and `paint_image` show pixels. RVE keeps a copy, so pictures survive a reset of the renderer.
- `sound_open`, `sound_put` and `sound_queued` play stereo sound. `sound_open` returns false without a sound device.
- `stage_frameless true` before `stage_open` leaves the title bar to the application. On every mouse move `stage_handle` says what a press there would pull: the window, an edge or nothing. `stage_minimize`, `stage_maximize` and `stage_close` do the rest.
- `stage_rounded 12.0` before `stage_open` makes a window that can be seen through and rounds its corners. Say `stage_rounded 0.0` while it is maximized, full screen, or on a desktop that does not mix windows. With `stage_light` on X11, `SDL_VIDEO_X11_WINDOW_VISUALID` has to name a visual of 32 bits first. `stage_x11` is the number of the window for other programs, or 0.
- `stage_light true` before `stage_open` leaves the graphics card alone. For a window that is mostly still this takes much less memory. The frames are drawn into the window's own pixels and only the parts that changed are sent. On Wayland this uses X11 when that looks as sharp, and the graphics card when it does not or when there is no X11.

Only the parts of the window that changed since the last frame are drawn again. Use a stage or the widgets in one program, not both at once. [`examples/rve-stage`](examples/rve-stage/src/main.zn) shows everything on one page. Run `sh tests/rve_stage.sh` to test it.

## Source frontend and Inspector

The [opt-in frontend](frontend/README.md) lowers `state int`, `state str`, `derive int`, and `set` to the package API. Derived expressions support integer literals and read-only dependencies with arithmetic, min/max, and comparison operators. The tool generates ordinary Zinc and keeps reactive diagnostics on the original file. Its `--build` mode compiles an existing RVE source through the Zinc compiler and publishes the output only after a successful build.

Call `inspect_tree []` for an owned string to release with `sys.free`, or `inspect_write path` to save a snapshot. The text dump reports pending and last-frame repaint reasons, hierarchy, bounds, focus, semantic names, reactive revisions and direct dependencies. Attach an optional source location with `set_source_location handle, location`. The order demo writes a dump when `RVE_INSPECT_PATH` is set. Version 2 graphical Inspector snapshots include repaint reasons; the Inspector also reads version 1 snapshots and marks repaint information unavailable for those files.

### Graphical Inspector

The native Inspector opens a saved snapshot with a paged element tree and a properties panel. Select a row to inspect its geometry, interaction state, reactive binding and source. Reload preserves the selected handle when that element is still present in an updated snapshot from the same app session.

Build the demo and Inspector from the root of this repository, then capture a snapshot.

```sh
zinc/bin/zinc build --offline --locked examples/rve-order
zinc/bin/zinc build --offline --locked examples/rve-inspector
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software \
  RVE_INSPECT_SNAPSHOT="$PWD/build/order.rve-inspection" \
  RVE_ORDER_SNAPSHOT="$PWD/build/order.bmp" \
  examples/rve-order/build/rve-order
examples/rve-inspector/build/rve-inspector build/order.rve-inspection
```

Apps can call `export_inspection path` at any point after `show []`. The versioned file includes visible text and numeric values. Editable input values are omitted.

### Live Inspector

Run the Inspector with `--live SNAPSHOT` to watch an atomically replaced snapshot. The watcher checks at most every 250 ms and keeps the last successful view while a snapshot is missing or malformed.

## Linux accessibility

The optional `rve-accessibility` package exposes the retained view tree through the [AccessKit Unix adapter](https://github.com/AccessKit/accesskit). It publishes names, roles, bounds, focus and values to AT-SPI and routes button activation, focus changes and slider adjustments back to the SDL event loop. Give inputs and sliders descriptive names with `set_accessible_name` and call `accessibility.attach []` after `ui.show []`. Use `accessibility.next_action []` for subsequent events and `accessibility.detach []` before closing the app.

Build the native adapter from this repository with Rust 1.87 or newer, then add
its folder to `LIBRARY_PATH` and `LD_LIBRARY_PATH` when building and running
your program in an AT-SPI desktop session.

```sh
cargo build --locked --manifest-path accessibility/native/Cargo.toml \
  --target-dir build/rve-accesskit
```

The adapter exposes input text, text ranges, caret, and selection through AT-SPI. Screen-reader editing of text is not exposed by the current AccessKit Unix adapter, which does not provide the AT-SPI `EditableText` interface. Native accessibility adapters for Windows and macOS remain future work.

## Verify

```sh
sh tests/rve_package.sh
sh tests/rve_inspector.sh
sh tests/rve_scroll.sh
sh tests/rve_controls.sh
sh tests/rve_tabs.sh
sh tests/rve_textarea.sh
sh tests/rve_grapheme.sh
sh tests/rve_inspector_live.sh
sh tests/rve_animation.sh
sh tests/rve_stage.sh
zinc/bin/zinc tests/rve_repaint.zn -o /tmp/rve-repaint && /tmp/rve-repaint
zinc/bin/zinc tests/rve_inspection_format.zn -o /tmp/rve-inspection-format && /tmp/rve-inspection-format /tmp/rve-inspection-format.snapshot
zinc/bin/zinc tests/rve_virtual.zn -o /tmp/rve-virtual && /tmp/rve-virtual
zinc/bin/zinc tests/rve_virtual_scroll.zn -o /tmp/rve-virtual-scroll && /tmp/rve-virtual-scroll
zinc/bin/zinc tests/rve_scroll_index.zn -o /tmp/rve-scroll-index && /tmp/rve-scroll-index
zinc/bin/zinc tests/rve_scroll_drag.zn -o /tmp/rve-scroll-drag && /tmp/rve-scroll-drag
zinc/bin/zinc tests/rve_wheel.zn -o /tmp/rve-wheel && /tmp/rve-wheel
sh tests/rve_virtual_example.sh
sh tests/rve_virtual_events.sh
sh tests/rve_virtual_allocation.sh
zinc/bin/zinc tests/rve_layout.zn -o /tmp/rve-layout && /tmp/rve-layout
python3 frontend/test_frontend.py
```

The package smoke test uses SDL's dummy driver and software renderer. It exercises derived updates, grid spans, stable handles through resize, keyboard and pointer actions, UTF-8 editing, and native cleanup. The Inspector test covers snapshot export, selection preservation after reorder, malformed snapshots, and rendering. The scrolling, controls, tabs, textarea, grapheme, animation, live Inspector, layout, and frontend tests cover their named features.

For a native performance sample, run `python3 tests/rve_benchmark.py`; it builds and runs the benchmark fixture three times and reports wall time and peak resident memory. Results depend on the machine and are informational.

For virtual-list measurements, run `python3 benchmarks/rve/virtual_list.py --runs 5 --warmups 1 --output /tmp/rve-virtual-results.json`. It prepares 16 text bindings and renders 200 frames while advancing through 10,000 logical rows using SDL's dummy video driver and software renderer. The JSON records frame samples, wall time, CPU time, Linux `wait4` peak RSS, and hashes of the compiler, executable and relevant Zinc sources. Frame samples use SDL's performance counter, truncated to microseconds, and include row preparation and rendering. Process measurements also include startup and output. This is a repeatable smoke benchmark, not an interactive GPU or real display measurement.

The following command captures the first frame to a local BMP.

```sh
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software \
RVE_ORDER_SNAPSHOT="$PWD/build/rve-order.bmp" examples/rve-order/build/rve-order
```

## License

[MIT](LICENSE).
