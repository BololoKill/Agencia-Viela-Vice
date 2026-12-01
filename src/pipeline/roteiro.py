"""
Roteirista do canal dark: escreve título, gancho e narração a partir do que foi falado no vídeo viral.
A narração própria é o que transforma o corte em conteúdo original do canal.
Não existe mais o formato antigo: sem roteiro válido o vídeo não é feito, e com a IA fora do ar a produção espera.
"""
import json
import math
import re
import time
from datetime import datetime
from difflib import SequenceMatcher

from google.genai import types

from src.config import MODOS, VIDEO_SPECS
from src.pipeline import edicao, verificador
from src.utils import censor_text, log_terminal

TEMPO_LIMITE_MS = 30_000
PAUSA_FALHA_S = 300
RODADAS_IA = 2  # Quedas de segundos (503) são comuns: uma nova rodada antes de pausar
ESPERA_ENTRE_RODADAS_S = 20
ESPERA_MAXIMA_ROTEIRO_S = 1800  # Com a gravação pronta, vale esperar até 30 min a IA voltar
TENTATIVAS_ROTEIRO = 3  # Resposta fora do combinado (tamanho, quantidade de capítulos) é pedida de novo
VALIDADE_CONFERENCIA_S = 900  # A IA respondeu nos últimos 15 min: não precisa conferir antes de gravar
LIMITE_TRANSCRICAO = 4000
SEMELHANCA_MINIMA_DA_CORRECAO = 0.5  # Correções reais ficaram entre 60% e 100%; os chutes, abaixo de 40%
SEMELHANCA_DA_FRASE = 0.8  # Frase de várias palavras que soa quase igual passa direto (junções e acentos)
PERSONA = (
    "Você é o narrador da Viela Vice, uma rede brasileira de canais sem rosto sobre GTA. "
    "Viela Vice é o nome dos canais, não um lugar do jogo nem do servidor: a história acontece no jogo. "
    "Fala como um amigo contando a história: ágil, divertido, com gírias leves, sem palavrões. "
    "Nunca invente fatos que não estejam na transcrição e nunca fale do streamer de forma negativa."
)
# Revisão de 26/11: a narração de um Short do canal RP abriu com "uma confusão daquelas na Viela Vice", como se o
# canal fosse a cidade do jogo. O Short já termina com "Inscreva-se no Viela Vice": o roteiro não cita o canal.
_NOME_DO_CANAL = re.compile(r"(?i)\bviela\s*vice\b")

_ia = {"pausada_ate": 0.0}


class SemRoteiro(RuntimeError):
    """A IA não entregou narração própria para o vídeo, então ele não é feito."""


class IaDeRoteiroFora(SemRoteiro):
    """A IA de roteiro está fora do ar (ou sem chave): nenhum vídeo pode ser narrado agora."""


def _palavras(texto) -> int:
    return len(str(texto or "").split())


def _limpar(texto: str) -> str:
    texto = re.sub(r"\s+", " ", censor_text(str(texto or ""))).strip()
    return texto.strip('"“”')


def ia_em_pausa() -> bool:
    """A IA falhou há pouco e descansa alguns minutos antes de ser chamada de novo."""
    return time.monotonic() < _ia["pausada_ate"]


def _perguntar(prompt: str, rodadas: int = RODADAS_IA):
    """Pede um JSON à IA, tentando os modelos em ordem. Devolve None se nenhum responder."""
    chave = verificador._chave_da_ia()
    _ia["sem_chave"] = not chave
    if not chave or ia_em_pausa():
        return None
    cliente = verificador.genai.Client(
        api_key=chave, http_options=types.HttpOptions(timeout=TEMPO_LIMITE_MS, retry_options=types.HttpRetryOptions(attempts=1)))
    configuracao = types.GenerateContentConfig(temperature=0.9, response_mime_type="application/json")
    falha = None
    for rodada in range(rodadas):
        if rodada:
            time.sleep(ESPERA_ENTRE_RODADAS_S)
        for modelo in VIDEO_SPECS["modelos_texto"]:
            try:
                resposta = cliente.models.generate_content(model=modelo, contents=[PERSONA, prompt], config=configuracao)
                dados = json.loads(resposta.text)
                _ia["respondeu_em"] = time.monotonic()
                return dados
            except Exception as e:
                falha = type(e).__name__
    _ia["pausada_ate"] = time.monotonic() + PAUSA_FALHA_S
    log_terminal(f"[ROTEIRO] IA de roteiro indisponível agora ({falha}). Nenhum vídeo sai sem narração própria: "
                 f"a produção espera e tenta de novo em {PAUSA_FALHA_S // 60} min.")
    return None


