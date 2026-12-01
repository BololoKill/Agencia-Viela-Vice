"""
Crescimento dos canais no painel: quanto cada canal cresceu e o que mais rende, para guiar a Diretoria.

Não é um histórico. A cada leitura, os números novos substituem os antigos: de cada vídeo fica só a contagem de
agora, e de cada canal fica um número por dia da última semana (para mostrar quanto cresceu). O que passa disso é
apagado sozinho.

O YouTube é lido em segundo plano, a cada poucas horas. Abrir o painel só mostra o que já está guardado: nenhum
clique pede nada ao YouTube nem usa IA. A leitura gasta umas 30 unidades por dia das 10.000 da cota do YouTube
(os envios usam 9.600) e para quando a cota do dia acaba, para nunca atrapalhar um envio.
"""
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from googleapiclient.discovery import build

from src.config import AGENDADOS_FILE, CANAIS_VIELA_VICE, COTAS_FILE, CRESCIMENTO_FILE, METADADOS_FILE, MODOS
from src.utils import load_json_safe, log_terminal, save_json_safe
from src.youtube.auth import obter_credenciais

INTERVALO_CANAIS_S = 3 * 3600  # 2 unidades por leitura (uma por canal)
INTERVALO_VIDEOS_S = 6 * 3600  # 4 unidades por leitura (lista e números dos 50 vídeos mais novos de cada canal)
ESPERA_INICIAL_S = 120  # A primeira leitura espera o painel terminar de subir
VERIFICACAO_S = 300
DIAS_DE_CRESCIMENTO = 8  # Hoje e os 7 dias anteriores
DIAS_DOS_VIDEOS = 60  # Vídeo mais velho que isso sai da conta do que rende
IDADE_MINIMA_H = 48  # Vídeo com menos de 2 dias no ar ainda não entra na média (ele ainda está crescendo)
META_INSCRITOS = 1000  # Primeira exigência do YouTube para monetizar
DURACAO_MAXIMA_SHORT_S = 180

_trava = threading.Lock()


def _dia(momento: datetime) -> str:
    return momento.strftime("%Y-%m-%d")


def _chave(nome) -> str:
    """O mesmo criador escrito de jeitos diferentes ("PAULINHO O LOKO" e "Paulinho o Loko") vira uma chave só."""
    sem_acento = unicodedata.normalize("NFD", re.sub(r"\s*\(.*?\)", "", str(nome or "")).lower())
    return " ".join("".join(c for c in sem_acento if unicodedata.category(c) != "Mn").split())


def _carregar() -> dict:
    dados = load_json_safe(CRESCIMENTO_FILE, {})
    dados = dados if isinstance(dados, dict) else {}
    for chave in ("canais", "videos"):
        if not isinstance(dados.get(chave), dict):
            dados[chave] = {}
    return dados


def registrar_canal(canal_id, numeros: dict, agora: datetime = None):
    """Guarda os números de agora do canal e o número do dia, apagando os dias que já saíram da semana."""
    if not isinstance(numeros, dict) or numeros.get("inscritos") is None:
        return
    agora = agora or datetime.now()
    atual = {campo: int(numeros.get(campo) or 0) for campo in ("inscritos", "visualizacoes", "videos")}
    with _trava:
        dados = _carregar()
        canal = dados["canais"].setdefault(str(canal_id), {})
        canal["agora"] = {**atual, "medido_em": agora.strftime("%Y-%m-%d %H:%M")}
        dias = canal.get("dias") if isinstance(canal.get("dias"), dict) else {}
        dias[_dia(agora)] = {"inscritos": atual["inscritos"], "visualizacoes": atual["visualizacoes"]}
        primeiro_dia = _dia(agora - timedelta(days=DIAS_DE_CRESCIMENTO - 1))
        canal["dias"] = {dia: valor for dia, valor in sorted(dias.items()) if dia >= primeiro_dia}
        save_json_safe(CRESCIMENTO_FILE, dados)


def _segundos(duracao_iso: str) -> int:
    """Duração do YouTube ("PT8M31S") em segundos."""
    partes = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(duracao_iso or ""))
    if not partes:
        return 0
    dias, horas, minutos, segundos = (int(p or 0) for p in partes.groups())
    return ((dias * 24 + horas) * 60 + minutos) * 60 + segundos


def _publicado(texto: str):
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None


