// The AI cursor's protocol, glide, idle fade, kill switch, and pictures, with no sockets and no
// SteamVR (aicursor/protocol.h, world.h, image.h; together/points/surface.h for a point on a
// panel).
#include "../aicursor/image.h"
#include "../aicursor/protocol.h"
#include "../aicursor/world.h"

#include <cstdio>

using namespace aicursor;

static int failed = 0;
static void check(const char *what, bool ok) {
    failed += !ok;
    std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
}

static bool near(double a, double b, double by = 1e-9) { return std::fabs(a - b) <= by; }

static void protocol() {
    Command c = Parse("show c1");
    check("show takes an id", c.kind == Kind::kShow && c.id == "c1" && !c.has_label);
    c = Parse("show c1 Copilot");
    check("show can name the client", c.kind == Kind::kShow && c.has_label && c.label == "Copilot");
    c = Parse("hide c1");
    check("hide", c.kind == Kind::kHide && c.id == "c1");
    c = Parse("move c1 panel frametop.screen.0 0.25 0.75");
    check("move on a panel", c.kind == Kind::kMove && c.where == Where::kPanel && c.panel == "frametop.screen.0" &&
                                 near(c.x, 0.25) && near(c.y, 0.75) && !c.has_ms && c.ms == kMsDefault);
    c = Parse("move c1 panel frametop.screen.0 0 1 ms 400");
    check("move on a panel with a duration", c.has_ms && c.ms == 400 && near(c.x, 0) && near(c.y, 1));
    c = Parse("move c1 room 0.1 1.5 -0.8 ms 0");
    check("move in the room", c.kind == Kind::kMove && c.where == Where::kRoom && near(c.x, 0.1) && near(c.y, 1.5) &&
                                  near(c.z, -0.8) && c.has_ms && c.ms == 0);
    c = Parse("state c1 pointing");
    check("state", c.kind == Kind::kState && c.visual == Visual::kPointing);
    c = Parse("label c1 AI helper");
    check("label is the rest of the line", c.kind == Kind::kLabel && c.label == "AI helper");
    c = Parse("color c1 0.2 0.8 0.4");
    check("color", c.kind == Kind::kColor && near(c.colour[0], 0.2, 1e-6) && near(c.colour[1], 0.8, 1e-6));
    check("kill unkill status quit", Parse("kill").kind == Kind::kKill && Parse("unkill").kind == Kind::kUnkill &&
                                         Parse("status").kind == Kind::kStatus && Parse("quit").kind == Kind::kQuit);
    check("idle seconds", Parse("idle 0").kind == Kind::kIdle && near(Parse("idle 0").x, 0) &&
                              Parse("{\"cmd\":\"idle\",\"seconds\":12}").kind == Kind::kIdle &&
                              near(Parse("{\"cmd\":\"idle\",\"seconds\":12}").x, 12));
    check("a negative idle is refused", Parse("idle -1").kind == Kind::kBad);
    check("an empty line is refused", Parse("").kind == Kind::kBad && Parse("   ").kind == Kind::kBad);
    check("a bad id is refused", Parse("show 1bad").kind == Kind::kBad && Parse("hide").kind == Kind::kBad);
    check("xy outside 0..1 is refused", Parse("move c1 panel frametop.screen.0 1.5 0").kind == Kind::kBad);
    check("a long duration is refused", Parse("move c1 room 0 0 0 ms 10001").kind == Kind::kBad);
    check("an unknown state is refused", Parse("state c1 dancing").kind == Kind::kBad);
    check("an unknown command is refused", Parse("explode c1").kind == Kind::kBad);

    c = Parse("{\"cmd\":\"move\",\"id\":\"c1\",\"panel\":\"frametop.screen.0\",\"x\":0.5,\"y\":0.25,\"ms\":200}");
    check("JSON move on a panel", c.kind == Kind::kMove && c.where == Where::kPanel && near(c.x, 0.5) && near(c.y, 0.25) &&
                                      c.has_ms && c.ms == 200);
    c = Parse("{\"cmd\":\"move\",\"id\":\"c1\",\"x\":0,\"y\":1.6,\"z\":-1}");
    check("JSON move in the room", c.kind == Kind::kMove && c.where == Where::kRoom && near(c.z, -1));
    c = Parse("{\"cmd\":\"state\",\"id\":\"c1\",\"state\":\"thinking\"}");
    check("JSON state", c.kind == Kind::kState && c.visual == Visual::kThinking);
    c = Parse("{\"cmd\":\"show\",\"id\":\"c1\",\"label\":\"AI\"}");
    check("JSON show", c.kind == Kind::kShow && c.has_label && c.label == "AI");
    check("bad JSON is refused", Parse("{").kind == Kind::kBad && Parse("{\"cmd\":1}").kind == Kind::kBad);
    check("JSON without an id is refused", Parse("{\"cmd\":\"hide\"}").kind == Kind::kBad);
}

