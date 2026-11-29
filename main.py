"""Radar de Vagas: coleta, dá nota, guarda, avisa e gera o painel.

Uso:
  python main.py                 # rodada completa
  python main.py --sem-alerta    # coleta e painel, sem mandar mensagem
  python main.py --demo          # usa vagas de exemplo (sem internet), para testar
  python main.py --perfil deisi  # só uma pessoa
"""
import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from radar import notificar, painel
from radar.coletores import gupy, linkedin, vagas_com
from radar.coletores.base import Vaga
from radar.db import Banco
from radar.score import avaliar

RAIZ = Path(__file__).parent


def coletar_tudo(perfil, banco, rapido=False):
    termos = perfil["buscas"]["principais"] + ([] if rapido else perfil["buscas"]["secundarias"])
    fontes = {
        "Gupy": lambda t: gupy.coletar(t),
        "LinkedIn": lambda t: linkedin.coletar(t, paginas=1 if rapido else 2),
        "Vagas.com": lambda t: vagas_com.coletar(t),
    }
    for nome, fn in fontes.items():
        for termo in termos:
            try:
                achadas = fn(termo)
                banco.log(nome, termo, len(achadas))
                print(f"  {nome:10} {termo:35} {len(achadas):3} vagas")
                yield from achadas
            except Exception as e:  # um site fora do ar não derruba os outros
                banco.log(nome, termo, 0, str(e)[:200])
                print(f"  {nome:10} {termo:35} ERRO: {e}", file=sys.stderr)


def vagas_demo():
    for d in json.loads((RAIZ / "exemplo" / "vagas_exemplo.json").read_text(encoding="utf-8")):
        yield Vaga(**d)


def carregar_perfis(so=None):
    perfis = []
    for arq in sorted((RAIZ / "config" / "perfis").glob("*.yaml")):
        p = yaml.safe_load(arq.read_text(encoding="utf-8"))
        p.setdefault("id", arq.stem)
        if not so or p["id"] in so:
            perfis.append(p)
    return perfis


def rodar_perfil(perfil, a):
    pid = perfil["id"]
    print(f"\n===== {perfil['nome']} =====")
    banco = Banco(str(RAIZ / "dados" / f"{pid}.db") if not a.db else a.db)
    fonte = vagas_demo() if a.demo else coletar_tudo(perfil, banco, a.rapido)

    novas, total, ignoradas = [], 0, 0
    for vaga in fonte:
        aval = avaliar(vaga.to_dict(), perfil)
        if aval is None:
            ignoradas += 1
            continue
        total += 1
        if banco.salvar(vaga.to_dict(), aval):
            novas.append((vaga.to_dict(), aval))
    banco.reavaliar(perfil, avaliar)
    banco.commit()
    print(f"{total} vagas avaliadas, {len(novas)} novas, {ignoradas} ignoradas pelo título")

    destino = painel.gerar(banco.todas(), perfil["nome"], str(Path(a.saida) / pid / "index.html"), perfil)
    print(f"Painel: {destino}")

    resumo = {"id": pid, "nome": perfil["nome"], "subtitulo": perfil.get("subtitulo", ""),
              "total": len(banco.todas()), "novas": len(novas),
              "boas": sum(1 for v in banco.todas() if v["nota"] >= 60)}

    if a.sem_alerta:
        return resumo
    pend = banco.pendentes_alerta(perfil["nota_minima_alerta"])
    if not pend:
        return resumo
    itens = [(v, json.loads(v["avaliacao"])) for v in pend]
    link = os.getenv("LINK_PAINEL", "")
    msg = notificar.montar_mensagem(itens, f"{link.rstrip('/')}/{pid}/" if link else "",
                                    perfil["nome"].split()[0])
    enviado = False
    for canal in (lambda m: notificar.telegram(m, perfil.get("telegram_chat_env")), notificar.email):
        try:
            enviado |= canal(msg)
        except Exception as e:
            print(f"Falha no alerta: {e}", file=sys.stderr)
    if enviado:
        banco.marcar_notificadas([v["id"] for v in pend])
        banco.commit()
        print(f"Alerta enviado com {len(pend)} vaga(s)")
    else:
        print("Nenhum canal de alerta configurado (veja README)")
    return resumo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", nargs="*", help="ids dos perfis (padrão: todos em config/perfis)")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--sem-alerta", action="store_true")
    ap.add_argument("--rapido", action="store_true", help="só termos principais")
    ap.add_argument("--db", default=None, help="força um banco (só para testes com 1 perfil)")
    ap.add_argument("--saida", default=str(RAIZ / "site"))
    a = ap.parse_args()

    resumos = [rodar_perfil(p, a) for p in carregar_perfis(a.perfil)]
    painel.gerar_inicio(resumos, str(Path(a.saida) / "index.html"))


if __name__ == "__main__":
    main()
