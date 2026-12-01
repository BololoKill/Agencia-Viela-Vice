"""
Módulo de Renderização e Edição de Vídeos via FFmpeg Direto.
ATENÇÃO: MoviePy é estritamente proibido pelas diretrizes do projeto.
Todos os efeitos visuais, legendas e mixagem são processados diretamente via comandos FFmpeg.
"""
import errno
import functools
import math
import os
import re
import shutil
import time
import asyncio
import subprocess
from pathlib import Path
import edge_tts
from src.config import VIDEO_BRUTO_DIR, CTA_AUDIO, VIDEO_SPECS, MARCA_PATH, MODOS, WHOOSH_PATH
from src.pipeline import edicao
from src.utils import log_terminal
from src.pipeline.ffmpeg_runner import (
    FFmpegError, FONTE_TITULO, executar_ffmpeg, filtro_legendas, filtro_texto, garantir_sincronia,
    limpar_texto_filtro, quick_sync_disponivel
)

TENTATIVAS_TTS = 3
PRESET_INTERMEDIARIO = "ultrafast"
CRF_INTERMEDIARIO = "14"
PRESET_FINAL = VIDEO_SPECS["preset"]
CRF_FINAL = VIDEO_SPECS["crf"]
# O jogo ocupa 70% da tela do celular (antes eram 42%): recorte 4:5 do centro da live, que deixa de fora
# a câmera do streamer, o celular do jogo e os enfeites das bordas, que antes apareciam cortados ao meio.
ALTURA_GAMEPLAY = 1350
TOPO_GAMEPLAY = 360
# Marca e @ do canal à direita, abaixo do título e acima dos botões de curtir e comentar do YouTube
MARCA_SHORT = 100
MARGEM_MARCA_SHORT = 24
Y_MARCA_SHORT = TOPO_GAMEPLAY + 110
# Título no alto, em até 2 linhas equilibradas, com a maior letra que couber
Y_TITULO = 150
LARGURA_TITULO = 940
FONTES_TITULO = range(84, 52, -2)
BORDA_TITULO = 16
# A legenda do streamer e a fala escrita do narrador terminam na mesma altura
BASE_LEGENDA = 1920 - edicao.MARGEM_INFERIOR_LEGENDA
FONTES_NARRADOR = (46, 42, 38, 34)  # A fala do narrador diminui a letra até caber inteira, sem nunca cortar
LARGURA_NARRADOR = 820
# O teto do som (-3 dB) deixa o Short uns 1,5 dB abaixo da referência do YouTube (-14 LUFS), que não aumenta vídeo
# baixo: o ganho antes do limitador traz o volume de volta sem passar do teto (revisão de 26/11: Short a -15,7 LUFS)
GANHO_FINAL_SHORT = "volume=1.5dB"
ZOOM_ABERTURA_FORTE = 1.15
EMPURRAO_NA_PAUSA = 0.06  # Na imagem parada, a câmera aproxima devagar enquanto o narrador fala
RESPIRO_ANTES_DA_FALA_S = 0.15
RESPIRO_DEPOIS_DA_FALA_S = 0.3
FIM_DEPOIS_DO_FECHO_S = 0.4
CONTEUDO_MINIMO_COM_NARRADOR_S = 30.0  # Sem espaço para o streamer, a entrada do narrador do meio sai
VOLUME_BIPE = 0.2
VOLUME_WHOOSH = 0.6
TEXTO_CTA = "Se você curtiu o vídeo, já deixa o like e se inscreva no canal!"
DURACAO_MINIMA_CTA = 4.0
DURACAO_MINIMA_CONTEUDO = 10.0
VELOCIDADE_ROTEIRO = "+12%"
DURACAO_MAXIMA_SHORT = 59.5  # Short completo sempre abaixo de 1 minuto, mesmo com narração longa
VOLUME_JOGO_NA_NARRACAO = 0.18  # O jogo abaixa, sem sumir, enquanto o narrador fala
ATRASO_MAXIMO_NARRACAO_S = 20.0  # Uma narração pode esperar a anterior terminar, mas não sair do próprio capítulo
TAXA_AUDIO = 44100
FORMATO_AUDIO = f"aformat=sample_fmts=fltp:sample_rates={TAXA_AUDIO}:channel_layouts=stereo"
NORMALIZAR_VOZ = f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample={TAXA_AUDIO},aformat=channel_layouts=stereo"
# Teto do som do vídeo pronto. O alimiter do FFmpeg vem com o "nível automático" ligado, que depois de limitar
# devolve o pico a 0 dB: os Shorts passavam de 0 dB (+0,6) e distorciam na conversão do YouTube. Aqui ele fica
# desligado e o teto fica em -3 dB, para a compressão do áudio (AAC) não levar o pico real acima de -1 dB.
# Regressão de 26/11: limitar com 4x de amostras e voltar à taxa normal recriava o pico (-0,4 dB num grito, +0,3 dB
# no pior caso); direto na taxa normal com teto 0,70, o pior caso medido ficou em -2,0 dB.
LIMITADOR = "alimiter=limit=0.70:level=0:latency=1"
FADE_CORTE_S = 0.006
QUALIDADE_QUICK_SYNC = "12"
FOLGA_PLACA = 1.5  # A placa Intel monta 8min30 em uns 5 min: passar de 1,5x a duração é travamento
FOLGA_PROCESSADOR = 6.0
LARGURA_LONGO = 1280
ALTURA_LONGO = 720
# O longo é montado em 720p (a resolução dos downloads) e sai em 1080p: o YouTube dá ao 1080p uma versão com
# muito mais qualidade que ao 720p. A taxa limitada deixa o arquivo menor que antes (era 1,1 GB) e o envio mais rápido.
LARGURA_FINAL_LONGO = 1920
ALTURA_FINAL_LONGO = 1080
TAXA_LONGO = ["-b:v", "10M", "-maxrate", "14M", "-bufsize", "20M"]
# No longo a marca fica embaixo, à direita: em cima, à direita, ela tampava a câmera do streamer
MARCA_LONGO = 84
MARGEM_MARCA_LONGO = 20
VOLUME_JOGO_NA_ABERTURA = 0.25  # A montagem de abertura continua com o som dela, baixinho, sob o narrador
DURACAO_CARTAO_S = 4.0
# A faixa "CURTA E SE INSCREVA" do fim do longo fica acima da marca e do @, que estão embaixo, à direita.
# Regressão de 26/11: na altura antiga (600) a faixa do canal RP, mais larga, passava por cima do @VielaViceRP_GTA6.
Y_CHAMADA_LONGO = 470
VOLUME_ALVO_DO_TRECHO = -16.0  # Cada vídeo do Top chega no mesmo volume antes da mixagem final
GANHO_MAXIMO_DO_TRECHO = 12.0
ARO_MARCA = 6  # Aro claro com contorno escuro: a marca aparece sobre qualquer imagem da live
# A Twitch muda de resolução no meio da live. Sem isto o FFmpeg reinicia a edição e perde a contagem de quadros.
ENTRADA_ESTAVEL = ["-reinit_filter:v", "0"]
IMAGEM_ESTAVEL = "scale=-2:720:flags=lanczos"


async def gerar_audio_tts(texto: str, output_path: Path, voz: str = "pt-BR-AntonioNeural", rate: str = "+0%"):
    """Gera narração via Edge-TTS sem sobrepor o áudio do streamer."""
    communicate = edge_tts.Communicate(texto, voz, rate=rate)
    await communicate.save(str(output_path))


def _gerar_tts_com_retentativa(texto: str, destino: Path, rate: str = "+0%") -> Path:
    """O serviço de voz é online: instabilidades curtas não devem perder o corte."""
    ultimo_erro = None
    for tentativa in range(TENTATIVAS_TTS):
        try:
            asyncio.run(gerar_audio_tts(texto, destino, rate=rate))
            return destino
        except Exception as e:
            ultimo_erro = e
            time.sleep(2 * (tentativa + 1))
    raise ConnectionError(f"Narração indisponível no edge-tts: {ultimo_erro}")


