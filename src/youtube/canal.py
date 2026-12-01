"""
Números reais dos canais no YouTube para o painel: inscritos, visualizações e vídeos publicados.
A consulta é só de leitura, custa 1 unidade da cota da API e roda em segundo plano no máximo uma vez por hora
para cada canal: o painel nunca espera o YouTube responder.
"""
import threading
import time
from datetime import datetime

from googleapiclient.discovery import build

from src.config import CANAIS_VIELA_VICE
from src.utils import log_terminal
from src.youtube import crescimento
from src.youtube.auth import obter_credenciais

INTERVALO_S = 3600

_cache = {}
_trava = threading.Lock()


def _registro(canal_id: str) -> dict:
    return _cache.setdefault(str(canal_id), {"dados": {}, "consultado_em": None, "consultando": False})


def _consultar(canal_id: str = "1") -> dict:
    creds = obter_credenciais(canal_id)
    if not creds:
        return {}
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    itens = youtube.channels().list(part="statistics,snippet", mine=True).execute().get("items", [])
    if not itens:
        return {}
    numeros = itens[0].get("statistics", {})
    return {
        "nome": itens[0].get("snippet", {}).get("title", ""),
        "inscritos": int(numeros.get("subscriberCount", 0)),
        "visualizacoes": int(numeros.get("viewCount", 0)),
        "videos": int(numeros.get("videoCount", 0)),
        "atualizado_em": datetime.now().strftime("%H:%M"),
    }


def _atualizar(canal_id: str = "1"):
    try:
        dados = _consultar(canal_id)
    except Exception as e:
        log_terminal(f"[CANAL] Números do canal {canal_id} indisponíveis agora ({type(e).__name__}); nova consulta em 1 hora.")
        dados = None
    with _trava:
        registro = _registro(canal_id)
        if dados is not None:
            registro["dados"] = dados
        registro["consultado_em"] = time.monotonic()
        registro["consultando"] = False
    if dados:
        # A mesma leitura serve para o crescimento do canal: nenhuma consulta a mais ao YouTube
        crescimento.registrar_canal(canal_id, dados)


def estatisticas_do_canal(canal_id: str = "1") -> dict:
    """Devolve na hora os últimos números conhecidos do canal; se tiverem mais de 1 hora, atualiza em segundo plano."""
    canal_id = str(canal_id)
    with _trava:
        registro = _registro(canal_id)
        vencido = registro["consultado_em"] is None or time.monotonic() - registro["consultado_em"] >= INTERVALO_S
        if vencido and not registro["consultando"]:
            registro["consultando"] = True
            threading.Thread(target=_atualizar, args=(canal_id,), daemon=True, name=f"numeros-do-canal-{canal_id}").start()
        return dict(registro["dados"])


def estatisticas_dos_canais() -> dict:
    """Números de todos os canais ativos: {canal: números}."""
    return {canal_id: estatisticas_do_canal(canal_id) for canal_id in CANAIS_VIELA_VICE}
