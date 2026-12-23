// Push World into FrameSpace: immersive scene, cursor (sphere+cone), user primitives.
#pragma once

#include "client.h"
#include "shapes.h"
#include "world.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace space3d {

inline bool SendMesh(Conn &c, uint32_t id, const Mesh &mesh) {
    ft_part part{0, uint32_t(mesh.idx.size()), 0};
    const void *src[5] = {mesh.pos.data(), mesh.nrm.data(), mesh.uv.data(), mesh.idx.data(), &part};
    const size_t sizes[5] = {mesh.pos.size() * 4, mesh.nrm.size() * 4, mesh.uv.size() * 4, mesh.idx.size() * 4,
                             sizeof part};
    const int fd = MemfdOf(src, sizes, 5);
    if (fd < 0) return false;
    ft_mesh m{id, uint32_t(mesh.pos.size() / 3), uint32_t(mesh.idx.size()), 1};
    const bool ok = c.Send(FT_MESH, &m, sizeof m, fd);
    close(fd);
    return ok;
}

inline void Unlit(ft_material &mat, uint32_t id, const float rgb[3], float emit = 0.8f) {
    std::memset(&mat, 0, sizeof mat);
    mat.id = id;
    mat.flags = FT_MAT_UNLIT | FT_MAT_BLEND | FT_MAT_DOUBLE_SIDED;
    mat.base[0] = rgb[0], mat.base[1] = rgb[1], mat.base[2] = rgb[2], mat.base[3] = 1;
    mat.emissive[0] = rgb[0] * emit, mat.emissive[1] = rgb[1] * emit, mat.emissive[2] = rgb[2] * emit;
    mat.roughness = 0.4f, mat.cutoff = 0.5f, mat.normal_scale = 1;
}

inline bool SendMaterial(Conn &c, const ft_material &mat) { return c.Send(FT_MATERIAL, &mat, sizeof mat); }

inline bool SendEntity(Conn &c, uint32_t id, uint32_t scene, uint32_t parent, const char *name) {
    ft_entity e{};
    e.id = id, e.scene = scene, e.parent = parent;
    std::snprintf(e.name, sizeof e.name, "%s", name ? name : "");
    return c.Send(FT_ENTITY, &e, sizeof e);
}

inline bool SendModel(Conn &c, uint32_t id, uint32_t mesh, uint32_t mat) {
    ft_model m{};
    m.id = id, m.mesh = mesh, m.count = 1, m.materials[0] = mat;
    return c.Send(FT_MODEL, &m, sizeof m);
}

inline bool SendXform(Conn &c, uint32_t id, const float m[12]) {
    ft_transform t;
    t.id = id;
    std::memcpy(t.m, m, sizeof t.m);
    return c.Send(FT_TRANSFORM, &t, sizeof t);
}

inline bool SendOpacity(Conn &c, uint32_t id, float o) {
    ft_opacity p{id, o};
    return c.Send(FT_OPACITY, &p, sizeof p);
}

inline bool Commit(Conn &c) { return c.Send(FT_COMMIT, nullptr, 0); }

inline bool StandingXform(const World &w, float x, float y, float z, float sx, float sy, float sz, float yaw,
                          float out[12]) {
    float local[3];
    w.StandingToScene(x, y, z, local);
    TRS(local[0], local[1], local[2], sx, sy, sz, yaw, out);
    return true;
}

inline bool OpenScene(Conn &c, World &w, const char *title) {
    ft_scene s{};
    s.id = kSceneId;
    s.kind = FT_IMMERSIVE;
    s.size[0] = s.size[1] = s.size[2] = kSceneM;
    std::snprintf(s.title, sizeof s.title, "%s", title ? title : "mcp");
    if (!c.Send(FT_SCENE, &s, sizeof s)) return false;
    uint16_t type = 0;
    std::vector<uint8_t> payload;
    for (int i = 0; i < 8; ++i) {
        const int r = c.Recv(type, payload, 2000);
        if (r <= 0) return c.err = "no placed", false;
        if (type == FT_EV_ERROR) return c.err = "placed error", false;
        if (type != FT_EV_PLACED) continue;
        if (payload.size() < sizeof(ft_ev_placed)) return c.err = "placed size", false;
        ft_ev_placed p{};
        std::memcpy(&p, payload.data(), sizeof p);
        w.SetPlaced(p.pose);
        return true;
    }
    return c.err = "no placed", false;
}

inline bool EnsureKindMesh(Conn &c, World &w, const std::string &kind, uint32_t &mesh) {
    auto it = w.kind_mesh.find(kind);
    if (it != w.kind_mesh.end()) return mesh = it->second, true;
    Mesh m;
    if (!KindMesh(kind, m)) return false;
    mesh = w.next_mesh++;
    if (!SendMesh(c, mesh, m)) return false;
    w.kind_mesh[kind] = mesh;
    return true;
}

inline bool PushEntity(Conn &c, World &w, Entity &e) {
    uint32_t mesh = 0;
    if (e.asset) return c.err = "asset unavailable", false;
    if (!EnsureKindMesh(c, w, e.kind.empty() ? "box" : e.kind, mesh)) return false;
    const uint32_t mat = w.next_mat++;
    ft_material material;
    Unlit(material, mat, e.rgb, 0.35f);
    if (!SendMaterial(c, material)) return false;
    if (!SendEntity(c, e.id, kSceneId, 0, e.label.empty() ? e.kind.c_str() : e.label.c_str())) return false;
    if (!SendModel(c, e.id, mesh, mat)) return false;
    float m[12];
    StandingXform(w, e.x, e.y, e.z, e.sx, e.sy, e.sz, float(e.yaw), m);
    if (!SendXform(c, e.id, m)) return false;
    if (!SendOpacity(c, e.id, e.opacity)) return false;
    e.mesh = mesh, e.material = mat;
    return true;
}

inline bool PushCursor(Conn &c, World &w, double now) {
    float p[3];
    w.AtCursor(now, p);
    float m[12];
    StandingXform(w, p[0], p[1], p[2], 0.08f, 0.08f, 0.08f, 0, m);
    if (!SendXform(c, kCursorId, m)) return false;
    float cone[12];
    StandingXform(w, p[0], p[1] - 0.04f, p[2], 0.04f, 0.08f, 0.04f, 0, cone);
    if (!SendXform(c, kCursorConeId, cone)) return false;
    return Commit(c);
}

inline bool BootstrapCursor(Conn &c, World &w) {
    Mesh sph = Sphere(0.5f, 8), cone = Cone(1, 0.4f, 10);
    if (!SendMesh(c, kCursorMesh, sph) || !SendMesh(c, kCursorConeMesh, cone)) return false;
    const float green[3] = {0.22f, 0.86f, 0.38f};
    ft_material a, b;
    Unlit(a, kCursorMat, green, 1.1f);
    Unlit(b, kCursorConeMat, green, 0.9f);
    if (!SendMaterial(c, a) || !SendMaterial(c, b)) return false;
    if (!SendEntity(c, kCursorId, kSceneId, 0, "cursor")) return false;
    if (!SendEntity(c, kCursorConeId, kSceneId, kCursorId, "cursor-cone")) return false;
    if (!SendModel(c, kCursorId, kCursorMesh, kCursorMat)) return false;
    if (!SendModel(c, kCursorConeId, kCursorConeMesh, kCursorConeMat)) return false;
    return PushCursor(c, w, 0);
}

inline bool Replay(Conn &c, World &w) {
    if (!BootstrapCursor(c, w)) return false;
    for (Entity &e : w.entities)
        if (!PushEntity(c, w, e)) return false;
    return Commit(c);
}

}  // namespace space3d