def entregar(pronto: Path, destino: Path):
    """
    Leva o vídeo pronto da pasta de trabalho para a de exportação. As duas podem estar em discos diferentes
    (o trabalho pesado fica no SSD e os vídeos prontos no HD): aí ele é copiado para um nome provisório ao lado
    do destino e só então ganha o nome final, para a Diretoria nunca ver um vídeo pela metade.
    Regressão: a troca direta de nome do SSD (D:) para o HD (C:) falhava com WinError 17 e o Short se perdia (25/11).
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(pronto, destino)
        return
    except OSError as e:
        if getattr(e, "winerror", None) != 17 and e.errno != errno.EXDEV:
            raise
    provisorio = destino.with_name(destino.name + ".parcial")
    try:
        shutil.copyfile(pronto, provisorio)
        os.replace(provisorio, destino)
    finally:
        provisorio.unlink(missing_ok=True)
    pronto.unlink(missing_ok=True)


def _texto_da_abertura(streamer: str, texto: str = None) -> str:
    return texto or f"Olha o que rolou no GTA 6 com {edicao.nome_falado(streamer)}!"


def criar_narração_intro(streamer: str, output_audio: Path, texto: str = None) -> Path:
    """Cria a narração de abertura: a do roteiro do canal ou, sem roteiro, a frase padrão."""
    if texto:
        return _gerar_tts_com_retentativa(texto, output_audio, rate=VELOCIDADE_ROTEIRO)
    return _gerar_tts_com_retentativa(_texto_da_abertura(streamer), output_audio, rate="+20%")


def garantir_audio_cta(cta_path: Path = None):
    """Garante que o áudio de CTA padrão exista na pasta de exportação."""
    alvo = cta_path or CTA_AUDIO
    if not alvo.exists():
        alvo.parent.mkdir(parents=True, exist_ok=True)
        _gerar_tts_com_retentativa(TEXTO_CTA, alvo, rate="+15%")


def obter_duracao_audio(audio_path: Path) -> float:
    """Mede duração exata do arquivo de mídia via FFprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path)
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(res.stdout.strip())
    except Exception:
        return 4.0


def _saida_intermediaria() -> list:
    return [
        "-r", str(VIDEO_SPECS["fps"]),
        "-c:v", VIDEO_SPECS["codec_v"], "-pix_fmt", VIDEO_SPECS["pix_fmt"],
        "-preset", PRESET_INTERMEDIARIO, "-crf", CRF_INTERMEDIARIO,
        "-c:a", VIDEO_SPECS["codec_a"], "-ar", "44100", "-ac", "2", "-b:a", VIDEO_SPECS["bitrate_a"],
    ]


def _amostras(quadros: int) -> int:
    """Quantidade de amostras de áudio que cabe exatamente em uma quantidade de quadros."""
    return int(round(quadros * TAXA_AUDIO / VIDEO_SPECS["fps"]))


def _quadros_dos_trechos(trechos: list, base: float) -> list:
    fps = VIDEO_SPECS["fps"]
    return [(int(round((ini - base) * fps)), int(round((fim - base) * fps))) for ini, fim in trechos]


def _expressao_quadros(quadros: list) -> str:
    return "+".join(f"between(n,{ini},{fim - 1})" for ini, fim in quadros)


def _expressao_zoom(batidas) -> str:
    """Zoom de cada quadro a partir das batidas (início, fim, zoom): o enquadramento muda a cada 2 ou 3 segundos."""
    por_nivel = {}
    for ini, fim, zoom in batidas:
        if fim > ini and abs(zoom - 1.0) > 1e-6:
            por_nivel.setdefault(round(zoom - 1.0, 3), []).append(f"between(on,{ini},{fim - 1})")
    termos = [f"{extra}*({'+'.join(faixas)})" for extra, faixas in sorted(por_nivel.items())]
    return "1+" + "+".join(termos) if termos else "1"


def _filtro_layout(zoom: str, ampliar: bool = False) -> str:
    """
    Fundo desfocado e o jogo grande e nítido (recorte 4:5 do centro), a partir das entradas [b0] e [f0].
    "ampliar" prepara a imagem em tamanho dobrado: a aproximação lenta fica suave, sem tremer.
    """
    fps = VIDEO_SPECS["fps"]
    preparo = f"scale={1080 * 2}:{ALTURA_GAMEPLAY * 2}:flags=lanczos," if ampliar else ""
    return (
        "[b0]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=10:2,"
        "scale=1080:1920,eq=brightness=-0.18:saturation=1.2[fundo];"
        f"[f0]crop='min(iw,ih*4/5)':'min(ih,iw*5/4)',{preparo}"
        f"zoompan=z='{zoom}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:"
        f"s=1080x{ALTURA_GAMEPLAY}:fps={fps},unsharp=5:5:0.6[frente];"
        f"[fundo][frente]overlay=0:{TOPO_GAMEPLAY},setsar=1,format=yuv420p"
    )


@functools.lru_cache(maxsize=64)
def _fonte_medida(tamanho: int):
    try:
        from PIL import ImageFont
        return ImageFont.truetype(str(FONTE_TITULO), tamanho)
    except (ImportError, OSError):
        return None


def _medidor(tamanho: int):
    """Mede uma linha em pixels, na fonte dos títulos e com o texto que o FFmpeg vai desenhar."""
    fonte = _fonte_medida(tamanho)
    if fonte is None:
        return lambda texto: len(limpar_texto_filtro(texto)) * tamanho * 0.75
    return lambda texto: fonte.getlength(limpar_texto_filtro(texto))


def _linhas_do_titulo(texto: str) -> tuple:
    """A maior letra em que o título cabe inteiro em até 2 linhas equilibradas. Devolve (linhas, tamanho)."""
    for tamanho in FONTES_TITULO:
        linhas = edicao.quebrar_linhas(texto, max_chars=LARGURA_TITULO, max_linhas=2, medir=_medidor(tamanho))
        if " ".join(linhas) == " ".join(texto.split()):
            return linhas, tamanho
    menor = FONTES_TITULO[-1]
    return edicao.quebrar_linhas(texto, max_chars=LARGURA_TITULO, max_linhas=2, medir=_medidor(menor)), menor


def _passo_do_titulo(tamanho: int) -> int:
    return round(tamanho * 1.2) + 2 * BORDA_TITULO + 4


def _filtros_titulo(texto: str, quando: str = "", caixa: str = "black@0.78") -> list:
    """Título no alto da tela. "quando" limita o tempo em que ele aparece (expressão do FFmpeg)."""
    linhas, tamanho = _linhas_do_titulo(texto)
    passo = _passo_do_titulo(tamanho)
    habilitar = f":enable='{quando}'" if quando else ""
    return [
        filtro_texto(
            linha,
            f"fontcolor=white:fontsize={tamanho}:box=1:boxcolor={caixa}:boxborderw={BORDA_TITULO}:"
            f"x=(w-text_w)/2:y={Y_TITULO + indice * passo}{habilitar}",
            fonte=FONTE_TITULO,
        )
        for indice, linha in enumerate(linhas)
    ]


def _fim_do_titulo(texto: str) -> int:
    linhas, tamanho = _linhas_do_titulo(texto)
    return Y_TITULO + _passo_do_titulo(tamanho) * len(linhas)


def _linhas_do_narrador(texto: str) -> tuple:
    """
    A fala inteira do narrador em até 6 linhas, com a maior letra que couber. Devolve (linhas, tamanho).
    Regressão de 26/11: com letra fixa e no máximo 5 linhas, a abertura do Short do alanzoka saiu cortada
    em "...NO CHINELO DO".
    """
    for tamanho in FONTES_NARRADOR:
        linhas = edicao.quebrar_linhas(texto, max_chars=LARGURA_NARRADOR, max_linhas=6, medir=_medidor(tamanho))
        if " ".join(linhas) == " ".join(texto.split()):
            return linhas, tamanho
    menor = FONTES_NARRADOR[-1]
    return edicao.quebrar_linhas(texto, max_chars=LARGURA_NARRADOR, max_linhas=10, medir=_medidor(menor)), menor


def _legenda_do_narrador(texto: str) -> list:
    """A fala do narrador escrita em amarelo, no lugar da legenda: boa parte do público assiste sem som."""
    linhas, tamanho = _linhas_do_narrador(str(texto or "").upper())
    passo = round(tamanho * 1.2) + 2 * 12 + 4
    topo = BASE_LEGENDA - passo * len(linhas)
    filtros = [
        filtro_texto(
            linha,
            f"fontcolor=black:fontsize={tamanho}:box=1:boxcolor=0xFACC15:boxborderw=12:"
            f"x=(w-text_w)/2:y={topo + passo * indice}",
            fonte=FONTE_TITULO,
        )
        for indice, linha in enumerate(linhas)
    ]
    return filtros or ["null"]


