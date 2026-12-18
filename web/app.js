const sid = crypto.randomUUID();
const $ = (id) => document.getElementById(id);
const msgs = $("mensagens"), texto = $("texto"), enviar = $("enviar");
const el = (tag, cls, txt) => Object.assign(document.createElement(tag), { className: cls || "", textContent: txt ?? "" });

function mensagem(papel, conteudo) {
  const m = el("div", `msg ${papel}`), av = el("div", "avatar", papel === "user" ? "👤" : "🤖"), b = el("div", "balao");
  if (conteudo) b.textContent = conteudo;
  m.append(...(papel === "user" ? [b, av] : [av, b]));
  msgs.append(m);
  msgs.scrollTop = msgs.scrollHeight;
  return b;
}

function cartaoTool(ev) {
  const c = el("div", "tool"), topo = el("div", "topo"), d = el("details"), pre = el("pre", "", JSON.stringify(ev.args, null, 2));
  topo.append(el("span", "spin"), el("span", "", "🔧"), el("span", "", ev.nome), el("span", "selo", "chamada"));
  d.append(el("summary", "", "Mostrar detalhes"), pre);
  c.append(topo, d);
  return { c, topo, pre, args: ev.args };
}

function concluir(t, ev) {
  t.topo.firstChild.className = ev.erro ? "falhou" : "ok";
  t.pre.textContent = `${JSON.stringify(t.args, null, 2)}\n\n→ ${ev.resultado}`;
  try {
    const r = JSON.parse(ev.resultado);
    if (!ev.erro && r.arquivo) {
      const a = el("a", "baixar", `Baixar ${r.arquivo}`);
      a.href = `/api/arquivos/${encodeURIComponent(r.arquivo)}`;
      t.c.append(a);
    }
  } catch {}
}

async function perguntar(pergunta) {
  mensagem("user", pergunta);
  const balao = mensagem("bot"), tools = {};
  enviar.disabled = true;
  try {
    const resp = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sid, texto: pergunta }) });
    const leitor = resp.body.pipeThrough(new TextDecoderStream()).getReader();
    let resto = "";
    for (;;) {
      const { value, done } = await leitor.read();
      if (done) break;
      const linhas = (resto + value).split("\n");
      resto = linhas.pop();
      for (const l of linhas.filter(Boolean)) {
        const ev = JSON.parse(l);
        if (ev.tipo === "texto" || ev.tipo === "erro") balao.append(el("div", "texto", ev.texto));
        else if (ev.tipo === "tool") { tools[ev.id] = cartaoTool(ev); balao.append(tools[ev.id].c); }
        else if (ev.tipo === "resultado") concluir(tools[ev.id], ev);
        msgs.scrollTop = msgs.scrollHeight;
      }
    }
  } catch (e) {
    balao.append(el("div", "texto", `Erro de conexão: ${e}`));
  }
  enviar.disabled = false;
  texto.focus();
}

$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = texto.value.trim();
  if (!t || enviar.disabled) return;
  texto.value = "";
  perguntar(t);
});
texto.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form").requestSubmit(); }
});

$("anexar").addEventListener("click", () => $("arq").click());
$("arq").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f || enviar.disabled) return;
  enviar.disabled = true;
  const fd = new FormData();
  fd.append("arquivo", f);
  const r = await fetch("/api/upload", { method: "POST", body: fd }).catch(() => null);
  enviar.disabled = false;
  if (r?.ok) perguntar(`Enviei o arquivo "${(await r.json()).nome}".`);
  else mensagem("bot", `Não consegui enviar o arquivo: ${r ? (await r.json()).detail : "sem conexão"}`);
});
