"""
Módulo Worker de Produção Autônoma.
Ciclo do canal dark: busca os vídeos de GTA 6 mais virais da semana -> baixa só o trecho analisado de cada um ->
confere idioma e jogo -> transcreve -> um Short com o melhor momento de cada vídeo e um vídeo longo
"Top da semana" com um trecho de cada um -> auditoria técnica. Nenhum vídeo sai sem narração própria.
"""
import errno
import json
import re
from functools import partial
from pathlib import Path
import shutil
import threading
import time
from collections import namedtuple
from datetime import datetime, timedelta
from src.config import (
    AGENDADOS_FILE, CANAIS_VIELA_VICE, DESCARTADOS_FILE, EXPORT_DIR, METADADOS_FILE, MODOS, RESERVA_DIR, RESERVA_FILE,
    TRECHOS_SEM_FALA_FILE, VIDEO_BRUTO_DIR, VIDEO_SPECS, modo_do_canal
)
from src.utils import load_json_safe, log_terminal, save_json_safe
from src.pipeline import estado
from src.pipeline.edicao import (
    DURACAO_MINIMA_CORTE_S, destaque_do_trecho, filtrar_fala_em_portugues, gerar_gancho, melhor_trecho, montar_publicacao,
    montar_publicacao_compilacao, nome_falado, selecionar_melhores_cortes
)
from src.pipeline.ffmpeg_runner import detectar_intervalos_comerciais, detectar_telas_pretas
from src.pipeline.searcher import (
    CATEGORIAS_BLOQUEIO, buscar_videos_virais, pausar_youtube, proxima_busca, registrar_historico, youtube_pausado_ate
)
from src.pipeline.downloader import baixar_video
from src.pipeline.verificador import confere_gta6, momento_em_tela_parada
from src.pipeline.roteiro import (
    IaDeRoteiroFora, SemRoteiro, com_roteiro, ia_respondendo, roteiro_compilacao, roteiro_short, situacao_da_ia
)
from src.pipeline.transcriber import (
    calcular_janela_transcricao, e_audio_em_portugues, extrair_audio_wav, identificar_idioma_dos_segmentos,
    transcrever_audio
)
from src.pipeline.renderer import entregar, montar_compilacao, obter_duracao_audio, renderizar_longo, renderizar_short
from src.pipeline.quality import auditar_video

ESPERA_MAXIMA_S = 900
ESPACO_MINIMO_BYTES = 5 * 1024 ** 3
INTERVALO_BATIMENTO_S = 10
INTERVALO_LOG_ANDAMENTO_S = 60
PREFIXO_LONGO = "longo-"
PREFIXO_FONTE = "fonte"
ESPERA_APOS_BLOQUEIO_S = 60
CANDIDATOS_EXTRAS = 3  # Alguns virais caem na conferência (outro idioma, outro jogo): a busca traz alguns a mais
CATEGORIAS_DO_VIDEO = ("restricao_idade", "so_membros")  # O vídeo nunca abre sem login: sai da busca na hora
TRECHO_MINIMO_S = 60.0
TRECHO_MAXIMO_S = 150.0
PASTAS_ANTIGAS = ("proxima",)  # Gravação adiantada de live, que não existe mais
POSICOES_EXTRAS = (0.5,)  # Segundo trecho do vídeo, no meio, quando o primeiro tem pouca fala do criador
DIAS_MEMORIA_TRECHOS = 30  # O trecho de um vídeo não muda; depois de um mês o vídeo já saiu da lista dos virais
DIAS_RESERVA = 4  # O Top é da semana: vídeo guardado há mais tempo que isso sai da reserva
# Tamanho do trecho de cada vídeo no Top completo: os 8min30 divididos entre os 5 vídeos
TRECHO_DO_TOP_S = min(TRECHO_MAXIMO_S, max(TRECHO_MINIMO_S,
                                           VIDEO_SPECS["duracao_longo_s"] / VIDEO_SPECS["fontes_por_compilacao"]))
# Fala do streamer em cada Short narrado: o resto do minuto é da abertura forte e do narrador
FALA_DO_SHORT_NARRADO_S = 42.0
FALA_MINIMA_DO_SHORT_NARRADO_S = 30.0
TRECHOS_TENTADOS_NO_SHORT = 3  # Se o melhor trecho for mapa ou menu, tenta os próximos

Fonte = namedtuple("Fonte", "video_info arquivo falas bloqueios duracao")
# Ciclo sem nada para fazer (estoque cheio, YouTube em pausa, sem vídeo viral novo): o próximo espera mais, em vez de
# voltar em 30 s. Regressão de 01/12: o robô repetia o ciclo vazio a cada 2 min o dia todo.
ESPERA_OCIOSA_S = 300

_etapa_atual = {"nome": "", "desde": time.monotonic()}
_ciclo_ocioso = {"sim": False}


def limpar_video_bruto():
    """Remove arquivos intermediários e as pastas dos vídeos virais baixados no ciclo."""
    if not VIDEO_BRUTO_DIR.exists():
        return
    for f in VIDEO_BRUTO_DIR.iterdir():
        if f.is_file():
            try:
                f.unlink()
            except Exception:
                pass
        elif f.is_dir() and (f.name.startswith(PREFIXO_FONTE) or f.name in PASTAS_ANTIGAS):
            shutil.rmtree(f, ignore_errors=True)


def _ja_decididos() -> set:
    """Vídeos rejeitados ou já enviados ao YouTube cujo arquivo o player ainda segurava na hora de apagar."""
    descartados = load_json_safe(DESCARTADOS_FILE, [])
    agendados = load_json_safe(AGENDADOS_FILE, [])
    enviados = {item.get("filename") for item in agendados if isinstance(item, dict) and item.get("youtube_id")}
    return set(descartados if isinstance(descartados, list) else []) | enviados


def limpar_sobras_da_diretoria():
    """Apaga do disco os vídeos que a Diretoria já decidiu. Um arquivo ainda em uso fica para o próximo ciclo."""
    if not EXPORT_DIR.exists():
        return
    for nome in _ja_decididos():
        try:
            (EXPORT_DIR / nome).unlink(missing_ok=True)
        except (OSError, TypeError, ValueError):
            pass