def _filtro_marca(entrada: str, lado: int, rotulo: str) -> str:
    """Logo redondo do canal com aro branco e contorno escuro, para ficar visível em cena clara ou escura."""
    total = lado + 2 * ARO_MARCA
    meio = total / 2
    distancia = f"hypot(X-{meio},Y-{meio})"

    def canal(cor):
        return f"if(gt({distancia},{lado / 2}),if(gt({distancia},{meio - 2}),25,250),{cor}(X,Y))"

    return (
        f"{entrada}scale={lado}:{lado},format=rgba,pad={total}:{total}:{ARO_MARCA}:{ARO_MARCA}:color=white,"
        f"geq=r='{canal('r')}':g='{canal('g')}':b='{canal('b')}':a='255*lte({distancia},{meio})'[{rotulo}]"
    )


def _filtro_audio_cortes(quadros: list, rotulo: str = "a", entrada: str = "[0:a]", normalizar: bool = True) -> str:
    """Corta o som nas mesmas fronteiras da imagem, amostra por amostra, sem estalos na emenda."""
    fps = VIDEO_SPECS["fps"]
    total = _amostras(sum(fim - ini for ini, fim in quadros))
    ramos = "".join(f"[r{i}]" for i in range(len(quadros)))
    partes = [f"{entrada}aresample={TAXA_AUDIO}:async=1:first_pts=0,{FORMATO_AUDIO},asplit={len(quadros)}{ramos};"]
    for i, (ini, fim) in enumerate(quadros):
        saida_fade = max(0.0, (fim - ini) / fps - FADE_CORTE_S)
        partes.append(
            f"[r{i}]atrim=start_sample={_amostras(ini)}:end_sample={_amostras(fim)},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={FADE_CORTE_S}:curve=tri,afade=t=out:st={saida_fade:.4f}:d={FADE_CORTE_S}:curve=tri[c{i}];"
        )
    entradas = "".join(f"[c{i}]" for i in range(len(quadros)))
    tratamento = f"{NORMALIZAR_VOZ}," if normalizar else ""
    partes.append(
        f"{entradas}concat=n={len(quadros)}:v=0:a=1,{tratamento}"
        f"apad=whole_len={total},atrim=end_sample={total},asetpts=N/SR/TB[{rotulo}]"
    )
    return "".join(partes)


def _filtro_bipes(entrada: str, bipes, amostras: int, rotulo: str) -> str:
    """
    O palavrão vira bipe: o som original some naquele instante e entra o tom de censura no lugar.
    A troca acontece amostra por amostra, com rampas de 8 ms, para não estalar na entrada nem na saída do bipe.
    """
    if not bipes:
        return f"{entrada}anull[{rotulo}];"
    rampa = 0.008
    # Dois palavrões colados somariam o bipe duas vezes: o envelope nunca passa de 1
    envelope = "clip(" + "+".join(f"clip(min((t-{ini:.3f})/{rampa},({fim:.3f}-t)/{rampa}),0,1)" for ini, fim in bipes) + ",0,1)"
    canal = f"val({{c}})*(1-({envelope}))+{VOLUME_BIPE}*sin(2*PI*1000*t)*({envelope})"
    return f"{entrada}aeval=exprs='{canal.format(c=0)}|{canal.format(c=1)}':channel_layout=stereo[{rotulo}];"


def _renderizar_conteudo(video_original: Path, base: float, duracao_fonte: float, quadros: list, abertura_forte,
                         legenda: Path, zoom: str, bipes, partes: list, saidas: list):
    """
    Monta numa só passada a abertura forte e a fala do streamer no layout vertical, com legenda, zoom e bipes,
    e entrega cada parte (as entradas do narrador ficam entre elas) num arquivo com o número exato de quadros.
    O som das duas é normalizado junto, para a abertura e o resto terem o mesmo volume.
    """
    fps = VIDEO_SPECS["fps"]
    entradas, cadeias, imagens, sons = [], [], [], []
    if abertura_forte:
        inicio, fim = abertura_forte
        quadros_forte = int(round((fim - inicio) * fps))
        amostras_forte = _amostras(quadros_forte)
        entradas += [*ENTRADA_ESTAVEL, "-ss", f"{inicio:.3f}", "-t", f"{quadros_forte / fps + 0.5:.3f}", "-i", str(video_original)]
        cadeias.append(
            f"[0:v]{IMAGEM_ESTAVEL},fps={fps}:start_time=0,trim=end_frame={quadros_forte},setpts=N/{fps}/TB[vforte];"
            f"[0:a]aresample={TAXA_AUDIO}:async=1:first_pts=0,{FORMATO_AUDIO},"
            f"apad=whole_len={amostras_forte},atrim=end_sample={amostras_forte},asetpts=N/SR/TB[aforte];"
        )
        imagens.append("[vforte]")
        sons.append("[aforte]")
    indice = len(imagens)
    entradas += [*ENTRADA_ESTAVEL, "-ss", f"{base:.3f}", "-t", f"{duracao_fonte:.3f}", "-i", str(video_original)]
    cadeias.append(
        f"[{indice}:v]{IMAGEM_ESTAVEL},fps={fps}:start_time=0,select='{_expressao_quadros(quadros)}',"
        f"setpts=N/{fps}/TB[vfala];"
        f"{_filtro_audio_cortes(quadros, rotulo='afala', entrada=f'[{indice}:a]', normalizar=False)};"
    )
    imagens.append("[vfala]")
    sons.append("[afala]")

    total = partes[-1][1]
    amostras = _amostras(total)
    n = len(partes)
    cadeias.append(
        f"{''.join(imagens)}concat=n={len(imagens)}:v=1:a=0,split=2[b0][f0];"
        f"{_filtro_layout(zoom)},{filtro_legendas(legenda)},split={n}{''.join(f'[pv{i}]' for i in range(n))};"
        f"{''.join(sons)}concat=n={len(sons)}:v=0:a=1,{NORMALIZAR_VOZ},{FORMATO_AUDIO}[normal];"
        f"{_filtro_bipes('[normal]', bipes, amostras, 'limpo')}"
        f"[limpo]apad=whole_len={amostras},atrim=end_sample={amostras},asplit={n}{''.join(f'[pa{i}]' for i in range(n))};"
    )
    mapas = []
    for i, ((ini, fim), saida) in enumerate(zip(partes, saidas)):
        cadeias.append(
            f"[pv{i}]trim=start_frame={ini}:end_frame={fim},setpts=N/{fps}/TB[ov{i}];"
            f"[pa{i}]atrim=start_sample={_amostras(ini)}:end_sample={_amostras(fim)},asetpts=N/SR/TB[oa{i}];"
        )
        mapas += ["-map", f"[ov{i}]", "-map", f"[oa{i}]", "-frames:v", str(fim - ini), *_saida_intermediaria(), str(saida)]
    executar_ffmpeg(["-y", *entradas, "-filter_complex", "".join(cadeias).rstrip(";"), *mapas], etapa="legendas")


def _audio_do_narrador(voz: str, indice_whoosh, amostras: int, atraso_voz: int = 0, whoosh_em: int = 0) -> str:
    """
    Voz do narrador no volume padrão, com o whoosh de transição quando houver, no tamanho exato da parte.
    Os tempos do som são refeitos depois da mistura: o whoosh logo no começo bagunçava esses tempos e a fala
    inteira do narrador sumia do vídeo (regressão do Short de prova de 25/11).
    """
    cadeia = f"{voz}{NORMALIZAR_VOZ},adelay={atraso_voz}S:all=1,apad=whole_len={amostras},atrim=end_sample={amostras}"
    if indice_whoosh is None:
        return f"{cadeia},asetpts=N/SR/TB,{FORMATO_AUDIO}[a]"
    return (
        f"{cadeia}[voz];[{indice_whoosh}:a]aresample={TAXA_AUDIO},aformat=channel_layouts=stereo,"
        f"volume={VOLUME_WHOOSH},adelay={whoosh_em}S:all=1[efeito];"
        f"[voz][efeito]amix=inputs=2:duration=first:normalize=0,asetpts=N/SR/TB,{FORMATO_AUDIO}[a]"
    )


