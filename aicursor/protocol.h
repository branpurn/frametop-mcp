// @ft_aicursor: one datagram is one command, a line of words or a JSON object. Header only.
//
//   show ID
//   hide ID
//   move ID panel KEY X Y [ms N]
//   move ID room X Y Z [ms N]
//   state ID idle|moving|pointing|acting|thinking|waiting
//   label ID TEXT
//   color ID R G B
//   idle SECONDS
//   kill    unkill    status    quit
//
// ID is [A-Za-z][A-Za-z0-9._-]{0,31}. KEY is a SteamVR overlay key (printable ASCII, no space).
// A datagram that starts with '{' is JSON: {"cmd":"move","id":"c1","panel":"...","x":0.5,"y":0.5,"ms":200}.
#pragma once

#include "../together/net/json.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace aicursor {

constexpr int kIdMax = 32, kLabelMax = 24, kKeyMax = 127, kMsMax = 10000, kMsDefault = 200;
constexpr int kClientsMax = 8;

enum class Kind { kBad, kShow, kHide, kMove, kState, kLabel, kColor, kKill, kUnkill, kStatus, kQuit, kIdle };
enum class Where { kNone, kPanel, kRoom };
enum class Visual { kIdle, kMoving, kPointing, kActing, kThinking, kWaiting };

inline const char *VisualName(Visual v) {
    switch (v) {
    case Visual::kIdle: return "idle";
    case Visual::kMoving: return "moving";
    case Visual::kPointing: return "pointing";
    case Visual::kActing: return "acting";
    case Visual::kThinking: return "thinking";
    case Visual::kWaiting: return "waiting";
    }
    return "idle";
}

inline bool VisualFrom(const std::string &s, Visual &out) {
    if (s == "idle") return out = Visual::kIdle, true;
    if (s == "moving") return out = Visual::kMoving, true;
    if (s == "pointing") return out = Visual::kPointing, true;
    if (s == "acting") return out = Visual::kActing, true;
    if (s == "thinking") return out = Visual::kThinking, true;
    if (s == "waiting") return out = Visual::kWaiting, true;
    return false;
}

inline bool IdOk(const std::string &id) {
    if (id.empty() || id.size() > size_t(kIdMax) || !std::isalpha(static_cast<unsigned char>(id[0]))) return false;
    for (unsigned char c : id)
        if (!std::isalnum(c) && c != '.' && c != '_' && c != '-') return false;
    return true;
}

inline bool KeyOk(const std::string &key) {
    if (key.empty() || key.size() > size_t(kKeyMax)) return false;
    for (unsigned char c : key)
        if (c < 0x21 || c > 0x7e) return false;
    return true;
}

inline bool Finite01(double v) { return std::isfinite(v) && v >= 0 && v <= 1; }
inline bool Finite(double v) { return std::isfinite(v); }

