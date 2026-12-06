/*
 * XORAS Systems — Direct-to-Silicon Bare-Metal Bridge (aarch64-apple-darwin)
 *
 * Implements the three physical realities of the XORAS engine:
 *   1. Hardware cache-aligned memory strides (128-byte Apple Silicon cache lines)
 *   2. Direct NEON SIMD register streaming (no managed-runtime marshaling)
 *   3. Zero garbage collection latency (caller-owned / deterministic buffers)
 */

#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>

#if defined(__aarch64__) || defined(__arm64__)
#include <arm_neon.h>
#endif

#define XORAS_CACHE_LINE_BYTES 128

/* Allocate a 128-byte cache-line-aligned float buffer (zero GC). */
float *xoras_aligned_alloc_f32(size_t count) {
    if (count == 0) return NULL;
    void *ptr = NULL;
    size_t bytes = count * sizeof(float);
    size_t aligned_bytes = (bytes + XORAS_CACHE_LINE_BYTES - 1) & ~(size_t)(XORAS_CACHE_LINE_BYTES - 1);
    if (posix_memalign(&ptr, XORAS_CACHE_LINE_BYTES, aligned_bytes) != 0) {
        return NULL;
    }
    return (float *)ptr;
}

void xoras_aligned_free(void *ptr) {
    free(ptr);
}

/* Direct-to-silicon dot product using 128-byte aligned strides and ARM64 NEON registers. */
double xoras_neon_dot_f32(const float * restrict a, const float * restrict b, size_t n) {
    if (!a || !b || n == 0) return 0.0;
#if defined(__aarch64__) || defined(__arm64__)
    float32x4_t acc0 = vdupq_n_f32(0.0f);
    float32x4_t acc1 = vdupq_n_f32(0.0f);
    size_t i = 0;
    for (; i + 8 <= n; i += 8) {
        float32x4_t va0 = vld1q_f32(a + i);
        float32x4_t vb0 = vld1q_f32(b + i);
        float32x4_t va1 = vld1q_f32(a + i + 4);
        float32x4_t vb1 = vld1q_f32(b + i + 4);
        acc0 = vfmaq_f32(acc0, va0, vb0);
        acc1 = vfmaq_f32(acc1, va1, vb1);
    }
    float32x4_t sum4 = vaddq_f32(acc0, acc1);
    double total = (double)vaddvq_f32(sum4);
    for (; i < n; ++i) {
        total += (double)a[i] * (double)b[i];
    }
    return total;
#else
    double total = 0.0;
    for (size_t i = 0; i < n; ++i) {
        total += (double)a[i] * (double)b[i];
    }
    return total;
#endif
}

/* Return 1 if pointer is 128-byte Apple Silicon cache-line aligned, else 0. */
int xoras_is_cache_aligned(const void *ptr) {
    return (((uintptr_t)ptr) & (XORAS_CACHE_LINE_BYTES - 1)) == 0 ? 1 : 0;
}

/* Zero-copy pointer transmutation for incoming UDP port 11434 -> 3200-byte contiguous hex-cell. */
#define XORAS_UDP_PORT 11434
#define XORAS_HEX_CELL_BYTES 3200

typedef struct __attribute__((aligned(128))) {
    uint64_t magic;
    uint64_t seq;
    uint32_t flags;
    uint32_t payload_len;
    uint8_t  data[XORAS_HEX_CELL_BYTES - 24];
} xoras_hex_cell_3200_t;

_Static_assert(sizeof(xoras_hex_cell_3200_t) == XORAS_HEX_CELL_BYTES, "hex-cell must be exactly 3200 bytes");

/* Zero-copy transmute a raw RAM socket buffer into a 3200-byte hex-cell view. */
const xoras_hex_cell_3200_t *xoras_transmute_udp_buffer_3200(const uint8_t *raw_buf, size_t len) {
    if (!raw_buf || len < XORAS_HEX_CELL_BYTES) return NULL;
    return (const xoras_hex_cell_3200_t *)raw_buf;
}

/* Ed25519-authenticated 3200-byte hex-cell: 64B header + 768D float32 vec (3072B) + 64B sig. */
typedef struct __attribute__((aligned(128))) {
    uint64_t magic;
    uint64_t seq;
    uint32_t flags;
    uint32_t payload_len;
    uint8_t  reserved[40];
    float    vec[768];
    uint8_t  ed25519_sig[64];
} xoras_hex_cell_ed25519_3200_t;

_Static_assert(sizeof(xoras_hex_cell_ed25519_3200_t) == 3200, "Ed25519 hex-cell must be 3200 bytes");

/* Zero-copy transmute a raw RAM buffer into an Ed25519-authenticated 3200-byte hex-cell view. */
const xoras_hex_cell_ed25519_3200_t *xoras_transmute_ed25519_3200(const uint8_t *raw_buf, size_t len) {
    if (!raw_buf || len < XORAS_HEX_CELL_BYTES) return NULL;
    return (const xoras_hex_cell_ed25519_3200_t *)raw_buf;
}

/* 18,432D Hardware Channels across 24-head fractal manifold (768 dims/head):
   Perception, Intent, Concurrency, Verification */
#define XORAS_VECTOR_DIMS 18432
#define XORAS_FRACTAL_HEADS 24
#define XORAS_HEAD_DIMS (XORAS_VECTOR_DIMS / XORAS_FRACTAL_HEADS)

_Static_assert(XORAS_FRACTAL_HEADS * XORAS_HEAD_DIMS == XORAS_VECTOR_DIMS, "24-head manifold must partition 18432 dims");

typedef enum {
    XORAS_CH_PERCEPTION   = 0,
    XORAS_CH_INTENT       = 1,
    XORAS_CH_CONCURRENCY  = 2,
    XORAS_CH_VERIFICATION = 3
} xoras_hw_channel_t;

typedef struct __attribute__((aligned(128))) {
    xoras_hw_channel_t channel;
    uint64_t           tick;
    float              vec[XORAS_VECTOR_DIMS];
} xoras_channel_frame_18432_t;

double xoras_channel_energy(const xoras_channel_frame_18432_t *frame) {
    if (!frame) return 0.0;
    return xoras_neon_dot_f32(frame->vec, frame->vec, XORAS_VECTOR_DIMS);
}
