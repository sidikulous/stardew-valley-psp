/* The game's sounds for tools/sfx: MS ADPCM -> 16 bit samples -> the PSP's sample rate -> IMA ADPCM. Whole numbers only,
   but for the table of the filter, so that the files are the same on each system. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

static int clip16(int v) { return v < -32768 ? -32768 : v > 32767 ? 32767 : v; }
static int s16(const uint8_t *p) { return (int16_t)(p[0] | p[1] << 8); }

/* MS ADPCM of 1 or 2 channels in blocks of the given bytes -> samples, the channels in turn. Returns how many of each channel. */
API uint32_t ms_adpcm(const uint8_t *in, uint32_t size, uint32_t block, int channels, int16_t *out) {
    static const int adapt[16] = {230, 230, 230, 230, 307, 409, 512, 614, 768, 614, 512, 409, 307, 230, 230, 230};
    static const int coef[7][2] = {{256, 0}, {512, -256}, {0, 0}, {192, 64}, {240, 0}, {460, -208}, {392, -232}};
    const uint32_t head = 7 * channels;
    uint32_t frames = 0;
    for (; size >= head; in += block, size -= block) {
        const uint32_t n = size < block ? size : block;
        const int *k[2];
        int delta[2], a[2], b[2];
        for (int c = 0; c < channels; c++) {
            k[c] = coef[in[c] < 7 ? in[c] : 0];
            delta[c] = s16(in + channels + 2 * c);
            a[c] = s16(in + 3 * channels + 2 * c);
            b[c] = s16(in + 5 * channels + 2 * c);
        }
        for (int c = 0; c < channels; c++) { out[c] = b[c]; out[channels + c] = a[c]; }
        out += 2 * channels;
        for (uint32_t i = 2 * head; i < 2 * n; i++) {
            const int c = channels == 2 ? i & 1 : 0, code = i & 1 ? in[i >> 1] & 15 : in[i >> 1] >> 4;
            const int v = clip16((a[c] * k[c][0] + b[c] * k[c][1]) / 256 + (code & 8 ? code - 16 : code) * delta[c]);
            b[c] = a[c];
            a[c] = v;
            delta[c] = adapt[code] * delta[c] >> 8;
            if (delta[c] < 16) delta[c] = 16;
            *out++ = v;
        }
        frames += 2 + 2 * (n - head) / channels;
        if (n < block) break;
    }
    return frames;
}

/* one channel of n stereo samples: the middle (L + R) / 2, or the side (L - R) / 2 */
API void sound_mix(const int16_t *in, uint32_t n, int side, int16_t *out) {
    for (; n--; in += 2) *out++ = clip16((in[0] + (side ? -in[1] : in[1]) + 1) >> 1);
}

/* the largest distance from 0 */
API int sound_peak(const int16_t *in, uint32_t n) {
    int top = 0;
    for (; n--; in++) if (abs(*in) > top) top = abs(*in);
    return top;
}

enum { PHASES = 1024, TAPS = 32, ONE = 22 };

static double bessel(double x) {
    double sum = 1, t = 1;
    for (int i = 1; i < 60; i++) { t *= x / (2 * i); sum += t * t; }
    return sum;
}

/* n samples at the rate from -> m samples at the rate to. The first ones lie at the same time. 0 = no memory */
API int sound_rate(const int16_t *in, uint32_t n, uint32_t from, uint32_t to, int16_t *out, uint32_t m) {
    const double low = 0.97 * (to < from ? (double)to / from : 1), pi = 3.14159265358979323846;
    const int half = (int)ceil(TAPS / 2 / (to < from ? (double)to / from : 1)), taps = 2 * half;
    int32_t *table = malloc(sizeof *table * (PHASES + 1) * taps), *t = table;
    if (!table) return 0;
    for (int p = 0; p <= PHASES; p++, t += taps) {   /* a low pass (sinc, Kaiser window) at each place between two samples */
        double w[4 * TAPS], sum = 0;
        int64_t left = 1 << ONE;
        for (int i = 0; i < taps; i++) {
            const double x = i - half + 1 - (double)p / PHASES, y = x / half;
            w[i] = y * y >= 1 ? 0 : (x == 0 ? 1 : sin(pi * low * x) / (pi * low * x)) * bessel(9 * sqrt(1 - y * y));
            sum += w[i];
        }
        for (int i = 0; i < taps; i++) left -= t[i] = (int32_t)floor(w[i] / sum * (1 << ONE) + 0.5);
        t[p < PHASES / 2 ? half - 1 : half] += (int32_t)left;
    }
    for (uint32_t i = 0; i < m; i++) {
        const uint64_t at = (uint64_t)i * from, part = at % to * PHASES;
        const int64_t base = (int64_t)(at / to) - half + 1, next = part % to;
        const int32_t *u = table + part / to * taps, *v = u + taps;
        int64_t a = 0, b = 0;
        if (base >= 0 && base + taps <= n) for (int k = 0; k < taps; k++) { a += (int64_t)u[k] * in[base + k]; b += (int64_t)v[k] * in[base + k]; }
        else for (int k = 0; k < taps; k++) if (base + k >= 0 && base + k < n) { a += (int64_t)u[k] * in[base + k]; b += (int64_t)v[k] * in[base + k]; }
        a += (b - a) / (int64_t)to * next;
        a = (a + (1 << (ONE - 1))) >> ONE;
        out[i] = a < -32768 ? -32768 : a > 32767 ? 32767 : (int)a;
    }
    free(table);
    return 1;
}

