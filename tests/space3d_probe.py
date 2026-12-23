#!/usr/bin/env python3
"""ft-space3d --probe on this machine's loopback: datagrams, a glide, spawn, with no FrameSpace.

    space3d_probe.py FT-SPACE3D
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from conf import ftipc  # noqa: E402


def check(what, ok):
    print(("ok  " if ok else "FAIL") + "  " + what)
    return ok


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip())
    binary = sys.argv[1]
    name = "ft_test_%d_space3d" % os.getpid()
    proc = subprocess.Popen([binary, "--probe", "--socket", name], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    client = ftipc.Client(timeout=1.0)
    try:
        ok = False
        reply = None
        for _ in range(50):
            reply = client.ask(name, "status")
            if reply and reply.startswith("ok "):
                ok = True
                break
            time.sleep(0.05)
        if not check("probe answers status", ok):
            return 1
        body = json.loads(reply[3:])
        ok = check("probe is not connected to FrameSpace", body.get("available") is False) and ok
        reply = client.ask(name, "cursor move 0.2 1.4 -0.8 ms 0")
        ok = check("cursor move", reply and reply.startswith("ok ")) and ok
        spawn = client.ask(name, '{"cmd":"spawn","kind":"box","xyz":[0.2,1.4,-0.8]}')
        ok = check("spawn a box", spawn and spawn.startswith("ok ")) and ok
        listed = client.ask(name, "list")
        body = json.loads(listed[3:]) if listed and listed.startswith("ok ") else {}
        ok = check("list has the box", any(e.get("kind") == "box" for e in body.get("entities", []))) and ok
        eid = body.get("entities", [{}])[0].get("id")
        if eid:
            ok = check("remove", client.ask(name, "remove %s" % eid).startswith("ok")) and ok
        model = client.ask(name, '{"cmd":"spawn","model":"/tmp/nope.glb","xyz":[0,1,-1]}')
        ok = check("a model without libftspace_asset is refused", model and "asset" in model) and ok
        ok = client.ask(name, "quit") == "ok" and ok
        proc.wait(timeout=3)
        ok = check("quit ends the process", proc.returncode == 0) and ok
        return 0 if ok else 1
    finally:
        client.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
