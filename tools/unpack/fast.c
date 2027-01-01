/* The parts of the conversion that are too slow in Python, as a small library (fast.py).
   LZX: the compression of XNA content files. A stream of frames of 32 KB of output, each with its size in front;
   the blocks inside (verbatim, aligned, uncompressed) go on across frames. The window is 64 KB. */
#include <stdint.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

enum { FRAME = 32768, SLOTS = 32, MAIN = 256 + SLOTS * 8, LENS = 249, PRE = 20, ALIGNED = 8, BITS = 16 };

typedef struct {
    uint16_t count[BITS + 1], sym[MAIN];
} Huff;

typedef struct {
    const uint8_t *in, *end;
    uint32_t buf;
    int left;
    int over;                                  /* words read past the end */
} Bits;

typedef struct {
    Huff main, len, aligned;
    uint8_t main_len[MAIN], len_len[LENS];
    uint32_t r[3], block, block_size;
    int type;
} State;

static void need(Bits *b, int n) {
    while (b->left < n) {
        uint32_t w = 0;
        if (b->end - b->in >= 2) w = b->in[0] | b->in[1] << 8;
        else if (b->end - b->in == 1) w = b->in[0];
        else b->over++;
        b->in += b->end - b->in >= 2 ? 2 : b->end - b->in;
        b->buf |= w << (16 - b->left);
        b->left += 16;
    }
}

static uint32_t bits(Bits *b, int n) {
    uint32_t v;
    if (!n) return 0;
    if (n > 16) { v = bits(b, n - 16) << 16; return v | bits(b, 16); }
    need(b, n);
    v = b->buf >> (32 - n);
    b->buf <<= n;
    b->left -= n;
    return v;
}

/* 0 when the lengths are no complete code (an empty one is allowed: it is never used) */
static int build(Huff *h, const uint8_t *len, int n) {
    uint16_t at[BITS + 2] = {0};
    int32_t room = 1;
    memset(h->count, 0, sizeof h->count);
    for (int i = 0; i < n; i++) h->count[len[i]]++;
    if (h->count[0] == n) return 1;
    for (int l = 1; l <= BITS; l++) {
        room = room * 2 - h->count[l];
        if (room < 0) return 0;
        at[l + 1] = at[l] + h->count[l];
    }
    for (int i = 0; i < n; i++)
        if (len[i]) h->sym[at[len[i]]++] = i;
    return room == 0;
}

static int symbol(Bits *b, const Huff *h) {
    int32_t code = 0, first = 0, index = 0;
    need(b, 16);
    for (int l = 1; l <= BITS; l++) {
        code |= b->buf >> (32 - l) & 1;
        int c = h->count[l];
        if (code - c < first) {
            b->buf = l < 32 ? b->buf << l : 0;
            b->left -= l;
            return h->sym[index + (code - first)];
        }
        index += c;
        first = (first + c) << 1;
        code <<= 1;
    }
    return -1;
}

static int lengths(Bits *b, uint8_t *len, int from, int to) {
    uint8_t pre[PRE];
    Huff h;
    for (int i = 0; i < PRE; i++) pre[i] = bits(b, 4);
    if (!build(&h, pre, PRE)) return 0;
    for (int i = from; i < to;) {
        int s = symbol(b, &h), n = 1, v = 0;
        if (s < 0) return 0;
        if (s == 17) n = bits(b, 4) + 4;
        else if (s == 18) n = bits(b, 5) + 20;
        else {
            if (s == 19) { n = bits(b, 1) + 4; s = symbol(b, &h); if (s < 0 || s > 16) return 0; }
            v = (len[i] - s + 17) % 17;
        }
        if (i + n > to) return 0;
        while (n--) len[i++] = v;
    }
    return 1;
}

static uint32_t le32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

