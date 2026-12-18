"""Cliente MCP: sobe o servidor por STDIO e informa os roots (pastas autorizadas)."""
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ListRootsResult, Root

AQUI = Path(__file__).resolve().parent


class MCPClient:
    def __init__(self, roots: list[Path]):
        self.roots = [r.resolve() for r in roots]
        self._stack = AsyncExitStack()

    async def _listar_roots(self, context):
        return ListRootsResult(roots=[Root(uri=r.as_uri(), name=r.name) for r in self.roots])

    async def conectar(self):
        params = StdioServerParameters(command=sys.executable, args=[str(AQUI / "mcp_server.py")])
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self.session = await self._stack.enter_async_context(
            ClientSession(read, write, list_roots_callback=self._listar_roots))
        await self.session.initialize()

    async def tools(self):
        return (await self.session.list_tools()).tools

    async def chamar(self, nome: str, args: dict) -> tuple[str, bool]:
        res = await self.session.call_tool(nome, args)
        return "\n".join(c.text for c in res.content if c.type == "text"), bool(res.isError)

    async def fechar(self):
        await self._stack.aclose()
