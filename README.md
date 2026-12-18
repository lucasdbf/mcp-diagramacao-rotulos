# Rótulos MCP

Chat com IA (Groq, `openai/gpt-oss-120b`) que gera diagramações e orçamentos de rótulos usando o serviço `../automacao-diagramacao-rotulo`, via servidor MCP.

## Rodar

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # preencha GROQ_API_KEY
.venv/bin/python chat.py    # http://127.0.0.1:8100
```

Envie o rótulo (PDF/EPS) pelo clipe do chat (ele vai para a primeira pasta de `ROOTS`) ou coloque-o em `arquivos/`, e peça, por exemplo: "diagrame o teste.pdf com gutter 2 mm". O PDF gerado sai na mesma pasta, com botão de download no chat. Para outras pastas, defina `ROOTS` no `.env`.

## Como funciona

- `mcp_server.py` — servidor MCP (STDIO) com as tools `listar_roots`, `listar_arquivos`, `medir_rotulo`, `gerar_diagramacao`, `listar_papeis`, `orcar`.
- `mcp_client.py` — cliente que sobe o servidor e informa os **roots**.
- `chat.py` + `web/` — chat web; faz o laço de tool-calling entre Groq e o MCP e transmite os eventos ao navegador.

**Roots:** o cliente declara as pastas autorizadas; o servidor as consulta (`list_roots`) a cada chamada e recusa qualquer arquivo fora delas (`caminho_permitido`). Assim o usuário cita só o nome do arquivo e o modelo o encontra com `listar_arquivos`.
