"""
Crescimento dos canais no painel (pedido de 25/11): acompanhar quanto cada canal cresce e saber o que mais rende
na hora de aprovar na Diretoria. Não é um histórico: os números novos substituem os antigos, e do canal fica só
um número por dia da última semana. Abrir a tela não pede nada ao YouTube.
"""
import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from apoio import AmbienteIsolado
from src.youtube import crescimento
import src.web.app as web


def video(vid, canal="1", views=100, horas_no_ar=72, segundos=59, publico=True):
    publicado = (datetime.now(timezone.utc) - timedelta(hours=horas_no_ar)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": vid, "snippet": {"title": f"Vídeo {vid}", "publishedAt": publicado},
            "statistics": {"viewCount": str(views), "likeCount": "5", "commentCount": "2"},
            "contentDetails": {"duration": f"PT{segundos // 60}M{segundos % 60}S"},
            "status": {"privacyStatus": "public" if publico else "private"}}


class TestSemHistorico(AmbienteIsolado):

    def _dados(self):
        return json.loads(crescimento.CRESCIMENTO_FILE.read_text(encoding="utf-8"))

    def test_canal_guarda_so_um_numero_por_dia_da_ultima_semana(self):
        inicio = datetime(2026, 11, 1, 10, 0)
        for dia in range(12):
            for hora in (0, 6):
                crescimento.registrar_canal("1", {"inscritos": 100 + dia, "visualizacoes": 1000 + dia, "videos": 5},
                                            inicio + timedelta(days=dia, hours=hora))
        canal = self._dados()["canais"]["1"]
        self.assertEqual(len(canal["dias"]), crescimento.DIAS_DE_CRESCIMENTO, "o que passa da semana é apagado")
        self.assertEqual(min(canal["dias"]), "2026-11-05")
        self.assertEqual(canal["agora"]["inscritos"], 111, "o número de agora substitui o anterior")

    def test_video_guarda_so_a_contagem_de_agora(self):
        crescimento.registrar_videos("1", [video("a", views=100)])
        crescimento.registrar_videos("1", [video("a", views=350)])
        videos = self._dados()["videos"]
        self.assertEqual(videos["a"]["views"], 350)
        self.assertNotIn("medicoes", videos["a"])

    def test_video_velho_e_video_ainda_privado_ficam_de_fora(self):
        crescimento.registrar_videos("1", [video("velho", horas_no_ar=24 * 70), video("agendado", publico=False),
                                           video("longo", segundos=511)])
        videos = self._dados()["videos"]
        self.assertEqual(set(videos), {"longo"})
        self.assertEqual(videos["longo"]["tipo"], "longo")


class TestFocoDaDiretoria(AmbienteIsolado):
    """Na Diretoria, cada vídeo mostra quanto os vídeos daquele criador costumam render no canal."""

    def setUp(self):
        super().setUp()
        aprovados = [("v1", "short-paulinho-1.mp4", "PAULINHO O LOKO"), ("v2", "short-paulinho-2.mp4", "Paulinho o Loko"),
                     ("v3", "short-coringa-1.mp4", "LOUD Coringa"), ("v5", "longo-top5-semana-1.mp4", "Top da semana")]
        self.agendados_file.write_text(json.dumps([{"filename": nome, "youtube_id": vid, "canal": "1"}
                                                   for vid, nome, _ in aprovados]), encoding="utf-8")
        (self.raiz / "metadados_cortes.json").write_text(json.dumps({nome: {"streamer": criador}
                                                                      for _, nome, criador in aprovados}), encoding="utf-8")
        crescimento.registrar_videos("1", [video("v1", views=3000), video("v2", views=1000), video("v3", views=400),
                                           video("v4", views=50, horas_no_ar=5), video("v5", views=900, segundos=511)])

    def test_media_de_cada_criador_junta_o_mesmo_nome_escrito_diferente(self):
        foco = crescimento.foco_da_diretoria()["1"]
        paulinho = foco["short"]["criadores"]["paulinho o loko"]
        self.assertEqual((paulinho["media"], paulinho["videos"]), (2000, 2))
        self.assertEqual(foco["short"]["criadores"]["loud coringa"]["media"], 400)

    def test_video_com_menos_de_dois_dias_ainda_nao_entra_na_media(self):
        foco = crescimento.foco_da_diretoria()["1"]
        self.assertEqual(foco["short"]["videos"], 3)
        self.assertEqual(foco["short"]["media"], round((3000 + 1000 + 400) / 3))

    def test_top_da_semana_tem_a_media_dele(self):
        foco = crescimento.foco_da_diretoria()["1"]
        self.assertEqual((foco["longo"]["media"], foco["longo"]["videos"]), (900, 1))
        self.assertNotIn("top da semana", foco["short"]["criadores"])

    def test_diretoria_recebe_o_foco_e_o_criador_de_cada_video(self):
        (self.export_dir / "short-coringa-9.mp4").write_bytes(b"x")
        metadados = json.loads((self.raiz / "metadados_cortes.json").read_text(encoding="utf-8"))
        metadados["short-coringa-9.mp4"] = {"streamer": "LOUD Coringa", "canal": "1", "formato": "dark"}
        (self.raiz / "metadados_cortes.json").write_text(json.dumps(metadados), encoding="utf-8")
        dados = web.app.test_client().get("/api/data").get_json()
        pendente = next(v for v in dados["videos"] if v["arquivo"] == "short-coringa-9.mp4")
        self.assertEqual(pendente["streamer"], "LOUD Coringa")
        self.assertEqual(dados["foco"]["1"]["short"]["criadores"]["loud coringa"]["media"], 400)


