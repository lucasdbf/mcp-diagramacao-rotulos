"""Chat web: navegador <-> Groq (modelo com tools) <-> servidor MCP.

Uso: .venv/bin/python chat.py  ->  http://127.0.0.1:8100
"""
import json, os, re
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI
from pydantic import BaseModel

from mcp_client import AQUI, MCPClient

load_dotenv(AQUI / ".env")
MODELO = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
ROOTS = [Path(p).expanduser() for p in os.getenv("ROOTS", str(AQUI / "arquivos")).split(os.pathsep)]
SISTEMA = ("Você ajuda a gerar diagramações de rótulos (folha 330x483 mm) e orçamentos. Responda em português. "
           "O usuário cita arquivos só pelo nome: use listar_arquivos para achá-los. "
           "Depois de gerar uma diagramação, informe colunas, linhas, unidades por folha e o nome do arquivo.")

llm = AsyncOpenAI(base_url="https://api.groq.com/openai/v1", api_key=os.getenv("GROQ_API_KEY", "sem-chave"))
mcp = MCPClient(ROOTS)
historico: dict[str, list] = {}  # shortcut: memória do processo, uma conversa por aba; trocar por banco se precisar persistir
ferramentas: list = []


@asynccontextmanager
async def vida(app):
    for r in mcp.roots:
        r.mkdir(parents=True, exist_ok=True)
    await mcp.conectar()
    ferramentas[:] = [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.inputSchema}}
                      for t in await mcp.tools()]
    yield
    await mcp.fechar()


app = FastAPI(lifespan=vida)


class Pergunta(BaseModel):
    sid: str
    texto: str


def linha(**ev) -> str:
    return json.dumps(ev, ensure_ascii=False) + "\n"


@app.post("/api/chat")
async def chat(p: Pergunta):
    msgs = historico.setdefault(p.sid, [{"role": "system", "content": SISTEMA}])
    msgs.append({"role": "user", "content": p.texto})

    async def fluxo():
        try:
            for _ in range(8):  # limite de voltas de tool-calling
                r = (await llm.chat.completions.create(model=MODELO, messages=msgs, tools=ferramentas)).choices[0].message
                msgs.append(r.model_dump(exclude_none=True, include={"role", "content", "tool_calls"}))
                if r.content:
                    yield linha(tipo="texto", texto=r.content)
                if not r.tool_calls:
                    break
                for tc in r.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except ValueError:
                        args = {}
                    yield linha(tipo="tool", id=tc.id, nome=tc.function.name, args=args)
                    try:
                        saida, erro = await mcp.chamar(tc.function.name, args)
                    except Exception as e:
                        saida, erro = str(e), True
                    msgs.append({"role": "tool", "tool_call_id": tc.id, "content": saida})
                    yield linha(tipo="resultado", id=tc.id, resultado=saida, erro=erro)
        except Exception as e:
            yield linha(tipo="erro", texto=f"Falha ao falar com a IA: {e}")
        yield linha(tipo="fim")

    return StreamingResponse(fluxo(), media_type="application/x-ndjson")


LIMITE = 80 * 1024 * 1024  # bytes por upload


@app.post("/api/upload")
def upload(arquivo: UploadFile = File(...)):
    """Grava o rótulo no primeiro root; nome repetido ganha sufixo para não sobrescrever."""
    p = Path(arquivo.filename or "")
    if p.suffix.lower() not in (".pdf", ".eps"):
        raise HTTPException(400, "Envie o rótulo em PDF ou EPS.")
    dados = arquivo.file.read(LIMITE + 1)
    if len(dados) > LIMITE:
        raise HTTPException(413, "Arquivo maior que 80 MB.")
    base = re.sub(r"[^\w.-]+", "_", p.stem) or "rotulo"
    destino, n = mcp.roots[0] / f"{base}{p.suffix.lower()}", 1
    while destino.exists():
        n += 1
        destino = mcp.roots[0] / f"{base}_{n}{p.suffix.lower()}"
    destino.write_bytes(dados)
    return {"nome": destino.name}


@app.get("/api/arquivos/{nome}")
def baixar(nome: str):
    for r in mcp.roots:
        f = (r / nome).resolve()
        if f.is_file() and r in f.parents and nome == f.name:  # só arquivos direto dentro de um root
            return FileResponse(f, filename=f.name)
    raise HTTPException(404, "Arquivo não encontrado.")


app.mount("/", StaticFiles(directory=AQUI / "web", html=True), name="web")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8100)