def ia_respondendo() -> bool:
    """Antes de gravar, confere se a IA de roteiro responde: sem ela nenhum vídeo pode ser narrado."""
    if ia_em_pausa():
        return False
    if time.monotonic() - _ia.get("respondeu_em", -math.inf) < VALIDADE_CONFERENCIA_S:
        return True
    return isinstance(_perguntar('Confirme que você está disponível. Responda só em JSON: {"ok": true}', rodadas=1), dict)


def estado_da_ia() -> dict:
    """Para o painel: a IA de roteiro está sem chave ou em pausa até que horas."""
    restante = _ia["pausada_ate"] - time.monotonic()
    return {"sem_chave": bool(_ia.get("sem_chave")),
            "pausada_ate": datetime.fromtimestamp(time.time() + restante).strftime("%H:%M") if restante > 0 else None}


def situacao_da_ia() -> str:
    """Explica no painel por que a produção está esperando."""
    if _ia.get("sem_chave"):
        return "Sem a chave da IA de roteiro (GEMINI_API_KEY): sem narração própria nenhum vídeo é feito."
    return "IA de roteiro fora do ar: o próximo vídeo viral só é baixado quando ela voltar, para todo vídeo ter narração própria."


def com_roteiro(gerar, *args, avisar=None):
    """
    Insiste no roteiro do vídeo, porque o canal dark não publica sem narração própria.
    Resposta fora do combinado é pedida de novo; com a IA em pausa, espera ela voltar.
    Devolve None quando a IA responde, mas não acerta o roteiro deste vídeo.
    Levanta IaDeRoteiroFora quando falta a chave ou a IA não volta a tempo.
    """
    inicio = time.monotonic()
    tentativas = 0
    while True:
        roteiro = gerar(*args)
        if roteiro:
            return roteiro
        if _ia.get("sem_chave"):
            raise IaDeRoteiroFora("Sem a chave da IA de roteiro (GEMINI_API_KEY): nenhum vídeo pode ser narrado.")
        espera = _ia["pausada_ate"] - time.monotonic()
        if espera <= 0:
            tentativas += 1
            if tentativas >= TENTATIVAS_ROTEIRO:
                return None
            continue
        if time.monotonic() - inicio + espera > ESPERA_MAXIMA_ROTEIRO_S:
            raise IaDeRoteiroFora(f"A IA de roteiro ficou fora do ar por mais de {ESPERA_MAXIMA_ROTEIRO_S // 60} min; "
                                  "nenhum vídeo sai sem narração própria.")
        if avisar:
            avisar(math.ceil(espera / 60))
        time.sleep(espera)


def _transcricao(segmentos: list) -> str:
    return " ".join(str(s.get("text", "")).strip() for s in segmentos)[:LIMITE_TRANSCRICAO]


def _transcricao_com_tempo(segmentos: list) -> str:
    """A transcrição com o segundo em que cada fala começa, contado do início do trecho."""
    base = float(segmentos[0].get("start", 0.0)) if segmentos else 0.0
    linhas = [f"[{max(0.0, float(s.get('start', base)) - base):.0f}s] {str(s.get('text', '')).strip()}" for s in segmentos]
    return "\n".join(linhas)[:LIMITE_TRANSCRICAO]


