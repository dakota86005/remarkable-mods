// ocotillo-pdf-cache: native half of Ocotillo Smooth Pan for the reMarkable
// Paper Pro, firmware 3.29.1.0 ONLY. A plain C xovi extension.
//
// In xochitl_pdf_renderer it is a repeat cache: xochitl asks for the identical
// PDF picture again and again while a page is panned, and this serves provable
// repeats from memory instead of letting PDFium redraw them (see "PDF hook").
// On by default; the file `cache-off` in the extension folder turns it off.
//
// With the file `profile-on` it is also the pan profiler it grew out of:
//   P lines: every FPDF_RenderPageBitmap call with duration and cache outcome
//   S lines: every EPFramebufferAcep2::swapBuffers_impl call (screen update)
//            with the bounding box per screen mode
// into /tmp/ocotillo-pdf-cache-<role>-<pid>.log (tmpfs, gone on reboot).
// Without `profile-on` nothing is logged and xochitl itself is not touched at
// all: the extension declines to load there.
//
// Safety:
//   * refuses to load in any process other than xochitl / xochitl_pdf_renderer
//   * refuses to load unless the process build ID is the 3.29.1.0 one
//   * every hook is a pointer write made only when the slot holds exactly the
//     expected stock function; no instructions are patched by us
//   * the cache checks itself against PDFium and turns itself off for good on
//     the first mismatch (marker file `cache-mismatch`)
//   * profiling only: if xochitl died within 30 s of the previous start with
//     the display hook loaded, it writes `disabled` and loads nothing from then on
#define _GNU_SOURCE
#include <dlfcn.h>
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <link.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "xovi.h"

#define TAG "[ocotillo-pdf-cache] "
#define MAX_LINES 50000
#define HEALTHY_AFTER_SECONDS 30

// ---- firmware 3.29.1.0 constants (see README for how they were derived) ----
#ifndef OCO_XOCHITL_BUILD_ID
#define OCO_XOCHITL_BUILD_ID "7f2e34d38baf3ace1117a5ac3a9c18313d660a13"
#endif
#ifndef OCO_PDF_BUILD_ID
#define OCO_PDF_BUILD_ID "0a05c8044afba6c6ab76531e2989e1edf566759c"
#endif
// Virtual address (before load bias) of vtable slot 23 of EPFramebufferAcep2
// inside xochitl, and of the function that slot must hold.
#ifndef OCO_SWAP_SLOT_VA
#define OCO_SWAP_SLOT_VA 0x1800b68UL
#endif
#ifndef OCO_SWAP_IMPL_VA
#define OCO_SWAP_IMPL_VA 0x86a9f0UL
#endif
#define SCREEN_MODE_COUNT 7

enum role { ROLE_NONE, ROLE_XOCHITL, ROLE_PDF };

static enum role g_role = ROLE_NONE;
static uintptr_t g_base;
static int g_log_fd = -1;
static atomic_int g_lines;
static char g_home[256];
static int g_profile; // `profile-on` present: log P/S lines, hook the display

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

static void logline(const char *fmt, ...) {
    if (g_log_fd < 0) return;
    if (atomic_fetch_add(&g_lines, 1) >= MAX_LINES) return;
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf - 1, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof buf - 2) n = sizeof buf - 2;
    buf[n++] = '\n';
    // One write() per line on an O_APPEND fd: lines never interleave.
    ssize_t r = write(g_log_fd, buf, n);
    (void)r;
}

// ---- identity checks -------------------------------------------------------

struct bid_ctx { char hex[64]; uintptr_t base; int done; };

static int bid_cb(struct dl_phdr_info *info, size_t size, void *data) {
    (void)size;
    struct bid_ctx *c = data;
    if (c->done) return 1;
    c->done = 1; // first entry is the main program
    c->base = info->dlpi_addr;
    for (int i = 0; i < info->dlpi_phnum; i++) {
        const ElfW(Phdr) *ph = &info->dlpi_phdr[i];
        if (ph->p_type != PT_NOTE) continue;
        const uint8_t *p = (const uint8_t *)(info->dlpi_addr + ph->p_vaddr);
        const uint8_t *end = p + ph->p_memsz;
        while (p + sizeof(ElfW(Nhdr)) <= end) {
            const ElfW(Nhdr) *nh = (const ElfW(Nhdr) *)p;
            const uint8_t *name = p + sizeof *nh;
            const uint8_t *desc = name + ((nh->n_namesz + 3) & ~3u);
            if (desc + nh->n_descsz > end) break;
            if (nh->n_type == NT_GNU_BUILD_ID && nh->n_namesz == 4 &&
                memcmp(name, "GNU", 4) == 0 && nh->n_descsz <= 30) {
                for (unsigned k = 0; k < nh->n_descsz; k++)
                    sprintf(c->hex + 2 * k, "%02x", desc[k]);
                return 1;
            }
            p = desc + ((nh->n_descsz + 3) & ~3u);
        }
    }
    return 1;
}

