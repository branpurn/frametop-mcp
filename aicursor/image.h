// The floating AI cursor as pictures: a diamond/ring reticle, and a label pill with a state
// badge. Together's marks are discs (together/points/dotimage.h); these are diamonds, so they
// are not a peer. Header only. Straight-alpha RGBA.
#pragma once

#include "protocol.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace aicursor {

constexpr int kReticlePx = 64, kLabelW = 256, kLabelH = 48;

// 5x7 glyphs for A-Z, 0-9, space, hyphen, underscore, period. Bits are rows, LSB on the left.
inline const uint8_t *GlyphBits(char ch) {
    static const uint8_t kBlank[7] = {};
    static const uint8_t kMap[44][7] = {
        {0x0e, 0x11, 0x11, 0x1f, 0x11, 0x11, 0x11},  // A
        {0x1e, 0x11, 0x11, 0x1e, 0x11, 0x11, 0x1e}, {0x0e, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0e},
        {0x1e, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1e}, {0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x1f},
        {0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x10}, {0x0e, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0e},
        {0x11, 0x11, 0x11, 0x1f, 0x11, 0x11, 0x11}, {0x0e, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0e},
        {0x01, 0x01, 0x01, 0x01, 0x11, 0x11, 0x0e}, {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11},
        {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1f}, {0x11, 0x1b, 0x15, 0x15, 0x11, 0x11, 0x11},
        {0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11}, {0x0e, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e},
        {0x1e, 0x11, 0x11, 0x1e, 0x10, 0x10, 0x10}, {0x0e, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0d},
        {0x1e, 0x11, 0x11, 0x1e, 0x14, 0x12, 0x11}, {0x0e, 0x11, 0x10, 0x0e, 0x01, 0x11, 0x0e},
        {0x1f, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}, {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e},
        {0x11, 0x11, 0x11, 0x11, 0x0a, 0x0a, 0x04}, {0x11, 0x11, 0x11, 0x15, 0x15, 0x1b, 0x11},
        {0x11, 0x11, 0x0a, 0x04, 0x0a, 0x11, 0x11}, {0x11, 0x11, 0x0a, 0x04, 0x04, 0x04, 0x04},
        {0x1f, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1f},  // Z
        {0x0e, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0e},  // 0
        {0x04, 0x0c, 0x04, 0x04, 0x04, 0x04, 0x0e}, {0x0e, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1f},
        {0x1f, 0x01, 0x02, 0x06, 0x01, 0x11, 0x0e}, {0x02, 0x06, 0x0a, 0x12, 0x1f, 0x02, 0x02},
        {0x1f, 0x10, 0x1e, 0x01, 0x01, 0x11, 0x0e}, {0x06, 0x08, 0x10, 0x1e, 0x11, 0x11, 0x0e},
        {0x1f, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08}, {0x0e, 0x11, 0x11, 0x0e, 0x11, 0x11, 0x0e},
        {0x0e, 0x11, 0x11, 0x0f, 0x01, 0x02, 0x0c},  // 9
        {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00},  // space
        {0x00, 0x00, 0x00, 0x0e, 0x00, 0x00, 0x00},  // -
        {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04},  // .
        {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00},  // _
    };
    if (ch >= 'a' && ch <= 'z') ch = char(ch - 'a' + 'A');
    if (ch >= 'A' && ch <= 'Z') return kMap[ch - 'A'];
    if (ch >= '0' && ch <= '9') return kMap[26 + (ch - '0')];
    if (ch == ' ') return kMap[36];
    if (ch == '-') return kMap[37];
    if (ch == '.') return kMap[38];
    if (ch == '_') return kMap[39];
    return kBlank;
}

inline void Plot(std::vector<uint8_t> &px, int w, int h, int x, int y, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    if (x < 0 || y < 0 || x >= w || y >= h || a == 0) return;
    uint8_t *p = &px[(size_t(y) * w + x) * 4];
    const int ia = a, oa = p[3], out = ia + (oa * (255 - ia) + 127) / 255;
    if (out <= 0) return;
    for (int c = 0, src[3] = {r, g, b}; c < 3; ++c)
        p[c] = uint8_t((src[c] * ia + p[c] * oa * (255 - ia) / 255) / out);
    p[3] = uint8_t(std::min(255, out));
}

inline void DrawGlyph(std::vector<uint8_t> &px, int w, int h, int x, int y, char ch, const uint8_t rgb[3], int scale) {
    const uint8_t *rows = GlyphBits(ch);
    for (int row = 0; row < 7; ++row)
        for (int col = 0; col < 5; ++col)
            if (rows[row] & (1u << col))
                for (int dy = 0; dy < scale; ++dy)
                    for (int dx = 0; dx < scale; ++dx)
                        Plot(px, w, h, x + col * scale + dx, y + row * scale + dy, rgb[0], rgb[1], rgb[2], 255);
}

inline int TextWidth(const std::string &s, int scale) { return int(s.size()) * 6 * scale; }

inline void DrawText(std::vector<uint8_t> &px, int w, int h, int x, int y, const std::string &s, const uint8_t rgb[3], int scale) {
    for (char ch : s) DrawGlyph(px, w, h, x, y, ch, rgb, scale), x += 6 * scale;
}

