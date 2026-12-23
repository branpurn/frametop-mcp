// Unit primitives in metres, +y up. One part, slot 0, counter-clockwise from outside.
#pragma once

#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace space3d {

struct Mesh {
    std::vector<float> pos, nrm, uv;
    std::vector<uint32_t> idx;
};

inline void PushV(Mesh &m, float x, float y, float z, float nx, float ny, float nz, float u, float v) {
    m.pos.push_back(x), m.pos.push_back(y), m.pos.push_back(z);
    m.nrm.push_back(nx), m.nrm.push_back(ny), m.nrm.push_back(nz);
    m.uv.push_back(u), m.uv.push_back(v);
}

inline Mesh Box(float w = 1, float h = 1, float d = 1) {
    Mesh m;
    const float hx = w / 2, hy = h / 2, hz = d / 2;
    const float faces[6][12] = {
        {-hx, -hy, hz, hx, -hy, hz, hx, hy, hz, -hx, hy, hz},      // +z
        {hx, -hy, -hz, -hx, -hy, -hz, -hx, hy, -hz, hx, hy, -hz},  // -z
        {-hx, hy, hz, hx, hy, hz, hx, hy, -hz, -hx, hy, -hz},      // +y
        {-hx, -hy, -hz, hx, -hy, -hz, hx, -hy, hz, -hx, -hy, hz},  // -y
        {hx, -hy, hz, hx, -hy, -hz, hx, hy, -hz, hx, hy, hz},      // +x
        {-hx, -hy, -hz, -hx, -hy, hz, -hx, hy, hz, -hx, hy, -hz},  // -x
    };
    const float nrm[6][3] = {{0, 0, 1}, {0, 0, -1}, {0, 1, 0}, {0, -1, 0}, {1, 0, 0}, {-1, 0, 0}};
    for (int f = 0; f < 6; ++f) {
        const uint32_t b = uint32_t(m.pos.size() / 3);
        for (int i = 0; i < 4; ++i)
            PushV(m, faces[f][i * 3], faces[f][i * 3 + 1], faces[f][i * 3 + 2], nrm[f][0], nrm[f][1], nrm[f][2],
                  i == 1 || i == 2 ? 1.f : 0.f, i >= 2 ? 1.f : 0.f);
        m.idx.insert(m.idx.end(), {b, b + 1, b + 2, b, b + 2, b + 3});
    }
    return m;
}

inline Mesh Plane(float w = 1, float d = 1) {
    Mesh m;
    const float hx = w / 2, hz = d / 2;
    PushV(m, -hx, 0, -hz, 0, 1, 0, 0, 0);
    PushV(m, hx, 0, -hz, 0, 1, 0, 1, 0);
    PushV(m, hx, 0, hz, 0, 1, 0, 1, 1);
    PushV(m, -hx, 0, hz, 0, 1, 0, 0, 1);
    m.idx = {0, 1, 2, 0, 2, 3};
    return m;
}

inline Mesh Sphere(float r = 0.5, int seg = 10) {
    Mesh m;
    if (seg < 4) seg = 4;
    for (int i = 0; i <= seg; ++i) {
        const float v = float(i) / float(seg), phi = v * float(M_PI);
        const float sy = std::cos(phi), cy = std::sin(phi);
        for (int j = 0; j <= seg; ++j) {
            const float u = float(j) / float(seg), th = u * 2 * float(M_PI);
            const float x = cy * std::sin(th), z = cy * std::cos(th);
            PushV(m, r * x, r * sy, r * z, x, sy, z, u, v);
        }
    }
    const int row = seg + 1;
    for (int i = 0; i < seg; ++i)
        for (int j = 0; j < seg; ++j) {
            const uint32_t a = uint32_t(i * row + j), b = a + uint32_t(row);
            m.idx.insert(m.idx.end(), {a, b, a + 1, a + 1, b, b + 1});
        }
    return m;
}