static enum role detect_role(void) {
    char exe[256];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (n <= 0) return ROLE_NONE;
    exe[n] = 0;
    const char *b = strrchr(exe, '/');
    b = b ? b + 1 : exe;
    if (strcmp(b, "xochitl") == 0) return ROLE_XOCHITL;
    if (strcmp(b, "xochitl_pdf_renderer") == 0) return ROLE_PDF;
    return ROLE_NONE;
}

static int file_exists(const char *name) {
    char p[320];
    snprintf(p, sizeof p, "%s/%s", g_home, name);
    return access(p, F_OK) == 0;
}

static int write_file(const char *name, const char *text) {
    char p[320];
    snprintf(p, sizeof p, "%s/%s", g_home, name);
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return -1;
    ssize_t r = write(fd, text, strlen(text));
    close(fd);
    return r < 0 ? -1 : 0;
}

// Called by xovi right after dlopen, before anything is hooked. Returning 0
// makes xovi skip this extension completely.
char _xovi_shouldLoad(void) {
    g_role = detect_role();
    if (g_role == ROLE_NONE) return 0;

    struct bid_ctx c;
    memset(&c, 0, sizeof c);
    dl_iterate_phdr(bid_cb, &c);
    const char *want = g_role == ROLE_XOCHITL ? OCO_XOCHITL_BUILD_ID : OCO_PDF_BUILD_ID;
    if (strcmp(c.hex, want) != 0) {
        fprintf(stderr, TAG "build id %s is not 3.29.1.0 (%s); not loading\n", c.hex, want);
        return 0;
    }
    g_base = c.base;

    const char *root = getenv("XOVI_ROOT");
    if (!root || !*root) root = "/home/root/xovi";
    snprintf(g_home, sizeof g_home, "%s/exthome/ocotillo-pdf-cache", root);
    mkdir(g_home, 0755);

    if (file_exists("disabled")) {
        fprintf(stderr, TAG "disabled marker present; not loading\n");
        return 0;
    }
    g_profile = file_exists("profile-on");
    if (g_role == ROLE_XOCHITL) {
        if (!g_profile) return 0; // nothing to do in xochitl unless profiling
        if (file_exists("starting")) {
            write_file("disabled",
                       "xochitl did not stay up 30 s on the previous start with profiling on.\n"
                       "Remove this file and `starting` to re-arm.\n");
            fprintf(stderr, TAG "previous start never became healthy; disarmed\n");
            return 0;
        }
        if (write_file("starting", "1\n") != 0) {
            fprintf(stderr, TAG "cannot write start marker in %s; not loading\n", g_home);
            return 0; // fail closed: no marker, no self-disarm, so no hooks
        }
    }
    return 1;
}

// ---- display hook ----------------------------------------------------------

typedef struct { int x1, y1, x2, y2; } qrect; // QRect: inclusive corners
typedef unsigned long (*swap_impl_fn)(void *self, const void *region, const void *modemap, unsigned flags);
typedef _Bool (*region_is_empty_fn)(const void *region);
typedef qrect (*region_bounds_fn)(const void *region);

static swap_impl_fn g_orig_swap;
static region_is_empty_fn g_region_is_empty;
static region_bounds_fn g_region_bounds;

static unsigned long swap_wrapper(void *self, const void *region, const void *modemap, unsigned flags) {
    char modes[256];
    int off = 0;
    modes[0] = 0;
    // EPScreenModeMap starts with one QRegion (8 bytes each) per screen mode.
    for (int m = 0; m < SCREEN_MODE_COUNT && off < (int)sizeof modes - 48; m++) {
        const void *r = (const char *)modemap + 8 * m;
        if (g_region_is_empty(r)) continue;
        qrect b = g_region_bounds(r);
        off += snprintf(modes + off, sizeof modes - off, " m%d=%d,%d,%dx%d", m, b.x1, b.y1,
                        b.x2 - b.x1 + 1, b.y2 - b.y1 + 1);
    }
    qrect a = g_region_bounds(region);
    double t0 = now_ms();
    unsigned long ret = g_orig_swap(self, region, modemap, flags);
    double t1 = now_ms();
    logline("S t=%.2f call=%.2f flags=0x%x area=%d,%d,%dx%d%s", t0, t1 - t0, flags, a.x1, a.y1,
            a.x2 - a.x1 + 1, a.y2 - a.y1 + 1, modes);
    return ret;
}

