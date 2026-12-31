"""Rodar na pasta do projeto: python -m unittest discover testes"""

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from banco import Banco  # noqa: E402
from servidor import criar_servidor, relatorio  # noqa: E402


class TesteDoBanco(unittest.TestCase):
    def setUp(self):
        self.banco = Banco(":memory:")

    def tearDown(self):
        self.banco.conexao.close()

    def totais(self, grupo, desde=""):
        return {linha["nome"]: linha["total"] for linha in self.banco.somar_por(grupo, desde)}

    def test_soma_por_tipo_horario_dia_e_mes(self):
        self.banco.vender(1, "Balcão", 2, datetime(2026, 3, 31, 9, 15))    # 2 x 6,50
        self.banco.vender(3, "Entrega", 1, datetime(2026, 4, 1, 9, 59))    # 14,90
        self.banco.vender(1, "Balcão", 1, datetime(2026, 4, 1, 18, 0))     # 6,50
        self.assertEqual(self.totais("tipo"), {"Balcão": 1950, "Entrega": 1490})
        self.assertEqual(self.totais("horario"), {"09": 2790, "18": 650})
        self.assertEqual(self.totais("dia"), {"2026-03-31": 1300, "2026-04-01": 2140})
        self.assertEqual(self.totais("mes"), {"2026-03": 1300, "2026-04": 2140})
        self.assertEqual(self.totais("mes", "2026-04-01"), {"2026-04": 2140})

    def test_mudar_o_preco_nao_muda_venda_antiga(self):
        self.banco.vender(1, "Balcão", 1)
        self.banco.mudar("UPDATE produtos SET preco = 9999 WHERE id = 1")
        self.assertEqual(self.banco.resumo()["total"], 650)

    def test_recusa_venda_errada(self):
        for produto, tipo, quantidade in [(99, "Balcão", 1), (1, "Fiado", 1), (1, "Balcão", 0), (1, "Balcão", 1.5), (1, "Balcão", True)]:
            with self.assertRaises(ValueError):
                self.banco.vender(produto, tipo, quantidade)
        self.assertEqual(self.banco.resumo()["vendas"], 0)

    def test_cancelar(self):
        venda, antes = self.banco.vender(1, "Balcão", 1), self.banco.marca()
        self.assertTrue(self.banco.cancelar(venda))
        self.assertFalse(self.banco.cancelar(venda))
        self.assertNotEqual(self.banco.marca(), antes)

    def test_todos_os_grupos_dao_o_mesmo_total(self):
        agora = datetime(2026, 6, 30, 12, 0)
        self.banco.encher_com_exemplo(agora)
        total = self.banco.resumo()["total"]
        for grupo in ("tipo", "horario", "dia", "mes", "produto"):
            self.assertEqual(sum(self.totais(grupo).values()), total, grupo)
        self.assertEqual(self.banco.buscar("SELECT COUNT(*) AS n FROM vendas WHERE quando > ?", agora.isoformat(sep=" "))[0]["n"], 0)
        hoje = relatorio(self.banco, "hoje", agora)
        self.assertEqual(hoje["resumo"]["total"], hoje["dia"][-1]["total"])
        with self.assertRaises(ValueError):
            self.banco.encher_com_exemplo(agora)

    def test_duas_janelas_ao_mesmo_tempo(self):
        janelas = [threading.Thread(target=lambda: [self.banco.vender(1, "Balcão", 1) for _ in range(50)]) for _ in range(8)]
        for j in janelas: j.start()
        for j in janelas: j.join()
        self.assertEqual(self.banco.resumo(), {"total": 400 * 650, "vendas": 400})


class TesteDoServidor(unittest.TestCase):
    def setUp(self):
        self.banco = Banco(":memory:")
        self.servidor = criar_servidor(self.banco, 0)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.endereco = f"http://127.0.0.1:{self.servidor.server_port}"

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.banco.conexao.close()

    def pedir(self, caminho, dados=None, **cabecalhos):
        corpo = None if dados is None else json.dumps(dados).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.endereco + caminho, corpo, {"Content-Type": "application/json", **cabecalhos})) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as erro:
            with erro:
                return erro.code, json.loads(erro.read() or b"{}")

    def test_a_venda_aparece_na_hora(self):
        antes = self.pedir("/api/marca")[1]
        self.assertEqual(self.pedir("/api/vender", {"produto": 2, "tipo": "Internet", "quantidade": 3})[0], 200)
        self.assertNotEqual(self.pedir("/api/marca")[1], antes)
        r = self.pedir("/api/relatorio?periodo=hoje")[1]
        self.assertEqual((r["resumo"]["total"], r["ultimas"][0]["produto"]), (2400, "Feijão 1 kg"))

    def test_pedidos_estranhos(self):
        self.assertEqual(self.pedir("/api/vender", {"produto": 1})[0], 400)
        self.assertEqual(self.pedir("/api/vender", [1])[0], 400)
        self.assertEqual(self.pedir("/api/vender", {"produto": 1, "tipo": "Balcão", "quantidade": 1}, **{"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.pedir("/api/marca", Host="outro-site.com")[0], 403)
        self.assertEqual(self.pedir("/../banco.py")[0], 404)
        self.assertEqual(self.banco.resumo()["vendas"], 0)


if __name__ == "__main__":
    unittest.main()
