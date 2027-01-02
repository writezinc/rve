# RVE platform support

RVE runs on 64-bit Linux and on x86-64 Windows. macOS is unverified.

CI builds the examples and tests on both. On Windows they run with SDL's dummy
video driver and software renderer, so windows, high-DPI coordinates, pointer
and keyboard devices, IME and font rendering on a real desktop have not been
checked there.

## Linux only

- **Accessibility.** The optional [accessibility adapter](accessibility/native/src/lib.rs)
  uses AccessKit's Unix adapter and AT-SPI. Windows and macOS need their own
  adapters, event dispatch, focus, actions and text behavior.
- **Vulkan canvas.** [`canvas_vulkan.zn`](src/canvas_vulkan.zn) links the Linux
  Vulkan loader by name.

## How the platforms differ

RVE has one source for both. SDL does the window, input, sound, file facts and
file replacement, Pango and Cairo do the text and drawing. Fonts added with
`stage_font_file` are seen by Pango's Fontconfig backend, so on Windows RVE asks
for that backend before the first text is shaped.

## Before claiming another target

Build an example from a clean checkout with the target's Zinc toolchain and
libraries, run the tests, and exercise resize and DPI changes, keyboard and
pointer input, Unicode and IME, window close and reopening on the real system.
SDL requires video operations on the main thread; on Apple platforms this is
the thread that enters `main`
([SDL documentation](https://wiki.libsdl.org/SDL3/SDL_IsMainThread)).
