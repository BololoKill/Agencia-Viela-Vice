# SPEC-004: Padrão de edição, busca de GTA 6 e estrelas por canal

## Pedido

Os Shorts saíam sem marca visível e sem a narração final, a edição estava abaixo dos grandes canais, as estrelas sumiram do painel do gerente e a busca precisava priorizar lives e vídeos novos de GTA 6.

## Diagnóstico do Short analisado

| Problema | Evidência |
|----------|-----------|
| Narração final inaudível | O `cta.mp3` tem a fala, mas a transcrição dos últimos 8 segundos veio vazia |
| Marca quase invisível | Apenas `@VielaVice` pequeno, encostado nas legendas |
| Tela preta no meio do vídeo | 2,7 s detectados entre 29,0 s e 31,7 s |
| Legenda cobrindo a imagem | Frases inteiras em até 3 linhas |
| Intro baixa | Volume médio de -30 dB, contra -22 dB no restante |
| Gameplay cortado | Vídeo 16:9 recortado direto para 9:16 |
| Momentos sem critério | Sempre os primeiros trechos da janela analisada |

## Crítica de editor dos Shorts (25/11)

| Problema | Evidência |
|----------|-----------|
| Jogo pequeno na tela | O gameplay ocupava 42% da altura do celular |
| Câmera do streamer cortada | Rosto pela metade, logos e o celular do jogo cortados nas bordas |
| Começo não mostrava o que o título prometia | "Fuga insana" com um carro andando tranquilo |
| Narrador só nos 5 primeiros segundos | Risco de "conteúdo reutilizado" no YouTube |
| Legenda e título com erro de transcrição | "JOELHERIA", "UM ZOOLOGIO", "DE OS HOSPITALES", palavrão com asteriscos |
| Imagem parada | Short do alanzoka sem nenhuma troca de imagem em 60 s |
| Chamada final de 4 s | Quebrava a repetição do Short e dizia "VIELA VICE" no canal RP; o `@VielaVice` nem é o @ dos canais |
| Título com palavra sozinha | "FUGA IMPOSSÍVEL NO / GTA!" |
| Som estourando | Pico real de +0,2 e +0,6 dB: o `alimiter` vem com o nível automático ligado |

## Requisitos

### Edição

1. Layout 1080x1920: o jogo ocupa 70% da tela (recorte 4:5 do centro, 1080x1350), sem a câmera do streamer e os
   enfeites das bordas; fundo desfocado escuro só nas faixas de cima e de baixo.
2. Título-gancho no topo, em até 2 linhas equilibradas (nenhuma palavra sozinha, nenhuma linha terminando em
   preposição), com a maior letra que couber; o nome do criador aparece embaixo dele na abertura.
3. Legendas de até 3 palavras sobre o jogo, com a palavra falada em destaque amarelo sobre box preto, acima dos
   botões e do texto que o YouTube desenha por cima do Short.
4. As palavras que a transcrição ouviu errado são corrigidas pelo roteirista; palavrão vira bipe e sai da legenda.
5. Logo da Viela Vice e o @ real do canal (`@VielaViceOfc` no principal, `@VielaViceRP_GTA6` no RP) visíveis do início
   ao fim, à direita, abaixo do título.
6. Pausas longas e telas pretas removidas do corte.
7. O enquadramento alterna entre aberto e fechado a cada 2 ou 3 segundos, numa emenda ou no começo de uma frase, e
   fecha mais nas palavras fortes.
8. Ordem do Short: abertura forte (os 1,6 a 3 s mais intensos, da parte final do que vai ao ar, com o som original),
   narração de abertura sobre o jogo que vem antes do corte, fala do streamer com 2 entradas do narrador no meio e o
   fecho do narrador com uma pergunta. As entradas do narrador param a imagem (que aproxima devagar) num respiro da
   fala: o streamer nunca é coberto. A fala do narrador aparece escrita em amarelo.
9. No fecho, o título dá lugar ao convite "INSCREVA-SE NO <canal>" do canal certo; o Short fica abaixo de 1 minuto.
10. Áudio padronizado em -14 LUFS e pico real abaixo de -1 dB, com rampa de 6 ms em cada emenda.
11. Render final em `-crf 18 -preset medium` e transcrição com Whisper `small`.
12. Cortes escolhidos pela intensidade da fala, sem sobreposição: o Short usa os ~40 s mais intensos, que é o que
    cabe com o narrador, e o roteirista lê exatamente o que vai ao ar.
13. Imagem, som e legendas usam os mesmos cortes, alinhados em quadros inteiros.
14. Vídeo com som e imagem fora de sincronia é recusado antes de entrar na fila.
15. O roteiro do Short traz título, gancho, momento forte, narração de abertura (sem saudação), 2 comentários com o
    segundo em que entram, o fecho e as correções da legenda; sem os comentários e o fecho ele é pedido de novo.
