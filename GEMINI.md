# Diretrizes do Projeto

- Responda sempre em português simples e objetivo.
- **PROIBIDO O USO DE MOVIEPY:** Nunca utilizar a biblioteca MoviePy para edição ou processamento de vídeos (utilizar sempre FFmpeg direto via linha de comando para garantir estabilidade, nitidez e evitar corrupção de imagens/acentos).

## Padrão de Referência Técnico (Vídeos / YouTube Shorts)

Com base na análise dos vídeos de referência (`3yGYehFfUP8` e `zrre7u9a6qM`), os padrões técnicos recomendados são:

- **Proporção (Aspect Ratio):** 9:16 (Vertical)
- **Resoluções Comuns:** 
  - Full HD: 1080x1920 (ex: `3yGYehFfUP8.mp4`)
  - HD: 720x1280 (ex: `zrre7u9a6qM.mp4`)
- **Taxa de Quadros (Frame Rate):** 30 fps (`30/1`)
- **Duração Média:** Variável para Shorts (ex: ~24s a ~41s)
- **Regra de Monetização / Duração Alvo:** 65 a 75 segundos.

## Lista Oficial de Streamers de GTA RP (Busca Automática)

- **Brasil:**
  - Paulinho o Loko
  - LOUD Coringa
  - Luqueta
  - Piozinho
  - Gabi Peixe
  - Biquinho
  - Bagualu
  - Alanzoka
  - Davy Jones (Gameplayrj)

- **Internacionais:**
  - xQc
  - JLTomy
  - Chatterbox
  - Lord_Kebun
  - Bác Gấu
  - RDjavi

## Regras Avançadas, Segurança e Transparência - Canal Viela Vice

1. **Transcrição:** Whisper `small`, só nos 6 minutos baixados de cada vídeo viral.
2. **Proteção Contra Strike (Monetização):** Inclusão automática de créditos (`"Créditos: vídeo de [criador] — [link do vídeo original]"`) e variação rotativa de hashtags para evitar detecção de spam.
3. **Segurança da API & Limite de Estoque (Rate Limiting & Storage):**
   - **Padrão dark de publicação em dois canais:** o principal (Viela Vice, GTA 6 no modo história) e o Viela Vice RP (GTA RP: polícia, fugas e facções). Por ciclo (que reinicia às 05:00) cada canal recebe 6 vídeos, 1 longo e 5 Shorts (pedido do dono de 01/12): no principal o longo às 17:00 e os Shorts às 09:00, 12:00, 15:00, 19:00 e 21:00; no RP tudo uma hora depois (longo às 18:00; Shorts às 10:00, 13:00, 16:00, 20:00 e 22:00). O envio pela API tem cota própria no Google, de 100 envios por dia no projeto (1 unidade cada), separada das 10.000 unidades das outras consultas: os 12 envios por dia cabem com folga. A produção reveza um ciclo para cada canal, cada um com o seu estoque, e cada vídeo só vai para o canal do seu formato. A Diretoria bloqueia o 2º longo e o 6º Short do dia em cada canal.
   - **Matéria-prima:** não se gravam mais lives. A busca pega os vídeos de GTA 6 em português mais vistos da semana (um por criador, com pelo menos 8 min) e baixa só 6 min de cada. Cada vídeo rende no máximo 1 Short e 1 trecho do Top 5 da semana, com crédito e link na descrição e o nome do criador na tela. Volume alto de vídeos parecidos é tratado pelo YouTube como conteúdo produzido em massa e pode tirar a monetização do canal inteiro.
   - **Busca dos virais (revisão de 01/12):** a busca pede os resultados num idioma para o qual o YouTube não traduz títulos (islandês), e cada vídeo chega com o título original; pedidos em inglês, 28 de 40 vídeos brasileiros chegavam traduzidos e eram descartados como gringos. O idioma do título é decidido pelas palavras de português, inglês, espanhol e francês. Cada busca olha 40 resultados por pesquisa e guarda os achados que sobram para os próximos ciclos; uma busca nova só acontece quando os guardados acabam e já passaram 45 min da última (antes o canal RP buscava a cada 2 min o dia todo, o que também chama o bloqueio anti-robô). Ciclo sem nada para fazer espera 5 min e não conta como erro.
   - **Top da semana:** os vídeos guardados do canal disputam o Top do mais visto para o menos visto, um de cada criador primeiro; quem não tem trecho bom passa a vaga para o próximo (antes ele tentava sempre os mesmos 5 e não fechava).
   - **Download do trecho:** a imagem e o som descem separados e são juntados sem recodificar. O som é recodificado no corte (é rápido, só áudio) para começar no instante exato, e a imagem vem de preferência em MP4, que guarda o ponto certo do corte: copiado sem recodificar, o som começava no ponto de acesso anterior do arquivo do YouTube e a voz saía de 3 a 8 s depois da boca (regressão de 26/11, Top 4 do canal RP). Parte que chega mais longa que o trecho pedido é recusada. Se o YouTube derruba a conexão, o FFmpeg continua de onde parou; a parte que chega cortada é baixada de novo sozinha (o som leva segundos, a imagem leva minutos). Um trecho já conferido sem fala do criador em português fica guardado por 30 dias e não é baixado de novo. Os downloads e os arquivos temporários ficam no SSD (`D:/VielaVice`), poupando o HD do Windows.
   - **Limite de Estoque (2 dias de publicação = 12 vídeos por canal):** Antes de buscar ou baixar qualquer vídeo viral, o robô (`src/pipeline/worker.py`) verifica a pasta `exportacao`. Com 10 Shorts e 2 longos do canal prontos esperando a Diretoria, a produção daquele canal pausa e só volta quando o estoque baixar. Cada ciclo faz até 5 Shorts e 1 Top.
