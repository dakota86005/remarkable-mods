// Stand-in for xochitl_pdf_renderer that exercises the repeat cache through
// the tablet's own libpdfium. Prints a checksum per draw; run it without xovi,
// with xovi (shadow), and with xovi + cache-on: the checksums must be equal in
// all three, and the profiler log must show the expected rep= sequence.
// Build with -Wl,-z,relro,-z,now (the import hooks need a bound, read-only GOT).
#include <stdio.h>
#include <string.h>
void FPDF_InitLibraryWithConfig(const void *);
void *FPDF_LoadMemDocument(const void *, int, const char *);
void FPDF_CloseDocument(void *);
void *FPDF_LoadPage(void *, int);
void FPDF_ClosePage(void *);
void *FPDFBitmap_CreateEx(int, int, int, void *, int);
void FPDFBitmap_FillRect(void *, int, int, int, int, unsigned long);
void FPDFBitmap_Destroy(void *);
void FPDF_RenderPageBitmap(void *, void *, int, int, int, int, int, int);
void *FPDFBitmap_GetBuffer(void *);
int FPDFPage_CountObjects(void *);
void *FPDFPage_GetObject(void *, int);
int FPDFPageObj_SetFillColor(void *, unsigned, unsigned, unsigned, unsigned);
void FPDFPageObj_Transform(void *, double, double, double, double, double, double);
int FPDFImageObj_LoadJpegFile(void *, int, void *, void *);
int FPDFPageObj_GetFillColor(void *, unsigned *, unsigned *, unsigned *, unsigned *);
int FPDFFormObj_CountObjects(void *);
void *FPDFFormObj_GetObject(void *, unsigned long);
static const char *PDF_A =
    "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    "2 0 obj<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>endobj\n"
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>endobj\n"
    "4 0 obj<</Length 50>>stream\n0 0 0 rg 0.5 g 100.3 100.7 300 400 re f 0 0 m 612 792 l S\nendstream endobj\n"
    "5 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 6 0 R>>endobj\n"
    "6 0 obj<</Length 28>>stream\n0 0 0 rg 50 50 500 100 re f\nendstream endobj\n"
    "trailer<</Root 1 0 R>>\n%%EOF\n";
static const char *PDF_B =
    "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    "2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>endobj\n"
    "4 0 obj<</Length 28>>stream\n0 0 0 rg 300 300 200 200 re f\nendstream endobj\n"
    "trailer<</Root 1 0 R>>\n%%EOF\n";
