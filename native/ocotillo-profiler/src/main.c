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
// Besides timing, the hook runs a "shadow" repeat check: it keeps a copy of
// the last rendered bitmap. When the next request has identical arguments it
// still lets PDFium render (behaviour is unchanged), then compares the fresh
// pixels with the copy and logs rep=same or rep=diff. That measures, on the
// tablet, whether a cache that skips identical requests would be correct.

#define SHADOW_MAX_BYTES (96UL * 1024 * 1024)

static int (*g_bmp_w)(void *), (*g_bmp_h)(void *), (*g_bmp_stride)(void *);
static void *(*g_bmp_buf)(void *);

struct req { void *page; int sx, sy, w, h, rot, flags, bw, bh, stride; };
static pthread_mutex_t g_shadow_mu = PTHREAD_MUTEX_INITIALIZER;
static struct req g_last;
static unsigned char *g_shadow;
static size_t g_shadow_cap;
static int g_shadow_valid;

// Is the bitmap one flat colour before PDFium draws on it? Sampled, cheap.
static const char *prefill(const unsigned char *buf, size_t bytes, unsigned *value) {
    const unsigned *px = (const unsigned *)buf;
    size_t n = bytes / 4;
    if (!n) return "none";
    *value = px[0];
    size_t step = n / 2048 + 1;
    for (size_t i = 0; i < n; i += step)
        if (px[i] != *value) return "mixed";
    return px[n - 1] == *value ? "flat" : "mixed";
}

void override$FPDF_RenderPageBitmap(void *bitmap, void *page, int start_x, int start_y, int size_x,
                                    int size_y, int rotate, int flags) {
    int bw = g_bmp_w ? g_bmp_w(bitmap) : -1, bh = g_bmp_h ? g_bmp_h(bitmap) : -1;
    int stride = g_bmp_stride ? g_bmp_stride(bitmap) : 0;
    unsigned char *buf = g_bmp_buf ? g_bmp_buf(bitmap) : NULL;
    size_t bytes = (buf && stride > 0 && bh > 0) ? (size_t)stride * (size_t)bh : 0;
    unsigned pre_value = 0;
    const char *pre = bytes ? prefill(buf, bytes, &pre_value) : "none";

    double t0 = now_ms();
    $FPDF_RenderPageBitmap(bitmap, page, start_x, start_y, size_x, size_y, rotate, flags);
    double t1 = now_ms();

    const char *rep = "off";
    double extra = 0;
    if (bytes && bytes <= SHADOW_MAX_BYTES) {
        struct req r = {page, start_x, start_y, size_x, size_y, rotate, flags, bw, bh, stride};
        pthread_mutex_lock(&g_shadow_mu);
        double c0 = now_ms();
        int match = g_shadow_valid && memcmp(&r, &g_last, sizeof r) == 0;
        if (match && memcmp(buf, g_shadow, bytes) == 0) {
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
        extra = now_ms() - c0;
        pthread_mutex_unlock(&g_shadow_mu);
    }
    logline("P t=%.2f dur=%.2f bmp=%dx%d start=%d,%d page=%dx%d rot=%d flags=0x%x pg=%lx rep=%s chk=%.2f "
            "pre=%s:%08x",
            t0, t1 - t0, bw, bh, start_x, start_y, size_x, size_y, rotate, flags,
            (unsigned long)(uintptr_t)page & 0xffffffUL, rep, extra, pre, pre_value);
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
    logline("# ocotillo-profiler 0.2.0 role=%s pid=%d wall=%ld mono_ms=%.2f",
            g_role == ROLE_XOCHITL ? "xochitl" : "pdf", (int)getpid(), (long)time(NULL), now_ms());

    g_bmp_w = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetWidth");
    g_bmp_h = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetHeight");
    g_bmp_stride = (int (*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetStride");
    g_bmp_buf = (void *(*)(void *))dlsym(RTLD_DEFAULT, "FPDFBitmap_GetBuffer");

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