4. **Descoberta Dinâmica & Limpeza:** Monitoramento de novos criadores (`streamers_descobertos.json`) e limpeza automática da pasta `video-bruto`.
5. **Transparência Total (Afiliados e Cupons):** O painel (`src/web/app.py`, com `afiliados_config.json`) gerencia links de afiliado e cupons gamer, incluindo automaticamente o aviso de transparência no final da descrição: `"Transparência: Links de afiliado oficiais. Comprando por aqui você apoia o canal sem pagar nada a mais."`.
6. **Canal dark com narração própria:** cada vídeo ganha roteiro escrito pela IA a partir da transcrição (título, gancho e narração). No Short, a narração do roteiro abre o vídeo sobre o jogo; o longo é o Top 5 da semana, em contagem regressiva: abre com uma montagem dos ~2 s mais fortes de cada vídeo e a abertura narrada, e cada capítulo começa com o cartão "5º LUGAR" + nome do criador (com whoosh) e o narrador apresentando o trecho (som do jogo abaixado para 18%, fala do narrador e nome do criador escritos na tela). Cada vídeo do Top chega no mesmo volume; a marca fica embaixo, à direita, fora da câmera do streamer; o longo sai em 1080p a 10 Mbps. Não existe mais o formato antigo: sem roteiro válido o vídeo não é feito, e com a IA fora do ar a produção espera ela voltar, sem baixar nada. A Diretoria recusa vídeo sem narração própria.
7. **Short narrado no padrão dos grandes canais (crítica de editor de 25/11):** o Short abre com os 2 ou 3 segundos mais fortes do vídeo (o `momento_forte` que o roteirista aponta, sempre da parte final do que vai ao ar), segue com a narração de abertura sobre o jogo que vem antes do corte e então a fala do streamer. O narrador volta 2 vezes no meio, com a imagem parada aproximando devagar e a fala dele escrita em amarelo, sempre num respiro do streamer (nunca por cima da fala), e fecha com uma pergunta para o público comentar. No fecho, o título dá lugar ao convite `"INSCREVA-SE NO <canal>"` do canal certo. Sem os comentários do meio e o fecho o roteiro é pedido de novo. Fora do roteiro, a chamada `exportacao/cta.mp3` (*"Se você curtiu o vídeo, já deixa o like e se inscreva no canal!"*) só entra como fecho de reserva.
8. **Estética Híbrida Viela Vice & Qualidade Máxima sem Pressa:**
   - **Base Visual:** o jogo ocupa 70% da tela (recorte 4:5 do centro, 1080x1350), que deixa de fora a câmera do streamer e os enfeites das bordas; fundo blur escuro só nas faixas de cima e de baixo. Título no topo (sempre uma frase curta e chamativa baseada no momento do vídeo, nunca genérica) em até 2 linhas equilibradas, com a maior letra que couber. A marca e o @ real do canal (`@VielaViceOfc` ou `@VielaViceRP_GTA6`) ficam à direita, abaixo do título e acima dos botões do YouTube.
   - **Qualidade Máxima (FFmpeg & Whisper):** Transcrição de alta precisão usando Whisper `--model small` (em vez de base). Renderização via FFmpeg com alta qualidade visual (`-crf 18 -preset medium`) e áudio limpo de alta fidelidade (`-b:a 192k`).
   - **Resfriamento do Sistema:** Pausas curtas (`time.sleep(5)`) entre processos pesados para evitar sobrecarga ou travamento do notebook.
   - **Ritmo e Legendas:** Corte dinâmico de silêncios/pausas, enquadramento que alterna entre aberto e fechado a cada 2 ou 3 segundos (mais fechado nas palavras fortes) e legendas modernas de **até 3 palavras** por vez sobre o jogo (com destaque em amarelo e box preto), já com as palavras que a transcrição ouviu errado corrigidas pelo roteirista.
   - **Censura Rigorosa:** os palavrões (como "porra", "caralho", "viado", "merda", "puta", etc.) viram bipe no som e saem da legenda; nos títulos e descrições continuam com asteriscos.
   - **Som:** -14 LUFS e pico real abaixo de -1 dB (limitador com teto de -3 dB na taxa normal de amostras e sem o nível automático do FFmpeg, que devolvia o pico a 0 dB), com rampa curta em cada emenda para não estalar.
   - **Legenda única:** vídeo de canal de cortes que já vem com legenda de edição na imagem não vira Short (ficaria com duas legendas); entra só no Top. Correção de legenda só vale quando a palavra certa soa como a ouvida: chute da IA fica de fora.
   - **Jogo em ação:** trecho que é quase todo mapa, menu, inventário ou tela de carregamento não vira Short; o sistema tenta o próximo melhor trecho do mesmo vídeo (até 3) e, se nenhum servir, o vídeo entra só no Top.