def registrar_videos(canal_id, itens, agora: datetime = None):
    """
    Guarda a contagem de agora de cada vídeo público do canal, no lugar da anterior.
    Vídeos com mais de 60 dias no ar saem da lista.
    """
    agora = agora or datetime.now()
    limite = datetime.now(timezone.utc) - timedelta(days=DIAS_DOS_VIDEOS)
    with _trava:
        dados = _carregar()
        videos = dados["videos"]
        for item in itens or ():
            if not isinstance(item, dict) or (item.get("status") or {}).get("privacyStatus") != "public":
                continue
            snippet, numeros = item.get("snippet") or {}, item.get("statistics") or {}
            segundos = _segundos((item.get("contentDetails") or {}).get("duration"))
            videos[item["id"]] = {
                "canal": str(canal_id), "titulo": snippet.get("title", ""), "publicado_em": snippet.get("publishedAt", ""),
                "tipo": "short" if 0 < segundos <= DURACAO_MAXIMA_SHORT_S else "longo",
                "views": int(numeros.get("viewCount") or 0), "likes": int(numeros.get("likeCount") or 0),
                "comentarios": int(numeros.get("commentCount") or 0), "medido_em": agora.strftime("%Y-%m-%d %H:%M"),
            }
        dados["videos"] = {vid: v for vid, v in videos.items()
                           if (_publicado(v.get("publicado_em")) or datetime.now(timezone.utc)) >= limite}
        save_json_safe(CRESCIMENTO_FILE, dados)


def _cota_esgotada() -> bool:
    """Com a cota do dia no fim, a leitura espera: o envio de vídeo tem prioridade."""
    dados = load_json_safe(COTAS_FILE, {})
    return isinstance(dados, dict) and bool(dados.get("api_esgotada"))


def ler_canal(canal_id: str, com_videos: bool = False, agora: datetime = None) -> bool:
    """Lê os números do canal (1 unidade) e, se pedido, os dos 50 vídeos mais novos (mais 2 unidades)."""
    creds = obter_credenciais(canal_id)
    if not creds:
        return False
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    itens = youtube.channels().list(part="statistics,contentDetails", mine=True).execute().get("items", [])
    if not itens:
        return False
    numeros = itens[0].get("statistics") or {}
    registrar_canal(canal_id, {"inscritos": numeros.get("subscriberCount"), "visualizacoes": numeros.get("viewCount"),
                               "videos": numeros.get("videoCount")}, agora)
    if com_videos:
        uploads = ((itens[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
        lista = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50).execute() if uploads else {}
        ids = [i["contentDetails"]["videoId"] for i in lista.get("items", []) if i.get("contentDetails", {}).get("videoId")]
        if ids:
            resposta = youtube.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids)).execute()
            registrar_videos(canal_id, resposta.get("items", []), agora)
    return True


def atualizar(com_videos: bool = False) -> dict:
    """Uma leitura de todos os canais. Falha de um canal não impede o outro."""
    resultado = {}
    for canal_id in CANAIS_VIELA_VICE:
        if _cota_esgotada():
            resultado[canal_id] = None
            continue
        try:
            resultado[canal_id] = ler_canal(canal_id, com_videos)
        except Exception as e:
            resultado[canal_id] = None
            log_terminal(f"[CRESCIMENTO] Números do canal {canal_id} indisponíveis agora ({type(e).__name__}).")
    return resultado


def _monitorar():
    time.sleep(ESPERA_INICIAL_S)
    proxima_canais = proxima_videos = 0.0
    while True:
        agora = time.monotonic()
        if agora >= proxima_canais:
            com_videos = agora >= proxima_videos
            atualizar(com_videos=com_videos)
            proxima_canais = agora + INTERVALO_CANAIS_S
            if com_videos:
                proxima_videos = agora + INTERVALO_VIDEOS_S
        time.sleep(VERIFICACAO_S)


def iniciar_monitor_crescimento():
    """Mantém os números dos canais e dos vídeos em dia, em segundo plano."""
    threading.Thread(target=_monitorar, daemon=True, name="monitor-crescimento").start()


def _criadores_dos_videos() -> dict:
    """youtube_id -> criador de cada Short aprovado na Diretoria (o Top da semana junta vários criadores)."""
    agendados = load_json_safe(AGENDADOS_FILE, [])
    metadados = load_json_safe(METADADOS_FILE, {})
    metadados = metadados if isinstance(metadados, dict) else {}
    criadores = {}
    for item in agendados if isinstance(agendados, list) else ():
        if not isinstance(item, dict) or not item.get("youtube_id") or str(item.get("filename", "")).startswith("longo-"):
            continue
        nome = (metadados.get(item.get("filename")) or {}).get("streamer")
        if nome:
            criadores[item["youtube_id"]] = nome
    return criadores


