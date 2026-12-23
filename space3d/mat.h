// 3x4 row-major transforms (FrameSpace / SteamVR standing space) and a point through them.
#pragma once

#include <cmath>
#include <cstring>

namespace space3d {

inline void Identity(float m[12]) {
    const float k[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
    std::memcpy(m, k, sizeof k);
}

inline void Copy(const float src[12], float dst[12]) { std::memcpy(dst, src, 12 * sizeof(float)); }

// Inverse of a rigid 3x4 (rotation + translation). Scale is assumed 1.
inline void InvertRigid(const float m[12], float out[12]) {
    // R^T
    out[0] = m[0]; out[1] = m[4]; out[2] = m[8];
    out[4] = m[1]; out[5] = m[5]; out[6] = m[9];
    out[8] = m[2]; out[9] = m[6]; out[10] = m[10];
    const float tx = m[3], ty = m[7], tz = m[11];
    out[3] = -(out[0] * tx + out[1] * ty + out[2] * tz);
    out[7] = -(out[4] * tx + out[5] * ty + out[6] * tz);
    out[11] = -(out[8] * tx + out[9] * ty + out[10] * tz);
}

inline void Xform(const float m[12], float x, float y, float z, float out[3]) {
    out[0] = m[0] * x + m[1] * y + m[2] * z + m[3];
    out[1] = m[4] * x + m[5] * y + m[6] * z + m[7];
    out[2] = m[8] * x + m[9] * y + m[10] * z + m[11];
}

// Translation (x,y,z), yaw about +y (radians), then scale on the axes.
inline void TRS(float x, float y, float z, float sx, float sy, float sz, float yaw, float out[12]) {
    const float c = std::cos(yaw), s = std::sin(yaw);
    out[0] = c * sx;  out[1] = 0;  out[2] = s * sz;  out[3] = x;
    out[4] = 0;       out[5] = sy; out[6] = 0;       out[7] = y;
    out[8] = -s * sx; out[9] = 0;  out[10] = c * sz; out[11] = z;
}

inline void Translation(float x, float y, float z, float out[12]) {
    Identity(out);
    out[3] = x, out[7] = y, out[11] = z;
}

}  // namespace space3d