def _renderizar_pausa(video_original: Path, instante: float, zoom_inicial: float, voz: Path, quadros: int, texto: str,
                      saida: Path, quadro_png: Path, whoosh: bool = True, escurecer: bool = True):
    """
    Entrada do narrador: a imagem para no quadro em que o streamer parou de falar, aproxima devagar e escurece
    um pouco enquanto o narrador comenta, com a fala dele escrita na tela. Nenhuma fala do streamer é coberta.
    """
    fps = VIDEO_SPECS["fps"]
    amostras = _amostras(quadros)
    executar_ffmpeg(["-y", "-ss", f"{max(0.0, instante):.3f}", "-i", str(video_original), "-frames:v", "1",
                     "-vf", IMAGEM_ESTAVEL, "-update", "1", str(quadro_png)], etapa="quadro_parado")
    entradas = ["-loop", "1", "-framerate", str(fps), "-i", str(quadro_png), "-i", str(voz)]
    indice_whoosh = None
    if whoosh and WHOOSH_PATH.exists():
        entradas += ["-i", str(WHOOSH_PATH)]
        indice_whoosh = 2
    escuro = ",eq=brightness=-0.05" if escurecer else ""
    zoom = f"{zoom_inicial:.3f}+{EMPURRAO_NA_PAUSA}*on/{quadros}"
    imagem = (f"[0:v]split=2[b0][f0];{_filtro_layout(zoom, ampliar=True)}{escuro},"
              f"{','.join(_legenda_do_narrador(texto))}[v];")
    audio = _audio_do_narrador("[1:a]", indice_whoosh, amostras, atraso_voz=_amostras(round(RESPIRO_ANTES_DA_FALA_S * fps)))
    executar_ffmpeg([
        "-y", *entradas, "-filter_complex", f"{imagem}{audio}", "-map", "[v]", "-map", "[a]", "-frames:v", str(quadros),
        *_saida_intermediaria(), str(saida),
    ], etapa="narrador")


def _renderizar_intro(video_original: Path, inicio_imagem, instante_parado: float, narracao: Path, quadros: int,
                      texto: str, saida: Path, quadro_png: Path, whoosh_no_inicio: bool = False):
    """
    O narrador apresenta a história sobre o jogo que vem logo antes do corte (sem a voz do streamer por baixo),
    com a fala escrita na tela. Sem esse trecho livre, a imagem fica parada no primeiro quadro do corte.
    """
    if inicio_imagem is None:
        _renderizar_pausa(video_original, instante_parado, 1.0, narracao, quadros, texto, saida, quadro_png,
                          whoosh=whoosh_no_inicio, escurecer=False)
        return
    fps = VIDEO_SPECS["fps"]
    amostras = _amostras(quadros)
    entradas = [*ENTRADA_ESTAVEL, "-ss", f"{inicio_imagem:.3f}", "-t", f"{quadros / fps + 0.5:.3f}", "-i", str(video_original),
                "-i", str(narracao)]
    indice_whoosh = None
    if WHOOSH_PATH.exists():
        entradas += ["-i", str(WHOOSH_PATH)]
        indice_whoosh = 2
    imagem = (
        f"[0:v]{IMAGEM_ESTAVEL},fps={fps}:start_time=0,trim=end_frame={quadros},setpts=N/{fps}/TB,split=2[b0][f0];"
        f"{_filtro_layout(f'1+0.05*on/{quadros}', ampliar=True)},{','.join(_legenda_do_narrador(texto))}[v];"
    )
    # Depois da abertura forte o whoosh marca a virada; sem ela, ele leva o público para dentro do corte
    whoosh_em = 0 if whoosh_no_inicio else _amostras(max(0, quadros - int(0.35 * fps)))
    audio = _audio_do_narrador("[1:a]", indice_whoosh, amostras, whoosh_em=whoosh_em)
    executar_ffmpeg([
        "-y", *entradas, "-filter_complex", f"{imagem}{audio}", "-map", "[v]", "-map", "[a]", "-frames:v", str(quadros),
        *_saida_intermediaria(), str(saida),
    ], etapa="vinheta")


def _codificador_final(acelerado: bool, taxa: list = None) -> list:
    """
    Na placa Intel, a qualidade 12 equivale à do processador e leva cerca de metade do tempo.
    "taxa" limita os bits por segundo (vídeo longo): o arquivo fica no tamanho que o YouTube recomenda.
    """
    if acelerado:
        qualidade = list(taxa) if taxa else ["-global_quality", QUALIDADE_QUICK_SYNC]
        return ["-c:v", "h264_qsv", "-preset", "veryslow", *qualidade, "-pix_fmt", "nv12"]
    # No processador a qualidade continua pelo CRF, só com o teto de taxa ("-maxrate" e "-bufsize")
    limite = [opcao for i, opcao in enumerate(taxa or ()) if i >= 2]
    return ["-c:v", VIDEO_SPECS["codec_v"], "-pix_fmt", VIDEO_SPECS["pix_fmt"], "-preset", PRESET_FINAL, "-crf", CRF_FINAL,
            *limite]


def _codificar(entrada_e_filtros: list, saida_final: list, etapa: str, duracao_s: float = 60.0, taxa: list = None):
    """
    Usa a placa Intel quando possível e refaz no processador se ela falhar.
    O tempo limite acompanha a duração do vídeo: a placa travada é percebida cedo e o processador,
    bem mais lento, ganha tempo para terminar um vídeo longo.
    """
    acelerado = quick_sync_disponivel()
    limite_placa = int(max(600, duracao_s * FOLGA_PLACA))
    limite_processador = int(max(1800, duracao_s * FOLGA_PROCESSADOR))
    try:
        executar_ffmpeg([*entrada_e_filtros, *_codificador_final(acelerado, taxa), *saida_final], etapa=etapa,
                        timeout=limite_placa if acelerado else limite_processador)
    except FFmpegError as erro:
        if not acelerado:
            raise
        log_terminal(f"[EDITOR] Placa Intel falhou, refazendo no processador: {erro.detalhe}")
        executar_ffmpeg([*entrada_e_filtros, *_codificador_final(False, taxa), *saida_final], etapa=etapa,
                        timeout=limite_processador)


