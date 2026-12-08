import os
import time
import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Tuple, List
import requests
import feedparser
from dotenv import load_dotenv
from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as mcp_http_client
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as mcp_http_client

load_dotenv()

WORLDMONITOR_MCP_URL = os.getenv("WORLDMONITOR_MCP_URL", "https://www.worldmonitor.app/api/mcp").strip()
BINANCE_MCP_URL = os.getenv("BINANCE_MCP_URL", "https://agent.binance.com/mcp/agentic").strip()
BLOCKWORKS_MCP_URL = os.getenv("BLOCKWORKS_MCP_URL", "https://mcp.blockworks.com/mcp").strip()
BLOCKWORKS_API_KEY = os.getenv("BLOCKWORKS_API_KEY", "").strip()
TOKENTERMINAL_API_KEY = os.getenv("TOKENTERMINAL_API_KEY", "").strip()


class ExternalIntelHub:
    """Penghubung MCP Server (World Monitor, Binance, Blockworks) & RSS Institusional."""

    async def _async_probe_mcp(self, url: str, headers: Dict[str, str] | None = None) -> Tuple[bool, str]:
        try:
            async with asyncio.timeout(12):
                async with mcp_http_client(url, headers=headers or {}) as streams:
                    read_stream, write_stream = streams[0], streams[1]
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools_res = await session.list_tools()
                        tool_count = len(getattr(tools_res, "tools", []))
                        return True, f"Aktif ({tool_count} MCP tools siap)"
        except Exception as e:
            return False, f"Gagal MCP: {str(e)[:95]}"

    def _probe_mcp_sync(self, url: str, headers: Dict[str, str] | None = None) -> Tuple[bool, str]:
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(lambda: asyncio.run(self._async_probe_mcp(url, headers=headers)))
            try:
                return fut.result(timeout=14)
            except Exception as e:
                return False, f"Timeout MCP: {str(e)[:80]}"

    def fetch_whitehouse_headlines(self, limit: int = 4) -> List[str]:
        try:
            feed = feedparser.parse("https://www.whitehouse.gov/news/feed/")
            return [entry.title for entry in getattr(feed, "entries", [])[:limit] if hasattr(entry, "title")]
        except Exception:
            return []

    def check_whitehouse_rss(self) -> Tuple[bool, str]:
        headlines = self.fetch_whitehouse_headlines(limit=3)
        if headlines:
            return True, f"Aktif ({len(headlines)} rilis resmi terbaru)"
        return False, "Feed kosong / timeout"

    def check_tokenterminal(self) -> Tuple[bool, str]:
        if not TOKENTERMINAL_API_KEY:
            return False, "TOKENTERMINAL_API_KEY belum diisi di .env"
        try:
            r = requests.get(
                "https://api.tokenterminal.com/v2/projects",
                headers={"Authorization": f"Bearer {TOKENTERMINAL_API_KEY}"},
                timeout=8,
            )
            if r.status_code == 200:
                return True, "Aktif (On-Chain KPI & Revenue)"
            return False, f"HTTP {r.status_code}"
        except Exception as e:
            return False, f"Error: {str(e)[:75]}"

    def check_all_external_status(self) -> Dict[str, Tuple[bool, str, int]]:
        bw_headers = {"Authorization": f"Bearer {BLOCKWORKS_API_KEY}"} if BLOCKWORKS_API_KEY else {}
        checks = [
            ("World Monitor Geopolitics MCP", lambda: self._probe_mcp_sync(WORLDMONITOR_MCP_URL)),
            ("Binance Agentic MCP", lambda: self._probe_mcp_sync(BINANCE_MCP_URL)),
            (
                "Blockworks Institutional MCP",
                (lambda: self._probe_mcp_sync(BLOCKWORKS_MCP_URL, headers=bw_headers))
                if BLOCKWORKS_API_KEY
                else (lambda: (False, "BLOCKWORKS_API_KEY belum diisi di .env")),
            ),
            ("Token Terminal On-Chain API", self.check_tokenterminal),
            ("White House Official RSS", self.check_whitehouse_rss),
        ]
        results: Dict[str, Tuple[bool, str, int]] = {}
        for label, fn in checks:
            t0 = time.time()
            ok, msg = fn()
            ms = int((time.time() - t0) * 1000)
            results[label] = (ok, msg, ms)
        return results
