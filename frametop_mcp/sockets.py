"""Live Frametop sockets via conf.ftipc. Clipboard and capture stay off the datagram path."""
import re
import shutil
import subprocess

import anyio

from conf import ftipc

from . import capture as capture_mod
from . import protocol
from . import space3d as space3d_proto
from .backend import FrametopBackend
from .urls import validate as validate_url

SOCK_SCREENS = "ft_screens"
SOCK_FLOAT = "frametop_float"
SOCK_POINTER = "ft_pointer_helper"
SOCK_AICURSOR = protocol.SOCK
SOCK_SPACE3D = space3d_proto.SOCK
SOCK_RELAY = "frametop_relay"

DESKTOP_RE = re.compile(r"^[A-Za-z0-9._-]+(\.desktop)?$")
CLIP_MAX = 1 << 20


class FtipcBackend(FrametopBackend):
    def __init__(self, client: ftipc.Client | None = None, timeout: float = 1.0):
        self.client = client or ftipc.Client(timeout=timeout)
        self.timeout = timeout
        self._lock = anyio.Lock()

    async def _ask(self, to: str, cmd: str, timeout: float | None = None) -> str | None:
        async with self._lock:
            return await anyio.to_thread.run_sync(
                self.client.ask, to, cmd, timeout if timeout is not None else self.timeout)

    async def _send(self, to: str, cmd: str) -> bool:
        async with self._lock:
            return await anyio.to_thread.run_sync(self.client.send, to, cmd)

    async def screens_ask(self, cmd: str) -> str | None:
        return await self._ask(SOCK_SCREENS, cmd)

    async def float_ask(self, cmd: str) -> str | None:
        # spotlist waits on KWin's report (up to ~3 s).
        wait = 4.0 if cmd.split()[:1] == ["spotlist"] or cmd.split()[:1] == ["windows"] else None
        return await self._ask(SOCK_FLOAT, cmd, wait)

    async def pointer_ask(self, cmd: str) -> str | None:
        return await self._ask(SOCK_POINTER, cmd)

    async def aicursor_ask(self, cmd: str) -> str | None:
        return await self._ask(SOCK_AICURSOR, cmd)

    async def space3d_ask(self, cmd: str) -> str | None:
        return await self._ask(SOCK_SPACE3D, cmd)

    async def relay_ask(self, cmd: str) -> str | None:
        return await self._ask(SOCK_RELAY, cmd)

    async def clip_get(self) -> tuple[str | None, str]:
        exe = shutil.which("ft-clip")
        if not exe:
            return None, "error"
        try:
            completed = await anyio.to_thread.run_sync(
                lambda: subprocess.run([exe, "get"], capture_output=True, timeout=8, check=False))
        except (OSError, subprocess.TimeoutExpired):
            return None, "error"
        err = (completed.stderr or b"").decode("utf-8", "replace")
        if completed.returncode == 0:
            text = (completed.stdout or b"").decode("utf-8", "replace")
            return text, "ok"
        if completed.returncode == 1:
            if "password" in err.lower():
                return None, "password"
            return None, "empty"
        if completed.returncode == 2:
            return None, "nodesktop"
        return None, "error"

    async def clip_set(self, text: str) -> str:
        if not text or len(text) > CLIP_MAX:
            return "error"
        exe = shutil.which("ft-clip")
        if not exe:
            return "error"
        payload = text.encode("utf-8")

        def run():
            return subprocess.run([exe, "set"], input=payload, capture_output=True, timeout=8, check=False)

        try:
            completed = await anyio.to_thread.run_sync(run)
        except (OSError, subprocess.TimeoutExpired):
            return "error"
        return "ok" if completed.returncode == 0 else "error"

    async def capture_panel(self, panel: str | None) -> tuple[bytes | None, str]:
        return await anyio.to_thread.run_sync(capture_mod.capture_png, panel)

    async def launch_app(self, desktop: str) -> str:
        if not DESKTOP_RE.fullmatch(desktop):
            return "error bad desktop file"
        app = desktop if desktop.endswith(".desktop") else desktop + ".desktop"
        reply = await self.float_ask(f"launch {app}")
        if reply is None:
            return "error nobody"
        return reply

    async def open_url(self, url: str) -> str:
        url = validate_url(url)
        exe = shutil.which("xdg-open")
        if not exe:
            return "error no xdg-open"
        try:
            completed = await anyio.to_thread.run_sync(
                lambda: subprocess.run([exe, url], capture_output=True, timeout=8, check=False,
                                       start_new_session=True))
        except (OSError, subprocess.TimeoutExpired):
            return "error"
        return "ok" if completed.returncode == 0 else "error"

    def aicursor_send(self, cmd: str) -> bool:
        """Sync one-shot for SIGUSR1/ctl: do not wait for a reply."""
        try:
            return self.client.send(SOCK_AICURSOR, cmd)
        except OSError:
            return False