16. Correção de legenda só vale quando a palavra certa soa como a que a transcrição ouviu (50% de semelhança ou mais):
    "joelheria" vira "joalheria", mas um chute da IA ("d'endalor" para "da facção", 38%) fica de fora. A IA também
    não corrige gíria, nome nem concordância da fala do streamer. (Revisão de 26/11.)
17. Vídeo que já vem com legenda de edição na imagem (canal de cortes) não vira Short, porque ficaria com duas
    legendas: ele entra só no Top e a vaga do Short passa para o próximo vídeo. A conferência por imagem que já
    existe diz isso, sem consulta a mais; a legenda pequena do próprio jogo nas cenas de história não conta.
    (Revisão de 26/11: Short do O Loko Clips.)
18. O teto do som é 0,70 (-3 dB), limitado na taxa normal de amostras: na revisão de 26/11, limitar com 4x de
    amostras e voltar recriava o pico (-0,4 dB num grito); com o teto novo o pior caso medido ficou em -2,0 dB.
19. Antes de montar o Short, 4 imagens do trecho escolhido vão para a IA de imagem: se 3 ou mais mostram o mapa em
    tela cheia, o menu de pausa, o inventário ou a tela de carregamento, o sistema tenta o próximo melhor trecho (até
    3). Se os 3 forem assim, o vídeo entra só no Top e a vaga do Short passa para o próximo vídeo. O celular do
    personagem, o chat e a câmera do streamer não contam. Sem a IA, o trecho segue. (Revisão de 26/11: Short do
    helicóptero do LipaoGamer, uns 45 s na tela do mapa.)
20. O roteiro do Short não cita o canal: Viela Vice é o nome dos canais, não um lugar do jogo, e o Short já termina
    com "Inscreva-se no Viela Vice". Roteiro que cita o canal é pedido de novo. (Revisão de 26/11: um Short do canal
    RP abriu com "uma confusão daquelas na Viela Vice", como se fosse a cidade.)

### Busca

1. Matéria-prima: os vídeos de GTA 6 em português mais vistos da semana; com a semana aproveitada, os do mês. Lives não são mais gravadas.
2. Títulos fora do tema são ignorados: contagem regressiva, GTA 5 e transmissões em outro idioma, inclusive em espanhol.
   Se o começo do vídeo mostrar outro jogo, o meio é conferido antes de descartá-lo: live às vezes começa
   com outro jogo enquanto o GTA 6 não abre. A IA de imagem confunde GTA V com GTA 6 (mesma interface):
   um veredito de GTA V não descarta o vídeo, e a palavra final é da Diretoria.
3. De cada vídeo viral são baixados só 6 minutos; um criador entra no máximo uma vez por ciclo.
   Paulinho o Loko, LOUD Coringa e Bistecone são buscados em todo ciclo, nos dois canais; os outros criadores
   da lista são sorteados nas vagas que sobram (6 criadores por ciclo).
   A imagem e o som descem separados. Se o YouTube derruba a conexão, o download continua de onde parou,
   e a parte que chega cortada é baixada de novo sozinha. Se o FFmpeg cair no meio, a parte é baixada de novo uma vez.
4. Áudio que não esteja em português é descartado antes do render.
5. Um trecho conferido sem fala do criador em português fica guardado por 30 dias (`trechos_sem_fala.json`) e não é
   baixado de novo: o próximo ciclo vai direto para o outro trecho do vídeo.
6. Os downloads e os arquivos temporários ficam no SSD (`D:/VielaVice/video-bruto`), que é mais rápido e poupa o HD do
   Windows; sem o SSD, ficam na pasta do projeto. Os vídeos prontos continuam em `exportacao`.
7. Bloqueio anti-robô do YouTube pausa a busca e os downloads por 2 horas, sem login e sem tentar driblar o bloqueio.
   A pausa fica guardada (`pausa_youtube.json`) e continua valendo depois de um reinício; o painel mostra até que horas.