def _renderizar_final(pecas: list, saida: Path, gancho: str = "", streamer: str = "", modo: str = "historia",
                      fim_abertura_s: float = 0.0, inicio_fecho_s: float = None):
    """
    Junta as partes do Short numa só linha do tempo, na ordem de "pecas" ((arquivo, quadros)), e aplica o que
    fica por cima do vídeo inteiro: a marca com o @ certo do canal, o título, o nome do criador na abertura e,
    no fecho, o convite para se inscrever no canal certo. O som final nunca passa do teto do limitador.
    """
    fps = VIDEO_SPECS["fps"]
    perfil = MODOS.get(modo, MODOS["historia"])
    quadros_total = sum(quadros for _, quadros in pecas)
    total_amostras = _amostras(quadros_total)
    inicio_fecho_s = quadros_total / fps if inicio_fecho_s is None else inicio_fecho_s
    entradas, cadeias, pares = [], [], []
    for i, (arquivo, quadros) in enumerate(pecas):
        amostras = _amostras(quadros)
        entradas += ["-i", str(arquivo)]
        # Uma rampa de 6 ms em cada emenda: sem ela o som estalava na troca de parte e o estalo passava de 0 dB
        saida_rampa = max(0.0, quadros / fps - FADE_CORTE_S)
        cadeias.append(
            f"[{i}:v]trim=end_frame={quadros},setpts=N/{fps}/TB[v{i}];"
            f"[{i}:a]aresample={TAXA_AUDIO},{FORMATO_AUDIO},apad=whole_len={amostras},atrim=end_sample={amostras},"
            f"asetpts=N/SR/TB,afade=t=in:d={FADE_CORTE_S}:curve=tri,"
            f"afade=t=out:st={saida_rampa:.4f}:d={FADE_CORTE_S}:curve=tri[a{i}];"
        )
        pares.append(f"[v{i}][a{i}]")
    indice_marca = len(pecas)
    entradas += ["-loop", "1", "-i", str(MARCA_PATH)]

    lado = MARCA_SHORT + 2 * ARO_MARCA
    textos = [filtro_texto(
        perfil["arroba"],
        f"fontcolor=white:fontsize=26:borderw=3:bordercolor=black:x=w-text_w-{MARGEM_MARCA_SHORT}:y={Y_MARCA_SHORT + lado + 6}",
        fonte=FONTE_TITULO,
    )]
    if gancho:
        textos += _filtros_titulo(gancho, quando=f"lt(t,{inicio_fecho_s:.3f})")
    if streamer and fim_abertura_s > 0:
        y_nome = (_fim_do_titulo(gancho) if gancho else Y_TITULO) + 14
        textos.append(filtro_texto(
            edicao.nome_falado(streamer).upper(),
            f"fontcolor=black:fontsize=46:box=1:boxcolor=0xFACC15:boxborderw=14:x=(w-text_w)/2:y={y_nome}:"
            f"enable='lt(t,{fim_abertura_s:.3f})'",
            fonte=FONTE_TITULO,
        ))
    if inicio_fecho_s < quadros_total / fps:
        textos += _filtros_titulo(f"INSCREVA-SE NO {perfil['canal'].upper()}", quando=f"gte(t,{inicio_fecho_s:.3f})",
                                  caixa="0xDC2626")
    entrada_e_filtros = [
        *entradas,
        "-filter_complex", (
            "".join(cadeias) + f"{''.join(pares)}concat=n={len(pecas)}:v=1:a=1[video][audio];"
            f"{_filtro_marca(f'[{indice_marca}:v]', MARCA_SHORT, 'logo')};"
            f"[video][logo]overlay=x=W-w-{MARGEM_MARCA_SHORT}:y={Y_MARCA_SHORT}:format=auto:shortest=1,"
            f"{','.join(textos)},format=yuv420p[v];"
            f"[audio]{GANHO_FINAL_SHORT},{LIMITADOR},{FORMATO_AUDIO},apad=whole_len={total_amostras},atrim=end_sample={total_amostras}[a]"
        ),
        "-map", "[v]", "-map", "[a]", "-frames:v", str(quadros_total),
        "-r", str(fps),
    ]
    saida_final = ["-c:a", VIDEO_SPECS["codec_a"], "-b:a", VIDEO_SPECS["bitrate_a"], "-movflags", "+faststart", str(saida), "-y"]
    _codificar(entrada_e_filtros, saida_final, etapa="final", duracao_s=quadros_total / fps)


def _inicio_da_abertura(trechos: list, duracao: float, bloqueios) -> float:
    """Usa o jogo logo antes do corte na abertura, desde que exista e não seja tela preta."""
    inicio = trechos[0][0] - duracao - 0.1
    if inicio < 0 or any(inicio < b_fim and trechos[0][0] > b_ini for b_ini, b_fim in bloqueios):
        return None
    return inicio


def criar_narracao_longo(streamer: str, parte: int, output_audio: Path) -> Path:
    """Cria a abertura narrada do vídeo longo."""
    texto = f"Os melhores momentos de {edicao.nome_falado(streamer)} no GTA 6, parte {parte}!"
    return _gerar_tts_com_retentativa(texto, output_audio, rate="+10%")


def _legendas_da_narracao(capitulos: list) -> list:
    """
    A fala do narrador aparece escrita na tela: boa parte do público assiste sem som.
    Linhas de até 40 letras, centralizadas, para não chegar na marca e no @ do canal, à direita.
    """
    filtros = []
    for ini, fim, _, texto in capitulos:
        linhas = edicao.quebrar_linhas(texto, max_chars=40, max_linhas=4)
        topo = 690 - 44 * len(linhas)
        for posicao, linha in enumerate(linhas):
            filtros.append(filtro_texto(
                linha,
                f"fontcolor=white:fontsize=30:box=1:boxcolor=black@0.72:boxborderw=10:x=(w-text_w)/2:"
                f"y={topo + 44 * posicao}:enable='between(t,{ini:.3f},{fim:.3f})'",
                fonte=FONTE_TITULO,
            ))
    return filtros


def _creditos_na_tela(creditos) -> list:
    """
    O nome do criador de cada trecho fica no alto, no meio da tela, enquanto o trecho passa.
    No canto de cima ele tampava a câmera do streamer (crítica de 25/11).
    """
    return [
        filtro_texto(
            f"VÍDEO DE {edicao.nome_falado(nome).upper()}",
            f"fontcolor=white:fontsize=24:box=1:boxcolor=black@0.65:boxborderw=10:x=(w-text_w)/2:y=14:"
            f"enable='between(t,{ini:.3f},{fim:.3f})'",
            fonte=FONTE_TITULO,
        )
        for ini, fim, nome in creditos
    ]


def _cartoes_do_longo(cartoes) -> list:
    """
    Cartão de cada posição do Top no começo do capítulo: o número grande e o nome do criador no centro da tela,
    longe dos cantos, onde ficam a câmera do streamer, o minimapa e a marca do canal.
    """
    filtros = []
    for inicio, posicao, nome in cartoes:
        quando = f"enable='between(t,{inicio:.3f},{inicio + DURACAO_CARTAO_S:.3f})'"
        filtros.append(filtro_texto(
            f"{posicao}º LUGAR",
            f"fontcolor=black:fontsize=88:box=1:boxcolor=0xFACC15:boxborderw=18:x=(w-text_w)/2:y=(h/2)-120:{quando}",
            fonte=FONTE_TITULO,
        ))
        filtros.append(filtro_texto(
            edicao.nome_falado(nome).upper(),
            f"fontcolor=white:fontsize=48:box=1:boxcolor=black@0.8:boxborderw=14:x=(w-text_w)/2:y=(h/2)+20:{quando}",
            fonte=FONTE_TITULO,
        ))
    return filtros


def _textos_do_longo(streamer: str, parte: int, fim_intro: float, inicio_cta: float, legendas=(),
                     titulo_tela: str = None, subtitulo_tela: str = None, creditos=(), modo: str = "historia",
                     cartoes=()) -> str:
    perfil = MODOS.get(modo, MODOS["historia"])
    lado = MARCA_LONGO + 2 * ARO_MARCA
    titulo_tela = titulo_tela or "MELHORES MOMENTOS"
    subtitulo_tela = subtitulo_tela or f"{edicao.nome_falado(streamer).upper()} - PARTE {parte}"
    chamada = f"CURTA E SE INSCREVA NO {perfil['canal'].upper()}!"
    textos = [
        # O @ fica logo acima da marca, os dois embaixo, à direita, sem encostar na fala escrita do narrador
        filtro_texto(perfil["arroba"], f"fontcolor=white:fontsize=24:borderw=3:bordercolor=black:"
                                       f"x=w-{MARGEM_MARCA_LONGO}-text_w:y=h-{MARGEM_MARCA_LONGO + lado + 8}-text_h",
                     fonte=FONTE_TITULO),
        filtro_texto(titulo_tela, f"fontcolor=white:fontsize=64:box=1:boxcolor=black@0.78:boxborderw=18:x=(w-text_w)/2:y=250:enable='lt(t,{fim_intro:.3f})'", fonte=FONTE_TITULO),
        filtro_texto(subtitulo_tela, f"fontcolor=black:fontsize=42:box=1:boxcolor=0xFACC15:boxborderw=14:x=(w-text_w)/2:y=370:enable='lt(t,{fim_intro:.3f})'", fonte=FONTE_TITULO),
        filtro_texto(chamada, f"fontcolor=white:fontsize=44:box=1:boxcolor=0xDC2626:boxborderw=16:x=(w-text_w)/2:y={Y_CHAMADA_LONGO}:enable='gte(t,{inicio_cta:.3f})'", fonte=FONTE_TITULO),
    ]
    textos.extend(_creditos_na_tela(creditos))
    textos.extend(_cartoes_do_longo(cartoes))
    textos.extend(legendas)
    return ",".join(textos)