def _segundo(valor):
    """Lê o segundo que a IA escreveu: 12, 12.5, "12s" ou "0:12"."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor or "").strip().lower()
    minutos = re.fullmatch(r"(\d+):(\d{1,2}(?:\.\d+)?)", texto)
    if minutos:
        return int(minutos.group(1)) * 60 + float(minutos.group(2))
    numero = re.search(r"\d+(?:[.,]\d+)?", texto)
    return float(numero.group().replace(",", ".")) if numero else None


def _comentarios(lista, base: float, duracao: float) -> list:
    """Entradas do narrador no meio do Short: [instante na live, texto], só as que cabem no trecho."""
    validos = []
    for item in lista if isinstance(lista, list) else ():
        if not isinstance(item, dict):
            continue
        segundo, texto = _segundo(item.get("em")), _limpar(item.get("texto"))
        if segundo is None or not 0 <= segundo <= duracao + 2 or not 4 <= _palavras(texto) <= 20:
            continue
        validos.append([round(base + segundo, 3), texto])
    return sorted(validos)[:2]


def _semelhanca(a: str, b: str) -> float:
    a, b = (re.sub(r"[^\w]", "", texto.lower()) for texto in (a, b))
    return SequenceMatcher(None, a, b).ratio()


def _parecidas(errado: str, certo: str) -> bool:
    """
    A correção precisa soar como o que a transcrição ouviu ("joelheria" -> "joalheria", 89%). Uma troca por outra
    coisa é chute da IA e poria na legenda uma fala que o streamer não disse (revisão de 26/11: "d'endalor" virou
    "da facção", 38%). Com várias palavras, ou a frase inteira soa quase igual (junções como "Anturma" -> "A turma"),
    ou cada palavra nova soa como alguma das ouvidas: "por a gente tirei" não vira "pra gente chegar".
    """
    if _semelhanca(errado, certo) < SEMELHANCA_MINIMA_DA_CORRECAO:
        return False
    if len(certo.split()) == 1 or _semelhanca(errado, certo) >= SEMELHANCA_DA_FRASE:
        return True
    ouvidas = errado.split()
    return all(max(_semelhanca(nova, ouvida) for ouvida in ouvidas) >= SEMELHANCA_MINIMA_DA_CORRECAO
               for nova in certo.split())


def _correcoes(lista) -> list:
    """Palavras que a transcrição automática ouviu errado, com a forma certa: [errado, certo]."""
    pares = []
    for item in lista if isinstance(lista, list) else ():
        if not isinstance(item, dict):
            continue
        errado, certo = (" ".join(str(item.get(c) or "").split()) for c in ("errado", "certo"))
        if (errado and certo and errado.lower() != certo.lower() and _palavras(errado) <= 4 and _palavras(certo) <= 5
                and _parecidas(errado, certo)):
            pares.append([errado, censor_text(certo)])
    return pares[:12]


def roteiro_short(segmentos: list, streamer: str, modo: str = "historia"):
    """
    Roteiro de um Short narrado: título, gancho da tela, o momento forte que abre o vídeo, a narração de abertura,
    2 comentários do narrador no meio, a frase de fecho e as correções da legenda.
    Os instantes saem no tempo da live. None quando a IA falha ou erra o combinado.
    """
    base = float(segmentos[0].get("start", 0.0)) if segmentos else 0.0
    duracao = max(0.0, float(segmentos[-1].get("end", base)) - base) if segmentos else 0.0
    prompt = (
        f"Transcrição automática, com o segundo de cada fala, do momento mais intenso de um vídeo viral de {streamer} "
        f"{MODOS[modo]['assunto']}:\n{_transcricao_com_tempo(segmentos)}\n\n"
        "A transcrição automática erra palavras (por exemplo, \"joelheria\" no lugar de \"joalheria\"): escreva tudo "
        "com a ortografia certa e nunca copie esses erros.\n"
        "Crie o roteiro de um YouTube Short narrado. Responda só em JSON:\n"
        '{"titulo": "título curioso de até 60 caracteres, sem hashtag", '
        '"gancho": "texto da tela com 3 a 5 palavras e no máximo 30 caracteres, prometendo o momento_forte", '
        '"momento_forte": número do segundo da transcrição em que acontece o momento mais forte, o que o gancho promete, '
        '"narracao": "1 ou 2 frases curtas, de 10 a 22 palavras, que abrem o vídeo, prendem a atenção e preparam o que vem, '
        'sem contar o final; comece direto pela história, sem saudação (nada de salve, fala galera ou família)", '
        '"comentarios": [exatamente 2 objetos {"em": número do segundo da transcrição logo depois de uma fala importante, '
        '"texto": "comentário do narrador de 6 a 14 palavras reagindo ao que aconteceu ou criando expectativa, sem repetir '
        'a fala"}, em momentos diferentes], '
        '"fecho": "frase de 6 a 14 palavras para o fim do vídeo, com uma pergunta que faça o público comentar", '
        '"correcoes": [lista de {"errado": "palavra como saiu na transcrição", "certo": "palavra correta"}, só para '
        "palavras que a transcrição claramente ouviu errado e cuja forma certa você tem certeza; não troque gírias, "
        "nomes, o jeito de falar nem a concordância (\"nós tivesse\" fica como está) e não adivinhe palavras]}"
    )
    dados = _perguntar(prompt)
    if not isinstance(dados, dict):
        return None
    titulo, gancho, narracao, fecho = (_limpar(dados.get(c)) for c in ("titulo", "gancho", "narracao", "fecho"))
    comentarios = _comentarios(dados.get("comentarios"), base, duracao)
    # Sem as entradas do narrador no meio e no fim o Short volta a ser só o corte da live: a IA é chamada de novo
    if not (8 <= _palavras(narracao) <= 34 and 3 <= len(titulo) <= 80 and comentarios and 4 <= _palavras(fecho) <= 20):
        return None
    if any(_NOME_DO_CANAL.search(texto) for texto in [titulo, gancho, narracao, fecho] + [t for _, t in comentarios]):
        log_terminal("[ROTEIRO] O roteiro citou o canal Viela Vice como se fosse um lugar do jogo; ele é pedido de novo.")
        return None
    # O gancho precisa caber inteiro nas 2 linhas do topo do Short; se não couber, entra o gancho automático
    gancho = gancho.upper()
    cabe = 2 <= _palavras(gancho) <= 7 and " ".join(edicao.quebrar_linhas(gancho)) == " ".join(gancho.split())
    momento = _segundo(dados.get("momento_forte"))
    return {
        "titulo": titulo.replace("#", "")[:80], "gancho": gancho if cabe else None, "narracao": narracao,
        "momento_forte": round(base + momento, 3) if momento is not None and 0 <= momento <= duracao + 2 else None,
        "comentarios": comentarios, "fecho": fecho, "correcoes": _correcoes(dados.get("correcoes")),
    }


def _narracao_do_longo(dados, quantidade: int):
    """Confere o roteiro do vídeo longo: título, abertura e exatamente uma narração por capítulo."""
    if not isinstance(dados, dict) or not isinstance(dados.get("capitulos"), list):
        return None
    titulo, abertura = _limpar(dados.get("titulo")), _limpar(dados.get("abertura"))
    narracoes = [_limpar(t) for t in dados["capitulos"]]
    if len(narracoes) != quantidade or not (10 <= _palavras(abertura) <= 36) or not (3 <= len(titulo) <= 90):
        return None
    if any(not (5 <= _palavras(t) <= 28) for t in narracoes):
        return None
    # "TOP 5 O flagra..." vira "TOP 5: O flagra..." (revisão de 26/11): a IA às vezes esquece os dois pontos
    titulo = re.sub(r"^(TOP\s*\d+)\s+(?=[^\s:\-–—|])", r"\1: ", titulo.replace("#", ""), flags=re.I)
    return {"titulo": titulo[:90], "abertura": abertura, "capitulos": narracoes}


def roteiro_compilacao(trechos: list, modo: str = "historia"):
    """
    Narração do Top da semana: um trecho de cada vídeo viral, em contagem regressiva.
    "trechos" traz (criador, transcrição) na ordem do vídeo. None quando a IA falha ou erra o combinado.
    """
    quantidade = len(trechos)
    blocos = "\n".join(
        f"{quantidade - i}º lugar, vídeo de {criador}: \"{_transcricao([{'text': texto or '(sem fala)'}])[:900]}\""
        for i, (criador, texto) in enumerate(trechos))
    prompt = (
        f"Trechos dos {quantidade} vídeos de {MODOS[modo]['jogo']} mais vistos da semana no YouTube, em contagem regressiva "
        f"(o primeiro é o {quantidade}º lugar e o último é o 1º):\n{blocos}\n\n"
        "A transcrição automática erra palavras: escreva tudo com a ortografia certa.\n"
        "Escreva a narração do vídeo Top da semana. Responda só em JSON:\n"
        f'{{"titulo": "título de até 70 caracteres, sem hashtag, que comece com TOP {quantidade} e prometa o momento mais '
        'forte do 1º lugar (nada genérico como melhores momentos ou dicas e descobertas)", '
        '"abertura": "1 ou 2 frases de 12 a 30 palavras que abrem o vídeo sobre uma montagem dos melhores momentos, '
        'direto ao ponto e sem saudação (nada de salve, fala galera ou família)", '
        f'"capitulos": [lista com exatamente {quantidade} frases, uma por trecho, de 8 a 16 palavras cada, '
        "dizendo a posição, citando o criador pelo nome e preparando o momento]}"
    )
    return _narracao_do_longo(_perguntar(prompt), quantidade)