def canal_do_video(nome: str, metadados: dict = None) -> str:
    """Canal para o qual o vídeo foi produzido; os vídeos de antes dos dois canais são do principal."""
    if metadados is None:
        metadados = load_json_safe(METADADOS_FILE, {})
    dados = metadados.get(nome) if isinstance(metadados, dict) and isinstance(metadados.get(nome), dict) else {}
    return str(dados.get("canal") or "1")


def contar_estoque(canal_id: str = None) -> tuple:
    """Conta os vídeos válidos aguardando aprovação: (Shorts, Longos). Com o canal, só os daquele canal."""
    if not EXPORT_DIR.exists():
        return 0, 0
    decididos = _ja_decididos()
    videos = [f.name for f in EXPORT_DIR.glob("*.mp4") if f.stat().st_size > 100_000 and f.name not in decididos]
    if canal_id is not None:
        metadados = load_json_safe(METADADOS_FILE, {})
        videos = [nome for nome in videos if canal_do_video(nome, metadados) == str(canal_id)]
    longos = sum(nome.startswith(PREFIXO_LONGO) for nome in videos)
    return len(videos) - longos, longos


def obter_quantidade_estoque():
    """Conta todos os vídeos válidos aguardando na pasta de exportação."""
    return sum(contar_estoque())


def calcular_vagas(canal_id: str = "1") -> tuple:
    """Define quantos Shorts e Longos cabem neste ciclo sem passar do limite do estoque do canal."""
    shorts, longos = contar_estoque(canal_id)
    livres = max(0, VIDEO_SPECS["limite_estoque_max"] - shorts - longos)
    vagas_longos = min(VIDEO_SPECS["longos_por_ciclo"], max(0, VIDEO_SPECS["limite_longos"] - longos), livres)
    vagas_shorts = min(VIDEO_SPECS["shorts_por_ciclo"], max(0, VIDEO_SPECS["limite_shorts"] - shorts), livres - vagas_longos)
    return vagas_shorts, vagas_longos


def atualizar_status_producao(etapa: str, progresso_pct: int = 0, streamer: str = ""):
    """Publica a etapa atual no painel e registra no console somente quando ela muda."""
    if etapa != _etapa_atual["nome"]:
        _etapa_atual.update(nome=etapa, desde=time.monotonic())
        log_terminal(f"[{progresso_pct}%] {etapa}" if progresso_pct else etapa)
    estado.publicar_status(etapa=etapa, progresso=progresso_pct, streamer=streamer)


