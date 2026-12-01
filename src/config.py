"""
Configurações centrais do sistema Agência Viela Vice.
Define parâmetros de produção, canais de publicação, streamers monitorados e regras de qualidade.
"""
from pathlib import Path

# Diretório raiz do projeto
BASE_DIR = Path(__file__).resolve().parent.parent

# O notebook tem um SSD (D:) além do HD onde estão o Windows e os arquivos do dono. Os downloads e os arquivos
# temporários da produção, que são o trabalho pesado do disco, ficam no SSD: mais rápido e poupa o HD.
SSD_DE_TRABALHO = Path("D:/VielaVice")


def pasta_de_trabalho(ssd: Path = SSD_DE_TRABALHO) -> Path:
    """Pasta dos downloads e temporários: no SSD quando ele está no notebook; sem ele, na pasta do projeto."""
    return ssd / "video-bruto" if Path(ssd.anchor).exists() else BASE_DIR / "video-bruto"


# Diretórios de trabalho de mídia
EXPORT_DIR = BASE_DIR / "exportacao"
VIDEO_BRUTO_DIR = pasta_de_trabalho()
# Vídeos virais já baixados e transcritos que esperam o próximo Top do canal, ao lado da pasta de trabalho
RESERVA_DIR = VIDEO_BRUTO_DIR.parent / "reserva"
SPRITES_DIR = BASE_DIR / "sprites"
ASSETS_DIR = BASE_DIR / "assets"

# Arquivos de estado e persistência JSON
AFILIADOS_FILE = BASE_DIR / "afiliados_config.json"
AGENDADOS_FILE = BASE_DIR / "agendados.json"
DESCARTADOS_FILE = BASE_DIR / "descartados.json"
HISTORICO_FILE = BASE_DIR / "historico.txt"
DESCOBERTOS_PATH = BASE_DIR / "streamers_descobertos.json"
STATUS_VIGIA_FILE = BASE_DIR / "status_vigia.json"
RANKING_CURADORIA_FILE = BASE_DIR / "ranking_curadoria.json"
METADADOS_FILE = BASE_DIR / "metadados_cortes.json"
TRAVA_CICLO_FILE = BASE_DIR / ".ciclo_producao.lock"
FALHAS_FILE = BASE_DIR / "falhas_pipeline.json"
CONTROLE_PRODUCAO_FILE = BASE_DIR / "controle_producao.json"
COTAS_FILE = BASE_DIR / "cotas_youtube.json"
TRECHOS_SEM_FALA_FILE = BASE_DIR / "trechos_sem_fala.json"
PAUSA_YOUTUBE_FILE = BASE_DIR / "pausa_youtube.json"
RESERVA_FILE = BASE_DIR / "reserva_virais.json"
# Vídeos virais achados na última busca de cada canal e ainda não usados: os próximos ciclos usam estes antes de
# pedir uma busca nova ao YouTube
CANDIDATOS_FILE = BASE_DIR / "candidatos_virais.json"
# Crescimento dos canais: os números de agora e um por dia da última semana (o resto é apagado sozinho)
CRESCIMENTO_FILE = BASE_DIR / "crescimento_canais.json"

# Padrão dark de cada canal em cada ciclo, que reinicia às 05:00: 1 vídeo longo (o Top) e 5 Shorts, 6 envios por canal
# (as "6 estrelas" do painel). Pedido do dono (01/12): antes eram 3 por canal, a metade do que cabe.
# O envio de vídeo pela API tem cota própria no Google: 100 envios por dia no projeto, 1 unidade cada, separada das
# 10.000 unidades das outras consultas. Os 12 envios por dia dos dois canais cabem com folga.
COTA_POR_TIPO = {"longo": 1, "short": 5}
COTA_DIARIA_CANAL = sum(COTA_POR_TIPO.values())
HORA_REINICIO_COTA = 5

# Arquivos de assets fundamentais
CTA_AUDIO = EXPORT_DIR / "cta.mp3"
FONT_PATH = BASE_DIR / "arial.ttf"
MARCA_PATH = ASSETS_DIR / "marca_viela_vice.png"
WHOOSH_PATH = ASSETS_DIR / "whoosh.wav"

