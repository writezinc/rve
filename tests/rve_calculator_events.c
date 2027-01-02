#define _GNU_SOURCE
#include <SDL3/SDL.h>
#include <pango/pango.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static SDL_WindowID window_id;
static int phase;
static int saw_keyboard_result;
static int saw_keypad_result;
static int saw_chained_result;
static int saw_percent_result;
static int saw_power_result;
static int saw_precise_result;
static int saw_after_escape;
static int saw_unary_result;
static int saw_history_reuse;

bool SDL_RenderPresent(SDL_Renderer *renderer) {
    bool (*next)(SDL_Renderer *) = dlsym(RTLD_NEXT, "SDL_RenderPresent");
    window_id = SDL_GetWindowID(SDL_GetRenderWindow(renderer));
    return next(renderer);
}

void pango_layout_set_text(PangoLayout *layout, const char *text, int length) {
    void (*next)(PangoLayout *, const char *, int) = dlsym(RTLD_NEXT, "pango_layout_set_text");
    if (text) {
        size_t n = length < 0 ? strlen(text) : (size_t)length;
        if (phase >= 2 && n == 3 && memcmp(text, "3.5", 3) == 0) saw_keyboard_result = 1;
        if (phase >= 10 && n == 2 && memcmp(text, "15", 2) == 0) saw_keypad_result = 1;
        if (phase >= 18 && n == 2 && memcmp(text, "17", 2) == 0) saw_chained_result = 1;
        if (phase >= 22 && n == 4 && memcmp(text, "0.17", 4) == 0) saw_percent_result = 1;
        if (phase >= 36 && n == 2 && memcmp(text, "10", 2) == 0) saw_power_result = 1;
        if (phase >= 1 && n == 17 && memcmp(text, "0.142857142857143", 17) == 0) saw_precise_result = 1;
        if (phase >= 4 && n == 2 && memcmp(text, "42", 2) == 0) saw_after_escape = 1;
        if (phase >= 9 && n == 18 && memcmp(text, "-0.111111111111111", 18) == 0) saw_unary_result = 1;
        const char *reuse = "0.111111111111111 = 0.111111111111111";
        if (phase >= 12 && n == strlen(reuse) && memcmp(text, reuse, n) == 0) saw_history_reuse = 1;
    }
    next(layout, text, length);
}

bool SDL_WaitEvent(SDL_Event *event) {
    if (!window_id) {
        fprintf(stderr, "calculator window was not presented\n");
        exit(1);
    }
    SDL_zero(*event);
    if (getenv("RVE_CALCULATOR_HISTORY_TEST")) {
        if (phase == 0) {
            event->type = SDL_EVENT_TEXT_INPUT;
            event->text.windowID = window_id;
            event->text.text = "9";
        } else if (phase <= 10) {
            static const float xs[] = {350, 70, 210, 320, 80};
            static const float ys[] = {520, 575, 575, 575, 738};
            int click = (phase - 1) / 2;
            if (phase == 9 && !saw_unary_result) {
                fprintf(stderr, "unary result was not rendered\n");
                exit(1);
            }
            event->type = phase % 2 == 1 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
            event->button.windowID = window_id;
            event->button.button = SDL_BUTTON_LEFT;
            event->button.down = phase % 2 == 1;
            event->button.x = xs[click];
            event->button.y = ys[click];
        } else if (phase == 11) {
            event->type = SDL_EVENT_KEY_DOWN;
            event->key.windowID = window_id;
            event->key.key = SDLK_RETURN;
            event->key.down = true;
        } else {
            if (!saw_history_reuse) {
                fprintf(stderr, "history result was not reused\n");
                exit(1);
            }
            event->type = SDL_EVENT_QUIT;
        }
        phase++;
        return true;
    }
    if (getenv("RVE_CALCULATOR_SHORTCUT_TEST")) {
        if (phase == 0 || phase == 2) {
            event->type = SDL_EVENT_TEXT_INPUT;
            event->text.windowID = window_id;
            event->text.text = phase == 0 ? "1/7=" : "6*7";
        } else if (phase == 1 || phase == 3) {
            if (phase == 1 && !saw_precise_result) {
                fprintf(stderr, "equals shortcut or precision failed\n");
                exit(1);
            }
            event->type = SDL_EVENT_KEY_DOWN;
            event->key.windowID = window_id;
            event->key.key = phase == 1 ? SDLK_ESCAPE : SDLK_RETURN;
            event->key.down = true;
        } else {
            if (!saw_after_escape) {
                fprintf(stderr, "escape shortcut did not clear and restore input focus\n");
                exit(1);
            }
            event->type = SDL_EVENT_QUIT;
        }
        phase++;
        return true;
    }
    if (phase == 0) {
        event->type = SDL_EVENT_TEXT_INPUT;
        event->text.windowID = window_id;
        event->text.text = "7/2";
    } else if (phase == 1) {
        event->type = SDL_EVENT_KEY_DOWN;
        event->key.windowID = window_id;
        event->key.key = SDLK_RETURN;
        event->key.down = true;
    } else if (phase < 10) {
        if (!saw_keyboard_result) {
            fprintf(stderr, "keyboard result was not rendered\n");
            exit(1);
        }
        static const float xs[] = {60, 60, 350, 160, 250};
        static const float ys[] = {250, 302, 465, 302, 465};
        int click = (phase - 2) / 2;
        event->type = phase % 2 == 0 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        event->button.windowID = window_id;
        event->button.button = SDL_BUTTON_LEFT;
        event->button.down = phase % 2 == 0;
        event->button.x = xs[click];
        event->button.y = ys[click];
    } else if (phase < 12) {
        event->type = phase % 2 == 0 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        event->button.windowID = window_id;
        event->button.button = SDL_BUTTON_LEFT;
        event->button.down = phase % 2 == 0;
        event->button.x = 250;
        event->button.y = 465;
    } else if (phase < 18) {
        if (!saw_keypad_result) {
            fprintf(stderr, "keypad result was not rendered\n");
            exit(1);
        }
        static const float xs[] = {350, 160, 250};
        static const float ys[] = {465, 410, 465};
        int click = (phase - 12) / 2;
        event->type = phase % 2 == 0 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        event->button.windowID = window_id;
        event->button.button = SDL_BUTTON_LEFT;
        event->button.down = phase % 2 == 0;
        event->button.x = xs[click];
        event->button.y = ys[click];
    } else if (phase < 22) {
        if (!saw_chained_result) {
            fprintf(stderr, "chained result was not rendered\n");
            exit(1);
        }
        event->type = phase % 2 == 0 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        event->button.windowID = window_id;
        event->button.button = SDL_BUTTON_LEFT;
        event->button.down = phase % 2 == 0;
        event->button.x = phase < 20 ? 100 : 250;
        event->button.y = phase < 20 ? 520 : 465;
    } else if (phase < 36) {
        if (!saw_percent_result) {
            fprintf(stderr, "percent result was not rendered\n");
            exit(1);
        }
        static const float xs[] = {60, 160, 250, 250, 350, 160, 250};
        static const float ys[] = {250, 410, 520, 410, 465, 410, 465};
        int click = (phase - 22) / 2;
        event->type = phase % 2 == 0 ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        event->button.windowID = window_id;
        event->button.button = SDL_BUTTON_LEFT;
        event->button.down = phase % 2 == 0;
        event->button.x = xs[click];
        event->button.y = ys[click];
    } else {
        if (!saw_power_result) {
            fprintf(stderr, "power result was not rendered\n");
            exit(1);
        }
        event->type = SDL_EVENT_QUIT;
    }
    phase++;
    return true;
}
