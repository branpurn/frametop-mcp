// SteamVR overlays for the AI cursors. Joins as VRApplication_Background: never starts SteamVR,
// never keeps it running, never talks to the 3D mouse. Pictures go through overlaytex (no
// SetOverlayRaw leak). --probe uses NoDraw.
#pragma once

#include "../screens/overlaytex.h"
#include "image.h"
#include "world.h"

#include <openvr.h>

#include <cstdio>
#include <map>
#include <string>

namespace aicursor {

inline points::Place FromVr(const vr::HmdMatrix34_t &m) {
    points::Place p;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 4; ++j) p.m[i][j] = m.m[i][j];
    return p;
}

inline vr::HmdMatrix34_t ToVr(const points::Place &p) {
    vr::HmdMatrix34_t m{};
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 4; ++j) m.m[i][j] = float(p.m[i][j]);
    return m;
}

// Overlay facing the HMD: +Z out of the front, toward the wearer.
inline vr::HmdMatrix34_t Billboard(const Vec3 &pos, const vr::HmdMatrix34_t &hmd) {
    const double hx = hmd.m[0][3], hy = hmd.m[1][3], hz = hmd.m[2][3];
    double zx = hx - pos.x, zy = hy - pos.y, zz = hz - pos.z;
    const double zl = std::hypot(zx, std::hypot(zy, zz));
    if (zl < 1e-6) zx = 0, zy = 0, zz = 1;
    else zx /= zl, zy /= zl, zz /= zl;
    double xx = zz, xy = 0, xz = -zx;   // up × z, with world +Y up
    const double xl = std::hypot(xx, xz);
    if (xl < 1e-6) xx = 1, xy = 0, xz = 0;
    else xx /= xl, xz /= xl;
    const double yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    vr::HmdMatrix34_t m{};
    m.m[0][0] = float(xx), m.m[0][1] = float(yx), m.m[0][2] = float(zx), m.m[0][3] = float(pos.x);
    m.m[1][0] = float(xy), m.m[1][1] = float(yy), m.m[1][2] = float(zy), m.m[1][3] = float(pos.y);
    m.m[2][0] = float(xz), m.m[2][1] = float(yz), m.m[2][2] = float(zz), m.m[2][3] = float(pos.z);
    return m;
}

inline bool MakeOverlay(const std::string &key, const char *name, vr::VROverlayHandle_t &out) {
    vr::IVROverlay *ov = vr::VROverlay();
    vr::EVROverlayError err = ov->CreateOverlay(key.c_str(), name, &out);
    if (err == vr::VROverlayError_KeyInUse) err = ov->FindOverlay(key.c_str(), &out);
    return err == vr::VROverlayError_None;
}

class Draw {
public:
    static constexpr double kRetryS = 5, kFindS = 1, kMeasureS = 0.5;

    ~Draw() { Down(); }
    Draw() = default;
    Draw(const Draw &) = delete;
    Draw &operator=(const Draw &) = delete;

    void Tick(double now, World &world) {
        if (!Up(now)) return;
        vr::VREvent_t ev{};
        while (vr::VRSystem()->PollNextEvent(&ev, sizeof ev)) {
            if (ev.eventType != vr::VREvent_Quit) continue;
            vr::VRSystem()->AcknowledgeQuit_Exiting();
            Down();
            tried_ = now;
            return;
        }
        world.worn = HmdWorn();
        vr::TrackedDevicePose_t poses[vr::k_unMaxTrackedDeviceCount];
        vr::VRSystem()->GetDeviceToAbsoluteTrackingPose(vr::TrackingUniverseStanding, 0, poses, vr::k_unMaxTrackedDeviceCount);
        const vr::HmdMatrix34_t hmd = poses[vr::k_unTrackedDeviceIndex_Hmd].bPoseIsValid ? poses[vr::k_unTrackedDeviceIndex_Hmd].mDeviceToAbsoluteTracking : vr::HmdMatrix34_t{};
        for (const Client &c : world.clients) Put(c, world, now, hmd, poses);
        for (auto it = overlays_.begin(); it != overlays_.end();) {
            if (!world.Find(it->first)) {
                Forget(it->second);
                it = overlays_.erase(it);
            } else
                ++it;
        }
    }

    void HideAll() {
        if (!up_) return;
        for (auto &kv : overlays_) {
            vr::VROverlay()->HideOverlay(kv.second.mark);
            vr::VROverlay()->HideOverlay(kv.second.label);
        }
    }

private:
    struct Pair {
        vr::VROverlayHandle_t mark = vr::k_ulOverlayHandleInvalid, label = vr::k_ulOverlayHandleInvalid;
        Visual visual = Visual::kIdle;
        std::string text;
        float colour[3] = {-1, -1, -1};
        bool picture = false;
    };
    struct Panel {
        vr::VROverlayHandle_t handle = vr::k_ulOverlayHandleInvalid;
        bool found = false;
        double looked = -1e9, measured = -1e9;
        float metres = 0, curvature = 0;
        uint32_t width = 16, height = 9;
    };

