"""Gupy: API pública do portal de vagas (portal.gupy.io)."""
import re
import time
from html import unescape

from .base import Vaga, get

# A Gupy troca o endereço de tempos em tempos. Tenta o mais novo primeiro.
APIS = [
    "https://portal.gupy.io/api/job-search/jobs",
    "https://employability-portal.gupy.io/api/v1/jobs",
    "https://portal.api.gupy.io/api/v1/jobs",
]
_api_ok = None


def _limpar_html(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html or ""))).strip()


def _get_json(params):
    global _api_ok
    erros = []
    for api in ([_api_ok] if _api_ok else []) + [a for a in APIS if a != _api_ok]:
        try:
            js = get(api, params=params, tentativas=2).json()
            _api_ok = api
            return js
        except Exception as e:
            erros.append(f"{api}: {e}")
    raise RuntimeError(" | ".join(erros)[:400])


def _buscar(termo, offset, estado):
    params = {"jobName": termo, "offset": offset, "limit": 50}
    if estado:
        params["state"] = estado
    try:
        return _get_json(params)
    except Exception:
        if not estado:
            raise
        params.pop("state")          # se o filtro de estado não for aceito, busca sem ele
        return _get_json(params)


def coletar(termo: str, paginas: int = 3, estado: str = "Rio Grande do Sul") -> list[Vaga]:
    vagas = []
    for p in range(paginas):
        js = _buscar(termo, p * 50, estado)
        dados = js.get("data") or js.get("results") or []
        for j in dados:
            cidade = j.get("city") or ""
            uf = j.get("state") or ""
            remoto = bool(j.get("isRemoteWork")) or (j.get("workplaceType") == "remote")
            vagas.append(Vaga(
                fonte="Gupy",
                titulo=(j.get("name") or "").strip(),
                empresa=(j.get("careerPageName") or "").strip(),
                local=", ".join(x for x in [cidade, uf] if x) or ("Remoto" if remoto else ""),
                url=j.get("jobUrl") or j.get("careerPageUrl") or "",
                publicada_em=j.get("publishedDate") or "",
                descricao=_limpar_html(j.get("description", "")),
                remoto=remoto,
                tipo=j.get("type", "") or "",
                termo_busca=termo,
                extra={"prazo": j.get("applicationDeadline"), "modelo": j.get("workplaceType")},
            ))
        if len(dados) < 50:
            break
        time.sleep(1)
    return vagas
