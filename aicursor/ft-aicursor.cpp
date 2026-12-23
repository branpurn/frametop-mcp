// ft-aicursor: a floating AI cursor in SteamVR, one overlay pair per connected MCP client
// (docs/rfc.md). Background only: it never starts SteamVR, never owns the 3D mouse, and
// --probe draws nothing so the protocol and the glide can be tested offline.
//
//   ft-aicursor [--socket NAME] [--probe] [--idle-timeout SECONDS]
//
//   --socket NAME            its own socket (ft_aicursor)
//   --probe                  no SteamVR; `status` is what would be drawn
//   --idle-timeout SECONDS   auto-fade; 0 disables. FT_AICURSOR_IDLE_S otherwise, default 30.
//
// Datagrams on @ft_aicursor: show, hide, move, state, label, color, kill, unkill, status, quit
// (aicursor/protocol.h).
#include "../conf/ftsock.h"
#include "protocol.h"
#include "world.h"

#ifndef FT_PROBE_ONLY
#include "draw.h"
#endif

#include <cerrno>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <poll.h>
#include <string>
#include <unistd.h>

namespace {

volatile sig_atomic_t g_stop = 0;
void Stop(int) { g_stop = 1; }

double Now() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return double(t.tv_sec) + double(t.tv_nsec) * 1e-9;
}

struct Args {
    std::string socket = FT_SOCK_AICURSOR;
    bool probe = false;
    double idle_s = aicursor::kIdleS;
};

bool ParseIdle(const char *s, double &out) {
    if (!s || !*s) return false;
    char *end = nullptr;
    const double v = std::strtod(s, &end);
    if (!end || *end || !std::isfinite(v) || v < 0 || v > 86400) return false;
    return out = v, true;
}

bool Read(int argc, char **argv, Args &args) {
    if (const char *env = std::getenv("FT_AICURSOR_IDLE_S")) ParseIdle(env, args.idle_s);
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const char *next = i + 1 < argc ? argv[i + 1] : nullptr;
        if (a == "--probe") args.probe = true;
        else if (a == "--socket" && next) args.socket = next, ++i;
        else if ((a == "--idle-timeout" || a == "--idle") && next) {
            if (!ParseIdle(next, args.idle_s)) return false;
            ++i;
        } else
            return false;
    }
    return true;
}

struct Sock {
    int fd = -1;
    ~Sock() { Close(); }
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
            err = "bind @" + name + ": " + std::strerror(errno) + " (already running?)";
            return Close(), false;
        }
        return true;
    }
    void Reply(const sockaddr_un &to, socklen_t tolen, const std::string &text) {
        if (fd >= 0 && tolen > offsetof(sockaddr_un, sun_path))
            sendto(fd, text.data(), text.size(), MSG_DONTWAIT | MSG_NOSIGNAL, reinterpret_cast<const sockaddr *>(&to), tolen);
    }
};

}  // namespace

int main(int argc, char **argv) {
    Args args;
    if (!Read(argc, argv, args))
        return std::fprintf(stderr, "usage: ft-aicursor [--socket NAME] [--probe] [--idle-timeout SECONDS]\n"), 2;
    struct sigaction stop = {};
    stop.sa_handler = Stop;
    sigaction(SIGINT, &stop, nullptr);
    sigaction(SIGTERM, &stop, nullptr);
    setvbuf(stdout, nullptr, _IOLBF, 0);

    Sock sock;
    std::string err;
    if (!sock.Open(args.socket, err)) return std::fprintf(stderr, "ft-aicursor: %s\n", err.c_str()), 1;

    aicursor::World world;
    world.idle_s = args.idle_s;
#ifndef FT_PROBE_ONLY
    aicursor::Draw draw;
#endif
    if (args.probe) std::printf("ft-aicursor: probe (no SteamVR)\n");

    bool any = false;
    double drew = -1e9;
    while (!g_stop) {
        const double left = drew + aicursor::kFrameS - Now();
        pollfd p = {sock.fd, POLLIN, 0};
        if (poll(&p, 1, any ? (left > 0 ? int(left * 1000) + 1 : 0) : 250) < 0 && errno != EINTR)
            return std::perror("ft-aicursor: poll"), 1;
        const double now = Now();
        if (sock.fd >= 0) {
            uint8_t buf[2048];
            for (int n = 0; n < 64; ++n) {
                sockaddr_un from{};
                socklen_t from_len = sizeof from;
                const ssize_t got = recvfrom(sock.fd, buf, sizeof buf, MSG_DONTWAIT, reinterpret_cast<sockaddr *>(&from), &from_len);
                if (got < 0) break;
                const aicursor::Command cmd = aicursor::Parse(std::string(reinterpret_cast<const char *>(buf), size_t(got)));
                std::string why;
                const bool ok = world.Apply(cmd, now, why);
                if (cmd.kind == aicursor::Kind::kStatus && ok)
                    sock.Reply(from, from_len, "ok " + world.Status(now));
                else if (cmd.kind == aicursor::Kind::kQuit && ok)
                    sock.Reply(from, from_len, "ok"), g_stop = 1;
                else if (ok)
                    sock.Reply(from, from_len, "ok");
                else
                    sock.Reply(from, from_len, "error " + (why.empty() ? std::string("unknown") : why));
            }
        }
        if (!any || now - drew >= aicursor::kFrameS) {
            drew = now;
            world.Tick(now);
#ifndef FT_PROBE_ONLY
            if (!args.probe) draw.Tick(now, world);
            if (world.killed && !args.probe) draw.HideAll();
#endif
            any = false;
            for (const aicursor::Client &c : world.clients) any |= c.shown || c.alpha > 0.01;
        }
    }
    return 0;
}
