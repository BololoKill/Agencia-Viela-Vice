"""
Números dos canais no painel: a consulta ao YouTube roda em segundo plano, no máximo uma vez por hora para cada
canal, e o painel nunca espera por ela.
"""
import threading
import time
import unittest
from unittest import mock

from src.youtube import canal


class TestNumerosDoCanal(unittest.TestCase):

    NUMEROS = {"nome": "Viela Vice", "inscritos": 1200, "visualizacoes": 50000, "videos": 30, "atualizado_em": "17:00"}

    def setUp(self):
        patcher = mock.patch.dict(canal._cache, {}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(canal, "log_terminal")
        self.log = patcher.start()
        self.addCleanup(patcher.stop)
        # O crescimento do canal nunca é gravado no arquivo de verdade durante os testes
        patcher = mock.patch.object(canal.crescimento, "registrar_canal")
        self.registrar_crescimento = patcher.start()
        self.addCleanup(patcher.stop)

    def _esperar_consulta(self, canal_id="1"):
        for _ in range(500):
            if not canal._registro(canal_id)["consultando"]:
                return
            time.sleep(0.01)
        self.fail("a consulta em segundo plano não terminou")

    def test_painel_nao_espera_o_youtube_responder(self):
        liberar = threading.Event()

        def consultar(_canal_id):
            liberar.wait(5)
            return dict(self.NUMEROS)

        with mock.patch.object(canal, "_consultar", side_effect=consultar) as consulta:
            self.assertEqual(canal.estatisticas_do_canal(), {})
            self.assertEqual(canal.estatisticas_do_canal(), {}, "a segunda chamada não abre outra consulta")
            liberar.set()
            self._esperar_consulta()
            self.assertEqual(canal.estatisticas_do_canal()["inscritos"], 1200)
        self.assertEqual(consulta.call_count, 1)

    def test_leitura_do_painel_serve_tambem_para_o_crescimento(self):
        """Os números lidos para o topo do painel alimentam o Crescimento, sem uma consulta a mais ao YouTube."""
        with mock.patch.object(canal, "_consultar", return_value=dict(self.NUMEROS)) as consulta:
            canal.estatisticas_do_canal("2")
            self._esperar_consulta("2")
        consulta.assert_called_once_with("2")
        self.registrar_crescimento.assert_called_once_with("2", dict(self.NUMEROS))

    def test_numeros_valem_por_uma_hora(self):
        canal._registro("1").update(dados=dict(self.NUMEROS), consultado_em=time.monotonic() - canal.INTERVALO_S + 60)
        with mock.patch.object(canal, "_consultar", return_value=dict(self.NUMEROS)) as consulta:
            self.assertEqual(canal.estatisticas_do_canal()["inscritos"], 1200)
            consulta.assert_not_called()
            canal._registro("1")["consultado_em"] = time.monotonic() - canal.INTERVALO_S
            canal.estatisticas_do_canal()
            self._esperar_consulta()
            consulta.assert_called_once_with("1")

    def test_falha_do_youtube_mantem_os_ultimos_numeros(self):
        canal._registro("1").update(dados=dict(self.NUMEROS), consultado_em=time.monotonic() - canal.INTERVALO_S)
        with mock.patch.object(canal, "_consultar", side_effect=OSError("sem internet")):
            self.assertEqual(canal.estatisticas_do_canal()["inscritos"], 1200)
            self._esperar_consulta()
        self.assertEqual(canal.estatisticas_do_canal()["inscritos"], 1200)
        self.assertIn("nova consulta em 1 hora", self.log.call_args.args[0])

    def test_cada_canal_tem_os_seus_numeros(self):
        """Pedido de 25/11: o painel mostra o canal principal (GTA 6) e o canal RP."""
        numeros = {"1": dict(self.NUMEROS), "2": {**self.NUMEROS, "nome": "Viela Vice RP", "inscritos": 340}}
        with mock.patch.object(canal, "_consultar", side_effect=lambda canal_id: dict(numeros[canal_id])) as consulta:
            self.assertEqual(canal.estatisticas_dos_canais(), {"1": {}, "2": {}})
            self._esperar_consulta("1")
            self._esperar_consulta("2")
            todos = canal.estatisticas_dos_canais()
        self.assertEqual((todos["1"]["inscritos"], todos["2"]["inscritos"]), (1200, 340))
        self.assertEqual(sorted(c.args[0] for c in consulta.call_args_list), ["1", "2"])

    def test_canal_sem_autorizacao_fica_sem_numeros(self):
        with mock.patch.object(canal, "obter_credenciais", return_value=None), \
                mock.patch.object(canal, "build") as youtube:
            self.assertEqual(canal._consultar("2"), {})
        youtube.assert_not_called()

    def test_le_os_numeros_do_proprio_canal_so_para_leitura(self):
        youtube = mock.MagicMock()
        youtube.channels.return_value.list.return_value.execute.return_value = {"items": [{
            "snippet": {"title": "Viela Vice"},
            "statistics": {"subscriberCount": "1200", "viewCount": "50000", "videoCount": "30"}}]}
        with mock.patch.object(canal, "obter_credenciais", return_value=object()) as credenciais, \
                mock.patch.object(canal, "build", return_value=youtube):
            numeros = canal._consultar("2")
        self.assertEqual((numeros["nome"], numeros["inscritos"], numeros["visualizacoes"], numeros["videos"]),
                         ("Viela Vice", 1200, 50000, 30))
        credenciais.assert_called_once_with("2")
        youtube.channels.return_value.list.assert_called_once_with(part="statistics,snippet", mine=True)


if __name__ == "__main__":
    unittest.main()
