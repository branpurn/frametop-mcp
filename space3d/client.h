// SOCK_SEQPACKET client for FrameSpace (proto.h). Header only. --probe never calls this.
#pragma once

#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "proto.h"

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <string>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <vector>

namespace space3d {

struct Conn {
    int fd = -1;
    std::string err;

    void Close() {
        if (fd >= 0) close(fd);
        fd = -1;
    }
    ~Conn() { Close(); }
    Conn() = default;
    Conn(const Conn &) = delete;
    Conn &operator=(const Conn &) = delete;

    bool Open(const std::string &name) {
        Close();
        err.clear();
        sockaddr_un addr{};
        addr.sun_family = AF_UNIX;
        if (name.empty() || name.size() + 1 > sizeof addr.sun_path) return err = "socket name", false;
        addr.sun_path[0] = 0;
        std::memcpy(addr.sun_path + 1, name.data(), name.size());
        fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
        if (fd < 0) return err = "socket", false;
        const socklen_t len = socklen_t(offsetof(sockaddr_un, sun_path) + 1 + name.size());
        if (connect(fd, reinterpret_cast<sockaddr *>(&addr), len) != 0) {
            err = "connect @" + name;
            return Close(), false;
        }
        return true;
    }

    bool Send(uint16_t type, const void *body, uint32_t size, int memfd = -1) {
        if (fd < 0) return err = "closed", false;
        ft_head h{type, 0, size};
        iovec iov[2] = {{&h, sizeof h}, {const_cast<void *>(body), size}};
        msghdr msg{};
        char ctl[CMSG_SPACE(sizeof(int))] = {};
        msg.msg_iov = iov;
        msg.msg_iovlen = size ? 2 : 1;
        if (memfd >= 0) {
            msg.msg_control = ctl;
            msg.msg_controllen = sizeof ctl;
            cmsghdr *cm = CMSG_FIRSTHDR(&msg);
            cm->cmsg_level = SOL_SOCKET;
            cm->cmsg_type = SCM_RIGHTS;
            cm->cmsg_len = CMSG_LEN(sizeof(int));
            std::memcpy(CMSG_DATA(cm), &memfd, sizeof memfd);
        }
        ssize_t n;
        do n = sendmsg(fd, &msg, MSG_NOSIGNAL);
        while (n < 0 && errno == EINTR);
        if (n != ssize_t(sizeof h + size)) return err = "send", false;
        return true;
    }

    // 1: a packet in `type`/`payload`; 0: timeout; -1: hangup.
    int Recv(uint16_t &type, std::vector<uint8_t> &payload, int timeout_ms) {
        if (fd < 0) return -1;
        pollfd p{fd, POLLIN, 0};
        int r;
        do r = poll(&p, 1, timeout_ms);
        while (r < 0 && errno == EINTR);
        if (r == 0) return 0;
        if (r < 0) return -1;
        uint8_t buf[FT_MAX_PACKET];
        ssize_t n;
        do n = recv(fd, buf, sizeof buf, 0);
        while (n < 0 && errno == EINTR);
        if (n <= 0) return -1;
        if (size_t(n) < sizeof(ft_head)) return -1;
        ft_head h;
        std::memcpy(&h, buf, sizeof h);
        if (h.size != uint32_t(n) - sizeof h) return -1;
        type = h.type;
        payload.assign(buf + sizeof h, buf + n);
        return 1;
    }
};

inline int MemfdOf(const void *const *src, const size_t *sizes, int count) {
    size_t total = 0;
    for (int i = 0; i < count; ++i) total += sizes[i];
    const int fd = memfd_create("ft-space3d", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (fd < 0) return -1;
    if (ftruncate(fd, off_t(total)) != 0) return close(fd), -1;
    unsigned char *p = static_cast<unsigned char *>(mmap(nullptr, total, PROT_WRITE, MAP_SHARED, fd, 0));
    if (p == MAP_FAILED) return close(fd), -1;
    size_t at = 0;
    for (int i = 0; i < count; ++i) {
        if (src[i]) std::memcpy(p + at, src[i], sizes[i]);
        else std::memset(p + at, 0, sizes[i]);
        at += sizes[i];
    }
    munmap(p, total);
    if (fcntl(fd, F_ADD_SEALS, F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_WRITE | F_SEAL_SEAL) != 0) return close(fd), -1;
    return fd;
}

inline bool Hello(Conn &c, const char *app) {
    ft_hello h{};
    h.version = FT_PROTO_VERSION;
    std::snprintf(h.app, sizeof h.app, "%s", app && *app ? app : "mcp");
    if (!c.Send(FT_HELLO, &h, sizeof h)) return false;
    uint16_t type = 0;
    std::vector<uint8_t> payload;
    const int r = c.Recv(type, payload, 2000);
    if (r <= 0) return c.err = "no welcome", false;
    if (type == FT_EV_ERROR) return c.err = "welcome error", false;
    if (type != FT_EV_WELCOME || payload.size() < sizeof(ft_ev_welcome)) return c.err = "welcome", false;
    ft_ev_welcome w{};
    std::memcpy(&w, payload.data(), sizeof w);
    if (w.version != FT_PROTO_VERSION) return c.err = "protocol", false;
    return true;
}

}  // namespace space3d
