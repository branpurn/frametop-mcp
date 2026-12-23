// Optional live play-area from IVRChaperone. Tests pass function pointers; the live binary
// fills them from OpenVR when it is linked. Falls back to the .vrchap parser in Python.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

namespace space3d {

struct PlayArea {
    bool ok = false;
    float size_x = 0, size_z = 0;
    float corners[4][3] = {};
    uint32_t nquads = 0;
    float quads[32][4][3] = {};
    uint64_t universe = 0;
};

struct ChaperoneFns {
    void *ctx = nullptr;
    bool (*play_size)(void *ctx, float *x, float *z) = nullptr;
    bool (*play_rect)(void *ctx, float corners[4][3]) = nullptr;
    uint32_t (*collision)(void *ctx, float *out, uint32_t max_quads) = nullptr;  // 12 floats a quad
    uint64_t (*universe)(void *ctx) = nullptr;
};

inline void RectFromSize(float sx, float sz, float corners[4][3]) {
    const float hx = std::fabs(sx) / 2, hz = std::fabs(sz) / 2;
    corners[0][0] = -hx, corners[0][1] = 0, corners[0][2] = -hz;
    corners[1][0] = hx, corners[1][1] = 0, corners[1][2] = -hz;
    corners[2][0] = hx, corners[2][1] = 0, corners[2][2] = hz;
    corners[3][0] = -hx, corners[3][1] = 0, corners[3][2] = hz;
}

inline PlayArea FromLive(const ChaperoneFns &fn) {
    PlayArea a;
    if (!fn.play_size || !fn.play_size(fn.ctx, &a.size_x, &a.size_z)) return a;
    if (!(a.size_x > 0 && a.size_z > 0 && std::isfinite(a.size_x) && std::isfinite(a.size_z))) return a;
    if (fn.play_rect) fn.play_rect(fn.ctx, a.corners);
    else RectFromSize(a.size_x, a.size_z, a.corners);
    if (fn.collision) {
        float buf[32 * 12];
        const uint32_t n = fn.collision(fn.ctx, buf, 32);
        a.nquads = n > 32 ? 32 : n;
        for (uint32_t q = 0; q < a.nquads; ++q)
            std::memcpy(a.quads[q], buf + q * 12, 12 * sizeof(float));
    }
    if (fn.universe) a.universe = fn.universe(fn.ctx);
    return a.ok = true, a;
}

inline std::string PlayAreaJson(const PlayArea &a) {
    if (!a.ok) return "{\"ok\":false}";
    char buf[1600];
    int n = std::snprintf(buf, sizeof buf,
                          "{\"ok\":true,\"size_x\":%.4f,\"size_z\":%.4f,\"universe_id\":%llu,\"corners\":[",
                          a.size_x, a.size_z, (unsigned long long)a.universe);
    for (int i = 0; i < 4 && n > 0 && n < int(sizeof buf) - 80; ++i)
        n += std::snprintf(buf + n, sizeof buf - size_t(n), "%s[%.4f,%.4f,%.4f]", i ? "," : "",
                           a.corners[i][0], a.corners[i][1], a.corners[i][2]);
    if (n > 0 && n < int(sizeof buf) - 4) n += std::snprintf(buf + n, sizeof buf - size_t(n), "]}");
    return n > 0 ? buf : "{\"ok\":false}";
}

}  // namespace space3d