static void install_display_hook(void) {
    g_region_is_empty = (region_is_empty_fn)dlsym(RTLD_DEFAULT, "_ZNK7QRegion7isEmptyEv");
    g_region_bounds = (region_bounds_fn)dlsym(RTLD_DEFAULT, "_ZNK7QRegion12boundingRectEv");
    if (!g_region_is_empty || !g_region_bounds) {
        logline("# display hook skipped: QRegion symbols not found");
        return;
    }
    uintptr_t *slot = (uintptr_t *)(g_base + OCO_SWAP_SLOT_VA);
    uintptr_t expect = g_base + OCO_SWAP_IMPL_VA;
    if (*slot != expect) {
        logline("# display hook skipped: slot holds %#lx, expected %#lx", (unsigned long)*slot,
                (unsigned long)expect);
        return;
    }
    long ps = sysconf(_SC_PAGESIZE);
    void *page = (void *)((uintptr_t)slot & ~(uintptr_t)(ps - 1));
    g_orig_swap = (swap_impl_fn)expect;
    if (mprotect(page, ps, PROT_READ | PROT_WRITE) != 0) {
        logline("# display hook skipped: mprotect rw failed errno=%d", errno);
        return;
    }
    __atomic_store_n(slot, (uintptr_t)swap_wrapper, __ATOMIC_SEQ_CST);
    mprotect(page, ps, PROT_READ);
    logline("# display hook installed");
}

// ---- PDF hook --------------------------------------------------------------
//
// Timing plus the repeat cache. xochitl asks the renderer for the identical
// picture again and again; PDFium redraws it from scratch each time. The cache
// keeps the last two rendered bitmaps and, when a request is provably
// identical to a saved one, copies the saved pixels instead.
//
// The stock renderer edits the page before every draw (tablet run 5):
//   * FPDFPageObj_SetFillColor(obj, 0, 0, 0, alpha) on a list of objects
//   * after the first draw of a two-layer page, FPDFPageObj_Transform(obj,
//     1,0,0,1, 0, +1e6) on some objects, a second draw on a transparent
//     bitmap, then the same call with -1e6 to move them back
//   * FPDFImageObj_LoadJpegFile right after FPDF_LoadPage for some images
// So "the page was edited" cannot simply disable the cache. Instead every
// edit is tracked per object and folded into a fingerprint of the page's
// state, and the fingerprint is part of the cache key:
//   * fill: the last colour set (setting the same colour again changes nothing)
//   * move: only the exact +1e6 / -1e6 pair above is understood. State is
//     "moved away or not" plus "has ever been moved": in 32-bit floats the
//     first round trip may round a coordinate to 1/16, every later round trip
//     is exact. Any other transform poisons the page until it is reloaded.
//   * jpeg: each call bumps a global counter that is part of every key
//   * an edit to an object the tracker has not seen poisons every loaded page
// Objects are tied to their page by also watching FPDFPage_GetObject and
// FPDFFormObj_GetObject.
//
// "Provably identical" = same document, page index, arguments, bitmap
// size/stride/format, same flat colour in the bitmap before the draw, same
// page fingerprint, same jpeg counter.
//
// The cache only acts when the switch file `cache-on` exists. Even then the
// first CACHE_WARMUP matches and every CACHE_SPOT-th one after are drawn by
// PDFium anyway and compared; one mismatch turns the cache off for good
// (marker file `cache-mismatch`). Without the switch every match is compared
// (rep=same / rep=diff) and nothing is ever skipped.

#define ENTRY_MAX_BYTES (48UL * 1024 * 1024)
#define CACHE_ENTRIES 2
#define CACHE_WARMUP 8
#define CACHE_SPOT 16
#define PAGE_SLOTS 16

static int (*g_bmp_w)(void *), (*g_bmp_h)(void *), (*g_bmp_stride)(void *), (*g_bmp_format)(void *);
static void *(*g_bmp_buf)(void *);

struct req {
    void *doc;
    uint64_t fp[2];
    uint64_t jpeg;
    int idx, sx, sy, w, h, rot, flags, bw, bh, stride, format;
    unsigned pre;
};
_Static_assert(sizeof(struct req) == sizeof(void *) + 3 * sizeof(uint64_t) + 12 * sizeof(int),
               "req has no padding (memcmp)");

struct page_slot { void *page; void *doc; int idx; int poisoned; uint64_t fp[2]; };

// Per-object edit state. All zero = exactly as PDFium loaded it.
// `id` names the object by its place in the page (index, or parent form and
// index), so the fingerprint is the same after the page is closed and loaded
// again even though PDFium hands out new pointers.
struct obj_ent {
    void *obj;
    uint64_t id;
    int slot;            // index into g_pages
    unsigned char has_fill, away, moved;
    unsigned rgba;
};