def _ganho_do_trecho(arquivo: Path, inicio: float, fim: float) -> float:
    """
    Quantos dB o som de um vídeo do Top precisa subir ou descer para chegar ao volume dos outros.
    Regressão de 25/11: o 1º lugar (alanzoka) saiu uns 7 dB mais baixo que o resto do Top.
    """
    try:
        relatorio = executar_ffmpeg(["-ss", f"{inicio:.3f}", "-t", f"{max(0.5, fim - inicio):.3f}", "-i", str(arquivo),
                                     "-vn", "-af", "ebur128", "-f", "null", "-"], etapa="volume_do_trecho", timeout=300)
    except FFmpegError:
        return 0.0
    medida = re.search(r"I:\s+(-?[\d.]+) LUFS", relatorio[relatorio.rfind("Summary:"):])
    if not medida or float(medida.group(1)) <= -69.0:
        return 0.0
    return max(-GANHO_MAXIMO_DO_TRECHO, min(GANHO_MAXIMO_DO_TRECHO, VOLUME_ALVO_DO_TRECHO - float(medida.group(1))))


def montar_compilacao(trechos: list, saida: Path) -> tuple:
    """
    Junta, na ordem, um trecho de cada vídeo viral num só arquivo 1280x720 a 30 quadros.
    Imagem e som de cada trecho são cortados juntos, em quadros inteiros, para a fala não sair da boca.
    O som de cada vídeo é levado ao mesmo volume (medido no trecho mais longo dele) antes de juntar.
    "trechos" traz (arquivo, início, fim). Devolve (instante em que cada trecho começa, duração total).
    """
    if not trechos:
        raise FFmpegError("compilacao", "sem_trechos", "nenhum trecho para montar o vídeo longo.")
    fps = VIDEO_SPECS["fps"]
    maiores = {}
    for arquivo, ini, fim in trechos:
        if fim - ini > maiores.get(str(arquivo), (0.0, 0.0, -1.0))[2]:
            maiores[str(arquivo)] = (ini, fim, fim - ini)
    ganhos = {chave: _ganho_do_trecho(Path(chave), ini, fim) for chave, (ini, fim, _) in maiores.items()}
    entradas, filtros, pares, inicios = [], [], [], []
    posicao = 0
    for i, (arquivo, ini, fim) in enumerate(trechos):
        quadros = max(1, int(round((fim - ini) * fps)))
        amostras = _amostras(quadros)
        entradas += [*ENTRADA_ESTAVEL, "-ss", f"{ini:.3f}", "-t", f"{quadros / fps + 0.5:.3f}", "-i", str(arquivo)]
        filtros.append(
            f"[{i}:v]{IMAGEM_ESTAVEL},fps={fps}:start_time=0,trim=end_frame={quadros},setpts=N/{fps}/TB,"
            f"scale={LARGURA_LONGO}:{ALTURA_LONGO}:force_original_aspect_ratio=decrease,"
            f"pad={LARGURA_LONGO}:{ALTURA_LONGO}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{i}];"
            f"[{i}:a]asetpts=PTS-STARTPTS,aresample={TAXA_AUDIO},{FORMATO_AUDIO},volume={ganhos[str(arquivo)]:.2f}dB,"
            f"apad=whole_len={amostras},atrim=end_sample={amostras}[a{i}];"
        )
        pares.append(f"[v{i}][a{i}]")
        inicios.append(round(posicao / fps, 3))
        posicao += quadros
    filtro = "".join(filtros) + f"{''.join(pares)}concat=n={len(trechos)}:v=1:a=1[v][a]"
    executar_ffmpeg([
        *entradas, "-filter_complex", filtro, "-map", "[v]", "-map", "[a]", "-frames:v", str(posicao),
        *_saida_intermediaria(), str(saida), "-y"
    ], etapa="compilacao", timeout=int(max(900, posicao / fps * FOLGA_PROCESSADOR)))
    return inicios, round(posicao / fps, 3)


def renderizar_longo(
    video_original: Path,
    inicio: float,
    duracao: float,
    streamer: str,
    parte: int,
    output_final: Path,
    bloqueios=(),
    abertura: str = None,
    narracoes=(),
    titulo_tela: str = None,
    subtitulo_tela: str = None,
    creditos=(),
    modo: str = "historia",
    cartoes=()
) -> Path:
    """
    Produz um vídeo longo horizontal, em uma única passada para manter fala e imagem juntas.
    A abertura é narrada com o som do jogo baixinho; cada capítulo do roteiro ganha uma narração
    com o jogo mais baixo; o final traz a chamada para o canal ("modo" diz qual: o @ e o nome são dele).
    "creditos" traz (início, fim, criador) para o nome de quem fez cada trecho aparecer na tela e
    "cartoes" traz (início, posição, criador) para o cartão "5º LUGAR" de cada capítulo, com whoosh.
    Montado em 720p, sai em 1080p com a taxa limitada.
    """
    garantir_audio_cta()
    fps = VIDEO_SPECS["fps"]
    temp_dir = VIDEO_BRUTO_DIR
    temp_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time() * 1000)
    narracao = temp_dir / f"longo_intro_{ts}.mp3"
    final_tmp = temp_dir / f"longo_{ts}.mp4"
    arquivos_capitulos = []

    try:
        trechos = edicao.alinhar_trechos_aos_quadros(edicao.trechos_sem_bloqueios(inicio, duracao, bloqueios), fps)
        if not trechos:
            raise FFmpegError("edicao", "sem_imagem", "trecho do vídeo longo sem imagem aproveitável.")
        base = max(0.0, math.floor(trechos[0][0] * fps) / fps)
        quadros = _quadros_dos_trechos(trechos, base)
        quadros_total = sum(fim - ini for ini, fim in quadros)
        total_amostras = _amostras(quadros_total)

        if abertura:
            _gerar_tts_com_retentativa(abertura, narracao, rate=VELOCIDADE_ROTEIRO)
        else:
            criar_narracao_longo(streamer, parte, narracao)
        fim_intro = math.ceil((obter_duracao_audio(narracao) + 0.25) * fps) / fps
        duracao_cta = max(DURACAO_MINIMA_CTA, obter_duracao_audio(CTA_AUDIO) + 0.3)
        quadro_cta = max(fps, quadros_total - int(math.ceil(duracao_cta * fps)))
        inicio_cta = quadro_cta / fps

        capitulos = []
        livre_a_partir = fim_intro + 1.0
        for indice, (instante, texto) in enumerate(sorted(narracoes)):
            inicio_fala = max(instante, livre_a_partir)
            if not texto or inicio_fala - instante > ATRASO_MAXIMO_NARRACAO_S:
                continue
            arquivo = temp_dir / f"longo_cap_{ts}_{indice}.mp3"
            arquivos_capitulos.append(arquivo)
            _gerar_tts_com_retentativa(texto, arquivo, rate=VELOCIDADE_ROTEIRO)
            inicio_fala = round(inicio_fala * fps) / fps
            fim = inicio_fala + obter_duracao_audio(arquivo) + 0.3
            if fim >= inicio_cta - 1.0:
                continue
            capitulos.append((inicio_fala, fim, arquivo, texto))
            livre_a_partir = fim + 1.0
        abaixar = "".join(
            f"volume=volume={VOLUME_JOGO_NA_NARRACAO}:enable='between(t,{ini:.3f},{fim:.3f})',"
            for ini, fim, _, _ in capitulos
        )
        entradas_capitulos = [item for _, _, arquivo, _ in capitulos for item in ("-i", str(arquivo))]
        vozes_capitulos = "".join(
            f"[{4 + i}:a]{NORMALIZAR_VOZ},{FORMATO_AUDIO},adelay={_amostras(int(round(ini * fps)))}S:all=1[cap{i}];"
            for i, (ini, _, _, _) in enumerate(capitulos)
        )
        rotulos_capitulos = "".join(f"[cap{i}]" for i in range(len(capitulos)))

        # Whoosh na entrada de cada cartão de posição; a imagem escurece um pouco enquanto o cartão aparece
        cartoes = [c for c in cartoes if 0 < c[0] and c[0] + DURACAO_CARTAO_S <= inicio_cta]
        entradas_whoosh, whooshes = [], ""
        if cartoes and WHOOSH_PATH.exists():
            indice = 4 + len(capitulos)
            entradas_whoosh = ["-i", str(WHOOSH_PATH)]
            ramos = "".join(f"[w{i}]" for i in range(len(cartoes)))
            whooshes = (
                f"[{indice}:a]aresample={TAXA_AUDIO},aformat=channel_layouts=stereo,volume={VOLUME_WHOOSH},"
                f"asplit={len(cartoes)}{ramos};"
                + "".join(f"[w{i}]adelay={_amostras(int(round(ini * fps)))}S:all=1[wd{i}];" for i, (ini, _, _) in enumerate(cartoes))
            )
        rotulos_whoosh = "".join(f"[wd{i}]" for i in range(len(cartoes))) if whooshes else ""
        escurecer = ""
        if cartoes:
            faixas = "+".join(f"between(t,{ini:.3f},{ini + DURACAO_CARTAO_S:.3f})" for ini, _, _ in cartoes)
            escurecer = f",eq=brightness=-0.12:enable='{faixas}'"

        entrada_e_filtros = [
            *ENTRADA_ESTAVEL, "-ss", f"{base:.3f}", "-t", f"{quadros[-1][1] / fps + 0.5:.3f}", "-i", str(video_original),
            "-i", str(narracao),
            "-i", str(CTA_AUDIO),
            "-loop", "1", "-i", str(MARCA_PATH),
            *entradas_capitulos,
            *entradas_whoosh,
            "-filter_complex", (
                f"[0:v]{IMAGEM_ESTAVEL},fps={fps}:start_time=0,select='{_expressao_quadros(quadros)}',setpts=N/{fps}/TB,"
                f"scale={LARGURA_LONGO}:{ALTURA_LONGO}:force_original_aspect_ratio=decrease,"
                f"pad={LARGURA_LONGO}:{ALTURA_LONGO}:(ow-iw)/2:(oh-ih)/2,setsar=1,eq=contrast=1.06:saturation=1.15{escurecer}[base];"
                f"{_filtro_marca('[3:v]', MARCA_LONGO, 'logo')};"
                f"[base][logo]overlay=x=W-w-{MARGEM_MARCA_LONGO}:y=H-h-{MARGEM_MARCA_LONGO}:format=auto:shortest=1,"
                f"{_textos_do_longo(streamer, parte, fim_intro, inicio_cta, _legendas_da_narracao(capitulos), titulo_tela, subtitulo_tela, creditos, modo, cartoes)},"
                f"scale={LARGURA_FINAL_LONGO}:{ALTURA_FINAL_LONGO}:flags=lanczos,format=yuv420p[v];"
                f"{_filtro_audio_cortes(quadros, rotulo='original')};"
                f"[original]volume=volume={VOLUME_JOGO_NA_ABERTURA}:enable='lt(t,{fim_intro:.3f})',{abaixar}"
                f"volume=volume=0.10:enable='gte(t,{inicio_cta:.3f})',{FORMATO_AUDIO}[jogo];"
                f"[1:a]{NORMALIZAR_VOZ},{FORMATO_AUDIO}[voz];"
                f"{vozes_capitulos}"
                f"{whooshes}"
                f"[2:a]aresample={TAXA_AUDIO},{FORMATO_AUDIO},volume=6dB,adelay={_amostras(quadro_cta)}S:all=1[voz_cta];"
                f"[jogo][voz]{rotulos_capitulos}{rotulos_whoosh}[voz_cta]"
                f"amix=inputs={3 + len(capitulos) + (len(cartoes) if whooshes else 0)}:duration=first:normalize=0,"
                f"asetpts=N/SR/TB,{LIMITADOR},{FORMATO_AUDIO},"
                f"apad=whole_len={total_amostras},atrim=end_sample={total_amostras}[a]"
            ),
            "-map", "[v]", "-map", "[a]", "-frames:v", str(quadros_total),
            "-r", str(fps),
        ]
        saida = ["-c:a", VIDEO_SPECS["codec_a"], "-b:a", VIDEO_SPECS["bitrate_a"], "-movflags", "+faststart", str(final_tmp), "-y"]
        _codificar(entrada_e_filtros, saida, etapa="longo", duracao_s=quadros_total / fps, taxa=TAXA_LONGO)
        garantir_sincronia(final_tmp)
        entregar(final_tmp, output_final)
        return output_final
    finally:
        for arquivo in (narracao, final_tmp, *arquivos_capitulos):
            try:
                arquivo.unlink(missing_ok=True)
            except OSError:
                pass