9. **Política Rigorosa de Economia de Espaço (Notebook):**
   - **No Robô (`src/pipeline/worker.py` e `renderer.py`):** Limpeza automática de todos os arquivos pesados da pasta de trabalho (`D:/VielaVice/video-bruto`) e dos intermediários (`.ass`, `.wav`, `.mp3`, partes do vídeo) depois de cada render, preservando apenas os vídeos finais em `exportacao` e `exportacao/cta.mp3`.
   - **No Painel (`src/web/app.py`):** Assim que o vídeo é autorizado/agendado, o arquivo `.mp4` correspondente é apagado da pasta `exportacao` para liberar espaço, registrando título e link/status em `historico.txt`.

- **Ganchos de Título:** Priorizar frases curtas e impactantes nos primeiros 3 segundos baseadas em reviravoltas ou confrontos no GTA RP.

- **Horários de Pico:** Priorizar agendamentos nos horários de maior retenção (18:00 e 21:00).


## Equipe da agência: cada pessoa do escritório é uma etapa da produção

No escritório só ficam as 8 pessoas da equipe; os figurantes de volume saíram. Quando uma etapa começa, quem cuida dela fala no escritório e aparece em "Produção agora". O botão "Equipe e funções" do painel explica tudo ao dono.

1. **Bruno (Olheiro de Virais):** busca os vídeos de GTA 6 em português mais vistos da semana, com pelo menos 100 mil visualizações e um por criador.
2. **Caio (T.I. e Downloads):** baixa só 6 minutos de cada vídeo viral e cuida do disco e do Suporte T.I.
3. **Camila (Curadoria e Auditoria):** confere com a IA de imagem se é mesmo GTA 6 e audita cada vídeo pronto (imagem, som e sincronia) antes da Diretoria. Vídeo com defeito é apagado.
4. **Thiago (Roteirista e Narrador):** transcreve a fala do criador e escreve com a IA o título, o gancho e a narração. Sem narração própria nenhum vídeo é feito.
5. **Lucas (Editor de Shorts):** monta um Short de 45 a 60 segundos por vídeo viral.
6. **Mariana (Editora do Top 5):** monta o vídeo longo "Top 5 da semana", de 8min30, em contagem regressiva e com o nome de cada criador na tela.
7. **Dr. Ricardo (Diretoria):** é a aprovação do dono. Nada vai ao YouTube sem ela, e o que for rejeitado é apagado.
8. **Beatriz (Publicação e Horários):** agenda o que foi aprovado: por canal, 1 longo às 17:00 e 5 Shorts, às 09:00, 12:00, 15:00, 19:00 e 21:00 (no RP, uma hora depois).

O Gordão é o mascote da Green Room e não tem etapa na produção.
