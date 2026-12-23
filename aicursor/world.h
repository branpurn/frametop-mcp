// The AI cursors as they stand: who is shown, where they are going, and the glide between.
// No SteamVR. Header only.
#pragma once

#include "../together/points/surface.h"
#include "protocol.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <vector>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace aicursor {

constexpr double kFrameS = 1.0 / 60;
constexpr double kIdleS = 30;         // default auto-fade; 0 disables it (World::idle_s)
constexpr double kFadeS = 0.35;       // hide/show alpha
constexpr double kLiftM = 0.003;      // off the panel, as ft-roompoints
constexpr uint32_t kSortOrder = 31;   // above Together's 30, below the hands (100)
constexpr double kMarkM = 0.028;      // reticle width in metres
constexpr double kLabelM = 0.12;      // label pill width

// Distinct from Together's four place colours (avatar/abstract/colour.h).
inline const float *SlotColour(int slot) {
    static const float kColour[kClientsMax][3] = {
        {0.22f, 0.86f, 0.38f}, {0.12f, 0.48f, 0.98f}, {0.98f, 0.84f, 0.12f}, {0.18f, 0.92f, 0.78f},
        {0.95f, 0.22f, 0.55f}, {0.62f, 0.28f, 0.98f}, {0.98f, 0.45f, 0.10f}, {0.95f, 0.95f, 0.95f},
    };
    return kColour[((slot % kClientsMax) + kClientsMax) % kClientsMax];
}

struct Vec3 {
    double x = 0, y = 0, z = 0;
};

inline Vec3 Mix(Vec3 a, Vec3 b, double t) {
    t = std::clamp(t, 0.0, 1.0);
    const double u = t * t * (3 - 2 * t);   // smoothstep
    return {a.x + (b.x - a.x) * u, a.y + (b.y - a.y) * u, a.z + (b.z - a.z) * u};
}

inline double Pulse(double now, double period) {
    const double t = std::fmod(std::max(0.0, now), period) / period;
    return 0.45 + 0.55 * (0.5 - 0.5 * std::cos(t * 2 * M_PI));
}

struct Target {
    Where kind = Where::kNone;
    std::string panel;
    double x = 0.5, y = 0.5, z = 0;
    Vec3 world{};
    bool has_world = false;
};

struct PanelPose {
    bool ok = false;
    points::Place abs{};
    points::Surface surface{};
};

struct Client {
    std::string id, label = "AI";
    float colour[3] = {0.22f, 0.86f, 0.38f};
    Visual visual = Visual::kIdle;
    Target from, to;
    double t0 = 0, t1 = 0;
    bool shown = false, colour_set = false;
    double alpha = 0, idle_at = 0;
    int slot = 0;
};

inline Target Of(const Command &c) {
    Target t;
    t.kind = c.where, t.panel = c.panel, t.x = c.x, t.y = c.y, t.z = c.z;
    return t;
}

inline Vec3 Logical(const Target &t) {
    if (t.kind == Where::kRoom) return {t.x, t.y, t.z};
    if (t.kind == Where::kPanel) return {t.x, t.y, kLiftM};
    return {0, 0, 0};
}

inline Vec3 PanelWorld(const PanelPose &p, double x, double y) {
    const points::Place on = points::On(p.surface, x, y, kLiftM);
    const points::Place w = points::Then(p.abs, on);
    return {w.m[0][3], w.m[1][3], w.m[2][3]};
}

struct World {
    bool killed = false, worn = true;
    double idle_s = kIdleS;   // seconds; 0 = never auto-fade
    std::map<std::string, PanelPose> panels;
    std::vector<Client> clients;

    void SetPanel(const std::string &key, const PanelPose &p) { panels[key] = p; }

    Vec3 WorldPos(const Target &t) const {
        if (t.kind == Where::kRoom) return {t.x, t.y, t.z};
        if (t.kind == Where::kPanel) {
            if (t.has_world) return t.world;
            auto it = panels.find(t.panel);
            if (it != panels.end() && it->second.ok) return PanelWorld(it->second, t.x, t.y);
        }
        return Logical(t);
    }

