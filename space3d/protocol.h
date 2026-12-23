// @ft_space3d datagrams: a line of words or a JSON object. Header only.
#pragma once

#include "../together/net/json.h"

#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace space3d {

constexpr int kMsMax = 10000, kMsDefault = 200, kLabelMax = 48;
constexpr double kDeg = 3.14159265358979323846 / 180.0;

enum class Kind { kBad, kStatus, kQuit, kCursor, kSpawn, kUpdate, kRemove, kList, kChaperone };

struct Command {
    Kind kind = Kind::kBad;
    std::string why, kind_name, label, model;
    uint32_t id = 0;
    double x = 0, y = 1, z = -1;
    double sx = 1, sy = 1, sz = 1, yaw = 0;
    float colour[3] = {0.22f, 0.86f, 0.38f};
    float opacity = 1;
    int ms = kMsDefault;
    bool has_xyz = false, has_scale = false, has_rot = false, has_colour = false, has_opacity = false, has_ms = false;
};

inline std::vector<std::string> Words(const std::string &s) {
    std::vector<std::string> out;
    size_t i = 0;
    while (i < s.size()) {
        while (i < s.size() && s[i] == ' ') ++i;
        if (i >= s.size()) break;
        const size_t j = s.find(' ', i);
        out.push_back(s.substr(i, (j == std::string::npos ? s.size() : j) - i));
        i = j == std::string::npos ? s.size() : j;
    }
    return out;
}

inline bool ParseDouble(const std::string &s, double &out) {
    if (s.empty() || s.size() > 32) return false;
    char *end = nullptr;
    const double v = std::strtod(s.c_str(), &end);
    if (!end || end != s.c_str() + s.size() || !std::isfinite(v)) return false;
    return out = v, true;
}

inline bool ParseMs(const std::string &s, int &ms) {
    if (s.empty() || s.size() > 5) return false;
    int v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + (c - '0');
    }
    if (v > kMsMax) return false;
    return ms = v, true;
}

inline bool KindOk(const std::string &k) {
    return k == "box" || k == "sphere" || k == "cylinder" || k == "cone" || k == "plane";
}

inline Command Bad(const char *why) {
    Command c;
    c.kind = Kind::kBad;
    c.why = why;
    return c;
}

inline Command Just(Kind k) {
    Command c;
    c.kind = k;
    return c;
}

inline Command ParseLine(const std::string &text) {
    const std::vector<std::string> w = Words(text);
    if (w.empty()) return Bad("empty");
    if (w[0] == "status") return w.size() == 1 ? Just(Kind::kStatus) : Bad("args");
    if (w[0] == "quit") return w.size() == 1 ? Just(Kind::kQuit) : Bad("args");
    if (w[0] == "list") return w.size() == 1 ? Just(Kind::kList) : Bad("args");
    if (w[0] == "chaperone") return w.size() == 1 ? Just(Kind::kChaperone) : Bad("args");
    if (w[0] == "remove") {
        if (w.size() != 2) return Bad("args");
        double id;
        if (!ParseDouble(w[1], id) || id < 1 || id != std::floor(id)) return Bad("id");
        Command c;
        c.kind = Kind::kRemove, c.id = uint32_t(id);
        return c;
    }
    if (w[0] == "cursor") {
        if (w.size() < 5 || w[1] != "move") return Bad("args");
        Command c;
        c.kind = Kind::kCursor, c.has_xyz = true;
        if (!ParseDouble(w[2], c.x) || !ParseDouble(w[3], c.y) || !ParseDouble(w[4], c.z)) return Bad("xyz");
        if (std::fabs(c.x) > 100 || std::fabs(c.y) > 100 || std::fabs(c.z) > 100) return Bad("xyz");
        if (w.size() == 5) return c;
        if (w.size() != 7 || w[5] != "ms" || !ParseMs(w[6], c.ms)) return Bad("ms");
        return c.has_ms = true, c;
    }
    return Bad("unknown");
}

inline bool JsonXyz(const json::Value &v, const char *key, double &x, double &y, double &z) {
    const json::Value &a = v[key];
    if (a.type != json::Value::kArray || a.items.size() != 3) return false;
    if (a.items[0].type != json::Value::kNumber || a.items[1].type != json::Value::kNumber ||
        a.items[2].type != json::Value::kNumber)
        return false;
    x = a.items[0].number, y = a.items[1].number, z = a.items[2].number;
    return std::isfinite(x) && std::isfinite(y) && std::isfinite(z);
}

inline bool JsonRgb(const json::Value &v, float rgb[3]) {
    const json::Value &a = v["color"];
    if (a.type != json::Value::kArray || a.items.size() != 3) return false;
    for (int i = 0; i < 3; ++i) {
        if (a.items[i].type != json::Value::kNumber) return false;
        const double n = a.items[i].number;
        if (!std::isfinite(n) || n < 0 || n > 1) return false;
        rgb[i] = float(n);
    }
    return true;
}

