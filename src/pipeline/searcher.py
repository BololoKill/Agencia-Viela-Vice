"""
Módulo de Busca de Conteúdo.
O canal dark não grava mais lives: a matéria-prima são os vídeos de GTA 6 em português mais vistos
da semana no YouTube, no máximo um por criador. Com a semana toda aproveitada, entram os mais vistos do mês.
"""
import random
import re
import time
from datetime import datetime
from urllib.parse import quote_plus
import yt_dlp
from src.config import (CANDIDATOS_FILE, DESCOBERTOS_PATH, HISTORICO_FILE, MODOS, PAUSA_YOUTUBE_FILE, STREAMERS_BR,
                        STREAMERS_PRIORITARIOS)
from src.pipeline.estado import classificar_erro, em_quarentena
from src.utils import load_json_safe, log_terminal, save_json_safe

CATEGORIAS_BLOQUEIO = ("rate_limit", "bloqueio_youtube")
# Resultados ordenados por visualizações, só vídeos: publicados nesta semana e, na reserva, neste mês
FILTRO_MAIS_VISTOS_SEMANA = "CAMSBAgDEAE%253D"
FILTRO_MAIS_VISTOS_MES = "CAMSBAgEEAE%253D"
DURACAO_MINIMA_S = 480  # Em vídeos curtos, o Short e o trecho do Top seriam boa parte do vídeo de outro criador
VISUALIZACOES_MINIMAS = 100_000  # Abaixo disso não é viral: a busca do mês chegou a trazer um vídeo com 797
RESULTADOS_POR_BUSCA = 40  # Era 20: os 20 primeiros de cada busca já tinham sido usados e ela voltava vazia (01/12)
STREAMERS_POR_CICLO = 6  # Era 4: a busca achava poucos virais novos por ciclo. Mais que isso arrisca o bloqueio anti-robô
PAUSA_YOUTUBE_S = 7200
# A busca pede os resultados em islandês, um idioma para o qual o YouTube não traduz títulos: cada vídeo chega com o
# título original. Regressão de 01/12: pedidos em inglês (o padrão), 28 de 40 vídeos brasileiros chegavam com o título
# traduzido ("MY ENEMY TURNED INTO THIS in GTA RP") e caíam no filtro de português; pedidos em português, os gringos
# é que chegavam traduzidos ("EU SURTEI com a minha NAMORADA"). Visualizações, duração e canal vêm iguais.
IDIOMA_DOS_TITULOS = "is"
# Busca que não completou o pedido só volta ao YouTube depois deste tempo; os achados que sobram ficam guardados para
# os próximos ciclos. Regressão de 01/12: o canal RP buscava a cada 2 min o dia todo (302 buscas, 299 vazias), o que
# atrasa a produção e chama o bloqueio anti-robô.
ESPERA_ENTRE_BUSCAS_S = 45 * 60
VALIDADE_DOS_ACHADOS_S = 6 * 3600  # Depois disso a lista é refeita: aparecem virais novos e os números mudam
CANAL_PROPRIO = "viela vice"
AINDA_NO_AR = ("is_live", "is_upcoming", "post_live")

_fontes = {"youtube_pausado_ate": 0.0}

CONSULTAS_VIRAIS = MODOS["historia"]["consultas"]

