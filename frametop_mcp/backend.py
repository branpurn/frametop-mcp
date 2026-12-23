"""Frametop I/O for MCP tools. RecordingBackend is the test double."""
import abc

from . import protocol


class FrametopBackend(abc.ABC):
    async def status(self) -> dict:
        """Optional extra fields; the status tool still asks the sockets itself."""
        return {}

    @abc.abstractmethod
    async def screens_ask(self, cmd: str) -> str | None: ...

    @abc.abstractmethod
    async def float_ask(self, cmd: str) -> str | None: ...

    @abc.abstractmethod
    async def pointer_ask(self, cmd: str) -> str | None: ...

    @abc.abstractmethod
    async def aicursor_ask(self, cmd: str) -> str | None: ...

    async def space3d_ask(self, cmd: str) -> str | None:
        """Optional @ft_space3d. Nobody listening is fine."""
        return None

    @abc.abstractmethod
    async def clip_get(self) -> tuple[str | None, str]:
        """(text, error) with error in {ok, empty, password, nodesktop, error}."""

    @abc.abstractmethod
    async def clip_set(self, text: str) -> str:
        """ok or error."""

    @abc.abstractmethod
    async def relay_ask(self, cmd: str) -> str | None: ...

    @abc.abstractmethod
    async def capture_panel(self, panel: str | None) -> tuple[bytes | None, str]: ...

    @abc.abstractmethod
    async def launch_app(self, desktop: str) -> str: ...

    @abc.abstractmethod
    async def open_url(self, url: str) -> str: ...

    async def cursor_kill(self) -> str | None:
        return await self.aicursor_ask(protocol.encode_kill())

    async def cursor_unkill(self) -> str | None:
        return await self.aicursor_ask(protocol.encode_unkill())

    async def show_acting(self, client_id: str, panel_key: str | None = None,
                          x: float = 0.5, y: float = 0.5, label: str = "AI",
                          ms: int = protocol.MS_DEFAULT) -> None:
        """Wearer-visible AI cursor. Nobody listening is fine: the mutation still runs."""
        await self.aicursor_ask(protocol.encode_show(client_id))
        if label:
            await self.aicursor_ask(protocol.encode_label(client_id, label))
        if panel_key:
            await self.aicursor_ask(protocol.encode_move_panel(client_id, panel_key, x, y, ms))
        await self.aicursor_ask(protocol.encode_state(client_id, "acting"))


class RecordingBackend(FrametopBackend):
    """Records every call; replies come from `replies` or a per-method default."""

    def __init__(self, replies: dict | None = None):
        self.calls: list[tuple] = []
        self.replies = dict(replies or {})

    def _reply(self, name: str, args, default):
        self.calls.append((name, args))
        if (name, args) in self.replies:
            return self.replies[(name, args)]
        if name in self.replies:
            return self.replies[name]
        return default

    async def status(self) -> dict:
        got = self._reply("status", (), {"ok": True})
        return got if isinstance(got, dict) else {"ok": True}

    async def screens_ask(self, cmd: str) -> str | None:
        return self._reply("screens_ask", (cmd,), "ok")

    async def float_ask(self, cmd: str) -> str | None:
        return self._reply("float_ask", (cmd,), "ok")

    async def pointer_ask(self, cmd: str) -> str | None:
        return self._reply("pointer_ask", (cmd,), "ok")

    async def aicursor_ask(self, cmd: str) -> str | None:
        return self._reply("aicursor_ask", (cmd,), "ok")

    async def space3d_ask(self, cmd: str) -> str | None:
        return self._reply("space3d_ask", (cmd,), None)

    async def clip_get(self) -> tuple[str | None, str]:
        got = self._reply("clip_get", (), (None, "empty"))
        return got

    async def clip_set(self, text: str) -> str:
        return self._reply("clip_set", (len(text),), "ok")

    async def relay_ask(self, cmd: str) -> str | None:
        # Do not keep typed text in the log of calls used by tests that dump calls.
        shown = cmd if not cmd.startswith("type ") else f"type n={len(cmd) - 5}"
        return self._reply("relay_ask", (shown,), "ok")

    async def capture_panel(self, panel: str | None) -> tuple[bytes | None, str]:
        return self._reply("capture_panel", (panel,), (None, "capture unavailable (no grim/spectacle)"))

    async def launch_app(self, desktop: str) -> str:
        return self._reply("launch_app", (desktop,), "ok")

    async def open_url(self, url: str) -> str:
        return self._reply("open_url", (url,), "ok")
