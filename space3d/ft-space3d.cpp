// ft-space3d: optional FrameSpace bridge for Frametop MCP 1.1 (docs/rfc.md).
// Background: connects to @framespace_app, opens one FT_IMMERSIVE scene, draws a 3D cursor
// and primitives. --probe talks on @ft_space3d only (identity standing->scene).
//
//   ft-space3d [--socket NAME] [--apps NAME] [--probe] [--no-spawn]
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "../conf/ftsock.h"
#include "chaperone.h"
#include "scene.h"

#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <poll.h>
#include <string>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <vector>

namespace {

volatile sig_atomic_t g_stop = 0;
void Stop(int) { g_stop = 1; }

double Now() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return double(t.tv_sec) + double(t.tv_nsec) * 1e-9;
}

struct Args {
    std::string socket = FT_SOCK_SPACE3D;
    std::string apps;
    bool probe = false, no_spawn = false;
};

bool ReadArgs(int argc, char **argv, Args &args) {
    const char *env = std::getenv("FRAMESPACE_SOCKET");
    args.apps = env && *env ? env : FRAMESPACE_SOCKET;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const char *next = i + 1 < argc ? argv[i + 1] : nullptr;
        if (a == "--probe") args.probe = true;
        else if (a == "--no-spawn") args.no_spawn = true;
        else if (a == "--socket" && next) args.socket = next, ++i;
        else if (a == "--apps" && next) args.apps = next, ++i;
        else return false;
    }
    return true;
}

struct Dgram {
    int fd = -1;
    ~Dgram() { Close(); }
    void Close() {
        if (fd >= 0) close(fd);
        fd = -1;
    }
    bool Open(const std::string &name, std::string &err) {
        Close();
        sockaddr_un addr;
        const socklen_t len = ft_sock_addr(name.c_str(), &addr);
        if (!len) return err = "that isn't a socket's name", false;
        fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
        if (fd < 0 || bind(fd, reinterpret_cast<sockaddr *>(&addr), len) != 0) {
            err = "bind @" + name;
            return Close(), false;
        }
        return true;
    }
    void Reply(const sockaddr_un &to, socklen_t tolen, const std::string &text) {
        if (fd >= 0 && tolen > offsetof(sockaddr_un, sun_path))
            sendto(fd, text.data(), text.size(), MSG_DONTWAIT | MSG_NOSIGNAL,
                   reinterpret_cast<const sockaddr *>(&to), tolen);
    }
};

std::string FrameSpaceBin() {
    const char *xdg = std::getenv("XDG_DATA_HOME");
    const char *home = std::getenv("HOME");
    std::string root = xdg && *xdg ? xdg : (home && *home ? std::string(home) + "/.local/share" : "");
    if (root.empty()) return "";
    return root + "/framespace/bin/framespace";
}

bool SpawnFrameSpace(const std::string &apps) {
    const std::string bin = FrameSpaceBin();
    if (bin.empty() || access(bin.c_str(), X_OK) != 0) return false;
    const pid_t pid = fork();
    if (pid < 0) return false;
    if (pid == 0) {
        const char *argv[] = {bin.c_str(), "--apps", apps.c_str(), "--idle", "30", nullptr};
        execv(bin.c_str(), const_cast<char **>(argv));
        _exit(127);
    }
    return true;
}

bool ConnectApps(space3d::Conn &c, space3d::World &w, const Args &args) {
    if (args.probe) {
        w.connected = false;
        w.placed = true;
        space3d::Identity(w.scene_from_room);
        space3d::Identity(w.room_from_scene);
        return true;
    }
    if (!c.Open(args.apps)) {
        if (!args.no_spawn) {
            SpawnFrameSpace(args.apps);
            for (int i = 0; i < 20 && !c.Open(args.apps); ++i) usleep(100000);
        }
        if (c.fd < 0) return false;
    }
    if (!space3d::Hello(c, "mcp")) return c.Close(), false;
    if (!space3d::OpenScene(c, w, "mcp")) return c.Close(), false;
    w.connected = true;
    w.kind_mesh.clear();
    w.next_mesh = 20, w.next_mat = 20;
    if (!space3d::Replay(c, w)) return c.Close(), w.connected = false, false;
    return true;
}

void TickCursor(space3d::Conn &c, space3d::World &w, double now) {
    if (!w.connected || c.fd < 0) return;
    space3d::PushCursor(c, w, now);
}

