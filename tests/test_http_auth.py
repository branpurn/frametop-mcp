# testgate: alone
"""Bearer gate: /healthz is open; /mcp without a matching token is 401."""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import httpx
except ImportError:
    httpx = None

try:
    from frametop_mcp.httpapp import wrap_http
except ImportError:
    wrap_http = None


async def _inner(scope, receive, send):
    if scope["type"] != "http":
        return
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"ok"})


class HttpAuth(unittest.TestCase):
    def test_healthz_and_bearer(self):
        if httpx is None or wrap_http is None:
            self.skipTest("httpx/starlette not installed")
        token = "a" * 64
        app = wrap_http(_inner, token)

        async def run():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                health = await client.get("/healthz")
                self.assertEqual(health.status_code, 200)
                body = health.json()
                self.assertIs(body["ok"], True)
                self.assertEqual(body["version"], "1.1.0")
                self.assertNotIn("token", health.text)
                missing = await client.get("/mcp")
                self.assertEqual(missing.status_code, 401)
                self.assertTrue(missing.headers.get("www-authenticate", "").lower().startswith("bearer"))
                wrong = await client.get("/mcp", headers={"Authorization": "Bearer " + "b" * 64})
                self.assertEqual(wrong.status_code, 401)
                prefix = await client.get("/mcp", headers={"Authorization": "Bearer " + token[:8]})
                self.assertEqual(prefix.status_code, 401)
                good = await client.get("/mcp", headers={"Authorization": "Bearer " + token})
                self.assertEqual(good.status_code, 200)
                self.assertEqual(good.text, "ok")

        asyncio.run(run())


class HttpLifespan(unittest.TestCase):
    def test_inner_lifespan_runs(self):
        if httpx is None or wrap_http is None:
            self.skipTest("httpx/starlette not installed")
        from starlette.applications import Starlette as _S
        from contextlib import asynccontextmanager
        ran = []

        @asynccontextmanager
        async def life(_app):
            ran.append("start")
            yield
            ran.append("stop")

        app = wrap_http(_S(lifespan=life), "a" * 64)

        async def run():
            async with app.router.lifespan_context(app):
                self.assertEqual(ran, ["start"])
            self.assertEqual(ran, ["start", "stop"])

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