_REGEX_GTA6 = re.compile(r"\bgta\s*-?\s*(?:6|vi)\b|\bgrand theft auto\s*(?:6|vi)\b", re.I)
_REGEX_GTA5 = re.compile(r"\bgta\s*-?\s*(?:5|v)\b", re.I)
# Roleplay: o vídeo é do canal RP, não do canal de GTA 6
_REGEX_RP = re.compile(r"\brp\b|gtarp|role\s*-?\s*play", re.I)
_REGEX_FORA_DO_TEMA = re.compile(
    r"contagem|countdown|enhanced|\bmods?\b|\bfake\b|conceito|concept|pr[eé][\s-]*gta|antes d[oe] gta"
    r"|free\s*fire|fortnite|minecraft|roblox|valorant|counter[\s-]*strike|\bcs2\b|league of legends|\blol\b"
    # Reportagem de TV não é gameplay e a emissora derruba vídeo com trecho dela (apareceu o Fantástico de 22/11)
    r"|fant[aá]stico|reportagem|jornal nacional|\bglobo\b|record\s*tv|\bsbt\b|\bband\b"
    # Conversa sobre o próximo jogo não é gameplay. Regressão: o BTB SPORTS falando que o GTA 7 só sai daqui
    # a 15 anos virou Short do canal de GTA 6 e foi rejeitado na Diretoria (25/11)
    r"|\bgta\s*-?\s*(?:7|vii)\b|grand theft auto\s*(?:7|vii)\b|\bpodcast\b",
    re.I
)
# Idioma do título, pelas palavras dele: o título original diz o idioma do vídeo (o áudio ainda é conferido depois do
# download). Na busca de 24/11 os gringos (IShowSpeed, CarryMinati, Windah) não tinham sinal de português nenhum.
# Regressão de 01/12: a lista antiga só aceitava acento ou umas 30 palavras e recusava títulos brasileiros legítimos,
# como "FIZ UM ATAQUE na FAVELA no GTA RP" e "VOU TER 2 DOURADAS no GTA RP".
_IDIOMA_DECLARADO = re.compile(r"\b(?:portugu[eê]s|portuguese|pt-?br|ptbr|br|brasil|brazil|brasileir[oa]s?)\b", re.I)
# Palavras que só o português usa (contam 1 cada) e as que ele divide com o espanhol, o francês ou o inglês (meio ponto)
_PALAVRAS_DO_PORTUGUES = re.compile(
    r"\b(?:ao vivo|bem vindo|jogando|jogo|jogos|joguei|zerando|zerei|novidades|primeira|primeiro|agora|voc[eê]s?|vazou"
    r"|parte|dia|in[ií]cio|melhor|pior|olha|olhem|muit[oa]s?|ess[ea]s?|isso|isto|n[aã]o|meus?|minhas?|pel[oa]s?|pra"
    r"|um|uma|uns|umas|ao|aos|el[ea]s?|vou|vai|vamos|fiz|foi|virou|virei|ganhei|roubei|roubando|peguei|entrei|comprei"
    r"|fiquei|ficou|deu|tive|teve|tenho|tem|sem|quem|quando|ent[aã]o|tamb[eé]m|sempre|tudo|at[eé]|depois|cidade"
    r"|dinheiro|pol[ií]cia|policial|fuga|fugi|fugindo|favela|pres[oa]|pris[aã]o|assalto|assaltei|treta|resenha|mano"
    r"|galera|fam[ií]lia|amigos?|ladr[aã]o|bandido|corrida|fazendo|tentando|encontrei|achei|descobri|matei|morri|perdi"
    r"|moleque|parceiro)\b", re.I)
_PALAVRAS_DIVIDIDAS = re.compile(
    r"\b(?:no|na|do|da|nos|nas|com|que|mais|para|pro|vida|mundo|vez|nov[oa]|cara|aqui|porque|nunca|tod[oa]|nada"
    r"|carro|segundo|fui)\b", re.I)
_LETRAS_DO_PORTUGUES = re.compile(r"[ãõç]", re.I)  # Não existem em inglês nem em espanhol
_ACENTOS = re.compile(r"[áéíóúâêô]", re.I)
_PALAVRAS_DO_INGLES = re.compile(
    r"\b(?:the|my|in|into|with|and|of|is|was|got|get|gets|this|that|became|become|turned|how|why|what|you|your|we"
    r"|they|he|she|it|on|at|from|by|every|stole|robbed|trolling|trolled|tried|found|after|out|part|beginning|review"
    r"|hours|playing|plays|right|now|mission|i'm|im)\b"
    r"|\bi\s+(?:am|was|became|turned|got|made|stole|robbed|tried|found|spent|bought|went|played|did|have|had|can"
    r"|will|survived|joined|infiltrated|opened|trolled|caught|beat|built|took|gave)\b", re.I)