std::string Handle(space3d::World &w, space3d::Conn &c, const space3d::Command &cmd, double now,
                   const space3d::ChaperoneFns *live) {
    using space3d::Kind;
    if (cmd.kind == Kind::kBad) return "error " + (cmd.why.empty() ? std::string("unknown") : cmd.why);
    if (cmd.kind == Kind::kStatus) return "ok " + w.Status(now);
    if (cmd.kind == Kind::kList) return "ok " + w.List();
    if (cmd.kind == Kind::kQuit) return "ok";
    if (cmd.kind == Kind::kChaperone) {
        if (!live || !live->play_size) return "ok {\"ok\":false}";
        return "ok " + space3d::PlayAreaJson(space3d::FromLive(*live));
    }
    if (cmd.kind == Kind::kCursor) {
        w.MoveCursor(float(cmd.x), float(cmd.y), float(cmd.z), cmd.has_ms ? cmd.ms : space3d::kMsDefault, now);
        if (w.connected) TickCursor(c, w, now);
        float p[3];
        w.AtCursor(now, p);
        char buf[96];
        std::snprintf(buf, sizeof buf, "ok {\"ok\":true,\"xyz\":[%.4f,%.4f,%.4f]}", p[0], p[1], p[2]);
        return buf;
    }
    if (cmd.kind == Kind::kRemove) {
        if (!w.Remove(cmd.id)) return "error id";
        if (w.connected && c.fd >= 0) {
            ft_id gone{cmd.id};
            c.Send(FT_ENTITY_GONE, &gone, sizeof gone);
            space3d::Commit(c);
        }
        return "ok {\"ok\":true}";
    }
    if (cmd.kind == Kind::kUpdate) {
        space3d::Entity *e = w.Find(cmd.id);
        if (!e) return "error id";
        if (cmd.has_xyz) e->x = float(cmd.x), e->y = float(cmd.y), e->z = float(cmd.z);
        if (cmd.has_scale) e->sx = float(cmd.sx), e->sy = float(cmd.sy), e->sz = float(cmd.sz);
        if (cmd.has_rot) e->yaw = cmd.yaw;
        if (cmd.has_colour) e->rgb[0] = cmd.colour[0], e->rgb[1] = cmd.colour[1], e->rgb[2] = cmd.colour[2];
        if (cmd.has_opacity) e->opacity = cmd.opacity;
        if (!cmd.label.empty()) e->label = cmd.label;
        if (w.connected && c.fd >= 0) {
            float m[12];
            space3d::StandingXform(w, e->x, e->y, e->z, e->sx, e->sy, e->sz, float(e->yaw), m);
            space3d::SendXform(c, e->id, m);
            if (cmd.has_opacity) space3d::SendOpacity(c, e->id, e->opacity);
            space3d::Commit(c);
        }
        char buf[64];
        std::snprintf(buf, sizeof buf, "ok {\"ok\":true,\"id\":%u}", e->id);
        return buf;
    }
    if (cmd.kind == Kind::kSpawn) {
        if (!cmd.model.empty() && !w.assets) return "error asset unavailable";
        space3d::Command spawn = cmd;
        if (!spawn.has_xyz) {
            float p[3];
            w.AtCursor(now, p);
            spawn.x = p[0], spawn.y = p[1], spawn.z = p[2];
        }
        space3d::Entity *e = w.Spawn(spawn);
        if (w.connected && c.fd >= 0) {
            if (!space3d::PushEntity(c, w, *e) || !space3d::Commit(c)) return "error send";
        }
        char buf[96];
        std::snprintf(buf, sizeof buf, "ok {\"ok\":true,\"id\":%u,\"xyz\":[%.4f,%.4f,%.4f]}", e->id, e->x, e->y, e->z);
        return buf;
    }
    return "error unknown";
}

}  // namespace

int main(int argc, char **argv) {
    Args args;
    if (!ReadArgs(argc, argv, args))
        return std::fprintf(stderr, "usage: ft-space3d [--socket NAME] [--apps NAME] [--probe] [--no-spawn]\n"), 2;
    struct sigaction stop = {};
    stop.sa_handler = Stop;
    sigaction(SIGINT, &stop, nullptr);
    sigaction(SIGTERM, &stop, nullptr);
    setvbuf(stdout, nullptr, _IOLBF, 0);

    Dgram sock;
    std::string err;
    if (!sock.Open(args.socket, err)) return std::fprintf(stderr, "ft-space3d: %s\n", err.c_str()), 1;

    space3d::World world;
    space3d::Conn apps;
    ConnectApps(apps, world, args);
    if (args.probe) std::printf("ft-space3d: probe (no FrameSpace)\n");
    else if (world.connected) std::printf("ft-space3d: FrameSpace scene open\n");
    else std::printf("ft-space3d: FrameSpace unavailable\n");

    double drew = -1e9;
    while (!g_stop) {
        pollfd p[2];
        nfds_t n = 1;
        p[0] = {sock.fd, POLLIN, 0};
        if (apps.fd >= 0) p[n++] = {apps.fd, POLLIN, 0};
        if (poll(p, n, 16) < 0 && errno != EINTR) return std::perror("ft-space3d: poll"), 1;
        const double now = Now();
        if (sock.fd >= 0) {
            uint8_t buf[2048];
            for (int i = 0; i < 32; ++i) {
                sockaddr_un from{};
                socklen_t from_len = sizeof from;
                const ssize_t got = recvfrom(sock.fd, buf, sizeof buf, MSG_DONTWAIT,
                                             reinterpret_cast<sockaddr *>(&from), &from_len);
                if (got < 0) break;
                const space3d::Command cmd = space3d::Parse(std::string(reinterpret_cast<char *>(buf), size_t(got)));
                const std::string reply = Handle(world, apps, cmd, now, nullptr);
                sock.Reply(from, from_len, reply);
                if (cmd.kind == space3d::Kind::kQuit) g_stop = 1;
            }
        }
        if (apps.fd >= 0 && n > 1 && (p[1].revents & (POLLIN | POLLHUP | POLLERR))) {
            uint16_t type = 0;
            std::vector<uint8_t> payload;
            const int r = apps.Recv(type, payload, 0);
            if (r < 0) {
                apps.Close();
                world.connected = false;
                world.placed = args.probe;
                if (!args.probe && !args.no_spawn) ConnectApps(apps, world, args);
            } else if (r > 0 && type == FT_EV_PLACED && payload.size() >= sizeof(ft_ev_placed)) {
                ft_ev_placed placed{};
                std::memcpy(&placed, payload.data(), sizeof placed);
                world.SetPlaced(placed.pose);
            }
        }
        if (now - drew >= 1.0 / 60) {
            drew = now;
            if (world.connected) TickCursor(apps, world, now);
        }
    }
    return 0;
}