    bool up_ = false;
    double tried_ = -1e9;
    std::map<std::string, Pair> overlays_;
    std::map<std::string, Panel> panels_;

    bool HmdWorn() const {
        if (!up_) return false;
        const vr::EDeviceActivityLevel a = vr::VRSystem()->GetTrackedDeviceActivityLevel(vr::k_unTrackedDeviceIndex_Hmd);
        return a == vr::k_EDeviceActivityLevel_UserInteraction || a == vr::k_EDeviceActivityLevel_UserInteraction_Timeout;
    }

    bool Up(double now) {
        if (up_) return true;
        if (now - tried_ < kRetryS) return false;
        tried_ = now;
        vr::EVRInitError err = vr::VRInitError_None;
        vr::VR_Init(&err, vr::VRApplication_Background);
        if (err != vr::VRInitError_None) return false;
        up_ = true;
        std::printf("ft-aicursor: drawing in SteamVR\n");
        return true;
    }

    void Down() {
        if (!up_) return;
        for (auto &kv : overlays_) Forget(kv.second);
        overlays_.clear();
        panels_.clear();
        overlaytex::Shutdown();
        vr::VR_Shutdown();
        up_ = false;
        std::printf("ft-aicursor: let go of SteamVR\n");
    }

    void Forget(Pair &p) {
        vr::IVROverlay *ov = vr::VROverlay();
        if (p.mark != vr::k_ulOverlayHandleInvalid) overlaytex::Forget(p.mark), ov->DestroyOverlay(p.mark);
        if (p.label != vr::k_ulOverlayHandleInvalid) overlaytex::Forget(p.label), ov->DestroyOverlay(p.label);
        p = Pair{};
    }

    Panel *FindPanel(const std::string &key, double now) {
        vr::IVROverlay *ov = vr::VROverlay();
        Panel &p = panels_[key];
        if (!p.found) {
            if (now - p.looked < kFindS) return nullptr;
            p.looked = now, p.measured = -1e9;
            if (ov->FindOverlay(key.c_str(), &p.handle) != vr::VROverlayError_None) return nullptr;
            p.found = true;
        }
        if (now - p.measured >= kMeasureS) {
            p.measured = now;
            if (ov->GetOverlayWidthInMeters(p.handle, &p.metres) != vr::VROverlayError_None ||
                ov->GetOverlayCurvature(p.handle, &p.curvature) != vr::VROverlayError_None)
                return p.found = false, p.looked = now, nullptr;
            if (ov->GetOverlayTextureSize(p.handle, &p.width, &p.height) != vr::VROverlayError_None || p.width == 0 || p.height == 0)
                p.width = 16, p.height = 9;
        }
        return &p;
    }

    bool Ensure(const Client &c, Pair &p) {
        if (p.mark != vr::k_ulOverlayHandleInvalid) return true;
        const std::string mark = "frametop.aicursor." + c.id, label = mark + ".label";
        if (!MakeOverlay(mark, "Frametop AI cursor", p.mark) || !MakeOverlay(label, "Frametop AI cursor label", p.label))
            return Forget(p), false;
        vr::VROverlay()->SetOverlaySortOrder(p.mark, kSortOrder);
        vr::VROverlay()->SetOverlaySortOrder(p.label, kSortOrder);
        return true;
    }

    void Paint(const Client &c, Pair &p, Visual visual) {
        if (p.picture && p.visual == visual && p.text == c.label && p.colour[0] == c.colour[0] && p.colour[1] == c.colour[1] &&
            p.colour[2] == c.colour[2])
            return;
        const std::vector<uint8_t> mark = Reticle(c.colour, visual), pill = LabelPill(c.colour, c.label, visual);
        if (overlaytex::Set(p.mark, mark.data(), kReticlePx, kReticlePx) != vr::VROverlayError_None ||
            overlaytex::Set(p.label, pill.data(), kLabelW, kLabelH) != vr::VROverlayError_None)
            return;
        p.picture = true, p.visual = visual, p.text = c.label;
        p.colour[0] = c.colour[0], p.colour[1] = c.colour[1], p.colour[2] = c.colour[2];
    }

