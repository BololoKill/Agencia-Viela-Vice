"""
Tela de Crescimento e a dica de rendimento na Diretoria (pedido de 25/11).
O painel.js roda no Node com uma página simulada, sem tocar no YouTube.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAINEL = Path(__file__).resolve().parent.parent / "painel.js"

SIMULACAO = r"""
const fs = require('fs'), vm = require('vm');
const elementos = {};
const el = id => elementos[id] || (elementos[id] = { id, innerHTML: '', innerText: '', textContent: '', className: '',
  value: '', style: {}, dataset: {}, disabled: false, pause() {}, removeAttribute() {}, load() {}, setAttribute() {},
  getAttribute: () => null, appendChild() {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false } });
const crescimento = { medido_em: '21:40', canais: [
  { id: '1', nome: 'Viela Vice (Principal - GTA 6)', arroba: '@VielaViceOfc', meta_inscritos: 1000,
    agora: { inscritos: 152, visualizacoes: 48000, videos: 40, medido_em: '2026-11-25 21:40' },
    desde_ontem: { inscritos: 12, visualizacoes: 3100 }, na_semana: { inscritos: 52, visualizacoes: 9000, desde: '19/11' },
    melhores_da_semana: [{ id: 'a', titulo: 'Fuga <insana>', tipo: 'short', views: 5400, likes: 300 }],
    criadores: [{ nome: 'Paulinho o Loko', media: 2000, videos: 2 }],
    media_short: { media: 1500, videos: 6 }, media_longo: { media: 900, videos: 1 } },
  { id: '2', nome: 'Viela Vice RP (Policia e Fugas)', arroba: '@VielaViceRP_GTA6', meta_inscritos: 1000, agora: null,
    desde_ontem: null, na_semana: null, melhores_da_semana: [], criadores: [],
    media_short: { media: 0, videos: 0 }, media_longo: { media: 0, videos: 0 } }] };
const foco = { '1': { short: { media: 1500, videos: 6, criadores: {
    'paulinho o loko': { nome: 'Paulinho o Loko', media: 2000, videos: 2 },
    'loud coringa': { nome: 'LOUD Coringa', media: 400, videos: 1 } } }, longo: { media: 900, videos: 1 } } };
const pendentes = [
  { arquivo: 'short-a.mp4', titulo: 'A', canal: '1', streamer: 'PAULINHO O LOKO', formato: 'dark', roteiro: { narracao: 'x' } },
  { arquivo: 'short-b.mp4', titulo: 'B', canal: '1', streamer: 'LOUD Coringa', formato: 'dark', roteiro: { narracao: 'x' } },
  { arquivo: 'short-c.mp4', titulo: 'C', canal: '1', streamer: 'Bistecone', formato: 'dark', roteiro: { narracao: 'x' } },
  { arquivo: 'longo-d.mp4', titulo: 'D', canal: '1', tipo: 'longo', formato: 'dark', roteiro: { abertura: 'x' } }];
const pedidos = [];
function resposta(corpo) { return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(corpo) }); }
function buscar(url) {
  pedidos.push(url);
  if (url === '/api/crescimento') return resposta(crescimento);
  if (url === '/api/data') return resposta({ videos: pendentes, foco, cotas: {}, cota_por_tipo: { longo: 1, short: 2 }, agendados: [], enviando: [] });
  return resposta({});
}
const contexto = { document: { getElementById: el, querySelectorAll: () => [], addEventListener() {}, hidden: false },
  fetch: buscar, AbortController, console, JSON, Promise, Object, Date, Math, String, Number,
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, confirm: () => true,
  navigator: {}, window: {}, iniciarEscritorio() {} };
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), contexto);
const esperar = () => new Promise(r => setImmediate(r));
const tela = () => el('m-txt').innerHTML;
(async () => {
  const r = {};
  contexto.abrirCrescimento(); await esperar(); await esperar();
  r.cresceu_desde_ontem = tela().includes('▲ +12') && tela().includes('▲ +3.100');
  r.semana_com_data = tela().includes('Desde 19/11') && tela().includes('▲ +52');
  r.meta = tela().includes('152 de 1.000 inscritos para monetizar (15%)');
  r.o_que_rende = tela().includes('Paulinho o Loko: média de <b>2.000</b>');
  r.titulo_escapado = tela().includes('Fuga &lt;insana&gt;');
  r.canal_sem_leitura = tela().includes('Primeira leitura em andamento');
  r.abrir_so_le_o_guardado = pedidos.filter(u => u === '/api/crescimento').length === 1;
  contexto.atualizarTudo(); await esperar(); await esperar();
  contexto.abrirAvaliacao(); await esperar(); await esperar();
  r.criador_acima_da_media = tela().includes('Shorts de <b>Paulinho o Loko</b>') && tela().includes('<b>acima</b>');
  vm.runInContext('idxAtual++; renderizarPlayer();', contexto);
  r.criador_abaixo_da_media = tela().includes('Shorts de <b>LOUD Coringa</b>') && tela().includes('<b>abaixo</b>');
  vm.runInContext('idxAtual++; renderizarPlayer();', contexto);
  r.criador_novo = tela().includes('Bistecone ainda não tem Short com 2 dias no ar');
  vm.runInContext('idxAtual++; renderizarPlayer();', contexto);
  r.top_tem_a_media_dos_tops = tela().includes('Os Tops deste canal fazem em média <b>900</b>');
  console.log(JSON.stringify(r));
})();
"""


@unittest.skipUnless(shutil.which("node"), "Node.js não está disponível")
class TestTelaDeCrescimento(unittest.TestCase):

    def test_tela_e_dica_da_diretoria(self):
        saida = subprocess.check_output(["node", "-e", SIMULACAO, str(PAINEL)], text=True, encoding="utf-8", timeout=60)
        resultado = json.loads(saida.strip().splitlines()[-1])
        falhas = [nome for nome, ok in resultado.items() if not ok]
        self.assertEqual(falhas, [], resultado)

    def test_botao_no_painel(self):
        html = (PAINEL.parent / "painel_vice.html").read_text(encoding="utf-8")
        self.assertIn('onclick="abrirCrescimento()"', html)