def _fim_da_fala(audio: Path) -> float:
    """
    Onde a voz realmente termina: a voz sintética vem com quase 1 s de silêncio no fim, que deixava cada
    entrada do narrador com um buraco mudo antes de o vídeo seguir.
    """
    duracao = obter_duracao_audio(audio)
    try:
        relatorio = executar_ffmpeg(["-i", str(audio), "-af", "silencedetect=noise=-45dB:d=0.15", "-f", "null", "-"],
                                    etapa="fim_da_fala", timeout=60)
    except FFmpegError:
        return duracao
    inicios = [float(t) for t in re.findall(r"silence_start: (-?[\d.]+)", relatorio)]
    fins = [float(t) for t in re.findall(r"silence_end: ([\d.]+)", relatorio)]
    # O último silêncio só conta se for até o fim do arquivo (sem fim registrado, ou terminando no fim)
    if inicios and (len(fins) < len(inicios) or fins[-1] >= duracao - 0.05) and inicios[-1] > 0.3:
        return min(duracao, inicios[-1] + 0.05)
    return duracao


def _quadros_da_fala(audio: Path, antes: float = 0.0, depois: float = 0.25) -> int:
    return int(math.ceil((antes + _fim_da_fala(audio) + depois) * VIDEO_SPECS["fps"]))


def _comentarios_validos(comentarios) -> list:
    """(instante na live, texto) de cada entrada do narrador pedida pelo roteiro, na ordem do vídeo."""
    validos = []
    for item in comentarios or ():
        try:
            instante, texto = (item.get("em"), item.get("texto")) if isinstance(item, dict) else item
            instante = float(instante)
        except (TypeError, ValueError):
            continue
        if str(texto or "").strip():
            validos.append((instante, str(texto).strip()))
    return sorted(validos)


def _instante_na_live(indice: int, quadros: list, base: float) -> float:
    """Instante da live mostrado no quadro "indice" da fala já editada."""
    fps = VIDEO_SPECS["fps"]
    for ini, fim in quadros:
        if indice < fim - ini:
            return base + (ini + indice) / fps
        indice -= fim - ini
    return base + (quadros[-1][1] - 1) / fps


def _zoom_em(batidas, quadro: int) -> float:
    return next((zoom for ini, fim, zoom in batidas if ini <= quadro < fim), 1.0)


def _deslocar(grupos: list, segundos: float) -> list:
    return [{"inicio": g["inicio"] + segundos, "fim": g["fim"] + segundos,
             "palavras": [{**p, "inicio": p["inicio"] + segundos, "fim": p["fim"] + segundos} for p in g["palavras"]]}
            for g in grupos]


def _faixas_de_palavrao(palavras: list, abertura_forte, trechos: list, deslocamento: float) -> list:
    """Onde cada palavrão cai na linha do tempo do Short (abertura forte e fala), com uma folga para o bipe cobrir."""
    faixas = []
    for p in palavras:
        if not p.get("palavrao"):
            continue
        for faixa, desloca in (([abertura_forte], 0.0) if abertura_forte else (None, 0.0), (trechos, deslocamento)):
            if not faixa:
                continue
            inicio = edicao.remapear_tempo(p["inicio"], faixa)
            if inicio is None:
                continue
            fim = edicao.remapear_tempo(p["fim"], faixa)
            fim = fim if fim is not None else inicio + (p["fim"] - p["inicio"])
            faixas.append((round(desloca + max(0.0, inicio - 0.04), 3), round(desloca + fim + 0.04, 3)))
    return faixas


