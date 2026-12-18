"""Servidor MCP: expõe a diagramação e o orçamento de rótulos como tools.

Roots: o cliente informa as pastas autorizadas; o servidor só lê/escreve dentro delas
(o SDK não faz essa checagem, por isso `caminho_permitido` é chamado em toda tool com arquivo).
"""
import asyncio, sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from mcp.server.fastmcp import Context, FastMCP

SERVICO = Path(__file__).resolve().parent.parent / "automacao-diagramacao-rotulo"
sys.path.insert(0, str(SERVICO))
import imposicao, orcamento  # noqa: E402

mcp = FastMCP("RotulosMCP", log_level="ERROR")
EXTENSOES = (".pdf", ".eps")


async def roots_autorizados(ctx: Context) -> list[Path]:
    res = await ctx.session.list_roots()
    return [Path(unquote(urlparse(str(r.uri)).path)).resolve() for r in res.roots]


def caminho_permitido(caminho: Path, roots: list[Path]) -> bool:
    c = caminho.resolve()  # resolve() desfaz ".." e links simbólicos antes de comparar
    return any(c == r or r in c.parents for r in roots)


async def resolver(nome: str, ctx: Context) -> Path:
    """Aceita caminho completo ou só o nome do arquivo (procurado dentro dos roots)."""
    roots = await roots_autorizados(ctx)
    if not roots:
        raise ValueError("Nenhuma pasta autorizada (roots) foi informada pelo cliente.")
    p = Path(nome).expanduser()
    candidatos = [p] if p.is_absolute() else [r / p for r in roots]
    for c in candidatos:
        if c.is_file() and caminho_permitido(c, roots):
            return c.resolve()
    if p.is_absolute() and p.exists():
        raise ValueError(f"Acesso negado: {nome} está fora das pastas autorizadas.")
    raise ValueError(f"Arquivo '{nome}' não encontrado nas pastas autorizadas. Use listar_arquivos.")


@mcp.tool()
async def listar_roots(ctx: Context) -> list[str]:
    """Lista as pastas que o servidor pode acessar."""
    return [str(r) for r in await roots_autorizados(ctx)]


@mcp.tool()
async def listar_arquivos(ctx: Context) -> list[str]:
    """Lista os rótulos (PDF/EPS) e as diagramações geradas dentro das pastas autorizadas."""
    achados = []
    for r in await roots_autorizados(ctx):
        achados += [str(f) for f in sorted(r.rglob("*")) if f.is_file() and f.suffix.lower() in EXTENSOES]
    return achados


@mcp.tool()
async def medir_rotulo(rotulo: str, ctx: Context) -> dict:
    """Tamanho original da prancheta do rótulo (PDF/EPS), em mm."""
    arq = await resolver(rotulo, ctx)
    larg, alt = await asyncio.to_thread(imposicao.medida_rotulo, str(arq), str(arq.with_suffix(".medida.tmp.pdf")))
    return {"largura_mm": round(larg, 2), "altura_mm": round(alt, 2)}


@mcp.tool()
async def gerar_diagramacao(
    rotulo: str,
    ctx: Context,
    offset: float = 1.5,
    gutter: float = 1.0,
    gutter_y: float | None = None,
    rot: str = "auto",
    caixa: bool = False,
    largura: float | None = None,
    altura: float | None = None,
    dpi: int = 600,
) -> dict:
    """Gera a folha 330x483 mm com o rótulo repetido e o contorno de corte (PDF).

    rotulo: nome do arquivo PDF/EPS (ou caminho) dentro das pastas autorizadas.
    offset: mm do corte além da arte (-20 a 20). gutter/gutter_y: mm entre rótulos (0 a 20).
    rot: "auto", "0", "90" ou "-90". caixa: grade pela prancheta em vez da silhueta.
    largura/altura: mm para redimensionar o rótulo (1 a 320; informando só um, mantém a proporção).
    dpi: 150, 300, 600 ou 1200. O PDF sai na mesma pasta do rótulo.
    """
    # mesmas validações do servidor.py do serviço (gerar() não as faz)
    if rot not in ("auto", "0", "90", "-90"):
        raise ValueError("rot deve ser auto, 0, 90 ou -90.")
    if not -20 <= offset <= 20:
        raise ValueError("offset deve ficar entre -20 e 20 mm.")
    if not (0 <= gutter <= 20 and (gutter_y is None or 0 <= gutter_y <= 20)):
        raise ValueError("gutter deve ficar entre 0 e 20 mm.")
    if any(v is not None and not 1 <= v <= 320 for v in (largura, altura)):
        raise ValueError("largura e altura devem ficar entre 1 e 320 mm.")
    if dpi not in (150, 300, 600, 1200):
        raise ValueError("dpi deve ser 150, 300, 600 ou 1200.")
    arq = await resolver(rotulo, ctx)
    if arq.suffix.lower() not in EXTENSOES:
        raise ValueError("Envie o rótulo em PDF ou EPS.")
    saida = arq.parent / f"diagramacao_{arq.stem}"
    r = await asyncio.to_thread(
        imposicao.gerar, str(arq), str(SERVICO / "gabarito.svg"), str(saida),
        gutter, gutter_y, offset, rot, caixa, dpi, largura, altura)
    return {
        "arquivo": saida.name + ".pdf", "colunas": r["colunas"], "linhas": r["linhas"], "unidades_por_folha": r["unidades"],
        "rotulo_mm": [round(v, 2) for v in r["rotulo_mm"]], "contorno_mm": [round(v, 2) for v in r["contorno_mm"]],
        "rotacao": r["rotacao"], "aproveitamento_real_pct": round(r["aproveitamento_real"], 1),
    }


@mcp.tool()
def listar_papeis() -> list[str]:
    """Papéis disponíveis para orçamento."""
    return [p["nome"] for p in orcamento.carregar()["papeis"]]


@mcp.tool()
def orcar(papel: str, largura: float, altura: float, quantidade: int, espaco: float = 0.0, por_folha: int | None = None) -> dict:
    """Orçamento de rótulos. papel: nome (ou parte) de um papel de listar_papeis; medidas em mm.

    por_folha: unidades por folha vindas de gerar_diagramacao (opcional; sem ele, calcula por retângulos).
    """
    nomes = [p["nome"].lower() for p in orcamento.carregar()["papeis"]]
    achados = [i for i, n in enumerate(nomes) if papel.lower() == n] or [i for i, n in enumerate(nomes) if papel.lower() in n]
    if len(achados) != 1:
        raise ValueError(f"Papel '{papel}' ambíguo ou inexistente. Opções: {', '.join(nomes)}")
    return orcamento.calcular(achados[0], largura, altura, quantidade, espaco, por_folha)


if __name__ == "__main__":
    mcp.run(transport="stdio")