_PALAVRAS_DO_FRANCES = re.compile(r"\b(?:je|dans|sur|les|des|une|avec|pour|est|pas|mon|mes|qui|nous|vous|sont|très|ça"
                                  r"|j'ai|c'est)\b", re.I)

# Título em espanhol passava pelo sinal de português por causa dos acentos. Regressão: o Twinqtv ("Compré un Tesla
# Roadster para TROLLEAR a la Policía en GTA 5 RP") foi baixado duas vezes até o áudio ser recusado (25/11).
# Só palavras que não existem em título brasileiro; duas delas bastam para deixar o vídeo de fora.
# O DjMaRiiO ("GTA 6 | DÍA 1 MODO HISTORIA (31% JUEGO COMPLETO) PRIMER DIRECTO OFICIAL") passou pela primeira lista.
_PALAVRAS_DO_ESPANHOL = re.compile(
    r"\b(?:un|una|el|los|las|en|del|al|con|sin|muy|pero|hoy|ayer|ahora|nuevo|nueva|y|compr[eé]|trollear"
    r"|juego|juegos|jugando|jugar|primer|primera|directo|día|mejor|español|aquí|cuando|donde|hasta|ciudad|dinero"
    r"|coche|misión|misiones|muerte|llega|llegó|hice|tengo|hacer"
    # Regressão de 25/11: "JUGUÉ GTA 6 POR PRIMERA VEZ" (Fede Vigevani) passou e gastou 24 min de download
    r"|jugu[eé]|jugador|jugadores|probando|gratis|también|así|policía|pelea|volví|encontré|increíble)\b", re.I)


def _parece_espanhol(titulo: str) -> bool:
    return len({p.lower() for p in _PALAVRAS_DO_ESPANHOL.findall(str(titulo))}) >= 2


def _distintas(regex, texto: str) -> int:
    return len({" ".join(p.lower().split()) for p in regex.findall(texto)})


def _parece_portugues(titulo: str) -> bool:
    """
    O título é de vídeo em português: declara o idioma, ou tem mais sinal de português que de inglês, e não é espanhol
    nem francês. Títulos reais de 01/12: "FIZ UM ATAQUE na FAVELA no GTA RP" entra; "I Turned JASON Into a YN in
    GTA 6" e "CARRYMINATI PLAYS GTA VI | NO PROMOTIONS" ficam de fora.
    """
    texto = str(titulo)
    if _parece_espanhol(texto) or _distintas(_PALAVRAS_DO_FRANCES, texto) >= 2:
        return False
    if _IDIOMA_DECLARADO.search(texto):
        return True
    portugues = (_distintas(_PALAVRAS_DO_PORTUGUES, texto) + 0.5 * _distintas(_PALAVRAS_DIVIDIDAS, texto)
                 + (1 if _LETRAS_DO_PORTUGUES.search(texto) else 0) + (0.5 if _ACENTOS.search(texto) else 0))
    return portugues >= 1 and portugues > _distintas(_PALAVRAS_DO_INGLES, texto)


def carregar_historico():
    """Carrega IDs de vídeos já aproveitados para evitar duplicidade."""
    if not HISTORICO_FILE.exists():
        return set()
    try:
        with open(HISTORICO_FILE, "r", encoding="utf-8") as f:
            return set(line.strip() for line in f if line.strip())
    except Exception:
        return set()


def registrar_historico(identificador: str):
    """Salva ID do vídeo no arquivo histórico."""
    try:
        with open(HISTORICO_FILE, "a", encoding="utf-8") as f:
            f.write(f"{identificador}\n")
    except Exception:
        pass


def pausar_youtube(segundos: int = PAUSA_YOUTUBE_S):
    """
    Respeita um bloqueio do YouTube: a busca descansa e só volta quando a pausa acabar.
    A pausa fica guardada em arquivo: um reinício do painel no meio dela não volta a chamar o YouTube antes da hora.
    """
    _fontes["youtube_pausado_ate"] = time.monotonic() + segundos
    save_json_safe(PAUSA_YOUTUBE_FILE, {"ate": time.time() + segundos})