def renderizar_short(
    video_original: Path,
    segmentos: list,
    streamer: str,
    output_final: Path,
    gancho: str = None,
    bloqueios=(),
    narracao_roteiro: str = None,
    comentarios=(),
    fecho: str = None,
    momento_forte: float = None,
    correcoes=(),
    modo: str = "historia"
) -> Path:
    """
    Produz o Short completo em 1080x1920, no padrão dos canais grandes:
    1. Abre com os 2 ou 3 segundos mais fortes do vídeo: o título se cumpre logo de cara
    2. O narrador apresenta a história sobre o jogo que vem logo antes do corte
    3. O jogo ocupa 70% da tela, sem a câmera do streamer cortada nas bordas, com legendas corrigidas
       e o enquadramento mudando a cada 2 ou 3 segundos
    4. O narrador volta no meio com a imagem parada (sem cobrir o streamer) e fecha com uma pergunta
    5. Palavrão vira bipe; a marca, o @ e o convite são os do canal certo; o som não passa de -1 dB
    "comentarios" traz (instante na live, texto) e "momento_forte" o instante na live que o título promete.
    O arquivo só aparece na pasta de exportação depois de pronto e com a sincronia conferida.
    """
    garantir_audio_cta()
    fps = VIDEO_SPECS["fps"]
    temp_dir = VIDEO_BRUTO_DIR
    temp_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time() * 1000)
    intermediarios = []

    def temporario(nome: str) -> Path:
        caminho = temp_dir / f"{Path(nome).stem}_{ts}{Path(nome).suffix}"
        intermediarios.append(caminho)
        return caminho

    legenda, narracao = temporario("legenda.ass"), temporario("intro.mp3")
    intro, final_tmp = temporario("intro_vid.mp4"), temporario("final.mp4")
    try:
        palavras = edicao.aplicar_correcoes(edicao.palavras_dos_segmentos(segmentos), correcoes)

        # As falas do narrador são gravadas antes: a duração delas define quanto do streamer cabe em 1 minuto
        texto_abertura = _texto_da_abertura(streamer, narracao_roteiro)
        criar_narração_intro(streamer, narracao, texto=narracao_roteiro)
        quadros_intro = _quadros_da_fala(narracao)
        falas = []
        for numero, (instante, texto) in enumerate(_comentarios_validos(comentarios)[:2]):
            voz = temporario(f"comentario{numero}.mp3")
            _gerar_tts_com_retentativa(texto, voz, rate=VELOCIDADE_ROTEIRO)
            falas.append((instante, texto, voz, _quadros_da_fala(voz, RESPIRO_ANTES_DA_FALA_S, RESPIRO_DEPOIS_DA_FALA_S)))
        if fecho:
            voz_fecho, texto_fecho = temporario("fecho.mp3"), fecho
            _gerar_tts_com_retentativa(fecho, voz_fecho, rate=VELOCIDADE_ROTEIRO)
        else:
            voz_fecho, texto_fecho = CTA_AUDIO, TEXTO_CTA
        quadros_fecho = _quadros_da_fala(voz_fecho, RESPIRO_ANTES_DA_FALA_S, FIM_DEPOIS_DO_FECHO_S)

        def sobra(entradas) -> float:
            reservado = quadros_intro + quadros_fecho + sum(f[3] for f in entradas)
            return DURACAO_MAXIMA_SHORT - edicao.ABERTURA_FORTE_MAXIMA_S - reservado / fps

        while falas and sobra(falas) < CONTEUDO_MINIMO_COM_NARRADOR_S:
            falas.pop()
        maximo_conteudo = min(VIDEO_SPECS["duracao_conteudo_s"], sobra(falas))
        trechos = edicao.alinhar_trechos_aos_quadros(edicao.calcular_trechos_uteis(
            palavras, bloqueios=bloqueios, duracao_max=maximo_conteudo), fps)
        if edicao.duracao_trechos(trechos) < DURACAO_MINIMA_CONTEUDO:
            raise FFmpegError("edicao", "sem_fala", "trecho sem fala suficiente para um Short.")

        base = max(0.0, math.floor((trechos[0][0] - 0.5) * fps) / fps)
        quadros = _quadros_dos_trechos(trechos, base)
        duracao_fonte = quadros[-1][1] / fps + 0.5
        quadros_fala = sum(fim - ini for ini, fim in quadros)

        abertura_forte = edicao.momento_da_abertura(segmentos, palavras, trechos, momento_forte, bloqueios)
        quadros_forte = 0
        if abertura_forte:
            quadros_forte = min(int(round((abertura_forte[1] - abertura_forte[0]) * fps)),
                                int(edicao.ABERTURA_FORTE_MAXIMA_S * fps))
            abertura_forte = (abertura_forte[0], abertura_forte[0] + quadros_forte / fps)
        deslocamento = quadros_forte / fps
        pausas = edicao.pontos_de_pausa([f[0] for f in falas], trechos, segmentos, fps)

        # Legenda: a abertura forte e depois a fala, na mesma linha do tempo; palavrão fica fora (vira bipe)
        legendaveis = [p for p in palavras if not p.get("palavrao")]
        grupos_forte = edicao.agrupar_legendas(legendaveis, [abertura_forte], limite=deslocamento) if abertura_forte else []
        grupos_fala = edicao.agrupar_legendas(legendaveis, trechos)
        edicao.gerar_ass(grupos_forte + _deslocar(grupos_fala, deslocamento), legenda)
        bipes = _faixas_de_palavrao(palavras, abertura_forte, trechos, deslocamento)

        emendas, acumulado = set(), 0
        for ini, fim in quadros[:-1]:
            acumulado += fim - ini
            emendas.add(acumulado)
        batidas = [(0, quadros_forte, ZOOM_ABERTURA_FORTE)] if quadros_forte else []
        batidas += [(quadros_forte + ini, quadros_forte + fim, zoom)
                    for ini, fim, zoom in edicao.batidas_de_zoom(grupos_fala, emendas, quadros_fala, fps)]

        # A fala do streamer sai em partes: o narrador entra entre elas
        pontos = [quadros_forte, *(quadros_forte + q for q, _ in pausas), quadros_forte + quadros_fala]
        partes = ([(0, quadros_forte)] if quadros_forte else []) + list(zip(pontos, pontos[1:]))
        arquivos_partes = [temporario(f"parte{i}.mp4") for i in range(len(partes))]
        _renderizar_conteudo(video_original, base, duracao_fonte, quadros, abertura_forte, legenda,
                             _expressao_zoom(batidas), bipes, partes, arquivos_partes)

        inicio_abertura = _inicio_da_abertura(trechos, quadros_intro / fps, bloqueios)
        _renderizar_intro(video_original, inicio_abertura, trechos[0][0], narracao, quadros_intro, texto_abertura, intro,
                          temporario("quadro_intro.png"), whoosh_no_inicio=bool(quadros_forte))

        entradas_narrador = []
        for numero, (quadro, indice) in enumerate(pausas):
            _, texto, voz, quadros_pausa = falas[indice]
            arquivo = temporario(f"pausa{numero}.mp4")
            _renderizar_pausa(video_original, _instante_na_live(quadro - 1, quadros, base),
                              _zoom_em(batidas, quadros_forte + quadro - 1), voz, quadros_pausa, texto, arquivo,
                              temporario(f"quadro_pausa{numero}.png"))
            entradas_narrador.append((arquivo, quadros_pausa))
        arquivo_fecho = temporario("fecho_vid.mp4")
        _renderizar_pausa(video_original, _instante_na_live(quadros_fala - 1, quadros, base),
                          _zoom_em(batidas, quadros_forte + quadros_fala - 1), voz_fecho, quadros_fecho, texto_fecho,
                          arquivo_fecho, temporario("quadro_fecho.png"), whoosh=False)

        # Ordem: abertura forte, narrador, fala do streamer com as entradas do narrador no meio, fecho
        pecas = [(arquivos_partes[0], quadros_forte)] if quadros_forte else []
        pecas.append((intro, quadros_intro))
        primeira = 1 if quadros_forte else 0
        for numero, ((ini, fim), arquivo) in enumerate(zip(partes[primeira:], arquivos_partes[primeira:])):
            pecas.append((arquivo, fim - ini))
            if numero < len(entradas_narrador):
                pecas.append(entradas_narrador[numero])
        pecas.append((arquivo_fecho, quadros_fecho))
        quadros_total = sum(q for _, q in pecas)
        titulo = gancho or edicao.gerar_gancho(segmentos, streamer)
        _renderizar_final(pecas, final_tmp, titulo, streamer, modo, (quadros_forte + quadros_intro) / fps,
                          (quadros_total - quadros_fecho) / fps)
        garantir_sincronia(final_tmp)
        entregar(final_tmp, output_final)
        return output_final
    finally:
        for arquivo in intermediarios:
            try:
                arquivo.unlink(missing_ok=True)
            except OSError:
                pass