static void world() {
    World w;
    std::string err;
    check("status starts empty", w.Status(0).find("\"clients\":[]") != std::string::npos && !w.killed);
    check("show makes a client", w.Apply(Parse("show c1 AI"), 1, err) && w.Find("c1") && w.Find("c1")->shown &&
                                     w.Find("c1")->label == "AI");
    check("move glides toward the panel", w.Apply(Parse("move c1 panel frametop.screen.0 0 0 ms 0"), 1, err) &&
                                             w.Apply(Parse("move c1 panel frametop.screen.0 1 0 ms 1000"), 1, err));
    Target mid = w.AtTarget(*w.Find("c1"), 1.5);
    check("...halfway at 500 ms (smoothstep ~0.5)", mid.kind == Where::kPanel && near(mid.x, 0.5, 0.02) && near(mid.y, 0, 0.02));
    Target end = w.AtTarget(*w.Find("c1"), 2.1);
    check("...and arrives", near(end.x, 1, 1e-6) && near(end.y, 0, 1e-6));
    check("state pointing sticks", w.Apply(Parse("state c1 pointing"), 2.2, err) && w.Find("c1")->visual == Visual::kPointing);
    check("kill hides everyone on the next tick", w.Apply(Parse("kill"), 3, err) && w.killed);
    w.Tick(3);
    check("...alpha is gone", w.DrawnAlpha(*w.Find("c1"), 3) == 0);
    check("a move while killed is refused", !w.Apply(Parse("move c1 room 0 1 0"), 3.1, err) && err == "killed");
    check("unkill lets them move again", w.Apply(Parse("unkill"), 4, err) && w.Apply(Parse("move c1 room 0 1.5 -1"), 4, err));
    w.Find("c1")->idle_at = 4;
    w.Find("c1")->shown = true;
    w.Tick(4 + kIdleS + 0.01);
    check("idle timeout hides a client", !w.Find("c1")->shown);
    check("idle 0 is accepted", w.Apply(Parse("idle 0"), 5, err) && w.idle_s == 0);
    w.Find("c1")->idle_at = 5;
    w.Find("c1")->shown = true;
    w.Tick(5 + kIdleS + 10);
    check("idle 0 never auto-fades", w.Find("c1")->shown);
    check("idle 1 shortens the timeout", w.Apply(Parse("idle 1"), 20, err) && w.idle_s == 1);
    w.Find("c1")->idle_at = 20;
    w.Find("c1")->shown = true;
    w.Tick(21.01);
    check("...and hides after that", !w.Find("c1")->shown);
    w.worn = false;
    w.Find("c1")->shown = true, w.Find("c1")->alpha = 1;
    w.Tick(40);
    check("away fades them", w.DrawnAlpha(*w.Find("c1"), 40) == 0);
    World many;
    for (int i = 0; i < kClientsMax; ++i) {
        const std::string id = std::string("c") + char('a' + i);
        check("eight clients fit", many.Apply(Parse("show " + id), 1, err));
    }
    check("a ninth is refused", !many.Apply(Parse("show overflow"), 1, err) && err == "busy");
    check("colours are not Together's teal", SlotColour(0)[0] > 0.18f && SlotColour(0)[1] > 0.8f);

    World glide;
    PanelPose pose;
    pose.ok = true;
    pose.abs = {{{1, 0, 0, 0}, {0, 1, 0, 1.5}, {0, 0, 1, -1}}};  // panel centre at (0, 1.5, -1)
    pose.surface.metres = 2, pose.surface.width = 16, pose.surface.height = 9;
    glide.SetPanel("frametop.screen.0", pose);
    check("show for a mixed glide", glide.Apply(Parse("show c1"), 0, err));
    check("start on the panel centre",
          glide.Apply(Parse("move c1 panel frametop.screen.0 0.5 0.5 ms 0"), 0, err));
    Target on = glide.AtTarget(*glide.Find("c1"), 0.01);
    check("...panel UV is 0.5,0.5", on.kind == Where::kPanel && near(on.x, 0.5, 1e-6) && near(on.y, 0.5, 1e-6));
    check("glide to a room point", glide.Apply(Parse("move c1 room 2 1.5 -1 ms 1000"), 1, err));
    Target midg = glide.AtTarget(*glide.Find("c1"), 1.5);
    // Panel centre is (0, 1.5, -1); UV-as-metres would mix 0.5 with 2 and land near x=1.25.
    check("mixed glide interpolates standing metres (not panel UV)",
          midg.kind == Where::kRoom && near(midg.x, 1.0, 0.08) && near(midg.y, 1.5, 0.08) &&
              near(midg.z, -1, 0.08) && std::fabs(midg.x - 1.25) > 0.1);
    Target arrived = glide.AtTarget(*glide.Find("c1"), 2.1);
    check("...arrives in the room", arrived.kind == Where::kRoom && near(arrived.x, 2, 1e-6) && near(arrived.z, -1, 1e-6));
}