static int n;
static void draw(const char *what, void *page, int sy, unsigned long fill) {
    enum { W = 810, H = 1080 };
    void *bmp = FPDFBitmap_CreateEx(W, H, 4, 0, 0);
    FPDFBitmap_FillRect(bmp, 0, 0, W, H, fill);
    FPDF_RenderPageBitmap(bmp, page, 0, sy, 1620, 2160, 0, 5);
    unsigned char *px = FPDFBitmap_GetBuffer(bmp);
    unsigned long long h = 1469598103934665603ULL;
    for (int k = 0; k < W * H * 4; k++) h = (h ^ px[k]) * 1099511628211ULL;
    printf("%2d %-34s %016llx\n", ++n, what, h);
    FPDFBitmap_Destroy(bmp);
}
// What the stock renderer does before each draw: every object's fill to black.
static void blacken(void *page) {
    for (int i = 0; i < FPDFPage_CountObjects(page); i++) {
        void *o = FPDFPage_GetObject(page, i);
        unsigned r, g, b, a = 255;
        FPDFPageObj_GetFillColor(o, &r, &g, &b, &a);
        FPDFPageObj_SetFillColor(o, 0, 0, 0, a);
    }
}
// The stock two-layer draw: all on white, then object 0 moved far away and
// the rest drawn on transparent, then object 0 moved back.
static void stock_pair(void *page, int sy) {
    blacken(page);
    draw("layer 1 (white)", page, sy, 0xFFFFFFFF);
    FPDFPageObj_Transform(FPDFPage_GetObject(page, 0), 1, 0, 0, 1, 0, 1000000.0);
    draw("layer 2 (transparent)", page, sy, 0x00000000);
    FPDFPageObj_Transform(FPDFPage_GetObject(page, 0), 1, 0, 0, 1, 0, -1000000.0);
}
int main(void) {
    FPDF_InitLibraryWithConfig(0);
    void *a = FPDF_LoadMemDocument(PDF_A, strlen(PDF_A), 0);
    void *b = FPDF_LoadMemDocument(PDF_B, strlen(PDF_B), 0);
    if (!a || !b) { printf("load failed\n"); return 1; }
    void *p0 = FPDF_LoadPage(a, 0);
    draw("pristine", p0, -300, 0xFFFFFFFF);      // new
    draw("pristine repeat", p0, -300, 0xFFFFFFFF); // same
    // Pairs 1 and 2 are new (first move may round coordinates); from pair 3
    // on both layers repeat: 8 verified draws, then hits.
    for (int i = 0; i < 9; i++) stock_pair(p0, -300);
    stock_pair(p0, -400);                        // new, new
    stock_pair(p0, -400);                        // repeat, repeat
    void *p1 = FPDF_LoadPage(a, 1);
    blacken(p1);
    draw("page 1, same args", p1, -400, 0xFFFFFFFF); // new
    void *q0 = FPDF_LoadPage(b, 0);
    blacken(q0);
    draw("other doc page 0, same args", q0, -400, 0xFFFFFFFF); // new
    blacken(q0);
    draw("other doc repeat", q0, -400, 0xFFFFFFFF);            // repeat
    FPDF_ClosePage(p0);
    p0 = FPDF_LoadPage(a, 0);
    draw("reloaded, pristine", p0, -300, 0xFFFFFFFF); // new (two saved pictures only)
    blacken(p0);
    draw("reloaded, black, never moved", p0, -400, 0xFFFFFFFF); // new: must differ from the moved state's key
    FPDFPageObj_SetFillColor(FPDFPage_GetObject(p0, 0), 200, 200, 200, 255);
    draw("grey fill", p0, -400, 0xFFFFFFFF);          // new, pixels differ
    blacken(p0);
    draw("black again", p0, -400, 0xFFFFFFFF);        // repeat of two draws ago
    FPDFPageObj_Transform(FPDFPage_GetObject(p0, 0), 1, 0, 0, 1, 50, 0);
    draw("unknown transform", p0, -400, 0xFFFFFFFF);  // skip:poison
    FPDF_ClosePage(p0);
    p0 = FPDF_LoadPage(a, 0);
    FPDFPageObj_Transform(FPDFPage_GetObject(p0, 0), 1, 0, 0, 1, 1000000.0, 0);
    draw("sideways million", p0, -400, 0xFFFFFFFF);   // skip:poison (stock moves up, not sideways)
    draw("still poisoned", p0, -400, 0xFFFFFFFF);     // skip:poison
    FPDFPageObj_Transform(FPDFPage_GetObject(p0, 0), 1, 0, 0, 1, 0, 1000000.0);
    FPDFPageObj_Transform(FPDFPage_GetObject(p0, 0), 1, 0, 0, 1, 0, 1000000.0);
    draw("moved away twice", p0, -400, 0xFFFFFFFF);   // skip:poison
    FPDF_ClosePage(p0);
    p0 = FPDF_LoadPage(a, 0);
    FPDFPageObj_Transform(FPDFPage_GetObject(p0, 1), 1, 0, 0, 1, 0, -1000000.0);
    draw("moved back without away", p0, -400, 0xFFFFFFFF); // skip:poison
    FPDF_ClosePage(p0); FPDF_ClosePage(p1); FPDF_ClosePage(q0);
    FPDF_CloseDocument(a);
    q0 = FPDF_LoadPage(b, 0);
    blacken(q0);
    draw("doc B after doc A closed", q0, -400, 0xFFFFFFFF); // repeat (doc B state unchanged)
    if (n < 0) { FPDFImageObj_LoadJpegFile(0, 0, 0, 0); FPDFFormObj_GetObject(0, FPDFFormObj_CountObjects(0)); }
    return 0;
}