# Streamers brasileiros usados nas buscas de vídeos de GTA 6 e de GTA RP no YouTube
STREAMERS_BR = [
    "LOUD Coringa",
    "Bistecone",
    "Luqueta",
    "Paulinho o Loko",
    "Piozinho",
    "Gabi Peixe",
    "Biquinho",
    "Bagualu",
    "Alanzoka",
    "Davy Jones (Gameplayrj)",
    "Mount",
    "Jon Vlogs"
]
# Pedido do dono (25/11): estes três são buscados em todo ciclo, nos dois canais; os outros entram por sorteio
STREAMERS_PRIORITARIOS = ["Paulinho o Loko", "LOUD Coringa", "Bistecone"]

# Horário de publicação de cada tipo (Brasília): Shorts espalhados pelo dia (manhã, almoço, tarde, noite) e o longo
# antes do horário nobre. O canal RP publica uma hora depois do principal: os dois públicos não disputam o horário.
HORARIOS_POR_TIPO = {"short": ["09:00", "12:00", "15:00", "19:00", "21:00"], "longo": ["17:00"]}
HORARIOS_RP = {"short": ["10:00", "13:00", "16:00", "20:00", "22:00"], "longo": ["18:00"]}
DEFAULT_HORARIOS = sorted(h for grade in HORARIOS_POR_TIPO.values() for h in grade)

# Dois canais, cada um com o seu formato: o principal é o GTA 6 (modo história) e o RP é o GTA RP
# (roleplay de polícia, fugas e facções), um nicho próprio que justifica o segundo canal
CANAIS_VIELA_VICE = {
    "1": {"nome": "Viela Vice (Principal - GTA 6)", "token": "token.json", "cota_diaria": COTA_DIARIA_CANAL,
          "modo": "historia", "horarios_por_tipo": HORARIOS_POR_TIPO},
    "2": {"nome": "Viela Vice RP (Policia e Fugas)", "token": "token_policia.json", "cota_diaria": COTA_DIARIA_CANAL,
          "modo": "rp", "horarios_por_tipo": HORARIOS_RP},
}

# Canais parados: não recebem vídeos até um formato próprio e diferente justificar mais um canal
CANAIS_PAUSADOS = {
    "3": {"nome": "Viela Vice Clipes (Memes e Zueira)", "token": "token_memes.json", "cota_diaria": COTA_DIARIA_CANAL},
    "4": {"nome": "Viela Vice Stories (Historias)", "token": "token_stories.json", "cota_diaria": COTA_DIARIA_CANAL},
    "5": {"nome": "Viela Vice Underground (Favela)", "token": "token_underground.json", "cota_diaria": COTA_DIARIA_CANAL},
    "6": {"nome": "Viela Vice News (Vazamentos GTA 6)", "token": "token_news.json", "cota_diaria": COTA_DIARIA_CANAL},
    "7": {"nome": "Viela Vice Best Moments", "token": "token_best.json", "cota_diaria": COTA_DIARIA_CANAL}
}

