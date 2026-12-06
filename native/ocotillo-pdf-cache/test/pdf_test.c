// Stand-in for xochitl_pdf_renderer: renders tiles of a tiny PDF through the
// tablet's own libpdfium from two threads, so the xovi hook and the profiler's
// logging are exercised off the tablet.
#include <pthread.h>
#include <stdio.h>
#include <string.h>
void FPDF_InitLibrary(void);
void *FPDF_LoadMemDocument(const void *, int, const char *);
void *FPDF_LoadPage(void *, int);
void *FPDFBitmap_Create(int, int, int);
void FPDFBitmap_FillRect(void *, int, int, int, int, unsigned long);
void FPDF_RenderPageBitmap(void *, void *, int, int, int, int, int, int);
void *FPDFBitmap_GetBuffer(void *);
unsigned long FPDF_GetLastError(void);
static const char *PDF =
    "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    "2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>endobj\n"
    "4 0 obj<</Length 44>>stream\n0 0 0 rg 100 100 300 400 re f 0 0 m 612 792 l S\nendstream endobj\n"
    "trailer<</Root 1 0 R>>\n%%EOF\n";
static void *page;
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static void *worker(void *arg) {
    long id = (long)arg;
    for (int i = 0; i < 6; i++) {
        void *bmp = FPDFBitmap_Create(810, 1080, 0);
        FPDFBitmap_FillRect(bmp, 0, 0, 810, 1080, 0xFFFFFFFF);
        pthread_mutex_lock(&mu); // pdfium itself is single-threaded
        FPDF_RenderPageBitmap(bmp, page, -(int)id * 810, -(i / 2) * 100, 1620, 2160, 0, 0);
        pthread_mutex_unlock(&mu);
        unsigned char *px = FPDFBitmap_GetBuffer(bmp);
        long dark = 0;
        for (int k = 0; k < 810 * 1080 * 4; k += 4) dark += px[k] < 128;
        printf("thread %ld tile %d dark_pixels=%ld\n", id, i, dark);
    }
    return 0;
}
int main(void) {
    FPDF_InitLibrary();
    void *doc = FPDF_LoadMemDocument(PDF, strlen(PDF), 0);
    if (!doc) { printf("load failed %lu\n", FPDF_GetLastError()); return 1; }
    page = FPDF_LoadPage(doc, 0);
    if (!page) { printf("page failed\n"); return 1; }
    pthread_t a, b;
    pthread_create(&a, 0, worker, (void *)0L);
    pthread_create(&b, 0, worker, (void *)1L);
    pthread_join(a, 0); pthread_join(b, 0);
    // Identical consecutive requests: expect rep=new, same, same; then a
    // different prefill colour with the same arguments: expect rep=diff.
    for (int i = 0; i < 4; i++) {
        void *bmp = FPDFBitmap_Create(810, 1080, 0);
        FPDFBitmap_FillRect(bmp, 0, 0, 810, 1080, i == 3 ? 0xFFEEEEEE : 0xFFFFFFFF);
        FPDF_RenderPageBitmap(bmp, page, 0, -300, 1620, 2160, 0, 0);
    }
    return 0;
}