static void surface() {
    points::Surface flat;
    flat.metres = 2, flat.width = 16, flat.height = 9;
    points::Place p = OnPanel(flat, 0.5, 0.5);
    check("the middle of a flat panel is in front by 3 mm", near(p.m[0][3], 0) && near(p.m[1][3], 0) && near(p.m[2][3], kLiftM));
    p = OnPanel(flat, 0, 0);
    check("the top-left is left and up", p.m[0][3] < 0 && p.m[1][3] > 0);
    points::Surface bent = flat;
    bent.curvature = 0.2;
    p = OnPanel(bent, 0.5, 0.5);
    check("the middle of a bent panel is still in front", near(p.m[0][3], 0, 1e-6) && p.m[2][3] > 0);
    p = OnPanel(bent, 0, 0.5);
    check("...and the left edge is around the cylinder", std::fabs(p.m[0][3]) > 0.1);
}

static void image() {
    const float green[3] = {0.22f, 0.86f, 0.38f};
    std::vector<uint8_t> idle = Reticle(green, Visual::kIdle), act = Reticle(green, Visual::kActing);
    check("a reticle is 64x64 RGBA", idle.size() == size_t(kReticlePx) * kReticlePx * 4);
    auto opaque = [](const std::vector<uint8_t> &px) {
        int n = 0;
        for (size_t i = 3; i < px.size(); i += 4) n += px[i] > 8;
        return n;
    };
    int act_mid = 0;
    for (size_t i = 3; i < act.size(); i += 4)
        if ((i / 4) / kReticlePx == kReticlePx / 2 && int((i / 4) % kReticlePx) == kReticlePx / 2) act_mid = act[i];
    check("acting fills the middle", act_mid > 200);
    std::vector<uint8_t> pill = LabelPill(green, "AI", Visual::kThinking);
    check("a label pill is 256x48 RGBA", pill.size() == size_t(kLabelW) * kLabelH * 4 && opaque(pill) > 100);
    int mid = 0;
    for (size_t i = 3; i < idle.size(); i += 4)
        if ((i / 4) / kReticlePx == kReticlePx / 2 && int((i / 4) % kReticlePx) == kReticlePx / 2) mid = idle[i];
    check("idle's middle is a hole", mid < 8);
}

int main() {
    protocol();
    world();
    surface();
    image();
    if (failed) return std::printf("aicursor: %d failed\n", failed), 1;
    std::printf("aicursor: ok\n");
    return 0;
}
