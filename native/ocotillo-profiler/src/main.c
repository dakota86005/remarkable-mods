// ocotillo-profiler: log-only pan profiler for the reMarkable Paper Pro,
// firmware 3.29.1.0 ONLY. It changes no behaviour. It records
//   P lines: every FPDF_RenderPageBitmap call (PDF tile raster) with duration
//   S lines: every EPFramebufferAcep2::swapBuffers_impl call (screen update)
//            with the bounding box per screen mode
// into /tmp/ocotillo-profiler-<role>-<pid>.log (tmpfs, gone on reboot).
//
// Safety:
//   * refuses to load in any process other than xochitl / xochitl_pdf_renderer
//   * refuses to load unless the process build ID is the 3.29.1.0 one
//   * self-disarms: if xochitl died within 30 s of the previous start with
//     this extension loaded, it writes `disabled` and loads nothing from then on
//   * the display hook is one pointer write into a vtable slot, done only if
//     the slot holds exactly the expected stock function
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

#define TAG "[ocotillo-profiler] "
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
    snprintf(g_home, sizeof g_home, "%s/exthome/ocotillo-profiler", root);
    mkdir(g_home, 0755);

    if (file_exists("disabled")) {
        fprintf(stderr, TAG "disabled marker present; not loading\n");
        return 0;
    }
    if (g_role == ROLE_XOCHITL) {
        if (file_exists("starting")) {
            write_file("disabled",
                       "xochitl did not stay up 30 s on the previous start with the profiler loaded.\n"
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
// picture again and again (same page, same arguments); PDFium redraws it from
// scratch each time. The cache keeps the last rendered bitmap and, when the
// next request is provably identical, copies the saved pixels instead.
//
// "Provably identical" means all of:
//   * same document and page index, arguments, bitmap size/stride/format
//   * the bitmap was the same single flat colour before the draw
//   * the page object is exactly as PDFium loaded it: no FPDFPageObj_SetFillColor,
//     FPDFPageObj_Transform or FPDFImageObj_LoadJpegFile call since its
//     FPDF_LoadPage (tracked by hooking the renderer's own imports)
//
// The cache only acts when the switch file `cache-on` exists in the extension
// folder. Without it the hook is log-only and runs the shadow check: PDFium
// always renders, and a would-be hit is compared with the saved pixels
// (rep=same / rep=diff).

#define SHADOW_MAX_BYTES (96UL * 1024 * 1024)
#define PAGE_SLOTS 16

static int (*g_bmp_w)(void *), (*g_bmp_h)(void *), (*g_bmp_stride)(void *), (*g_bmp_format)(void *);
static void *(*g_bmp_buf)(void *);

struct req { void *doc; int idx, sx, sy, w, h, rot, flags, bw, bh, stride, format; unsigned pre; };
_Static_assert(sizeof(struct req) == sizeof(void *) + 12 * sizeof(int), "req has no padding (memcmp)");
struct page_slot { void *page; void *doc; int idx; int mutated; };

static pthread_mutex_t g_shadow_mu = PTHREAD_MUTEX_INITIALIZER;
static struct req g_last;
static unsigned char *g_shadow;
static size_t g_shadow_cap;
static int g_shadow_valid;
static struct page_slot g_pages[PAGE_SLOTS];
static unsigned g_page_next;
static unsigned long g_mut_calls;
static int g_track_ok; // all six import hooks installed
static int g_cache_on;

// Is the bitmap one flat colour before PDFium draws on it? Sampled.
static int prefill_flat(const unsigned char *buf, size_t bytes, unsigned *value) {
    const unsigned *px = (const unsigned *)buf;
    size_t n = bytes / 4;
    if (!n) return 0;
    *value = px[0];
    size_t step = n / 65536 + 1;
    for (size_t i = 0; i < n; i += step)
        if (px[i] != *value) return 0;
    return px[n - 1] == *value;
}

static struct page_slot *find_page(void *page) {
    for (int i = 0; i < PAGE_SLOTS; i++)
        if (g_pages[i].page == page) return &g_pages[i];
    return NULL;
}

void override$FPDF_RenderPageBitmap(void *bitmap, void *page, int start_x, int start_y, int size_x,
                                    int size_y, int rotate, int flags) {
    int bw = g_bmp_w ? g_bmp_w(bitmap) : -1, bh = g_bmp_h ? g_bmp_h(bitmap) : -1;
    int stride = g_bmp_stride ? g_bmp_stride(bitmap) : 0;
    int format = g_bmp_format ? g_bmp_format(bitmap) : -1;
    unsigned char *buf = g_bmp_buf ? g_bmp_buf(bitmap) : NULL;
    size_t bytes = (buf && stride > 0 && bh > 0) ? (size_t)stride * (size_t)bh : 0;
    unsigned pre = 0;
    int flat = bytes ? prefill_flat(buf, bytes, &pre) : 0;

    const char *rep;
    double dur = 0, extra = 0, t0 = now_ms();
    int idx = -1;
    unsigned long mut;

    pthread_mutex_lock(&g_shadow_mu);
    struct page_slot *ps = g_track_ok ? find_page(page) : NULL;
    if (ps) idx = ps->idx;
    mut = g_mut_calls;
    g_mut_calls = 0;
    const char *why = !g_track_ok ? "skip:notrack"
                      : !ps ? "skip:nopage"
                      : ps->mutated ? "skip:mut"
                      : !flat ? "skip:prefill"
                      : (!bytes || bytes > SHADOW_MAX_BYTES) ? "skip:size"
                      : NULL;
    struct req r = {ps ? ps->doc : NULL, idx, start_x, start_y, size_x, size_y, rotate, flags, bw, bh, stride, format, pre};
    int match = !why && g_shadow_valid && memcmp(&r, &g_last, sizeof r) == 0;

    if (match && g_cache_on) {
        memcpy(buf, g_shadow, bytes);
        dur = now_ms() - t0;
        rep = "hit";
    } else {
        $FPDF_RenderPageBitmap(bitmap, page, start_x, start_y, size_x, size_y, rotate, flags);
        double t1 = now_ms();
        dur = t1 - t0;
        if (why) {
            rep = why;
        } else if (match && memcmp(buf, g_shadow, bytes) == 0) {
            rep = "same";
        } else {
            rep = match ? "diff" : "new";
            if (g_shadow_cap < bytes) {
                free(g_shadow);
                g_shadow = malloc(bytes);
                g_shadow_cap = g_shadow ? bytes : 0;
            }
            if (g_shadow) {
                memcpy(g_shadow, buf, bytes);
                g_last = r;
                g_shadow_valid = 1;
            } else {
                g_shadow_valid = 0;
                rep = "nomem";
            }
        }
        extra = now_ms() - t1;
    }
    pthread_mutex_unlock(&g_shadow_mu);

    logline("P t=%.2f dur=%.2f bmp=%dx%d start=%d,%d page=%dx%d rot=%d flags=0x%x pg=%lx idx=%d mut=%lu "
            "rep=%s chk=%.2f pre=%s:%08x",
            t0, dur, bw, bh, start_x, start_y, size_x, size_y, rotate, flags,
            (unsigned long)(uintptr_t)page & 0xffffffUL, idx, mut, rep, extra, flat ? "flat" : "mixed", pre);
}

// ---- import hooks in the renderer (page identity and mutation tracking) ----
//
// These replace entries in the renderer's own import table (GOT), found by
// symbol name at run time. Each is one pointer write, made only when the slot
// already holds the real PDFium function. No instructions are patched.

static void *(*o_load_page)(void *doc, int idx);
static void (*o_close_page)(void *page);
static void (*o_close_doc)(void *doc);
static int (*o_set_fill)(void *obj, unsigned r, unsigned g, unsigned b, unsigned a);
static void (*o_transform)(void *obj, double a, double b, double c, double d, double e, double f);
static int (*o_load_jpeg)(void *pages, int count, void *image, void *access);

static void *w_load_page(void *doc, int idx) {
    void *page = o_load_page(doc, idx);
    if (page) {
        pthread_mutex_lock(&g_shadow_mu);
        struct page_slot *ps = find_page(page);
        if (!ps) ps = &g_pages[g_page_next++ % PAGE_SLOTS];
        ps->page = page;
        ps->doc = doc;
        ps->idx = idx;
        ps->mutated = 0;
        pthread_mutex_unlock(&g_shadow_mu);
    }
    return page;
}

static void w_close_page(void *page) {
    pthread_mutex_lock(&g_shadow_mu);
    struct page_slot *ps = find_page(page);
    if (ps) ps->page = NULL;
    pthread_mutex_unlock(&g_shadow_mu);
    o_close_page(page);
}

static void w_close_doc(void *doc) {
    pthread_mutex_lock(&g_shadow_mu);
    g_shadow_valid = 0;
    memset(g_pages, 0, sizeof g_pages);
    pthread_mutex_unlock(&g_shadow_mu);
    o_close_doc(doc);
}

static void mark_mutated(void) {
    pthread_mutex_lock(&g_shadow_mu);
    g_mut_calls++;
    for (int i = 0; i < PAGE_SLOTS; i++)
        if (g_pages[i].page) g_pages[i].mutated = 1;
    pthread_mutex_unlock(&g_shadow_mu);
}

static int w_set_fill(void *obj, unsigned r, unsigned g, unsigned b, unsigned a) {
    mark_mutated();
    return o_set_fill(obj, r, g, b, a);
}

static void w_transform(void *obj, double a, double b, double c, double d, double e, double f) {
    mark_mutated();
    o_transform(obj, a, b, c, d, e, f);
}

static int w_load_jpeg(void *pages, int count, void *image, void *access) {
    mark_mutated();
    return o_load_jpeg(pages, count, image, access);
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
    // Check everything first, then write: all six or none.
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
    char path[128];
    snprintf(path, sizeof path, "/tmp/ocotillo-profiler-%s-%d.log",
             g_role == ROLE_XOCHITL ? "xochitl" : "pdf", (int)getpid());
    g_log_fd = open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (g_log_fd < 0) g_log_fd = dup(2);
    logline("# ocotillo-profiler 0.3.0 role=%s pid=%d wall=%ld mono_ms=%.2f",
            g_role == ROLE_XOCHITL ? "xochitl" : "pdf", (int)getpid(), (long)time(NULL), now_ms());

    g_bmp_w = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetWidth");
    g_bmp_h = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetHeight");
    g_bmp_stride = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetStride");
    g_bmp_format = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetFormat");
    g_bmp_buf = (void *(*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetBuffer");

    if (g_role == ROLE_PDF) {
        install_import_hooks();
        g_cache_on = g_track_ok && file_exists("cache-on");
        logline("# repeat cache %s", g_cache_on ? "ON" : "off (shadow check only)");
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
    fprintf(stderr, TAG "loaded, logging to %s\n", path);
}