8. Vídeo com restrição de idade ou só para membros do canal não é bloqueio: sai da busca na hora, sem pausar o YouTube.
9. Revisão de 01/12 (a busca voltava vazia: 302 buscas, 299 vazias, uma a cada 2 min no canal RP):
   - os resultados são pedidos num idioma para o qual o YouTube não traduz títulos (islandês): cada vídeo chega com o
     título original. Pedidos em inglês, 28 de 40 vídeos brasileiros chegavam traduzidos ("MY ENEMY TURNED INTO THIS
     in GTA RP") e eram descartados como gringos; pedidos em português, os gringos é que chegavam traduzidos.
     Visualizações, duração e canal vêm iguais em qualquer idioma;
   - o idioma do título é decidido pelas palavras de português, inglês, espanhol e francês: entram títulos como
     "FIZ UM ATAQUE na FAVELA no GTA RP", que a lista antiga recusava; o áudio ainda é conferido depois do download;
   - cada pesquisa olha 40 resultados (eram 20, todos já usados);
   - os achados que sobram ficam guardados (`candidatos_virais.json`) e servem aos próximos ciclos; uma busca nova no
     YouTube só acontece quando eles acabam e já passaram 45 min da última, e a lista é refeita a cada 6 horas.
10. O som do trecho é recodificado no corte para começar no instante pedido; a imagem vem de preferência em MP4.
    Regressão de 26/11 (Top 4 do canal RP): copiado sem recodificar, o som começava no ponto de acesso anterior do
    arquivo do YouTube, e a voz saía de 3 a 8 s depois da boca do streamer. Parte que chega mais longa que o trecho
    pedido é recusada.

### Dois canais

1. O canal principal (Viela Vice) é o GTA 6 no modo história; o Viela Vice RP é o GTA RP: polícia, fugas e facções
   nos servidores de roleplay, que rodam no GTA V.
2. A produção reveza um ciclo para cada canal. Cada canal tem o seu estoque (10 Shorts e 2 longos), e o canal com o
   estoque cheio passa a vez.
3. A busca do RP pega só títulos de roleplay ("RP", "roleplay"), e a do principal deixa os vídeos de roleplay de fora.
   No RP o GTA V é o jogo esperado: a conferência por imagem só recusa outro jogo com certeza.
4. Roteiro, títulos, convite e hashtags seguem o formato do canal. Cada vídeo só vai para o canal para o qual foi feito.
5. Horários do RP: Shorts às 10:00, 13:00, 16:00, 20:00 e 22:00 e o longo às 18:00, uma hora depois do principal.

### Produção e estoque

1. Cada ciclo produz até 5 Shorts (um por vídeo viral) e 1 vídeo longo Top 5 da semana, com um trecho de cada vídeo.
   Os vídeos guardados do canal disputam o Top do mais visto para o menos visto, um de cada criador primeiro; quem
   não tem trecho bom passa a vaga para o próximo. Regressão de 01/12: o Top tentava sempre os mesmos 5 mais vistos,
   2 deles sem trecho bom, e não fechava com 15 vídeos guardados (7 do mesmo criador).
   Ciclo sem nada para fazer (Shorts já feitos, Top sem vídeos suficientes, sem viral novo) não é erro: o painel
   diz que espera vídeos novos e o próximo ciclo vem em 5 min.
   Só entra no ciclo o vídeo com um momento seguido de fala para Short ou para o Top; fala espalhada em pedaços
   curtos não conta. O vídeo que não rende Short passa a vaga para o próximo.
   Os vídeos já baixados e transcritos que não entraram no Top ficam guardados por 4 dias (reserva no SSD) e
   entram no próximo ciclo do mesmo canal, que só busca o que falta; quem já virou Short entra só no Top.
2. A fila guarda no máximo 12 vídeos por canal, 2 dias de publicação: 10 Shorts e 2 longos.
3. Vídeos longos são horizontais, com 8min30, abertura narrada e chamada final. São montados em 1280x720 (a resolução
   dos downloads) e entregues em 1920x1080 com taxa de 10 Mbps (máx. 14): o YouTube dá ao 1080p uma versão de qualidade
   bem maior que ao 720p, e o arquivo fica menor que antes (era 1,1 GB a 17,7 Mbps).
   Crítica de editor do Top 5 de 25/11 e o que mudou:
   - abria num menu de troca de roupa: agora abre com uma montagem dos ~2 s mais fortes de cada vídeo, na ordem da
     contagem, com o título "TOP 5 DA SEMANA" e o narrador por cima (o som da montagem fica baixinho, não mudo);
   - a marca tampava a câmera do streamer (canto de cima, à direita): agora fica embaixo, à direita, menor, com o @ real;
   - nada marcava as posições: cada capítulo abre com o cartão "5º LUGAR" e o nome do criador, com whoosh;
   - o 1º lugar saiu ~7 dB mais baixo: cada vídeo é levado ao mesmo volume (-16 LUFS) antes da mixagem;
   - pico real de +1,1 dB: limitador sem o nível automático, abaixo de -1 dB;
   - título genérico ("As Melhores Dicas e Descobertas...") e abertura com "Fala galera": o título começa com
     "TOP 5" e promete o momento do 1º lugar, a abertura vai direto ao ponto e cada capítulo tem de 8 a 16 palavras;
   - capítulos da descrição cortados no meio da frase: agora "Abertura: os destaques da semana" e "5º lugar: <criador>".
4. Toda descrição traz o crédito e o link do vídeo original, e o longo mostra o nome de cada criador na tela.
5. Falas fora do português não entram em legendas, títulos nem cortes.

### Estrelas

1. Padrão dark em dois canais: o principal (GTA 6) e o Viela Vice RP (GTA RP). Cada um recebe 6 vídeos por ciclo,
   1 longo e 5 Shorts (pedido do dono de 01/12; eram 3), e mostra de 0 a 6 estrelas conforme os envios.
   No principal o longo é publicado às 17:00 e os Shorts às 09:00, 12:00, 15:00, 19:00 e 21:00; o 2º longo ou o 6º
   Short do dia no mesmo canal é recusado. O envio pela API tem cota própria no Google: 100 envios por dia no projeto,
   1 unidade cada, separada das 10.000 unidades das outras consultas (os 12 envios diários cabem com folga).
2. O ciclo da cota reinicia às 05:00.
3. Só contam os vídeos realmente enviados ao YouTube.
4. O painel do gerente mostra as estrelas do canal escolhido e bloqueia o envio quando o tipo do vídeo já completou o dia.
5. O servidor também recusa envios acima da cota.
6. O botão de estrelas e o contador "Envios de Hoje" refletem os números reais.
7. A estrela é gasta no momento do envio, mesmo que a publicação esteja agendada para outro dia.
8. Um vídeo agendado não volta a contar quando é publicado em um ciclo posterior.
9. Sem confirmação da cota no YouTube, o envio é cancelado.
10. Cada canal tem a própria grade de horários por tipo de vídeo, sempre com horários futuros.
11. Vídeo sem narração própria (formato antigo) não é produzido nem aprovado.

### Crescimento dos canais (pedido de 25/11)

1. O botão "Crescimento dos canais" mostra, para cada canal: inscritos, visualizações e vídeos de agora, quanto
   subiu desde ontem e na semana, a meta de 1.000 inscritos para monetizar, os 3 vídeos mais vistos da semana e
   "o que mais rende": a média de visualizações dos Shorts, dos Tops e de cada criador.
2. Não é um histórico: a cada leitura os números novos substituem os antigos. Do canal fica um número por dia da
   última semana (para mostrar o crescimento); de cada vídeo, só a contagem de agora, e vídeos com mais de 60 dias
   saem da conta. O arquivo é `crescimento_canais.json`, fora do git.
3. Na Diretoria, cada vídeo mostra quanto os Shorts daquele criador costumam render no canal (acima ou abaixo da
   média do canal), ou que o criador ainda não tem resultado; o Top mostra a média dos Tops do canal. Só contam
   vídeos com 2 dias ou mais no ar.
4. Abrir a tela ou a Diretoria não pede nada ao YouTube e não usa IA: só lê o que está guardado. A leitura roda
   sozinha em segundo plano (canais a cada 3 horas, vídeos a cada 6), gasta umas 30 unidades por dia das 10.000 da
   cota (os envios usam 9.600) e espera quando a cota do dia acaba. A leitura dos números do topo do painel também
   alimenta o crescimento, sem consulta a mais.

### Escritório virtual

1. O cenário é desenhado em código (`escritorio.js`), com tema neon de pôr do sol, e cada móvel ocupa espaço real no piso.
2. No escritório só ficam as 8 pessoas da equipe, e cada uma cobre uma etapa real da produção: Bruno (busca dos virais),
   Caio (download e computador), Camila (curadoria e auditoria), Thiago (roteiro e narração), Lucas (Shorts),
   Mariana (Top 5 da semana), Dr. Ricardo (Diretoria, a aprovação do dono) e Beatriz (publicação e horários).
   Os figurantes de volume saíram.
3. Quando uma etapa começa, quem cuida dela fala no escritório e aparece em "Produção agora". Clicar numa pessoa mostra
   a função dela; o botão "Equipe e funções" explica como um vídeo nasce e o que faz cada botão do painel.
4. Os personagens desviam dos móveis e uns dos outros, tomam café, usam o celular e conversam.
5. O Gordão, de terno VIP verde, é o mascote da Green Room e não tem etapa na produção: descansa no sofá, joga sinuca,
   pega bebida no freezer, vai ao bar, toca nas pickups, joga arcade e pebolim e dança.
6. A Green Room tem bar, freezer de bebidas, mesa de sinuca, pickups, arcades e pebolim.
7. Cada personagem tem aparência própria, com proporção humana e iluminação realista.
8. O botão de produção funciona como play/pause e mostra a bolinha verde com "PRODUZINDO" quando a produção está ligada.
9. O topo do painel mostra os vídeos na Diretoria, a publicação de hoje e os números reais do canal no YouTube,
   consultados em segundo plano no máximo uma vez por hora.

## Como testar

```powershell
python -m unittest discover -s tests
```
