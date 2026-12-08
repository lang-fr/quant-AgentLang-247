import os
import time
import asyncio
from contextlib import AsyncExitStack
from typing import Dict, Tuple, List
import requests
import feedparser
from dotenv import load_dotenv
from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as mcp_http_client
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as mcp_http_client

try:
    import httpx
except ImportError:
    httpx = None

load_dotenv()

WORLDMONITOR_MCP_URL = os.getenv("WORLDMONITOR_MCP_URL", "https://www.worldmonitor.app/api/mcp").strip()
BINANCE_MCP_URL = os.getenv("BINANCE_MCP_URL", "https://agent.binance.com/mcp/agentic").strip()
BLOCKWORKS_MCP_URL = os.getenv("BLOCKWORKS_MCP_URL", "https://mcp.blockworks.com/mcp").strip()
BLOCKWORKS_API_KEY = os.getenv("BLOCKWORKS_API_KEY", "").strip()
TOKENTERMINAL_API_KEY = os.getenv("TOKENTERMINAL_API_KEY", "").strip()
WHITEHOUSE_RSS_URL = "https://www.whitehouse.gov/news/feed/"


def _unwrap_exception(exc: BaseException) -> str:
    """Membuka sub-exception asli di dalam Python ExceptionGroup / TaskGroup."""
    sub_excs = getattr(exc, "exceptions", None)
    if sub_excs:
        parts = [_unwrap_exception(sub) for sub in sub_excs]
        return " | ".join(dict.fromkeys(parts))
    return f"{type(exc).__name__}: {str(exc)}"


class ExternalIntelHub:
    """Penghubung MCP Server, REST API & RSS Institusional untuk AI Agent Trading."""

    async def _probe_mcp_endpoint(
        self,
        url: str,
        headers: Dict[str, str] | None = None,
        oauth_hint: str = "",
    ) -> Tuple[bool, str, int]:
        t0 = time.perf_counter()
        try:
            async with asyncio.timeout(12):
                async with AsyncExitStack() as stack:
                    streams = None
                    if headers and httpx is not None:
                        http_client = await stack.enter_async_context(
                            httpx.AsyncClient(headers=headers, timeout=12.0)
                        )
                        try:
                            streams = await stack.enter_async_context(
                                mcp_http_client(url, http_client=http_client)
                            )
                        except TypeError:
                            streams = None
                    if streams is None:
                        streams = await stack.enter_async_context(mcp_http_client(url))

                    read_stream, write_stream = streams[0], streams[1]
                    session = await stack.enter_async_context(
                        ClientSession(read_stream, write_stream)
                    )
                    await session.initialize()
                    tools_res = await session.list_tools()
                    tool_count = len(getattr(tools_res, "tools", []))
                    ms = int((time.perf_counter() - t0) * 1000)
                    return True, f"Aktif ({tool_count} MCP tools siap)", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            detail = _unwrap_exception(e)
            low = detail.lower()
            if ("401" in low or "403" in low or "unauthorized" in low or "server returned an error" in low) and oauth_hint:
                return False, oauth_hint, ms
            return False, f"Gagal MCP: {detail[:100]}", ms

    def _probe_blockworks_rest_fallback(self) -> Tuple[bool, str, int]:
        if not BLOCKWORKS_API_KEY:
            return False, "BLOCKWORKS_API_KEY belum diisi di .env", 0
        t0 = time.perf_counter()
        try:
            r = requests.get(
                "https://api.blockworks.com/v1/assets",
                headers={"x-blockworks-api-key": BLOCKWORKS_API_KEY},
                params={"limit": 1},
                timeout=8,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                return True, "Aktif via Blockworks REST API (x-blockworks-api-key)", ms
            return False, f"Blockworks API HTTP {r.status_code} (MCP butuh OAuth browser)", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Blockworks Error: {str(e)[:80]}", ms

    def fetch_whitehouse_headlines(self, limit: int = 3) -> List[str]:
        """Mengambil judul rilis resmi White House terbaru untuk injeksi konteks chat."""
        try:
            feed = feedparser.parse(WHITEHOUSE_RSS_URL)
            entries = getattr(feed, "entries", [])
            return [str(getattr(item, "title", "")).strip() for item in entries[:limit] if getattr(item, "title", "")]
        except Exception:
            return []

    def check_whitehouse_rss(self) -> Tuple[bool, str, int]:
        t0 = time.perf_counter()
        try:
            feed = feedparser.parse(WHITEHOUSE_RSS_URL)
            ms = int((time.perf_counter() - t0) * 1000)
            count = len(getattr(feed, "entries", []))
            if count > 0:
                return True, f"Aktif ({count} rilis resmi terbaru)", ms
            return False, "Feed kosong", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Error RSS: {str(e)[:70]}", ms

    def check_tokenterminal(self) -> Tuple[bool, str, int]:
        if not TOKENTERMINAL_API_KEY:
            return False, "TOKENTERMINAL_API_KEY belum diisi di .env", 0
        t0 = time.perf_counter()
        try:
            r = requests.get(
                "https://api.tokenterminal.com/v2/projects",
                headers={"Authorization": f"Bearer {TOKENTERMINAL_API_KEY}"},
                timeout=8,
            )
            ms = int((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                return True, "Aktif (On-Chain KPI & Revenue)", ms
            return False, f"HTTP {r.status_code}", ms
        except Exception as e:
            ms = int((time.perf_counter() - t0) * 1000)
            return False, f"Error: {str(e)[:70]}", ms

    def check_all_external_status(self) -> Dict[str, Tuple[bool, str, int]]:
        async def _run_all():
            bw_headers = (
                {
                    "x-blockworks-api-key": BLOCKWORKS_API_KEY,
                    "Authorization": f"Bearer {BLOCKWORKS_API_KEY}",
                }
                if BLOCKWORKS_API_KEY
                else None
            )
            wm_task = self._probe_mcp_endpoint(WORLDMONITOR_MCP_URL)
            bn_task = self._probe_mcp_endpoint(
                BINANCE_MCP_URL,
                oauth_hint="Butuh OAuth Browser — gunakan Binance Futures API utama",
            )
            bw_task = self._probe_mcp_endpoint(
                BLOCKWORKS_MCP_URL,
                headers=bw_headers,
                oauth_hint="MCP butuh OAuth Browser",
            )
            return await asyncio.gather(wm_task, bn_task, bw_task)

        wm_res, bn_res, bw_res = asyncio.run(_run_all())
        if not bw_res[0]:
            bw_res = self._probe_blockworks_rest_fallback()

        return {
            "World Monitor MCP": wm_res,
            "Binance Agentic MCP": bn_res,
            "Blockworks MCP/API": bw_res,
            "Token Terminal API": self.check_tokenterminal(),
            "White House RSS": self.check_whitehouse_rss(),
        }


if __name__ == "__main__":
    hub = ExternalIntelHub()
    for name, (ok, msg, ms) in hub.check_all_external_status().items():
        icon = "✅" if ok else "⚠️"
        print(f"{icon} {name} ({ms}ms): {msg}")
