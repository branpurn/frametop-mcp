"""A desktop PNG without touching SteamVR's compositor. grim, then spectacle, then gnome-screenshot."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_PNG = 32 * 1024 * 1024
UNAVAILABLE = "capture unavailable (no grim/spectacle)"


def _which(name: str) -> str | None:
    return shutil.which(name)


def _read_png(path: Path, directory: Path) -> tuple[bytes | None, str]:
    directory = directory.resolve()
    if path.is_symlink():
        resolved = path.resolve()
        if resolved.parent != directory:
            return None, UNAVAILABLE
        path = resolved
    elif not path.is_file():
        return None, UNAVAILABLE
    with path.open("rb") as stream:
        data = stream.read(MAX_PNG + 1)
    if len(data) > MAX_PNG:
        return None, "capture exceeds 32 MiB"
    if not data.startswith(PNG_MAGIC):
        return None, "capture is not PNG"
    return data, "ok"


def _run(argv: list[str], out: Path) -> bool:
    try:
        completed = subprocess.run(argv, capture_output=True, timeout=20, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    return completed.returncode == 0 and out.is_file()


def capture_png(panel: str | None = None) -> tuple[bytes | None, str]:
    """panel is unused in v1: a compositor grab would steal SteamVR's view."""
    del panel
    directory = Path(tempfile.mkdtemp(prefix="ft-mcp-cap-"))
    try:
        os.chmod(directory, 0o700)
        out = directory / "shot.png"
        grim = _which("grim")
        spectacle = _which("spectacle")
        gnome = _which("gnome-screenshot")
        if grim and _run([grim, str(out)], out):
            return _read_png(out, directory)
        if spectacle and _run([spectacle, "-b", "-n", "-o", str(out)], out):
            return _read_png(out, directory)
        if gnome and _run([gnome, "-f", str(out)], out):
            return _read_png(out, directory)
        return None, UNAVAILABLE
    finally:
        for child in directory.iterdir():
            try:
                child.unlink()
            except OSError:
                pass
        try:
            directory.rmdir()
        except OSError:
            pass
