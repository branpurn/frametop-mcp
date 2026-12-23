// FrameSpace app protocol, FT_PROTO_VERSION 1. Public wire format only: this tree does not
// vendor FrameSpace. Packet = ft_head then the type's struct, on a SOCK_SEQPACKET socket
// whose abstract name is FRAMESPACE_SOCKET (or $FRAMESPACE_SOCKET).
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define FRAMESPACE_SOCKET "framespace_app"
#define FT_PROTO_VERSION 1
#define FT_MAX_PACKET 4096
#define FT_NAME 64
#define FT_MAX_MODEL_MATERIALS 64

enum ft_type {
    FT_HELLO = 1,
    FT_SCENE = 2,
    FT_SCENE_GONE = 3,
    FT_MESH = 4,
    FT_TEXTURE = 5,
    FT_MATERIAL = 6,
    FT_FREE = 7,
    FT_ENTITY = 8,
    FT_ENTITY_GONE = 9,
    FT_TRANSFORM = 10,
    FT_MODEL = 11,
    FT_INPUT = 12,
    FT_ENABLED = 13,
    FT_OPACITY = 14,
    FT_COMMIT = 15,
    FT_EV_WELCOME = 101,
    FT_EV_PLACED = 102,
    FT_EV_EVENT = 103,
    FT_EV_CLOSED = 104,
    FT_EV_ERROR = 105,
};

struct ft_head {
    uint16_t type;
    uint16_t pad;
    uint32_t size;
};

struct ft_hello {
    uint32_t version;
    char app[FT_NAME];
};

enum ft_scene_kind { FT_WINDOW = 1, FT_VOLUME = 2, FT_IMMERSIVE = 3 };

struct ft_scene {
    uint32_t id;
    uint32_t kind;
    float size[3];
    char title[FT_NAME];
};

struct ft_id {
    uint32_t id;
};

struct ft_mesh {
    uint32_t id;
    uint32_t vertices;
    uint32_t indices;
    uint32_t parts;
};

struct ft_part {
    uint32_t first;
    uint32_t count;
    uint32_t slot;
};

enum ft_material_flags {
    FT_MAT_UNLIT = 1,
    FT_MAT_DOUBLE_SIDED = 2,
    FT_MAT_BLEND = 4,
    FT_MAT_MASK = 8,
};

struct ft_material {
    uint32_t id;
    uint32_t flags;
    float base[4];
    float emissive[3];
    float metallic, roughness;
    float cutoff;
    float normal_scale;
    uint32_t base_tex, emissive_tex, normal_tex, mr_tex;
};

enum ft_free_kind { FT_FREE_MESH = 1, FT_FREE_TEXTURE = 2, FT_FREE_MATERIAL = 3 };

struct ft_free {
    uint32_t kind;
    uint32_t id;
};

struct ft_entity {
    uint32_t id;
    uint32_t scene;
    uint32_t parent;
    char name[FT_NAME];
};

struct ft_transform {
    uint32_t id;
    float m[12];
};

struct ft_model {
    uint32_t id;
    uint32_t mesh;
    uint32_t count;
    uint32_t materials[FT_MAX_MODEL_MATERIALS];
};

struct ft_opacity {
    uint32_t id;
    float opacity;
};

struct ft_ev_welcome {
    uint32_t version;
};

struct ft_ev_placed {
    uint32_t scene;
    float pose[12];
    float size[3];
};

struct ft_ev_error {
    uint32_t code;
    char text[200];
};

#ifdef __cplusplus
}
#endif
