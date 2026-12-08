import os
import asyncio
from typing import Dict, Tuple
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


class ExternalIntelHub:
    """Penghubung MCP Server & RSS Institusional untuk AI Agent Trading."""

    async def _open_stream(self, url: str, headers: Dict[str, str] | None = None):
        if headers and httpx is not None:
            async with httpx.AsyncClient(headers=headers, timeout=12.0) as http_client:
                try:
                    async with mcp_http_client(url, http_client=http_client) as streams:
                        yield streams
                        return
                except TypeError:
                    pass
        async with mcp_http_client(url) as streams:
            yield streams

    async def _probe_mcp_endpoint(self, url: str, headers: Dict[str, str] | None = None) -> Tuple[bool, str]:
        try:
            async with asyncio.timeout(12):
                async for streams in self._open_stream(url, headers=headers):
                    read_stream, write_stream = streams[0], streams[1]
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools_res = await session.list_tools()
                        tool_count = len(getattr(tools_res, "tools", []))
                        return True, f"Aktif ({tool_count} MCP tools siap)"
        except Exception as e:
            return False, f"Gagal MCP: {str(e)[:90]}"

    def check_whitehouse_rss(self) -> Tuple[bool, str]:
        try:
            feed = feedparser.parse("https://www.whitehouse.gov/news/feed/")
            count = len(getattr(feed, "entries", []))
            if count > 0:
                return True, f"Aktif ({count} rilis resmi terbaru)"
            return False, "Feed kosong"
        except Exception as e:
            return False, f"Error RSS: {str(e)[:70]}"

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
            return False, f"Error: {str(e)[:70]}"

    def check_all_external_status(self) -> Dict[str, Tuple[bool, str]]:
        async def _run_all():
            bw_headers = {"Authorization": f"Bearer {BLOCKWORKS_API_KEY}"} if BLOCKWORKS_API_KEY else None
            wm_task = self._probe_mcp_endpoint(WORLDMONITOR_MCP_URL)
            bn_task = self._probe_mcp_endpoint(BINANCE_MCP_URL)
            bw_task = self._probe_mcp_endpoint(BLOCKWORKS_MCP_URL, headers=bw_headers)
            wm_res, bn_res, bw_res = await asyncio.gather(wm_task, bn_task, bw_task)
            return {
                "World Monitor MCP": wm_res,
                "Binance Agentic MCP": bn_res,
                "Blockworks MCP/API": bw_res,
            }

        results = asyncio.run(_run_all())
        results["Token Terminal API"] = self.check_tokenterminal()
        results["White House RSS"] = self.check_whitehouse_rss()
        return results


if __name__ == "__main__":
    hub = ExternalIntelHub()
    for name, (ok, msg) in hub.check_all_external_status().items():
        icon = "✅" if ok else "⚠️"
        print(f"{icon} {name}: {msg}")
