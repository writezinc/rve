#include <stddef.h>

void *__real_malloc(size_t size);
static int remaining;
static int triggered;

int fault_arm(int nth) {
    remaining = nth;
    triggered = 0;
    return 0;
}

int fault_triggered(void) { return triggered; }

void *__wrap_malloc(size_t size) {
    if (remaining > 0 && --remaining == 0) {
        triggered = 1;
        return NULL;
    }
    return __real_malloc(size);
}
