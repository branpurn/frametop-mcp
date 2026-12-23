// Entities in standing space, converted to a FrameSpace immersive scene via FT_EV_PLACED.
#pragma once

#include "mat.h"
#include "protocol.h"
#include "shapes.h"

#include <algorithm>
#include <cstdio>
#include <map>
#include <string>
#include <vector>

namespace space3d {

constexpr uint32_t kSceneId = 1;
constexpr uint32_t kCursorId = 1;
constexpr uint32_t kCursorMesh = 1;
constexpr uint32_t kCursorMat = 1;
constexpr uint32_t kCursorConeMesh = 2;
constexpr uint32_t kCursorConeMat = 2;
constexpr uint32_t kCursorConeId = 2;
constexpr uint32_t kFirstUser = 10;
constexpr float kSceneM = 20;

struct Entity {
    uint32_t id = 0, mesh = 0, material = 0;
    std::string kind, label;
    bool asset = false;
    float x = 0, y = 1, z = -1;
    float sx = 1, sy = 1, sz = 1, yaw = 0;
    float rgb[3] = {0.22f, 0.86f, 0.38f};
    float opacity = 1;
};

struct Cursor {
    float x = 0, y = 1.4f, z = -0.85f;
    float from[3] = {0, 1.4f, -0.85f}, to[3] = {0, 1.4f, -0.85f};
    double t0 = 0, t1 = 0;
    bool shown = true;
};

inline void Mix3(const float a[3], const float b[3], double t, float out[3]) {
    t = std::clamp(t, 0.0, 1.0);
    const double u = t * t * (3 - 2 * t);
    for (int i = 0; i < 3; ++i) out[i] = float(a[i] + (b[i] - a[i]) * u);
}

struct World {
    bool placed = false, connected = false, assets = false;
    float scene_from_room[12];   // standing -> scene (inverse of FT_EV_PLACED)
    float room_from_scene[12];   // scene -> standing
    Cursor cursor;
    std::vector<Entity> entities;
    uint32_t next_id = kFirstUser;
    uint32_t next_mesh = 20, next_mat = 20;
    std::map<std::string, uint32_t> kind_mesh;

    World() {
        Identity(scene_from_room);
        Identity(room_from_scene);
    }

    void SetPlaced(const float pose[12]) {
        Copy(pose, room_from_scene);
        InvertRigid(pose, scene_from_room);
        placed = true;
    }

    void StandingToScene(float x, float y, float z, float out[3]) const {
        Xform(scene_from_room, x, y, z, out);
    }

    void AtCursor(double now, float out[3]) const {
        if (now >= cursor.t1 || cursor.t1 <= cursor.t0) {
            out[0] = cursor.to[0], out[1] = cursor.to[1], out[2] = cursor.to[2];
            return;
        }
        Mix3(cursor.from, cursor.to, (now - cursor.t0) / (cursor.t1 - cursor.t0), out);
    }

    void MoveCursor(float x, float y, float z, int ms, double now) {
        float here[3];
        AtCursor(now, here);
        cursor.from[0] = here[0], cursor.from[1] = here[1], cursor.from[2] = here[2];
        cursor.to[0] = x, cursor.to[1] = y, cursor.to[2] = z;
        cursor.x = x, cursor.y = y, cursor.z = z;
        cursor.t0 = now;
        cursor.t1 = now + (ms < 0 ? 200 : ms) / 1000.0;
        cursor.shown = true;
    }

    Entity *Find(uint32_t id) {
        for (Entity &e : entities)
            if (e.id == id) return &e;
        return nullptr;
    }

    Entity *Spawn(const Command &cmd) {
        Entity e;
        e.id = next_id++;
        e.kind = cmd.kind_name.empty() ? (cmd.model.empty() ? "box" : "model") : cmd.kind_name;
        e.label = cmd.label;
        e.asset = cmd.model.size() != 0;
        e.x = cmd.x, e.y = cmd.y, e.z = cmd.z;
        e.sx = cmd.sx, e.sy = cmd.sy, e.sz = cmd.sz, e.yaw = cmd.yaw;
        e.rgb[0] = cmd.colour[0], e.rgb[1] = cmd.colour[1], e.rgb[2] = cmd.colour[2];
        e.opacity = cmd.opacity;
        entities.push_back(e);
        return &entities.back();
    }

    bool Remove(uint32_t id) {
        for (size_t i = 0; i < entities.size(); ++i)
            if (entities[i].id == id) {
                entities.erase(entities.begin() + int(i));
                return true;
            }
        return false;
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
        float p[3];
        AtCursor(now, p);
        char buf[256];
        std::snprintf(buf, sizeof buf,
                      "{\"ok\":true,\"available\":%s,\"placed\":%s,\"assets\":%s,"
                      "\"cursor\":[%.4f,%.4f,%.4f],\"n\":%u}",
                      connected ? "true" : "false", placed ? "true" : "false",
                      assets ? "true" : "false", p[0], p[1], p[2], unsigned(entities.size()));
        return buf;
    }

    std::string List() const {
        std::string out = "{\"ok\":true,\"entities\":[";
        char buf[240];
        for (size_t i = 0; i < entities.size(); ++i) {
            const Entity &e = entities[i];
            if (i) out += ",";
            std::snprintf(buf, sizeof buf,
                          "{\"id\":%u,\"kind\":%s,\"x\":%.4f,\"y\":%.4f,\"z\":%.4f,\"opacity\":%.3f}",
                          e.id, Quote(e.kind.empty() ? "model" : e.kind).c_str(), e.x, e.y, e.z, e.opacity);
            out += buf;
        }
        return out + "]}";
    }
};

}  // namespace space3d