inline Mesh Cylinder(float h = 1, float r = 0.5, int seg = 12) {
    Mesh m;
    if (seg < 4) seg = 4;
    const float hy = h / 2;
    for (int i = 0; i <= seg; ++i) {
        const float u = float(i) / float(seg), a = u * 2 * float(M_PI);
        const float x = std::sin(a), z = std::cos(a);
        PushV(m, r * x, -hy, r * z, x, 0, z, u, 0);
        PushV(m, r * x, hy, r * z, x, 0, z, u, 1);
    }
    for (int i = 0; i < seg; ++i) {
        const uint32_t a = uint32_t(i * 2);
        m.idx.insert(m.idx.end(), {a, a + 2, a + 1, a + 1, a + 2, a + 3});
    }
    const uint32_t cap = uint32_t(m.pos.size() / 3);
    PushV(m, 0, hy, 0, 0, 1, 0, 0.5f, 0.5f);
    PushV(m, 0, -hy, 0, 0, -1, 0, 0.5f, 0.5f);
    for (int i = 0; i < seg; ++i) {
        const float a0 = float(i) / float(seg) * 2 * float(M_PI);
        const float a1 = float(i + 1) / float(seg) * 2 * float(M_PI);
        const uint32_t t0 = uint32_t(m.pos.size() / 3);
        PushV(m, r * std::sin(a0), hy, r * std::cos(a0), 0, 1, 0, 0, 0);
        PushV(m, r * std::sin(a1), hy, r * std::cos(a1), 0, 1, 0, 1, 0);
        m.idx.insert(m.idx.end(), {cap, t0, t0 + 1});
        const uint32_t b0 = uint32_t(m.pos.size() / 3);
        PushV(m, r * std::sin(a0), -hy, r * std::cos(a0), 0, -1, 0, 0, 0);
        PushV(m, r * std::sin(a1), -hy, r * std::cos(a1), 0, -1, 0, 1, 0);
        m.idx.insert(m.idx.end(), {cap + 1, b0 + 1, b0});
    }
    return m;
}

inline Mesh Cone(float h = 1, float r = 0.5, int seg = 12) {
    Mesh m;
    if (seg < 4) seg = 4;
    const float hy = h / 2;
    PushV(m, 0, hy, 0, 0, 1, 0, 0.5f, 1);
    for (int i = 0; i <= seg; ++i) {
        const float u = float(i) / float(seg), a = u * 2 * float(M_PI);
        const float x = std::sin(a), z = std::cos(a);
        PushV(m, r * x, -hy, r * z, x, 0.4f, z, u, 0);
    }
    for (int i = 0; i < seg; ++i) m.idx.insert(m.idx.end(), {0u, uint32_t(i + 1), uint32_t(i + 2)});
    const uint32_t cap = uint32_t(m.pos.size() / 3);
    PushV(m, 0, -hy, 0, 0, -1, 0, 0.5f, 0.5f);
    for (int i = 0; i < seg; ++i) {
        const float a0 = float(i) / float(seg) * 2 * float(M_PI);
        const float a1 = float(i + 1) / float(seg) * 2 * float(M_PI);
        const uint32_t t0 = uint32_t(m.pos.size() / 3);
        PushV(m, r * std::sin(a0), -hy, r * std::cos(a0), 0, -1, 0, 0, 0);
        PushV(m, r * std::sin(a1), -hy, r * std::cos(a1), 0, -1, 0, 1, 0);
        m.idx.insert(m.idx.end(), {cap, t0 + 1, t0});
    }
    return m;
}

inline bool KindMesh(const std::string &kind, Mesh &out) {
    if (kind == "box") return out = Box(), true;
    if (kind == "sphere") return out = Sphere(), true;
    if (kind == "cylinder") return out = Cylinder(), true;
    if (kind == "cone") return out = Cone(), true;
    if (kind == "plane") return out = Plane(), true;
    return false;
}

}  // namespace space3d