    void Put(const Client &c, World &world, double now, const vr::HmdMatrix34_t &hmd,
             const vr::TrackedDevicePose_t *poses) {
        Pair &p = overlays_[c.id];
        const double alpha = world.DrawnAlpha(c, now);
        if (alpha <= 0.01 || c.to.kind == Where::kNone) {
            if (p.mark != vr::k_ulOverlayHandleInvalid) {
                vr::VROverlay()->HideOverlay(p.mark);
                vr::VROverlay()->HideOverlay(p.label);
            }
            return;
        }
        if (!Ensure(c, p)) return;
        const Visual visual = world.DrawnVisual(c, now);
        Paint(c, p, visual);
        vr::IVROverlay *ov = vr::VROverlay();
        ov->SetOverlayAlpha(p.mark, float(alpha));
        ov->SetOverlayAlpha(p.label, float(alpha));
        const Target t = world.AtTarget(c, now);
        bool placed = false;
        if (t.kind == Where::kPanel) {
            Panel *panel = FindPanel(t.panel, now);
            vr::VROverlayTransformType type = vr::VROverlayTransform_Invalid;
            if (panel && panel->metres > 0 && ov->IsOverlayVisible(panel->handle) &&
                ov->GetOverlayTransformType(panel->handle, &type) == vr::VROverlayError_None) {
                points::Surface s;
                s.metres = panel->metres, s.curvature = panel->curvature, s.width = int(panel->width), s.height = int(panel->height);
                const points::Place on = OnPanel(s, t.x, t.y);
                vr::HmdMatrix34_t at{};
                vr::EVROverlayError err = vr::VROverlayError_InvalidParameter;
                if (type == vr::VROverlayTransform_Absolute) {
                    vr::ETrackingUniverseOrigin origin = vr::TrackingUniverseStanding;
                    if ((err = ov->GetOverlayTransformAbsolute(panel->handle, &origin, &at)) == vr::VROverlayError_None) {
                        PanelPose pose;
                        pose.ok = true, pose.abs = FromVr(at), pose.surface = s;
                        world.SetPanel(t.panel, pose);
                        const vr::HmdMatrix34_t to = ToVr(points::Then(FromVr(at), on));
                        err = ov->SetOverlayTransformAbsolute(p.mark, origin, &to);
                        vr::HmdMatrix34_t lab = to;
                        lab.m[1][3] += float(kMarkM * 0.7);
                        ov->SetOverlayTransformAbsolute(p.label, origin, &lab);
                    }
                } else if (type == vr::VROverlayTransform_TrackedDeviceRelative) {
                    vr::TrackedDeviceIndex_t device = vr::k_unTrackedDeviceIndexInvalid;
                    if ((err = ov->GetOverlayTransformTrackedDeviceRelative(panel->handle, &device, &at)) == vr::VROverlayError_None) {
                        if (poses && device < vr::k_unMaxTrackedDeviceCount && poses[device].bPoseIsValid) {
                            PanelPose pose;
                            pose.ok = true;
                            pose.abs = points::Then(FromVr(poses[device].mDeviceToAbsoluteTracking), FromVr(at));
                            pose.surface = s;
                            world.SetPanel(t.panel, pose);
                        }
                        const vr::HmdMatrix34_t to = ToVr(points::Then(FromVr(at), on));
                        err = ov->SetOverlayTransformTrackedDeviceRelative(p.mark, device, &to);
                        vr::HmdMatrix34_t lab = to;
                        lab.m[1][3] += float(kMarkM * 0.7);
                        ov->SetOverlayTransformTrackedDeviceRelative(p.label, device, &lab);
                    }
                }
                placed = err == vr::VROverlayError_None;
                ov->SetOverlayWidthInMeters(p.mark, float(points::MarkMetres(panel->metres)));
                ov->SetOverlayWidthInMeters(p.label, float(std::clamp(panel->metres * 0.08, 0.08, 0.22)));
            }
        } else if (t.kind == Where::kRoom) {
            const vr::HmdMatrix34_t to = Billboard({t.x, t.y, t.z}, hmd);
            placed = ov->SetOverlayTransformAbsolute(p.mark, vr::TrackingUniverseStanding, &to) == vr::VROverlayError_None;
            vr::HmdMatrix34_t lab = to;
            lab.m[1][3] += float(kMarkM * 0.8);
            ov->SetOverlayTransformAbsolute(p.label, vr::TrackingUniverseStanding, &lab);
            ov->SetOverlayWidthInMeters(p.mark, float(kMarkM));
            ov->SetOverlayWidthInMeters(p.label, float(kLabelM));
        }
        if (!placed) {
            ov->HideOverlay(p.mark);
            ov->HideOverlay(p.label);
            return;
        }
        ov->ShowOverlay(p.mark);
        ov->ShowOverlay(p.label);
    }
};

}  // namespace aicursor