    Client *Find(const std::string &id) {
        for (Client &c : clients)
            if (c.id == id) return &c;
        return nullptr;
    }
    const Client *Find(const std::string &id) const {
        for (const Client &c : clients)
            if (c.id == id) return &c;
        return nullptr;
    }
    Client *Make(const std::string &id) {
        if (Client *c = Find(id)) return c;
        if (int(clients.size()) >= kClientsMax) return nullptr;
        Client c;
        c.id = id, c.slot = int(clients.size());
        const float *col = SlotColour(c.slot);
        c.colour[0] = col[0], c.colour[1] = col[1], c.colour[2] = col[2];
        clients.push_back(c);
        return &clients.back();
    }

    Target AtTarget(const Client &c, double now) const {
        if (c.to.kind == Where::kNone) return c.to;
        if (now >= c.t1 || c.t1 <= c.t0) return c.to;
        const bool same = c.from.kind == c.to.kind &&
                          (c.to.kind != Where::kPanel || c.from.panel == c.to.panel);
        const double u = (now - c.t0) / (c.t1 - c.t0);
        if (same) {
            const Vec3 a = Logical(c.from), b = Logical(c.to);
            const Vec3 p = Mix(a, b, u);
            Target t = c.to;
            t.x = p.x, t.y = p.y, t.z = p.z;
            return t;
        }
        const Vec3 a = WorldPos(c.from), b = WorldPos(c.to);
        const Vec3 p = Mix(a, b, u);
        Target t;
        t.kind = Where::kRoom;
        t.x = p.x, t.y = p.y, t.z = p.z;
        t.has_world = true;
        t.world = p;
        return t;
    }

    Visual DrawnVisual(const Client &c, double now) const {
        if (c.visual != Visual::kIdle && c.visual != Visual::kMoving) return c.visual;
        if (c.to.kind != Where::kNone && now < c.t1) return Visual::kMoving;
        return c.visual;
    }

    double DrawnAlpha(const Client &c, double now) const {
        if (killed || !worn || !c.shown) return 0;
        double a = c.alpha;
        const Visual v = DrawnVisual(c, now);
        if (v == Visual::kThinking) a *= Pulse(now, 1.2);
        else if (v == Visual::kWaiting) a *= Pulse(now, 2.4);
        return std::clamp(a, 0.0, 1.0);
    }

    void Tick(double now) {
        for (Client &c : clients) {
            if (killed || !worn) {
                c.alpha = 0, c.shown = false;
                continue;
            }
            if (c.shown && idle_s > 0 && now - c.idle_at >= idle_s) c.shown = false;
            const double want = c.shown ? 1.0 : 0.0;
            const double step = kFrameS / kFadeS;
            if (c.alpha < want) c.alpha = std::min(want, c.alpha + step);
            else if (c.alpha > want) c.alpha = std::max(want, c.alpha - step);
        }
    }