# O que muda de um formato para o outro: o que buscar, como o narrador apresenta e como o vídeo é publicado
MODOS = {
    "historia": {
        "jogo": "GTA 6",
        "assunto": "jogando GTA 6",
        "consultas": ["GTA 6", "GTA 6 gameplay português", "GTA 6 brasil", "GTA VI português"],
        "busca_do_criador": "{nome} GTA 6",
        "canal": "Viela Vice",
        "arroba": "@VielaViceOfc",  # O @ real do canal no YouTube (@vielaviceofc)
        "convite": "Inscreva-se no canal Viela Vice para os melhores momentos de GTA 6!",
        "hashtags_shorts": ["#GTA6 #GTAVI #Shorts #VielaVice", "#GTA6 #GTA6Brasil #Shorts #GamerBrasil",
                            "#GTAVI #GTA6Brasil #Shorts #Gameplay", "#GTA6 #ViralGTA6 #Shorts #Narrado"],
        "hashtags_longo": "#GTA6 #GTAVI #VielaVice #Gameplay",
        "titulo_top": "TOP {quantidade} momentos mais virais de GTA 6 da semana",
        "subtitulo_top": "OS MAIS VIRAIS DE GTA 6",
    },
    "rp": {
        "jogo": "GTA RP",
        "assunto": "no GTA RP (roleplay de polícia, fugas e facções)",
        "consultas": ["GTA RP", "GTA RP polícia", "GTA RP fuga", "GTA RP perseguição", "GTA RP brasil"],
        "busca_do_criador": "{nome} GTA RP",
        "canal": "Viela Vice RP",
        "arroba": "@VielaViceRP_GTA6",  # O @ real do canal no YouTube (@vielavicerp_gta6)
        "convite": "Inscreva-se no canal Viela Vice RP para as melhores fugas e tretas do GTA RP!",
        "hashtags_shorts": ["#GTARP #GTA5RP #Shorts #VielaViceRP", "#GTARP #RPBrasil #Shorts #Policia",
                            "#GTARP #Roleplay #Shorts #Fuga", "#GTARP #GTARPBrasil #Shorts #Narrado"],
        "hashtags_longo": "#GTARP #GTA5RP #VielaViceRP #Roleplay",
        "titulo_top": "TOP {quantidade} momentos mais virais do GTA RP da semana",
        "subtitulo_top": "OS MAIS VIRAIS DO GTA RP",
    },
}


def modo_do_canal(canal_id) -> str:
    """Formato do canal: "historia" (GTA 6) ou "rp" (GTA RP)."""
    return CANAIS_VIELA_VICE.get(str(canal_id), CANAIS_VIELA_VICE["1"]).get("modo", "historia")

# Padrões Técnicos Obrigatórios (Diretrizes GEMINI.md)
VIDEO_SPECS = {
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "pix_fmt": "yuv420p",
    "codec_v": "libx264",
    "codec_a": "aac",
    "bitrate_a": "192k",
    "preset": "medium",
    "crf": "18",
    "duracao_min_shorts": 45.0,  # Shorts entre 45 e 60 s: boa retenção e sem bloqueio de Content ID acima de 1 min
    "duracao_max_shorts": 60.0,
    "limite_estoque_max": 12,  # 2 dias de publicação do canal no padrão dark: 10 Shorts e 2 longos
    "limite_shorts": 10,
    "limite_longos": 2,
    "shorts_por_ciclo": 5,
    "longos_por_ciclo": 1,  # O longo é o Top da semana, montado com um trecho de cada vídeo viral
    "duracao_longo_s": 510.0,  # 8min30: passa dos 8 min exigidos para anúncios no meio do vídeo
    "duracao_minima_longo_s": 485.0,
    "janela_transcricao_s": 1260.0,  # Trecho analisado pelo Whisper quando nada mais é indicado
    "janela_fonte_s": 360.0,  # De cada vídeo viral só 6 min são baixados e analisados: a internet é lenta
    "fontes_por_compilacao": 5,  # Top 5 da semana, um trecho de cada vídeo viral
    "fontes_minimas_compilacao": 4,
    "duracao_conteudo_s": 55.0,  # Conteúdo do Short, sem contar a intro narrada
    "modelo_whisper": "small",
    # Roteiros do canal dark. Cada modelo tem cota própria no Google: os do fim são a reserva quando os primeiros esgotam
    "modelos_texto": ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash-lite",
                      "gemini-3.1-flash-lite", "gemma-4-31b-it"],
    # Identificam o jogo na imagem; o lite fica por último porque sobra cota nele quando os outros esgotam
    "modelos_visao": ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
                      "gemini-3.1-flash-lite"],
}

# Palavras-chave de alto CTR/viralidade
PALAVRAS_CHAVE_VIRAIS = [
    "gta 6", "vazamento", "polícia", "fuga", "batedor", 
    "treta", "tiroteio", "surto", "mitou", "apagou", "ironia",
    "admin", "ban", "hospital", "apreendido"
]
