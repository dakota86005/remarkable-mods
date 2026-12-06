// Stand-in for xochitl's display path: a read-only "vtable" whose slot holds a
// fake swapBuffers_impl, plus fake QRegion accessors under Qt's real symbol
// names. Proves the slot check, the pointer swap, argument pass-through and
// the log line format off the tablet.
#include <stdio.h>
#include <unistd.h>
typedef struct { int x1, y1, x2, y2; } qrect;
typedef struct { qrect *d; } region; // 8 bytes, like QRegion's d-pointer
_Bool region_is_empty(const region *r) __asm__("_ZNK7QRegion7isEmptyEv");
qrect region_bounds(const region *r) __asm__("_ZNK7QRegion12boundingRectEv");
_Bool region_is_empty(const region *r) { return r->d == 0; }
qrect region_bounds(const region *r) { return r->d ? *r->d : (qrect){0, 0, -1, -1}; }
unsigned long fake_impl(void *self, const region *area, const region *map, unsigned flags) {
    printf("impl called self=%p flags=%u area_x2=%d map5_empty=%d\n", self, flags, area->d->x2, map[5].d == 0);
    return 0xabcdef12345UL + flags;
}
typedef unsigned long (*fn)(void *, const region *, const region *, unsigned);
fn const fake_vtable[25] = {[23] = fake_impl};
int main(void) {
    static qrect full = {0, 0, 1619, 2159}, tile = {0, 540, 809, 1619};
    region area = {&full};
    region map[7] = {{0}, {0}, {&tile}, {0}, {&full}, {0}, {0}};
    fn const *volatile vt = fake_vtable;
    for (unsigned i = 0; i < 3; i++) {
        unsigned long r = vt[23]((void *)0x1234, &area, map, i);
        printf("returned %#lx via %s\n", r, vt[23] == fake_impl ? "STOCK" : "WRAPPER");
    }
    return 0;
}