    bool Apply(const Command &cmd, double now, std::string &err) {
        err.clear();
        if (cmd.kind == Kind::kBad) return err = cmd.why.empty() ? "unknown" : cmd.why, false;
        if (cmd.kind == Kind::kKill) return killed = true, true;
        if (cmd.kind == Kind::kUnkill) return killed = false, true;
        if (cmd.kind == Kind::kStatus || cmd.kind == Kind::kQuit) return true;
        if (cmd.kind == Kind::kIdle) return idle_s = cmd.x, true;
        if (killed && cmd.kind != Kind::kHide) return err = "killed", false;
        Client *c = (cmd.kind == Kind::kShow || cmd.kind == Kind::kMove) ? Make(cmd.id) : Find(cmd.id);
        if (!c) return err = (cmd.kind == Kind::kShow || cmd.kind == Kind::kMove) ? "busy" : "id", false;
        if (cmd.kind == Kind::kHide) return c->shown = false, c->idle_at = now, true;
        if (cmd.kind == Kind::kShow) {
            c->shown = true, c->idle_at = now;
            if (cmd.has_label) c->label = cmd.label.empty() ? "AI" : cmd.label;
            return true;
        }
        if (cmd.kind == Kind::kLabel) return c->label = cmd.label, c->idle_at = now, true;
        if (cmd.kind == Kind::kColor) {
            c->colour[0] = cmd.colour[0], c->colour[1] = cmd.colour[1], c->colour[2] = cmd.colour[2];
            c->colour_set = true, c->idle_at = now;
            return true;
        }
        if (cmd.kind == Kind::kState) return c->visual = cmd.visual, c->idle_at = now, true;
        if (cmd.kind == Kind::kMove) {
            Target next = Of(cmd);
            if (next.kind == Where::kPanel) {
                auto it = panels.find(next.panel);
                if (it != panels.end() && it->second.ok) {
                    next.has_world = true;
                    next.world = PanelWorld(it->second, next.x, next.y);
                }
            } else if (next.kind == Where::kRoom) {
                next.has_world = true;
                next.world = {next.x, next.y, next.z};
            }
            c->from = AtTarget(*c, now);
            if (c->from.kind == Where::kNone) c->from = next;
            else if (c->from.kind != next.kind ||
                     (next.kind == Where::kPanel && c->from.panel != next.panel)) {
                const Vec3 a = WorldPos(c->from);
                c->from.kind = Where::kRoom;
                c->from.panel.clear();
                c->from.x = a.x, c->from.y = a.y, c->from.z = a.z;
                c->from.has_world = true, c->from.world = a;
            }
            c->to = next;
            c->t0 = now;
            c->t1 = now + (cmd.has_ms ? cmd.ms : kMsDefault) / 1000.0;
            c->shown = true;
            c->idle_at = now;
            if (c->visual == Visual::kIdle) c->visual = Visual::kMoving;
            return true;
        }
        return err = "unknown", false;
    }

    static std::string Quote(const std::string &s) {
        std::string o = "\"";
        for (unsigned char c : s) {
            if (c == '"' || c == '\\') o += '\\', o += char(c);
            else if (c >= 32 && c < 127) o += char(c);
        }
        return o + "\"";
    }

    std::string Status(double now) const {
        std::string out = "{\"killed\":";
        out += killed ? "true" : "false";
        out += ",\"worn\":";
        out += worn ? "true" : "false";
        out += ",\"clients\":[";
        bool first = true;
        char buf[320];
        for (const Client &c : clients) {
            const Target t = AtTarget(c, now);
            const Visual v = DrawnVisual(c, now);
            const double a = DrawnAlpha(c, now);
            if (!first) out += ",";
            out += "{\"id\":" + Quote(c.id) + ",\"label\":" + Quote(c.label);
            std::snprintf(buf, sizeof buf,
                          ",\"state\":\"%s\",\"shown\":%s,\"kind\":\"%s\",\"panel\":", VisualName(v),
                          c.shown ? "true" : "false", t.kind == Where::kPanel ? "panel" : t.kind == Where::kRoom ? "room" : "none");
            out += buf;
            out += Quote(t.panel);
            std::snprintf(buf, sizeof buf, ",\"x\":%.4f,\"y\":%.4f,\"z\":%.4f,\"alpha\":%.3f,\"r\":%.3f,\"g\":%.3f,\"b\":%.3f}", t.x,
                          t.y, t.z, a, double(c.colour[0]), double(c.colour[1]), double(c.colour[2]));
            out += buf, first = false;
        }
        return out + "]}";
    }
};

// Panel point in the overlay's own frame: x,y in 0..1, lift metres in front. Same sum as
// together/points/surface.h, for a flat, curved, or (once composed) head-pinned panel.
inline points::Place OnPanel(const points::Surface &s, double x, double y) { return points::On(s, x, y, kLiftM); }

}  // namespace aicursor
