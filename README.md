# Rótulos MCP

Um chat em que a pessoa pede, em português, "diagrame o rótulo X com 2 mm entre as unidades" e recebe o PDF pronto para a gráfica, com contorno de corte. Quem faz o trabalho é uma IA (Groq, `openai/gpt-oss-120b`) que usa um **servidor MCP** para chamar um serviço de imposição de rótulos que já existia.

Projeto pessoal para estudar e demonstrar o **Model Context Protocol** em um caso real, não em um exemplo de tutorial. O conhecimento de MCP aplicado aqui (Roots, transportes, notificações e o restante dos tópicos avançados) veio do curso **MCP Advanced Topics**, da [Claude Academy](https://academy.claude.com).

## O que o projeto mostra

- **Servidor e cliente MCP completos** (Python SDK, `FastMCP`, transporte STDIO), com seis tools que expõem um serviço de produção gráfica à IA.
- **Roots aplicados de verdade:** o cliente declara as pastas autorizadas, o servidor as consulta a cada chamada e recusa qualquer arquivo fora delas. O SDK não faz essa checagem, então ela é implementada em `caminho_permitido` e passa por toda tool que toca em arquivo. Caminhos com `..` e links simbólicos são resolvidos antes da comparação.
- **Laço de tool-calling com streaming:** o backend conversa com a Groq (API compatível com OpenAI), executa as tools no MCP e transmite cada passo ao navegador em NDJSON. A interface mostra o cartão de cada chamada, com spinner, argumentos e resultado, enquanto ela acontece.
- **Integração com código existente sem reescrevê-lo:** o servidor importa o motor de imposição (PyMuPDF, OpenCV, Shapely) e repete as validações que antes só existiam na camada web.
- **Interface sem framework:** HTML, CSS e JS puros, com upload de PDF/EPS pelo chat e botão de download do resultado.

## Como funciona

```
Navegador ──NDJSON──▶ chat.py ──▶ Groq (gpt-oss-120b)
                         │
                         ▼
                  mcp_client.py ──STDIO──▶ mcp_server.py ──▶ imposicao.py / orcamento.py
                  (informa os roots)       (confere os roots)   (serviço de diagramação)
```

| Arquivo | Papel |
|---|---|
| `mcp_server.py` | Tools: `listar_roots`, `listar_arquivos`, `medir_rotulo`, `gerar_diagramacao`, `listar_papeis`, `orcar` |
| `mcp_client.py` | Sobe o servidor e responde `list_roots` com as pastas autorizadas |
| `chat.py` | Laço de tool-calling, streaming, upload e download |
| `web/` | Interface do chat |

O serviço de diagramação é o repositório [Automacao-Diagramacao-Rotulos](https://github.com/lucasdbf/Automacao-Diagramacao-Rotulos), usado sem alterações.

## Decisões de projeto

- **Roots em vez de caminhos completos:** o usuário cita só o nome do arquivo e o modelo o encontra com `listar_arquivos`. Ao mesmo tempo, o modelo não consegue ler nem gravar fora das pastas liberadas.
- **Importar o serviço em vez de chamá-lo por HTTP:** o MCP funciona sem o servidor web do serviço no ar, com menos peças para subir.
- **Trabalho pesado fora do laço de eventos:** a geração roda em `asyncio.to_thread`, então o chat não trava durante a renderização.
- **Simplicidade deliberada:** só o que os materiais de MCP estudados ensinam, sem camadas extras.

## Rodar

Requer Python 3.10+, uma chave da Groq e, para EPS, o Ghostscript (`gs`).

**Sobre a chave de API:** o projeto usa a chave da [Groq](https://console.groq.com/keys), não a da Claude, por motivo de custo: a Groq oferece uma chave gratuita, enquanto a API da Claude é paga. O servidor MCP não depende do modelo, então a troca de provedor só mexeria no `chat.py`.

**Importante:** o MCP depende do serviço [Automacao-Diagramacao-Rotulos](https://github.com/lucasdbf/Automacao-Diagramacao-Rotulos) e não funciona sem ele. Clone os dois repositórios **lado a lado**, com a pasta do serviço chamada `automacao-diagramacao-rotulo`, que é o nome que o MCP procura:

```
git clone https://github.com/lucasdbf/Automacao-Diagramacao-Rotulos.git automacao-diagramacao-rotulo
git clone https://github.com/lucasdbf/mcp-diagramacao-rotulos.git mcp-rotulos
cd mcp-rotulos
```

Depois:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # preencha GROQ_API_KEY
.venv/bin/python chat.py    # http://127.0.0.1:8100
```

Envie o rótulo (PDF/EPS) pelo clipe do chat e peça, por exemplo: "diagrame o rótulo com offset de 2 mm". Para usar outras pastas, defina `ROOTS` no `.env`.

## Limites conhecidos

- Não há testes automatizados. A verificação foi feita chamando as tools pelo cliente MCP e testando os endpoints com `curl`.
- O histórico da conversa fica só na memória do processo.
- O chat é local (`127.0.0.1`), sem autenticação.
