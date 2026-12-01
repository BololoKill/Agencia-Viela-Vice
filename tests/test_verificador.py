"""
Conferência pela imagem: só vira vídeo a gravação que mostra GTA 6 de verdade.
"""
import io
import unittest
from unittest import mock

from PIL import Image

from apoio import AmbienteIsolado, gerar_clipe
from src.pipeline import verificador


def jpeg(cor, tamanho=(64, 36)) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(saida, "JPEG")
    return saida.getvalue()


CINZA = jpeg((128, 128, 128))
COLORIDO = jpeg((220, 40, 120))
PRETO = jpeg((0, 0, 0))


class TestDecisao(AmbienteIsolado):

    def _conferir(self, veredito, quadros=(COLORIDO, COLORIDO, COLORIDO)):
        with mock.patch.object(verificador, "extrair_quadros", return_value=list(quadros)), \
                mock.patch.object(verificador, "_perguntar_a_ia", return_value=veredito):
            return verificador.confere_gta6("live.mp4")

    def test_outro_jogo_e_recusado_mesmo_com_titulo_de_gta_6(self):
        self.assertFalse(self._conferir({"jogo": "Terror", "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.95}))

    def test_gta_v_nao_descarta_o_video(self):
        """Regressão: o mesmo trecho do Paulinho o Loko saiu como GTA VI duas vezes e como GTA V na terceira (25/11)."""
        for jogo in ("Grand Theft Auto V", "GTA V", "GTA 5", "gta5", "Grand Theft Auto V Online"):
            with self.subTest(jogo=jogo):
                self.assertTrue(self._conferir({"jogo": jogo, "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.95}))

    def test_outros_jogos_continuam_recusados(self):
        for jogo in ("Far Cry 6", "Red Dead Redemption 2", "Cyberpunk 2077"):
            with self.subTest(jogo=jogo):
                self.assertFalse(self._conferir({"jogo": jogo, "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.95}))
        self.assertTrue(self._conferir({"jogo": "Grand Theft Auto VI", "tem_jogo_na_tela": True, "e_gta6": True,
                                        "confianca": 0.95}))

    def test_registro_diz_qual_modelo_respondeu(self):
        cliente = mock.Mock()
        cliente.models.generate_content.return_value = mock.Mock(
            text='{"jogo": "Grand Theft Auto VI", "tem_jogo_na_tela": true, "e_gta6": true, "confianca": 0.9}')
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente), \
                mock.patch.object(verificador, "extrair_quadros", return_value=[COLORIDO] * 3), \
                mock.patch.object(verificador, "log_terminal") as log:
            self.assertTrue(verificador.confere_gta6("live.mp4"))
        self.assertIn(verificador.VIDEO_SPECS["modelos_visao"][0], log.call_args.args[0])

    def test_legenda_de_edicao_na_imagem_volta_nos_detalhes(self):
        """Regressão de 26/11: vídeo de canal de cortes já vem legendado e o Short saía com duas legendas."""
        veredito = {"jogo": "GTA V", "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.9}
        for legenda, esperado in ((True, True), (False, False), (None, False)):
            with self.subTest(legenda=legenda):
                detalhes = {}
                with mock.patch.object(verificador, "extrair_quadros", return_value=[COLORIDO] * 3), \
                        mock.patch.object(verificador, "_perguntar_a_ia", return_value={**veredito, "legenda_na_imagem": legenda}):
                    self.assertTrue(verificador.confere_gta6("live.mp4", modo="rp", detalhes=detalhes))
                self.assertEqual(detalhes["legenda_na_imagem"], esperado)

    def test_pergunta_separa_legenda_de_edicao_da_legenda_do_jogo(self):
        self.assertIn('"legenda_na_imagem"', verificador.PERGUNTA)
        self.assertIn("A legenda pequena do próprio jogo", verificador.PERGUNTA)

    def test_gta_6_na_tela_e_aprovado(self):
        self.assertTrue(self._conferir({"jogo": "GTA VI", "tem_jogo_na_tela": True, "e_gta6": True, "confianca": 0.9}))

    def test_duvida_da_ia_nao_descarta_a_live(self):
        self.assertTrue(self._conferir({"jogo": "?", "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.3}))

    def test_anuncio_ou_tela_de_espera_nao_descarta_a_live(self):
        self.assertTrue(self._conferir({"jogo": "", "tem_jogo_na_tela": False, "e_gta6": False, "confianca": 0.99}))

    def test_resposta_incompleta_nao_descarta_a_live(self):
        for veredito in ({}, {"e_gta6": False}, {"tem_jogo_na_tela": True, "e_gta6": False, "confianca": "alta"}, ["x"]):
            self.assertTrue(self._conferir(veredito), veredito)

    def test_resposta_fora_do_formato_fica_registrada_e_vale_a_cor(self):
        """Regressão: a conferência do LOUD Coringa passou sem deixar nenhuma linha no registro."""
        for veredito in (["x"], "GTA VI", 1):
            with self.subTest(veredito=veredito), mock.patch.object(verificador, "log_terminal") as log:
                self.assertTrue(self._conferir(veredito))
                self.assertFalse(self._conferir(veredito, (CINZA, CINZA, COLORIDO)), "a imagem sem cor ainda é recusada")
                self.assertIn("fora do formato combinado", log.call_args.args[0])

    def _conferir_rp(self, veredito):
        with mock.patch.object(verificador, "extrair_quadros", return_value=[COLORIDO] * 3), \
                mock.patch.object(verificador, "_perguntar_a_ia", return_value=veredito):
            return verificador.confere_gta6("live.mp4", modo="rp")

    def test_canal_rp_aceita_o_gta_v_dos_servidores_de_roleplay(self):
        for jogo in ("Grand Theft Auto V", "GTA V RP", "FiveM", "Grand Theft Auto VI"):
            with self.subTest(jogo=jogo):
                self.assertTrue(self._conferir_rp({"jogo": jogo, "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.95}))

    def test_canal_rp_recusa_outro_jogo(self):
        self.assertFalse(self._conferir_rp({"jogo": "Far Cry 6", "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.95}))
        self.assertTrue(self._conferir_rp({"jogo": "Far Cry 6", "tem_jogo_na_tela": True, "e_gta6": False, "confianca": 0.3}),
                        "na dúvida, a palavra final é da Diretoria")

    def test_sem_ia_a_imagem_em_preto_e_branco_e_recusada(self):
        self.assertFalse(self._conferir(None, (CINZA, CINZA, COLORIDO)))

    def test_sem_ia_a_imagem_colorida_segue_para_a_diretoria(self):
        self.assertTrue(self._conferir(None, (COLORIDO, COLORIDO, CINZA)))

    def test_telas_pretas_nao_contam_como_preto_e_branco(self):
        self.assertTrue(self._conferir(None, (PRETO, PRETO, PRETO, COLORIDO)))

    def test_gravacao_sem_quadros_legiveis_nao_e_julgada(self):
        with mock.patch.object(verificador, "_perguntar_a_ia") as perguntar:
            self.assertTrue(self._conferir(None, ()))
        perguntar.assert_not_called()


class TestPerguntaAIa(AmbienteIsolado):

    def _cliente(self, texto=None, erro=None):
        cliente = mock.Mock()
        cliente.models.generate_content.return_value = mock.Mock(text=texto)
        cliente.models.generate_content.side_effect = erro
        return cliente

    def test_interpreta_a_resposta(self):
        cliente = self._cliente('{"jogo": "GTA VI", "tem_jogo_na_tela": true, "e_gta6": true, "confianca": 0.9}')
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente):
            self.assertTrue(verificador._perguntar_a_ia([COLORIDO])["e_gta6"])

    def test_sem_chave_nao_chama_o_servico(self):
        with mock.patch.object(verificador, "_chave_da_ia", return_value=None), \
                mock.patch.object(verificador.genai, "Client") as cliente:
            self.assertIsNone(verificador._perguntar_a_ia([COLORIDO]))
        cliente.assert_not_called()

    def test_falha_do_servico_nao_expoe_a_chave(self):
        cliente = self._cliente(erro=RuntimeError("falhou com key=chave-secreta"))
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-secreta"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente), \
                mock.patch.object(verificador, "log_terminal") as log:
            self.assertIsNone(verificador._perguntar_a_ia([COLORIDO]))
        self.assertNotIn("chave-secreta", str(log.call_args_list))

    def test_falha_pausa_a_ia_para_nao_atrasar_a_producao(self):
        cliente = self._cliente(erro=RuntimeError("429 RESOURCE_EXHAUSTED"))
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente) as criar:
            verificador._perguntar_a_ia([COLORIDO])
            self.assertIsNone(verificador._perguntar_a_ia([COLORIDO]))
        self.assertEqual(criar.call_count, 1)

    def test_ia_volta_a_ser_consultada_depois_da_pausa(self):
        verificador._ia["pausada_ate"] = verificador.time.monotonic() - 1
        cliente = self._cliente('{"jogo": "GTA VI", "tem_jogo_na_tela": true, "e_gta6": true, "confianca": 0.9}')
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente):
            self.assertTrue(verificador._perguntar_a_ia([COLORIDO])["e_gta6"])

    def test_cada_modelo_tem_pouco_tempo_para_responder(self):
        self.assertLessEqual(verificador.TEMPO_LIMITE_IA_MS, 20_000)

    def test_resposta_dentro_de_uma_lista_vale_o_primeiro_objeto(self):
        cliente = self._cliente('[{"jogo": "Far Cry 6", "tem_jogo_na_tela": true, "e_gta6": false, "confianca": 0.9}]')
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente), \
                mock.patch.object(verificador, "extrair_quadros", return_value=[COLORIDO] * 3):
            self.assertEqual(verificador._perguntar_a_ia([COLORIDO])["jogo"], "Far Cry 6")
            self.assertFalse(verificador.confere_gta6("live.mp4"), "outro jogo com certeza é recusado")

    def test_resposta_que_nao_e_json_conta_como_indisponivel(self):
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=self._cliente("não sei")):
            self.assertIsNone(verificador._perguntar_a_ia([COLORIDO]))


class TestTelaParada(AmbienteIsolado):
    """Revisão de 26/11: o Short do helicóptero do LipaoGamer passou uns 45 s na tela do mapa do jogo."""

    def _conferir(self, resposta, quadros=(COLORIDO,) * 4):
        with mock.patch.object(verificador, "extrair_quadros", return_value=list(quadros)) as extrair, \
                mock.patch.object(verificador, "_perguntar_a_ia", return_value=resposta) as perguntar:
            resultado = verificador.momento_em_tela_parada("live.mp4", 120.0, 42.0)
        return resultado, extrair, perguntar

    def test_trecho_quase_todo_mapa_ou_menu_e_recusado(self):
        for paradas, esperado in ((4, True), (3, True), (2, False), (1, False), (0, False)):
            with self.subTest(paradas=paradas):
                self.assertEqual(self._conferir({"telas_paradas": paradas})[0], esperado)

    def test_confere_quatro_imagens_do_trecho_com_a_pergunta_propria(self):
        _, extrair, perguntar = self._conferir({"telas_paradas": 0})
        extrair.assert_called_once_with("live.mp4", 120.0, 42.0, quantidade=4)
        self.assertIs(perguntar.call_args.args[1], verificador.PERGUNTA_TELA_PARADA)

    def test_celular_chat_e_camera_nao_contam_como_tela_parada(self):
        self.assertIn("O celular do personagem, o chat e a câmera do streamer não contam", verificador.PERGUNTA_TELA_PARADA)
        self.assertIn('{"telas_paradas": número}', verificador.PERGUNTA_TELA_PARADA)

    def test_sem_ia_ou_com_resposta_estranha_o_trecho_segue(self):
        for resposta in (None, {}, {"telas_paradas": "muitas"}, {"telas_paradas": None}, ["x"], "mapa", 3):
            with self.subTest(resposta=resposta):
                self.assertFalse(self._conferir(resposta)[0])

    def test_resposta_dentro_de_uma_lista_vale_o_primeiro_objeto(self):
        self.assertTrue(self._conferir([{"telas_paradas": 4}])[0])

    def test_com_menos_quadros_a_proporcao_e_a_mesma(self):
        self.assertTrue(self._conferir({"telas_paradas": 2}, quadros=(COLORIDO, COLORIDO))[0])
        self.assertFalse(self._conferir({"telas_paradas": 1}, quadros=(COLORIDO, COLORIDO))[0])

    def test_sem_quadros_nao_pergunta_nada(self):
        resultado, _, perguntar = self._conferir({"telas_paradas": 4}, quadros=())
        self.assertFalse(resultado)
        perguntar.assert_not_called()

    def test_a_pergunta_da_tela_parada_vai_para_o_modelo(self):
        cliente = mock.Mock()
        cliente.models.generate_content.return_value = mock.Mock(text='{"telas_paradas": 4}')
        with mock.patch.object(verificador, "_chave_da_ia", return_value="chave-de-teste"), \
                mock.patch.object(verificador.genai, "Client", return_value=cliente), \
                mock.patch.object(verificador, "extrair_quadros", return_value=[COLORIDO] * 4), \
                mock.patch.object(verificador, "log_terminal") as log:
            self.assertTrue(verificador.momento_em_tela_parada("live.mp4", 0.0, 42.0))
        self.assertEqual(cliente.models.generate_content.call_args.kwargs["contents"][-1], verificador.PERGUNTA_TELA_PARADA)
        self.assertIn("4 de 4 imagens em mapa ou menu", log.call_args.args[0])


class TestQuadros(AmbienteIsolado):

    def test_retira_quadros_da_gravacao(self):
        quadros = verificador.extrair_quadros(gerar_clipe(self.raiz / "clipe.mp4", 4), quantidade=3)
        self.assertEqual(len(quadros), 3)
        self.assertTrue(all(q.startswith(b"\xff\xd8") for q in quadros))

    def test_amostra_mais_curta_que_o_inicio_pedido_ainda_e_analisada(self):
        quadros = verificador.extrair_quadros(gerar_clipe(self.raiz / "clipe.mp4", 3), inicio=20.0, quantidade=2)
        self.assertEqual(len(quadros), 2)

    def test_arquivo_invalido_nao_derruba_a_producao(self):
        falso = self.raiz / "falso.mp4"
        falso.write_bytes(b"nada")
        self.assertEqual(verificador.extrair_quadros(falso), [])


if __name__ == "__main__":
    unittest.main()