static int frame(State *s, Bits *b, uint8_t *out, uint32_t at, uint32_t stop) {
    static const uint8_t extra[SLOTS] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14};
    uint32_t base[SLOTS], o = 0;
    for (int i = 0; i < SLOTS; i++) { base[i] = o; o += 1u << extra[i]; }
    while (at < stop) {
        if (!s->block) {
            if (s->type == 3) {
                if (s->block_size & 1 && b->in < b->end) b->in++;
                b->buf = 0; b->left = 0;
            }
            s->type = bits(b, 3);
            s->block = s->block_size = bits(b, 24);
            if (s->type == 2) {
                uint8_t l[ALIGNED];
                for (int i = 0; i < ALIGNED; i++) l[i] = bits(b, 3);
                if (!build(&s->aligned, l, ALIGNED)) return 0;
            }
            if (s->type == 1 || s->type == 2) {
                if (!lengths(b, s->main_len, 0, 256) || !lengths(b, s->main_len, 256, MAIN) || !build(&s->main, s->main_len, MAIN)) return 0;
                if (!lengths(b, s->len_len, 0, LENS) || !build(&s->len, s->len_len, LENS)) return 0;
            } else if (s->type == 3) {
                need(b, 16);
                if (b->left > 16) b->in -= 2;
                b->buf = 0; b->left = 0;
                if (b->end - b->in < 12) return 0;
                for (int i = 0; i < 3; i++, b->in += 4) s->r[i] = le32(b->in);
            } else return 0;
        }
        uint32_t to = s->block < stop - at ? at + s->block : stop, start = at;
        if (s->type == 3) {
            if ((uint32_t)(b->end - b->in) < to - at) return 0;
            memcpy(out + at, b->in, to - at);
            b->in += to - at;
            at = to;
        }
        while (at < to) {
            int m = symbol(b, &s->main);
            if (m < 0 || b->over > 2) return 0;
            if (m < 256) { out[at++] = m; continue; }
            m -= 256;
            uint32_t n = m & 7, slot = m >> 3, off;
            if (n == 7) { int l = symbol(b, &s->len); if (l < 0) return 0; n += l; }
            n += 2;
            if (slot < 3) { off = s->r[slot]; s->r[slot] = s->r[0]; }
            else {
                int e = extra[slot];
                off = base[slot] - 2;
                if (s->type == 2 && e >= 3) {
                    off += bits(b, e - 3) << 3;
                    int l = symbol(b, &s->aligned);
                    if (l < 0) return 0;
                    off += l;
                } else off += bits(b, e);
                s->r[2] = s->r[1]; s->r[1] = s->r[0];
            }
            s->r[0] = off;
            if (!off || off > at || n > stop - at) return 0;
            for (; n--; at++) out[at] = out[at - off];
        }
        if (at - start > s->block) return 0;       /* a match across the end of its block */
        s->block -= at - start;
    }
    return 1;
}

/* the whole of an .xnb file's compressed part; 1 = right */
API int xnb_lzx(const uint8_t *in, uint32_t size, uint8_t *out, uint32_t total) {
    static const State fresh = {.r = {1, 1, 1}};
    State s = fresh;
    const uint8_t *end = in + size;
    uint32_t at = 0;
    for (int first = 1; at < total; first = 0) {
        uint32_t want = FRAME, n;
        if (end - in < 2) return 0;
        if (in[0] == 0xFF) {
            if (end - in < 5) return 0;
            want = in[1] << 8 | in[2];
            n = in[3] << 8 | in[4];
            in += 5;
        } else { n = in[0] << 8 | in[1]; in += 2; }
        if (!n || !want || n > (uint32_t)(end - in) || want > total - at) return 0;
        Bits b = {in, in + n, 0, 0, 0};
        if (first && bits(&b, 1)) return 0;        /* the translation of x86 calls: content files don't use it */
        if (!frame(&s, &b, out, at, at + want)) return 0;
        at += want;
        in += n;
    }
    return 1;
}

/* The game stores colours multiplied by their alpha. The converters work with plain colours. */
API void xnb_plain_colours(uint8_t *p, uint32_t pixels) {
    for (; pixels--; p += 4)
        for (int c = 0; c < 3; c++) {
            if (p[3] == 255 || !p[c]) continue;
            if (!p[3]) { p[c] = 255; continue; }
            double v = p[c] * (255.0 / p[3]);
            int i = (int)v;
            i += i < v;
            p[c] = i < 255 ? i : 255;
        }
}