def youtube_pausado_ate():
    """Hora (HH:MM) em que a pausa do YouTube acaba, ou None quando ele não está em pausa."""
    restante = _fontes["youtube_pausado_ate"] - time.monotonic()
    return datetime.fromtimestamp(time.time() + restante).strftime("%H:%M") if restante > 0 else None


def carregar_pausa():
    """Ao iniciar, retoma a pausa do YouTube que ainda não acabou."""
    dados = load_json_safe(PAUSA_YOUTUBE_FILE, {})
    try:
        restante = float(dados.get("ate", 0)) - time.time() if isinstance(dados, dict) else 0.0
    except (TypeError, ValueError):
        restante = 0.0
    if restante > 0:
        fim = time.monotonic() + min(restante, PAUSA_YOUTUBE_S)
        _fontes["youtube_pausado_ate"] = max(_fontes["youtube_pausado_ate"], fim)


def titulo_e_gta6(titulo: str) -> bool:
    """Reconhece as grafias de GTA 6 e descarta títulos sobre GTA 5."""
    texto = str(titulo)
    return bool(_REGEX_GTA6.search(texto)) and not _REGEX_GTA5.search(texto)


def _no_tema(titulo: str, modo: str = "historia") -> bool:
    texto = str(titulo)
    if _REGEX_FORA_DO_TEMA.search(texto):
        return False
    if modo == "rp":
        # O GTA RP roda no GTA V: no canal RP o "GTA 5" do título é normal
        return bool(_REGEX_RP.search(texto))
    return titulo_e_gta6(texto) and not _REGEX_RP.search(texto)


def _titulo_aproveitavel(titulo: str, modo: str = "historia") -> bool:
    """Título do formato do canal, em português. O áudio ainda é conferido depois do download."""
    texto = str(titulo)
    return _no_tema(texto, modo) and _parece_portugues(texto)


def _url_busca(consulta: str, filtro: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(consulta)}&sp={filtro}"