def _media(numeros) -> int:
    numeros = list(numeros)
    return round(sum(numeros) / len(numeros)) if numeros else 0


def _maduros(videos: dict, agora_utc: datetime) -> dict:
    """Só entram na média os vídeos com pelo menos 2 dias no ar."""
    return {vid: v for vid, v in videos.items()
            if (_publicado(v.get("publicado_em")) or agora_utc) <= agora_utc - timedelta(hours=IDADE_MINIMA_H)}


def foco_da_diretoria(agora_utc: datetime = None) -> dict:
    """
    O que mais rende em cada canal, para a Diretoria: a média de visualizações dos Shorts e dos Tops do canal e a
    de cada criador. {canal: {"short": {"media", "videos", "criadores": {chave: {nome, media, videos}}}, "longo": {...}}}
    """
    agora_utc = agora_utc or datetime.now(timezone.utc)
    videos = _maduros(_carregar()["videos"], agora_utc)
    criadores = _criadores_dos_videos()
    foco = {}
    for canal_id in CANAIS_VIELA_VICE:
        do_canal = {vid: v for vid, v in videos.items() if v.get("canal") == canal_id}
        shorts = {vid: v for vid, v in do_canal.items() if v.get("tipo") == "short"}
        longos = [v for v in do_canal.values() if v.get("tipo") == "longo"]
        por_criador = {}
        for vid, v in shorts.items():
            nome = criadores.get(vid)
            if nome:
                por_criador.setdefault(_chave(nome), {"nome": nome, "views": []})["views"].append(v["views"])
        foco[canal_id] = {
            "short": {"media": _media(v["views"] for v in shorts.values()), "videos": len(shorts),
                      "criadores": {chave: {"nome": c["nome"], "media": _media(c["views"]), "videos": len(c["views"])}
                                    for chave, c in por_criador.items()}},
            "longo": {"media": _media(v["views"] for v in longos), "videos": len(longos)},
        }
    return foco


def _diferenca(atual: dict, antes: dict):
    if not atual or not antes:
        return None
    return {campo: atual[campo] - antes.get(campo, 0) for campo in ("inscritos", "visualizacoes")}


def resumo(agora: datetime = None) -> dict:
    """Tudo o que a tela de Crescimento mostra, montado só com os números guardados."""
    agora = agora or datetime.now()
    agora_utc = datetime.now(timezone.utc)
    dados = _carregar()
    foco = foco_da_diretoria(agora_utc)
    semana_utc = agora_utc - timedelta(days=7)
    canais = []
    for canal_id, info in CANAIS_VIELA_VICE.items():
        registro = dados["canais"].get(canal_id) or {}
        atual = registro.get("agora")
        dias = registro.get("dias") if isinstance(registro.get("dias"), dict) else {}
        anteriores = sorted(dia for dia in dias if dia < _dia(agora))
        ontem = dias.get(_dia(agora - timedelta(days=1)))
        inicio = anteriores[0] if anteriores else None
        recentes = [{"id": vid, **v} for vid, v in dados["videos"].items()
                    if v.get("canal") == canal_id and (_publicado(v.get("publicado_em")) or agora_utc) >= semana_utc]
        criadores = sorted(foco[canal_id]["short"]["criadores"].values(), key=lambda c: c["media"], reverse=True)
        canais.append({
            "id": canal_id,
            "nome": info["nome"],
            "arroba": MODOS.get(info.get("modo", "historia"), MODOS["historia"])["arroba"],
            "agora": atual,
            "desde_ontem": _diferenca(atual, ontem),
            "na_semana": ({**_diferenca(atual, dias[inicio]), "desde": "/".join(reversed(inicio.split("-")[1:]))}
                          if inicio and atual else None),
            "meta_inscritos": META_INSCRITOS,
            "melhores_da_semana": sorted(recentes, key=lambda v: v["views"], reverse=True)[:3],
            "criadores": criadores[:5],
            "media_short": foco[canal_id]["short"],
            "media_longo": foco[canal_id]["longo"],
        })
    medidos = [c["agora"]["medido_em"] for c in canais if c["agora"]]
    return {"canais": canais, "medido_em": max(medidos)[-5:] if medidos else None}
