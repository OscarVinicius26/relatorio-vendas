"""Rodar na pasta do projeto: python -m unittest discover testes"""

import json
import os
import sqlite3
import sys
import tempfile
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

    def totais(self, grupo, *periodo):
        return {linha["nome"]: linha["total"] for linha in self.banco.somar_por(grupo, *[p for p in [periodo] if p])}

    def test_soma_por_tipo_horario_dia_e_mes(self):
        self.banco.vender(1, "Balcão", 2, datetime(2026, 3, 31, 9, 15))    # 2 x 6,50
        self.banco.vender(3, "Entrega", 1, datetime(2026, 4, 1, 9, 59))    # 14,90
        self.banco.vender(1, "Balcão", 1, datetime(2026, 4, 1, 18, 0))     # 6,50
        self.assertEqual(self.totais("tipo"), {"Balcão": 1950, "Entrega": 1490})
        self.assertEqual(self.totais("horario"), {"09": 2790, "18": 650})
        self.assertEqual(self.totais("dia"), {"2026-03-31": 1300, "2026-04-01": 2140})
        self.assertEqual(self.totais("mes"), {"2026-03": 1300, "2026-04": 2140})
        self.assertEqual(self.totais("mes", "2026-04-01", "2026-05-01"), {"2026-04": 2140})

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

    def test_mais_vendidos_em_cada_parte(self):
        # 28/03/2026 é sábado e 30/03/2026 é segunda
        for produto, quantidade, quando in [(6, 30, (28, 8)), (5, 40, (28, 15)), (1, 10, (28, 19)), (6, 60, (30, 8)), (5, 5, (30, 12)), (1, 5, (30, 11))]:
            self.banco.vender(produto, "Balcão", quantidade, datetime(2026, 3, quando[0], quando[1]))
        primeiro = lambda corte: {l["parte"]: (l["nome"], l["unidades"]) for l in self.banco.mais_vendidos(corte) if l["lugar"] == 1}
        self.assertEqual(primeiro("semana"), {"6": ("Refrigerante 2 L", 40), "1": ("Pão 500 g", 60)})
        self.assertEqual(primeiro("parte"), {"manha": ("Pão 500 g", 90), "tarde": ("Refrigerante 2 L", 45), "noite": ("Arroz 1 kg", 10)})
        self.assertEqual(primeiro("mes"), {"2026-03": ("Pão 500 g", 90)})
        destaques = [(l["parte"], l["nome"], l["aqui"], l["normal"]) for l in self.banco.mais_vendidos("semana") if l["destaque"]]
        # no sábado o refrigerante foi 40 de 80 unidades, e no geral 45 de 150
        self.assertEqual(destaques[-1], ("6", "Refrigerante 2 L", 50, 30))

    def test_nunca_passa_de_tres_e_respeita_o_periodo(self):
        self.banco.encher_com_exemplo(datetime(2026, 6, 30, 12, 0))
        for corte in ("parte", "semana", "mes"):
            linhas = self.banco.mais_vendidos(corte)
            for parte in {l["parte"] for l in linhas}:
                aqui = [l for l in linhas if l["parte"] == parte and l["lugar"] <= 3]
                self.assertEqual([l["lugar"] for l in aqui], [1, 2, 3])
                self.assertEqual(aqui, sorted(aqui, key=lambda l: -l["unidades"]))
        self.assertEqual({l["parte"] for l in self.banco.mais_vendidos("mes", ("2026-02-01", "2026-04-01"))}, {"2026-02", "2026-03"})

    def test_escolher_datas_conta_o_ultimo_dia_inteiro(self):
        agora = datetime(2026, 6, 30, 12, 0)
        self.banco.vender(1, "Balcão", 1, datetime(2026, 5, 10, 23, 59, 59))
        self.banco.vender(1, "Balcão", 1, datetime(2026, 5, 11, 0, 0))
        for de, ate in [("2026-05-01", "2026-05-10"), ("2026-05-10", "2026-05-01")]:
            r = relatorio(self.banco, "datas", agora, de, ate)
            self.assertEqual((r["resumo"]["vendas"], r["dias"]), (1, ["2026-05-01", "2026-05-10"]))
        self.assertEqual(relatorio(self.banco, "datas", agora, "2020-01-01", "2026-06-30")["dias"], ["2026-06-01", "2026-06-30"])

    def test_mudar_criar_e_tirar_produto(self):
        antes = self.banco.marca()
        self.banco.vender(2, "Balcão", 1)
        self.banco.salvar_produtos([{"id": 1, "nome": " Arroz  5 kg ", "preco": 2990}, {"id": None, "nome": "Açúcar 1 kg", "preco": 520}], [2])
        agora = {p["nome"]: p["preco"] for p in self.banco.produtos()}
        self.assertEqual((agora["Arroz 5 kg"], agora["Açúcar 1 kg"], "Feijão 1 kg" in agora), (2990, 520, False))
        self.assertEqual(self.totais("produto"), {"Feijão 1 kg": 800})  # a venda antiga continua no relatório
        self.assertNotEqual(self.banco.marca(), antes)
        with self.assertRaises(ValueError):
            self.banco.vender(2, "Balcão", 1)
        self.banco.salvar_produtos([{"id": None, "nome": "Feijão 1 kg", "preco": 850}])  # voltou a vender: é o mesmo produto
        self.assertEqual([p["id"] for p in self.banco.produtos() if p["nome"] == "Feijão 1 kg"], [2])

    def test_produto_errado_nao_salva_nada(self):
        antes = self.banco.produtos()
        for produtos, tirar in [([{"id": 1, "nome": "Novo", "preco": 100}, {"id": 2, "nome": "", "preco": 100}], []),
                                ([{"id": 1, "nome": "Novo", "preco": 100}, {"id": None, "nome": "Leite 1 L", "preco": 100}], []),
                                ([{"id": 1, "nome": "Arroz", "preco": 0}], [2]), ([{"id": 1, "nome": "Arroz", "preco": 1.5}], []),
                                ([], [p["id"] for p in antes])]:
            with self.assertRaises(ValueError):
                self.banco.salvar_produtos(produtos, tirar)
            self.assertEqual(self.banco.produtos(), antes)

    def test_abre_o_banco_da_primeira_versao(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = os.path.join(pasta, "antigo.db")
            antigo = sqlite3.connect(arquivo)
            antigo.executescript("CREATE TABLE produtos (id INTEGER PRIMARY KEY, nome TEXT NOT NULL UNIQUE, preco INTEGER NOT NULL); INSERT INTO produtos VALUES (1, 'Arroz', 600);")
            antigo.close()
            banco = Banco(arquivo)
            self.assertEqual(banco.produtos(), [{"id": 1, "nome": "Arroz", "preco": 600}])
            banco.conexao.close()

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

    def test_mudar_o_preco_pela_pagina(self):
        self.assertEqual(self.pedir("/api/produtos", {"produtos": [{"id": 1, "nome": "Arroz 1 kg", "preco": 700}], "tirar": [8]})[1]["produtos"][0]["preco"], 700)
        self.assertEqual(self.pedir("/api/produtos", {"produtos": [{"id": 1, "nome": "Leite 1 L", "preco": 700}], "tirar": []}), (400, {"erro": "Já existe um produto com este nome."}))
        for lixo in ({"produtos": 5, "tirar": []}, {"produtos": [[1]], "tirar": []}, {"produtos": [], "tirar": [{}]}, {}):
            self.assertEqual(self.pedir("/api/produtos", lixo)[0], 400, lixo)

    def test_pedidos_estranhos(self):
        for datas in ("de=2026-13-01&ate=2026-01-01", "de=9999-12-31&ate=9999-12-31", "de=&ate=", "de=abc"):
            self.assertEqual(self.pedir("/api/relatorio?periodo=datas&" + datas)[0], 400, datas)
        self.assertEqual(self.pedir("/api/vender", {"produto": 1})[0], 400)
        self.assertEqual(self.pedir("/api/vender", [1])[0], 400)
        self.assertEqual(self.pedir("/api/vender", {"produto": 1, "tipo": "Balcão", "quantidade": 1}, **{"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.pedir("/api/marca", Host="outro-site.com")[0], 403)
        self.assertEqual(self.pedir("/../banco.py")[0], 404)
        self.assertEqual(self.banco.resumo()["vendas"], 0)


if __name__ == "__main__":
    unittest.main()