class Batimento:
    """Mantém o painel informado enquanto uma etapa longa, como o Whisper, está em execução."""

    def __init__(self):
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._rodar, daemon=True)

    def _rodar(self):
        ultimo_log = time.monotonic()
        while not self._parar.wait(INTERVALO_BATIMENTO_S):
            estado.publicar_status()
            agora = time.monotonic()
            if agora - ultimo_log >= INTERVALO_LOG_ANDAMENTO_S:
                ultimo_log = agora
                minutos = int((agora - _etapa_atual["desde"]) // 60)
                log_terminal(f"[EM ANDAMENTO] {_etapa_atual['nome']} (há {minutos} min)")

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._parar.set()
        self._thread.join(timeout=2)


def _garantir_espaco_em_disco():
    VIDEO_BRUTO_DIR.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(str(VIDEO_BRUTO_DIR)).free < ESPACO_MINIMO_BYTES:
        raise OSError(errno.ENOSPC, "No space left: menos de 5 GB livres para produzir")


def escolher_canal() -> tuple:
    """
    Os canais se revezam a cada ciclo, cada um com o seu estoque; o canal com o estoque cheio passa a vez.
    Devolve (canal, vagas de Shorts, vagas de longos), ou (None, 0, 0) com o estoque de todos cheio.
    """
    canais = list(CANAIS_VIELA_VICE)
    ultimo = estado.ultimo_canal()
    inicio = (canais.index(ultimo) + 1) % len(canais) if ultimo in canais else 0
    for canal_id in canais[inicio:] + canais[:inicio]:
        vagas_shorts, vagas_longos = calcular_vagas(canal_id)
        if vagas_shorts or vagas_longos:
            return canal_id, vagas_shorts, vagas_longos
    return None, 0, 0


def _salvar_metadados(nome_arquivo: str, publicacao: dict, video_info: dict, roteiro: dict, fontes: list = None):
    """Guarda título, descrição, roteiro e vídeos de origem para a Diretoria. Só existe vídeo pronto no formato dark."""
    metadados = load_json_safe(METADADOS_FILE, {})
    metadados = metadados if isinstance(metadados, dict) else {}
    metadados[nome_arquivo] = {
        **publicacao,
        "streamer": video_info["streamer"],
        "origem": video_info.get("origem", "viral"),
        "formato": "dark",
        "canal": str(video_info.get("canal") or "1"),
        "modo": video_info.get("modo") or "historia",
        "roteiro": roteiro,
        "fontes": fontes or [{"streamer": video_info["streamer"], "url": video_info.get("url")}],
    }
    save_json_safe(METADADOS_FILE, metadados)


def _trechos_sem_imagem_util(video, inicio: float = 0.0, duracao: float = None) -> list:
    """Telas pretas e intervalos comerciais ficam de fora de todos os vídeos."""
    return sorted([*detectar_telas_pretas(video, inicio, duracao), *detectar_intervalos_comerciais(video)])


def _texto_das_falas(falas: list) -> str:
    return " ".join(str(s.get("text", "")).strip() for s in falas)


def _apagar(caminho):
    try:
        caminho.unlink(missing_ok=True)
    except OSError:
        pass


def janelas_do_video(duracao: float) -> list:
    """
    Onde baixar os 6 min analisados: perto do começo e, num vídeo longo, também no meio.
    Live de 10 h começa nas missões da história, cheias de cena do jogo em inglês e com o criador calado.
    """
    janela = VIDEO_SPECS["janela_fonte_s"]
    primeira = calcular_janela_transcricao(duracao or 0, janela=janela)
    if not primeira[1]:
        return [primeira]
    janelas = [primeira]
    for posicao in POSICOES_EXTRAS:
        inicio = round(min(duracao * posicao, duracao - janela), 1)
        if inicio >= janelas[-1][0] + janela:
            janelas.append((inicio, janela))
    return janelas


def _registros_validos(trechos) -> dict:
    """Só os registros de trecho sem fala do último mês."""
    if not isinstance(trechos, dict):
        return {}
    limite = (datetime.now() - timedelta(days=DIAS_MEMORIA_TRECHOS)).strftime("%Y-%m-%d")
    return {inicio: info for inicio, info in trechos.items()
            if isinstance(info, dict) and str(info.get("em", "")) >= limite and str(inicio).isdigit()}


def trechos_sem_fala(video_id: str) -> dict:
    """Trechos do vídeo já conferidos sem fala do criador em português: {início em segundos: motivo}."""
    dados = load_json_safe(TRECHOS_SEM_FALA_FILE, {})
    trechos = _registros_validos(dados.get(video_id) if isinstance(dados, dict) else None)
    return {int(inicio): info.get("motivo") or "pouca fala aproveitável" for inicio, info in trechos.items()}


def guardar_trecho_sem_fala(video_id: str, inicio: float, motivo: str):
    """Guarda o trecho sem fala para ele não ser baixado e transcrito de novo; registros de mais de um mês saem."""
    dados = load_json_safe(TRECHOS_SEM_FALA_FILE, {})
    dados = {vid: validos for vid, trechos in (dados.items() if isinstance(dados, dict) else ())
             if (validos := _registros_validos(trechos))}
    dados.setdefault(video_id, {})[str(round(inicio))] = {"motivo": motivo, "em": datetime.now().strftime("%Y-%m-%d")}
    save_json_safe(TRECHOS_SEM_FALA_FILE, dados)


def _ler_reserva() -> dict:
    dados = load_json_safe(RESERVA_FILE, {})
    return dados if isinstance(dados, dict) else {}


def _salvar_reserva(reserva: dict):
    # Os números das falas podem vir do Whisper em tipos que o JSON não conhece
    save_json_safe(RESERVA_FILE, json.loads(json.dumps(reserva, default=float)))


def _apagar_da_reserva(caminho) -> None:
    """Só apaga arquivos dentro da pasta da reserva."""
    try:
        arquivo = Path(caminho).resolve()
        if Path(RESERVA_DIR).resolve() in arquivo.parents:
            arquivo.unlink(missing_ok=True)
    except (OSError, TypeError, ValueError):
        pass


def fontes_da_reserva(canal_id: str) -> list:
    """
    Vídeos virais do canal já baixados e transcritos que esperam o próximo Top: [(Fonte, já virou Short)].
    Os de mais de DIAS_RESERVA dias e os que perderam o arquivo saem da reserva.
    """
    limite = (datetime.now() - timedelta(days=DIAS_RESERVA)).strftime("%Y-%m-%d")
    reserva = _ler_reserva()
    guardadas, vencidas = [], []
    for video_id, item in reserva.items():
        try:
            arquivo = Path(item["arquivo"])
            if str(item.get("em", "")) < limite or not arquivo.exists():
                vencidas.append(video_id)
                continue
            if str(item.get("canal")) != str(canal_id):
                continue
            fonte = Fonte(item["video_info"], arquivo, item["falas"], [tuple(b) for b in item.get("bloqueios", [])],
                          float(item["duracao"]))
        except (KeyError, TypeError, ValueError):
            vencidas.append(video_id)
            continue
        # Vídeo com legenda de edição na imagem, ou com os melhores trechos em mapa ou menu, nunca vira Short:
        # conta como "já feito" para a busca repor a vaga
        guardadas.append((fonte, bool(item.get("short_feito")) or bool(fonte.video_info.get("legenda_na_imagem"))
                          or bool(fonte.video_info.get("trechos_em_mapa_ou_menu"))))
    if vencidas:
        for video_id in vencidas:
            _apagar_da_reserva((reserva.pop(video_id, None) or {}).get("arquivo"))
        _salvar_reserva(reserva)
    return guardadas


def guardar_na_reserva(fonte: Fonte, short_feito: bool):
    """Guarda o vídeo para o próximo Top do canal; o trecho baixado vai para a pasta da reserva."""
    video_id = fonte.video_info["id"]
    destino = Path(RESERVA_DIR) / f"{re.sub(r'[^A-Za-z0-9_-]', '', video_id) or 'video'}.mp4"
    if Path(fonte.arquivo) != destino:
        entregar(Path(fonte.arquivo), destino)
    reserva = _ler_reserva()
    anterior = reserva.get(video_id) if isinstance(reserva.get(video_id), dict) else {}
    reserva[video_id] = {
        "canal": str(fonte.video_info.get("canal") or "1"),
        "video_info": fonte.video_info,
        "arquivo": str(destino),
        "falas": fonte.falas,
        "bloqueios": [list(b) for b in fonte.bloqueios],
        "duracao": fonte.duracao,
        "short_feito": bool(short_feito or anterior.get("short_feito")),
        # A data é a da primeira vez: o vídeo não fica na reserva para sempre por voltar a ela
        "em": anterior.get("em") or datetime.now().strftime("%Y-%m-%d"),
    }
    _salvar_reserva(reserva)


def tirar_da_reserva(video_ids):
    reserva = _ler_reserva()
    tirados = [reserva.pop(video_id) for video_id in list(video_ids) if video_id in reserva]
    if tirados:
        for item in tirados:
            _apagar_da_reserva(item.get("arquivo"))
        _salvar_reserva(reserva)


def _preparar_fonte(video_info: dict, numero: int, total: int):
    """
    Baixa só o trecho analisado do vídeo viral, confere idioma e jogo e transcreve. None quando ele não serve.
    Se o trecho tiver pouca fala do criador, tenta outro ponto do vídeo antes de desistir dele.
    Trecho já conferido sem fala não é baixado de novo. Regressão: o começo do vídeo do BRKsEDU era baixado
    e transcrito a cada ciclo (25 min na internet lenta) para dar sempre os mesmos 12 s de fala.
    """
    streamer = video_info["streamer"]
    modo = video_info.get("modo") or "historia"
    ja_conferidos = trechos_sem_fala(video_info["id"])
    pasta = VIDEO_BRUTO_DIR / f"{PREFIXO_FONTE}{numero}"
    pct = 10 + int(45 * (numero - 1) / max(total, 1))
    janelas = janelas_do_video(video_info.get("duration") or 0)
    motivo = "pouca fala aproveitável"
    jogo_conferido = False
    for tentativa, (inicio, janela) in enumerate(janelas, 1):
        if round(inicio) in ja_conferidos:
            motivo = ja_conferidos[round(inicio)]
            log_terminal(f"[IDIOMA] {streamer}: trecho {tentativa} já foi conferido antes ({motivo}); não é baixado de novo.")
            continue
        shutil.rmtree(pasta, ignore_errors=True)
        trecho = f" (outro trecho, {tentativa}/{len(janelas)})" if tentativa > 1 else ""
        atualizar_status_producao(f"Baixando o trecho do vídeo viral {numero}/{total} ({streamer}){trecho}...", pct, streamer)
        arquivo = baixar_video(video_info["url"], destino_dir=pasta, trecho=(inicio, janela) if janela else None)

        audio = pasta / "audio.wav"
        extrair_audio_wav(arquivo, audio)
        if not e_audio_em_portugues(audio):
            motivo = "áudio fora do português"
            log_terminal(f"[IDIOMA] {streamer}: trecho {tentativa} com o áudio fora do português.")
            guardar_trecho_sem_fala(video_info["id"], inicio, motivo)
            continue
        if not jogo_conferido:
            # Confirmado o GTA 6 num trecho, os outros trechos do mesmo vídeo não são conferidos de novo
            atualizar_status_producao(f"Conferindo o jogo no vídeo viral {numero}/{total} ({streamer})...", pct, streamer)
            detalhes = {}
            if not confere_gta6(arquivo, modo=modo, detalhes=detalhes):
                # Live às vezes começa com outro jogo enquanto o GTA 6 não abre: o meio do vídeo é conferido antes de
                # descartá-lo. Regressão: o "jogando GTA 6 pela primeira vez" do Jon Vlogs saiu como Far Cry 6 (25/11)
                motivo = "imagem de outro jogo"
                log_terminal(f"[TEMA] {streamer}: o trecho {tentativa} não mostra {MODOS[modo]['jogo']}.")
                guardar_trecho_sem_fala(video_info["id"], inicio, motivo)
                continue
            jogo_conferido = True
            # Vídeo de canal de cortes já vem com legenda na imagem: ele entra no Top, mas não vira Short
            video_info["legenda_na_imagem"] = bool(detalhes.get("legenda_na_imagem"))

        atualizar_status_producao(f"Transcrevendo o vídeo viral {numero}/{total} ({streamer})...", pct + 3, streamer)
        segmentos = transcrever_audio(audio)
        medidos = identificar_idioma_dos_segmentos(audio, segmentos)
        falas = filtrar_fala_em_portugues(medidos)
        fala_s = sum(seg["end"] - seg["start"] for seg in falas)
        log_terminal(f"[IDIOMA] {streamer}: trecho {tentativa} com {len(falas)} de {len(medidos)} falas em português "
                     f"({fala_s:.0f} s de fala do criador).")
        if fala_s < DURACAO_MINIMA_CORTE_S:
            motivo = "pouca fala aproveitável"
            guardar_trecho_sem_fala(video_info["id"], inicio, motivo)
            continue
        medida = obter_duracao_audio(arquivo)
        reserva = janela or video_info.get("duration") or max(s["end"] for s in falas)
        duracao = medida if medida > 5 else reserva
        bloqueios = _trechos_sem_imagem_util(arquivo)
        # Fala espalhada em pedaços curtos soma tempo mas não rende Short nem trecho do Top.
        # Regressão: BRKsEDU (46 s) e LOUD Coringa (56 s) ocuparam duas vagas do ciclo sem render nada (24/11)
        if not _corte_do_short(falas, bloqueios) and not melhor_trecho(falas, TRECHO_DO_TOP_S, bloqueios,
                                                                       fim_maximo=duracao - 0.5):
            motivo = "fala espalhada, sem momento para Short ou Top"
            log_terminal(f"[IDIOMA] {streamer}: trecho {tentativa} com a fala espalhada em pedaços curtos: "
                         "não rende Short nem trecho do Top.")
            guardar_trecho_sem_fala(video_info["id"], inicio, motivo)
            continue
        return Fonte(video_info, arquivo, falas, bloqueios, duracao)

    log_terminal(f"[AVISO] Vídeo ignorado ({motivo} em {len(janelas)} trecho(s)): {streamer} | {video_info['title']}")
    return None


def _preparar_fontes(candidatos: list, precisa: int) -> list:
    """Prepara, na ordem dos mais vistos, até "precisa" vídeos virais aproveitáveis."""
    fontes = []
    for video_info in candidatos:
        if len(fontes) >= precisa:
            break
        try:
            fonte = _preparar_fonte(video_info, len(fontes) + 1, precisa)
        except Exception as e:
            info = estado.classificar_erro(e)
            if info["categoria"] in CATEGORIAS_BLOQUEIO:
                raise
            log_terminal(f"[FONTE] {video_info['streamer']} | {video_info['title']}: {info['mensagem']}")
            if info["categoria"] in CATEGORIAS_DO_VIDEO:
                registrar_historico(video_info["id"])
                registrar_historico(video_info["url"])
                continue
            if not info["transitorio"]:
                estado.registrar_falha(video_info["id"], info)
            continue
        if fonte is None:
            # Outro idioma, outro jogo ou pouca fala: o vídeo não muda, então não é baixado de novo
            registrar_historico(video_info["id"])
            registrar_historico(video_info["url"])
            continue
        fontes.append(fonte)
    return fontes


def _corte_do_short(falas: list, bloqueios, alvo: float = None, minimo: float = DURACAO_MINIMA_CORTE_S,
                    max_cortes: int = 1) -> list:
    """O melhor momento do vídeo para um Short: fala seguida que preenche de 45 a 60 s. [] quando não há."""
    return selecionar_melhores_cortes(falas, duracao_alvo=alvo or VIDEO_SPECS["duracao_conteudo_s"],
                                      max_cortes=max_cortes, duracao_minima=minimo, bloqueios=bloqueios)


def _momento_do_short(falas: list, bloqueios, max_cortes: int = 1) -> list:
    """
    Os trechos que podem virar Short, do mais intenso para o menos. Com a abertura forte e as entradas do narrador,
    cabem uns 40 s do streamer: a escolha procura os 40 s mais intensos, em vez de cortar o fim de um momento de
    55 s (onde costuma estar o desfecho). O roteirista lê exatamente o que vai ao ar.
    """
    return (_corte_do_short(falas, bloqueios, alvo=FALA_DO_SHORT_NARRADO_S, minimo=FALA_MINIMA_DO_SHORT_NARRADO_S,
                            max_cortes=max_cortes)
            or _corte_do_short(falas, bloqueios, max_cortes=max_cortes))


def _renderizar_short_da_fonte(fonte: Fonte, numero: int, total: int) -> tuple:
    """
    Um Short com o melhor momento do vídeo viral, narrado pelo roteiro. Devolve (aprovado, erro).
    A queda longa da IA de roteiro (IaDeRoteiroFora) sobe para o ciclo parar.
    """
    video_info = fonte.video_info
    streamer = video_info["streamer"]
    if video_info.get("legenda_na_imagem"):
        # Regressão de 26/11: o Short do O Loko Clips saiu com duas legendas, a nossa e a do canal de cortes
        log_terminal(f"[AVISO] {streamer}: o vídeo já tem legenda de edição na imagem; ele entra só no Top, sem Short.")
        return False, None
    cortes = _momento_do_short(fonte.falas, fonte.bloqueios, max_cortes=TRECHOS_TENTADOS_NO_SHORT)
    if not cortes:
        log_terminal(f"[AVISO] {streamer}: nenhum momento com fala suficiente para um Short.")
        return False, None
    pct = 60 + int(25 * (numero - 1) / max(total, 1))
    # O trecho de fala mais intensa pode ser o streamer parado no mapa ou num menu: aí vale o próximo melhor
    atualizar_status_producao(f"Conferindo a imagem do trecho do Short {numero}/{total} ({streamer})...", pct, streamer)
    segs = None
    for inicio, fim, falas_do_trecho in cortes:
        if momento_em_tela_parada(fonte.arquivo, inicio, fim - inicio):
            log_terminal(f"[AVISO] {streamer}: o trecho de {inicio:.0f}s a {fim:.0f}s é quase todo mapa ou menu do jogo; "
                         "tentando outro trecho.")
            continue
        segs = falas_do_trecho
        break
    if segs is None:
        # Fica marcado na reserva: o vídeo conta como "Short já feito" e a busca repõe a vaga com outro vídeo
        video_info["trechos_em_mapa_ou_menu"] = True
        log_terminal(f"[AVISO] {streamer}: os melhores trechos são quase todos mapa ou menu; o vídeo entra só no Top.")
        return False, None
    etapa = f"Renderizando Short {numero}/{total} ({streamer})..."
    atualizar_status_producao(etapa, pct, streamer)
    modo = video_info.get("modo") or "historia"
    roteiro = com_roteiro(partial(roteiro_short, modo=modo), segs, streamer, avisar=lambda minutos: atualizar_status_producao(
        f"Esperando a IA de roteiro voltar para narrar o Short {numero} (até {minutos} min)...", pct, streamer))
    if not roteiro:
        log_terminal(f"[ROTEIRO] Short {numero} deixado de lado: sem narração própria ele não entra no canal.")
        return False, SemRoteiro("A IA de roteiro não acertou a narração do corte.")
    atualizar_status_producao(etapa, pct, streamer)

    slug = re.sub(r"[^a-z0-9]", "", streamer.lower()) or "gta6"
    output_final = EXPORT_DIR / f"short-{slug}-{int(time.time() * 1000)}.mp4"
    gancho = roteiro.get("gancho") or gerar_gancho(segs, streamer)
    try:
        renderizar_short(video_original=fonte.arquivo, segmentos=segs, streamer=streamer, output_final=output_final,
                         gancho=gancho, bloqueios=fonte.bloqueios, narracao_roteiro=roteiro["narracao"],
                         comentarios=roteiro.get("comentarios") or (), fecho=roteiro.get("fecho"),
                         momento_forte=roteiro.get("momento_forte"), correcoes=roteiro.get("correcoes") or (),
                         modo=modo)
    except Exception as e:
        log_terminal(f"[ERRO] Short {numero} não renderizado: {e}")
        return False, e

    valido, motivo, score = auditar_video(output_final)
    if not valido:
        log_terminal(f"[AVISO] Short descartado pela auditoria: {motivo}")
        _apagar(output_final)
        return False, None
    publicacao = montar_publicacao(gancho, streamer, semente=int(time.time()) + numero, titulo_roteiro=roteiro["titulo"],
                                   resumo=roteiro["narracao"], url=video_info.get("url"), modo=modo)
    _salvar_metadados(output_final.name, publicacao, video_info, roteiro)
    log_terminal(f"[SUCESSO] Short aprovado pela auditoria técnica: {output_final.name} (Score: {score})")
    return True, None


def _fila_do_top(fontes: list) -> list:
    """
    Os vídeos na ordem em que disputam o Top: do mais visto para o menos visto, um de cada criador primeiro; os
    repetidos só entram se faltar gente. Regressão de 01/12: a reserva do canal de GTA 6 tinha 7 vídeos do LipaoGamer.
    """
    ordem = sorted(fontes, key=lambda f: f.video_info.get("visualizacoes") or 0, reverse=True)
    vistos, primeiros, repetidos = set(), [], []
    for fonte in ordem:
        criador = str(fonte.video_info.get("streamer") or "").lower()
        (repetidos if criador in vistos else primeiros).append(fonte)
        vistos.add(criador)
    return primeiros + repetidos


def _escolher_trechos(fontes: list) -> list:
    """
    Um trecho de cada vídeo viral, do mesmo tamanho, somando os 8min30 do vídeo longo: até 5 vídeos, tirados de todos os
    guardados do canal. O vídeo sem trecho bom passa a vaga para o próximo da fila. Devolve [] se não fechar o Top.
    Regressão de 01/12: o Top tentava sempre os mesmos 5 mais vistos; 2 deles não tinham trecho bom e ele nunca
    fechava, com 15 vídeos guardados (o ciclo repetiu a tentativa a cada 4 min o dia todo).
    """
    minimo, maximo = VIDEO_SPECS["fontes_minimas_compilacao"], VIDEO_SPECS["fontes_por_compilacao"]
    fila = _fila_do_top(fontes)
    for quantidade in range(min(maximo, len(fila)), minimo - 1, -1):
        por_trecho = min(TRECHO_MAXIMO_S, max(TRECHO_MINIMO_S, VIDEO_SPECS["duracao_longo_s"] / quantidade))
        trechos = []
        for fonte in fila:
            escolhido = melhor_trecho(fonte.falas, por_trecho, fonte.bloqueios, fim_maximo=fonte.duracao - 0.5)
            if escolhido:
                trechos.append((fonte, *escolhido))
                if len(trechos) == quantidade:
                    return trechos
    com_trecho = sum(1 for fonte in fila if melhor_trecho(fonte.falas, TRECHO_MINIMO_S, fonte.bloqueios,
                                                         fim_maximo=fonte.duracao - 0.5))
    log_terminal(f"[LONGO] Só {com_trecho} vídeo(s) viral(is) com trecho bom: o Top da semana fica para o próximo ciclo.")
    return []


def _renderizar_compilacao(fontes: list, trechos: list = None) -> tuple:
    """
    O vídeo longo Top da semana: um trecho de cada vídeo viral, em contagem regressiva
    (o mais visto fecha o vídeo), com o nome de cada criador na tela. Devolve (aprovado, erro, vídeos do Top).
    "trechos" traz a escolha já feita por _escolher_trechos; sem ela, a escolha é feita aqui.
    """
    trechos = list(trechos) if trechos else _escolher_trechos(fontes)
    if not trechos:
        return False, None, set()
    trechos.sort(key=lambda t: t[0].video_info.get("visualizacoes") or 0)
    if sum(fim - ini for _, ini, fim, _ in trechos) < VIDEO_SPECS["duracao_minima_longo_s"]:
        log_terminal("[LONGO] Os trechos somam menos de 8 min: o Top da semana fica para o próximo ciclo.")
        return False, None, set()

    quantidade = len(trechos)
    modo = trechos[0][0].video_info.get("modo") or "historia"
    canal_id = str(trechos[0][0].video_info.get("canal") or "1")
    etapa = f"Montando o Top {quantidade} da semana..."
    atualizar_status_producao(etapa, 90)
    roteiro = com_roteiro(
        partial(roteiro_compilacao, modo=modo), [(t[0].video_info["streamer"], _texto_das_falas(t[3])) for t in trechos],
        avisar=lambda minutos: atualizar_status_producao(
            f"Esperando a IA de roteiro voltar para narrar o Top da semana (até {minutos} min)...", 90))
    if not roteiro:
        log_terminal("[ROTEIRO] Top da semana deixado de lado: sem narração própria ele não entra no canal.")
        return False, SemRoteiro("A IA de roteiro não acertou a narração do Top da semana."), set()
    atualizar_status_producao(etapa, 92)

    compilacao = VIDEO_BRUTO_DIR / "compilacao.mp4"
    output_final = EXPORT_DIR / f"{PREFIXO_LONGO}top{quantidade}-semana-{int(time.time() * 1000)}.mp4"
    # O longo abre com uma montagem dos ~2 s mais fortes de cada vídeo, na ordem da contagem: quem chega pelo
    # título vê na hora o que vem pela frente (antes abria num menu de troca de roupa do jogo)
    montagem = [(t[0].arquivo, *destaque) for t in trechos
                if (destaque := destaque_do_trecho(t[3], t[1], t[2]))]
    try:
        inicios, total = montar_compilacao(montagem + [(t[0].arquivo, t[1], t[2]) for t in trechos], compilacao)
        inicios = inicios[len(montagem):]
        fins = inicios[1:] + [total]
        creditos = [(ini, fim, t[0].video_info["streamer"]) for ini, fim, t in zip(inicios, fins, trechos)]
        cartoes = [(ini, quantidade - i, t[0].video_info["streamer"]) for i, (ini, t) in enumerate(zip(inicios, trechos))]
        narracoes = list(zip(inicios, roteiro["capitulos"]))
        renderizar_longo(video_original=compilacao, inicio=0.0, duracao=total, streamer="GTA 6", parte=1,
                         output_final=output_final, abertura=roteiro["abertura"], narracoes=narracoes,
                         titulo_tela=f"TOP {quantidade} DA SEMANA", subtitulo_tela=MODOS[modo]["subtitulo_top"],
                         creditos=creditos, modo=modo, cartoes=cartoes)
    except Exception as e:
        log_terminal(f"[ERRO] Top da semana não renderizado: {e}")
        return False, e, set()
    finally:
        _apagar(compilacao)

    valido, motivo, score = auditar_video(output_final)
    if not valido:
        log_terminal(f"[AVISO] Top da semana descartado pela auditoria: {motivo}")
        _apagar(output_final)
        return False, None, set()
    fontes_usadas = [{"streamer": t[0].video_info["streamer"], "url": t[0].video_info["url"]} for t in trechos]
    # Capítulos com nome de capítulo ("4º lugar: Jon Vlogs"), não com o começo cortado da frase do narrador.
    # O YouTube exige o primeiro em 00:00 e 10 s entre eles: montagem curta vira parte do primeiro capítulo.
    capitulos = [(ini, f"{posicao}º lugar: {nome_falado(nome)}") for ini, posicao, nome in cartoes]
    if capitulos and capitulos[0][0] >= 10.0:
        capitulos.insert(0, (0.0, "Abertura: os destaques da semana"))
    elif capitulos:
        capitulos[0] = (0.0, capitulos[0][1])
    publicacao = montar_publicacao_compilacao(fontes_usadas, titulo_roteiro=roteiro["titulo"], resumo=roteiro["abertura"],
                                              capitulos=capitulos, modo=modo)
    _salvar_metadados(output_final.name, publicacao,
                      {"streamer": "Top da semana", "origem": "compilacao_viral", "canal": canal_id, "modo": modo},
                      roteiro, fontes=fontes_usadas)
    log_terminal(f"[SUCESSO] Top da semana aprovado pela auditoria técnica: {output_final.name} (Score: {score})")
    return True, None, {t[0].video_info["id"] for t in trechos}


def _produzir_virais(candidatos: list, vagas_shorts: int, vagas_longos: int, precisa: int, reservadas=()) -> bool:
    """
    Prepara os vídeos virais e produz os Shorts e o Top da semana que cabem no estoque.
    "reservadas" traz (Fonte, já virou Short) dos vídeos guardados de ciclos anteriores do mesmo canal.
    """
    novas = _preparar_fontes(candidatos, precisa) if precisa else []
    reservadas = list(reservadas)
    if not novas and not reservadas:
        atualizar_status_producao("Nenhum vídeo viral aproveitável agora. Nova busca no próximo ciclo.", 0)
        return False

    com_short = {fonte.video_info["id"] for fonte, feito in reservadas if feito}
    fontes = [fonte for fonte, _ in reservadas] + novas
    shorts = longos = 0
    ultimo_erro = None
    no_top = set()
    tentativas = 0  # Shorts e Top que chegaram a ser montados (ou tentados) neste ciclo
    try:
        # O vídeo que não rende Short passa a vaga para o próximo. Regressão: sem momento no BRKsEDU e no
        # LOUD Coringa, o Gameplayrj ficou sem Short e o ciclo fez só 2 dos 4 Shorts (24/11)
        sem_short = [fonte for fonte in fontes if fonte.video_info["id"] not in com_short]
        total_shorts = min(vagas_shorts, len(sem_short))
        for fonte in sem_short:
            if shorts >= vagas_shorts:
                break
            tentativas += 1
            aprovado, erro = _renderizar_short_da_fonte(fonte, shorts + 1, total_shorts)
            ultimo_erro = erro or ultimo_erro
            if aprovado:
                shorts += 1
                com_short.add(fonte.video_info["id"])
        if vagas_longos:
            # O Top é dos mais vistos, um de cada criador primeiro; quem não tem trecho bom passa a vaga adiante
            trechos_do_top = _escolher_trechos(fontes)
            if trechos_do_top:
                tentativas += 1
                aprovado, erro, no_top = _renderizar_compilacao(fontes, trechos_do_top)
                ultimo_erro = erro or ultimo_erro
                if aprovado:
                    longos += 1
    except IaDeRoteiroFora as e:
        log_terminal(f"[ROTEIRO] {e}")
        ultimo_erro = e

    # Cada vídeo viral entra uma vez só no canal: o que entrou no Top sai da reserva; o resto, já baixado e
    # transcrito, espera o próximo Top do canal na reserva (e por isso não volta a ser baixado pela busca)
    for fonte in fontes:
        registrar_historico(fonte.video_info["id"])
        registrar_historico(fonte.video_info["url"])
        if fonte.video_info["id"] not in no_top:
            guardar_na_reserva(fonte, short_feito=fonte.video_info["id"] in com_short)
    tirar_da_reserva(no_top)
    guardadas = len(fontes) - len(no_top)
    perfil = MODOS[fontes[0].video_info.get("modo") or "historia"]
    if guardadas and (novas or shorts + longos):
        log_terminal(f"[RESERVA] {perfil['canal']}: {guardadas} vídeo(s) viral(is) guardado(s) para o próximo Top.")
    if shorts + longos == 0:
        if ultimo_erro is None and not tentativas:
            # Nada para montar com o que existe: os Shorts já foram feitos e o Top ainda não fecha. Isto não é erro, é
            # espera. Regressão de 01/12: virava "Nenhum vídeo foi aprovado pela auditoria técnica" a cada 4 min.
            _ciclo_ocioso["sim"] = True
            hora = proxima_busca(fontes[0].video_info.get("modo") or "historia")
            volta = f" Próxima busca às {hora}." if hora else ""
            atualizar_status_producao(f"Canal {perfil['canal']}: esperando vídeos virais novos para o próximo Top "
                                      f"({guardadas} guardado(s)).{volta}")
            return False
        raise ultimo_erro or RuntimeError("Nenhum vídeo foi aprovado pela auditoria técnica.")
    resto = " A IA de roteiro caiu e o resto ficou para o próximo ciclo." if isinstance(ultimo_erro, IaDeRoteiroFora) else ""
    atualizar_status_producao(f"Ciclo concluído: {shorts} Short(s) e {longos} vídeo(s) longo(s) pronto(s)!{resto}", 100)
    return True


def _registrar_erro(erro: Exception, video_info: dict = None):
    """Publica o diagnóstico da falha e contabiliza erros definitivos do vídeo."""
    info = estado.classificar_erro(erro)
    log_terminal(f"[ERRO] {info['categoria'].upper()}: {info['mensagem']}")
    if info["categoria"] in CATEGORIAS_BLOQUEIO:
        pausar_youtube()
        info = {**info, "espera_s": ESPERA_APOS_BLOQUEIO_S}
        log_terminal("[BUSCA] YouTube em pausa por 2 horas por causa do bloqueio anti-robô. A busca volta depois da pausa.")
        # O motivo exato do YouTube fica no registro: é ele que mostra se o bloqueio é da conexão ou de um vídeo só
        log_terminal(f"[BUSCA] Motivo dado pelo YouTube: {' '.join(str(erro).split())[:200]}")
    if video_info and not info["transitorio"]:
        tentativas = estado.registrar_falha(video_info["id"], info)
        if tentativas >= estado.MAX_TENTATIVAS_VIDEO:
            log_terminal(f"[QUARENTENA] Vídeo {video_info['id']} ignorado após {tentativas} falhas.")
    estado.publicar_status(etapa="Produção interrompida por erro.", progresso=0, erro=info)
    _etapa_atual["nome"] = ""


def executar_ciclo_producao():
    """Executa um ciclo completo. Pedidos simultâneos são ignorados com segurança."""
    trava = estado.TravaCiclo()
    if not trava.adquirir():
        log_terminal("[CICLO] Já existe uma produção em andamento. Pedido ignorado.")
        return False

    try:
        _ciclo_ocioso["sim"] = False
        estado.publicar_status(erro=None, proxima_tentativa_em=None)
        with Batimento():
            limpar_sobras_da_diretoria()
            canal_id, vagas_shorts, vagas_longos = escolher_canal()
            if canal_id is None:
                _ciclo_ocioso["sim"] = True
                limite_estoque = VIDEO_SPECS["limite_estoque_max"] * len(CANAIS_VIELA_VICE)
                atualizar_status_producao(f"Estoque completo ({obter_quantidade_estoque()}/{limite_estoque}). Em pausa.")
                return False

            # Bloqueio anti-robô: nada é pedido ao YouTube até a pausa acabar. Regressão: o painel repetia "Buscando..."
            # e "Nenhum vídeo viral novo" a cada 30 s durante a pausa, sem dizer o motivo (25/11)
            pausa = youtube_pausado_ate()
            if pausa:
                _ciclo_ocioso["sim"] = True
                atualizar_status_producao(f"YouTube em pausa até {pausa} por causa do bloqueio anti-robô. "
                                          "A produção volta sozinha depois disso.")
                return False

            # Sem a IA de roteiro nenhum vídeo pode ser narrado: nem vale baixar
            if not ia_respondendo():
                _ciclo_ocioso["sim"] = True
                atualizar_status_producao(situacao_da_ia())
                return False

            _garantir_espaco_em_disco()
            limpar_video_bruto()

            # Um ciclo para cada canal: o próximo ciclo é do outro canal, mesmo se este falhar
            modo = modo_do_canal(canal_id)
            perfil = MODOS[modo]
            estado.registrar_canal_da_vez(canal_id)
            # A reserva entra primeiro: só se busca o que falta para os Shorts e para o Top deste ciclo
            reservadas = fontes_da_reserva(canal_id)
            sem_short = sum(1 for _, feito in reservadas if not feito)
            precisa = max(vagas_shorts - sem_short,
                          VIDEO_SPECS["fontes_por_compilacao"] - len(reservadas) if vagas_longos else 0, 0)
            if reservadas:
                log_terminal(f"[RESERVA] {perfil['canal']}: {len(reservadas)} vídeo(s) viral(is) guardado(s) entram neste ciclo.")
            candidatos = []
            if precisa:
                atualizar_status_producao(
                    f"Buscando os vídeos de {perfil['jogo']} mais virais da semana para o canal {perfil['canal']}...", 5)
                candidatos = buscar_videos_virais(precisa + CANDIDATOS_EXTRAS, modo=modo)
                for video in candidatos:
                    video.update(canal=canal_id, modo=modo)
                # O painel mostra em "Virais da vez" quais vídeos o Bruno escolheu
                estado.publicar_status(virais=[{"streamer": v["streamer"], "titulo": v.get("title", ""),
                                                "visualizacoes": v.get("visualizacoes") or 0} for v in candidatos])
            if not candidatos and not reservadas:
                _ciclo_ocioso["sim"] = True
                hora = proxima_busca(modo)
                atualizar_status_producao(f"Nenhum vídeo viral novo encontrado para o canal {perfil['canal']}."
                                          + (f" Próxima busca às {hora}." if hora else ""))
                return False
            if candidatos:
                log_terminal(f"[VIRAIS] {perfil['canal']}: " + "; ".join(
                    f"{v['streamer']} ({v.get('visualizacoes') or 0:,} visualizações)".replace(",", ".") for v in candidatos))
            return _produzir_virais(candidatos, vagas_shorts, vagas_longos, precisa, reservadas)
    except Exception as e:
        _registrar_erro(e)
        return False
    finally:
        limpar_video_bruto()
        trava.liberar()


def calcular_espera(falhas_seguidas: int, intervalo_base: int = 30, espera_minima: int = 0) -> int:
    """Aumenta a espera a cada falha seguida, respeitando o tempo mínimo exigido pelo erro."""
    if falhas_seguidas <= 0:
        return max(intervalo_base, espera_minima)
    return max(espera_minima, min(intervalo_base * (2 ** falhas_seguidas), ESPERA_MAXIMA_S))


def _aguardar(segundos: int):
    """Aguarda mantendo o batimento do robô visível no painel."""
    fim = time.monotonic() + segundos
    while (restante := fim - time.monotonic()) > 0:
        estado.publicar_status()
        time.sleep(min(restante, INTERVALO_BATIMENTO_S))


def loop_vigia_continuo(intervalo_segundos: int = 30, max_iteracoes: int = None):
    """Loop principal de serviço em background."""
    log_terminal("=== ROBÔ VIGIA INICIADO: VÍDEOS VIRAIS DE GTA 6 E GTA RP ===")
    estado.publicar_status(etapa="Robô Vigia iniciado.", progresso=0)
    # Sobras de um ciclo interrompido pelo desligamento não servem mais
    limpar_video_bruto()
    falhas_seguidas = 0
    pausa_avisada = False
    iteracao = 0

    while max_iteracoes is None or iteracao < max_iteracoes:
        iteracao += 1
        espera_minima = 0
        try:
            if estado.producao_ativa():
                pausa_avisada = False
                if not estado.ciclo_em_andamento():
                    executar_ciclo_producao()
                erro = estado.ler_status().get("erro")
                falhas_seguidas = falhas_seguidas + 1 if erro else 0
                espera_minima = (erro or {}).get("espera_s", 0)
            elif not pausa_avisada:
                pausa_avisada = True
                atualizar_status_producao("Produção pausada pelo painel.")
        except Exception as e:
            falhas_seguidas += 1
            log_terminal(f"[ERRO] Falha não tratada no Robô Vigia: {e}")

        espera = calcular_espera(falhas_seguidas, intervalo_segundos, espera_minima)
        if not falhas_seguidas and _ciclo_ocioso["sim"]:
            espera = max(espera, ESPERA_OCIOSA_S)
        if falhas_seguidas:
            retorno = (datetime.now() + timedelta(seconds=espera)).strftime("%H:%M:%S")
            log_terminal(f"[AGUARDANDO] Nova tentativa às {retorno}.")
            estado.publicar_status(proxima_tentativa_em=retorno)
        _aguardar(espera)
