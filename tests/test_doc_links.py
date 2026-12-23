"""The docs' references, offline: every relative Markdown link names a file in the repo."""
import os
import pathlib
import re
import subprocess
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
TICKED = re.compile(r"`([A-Za-z0-9_.-]+/[A-Za-z0-9_./@-]*\.[A-Za-z0-9]+)`")
MD_REF = re.compile(r"(?<![\w./~$-])([A-Za-z0-9_-]+/[A-Za-z0-9_./-]*\.md)\b")
FENCE = re.compile(r"^\s*(```|~~~)")


def tracked():
    try:
        r = subprocess.run(["git", "-c", f"safe.directory={ROOT}", "ls-files", "-z",
                            "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, timeout=60)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    return [p for p in r.stdout.decode().split("\0") if p and (ROOT / p).is_file()]


def slug(heading):
    text = re.sub(r"`|\*\*|\[([^\]]*)\]\([^)]*\)", r"\1", heading.strip()).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def anchors(path, cache={}):
    if path not in cache:
        seen, found, fence = {}, set(), False
        for line in path.read_text(errors="replace").splitlines():
            if FENCE.match(line):
                fence = not fence
            elif not fence and (m := re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)):
                s = slug(m.group(1))
                n = seen.get(s, 0)
                seen[s] = n + 1
                found.add(s if n == 0 else f"{s}-{n}")
        found |= set(re.findall(r'<a (?:name|id)="([^"]+)"', path.read_text(errors="replace")))
        cache[path] = found
    return cache[path]


def prose(text):
    fence = False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fence = not fence
        elif not fence:
            yield n, line


class DocLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = tracked()
        if cls.files is None:
            raise unittest.SkipTest("no git here to list the repo's files")
        cls.known = set(cls.files) | {"/".join(p.split("/")[:i]) for p in cls.files for i in range(1, p.count("/") + 1)}

    def in_repo(self, path):
        path = pathlib.Path(os.path.normpath(path))
        return (path == ROOT or ROOT in path.parents) and (path == ROOT or str(path.relative_to(ROOT)) in self.known)

    def placeholder(self, target):
        return (any(c in target for c in "*<>${}~") or "build" in target.split("/")[:-1]
                or ".venv" in target.split("/"))

    def test_markdown_links(self):
        bad = []
        for rel in (p for p in self.files if p.endswith(".md")):
            path = ROOT / rel
            for n, line in prose(path.read_text(errors="replace")):
                for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                    if re.match(r"[a-z][a-z0-9+.-]*:", target) or self.placeholder(target):
                        continue
                    file, _, frag = target.partition("#")
                    dest = pathlib.Path(os.path.normpath(path.parent / urllib.parse.unquote(file))) if file else path
                    if not self.in_repo(dest):
                        bad.append(f"{rel}:{n}: {target} (no such file)")
                    elif frag and dest.suffix == ".md" and urllib.parse.unquote(frag).lower() not in anchors(dest):
                        bad.append(f"{rel}:{n}: {target} (no such heading)")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))

    def test_named_paths(self):
        bad = []
        for rel in self.files:
            path = ROOT / rel
            if {"test", "tests"} & set(rel.split("/")[:-1]):
                continue
            try:
                text = path.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            lines = prose(text) if rel.endswith(".md") else enumerate(text.splitlines(), 1)
            for n, line in lines:
                for target in TICKED.findall(line) + (MD_REF.findall(line) if rel.endswith(".md") else []):
                    if self.placeholder(target) or re.match(r"[a-z][a-z0-9+.-]*:", target):
                        continue
                    if not any((d / target).exists() for d in (path.parent, *path.parent.parents)
                               if d == ROOT or ROOT in d.parents):
                        if not (ROOT / target).exists():
                            bad.append(f"{rel}:{n}: `{target}` (no such file)")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
