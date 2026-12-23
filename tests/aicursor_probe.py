#!/usr/bin/env python3
"""ft-aicursor --probe on this machine's loopback: the protocol, a glide, and kill, with no SteamVR.

    aicursor_probe.py FT-AICURSOR-PROBE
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
    name = "ft_test_%d_aicursor" % os.getpid()
    proc = subprocess.Popen([binary, "--probe", "--socket", name], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    client = ftipc.Client(timeout=1.0)
    try:
        ok = False
        for _ in range(50):
            reply = client.ask(name, "status")
            if reply and reply.startswith("ok "):
                ok = True
                break
            time.sleep(0.05)
        if not check("probe answers status", ok):
            return 1
        body = json.loads(reply[3:])
        ok = check("nobody is shown yet", body.get("clients") == [] and body.get("killed") is False)
        ok = client.ask(name, "show c1 AI") == "ok" and ok
        ok = client.ask(name, "move c1 panel frametop.screen.0 0 0 ms 0") == "ok" and ok
        reply = client.ask(name, "status")
        body = json.loads(reply[3:]) if reply and reply.startswith("ok ") else {}
        clients = {c["id"]: c for c in body.get("clients", [])}
        ok = check("a client sits on the panel", clients.get("c1", {}).get("kind") == "panel" and
                   abs(clients["c1"]["x"]) < 1e-3) and ok
        ok = client.ask(name, "state c1 pointing") == "ok" and ok
        ok = client.ask(name, "kill") == "ok" and ok
        reply = client.ask(name, "status")
        body = json.loads(reply[3:]) if reply and reply.startswith("ok ") else {}
        ok = check("kill is on", body.get("killed") is True) and ok
        why = client.ask(name, "move c1 room 0 1 0")
        ok = check("a move while killed is refused", why == "error killed") and ok
        ok = client.ask(name, "unkill") == "ok" and ok
        ok = client.ask(name, '{"cmd":"move","id":"c1","x":0.2,"y":1.5,"z":-1.0,"ms":0}') == "ok" and ok
        reply = client.ask(name, "status")
        body = json.loads(reply[3:]) if reply and reply.startswith("ok ") else {}
        clients = {c["id"]: c for c in body.get("clients", [])}
        ok = check("JSON move is in the room", clients.get("c1", {}).get("kind") == "room" and
                   abs(clients["c1"]["z"] + 1) < 1e-3) and ok
        bad = client.ask(name, "explode")
        ok = check("unknown is an error", bad and bad.startswith("error")) and ok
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
