// ft-space3d protocol, standing<->scene, live chaperone adapter, and a SOCK_SEQPACKET mock
// FrameSpace server. No headset, no FrameSpace install.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "../space3d/chaperone.h"
#include "../space3d/client.h"
#include "../space3d/mat.h"
#include "../space3d/protocol.h"
#include "../space3d/scene.h"
#include "../space3d/shapes.h"
#include "../space3d/world.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <vector>

using namespace space3d;

static int failed = 0;
static void check(const char *what, bool ok) {
    failed += !ok;
    std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
}

static bool near(double a, double b, double by = 1e-4) { return std::fabs(a - b) <= by; }

static void protocol() {
    Command c = Parse("status");
    check("status", c.kind == Kind::kStatus);
    c = Parse("cursor move 0.1 1.5 -0.8 ms 0");
    check("cursor move", c.kind == Kind::kCursor && near(c.x, 0.1) && near(c.z, -0.8) && c.has_ms && c.ms == 0);
    c = Parse("{\"cmd\":\"spawn\",\"kind\":\"box\",\"xyz\":[0,1,-1],\"color\":[0.2,0.8,0.4]}");
    check("JSON spawn box", c.kind == Kind::kSpawn && c.kind_name == "box" && near(c.y, 1) && c.has_colour);
    c = Parse("remove 3");
    check("remove", c.kind == Kind::kRemove && c.id == 3);
    check("bad kind", Parse("{\"cmd\":\"spawn\",\"kind\":\"torus\"}").kind == Kind::kBad);
    check("unknown line", Parse("explode").kind == Kind::kBad);
}

static void math_and_world() {
    float id[12], inv[12], p[3];
    Identity(id);
    InvertRigid(id, inv);
    Xform(inv, 1, 2, 3, p);
    check("identity inverse keeps a point", near(p[0], 1) && near(p[1], 2) && near(p[2], 3));
    float placed[12];
    Identity(placed);
    placed[3] = 0.5f, placed[7] = 0, placed[11] = -1;  // scene origin 0.5 m right, 1 m forward in standing
    World w;
    w.SetPlaced(placed);
    w.StandingToScene(0.5f, 1.2f, -1.f, p);
    check("standing at the scene origin is (0,y,0) in the scene", near(p[0], 0) && near(p[1], 1.2) && near(p[2], 0));
    w.MoveCursor(0, 1.4f, -0.85f, 1000, 1);
    w.MoveCursor(1, 1.4f, -0.85f, 1000, 1);
    float mid[3];
    w.AtCursor(1.5, mid);
    check("cursor glides in standing space", near(mid[0], 0.5, 0.05) && near(mid[1], 1.4, 0.05));
    Command spawn = Parse("{\"cmd\":\"spawn\",\"kind\":\"sphere\",\"xyz\":[0.2,1,-0.4]}");
    Entity *e = w.Spawn(spawn);
    check("spawn records an id", e && e->id >= kFirstUser && e->kind == "sphere");
    check("list names it", w.List().find("\"sphere\"") != std::string::npos);
    check("remove", w.Remove(e->id) && w.entities.empty());
}

static void shapes_and_chaperone() {
    Mesh b = Box(), s = Sphere(), cyl = Cylinder(), n = Cone(), p = Plane();
    check("box has triangles", b.idx.size() >= 36 && b.pos.size() >= 24 * 3);
    check("sphere has triangles", s.idx.size() >= 12);
    check("cylinder has triangles", cyl.idx.size() >= 12);
    check("plane is two triangles", p.idx.size() == 6);
    check("kind mesh", KindMesh("cone", n));
    struct Ctx {
        float sx = 2, sz = 1.5;
    } ctx;
    ChaperoneFns fn;
    fn.ctx = &ctx;
    fn.play_size = [](void *c, float *x, float *z) {
        auto *k = static_cast<Ctx *>(c);
        return *x = k->sx, *z = k->sz, true;
    };
    PlayArea a = FromLive(fn);
    check("live play area", a.ok && near(a.size_x, 2) && near(a.size_z, 1.5));
    check("corners from size", near(a.corners[0][0], -1) && near(a.corners[1][0], 1));
    check("json says ok", PlayAreaJson(a).find("\"ok\":true") != std::string::npos);
    ChaperoneFns none;
    check("missing live query is not ok", !FromLive(none).ok);
}

struct Mock {
    int listen = -1;
    std::string name;
    std::vector<uint16_t> types;
    bool hung = false;
    pthread_t th{};
    bool ok_thread = false;
};