struct cache_ent { struct req key; unsigned char *px; size_t cap; int valid; unsigned long stamp; };

static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static struct cache_ent g_cache[CACHE_ENTRIES];
static unsigned long g_stamp;
static struct page_slot g_pages[PAGE_SLOTS];
static unsigned g_page_next;
static struct obj_ent *g_objs; // open addressing, power-of-two capacity
static size_t g_obj_cap, g_obj_n;
static uint64_t g_jpeg_calls;
static unsigned long g_mut_fill, g_mut_move, g_mut_jpeg; // since the previous draw
static int g_track_ok; // all import hooks installed
static int g_cache_on;
static unsigned long g_verified, g_hits;

static uint64_t mix64(uint64_t x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

// Contribution of one object's state to its page fingerprint. Untouched = 0.
static void obj_hash(const struct obj_ent *e, uint64_t out[2]) {
    if (!e->has_fill && !e->away && !e->moved) { out[0] = out[1] = 0; return; }
    uint64_t s = ((uint64_t)e->rgba << 8) | (uint64_t)(e->has_fill | e->away << 1 | e->moved << 2);
    uint64_t a = mix64(e->id ^ mix64(s));
    out[0] = a;
    out[1] = mix64(a ^ 0x6f636f74696c6c6fULL ^ s);
}

static struct obj_ent *obj_find(void *obj) {
    if (!g_obj_cap) return NULL;
    size_t m = g_obj_cap - 1, i = (size_t)mix64((uint64_t)(uintptr_t)obj) & m;
    while (g_objs[i].obj) {
        if (g_objs[i].obj == obj) return &g_objs[i];
        i = (i + 1) & m;
    }
    return NULL;
}

static void obj_place(struct obj_ent *tab, size_t cap, const struct obj_ent *e) {
    size_t m = cap - 1, i = (size_t)mix64((uint64_t)(uintptr_t)e->obj) & m;
    while (tab[i].obj) i = (i + 1) & m;
    tab[i] = *e;
}

// Rebuild the table at `cap`, dropping the objects of page slot `drop` (-1: none).
static int obj_rebuild(size_t cap, int drop) {
    struct obj_ent *nt = calloc(cap, sizeof *nt);
    if (!nt) return -1;
    size_t n = 0;
    for (size_t i = 0; i < g_obj_cap; i++)
        if (g_objs[i].obj && g_objs[i].slot != drop) { obj_place(nt, cap, &g_objs[i]); n++; }
    free(g_objs);
    g_objs = nt;
    g_obj_cap = cap;
    g_obj_n = n;
    return 0;
}

static void poison_all(void) {
    for (int i = 0; i < PAGE_SLOTS; i++)
        if (g_pages[i].page) g_pages[i].poisoned = 1;
}

static void obj_note(void *obj, int slot, uint64_t id) {
    if (!obj) return;
    struct obj_ent *e = obj_find(obj);
    if (e) {
        if (e->slot != slot || e->id != id) poison_all(); // one object in two places: not understood
        return;
    }
    if ((g_obj_n + 1) * 2 > g_obj_cap && obj_rebuild(g_obj_cap ? g_obj_cap * 2 : 1024, -1) != 0) {
        g_pages[slot].poisoned = 1; // out of memory: this page cannot be tracked
        return;
    }
    struct obj_ent n = {obj, id, slot, 0, 0, 0, 0};
    obj_place(g_objs, g_obj_cap, &n);
    g_obj_n++;
}

static struct page_slot *find_page(void *page) {
    if (!page) return NULL;
    for (int i = 0; i < PAGE_SLOTS; i++)
        if (g_pages[i].page == page) return &g_pages[i];
    return NULL;
}

static void drop_slot(struct page_slot *ps) {
    int k = (int)(ps - g_pages);
    if (g_obj_cap) {
        size_t cap = 1024;
        while (cap < g_obj_cap && cap < g_obj_n * 4) cap *= 2;
        if (obj_rebuild(cap, k) != 0) {
            // Cannot rebuild: forget everything, and nothing loaded can be trusted.
            memset(g_objs, 0, g_obj_cap * sizeof *g_objs);
            g_obj_n = 0;
            poison_all();
        }
    }
    memset(ps, 0, sizeof *ps);
}

static void cache_disable(const char *why) {
    if (!g_cache_on) return;
    g_cache_on = 0;
    write_file("cache-mismatch", "A cached PDF draw did not match PDFium's own draw; the repeat cache is off.\n");
    logline("# repeat cache SELF-DISABLED: %s", why);
    fprintf(stderr, TAG "repeat cache SELF-DISABLED: %s\n", why);
}

void override$FPDF_RenderPageBitmap(void *bitmap, void *page, int start_x, int start_y, int size_x,
                                    int size_y, int rotate, int flags) {
    if (!g_cache_on && !g_profile) { // cache off and nobody measuring: stay out of the way
        $FPDF_RenderPageBitmap(bitmap, page, start_x, start_y, size_x, size_y, rotate, flags);
        return;
    }
    int bw = g_bmp_w ? g_bmp_w(bitmap) : -1, bh = g_bmp_h ? g_bmp_h(bitmap) : -1;
    int stride = g_bmp_stride ? g_bmp_stride(bitmap) : 0;
    int format = g_bmp_format ? g_bmp_format(bitmap) : -1;
    unsigned char *buf = g_bmp_buf ? g_bmp_buf(bitmap) : NULL;
    size_t bytes = (buf && stride > 0 && bh > 0) ? (size_t)stride * (size_t)bh : 0;

    const char *rep;
    double dur = 0, extra = 0, t0 = now_ms();
    int idx = -1;
    unsigned long mf, mm, mj;
    uint64_t fp0 = 0;

    pthread_mutex_lock(&g_mu);
    // The prefill scan reads the bitmap, so it is inside the lock and inside dur.
    unsigned pre = 0;
    int flat = 0;
    if (bytes) {
        const unsigned *px = (const unsigned *)buf;
        size_t n = bytes / 4, step = n / 65536 + 1;
        pre = px[0];
        flat = n > 0 && px[n - 1] == pre;
        for (size_t i = 0; flat && i < n; i += step) flat = px[i] == pre;
    }
    struct page_slot *ps = g_track_ok ? find_page(page) : NULL;
    if (ps) { idx = ps->idx; fp0 = ps->fp[0]; }
    mf = g_mut_fill; mm = g_mut_move; mj = g_mut_jpeg;
    g_mut_fill = g_mut_move = g_mut_jpeg = 0;
    const char *why = !g_track_ok ? "skip:notrack"
                      : !ps ? "skip:nopage"
                      : ps->poisoned ? "skip:poison"
                      : !flat ? "skip:prefill"
                      : (!bytes || bytes > ENTRY_MAX_BYTES) ? "skip:size"
                      : NULL;
    struct req r = {ps ? ps->doc : NULL, {ps ? ps->fp[0] : 0, ps ? ps->fp[1] : 0}, g_jpeg_calls,
                    idx, start_x, start_y, size_x, size_y, rotate, flags, bw, bh, stride, format, pre};
    struct cache_ent *hit = NULL;
    if (!why)
        for (int i = 0; i < CACHE_ENTRIES; i++)
            if (g_cache[i].valid && memcmp(&r, &g_cache[i].key, sizeof r) == 0) hit = &g_cache[i];

    int verify = hit && g_cache_on && (g_verified < CACHE_WARMUP || (g_hits + 1) % CACHE_SPOT == 0);
    if (hit && g_cache_on && !verify) {
        memcpy(buf, hit->px, bytes);
        hit->stamp = ++g_stamp;
        g_hits++;
        dur = now_ms() - t0;
        rep = "hit";
    } else {
        $FPDF_RenderPageBitmap(bitmap, page, start_x, start_y, size_x, size_y, rotate, flags);
        double t1 = now_ms();
        dur = t1 - t0;
        if (why) {
            rep = why;
        } else if (hit) {
            hit->stamp = ++g_stamp;
            if (memcmp(buf, hit->px, bytes) == 0) {
                rep = verify ? "same:verify" : "same";
                if (verify) { g_verified++; g_hits++; }
            } else {
                rep = "diff";
                memcpy(hit->px, buf, bytes);
                cache_disable("pixels differ for an identical request");
            }
        } else {
            rep = "new";
            struct cache_ent *e = &g_cache[0];
            for (int i = 1; i < CACHE_ENTRIES; i++)
                if (!g_cache[i].valid || (e->valid && g_cache[i].stamp < e->stamp)) e = &g_cache[i];
            if (e->cap < bytes) {
                free(e->px);
                e->px = malloc(bytes);
                e->cap = e->px ? bytes : 0;
            }
            if (e->px) {
                memcpy(e->px, buf, bytes);
#ifdef OCO_TEST_CORRUPT // test builds only: prove a wrong saved picture is caught
                e->px[bytes / 2] ^= 1;
#endif
                e->key = r;
                e->valid = 1;
                e->stamp = ++g_stamp;
            } else {
                e->valid = 0;
                rep = "nomem";
            }
        }
        extra = now_ms() - t1;
    }
    pthread_mutex_unlock(&g_mu);

    logline("P t=%.2f dur=%.2f bmp=%dx%d start=%d,%d page=%dx%d rot=%d flags=0x%x pg=%lx idx=%d "
            "mut=%lu/%lu/%lu fp=%08lx rep=%s chk=%.2f pre=%s:%08x",
            t0, dur, bw, bh, start_x, start_y, size_x, size_y, rotate, flags,
            (unsigned long)(uintptr_t)page & 0xffffffUL, idx, mf, mm, mj,
            (unsigned long)(fp0 & 0xffffffffUL), rep, extra, flat ? "flat" : "mixed", pre);
}

// ---- import hooks in the renderer (page identity and edit tracking) --------
//
// These replace entries in the renderer's own import table (GOT), found by
// symbol name at run time. Each is one pointer write, made only when the slot
// already holds the real PDFium function. No instructions are patched.

static void *(*o_load_page)(void *doc, int idx);
static void (*o_close_page)(void *page);
static void (*o_close_doc)(void *doc);
static void *(*o_get_obj)(void *page, int index);
static void *(*o_form_get_obj)(void *form, unsigned long index);
static int (*o_set_fill)(void *obj, unsigned r, unsigned g, unsigned b, unsigned a);
static void (*o_transform)(void *obj, double a, double b, double c, double d, double e, double f);
static int (*o_load_jpeg)(void *pages, int count, void *image, void *access);

static void *w_load_page(void *doc, int idx) {
    void *page = o_load_page(doc, idx);
    if (page) {
        pthread_mutex_lock(&g_mu);
        struct page_slot *ps = find_page(page);
        if (ps) {
            drop_slot(ps); // same handle seen again: start clean
        } else {
            ps = NULL;
            for (int i = 0; i < PAGE_SLOTS && !ps; i++)
                if (!g_pages[i].page) ps = &g_pages[i];
            if (!ps) {
                ps = &g_pages[g_page_next++ % PAGE_SLOTS];
                drop_slot(ps);
            }
        }
        ps->page = page;
        ps->doc = doc;
        ps->idx = idx;
        pthread_mutex_unlock(&g_mu);
    }
    return page;
}

static void w_close_page(void *page) {
    pthread_mutex_lock(&g_mu);
    struct page_slot *ps = find_page(page);
    if (ps) drop_slot(ps);
    pthread_mutex_unlock(&g_mu);
    o_close_page(page);
}

static void w_close_doc(void *doc) {
    pthread_mutex_lock(&g_mu);
    for (int i = 0; i < CACHE_ENTRIES; i++)
        if (g_cache[i].key.doc == doc) g_cache[i].valid = 0;
    for (int i = 0; i < PAGE_SLOTS; i++)
        if (g_pages[i].page && g_pages[i].doc == doc) drop_slot(&g_pages[i]);
    pthread_mutex_unlock(&g_mu);
    o_close_doc(doc);
}

static void *w_get_obj(void *page, int index) {
    void *obj = o_get_obj(page, index);
    pthread_mutex_lock(&g_mu);
    struct page_slot *ps = find_page(page);
    if (ps) obj_note(obj, (int)(ps - g_pages), mix64((uint64_t)(unsigned)index + 1));
    pthread_mutex_unlock(&g_mu);
    return obj;
}

static void *w_form_get_obj(void *form, unsigned long index) {
    void *obj = o_form_get_obj(form, index);
    pthread_mutex_lock(&g_mu);
    struct obj_ent *f = obj_find(form);
    if (f) obj_note(obj, f->slot, mix64(f->id ^ mix64((uint64_t)index + 0x666f726dULL)));
    pthread_mutex_unlock(&g_mu);
    return obj;
}

// Apply an edit to a tracked object and keep its page fingerprint in step.
// kind: 0 fill (v = rgba), 1 move away, 2 move back, 3 not understood.
static void obj_edit(void *obj, int kind, unsigned v) {
    struct obj_ent *e = obj_find(obj);
    if (!e) { poison_all(); return; }
    struct page_slot *ps = &g_pages[e->slot];
    uint64_t h[2];
    obj_hash(e, h);
    ps->fp[0] ^= h[0];
    ps->fp[1] ^= h[1];
    if (kind == 0) {
        e->has_fill = 1;
        e->rgba = v;
    } else if (kind == 1 && !e->away) {
        e->away = 1;
    } else if (kind == 2 && e->away) {
        e->away = 0;
        e->moved = 1;
    } else {
        ps->poisoned = 1;
    }
    obj_hash(e, h);
    ps->fp[0] ^= h[0];
    ps->fp[1] ^= h[1];
}

static int w_set_fill(void *obj, unsigned r, unsigned g, unsigned b, unsigned a) {
    int ok = o_set_fill(obj, r, g, b, a);
    pthread_mutex_lock(&g_mu);
    g_mut_fill++;
    if (ok && r < 256 && g < 256 && b < 256 && a < 256)
        obj_edit(obj, 0, r << 24 | g << 16 | b << 8 | a);
    else if (ok)
        obj_edit(obj, 3, 0);
    pthread_mutex_unlock(&g_mu);
    return ok;
}

static void w_transform(void *obj, double a, double b, double c, double d, double e, double f) {
    o_transform(obj, a, b, c, d, e, f);
    pthread_mutex_lock(&g_mu);
    g_mut_move++;
    // The stock call is (1, 0, 0, 1, 0, +-1e6): straight up by a million points.
    int shift = a == 1.0 && b == 0.0 && c == 0.0 && d == 1.0 && e == 0.0;
    obj_edit(obj, shift && f == 1000000.0 ? 1 : shift && f == -1000000.0 ? 2 : 3, 0);
    pthread_mutex_unlock(&g_mu);
}

static int w_load_jpeg(void *pages, int count, void *image, void *access) {
    int ok = o_load_jpeg(pages, count, image, access);
    pthread_mutex_lock(&g_mu);
    g_mut_jpeg++;
    g_jpeg_calls++; // part of every key: nothing saved before this can match after
    pthread_mutex_unlock(&g_mu);
    return ok;
}

struct got_hook { const char *name; void *wrapper; void **orig; uintptr_t *slot; };

struct got_ctx { struct got_hook *hooks; int n; int found; int bind_now; uintptr_t relro_lo, relro_hi; int done; };

static int got_cb(struct dl_phdr_info *info, size_t size, void *data) {
    (void)size;
    struct got_ctx *c = data;
    if (c->done) return 1;
    c->done = 1; // main program only
    uintptr_t base = info->dlpi_addr;
    const ElfW(Dyn) *dyn = NULL;
    for (int i = 0; i < info->dlpi_phnum; i++) {
        const ElfW(Phdr) *ph = &info->dlpi_phdr[i];
        if (ph->p_type == PT_DYNAMIC) dyn = (const ElfW(Dyn) *)(base + ph->p_vaddr);
        if (ph->p_type == PT_GNU_RELRO) {
            c->relro_lo = base + ph->p_vaddr;
            c->relro_hi = c->relro_lo + ph->p_memsz;
        }
    }
    if (!dyn) return 1;
    uintptr_t jmprel = 0, symtab = 0, strtab = 0;
    size_t pltrelsz = 0;
    for (; dyn->d_tag != DT_NULL; dyn++) {
        switch (dyn->d_tag) {
        case DT_JMPREL: jmprel = dyn->d_un.d_ptr; break;
        case DT_PLTRELSZ: pltrelsz = dyn->d_un.d_val; break;
        case DT_SYMTAB: symtab = dyn->d_un.d_ptr; break;
        case DT_STRTAB: strtab = dyn->d_un.d_ptr; break;
        case DT_FLAGS: if (dyn->d_un.d_val & DF_BIND_NOW) c->bind_now = 1; break;
        case DT_FLAGS_1: if (dyn->d_un.d_val & DF_1_NOW) c->bind_now = 1; break;
        }
    }
    if (!jmprel || !symtab || !strtab) return 1;
    // Depending on the glibc version these are absolute or still relative.
    if (jmprel < base) jmprel += base;
    if (symtab < base) symtab += base;
    if (strtab < base) strtab += base;
    const ElfW(Rela) *rel = (const ElfW(Rela) *)jmprel;
    const ElfW(Sym) *syms = (const ElfW(Sym) *)symtab;
    for (size_t i = 0; i < pltrelsz / sizeof *rel; i++) {
        const char *name = (const char *)strtab + syms[ELF64_R_SYM(rel[i].r_info)].st_name;
        for (int k = 0; k < c->n; k++)
            if (!c->hooks[k].slot && strcmp(name, c->hooks[k].name) == 0) {
                c->hooks[k].slot = (uintptr_t *)(base + rel[i].r_offset);
                c->found++;
            }
    }
    return 1;
}

static void install_import_hooks(void) {
    struct got_hook hooks[] = {
        {"FPDF_LoadPage", w_load_page, (void **)&o_load_page, NULL},
        {"FPDF_ClosePage", w_close_page, (void **)&o_close_page, NULL},
        {"FPDF_CloseDocument", w_close_doc, (void **)&o_close_doc, NULL},
        {"FPDFPage_GetObject", w_get_obj, (void **)&o_get_obj, NULL},
        {"FPDFFormObj_GetObject", w_form_get_obj, (void **)&o_form_get_obj, NULL},
        {"FPDFPageObj_SetFillColor", w_set_fill, (void **)&o_set_fill, NULL},
        {"FPDFPageObj_Transform", w_transform, (void **)&o_transform, NULL},
        {"FPDFImageObj_LoadJpegFile", w_load_jpeg, (void **)&o_load_jpeg, NULL},
    };
    int n = sizeof hooks / sizeof hooks[0];
    struct got_ctx c;
    memset(&c, 0, sizeof c);
    c.hooks = hooks;
    c.n = n;
    dl_iterate_phdr(got_cb, &c);
    if (c.found != n || !c.bind_now) {
        logline("# import hooks skipped: found %d of %d, bind_now=%d", c.found, n, c.bind_now);
        return;
    }
    // Check everything first, then write: all or none.
    for (int k = 0; k < n; k++) {
        void *real = dlsym(RTLD_DEFAULT, hooks[k].name);
        uintptr_t s = (uintptr_t)hooks[k].slot;
        if (!real || *hooks[k].slot != (uintptr_t)real || s < c.relro_lo || s + 8 > c.relro_hi) {
            logline("# import hooks skipped: %s slot not as expected", hooks[k].name);
            return;
        }
        *hooks[k].orig = real;
    }
    long ps = sysconf(_SC_PAGESIZE);
    uintptr_t lo = c.relro_lo & ~(uintptr_t)(ps - 1);
    size_t len = ((c.relro_hi + ps - 1) & ~(uintptr_t)(ps - 1)) - lo;
    if (mprotect((void *)lo, len, PROT_READ | PROT_WRITE) != 0) {
        logline("# import hooks skipped: mprotect rw failed errno=%d", errno);
        return;
    }
    for (int k = 0; k < n; k++) __atomic_store_n(hooks[k].slot, (uintptr_t)hooks[k].wrapper, __ATOMIC_SEQ_CST);
    mprotect((void *)lo, len, PROT_READ);
    g_track_ok = 1;
    logline("# import hooks installed (%d)", n);
}

// ---- start-up --------------------------------------------------------------

static void *healthy_thread(void *arg) {
    (void)arg;
    sleep(HEALTHY_AFTER_SECONDS);
    char p[320];
    snprintf(p, sizeof p, "%s/starting", g_home);
    unlink(p);
    logline("# healthy after %d s; start marker cleared", HEALTHY_AFTER_SECONDS);
    return NULL;
}

void _xovi_construct(void) {
    char path[128] = "(none)";
    if (g_profile) {
        snprintf(path, sizeof path, "/tmp/ocotillo-pdf-cache-%s-%d.log",
                 g_role == ROLE_XOCHITL ? "xochitl" : "pdf", (int)getpid());
        g_log_fd = open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
        if (g_log_fd < 0) g_log_fd = dup(2);
    }
    logline("# ocotillo-pdf-cache 0.2.0 role=%s pid=%d wall=%ld mono_ms=%.2f",
            g_role == ROLE_XOCHITL ? "xochitl" : "pdf", (int)getpid(), (long)time(NULL), now_ms());

    g_bmp_w = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetWidth");
    g_bmp_h = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetHeight");
    g_bmp_stride = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetStride");
    g_bmp_format = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetFormat");
    g_bmp_buf = (void *(*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetBuffer");

    const char *state = "n/a";
    if (g_role == ROLE_PDF) {
        install_import_hooks();
        int mismatch = file_exists("cache-mismatch"), off = file_exists("cache-off");
        g_cache_on = g_track_ok && !mismatch && !off;
        state = g_cache_on ? "ON" : !g_track_ok ? "off (import hooks not installed)"
                : mismatch ? "off (cache-mismatch marker present)" : "off (cache-off present)";
        logline("# repeat cache %s", state);
    }
    if (g_role == ROLE_XOCHITL) {
        install_display_hook();
        // Clear the start marker once xochitl has stayed up. All signals are
        // blocked so this thread never runs xochitl's signal handlers.
        sigset_t all, old;
        sigfillset(&all);
        pthread_sigmask(SIG_BLOCK, &all, &old);
        pthread_t th;
        pthread_attr_t at;
        pthread_attr_init(&at);
        pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
        if (pthread_create(&th, &at, healthy_thread, NULL) != 0)
            logline("# could not start healthy thread; start marker stays (will disarm next start)");
        pthread_attr_destroy(&at);
        pthread_sigmask(SIG_SETMASK, &old, NULL);
    }
    fprintf(stderr, TAG "0.2.0 loaded: repeat cache %s, log %s\n", state, path);
}