static const int16_t STEP[89] = {7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107,
    118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552,
    1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899,
    15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767};
static const int8_t MOVE[8] = {-1, -1, -1, -1, 2, 4, 6, 8};

/* 16 bit samples -> 4 bits each, the first in the low half of a byte, from the state 0 (sfx.bin) */
API void ima_adpcm(const int16_t *in, uint32_t n, uint8_t *out) {
    int pred = 0, at = 0;
    memset(out, 0, (n + 1) / 2);
    for (uint32_t i = 0; i < n; i++) {
        int st = STEP[at], d = in[i] - pred, c = 0, got = st >> 3;
        if (d < 0) { c = 8; d = -d; }
        if (d >= st) { c |= 4; d -= st; got += st; }
        if (d >= st >> 1) { c |= 2; d -= st >> 1; got += st >> 1; }
        if (d >= st >> 2) { c |= 1; got += st >> 2; }
        pred = clip16(pred + (c & 8 ? -got : got));
        at += MOVE[c & 7];
        at = at < 0 ? 0 : at > 88 ? 88 : at;
        out[i >> 1] |= i & 1 ? c << 4 : c;
    }
}

/* The songs (make_tracks.py): blocks of 1024 bytes for 2041 samples. s16 first sample, u8 index, 0, then the codes.
   Of all ways to code a block, the WAYS best so far are followed, and the one with the least error in the end is taken. */
enum { BLOCK = 1024, CODES = 2040, WAYS = 8 };
typedef struct { int64_t err; int32_t pred; uint8_t at, from, code; } Way;

API int ima_blocks(const int16_t *in, uint32_t n, uint8_t *out) {
    uint8_t (*back)[WAYS] = malloc(CODES * WAYS);
    int at = 0;
    if (!back) return 0;
    for (uint32_t s = 0; s < n; s += CODES + 1, out += BLOCK) {
        Way now[WAYS] = {{0, in[s], at, 0, 0}}, next[WAYS];
        int ways = 1, best = 0;
        out[0] = in[s] & 255; out[1] = in[s] >> 8 & 255; out[2] = at; out[3] = 0;
        for (int i = 0; i < CODES; i++) {
            const int want = s + 1 + i < n ? in[s + 1 + i] : 0;
            int got = 0;
            for (int w = 0; w < ways && !(got == WAYS && now[w].err >= next[WAYS - 1].err); w++) {
                const int st = STEP[now[w].at], d = want - now[w].pred, sign = d < 0 ? -1 : 1, near = (sign * d * 4) / st;
                const int side = (sign * d * 4 - near * st) * 2 >= st ? 1 : -1;
                for (int tries = 0, m = near > 7 ? 7 : near; tries < 2; tries++, m += side) {      /* the nearest code and the one after it: -1 is a small step the other way */
                    if (m > 7) continue;
                    const int up = m < 0 ? -sign : sign, c = m < 0 ? 0 : m, pred = clip16(now[w].pred + up * ((2 * c + 1) * st >> 3));
                    int to = now[w].at + MOVE[c], k;
                    const int64_t off = want - pred, err = now[w].err + off * off;
                    if (got == WAYS && err >= next[WAYS - 1].err) continue;
                    to = to < 0 ? 0 : to > 88 ? 88 : to;
                    for (k = 0; k < got && !(next[k].pred == pred && next[k].at == to); k++);
                    if (k < got) { if (next[k].err <= err) continue; }           /* the same place on a worse way */
                    else if (got < WAYS) k = got++;
                    else k = WAYS - 1;
                    for (; k && next[k - 1].err > err; k--) next[k] = next[k - 1];
                    next[k] = (Way){err, pred, to, w, c | (up < 0) << 3};
                }
            }
            for (int w = 0; w < got; w++) { back[i][w] = next[w].from << 4 | next[w].code; now[w] = next[w]; }
            ways = got;
        }
        at = now[0].at;
        for (int i = CODES; i--;) {
            const int c = back[i][best] & 15;
            uint8_t *b = out + 4 + (i >> 1);
            best = back[i][best] >> 4;
            *b = i & 1 ? c << 4 : (*b & 0xF0) | c;
        }
    }
    free(back);
    return 1;
}