static void *MockLoop(void *arg) {
    Mock *m = static_cast<Mock *>(arg);
    for (int n = 0; n < 2; ++n) {  // first session, then a reconnect
        const int c = accept4(m->listen, nullptr, nullptr, SOCK_CLOEXEC);
        if (c < 0) return nullptr;
        for (;;) {
            uint8_t buf[FT_MAX_PACKET];
            const ssize_t got = recv(c, buf, sizeof buf, 0);
            if (got <= 0) break;
            if (size_t(got) < sizeof(ft_head)) continue;
            ft_head h;
            std::memcpy(&h, buf, sizeof h);
            m->types.push_back(h.type);
            if (h.type == FT_HELLO) {
                ft_ev_welcome w{FT_PROTO_VERSION};
                ft_head rh{FT_EV_WELCOME, 0, sizeof w};
                uint8_t pkt[sizeof rh + sizeof w];
                std::memcpy(pkt, &rh, sizeof rh);
                std::memcpy(pkt + sizeof rh, &w, sizeof w);
                send(c, pkt, sizeof pkt, MSG_NOSIGNAL);
            } else if (h.type == FT_SCENE) {
                ft_ev_placed p{};
                p.scene = 1;
                p.pose[0] = p.pose[5] = p.pose[10] = 1;
                p.pose[11] = -0.5f;  // scene origin 0.5 m along -z in standing
                p.size[0] = p.size[1] = p.size[2] = 20;
                ft_head rh{FT_EV_PLACED, 0, sizeof p};
                uint8_t pkt[sizeof rh + sizeof p];
                std::memcpy(pkt, &rh, sizeof rh);
                std::memcpy(pkt + sizeof rh, &p, sizeof p);
                send(c, pkt, sizeof pkt, MSG_NOSIGNAL);
            }
        }
        close(c);
        if (n == 0) m->hung = true;
    }
    return nullptr;
}

static void mock_server() {
    Mock m;
    m.name = "ft_test_space3d";
    m.listen = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    sockaddr_un a{};
    a.sun_family = AF_UNIX;
    a.sun_path[0] = 0;
    std::memcpy(a.sun_path + 1, m.name.data(), m.name.size());
    const socklen_t len = socklen_t(offsetof(sockaddr_un, sun_path) + 1 + m.name.size());
    check("mock bind", bind(m.listen, reinterpret_cast<sockaddr *>(&a), len) == 0 && listen(m.listen, 2) == 0);
    m.ok_thread = pthread_create(&m.th, nullptr, MockLoop, &m) == 0;
    Conn c;
    check("connect mock", c.Open(m.name));
    check("hello", Hello(c, "mcp"));
    World w;
    check("open immersive scene", OpenScene(c, w, "mcp"));
    check("placed pose inverted", w.placed);
    float p[3];
    w.StandingToScene(0, 1.2f, -0.5f, p);
    check("standing at scene origin maps to scene 0", near(p[0], 0) && near(p[2], 0, 1e-3) && near(p[1], 1.2));
    check("bootstrap cursor", BootstrapCursor(c, w));
    Command spawn = Parse("{\"cmd\":\"spawn\",\"kind\":\"box\",\"xyz\":[0,1,-1]}");
    Entity *e = w.Spawn(spawn);
    check("push a box", e && PushEntity(c, w, *e) && Commit(c));
    c.Close();
    // reconnect after hangup
    Conn c2;
    bool re = false;
    for (int i = 0; i < 50 && !re; ++i) {
        if (c2.Open(m.name) && Hello(c2, "mcp") && OpenScene(c2, w, "mcp") && Replay(c2, w)) re = true;
        else c2.Close(), usleep(20000);
    }
    check("reconnect after hangup", re);
    bool saw_hello = false, saw_scene = false, saw_commit = false;
    for (uint16_t t : m.types) {
        if (t == FT_HELLO) saw_hello = true;
        if (t == FT_SCENE) saw_scene = true;
        if (t == FT_COMMIT) saw_commit = true;
    }
    check("mock saw hello, scene, commit", saw_hello && saw_scene && saw_commit);
    c2.Close();
    pthread_join(m.th, nullptr);
    close(m.listen);
}

int main() {
    protocol();
    math_and_world();
    shapes_and_chaperone();
    mock_server();
    if (failed) return std::printf("space3d: %d failed\n", failed), 1;
    std::printf("space3d: ok\n");
    return 0;
}
