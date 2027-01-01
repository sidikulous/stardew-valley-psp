/* The pixels of tools/pack/pack_texture.py's STX8 and STXC pages. A pixel is a u32 as it lies in memory (R, G, B, A); 0 is a clear one. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

enum { CELL = 16, FULL = 256, MOST = 255, PALETTES = 254 };
typedef struct { int n; uint32_t c[FULL]; } Set;                         /* colours, ascending */

/* the place of each pixel's colour in pal */
API void stx8_index(const uint32_t *px, uint32_t n, const uint32_t *pal, int colours, uint8_t *out) {
    uint32_t last = pal[0];
    int at = 0;
    for (; n--; px++) {
        if (*px != last) { last = *px; for (at = 0; at < colours - 1 && pal[at] != last; at++); }
        *out++ = at;
    }
}

static int up(const void *a, const void *b) {
    const uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
    return (x > y) - (x < y);
}

/* how many colours of s are not in p */
static int missing(const Set *s, const Set *p) {
    int n = 0;
    for (int i = 0, k = 0; i < s->n; i++) {
        while (k < p->n && p->c[k] < s->c[i]) k++;
        n += k == p->n || p->c[k] != s->c[i];
    }
    return n;
}

static void join(Set *p, const Set *s) {
    Set o;
    int i = 0, k = 0;
    for (o.n = 0; i < s->n || k < p->n;) {
        const uint32_t a = i < s->n ? s->c[i] : UINT32_MAX, b = k < p->n ? p->c[k] : UINT32_MAX;
        o.c[o.n++] = a < b ? a : b;
        i += i < s->n && a <= b;
        k += k < p->n && b <= a;
    }
    *p = o;
}

static int top(int *over, int i) {
    while (over[i] != i) i = over[i] = over[over[i]];
    return i;
}

/* The palettes (256 colours each), the palette of each cell and the index of each pixel, one after the other in out, which has room for 254 palettes.
   tiles: the cells are drawn one by one; else what goes on across a cell's edge stays under one palette. Returns the number of palettes, 0 = not possible. */
API int stxc(const uint32_t *px, int w, int h, int tiles, uint8_t *out) {
    const int cw = (w + CELL - 1) / CELL, ch = (h + CELL - 1) / CELL, cells = cw * ch;
    Set *set = malloc(sizeof *set * cells), *pal = malloc(sizeof *pal * PALETTES);
    int *over = malloc(sizeof *over * cells), *pal_of = malloc(sizeof *pal_of * cells), pals = 0;
    uint8_t *seen = calloc(cells, 1), *where, *idx;
    if (!set || !pal || !over || !pal_of || !seen) goto end;
#define WIDE(i) ((i) % cw == cw - 1 ? w - (cw - 1) * CELL : CELL)
#define HIGH(i) ((i) / cw == ch - 1 ? h - (ch - 1) * CELL : CELL)
#define AT(i) (px + (i) / cw * CELL * w + (i) % cw * CELL)
    for (int i = 0; i < cells; i++) {
        uint32_t c[CELL * CELL];
        int n = 0;
        for (int y = 0; y < HIGH(i); y++) for (int x = 0; x < WIDE(i); x++) if (AT(i)[y * w + x]) c[n++] = AT(i)[y * w + x];
        qsort(c, n, sizeof *c, up);
        set[i].n = 0;
        for (int k = 0; k < n; k++) if (!k || c[k] != c[k - 1]) set[i].c[set[i].n++] = c[k];
        over[i] = i;
        seen[i] = n > 0;
    }
    if (!tiles) for (int i = 0; i < cells; i++) for (int below = 0; below < 2; below++) {
        const int j = i + (below ? cw : 1);
        int on = 0;
        if (below ? j >= cells : j % cw == 0) continue;
        if (below) for (int x = 0; x < WIDE(i); x++) on |= AT(i)[(CELL - 1) * w + x] && AT(j)[x];
        else for (int y = 0; y < HIGH(i); y++) on |= AT(i)[y * w + CELL - 1] && AT(j)[y * w];
        if (!on) continue;
        const int a = top(over, i), b = top(over, j);
        if (a != b && set[a].n + missing(&set[b], &set[a]) <= MOST) { join(&set[a], &set[b]); over[b] = a; }
    }
    for (int n = FULL; n; n--) for (int i = 0; i < cells; i++) {            /* the largest first, each to the palette that needs the fewest new colours */
        int best = -1, least = 0;
        if (over[i] != i || set[i].n != n) continue;
        for (int k = 0; k < pals && (best < 0 || least); k++) {
            const int new = missing(&set[i], &pal[k]);
            if (pal[k].n + new <= MOST && (best < 0 || new < least)) { best = k; least = new; }
        }
        if (best >= 0) join(&pal[best], &set[i]);
        else if (pals == PALETTES) { pals = 0; goto end; }
        else pal[best = pals++] = set[i];
        pal_of[i] = best;
    }
    memset(out, 0, (size_t)pals * FULL * 4 + cells + (size_t)w * h);
    for (int k = 0; k < pals; k++) memcpy(out + 4 * (k * FULL + (pal[k].n < FULL)), pal[k].c, 4 * pal[k].n);
    where = out + pals * FULL * 4;
    idx = where + cells;
    for (int i = 0; i < cells; i++) {
        where[i] = 255;
        if (!seen[i]) continue;
        const Set *p = &pal[where[i] = pal_of[top(over, i)]];
        for (int y = 0; y < HIGH(i); y++) for (int x = 0; x < WIDE(i); x++) {
            const uint32_t c = AT(i)[y * w + x];
            int lo = 0, hi = p->n;
            if (!c) continue;
            while (lo < hi) { const int m = (lo + hi) / 2; if (p->c[m] < c) lo = m + 1; else hi = m; }
            idx[(i / cw * CELL + y) * w + i % cw * CELL + x] = lo + (p->n < FULL);
        }
    }
end:
    free(set); free(pal); free(over); free(pal_of); free(seen);
    return pals;
}