def _url_video(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _listar(url: str) -> list:
    """Consulta uma página de resultados sem baixar os vídeos."""
    opcoes = {
        "extract_flat": True, "skip_download": True, "quiet": True,
        "no_warnings": True, "playlistend": RESULTADOS_POR_BUSCA,
        "extractor_args": {"youtube": {"lang": [IDIOMA_DOS_TITULOS]}},
    }
    with yt_dlp.YoutubeDL(opcoes) as ydl:
        resultado = ydl.extract_info(url, download=False)
    return [e for e in (resultado or {}).get("entries", []) if e]


def _detalhar(url: str) -> dict:
    """Confirma duração e canal de um vídeo candidato."""
    with yt_dlp.YoutubeDL({"skip_download": True, "quiet": True, "no_warnings": True}) as ydl:
        return ydl.extract_info(url, download=False) or {}


def _disponivel(entry: dict, historico: set) -> bool:
    vid_id = entry.get("id")
    return bool(vid_id) and vid_id not in historico and _url_video(vid_id) not in historico and not em_quarentena(vid_id)


def _nome_do_canal(*fontes) -> str:
    """Nome do criador para a narração e o crédito, na primeira fonte que o trouxer."""
    for fonte in fontes:
        for campo in ("channel", "uploader", "creator"):
            if (fonte or {}).get(campo):
                return str(fonte[campo]).strip()
    return ""


class _Consultas:
    """Executa buscas tolerando falhas isoladas e interrompendo em bloqueios do YouTube."""

    def __init__(self):
        self.ok = 0
        self.ultimo_erro = None

    def listar(self, url: str, rotulo: str) -> list:
        try:
            entradas = _listar(url)
        except Exception as e:
            info = classificar_erro(e)
            log_terminal(f"[BUSCA] Falha ao consultar {rotulo}: {info['mensagem']}")
            if info["categoria"] in CATEGORIAS_BLOQUEIO:
                raise
            self.ultimo_erro = e
            return []
        self.ok += 1
        return entradas


def _candidato(entry: dict, historico: set, modo: str = "historia") -> bool:
    """Vídeo do formato do canal em português, já publicado, ainda não aproveitado e de outro canal."""
    if entry.get("live_status") in AINDA_NO_AR or not _titulo_aproveitavel(entry.get("title", ""), modo):
        return False
    if not _disponivel(entry, historico) or CANAL_PROPRIO in _nome_do_canal(entry).lower():
        return False
    if (entry.get("view_count") or 0) < VISUALIZACOES_MINIMAS:
        return False
    duracao = entry.get("duration")
    return duracao is None or duracao >= DURACAO_MINIMA_S


def _validar(entry: dict):
    """Completa duração e canal quando a busca não os traz. Devolve None para live, Short ou vídeo inacessível."""
    detalhe = {}
    if not entry.get("duration") or not _nome_do_canal(entry):
        try:
            detalhe = _detalhar(_url_video(entry["id"]))
        except Exception as e:
            if classificar_erro(e)["categoria"] in CATEGORIAS_BLOQUEIO:
                raise
            return None
        if detalhe.get("live_status") in AINDA_NO_AR:
            return None
    duracao = entry.get("duration") or detalhe.get("duration") or 0
    if duracao < DURACAO_MINIMA_S:
        return None
    return {
        "id": entry["id"],
        "url": _url_video(entry["id"]),
        "title": entry.get("title", ""),
        "streamer": _nome_do_canal(entry, detalhe) or "GTA 6",
        "duration": duracao,
        "visualizacoes": entry.get("view_count") or detalhe.get("view_count") or 0,
        "origem": "viral",
        "ao_vivo": False,
    }


_CAMPOS_GUARDADOS = ("id", "title", "channel", "uploader", "creator", "view_count", "duration", "live_status")


def _achados(modo: str) -> dict:
    """Os vídeos achados na última busca do canal, na ordem de escolha, e a hora dessa busca (0 se nunca houve)."""
    dados = load_json_safe(CANDIDATOS_FILE, {})
    do_modo = dados.get(modo) if isinstance(dados, dict) and isinstance(dados.get(modo), dict) else {}
    try:
        buscado_em = float(do_modo.get("buscado_em") or 0.0)
    except (TypeError, ValueError):
        buscado_em = 0.0
    itens = do_modo.get("itens") if isinstance(do_modo.get("itens"), list) else []
    return {"buscado_em": buscado_em, "itens": [e for e in itens if isinstance(e, dict) and e.get("id")]}


def _guardar_achados(modo: str, buscado_em: float, itens: list):
    dados = load_json_safe(CANDIDATOS_FILE, {})
    dados = dados if isinstance(dados, dict) else {}
    dados[modo] = {"buscado_em": buscado_em,
                   "itens": [{campo: e[campo] for campo in _CAMPOS_GUARDADOS if e.get(campo) is not None} for e in itens]}
    save_json_safe(CANDIDATOS_FILE, dados)


def proxima_busca(modo: str = "historia"):
    """Hora (HH:MM) em que o canal volta a poder buscar no YouTube, ou None quando ele já pode."""
    volta = _achados(modo)["buscado_em"] + ESPERA_ENTRE_BUSCAS_S
    return datetime.fromtimestamp(volta).strftime("%H:%M") if volta > time.time() else None


def _escolher(itens: list, quantidade: int, historico: set, modo: str, escolhidos: list, canais: set) -> list:
    """
    Escolhe na ordem, até completar a quantidade, no máximo um vídeo por criador. Devolve os itens que continuam
    valendo para os próximos ciclos: os já aproveitados, os fora do formato e os que não abrem saem da lista.
    """
    continuam = []
    for entry in itens:
        if len(escolhidos) >= quantidade:
            continuam.append(entry)
            continue
        if not _candidato(entry, historico, modo):
            continue
        if entry["id"] in {v["id"] for v in escolhidos}:
            continue
        video = _validar(entry)
        if not video:
            continue
        continuam.append(entry)
        if video["streamer"].lower() in canais:
            continue
        escolhidos.append(video)
        canais.add(video["streamer"].lower())
    return continuam


def _buscar_no_youtube(modo: str, historico: set, quantidade: int, escolhidos: list, canais: set) -> list:
    """Busca nova: os mais vistos da semana e, se eles não bastarem, os do mês. Devolve tudo o que serve, em ordem."""
    descobertos = load_json_safe(DESCOBERTOS_PATH, [])
    # Os prioritários entram em todo ciclo; os outros criadores são sorteados nas vagas que sobram
    outros = [nome for nome in sorted(set(STREAMERS_BR + (descobertos if isinstance(descobertos, list) else [])))
              if nome not in STREAMERS_PRIORITARIOS]
    random.shuffle(outros)
    streamers = STREAMERS_PRIORITARIOS + outros[:max(0, STREAMERS_POR_CICLO - len(STREAMERS_PRIORITARIOS))]
    perfil = MODOS.get(modo, MODOS["historia"])
    buscas = perfil["consultas"] + [perfil["busca_do_criador"].format(nome=nome) for nome in streamers]

    consultas = _Consultas()
    achados, vistos = [], set()
    for filtro in (FILTRO_MAIS_VISTOS_SEMANA, FILTRO_MAIS_VISTOS_MES):
        candidatos = {}
        for consulta in buscas:
            for entry in consultas.listar(_url_busca(consulta, filtro), consulta):
                video_id = entry.get("id")
                if video_id and video_id not in candidatos and video_id not in vistos and _candidato(entry, historico, modo):
                    candidatos[video_id] = entry
        vistos.update(candidatos)
        mais_vistos = sorted(candidatos.values(), key=lambda e: e.get("view_count") or 0, reverse=True)
        achados += _escolher(mais_vistos, quantidade, historico, modo, escolhidos, canais)
        if len(escolhidos) >= quantidade:
            break
    if not escolhidos and consultas.ultimo_erro is not None and consultas.ok == 0:
        raise consultas.ultimo_erro
    return achados


def buscar_videos_virais(quantidade: int, ignorar=(), modo: str = "historia") -> list:
    """
    Os vídeos do formato do canal ("historia" é GTA 6, "rp" é GTA RP) em português mais vistos da semana, do mais visto para o menos visto,
    no máximo um por criador. Se a semana não completar a quantidade, entram os mais vistos do mês.
    Primeiro valem os achados da última busca ainda não usados; o YouTube só é consultado de novo quando eles não
    bastam e já passou a espera entre buscas. Com o YouTube em pausa por bloqueio anti-robô, nada é buscado.
    "ignorar" recebe os vídeos que já foram tentados neste ciclo.
    """
    if time.monotonic() < _fontes["youtube_pausado_ate"]:
        return []
    historico = carregar_historico() | set(ignorar)
    agora = time.time()
    guardados = _achados(modo)
    if agora - guardados["buscado_em"] >= VALIDADE_DOS_ACHADOS_S:
        guardados = {"buscado_em": 0.0, "itens": []}
    escolhidos, canais = [], set()
    itens = _escolher(guardados["itens"], quantidade, historico, modo, escolhidos, canais)
    buscado_em = guardados["buscado_em"]
    if len(escolhidos) < quantidade and agora - buscado_em >= ESPERA_ENTRE_BUSCAS_S:
        novos = _buscar_no_youtube(modo, historico, quantidade, escolhidos, canais)
        ids_novos = {e["id"] for e in novos}
        itens = novos + [e for e in itens if e["id"] not in ids_novos]
        buscado_em = agora
    _guardar_achados(modo, buscado_em, itens)
    return escolhidos


# Um reinício no meio de uma pausa por bloqueio anti-robô continua respeitando a pausa
carregar_pausa()