struct Command {
    Kind kind = Kind::kBad;
    Where where = Where::kNone;
    Visual visual = Visual::kIdle;
    std::string id, label, panel, why;
    double x = 0, y = 0, z = 0;
    int ms = kMsDefault;
    float colour[3] = {0, 0, 0};
    bool has_ms = false, has_colour = false, has_label = false;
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

inline bool ParseDouble(const std::string &s, double &out) {
    if (s.empty() || s.size() > 32) return false;
    char *end = nullptr;
    const double v = std::strtod(s.c_str(), &end);
    if (!end || end != s.c_str() + s.size() || !std::isfinite(v)) return false;
    return out = v, true;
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
    const std::string &cmd = w[0];
    if (cmd == "kill") return w.size() == 1 ? Just(Kind::kKill) : Bad("args");
    if (cmd == "unkill") return w.size() == 1 ? Just(Kind::kUnkill) : Bad("args");
    if (cmd == "status") return w.size() == 1 ? Just(Kind::kStatus) : Bad("args");
    if (cmd == "quit") return w.size() == 1 ? Just(Kind::kQuit) : Bad("args");
    if (cmd == "idle") {
        if (w.size() != 2) return Bad("args");
        double s;
        if (!ParseDouble(w[1], s) || s < 0 || s > 86400) return Bad("idle");
        Command c;
        c.kind = Kind::kIdle, c.x = s;
        return c;
    }
    if (cmd == "show") {
        if (w.size() < 2 || !IdOk(w[1])) return Bad("id");
        Command c;
        c.kind = Kind::kShow, c.id = w[1];
        if (w.size() >= 3) {
            std::string label = text.substr(text.find(w[1]) + w[1].size());
            while (!label.empty() && label.front() == ' ') label.erase(label.begin());
            if (label.size() > size_t(kLabelMax)) label.resize(kLabelMax);
            if (label.find('\n') != std::string::npos) return Bad("label");
            c.label = label, c.has_label = !label.empty();
        }
        return c;
    }
    if (cmd == "hide") {
        if (w.size() != 2 || !IdOk(w[1])) return Bad(w.size() != 2 ? "args" : "id");
        Command c;
        c.kind = Kind::kHide, c.id = w[1];
        return c;
    }
    if (cmd == "state") {
        if (w.size() != 3 || !IdOk(w[1])) return Bad("id");
        Command c;
        c.kind = Kind::kState, c.id = w[1];
        if (!VisualFrom(w[2], c.visual)) return Bad("state");
        return c;
    }
    if (cmd == "label") {
        if (w.size() < 3 || !IdOk(w[1])) return Bad("id");
        Command c;
        c.kind = Kind::kLabel, c.id = w[1], c.has_label = true;
        std::string label = text.substr(text.find(w[1]) + w[1].size());
        while (!label.empty() && label.front() == ' ') label.erase(label.begin());
        if (label.empty() || label.size() > size_t(kLabelMax) || label.find('\n') != std::string::npos) return Bad("label");
        return c.label = label, c;
    }
    if (cmd == "color") {
        if (w.size() != 5 || !IdOk(w[1])) return Bad("id");
        Command c;
        c.kind = Kind::kColor, c.id = w[1], c.has_colour = true;
        double r, g, b;
        if (!ParseDouble(w[2], r) || !ParseDouble(w[3], g) || !ParseDouble(w[4], b) || !Finite01(r) || !Finite01(g) || !Finite01(b))
            return Bad("color");
        c.colour[0] = float(r), c.colour[1] = float(g), c.colour[2] = float(b);
        return c;
    }
    if (cmd == "move") {
        if (w.size() < 3 || !IdOk(w[1])) return Bad("id");
        Command c;
        c.kind = Kind::kMove, c.id = w[1];
        auto take_ms = [&](size_t at) -> bool {
            if (at >= w.size()) return true;
            if (at + 1 >= w.size() || w[at] != "ms" || !ParseMs(w[at + 1], c.ms) || at + 2 != w.size()) return false;
            return c.has_ms = true, true;
        };
        if (w[2] == "panel") {
            if (w.size() < 6 || !KeyOk(w[3])) return Bad("panel");
            c.where = Where::kPanel, c.panel = w[3];
            if (!ParseDouble(w[4], c.x) || !ParseDouble(w[5], c.y) || !Finite01(c.x) || !Finite01(c.y)) return Bad("xy");
            if (!take_ms(6)) return Bad("ms");
            return c;
        }
        if (w[2] == "room") {
            if (w.size() < 6) return Bad("args");
            c.where = Where::kRoom;
            if (!ParseDouble(w[3], c.x) || !ParseDouble(w[4], c.y) || !ParseDouble(w[5], c.z) || !Finite(c.x) || !Finite(c.y) || !Finite(c.z))
                return Bad("xyz");
            if (std::fabs(c.x) > 100 || std::fabs(c.y) > 100 || std::fabs(c.z) > 100) return Bad("xyz");
            if (!take_ms(6)) return Bad("ms");
            return c;
        }
        return Bad("where");
    }
    return Bad("unknown");
}

inline Command ParseJson(const std::string &text) {
    json::Value v;
    if (!json::Parse(text, v) || v.type != json::Value::kObject) return Bad("json");
    const std::string cmd = v["cmd"].text();
    auto id_of = [&]() -> std::string { return v["id"].text(); };
    if (cmd == "kill") return Just(Kind::kKill);
    if (cmd == "unkill") return Just(Kind::kUnkill);
    if (cmd == "status") return Just(Kind::kStatus);
    if (cmd == "quit") return Just(Kind::kQuit);
    if (cmd == "idle") {
        Command c;
        c.kind = Kind::kIdle;
        const double s = v["seconds"].type == json::Value::kNumber ? v["seconds"].number : v["s"].number;
        if (!std::isfinite(s) || s < 0 || s > 86400) return Bad("idle");
        return c.x = s, c;
    }
    Command c;
    c.id = id_of();
    if (cmd == "show") {
        if (!IdOk(c.id)) return Bad("id");
        c.kind = Kind::kShow;
        if (v["label"].type == json::Value::kString) {
            c.label = v["label"].text();
            if (c.label.size() > size_t(kLabelMax)) c.label.resize(kLabelMax);
            if (c.label.find('\n') != std::string::npos) return Bad("label");
            c.has_label = !c.label.empty();
        }
        return c;
    }
    if (cmd == "hide") return IdOk(c.id) ? (c.kind = Kind::kHide, c) : Bad("id");
    if (cmd == "state") {
        if (!IdOk(c.id) || !VisualFrom(v["state"].text(), c.visual)) return Bad(IdOk(c.id) ? "state" : "id");
        return c.kind = Kind::kState, c;
    }
    if (cmd == "label") {
        if (!IdOk(c.id) || v["label"].type != json::Value::kString) return Bad("id");
        c.kind = Kind::kLabel, c.has_label = true, c.label = v["label"].text();
        if (c.label.empty() || c.label.size() > size_t(kLabelMax) || c.label.find('\n') != std::string::npos) return Bad("label");
        return c;
    }
    if (cmd == "color") {
        if (!IdOk(c.id) || v["r"].type != json::Value::kNumber || v["g"].type != json::Value::kNumber || v["b"].type != json::Value::kNumber)
            return Bad("color");
        const double r = v["r"].number, g = v["g"].number, b = v["b"].number;
        if (!Finite01(r) || !Finite01(g) || !Finite01(b)) return Bad("color");
        c.kind = Kind::kColor, c.has_colour = true;
        c.colour[0] = float(r), c.colour[1] = float(g), c.colour[2] = float(b);
        return c;
    }
    if (cmd == "move") {
        if (!IdOk(c.id)) return Bad("id");
        c.kind = Kind::kMove;
        if (v["ms"].type == json::Value::kNumber) {
            const double ms = v["ms"].number;
            if (!std::isfinite(ms) || ms < 0 || ms > kMsMax || ms != std::floor(ms)) return Bad("ms");
            c.ms = int(ms), c.has_ms = true;
        }
        if (v["panel"].type == json::Value::kString) {
            c.where = Where::kPanel, c.panel = v["panel"].text();
            if (!KeyOk(c.panel) || v["x"].type != json::Value::kNumber || v["y"].type != json::Value::kNumber) return Bad("panel");
            c.x = v["x"].number, c.y = v["y"].number;
            if (!Finite01(c.x) || !Finite01(c.y)) return Bad("xy");
            return c;
        }
        if (v["x"].type == json::Value::kNumber && v["y"].type == json::Value::kNumber && v["z"].type == json::Value::kNumber) {
            c.where = Where::kRoom, c.x = v["x"].number, c.y = v["y"].number, c.z = v["z"].number;
            if (!Finite(c.x) || !Finite(c.y) || !Finite(c.z) || std::fabs(c.x) > 100 || std::fabs(c.y) > 100 || std::fabs(c.z) > 100)
                return Bad("xyz");
            return c;
        }
        return Bad("where");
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

}  // namespace aicursor
