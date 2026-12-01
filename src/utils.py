"""
Utilitários de suporte ao pipeline: persistência atômica, log de produção e censura.
"""
import os
import json
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_FILE_PADRAO = BASE_DIR / "log_producao.txt"
LIMITE_BYTES_LOG = 256 * 1024
MAX_LINHAS_LOG = 400

_trava_log = threading.Lock()
_PADRAO_SEGREDO = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password|senha|signature|sig)=([^&\s\"']+)"
)


def load_json_safe(filepath, default_val):
    """Lê um JSON sem quebrar por concorrência ou formato inválido."""
    p = Path(filepath)
    for tentativa in range(4):
        if not p.exists():
            return default_val
        try:
            # utf-8-sig também lê o arquivo salvo com marca UTF-8 (BOM) pelo Bloco de Notas, que antes era ignorado
            with open(p, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except PermissionError:
            # No Windows o arquivo fica bloqueado por instantes durante a troca atômica.
            time.sleep(0.02 * (tentativa + 1))
        except Exception:
            return default_val
    return default_val


def save_json_safe(filepath, data):
    """Salva JSON de forma atômica: quem lê nunca encontra um arquivo pela metade."""
    p = Path(filepath)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        for tentativa in range(10):
            try:
                os.replace(tmp, p)
                return True
            except PermissionError:
                if tentativa == 9:
                    raise
                time.sleep(0.02 * (tentativa + 1))
        return False
    except Exception as e:
        _escrever_console(f"[ERRO JSON] Falha ao salvar {p.name}: {e}")
        return False
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


_PALAVROES = {
    "porra": "p***a",
    "caralho": "c*****o",
    "merda": "m***a",
    "puta": "p***a",
    "viado": "v***o",
    "fdp": "f**",
    "desgraça": "d******a",
    "cacete": "c*****e",
    "fuck": "f***",
    "shit": "s***",
    "cu": "c*",
    "arrombado": "a********o",
}


def censor_text(text: str) -> str:
    """Substitui profanidades e palavras sensíveis por asteriscos para conformidade com o YouTube."""
    if not text:
        return ""
    for palavra, troca in _PALAVROES.items():
        text = re.sub(rf"\b{palavra}\b", troca, text, flags=re.IGNORECASE)
    return text


def e_palavrao(palavra: str) -> bool:
    """A palavra falada é um dos palavrões censurados (com ou sem pontuação em volta): no Short ela vira bipe."""
    return re.sub(r"[^\w]", "", str(palavra or "")).lower() in _PALAVROES


def _escrever_console(linha: str):
    """Console sem suporte a emoji nunca pode interromper a produção."""
    try:
        print(linha, flush=True)
    except Exception:
        pass


def _higienizar_mensagem(mensagem) -> str:
    """Mantém cada evento em uma linha e remove credenciais antes de exibir no painel."""
    texto = " ".join(str(mensagem).replace("\x00", "").split())
    return _PADRAO_SEGREDO.sub(lambda m: f"{m.group(1)}=***", texto)


def _rotacionar_log(alvo: Path):
    """
    Mantém apenas as linhas recentes quando o arquivo atinge o limite.
    No Windows, com o registro aberto por outro programa (quem acompanha o log ao vivo), a troca de arquivo é
    recusada: aí as linhas recentes são regravadas no próprio arquivo. Regressão de 25/11: a troca recusada deixava
    um arquivo provisório para trás a cada linha e o registro passava do limite.
    """
    with open(alvo, "r", encoding="utf-8", errors="replace") as f:
        recentes = list(deque(f, maxlen=MAX_LINHAS_LOG))
    tmp = alvo.with_name(f"{alvo.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(recentes)
        os.replace(tmp, alvo)
    except OSError:
        with open(alvo, "w", encoding="utf-8") as f:
            f.writelines(recentes)
    finally:
        for sobra in alvo.parent.glob(f"{alvo.name}.*.tmp"):
            try:
                sobra.unlink()
            except OSError:
                pass


def log_terminal(mensagem: str, log_file: Path = None):
    """Registra o evento no console e no log consumido pelo painel, sem nunca lançar exceção."""
    alvo = Path(log_file) if log_file else LOG_FILE_PADRAO
    linha = f"[{datetime.now().strftime('%H:%M:%S')}] {_higienizar_mensagem(mensagem)}"
    _escrever_console(linha)

    with _trava_log:
        try:
            with open(alvo, "a", encoding="utf-8") as f:
                f.write(linha + "\n")
            if alvo.stat().st_size > LIMITE_BYTES_LOG:
                _rotacionar_log(alvo)
        except OSError:
            pass


def ler_ultimas_linhas(quantidade: int = 60, log_file: Path = None) -> list:
    """Retorna as últimas linhas do log de produção, tolerando arquivo ausente ou danificado."""
    alvo = Path(log_file) if log_file else LOG_FILE_PADRAO
    try:
        with open(alvo, "r", encoding="utf-8", errors="replace") as f:
            ultimas = deque(f, maxlen=quantidade)
    except OSError:
        return []
    return [linha.replace("\x00", "").rstrip("\r\n") for linha in ultimas if linha.strip()]