// Diamond distance: 0 at the centre, 1 on the diamond's edge (L1, scaled).
inline double Diamond(double x, double y, double mid) {
    return (std::fabs(x - mid) + std::fabs(y - mid)) / mid;
}

inline std::vector<uint8_t> Reticle(const float colour[3], Visual visual) {
    std::vector<uint8_t> px(size_t(kReticlePx) * kReticlePx * 4, 0);
    const double mid = (kReticlePx - 1) / 2.0, edge = kReticlePx / 2.0 - 1;
    const bool fill = visual == Visual::kActing || visual == Visual::kPointing;
    const bool diamond = visual == Visual::kPointing || visual == Visual::kActing || visual == Visual::kMoving;
    const double hole = visual == Visual::kPointing ? 0.28 : visual == Visual::kIdle || visual == Visual::kWaiting ? 0.55 : fill ? -1 : 0.40;
    const double rim = 0.78, dark = 0.92;
    for (int y = 0; y < kReticlePx; ++y)
        for (int x = 0; x < kReticlePx; ++x) {
            const double d = diamond ? Diamond(x, y, mid) : std::hypot(x - mid, y - mid) / edge;
            const double cover = std::clamp((1 - d) * edge, 0.0, 1.0);
            if (cover <= 0 || d < hole) continue;
            double r = colour[0], g = colour[1], b = colour[2], a = visual == Visual::kThinking ? 0.75 : 1;
            if (d >= dark) r = g = b = 0.04, a = 0.9;
            else if (d >= rim) r = g = b = 0.97, a = 1;
            uint8_t *p = &px[(size_t(y) * kReticlePx + x) * 4];
            p[0] = uint8_t(std::lround(std::clamp(r, 0.0, 1.0) * 255));
            p[1] = uint8_t(std::lround(std::clamp(g, 0.0, 1.0) * 255));
            p[2] = uint8_t(std::lround(std::clamp(b, 0.0, 1.0) * 255));
            p[3] = uint8_t(std::lround(a * cover * 255));
        }
    return px;
}

inline char Badge(Visual v) {
    switch (v) {
    case Visual::kMoving: return 'M';
    case Visual::kPointing: return 'P';
    case Visual::kActing: return 'A';
    case Visual::kThinking: return 'T';
    case Visual::kWaiting: return 'W';
    default: return 'I';
    }
}

inline std::vector<uint8_t> LabelPill(const float colour[3], const std::string &label, Visual visual) {
    std::vector<uint8_t> px(size_t(kLabelW) * kLabelH * 4, 0);
    const int rr = 12;
    const uint8_t fill[4] = {uint8_t(12), uint8_t(14), uint8_t(18), uint8_t(210)};
    for (int y = 0; y < kLabelH; ++y)
        for (int x = 0; x < kLabelW; ++x) {
            int dx = 0, dy = 0;
            if (x < rr) dx = rr - x;
            else if (x >= kLabelW - rr) dx = x - (kLabelW - 1 - rr);
            if (y < rr) dy = rr - y;
            else if (y >= kLabelH - rr) dy = y - (kLabelH - 1 - rr);
            if (dx * dx + dy * dy > rr * rr && (dx || dy) && ((x < rr || x >= kLabelW - rr) && (y < rr || y >= kLabelH - rr)))
                continue;
            Plot(px, kLabelW, kLabelH, x, y, fill[0], fill[1], fill[2], fill[3]);
        }
    // accent bar on the left
    const uint8_t rgb[3] = {uint8_t(std::lround(std::clamp(double(colour[0]), 0.0, 1.0) * 255)),
                            uint8_t(std::lround(std::clamp(double(colour[1]), 0.0, 1.0) * 255)),
                            uint8_t(std::lround(std::clamp(double(colour[2]), 0.0, 1.0) * 255))};
    for (int y = 8; y < kLabelH - 8; ++y)
        for (int x = 8; x < 14; ++x) Plot(px, kLabelW, kLabelH, x, y, rgb[0], rgb[1], rgb[2], 255);
    std::string text = label.empty() ? "AI" : label;
    for (char &ch : text)
        if (ch < 32 || ch > 126) ch = '?';
    const int scale = 3;
    while (TextWidth(text, scale) > kLabelW - 80 && text.size() > 1) text.pop_back();
    const uint8_t white[3] = {240, 242, 245};
    DrawText(px, kLabelW, kLabelH, 22, (kLabelH - 7 * scale) / 2, text, white, scale);
    // state badge on the right
    const int bx = kLabelW - 36, by = (kLabelH - 22) / 2;
    for (int y = 0; y < 22; ++y)
        for (int x = 0; x < 22; ++x) {
            const double d = std::hypot(x - 10.5, y - 10.5) / 10.5;
            if (d > 1) continue;
            Plot(px, kLabelW, kLabelH, bx + x, by + y, rgb[0], rgb[1], rgb[2], d > 0.85 ? 255 : 200);
        }
    const uint8_t ink[3] = {12, 14, 18};
    DrawText(px, kLabelW, kLabelH, bx + 7, by + 3, std::string(1, Badge(visual)), ink, 2);
    return px;
}

}  // namespace aicursor