class TestTelaDeCrescimento(AmbienteIsolado):

    def test_mostra_quanto_cresceu_desde_ontem_e_na_semana(self):
        hoje = datetime.now()
        for dias_atras, inscritos in ((6, 100), (1, 140), (0, 152)):
            crescimento.registrar_canal("2", {"inscritos": inscritos, "visualizacoes": inscritos * 10, "videos": 9},
                                        hoje - timedelta(days=dias_atras))
        rp = next(c for c in crescimento.resumo(hoje)["canais"] if c["id"] == "2")
        self.assertEqual(rp["agora"]["inscritos"], 152)
        self.assertEqual(rp["desde_ontem"]["inscritos"], 12)
        self.assertEqual(rp["na_semana"]["inscritos"], 52)
        self.assertEqual(rp["arroba"], "@VielaViceRP_GTA6")
        self.assertEqual(rp["meta_inscritos"], 1000)

    def test_canal_ainda_sem_medicao_nao_quebra_a_tela(self):
        canais = crescimento.resumo()["canais"]
        self.assertEqual([c["agora"] for c in canais], [None, None])
        self.assertIsNone(canais[0]["desde_ontem"])

    def test_melhores_da_semana_sao_os_mais_vistos_publicados_nos_ultimos_7_dias(self):
        crescimento.registrar_videos("1", [video("a", views=10, horas_no_ar=30), video("b", views=500, horas_no_ar=50),
                                           video("c", views=90, horas_no_ar=100), video("d", views=9000, horas_no_ar=24 * 9),
                                           video("e", views=40, horas_no_ar=60)])
        principal = crescimento.resumo()["canais"][0]
        self.assertEqual([v["id"] for v in principal["melhores_da_semana"]], ["b", "c", "e"])

    def test_abrir_a_tela_nao_pede_nada_ao_youtube(self):
        with mock.patch.object(crescimento, "build", side_effect=AssertionError("não pode consultar o YouTube")), \
                mock.patch.object(crescimento, "obter_credenciais", side_effect=AssertionError("não pode autenticar")):
            resposta = web.app.test_client().get("/api/crescimento")
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.get_json()["canais"]), 2)


class TestLeituraEmSegundoPlano(AmbienteIsolado):

    def _youtube(self):
        youtube = mock.MagicMock()
        youtube.channels().list().execute.return_value = {"items": [{
            "statistics": {"subscriberCount": "7", "viewCount": "2500", "videoCount": "12"},
            "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]}
        youtube.playlistItems().list().execute.return_value = {"items": [{"contentDetails": {"videoId": "a"}}]}
        youtube.videos().list().execute.return_value = {"items": [video("a", views=77)]}
        youtube.reset_mock()
        return youtube

    def test_leitura_completa_gasta_tres_unidades_por_canal(self):
        youtube = self._youtube()
        with mock.patch.object(crescimento, "obter_credenciais", return_value=object()), \
                mock.patch.object(crescimento, "build", return_value=youtube):
            self.assertTrue(crescimento.ler_canal("1", com_videos=True))
        chamadas = (youtube.channels().list.call_count + youtube.playlistItems().list.call_count +
                    youtube.videos().list.call_count)
        self.assertEqual(chamadas, 3)
        dados = json.loads(crescimento.CRESCIMENTO_FILE.read_text(encoding="utf-8"))
        self.assertEqual(dados["canais"]["1"]["agora"]["inscritos"], 7)
        self.assertEqual(dados["videos"]["a"]["views"], 77)

    def test_com_a_cota_do_dia_no_fim_a_leitura_espera(self):
        (self.raiz / "cotas_youtube.json").write_text(json.dumps({"api_esgotada": True}), encoding="utf-8")
        with mock.patch.object(crescimento, "ler_canal") as ler:
            resultado = crescimento.atualizar(com_videos=True)
        ler.assert_not_called()
        self.assertEqual(resultado, {"1": None, "2": None})

    def test_falha_de_um_canal_nao_impede_o_outro(self):
        def ler(canal_id, com_videos=False):
            if canal_id == "1":
                raise OSError("sem internet")
            return True

        with mock.patch.object(crescimento, "ler_canal", side_effect=ler):
            self.assertEqual(crescimento.atualizar(), {"1": None, "2": True})