inline Command ParseJson(const std::string &text) {
    json::Value v;
    if (!json::Parse(text, v) || v.type != json::Value::kObject) return Bad("json");
    const std::string cmd = v["cmd"].text();
    if (cmd == "status") return Just(Kind::kStatus);
    if (cmd == "quit") return Just(Kind::kQuit);
    if (cmd == "list") return Just(Kind::kList);
    if (cmd == "chaperone") return Just(Kind::kChaperone);
    Command c;
    if (v["ms"].type == json::Value::kNumber) {
        const double ms = v["ms"].number;
        if (!std::isfinite(ms) || ms < 0 || ms > kMsMax || ms != std::floor(ms)) return Bad("ms");
        c.ms = int(ms), c.has_ms = true;
    }
    if (cmd == "cursor" || cmd == "cursor_move") {
        if (!JsonXyz(v, "xyz", c.x, c.y, c.z) &&
            !(v["x"].type == json::Value::kNumber && v["y"].type == json::Value::kNumber &&
              v["z"].type == json::Value::kNumber &&
              (c.x = v["x"].number, c.y = v["y"].number, c.z = v["z"].number, true)))
            return Bad("xyz");
        if (!std::isfinite(c.x) || !std::isfinite(c.y) || !std::isfinite(c.z)) return Bad("xyz");
        return c.kind = Kind::kCursor, c.has_xyz = true, c;
    }
    if (cmd == "remove") {
        if (v["id"].type != json::Value::kNumber || v["id"].number < 1) return Bad("id");
        c.kind = Kind::kRemove, c.id = uint32_t(v["id"].number);
        return c;
    }
    if (cmd == "update") {
        if (v["id"].type != json::Value::kNumber || v["id"].number < 1) return Bad("id");
        c.kind = Kind::kUpdate, c.id = uint32_t(v["id"].number);
        if (JsonXyz(v, "xyz", c.x, c.y, c.z)) c.has_xyz = true;
        if (JsonXyz(v, "scale", c.sx, c.sy, c.sz)) c.has_scale = true;
        double yaw = 0, pitch = 0, roll = 0;
        if (JsonXyz(v, "rotation", yaw, pitch, roll)) c.yaw = yaw * kDeg, c.has_rot = true;
        (void)pitch, (void)roll;
        if (JsonRgb(v, c.colour)) c.has_colour = true;
        if (v["opacity"].type == json::Value::kNumber) {
            c.opacity = float(v["opacity"].number);
            if (c.opacity < 0 || c.opacity > 1) return Bad("opacity");
            c.has_opacity = true;
        }
        if (v["label"].type == json::Value::kString) {
            c.label = v["label"].text();
            if (c.label.size() > size_t(kLabelMax)) c.label.resize(kLabelMax);
        }
        return c;
    }
    if (cmd == "spawn") {
        c.kind = Kind::kSpawn;
        if (v["kind"].type == json::Value::kString) {
            c.kind_name = v["kind"].text();
            if (!KindOk(c.kind_name)) return Bad("kind");
        } else if (v["model"].type == json::Value::kString) {
            c.model = v["model"].text();
            if (c.model.empty() || c.model.find("://") != std::string::npos) return Bad("model");
        } else
            return Bad("kind");
        if (JsonXyz(v, "xyz", c.x, c.y, c.z)) c.has_xyz = true;
        if (JsonXyz(v, "scale", c.sx, c.sy, c.sz)) c.has_scale = true;
        double yaw = 0, pitch = 0, roll = 0;
        if (JsonXyz(v, "rotation", yaw, pitch, roll)) c.yaw = yaw * kDeg, c.has_rot = true;
        (void)pitch, (void)roll;
        if (JsonRgb(v, c.colour)) c.has_colour = true;
        if (v["opacity"].type == json::Value::kNumber) {
            c.opacity = float(v["opacity"].number);
            if (c.opacity < 0 || c.opacity > 1) return Bad("opacity");
            c.has_opacity = true;
        }
        if (v["label"].type == json::Value::kString) {
            c.label = v["label"].text();
            if (c.label.size() > size_t(kLabelMax)) c.label.resize(kLabelMax);
        }
        return c;
    }
    return Bad("unknown");
}

inline Command Parse(const std::string &raw) {
    std::string text = raw;
    while (!text.empty() && (text.back() == '\n' || text.back() == '\r' || text.back() == ' ')) text.pop_back();
    size_t i = 0;
    while (i < text.size() && text[i] == ' ') ++i;
    if (i) text.erase(0, i);
    if (text.empty()) return Bad("empty");
    return text[0] == '{' ? ParseJson(text) : ParseLine(text);
}

}  // namespace space3d
