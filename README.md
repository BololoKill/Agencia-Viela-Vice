# Agência Viela Vice

Fábrica automática de vídeos dark de GTA: busca os vídeos virais da semana, corta, narra com IA, edita no
FFmpeg e entrega na Diretoria do painel, onde o dono aprova o que vai para o YouTube.

## Canais

- **Viela Vice** (`@VielaViceOfc`): GTA 6, modo história.
- **Viela Vice RP** (`@VielaViceRP_GTA6`): GTA RP (polícia, fugas e facções).

Cada canal recebe por dia 6 vídeos: 1 vídeo longo (Top 5 da semana) e 5 Shorts narrados. O envio pela API do
YouTube tem cota própria no Google (100 envios por dia no projeto), então os 12 envios diários cabem com folga. A
produção reveza um ciclo para cada canal e guarda até 2 dias de vídeos por canal (10 Shorts e 2 longos). As regras
completas estão em `GEMINI.md` e em `docs/specs/`.

## Arquitetura

- **`src/config.py`**: canais, horários, criadores buscados, formatos e caminhos.
- **`src/utils.py`**: gravação segura de JSON, registro da produção e censura de palavrões.
- **`src/pipeline/`**:
  - `searcher.py`: busca dos vídeos virais da semana no YouTube (yt-dlp), com os filtros de tema e idioma. Pede os
    títulos originais (sem tradução automática), guarda os achados para os próximos ciclos e espera 45 min antes de
    repetir uma busca.
  - `downloader.py`: download só do trecho usado de cada vídeo, com retomada e vigia de travamento. O som é cortado
    no instante exato, para a voz sair junto com a imagem.
  - `transcriber.py`: transcrição com Whisper e conferência do idioma.
  - `verificador.py`: confere pela imagem (IA do Google) se o vídeo mostra mesmo o jogo do canal.
  - `roteiro.py`: roteiro do narrador (título, gancho, narração, comentários e fecho) pela IA do Google.
  - `edicao.py`: regras de edição (cortes, legendas, momento forte, ritmo de zoom, título).
  - `renderer.py`: montagem dos Shorts e do Top 5 no FFmpeg (sem MoviePy).
  - `quality.py`: auditoria técnica dos vídeos prontos.
  - `estado.py`: andamento, falhas e trava do ciclo de produção.
  - `worker.py`: o ciclo de produção, a reserva de vídeos e o estoque de cada canal.
- **`src/youtube/`**: autorização dos canais, cota diária de envios, envio agendado, números dos canais e o
  crescimento (`crescimento.py`: quanto cada canal cresceu e o que mais rende, para guiar a Diretoria).
- **`src/web/app.py`**: servidor do painel (`painel_vice.html`, `painel.js` e o escritório `escritorio.js`).
- **`src/launcher.py`**: menu de início aberto pelo `INICIAR_VIELA_VICE.bat`.

## Execução

O jeito normal é dar dois cliques em `INICIAR_VIELA_VICE.bat` e escolher a opção 1. Pela linha de comando:

```bash
python main.py run        # painel + produção (o padrão)
python main.py server     # só o painel
python main.py worker     # só a produção
python main.py curadoria  # auditoria técnica dos vídeos prontos
python main.py purge      # limpa os temporários da produção
```

Os downloads e temporários ficam no SSD (`D:/VielaVice`); os vídeos prontos ficam em `exportacao`.

## Testes

```bash
python -m unittest discover -s tests
```

## Segurança

`.env`, `token*.json`, `client_secret*.json` e `cookies.txt` ficam fora do git (`.gitignore`) e nunca devem
ser enviados ao GitHub. Os dados do dia a dia (fila, decisões da Diretoria e textos dos vídeos) também ficam só
no computador.
