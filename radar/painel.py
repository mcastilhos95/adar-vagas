"""Gera o painel HTML (arquivo único) a partir do banco."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import mercado

TEMPLATE = Path(__file__).with_name("painel_template.html")
TEMPLATE_MERCADO = Path(__file__).with_name("mercado_template.html")


def _render(tpl, nome, dados, perfil=None):
    perfil = perfil or {}
    return (tpl.read_text(encoding="utf-8").replace("__NOME__", nome.split()[0])
            .replace("__SUB__", perfil.get("subtitulo", ""))
            .replace("__ID__", perfil.get("id", "x"))
            .replace("__DADOS__", json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")))


def gerar(vagas_db: list[dict], nome: str, destino="site/index.html", perfil=None):
    vagas = []
    for v in vagas_db:
        av = json.loads(v["avaliacao"])
        vagas.append({
            "id": v["id"], "titulo": v["titulo"], "empresa": v["empresa"], "local": v["local"],
            "url": v["url"], "fontes": json.loads(v["fontes"]), "descricao": (v["descricao"] or "")[:3000],
            "primeira_vez": v["primeira_vez"], "av": av,
        })
    dados = {"gerado_em": datetime.now(timezone.utc).isoformat(), "vagas": vagas}
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    Path(destino).write_text(_render(TEMPLATE, nome, dados, perfil), encoding="utf-8")
    if perfil:
        m = mercado.analisar(vagas_db, perfil)
        m["gerado_em"] = dados["gerado_em"]
        Path(destino).with_name("mercado.html").write_text(_render(TEMPLATE_MERCADO, nome, m, perfil), encoding="utf-8")
    return destino


INICIO = """<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Radar de Vagas</title>
<style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#1d2433;--mute:#6b7280;--line:#e6e3dc;--acc:#24527a}
@media (prefers-color-scheme:dark){:root{--bg:#14161a;--card:#1d2026;--ink:#eceef2;--mute:#9aa1ad;--line:#2c3038;--acc:#7fb2e5}}
body{margin:0;font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--ink)}
main{max-width:720px;margin:auto;padding:28px 16px} h1{font-size:24px;margin:0 0 4px} .sub{color:var(--mute);font-size:13px}
a.p{display:block;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0;color:var(--ink);text-decoration:none}
a.p b{font-size:18px} .s{color:var(--mute);font-size:13px;margin:2px 0 10px}
.k{display:flex;gap:16px;font-size:13px;color:var(--mute)} .k span b{color:var(--ink);font-size:17px;margin-right:4px}
.l{display:flex;gap:8px;margin-top:10px} .l span{font-size:13px;color:var(--acc)}
</style></head><body><main><h1>🔎 Radar de Vagas</h1><div class="sub">Atualizado em __QUANDO__</div>__CARDS__</main></body></html>"""


def gerar_inicio(resumos, destino="site/index.html"):
    cards = "".join(
        f'''<a class="p" href="{r["id"]}/index.html"><b>{r["nome"]}</b><div class="s">{r["subtitulo"]}</div>
        <div class="k"><span><b>{r["total"]}</b>vagas</span><span><b>{r["boas"]}</b>boas (60+)</span><span><b>{r["novas"]}</b>novas</span></div>
        <div class="l"><span>Ver vagas →</span><span>O que o mercado pede →</span></div></a>'''
        for r in resumos)
    quando = datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M")
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    Path(destino).write_text(INICIO.replace("__CARDS__", cards).replace("__QUANDO__", quando), encoding="utf-8")
    return destino
