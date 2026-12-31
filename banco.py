"""Guarda as vendas em um banco SQLite e faz as contas com SQL."""

import random
import sqlite3
import threading
from datetime import datetime, timedelta

TIPOS = ["Balcão", "Entrega", "Internet"]

# O preço fica em centavos, porque número com vírgula perde precisão na soma.
# Ele também é copiado para a venda: se o arroz subir amanhã, a venda de hoje não muda.
TABELAS = """
CREATE TABLE IF NOT EXISTS produtos (
    id    INTEGER PRIMARY KEY,
    nome  TEXT NOT NULL UNIQUE,
    preco INTEGER NOT NULL CHECK (preco > 0)
);
CREATE TABLE IF NOT EXISTS vendas (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    quando     TEXT NOT NULL,
    produto_id INTEGER NOT NULL REFERENCES produtos (id),
    tipo       TEXT NOT NULL,
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    preco      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS vendas_quando ON vendas (quando);
"""

PRODUTOS = [("Arroz 1 kg", 650), ("Feijão 1 kg", 800), ("Café 250 g", 1490), ("Leite 1 L", 580),
            ("Refrigerante 2 L", 990), ("Pão 500 g", 890), ("Ovos 12 un", 1250), ("Sabão em pó", 1390)]

# Só estes agrupamentos existem: o nome vem daqui e nunca do que a página mandou.
GRUPOS = {
    "tipo": "vendas.tipo",
    "horario": "strftime('%H', quando)",
    "dia": "date(quando)",
    "mes": "strftime('%Y-%m', quando)",
    "produto": "produtos.nome",
}


class Banco:
    def __init__(self, arquivo):
        self.trava = threading.Lock()  # duas janelas podem registrar ao mesmo tempo
        self.conexao = sqlite3.connect(arquivo, check_same_thread=False)
        self.conexao.row_factory = sqlite3.Row
        self.conexao.execute("PRAGMA foreign_keys = ON")
        self.conexao.executescript(TABELAS)
        if not self.buscar("SELECT id FROM produtos LIMIT 1"):
            self.mudar_varios("INSERT INTO produtos (nome, preco) VALUES (?, ?)", PRODUTOS)

    def buscar(self, comando, *valores):
        with self.trava:
            return [dict(linha) for linha in self.conexao.execute(comando, valores)]

    def mudar(self, comando, *valores):
        with self.trava, self.conexao:
            return self.conexao.execute(comando, valores)

    def mudar_varios(self, comando, linhas):
        with self.trava, self.conexao:
            self.conexao.executemany(comando, linhas)

    # ---------- registrar ----------

    def produtos(self):
        return self.buscar("SELECT id, nome, preco FROM produtos ORDER BY id")

    def vender(self, produto_id, tipo, quantidade, quando=None):
        if tipo not in TIPOS:
            raise ValueError("Escolha o tipo da venda.")
        if type(quantidade) is not int or not 1 <= quantidade <= 999:
            raise ValueError("A quantidade vai de 1 a 999.")
        quando = (quando or datetime.now()).isoformat(sep=" ", timespec="seconds")
        nova = self.mudar("""
            INSERT INTO vendas (quando, produto_id, tipo, quantidade, preco)
            SELECT ?, id, ?, ?, preco FROM produtos WHERE id = ?
        """, quando, tipo, quantidade, produto_id)
        if nova.rowcount == 0:
            raise ValueError("Este produto não existe.")
        return nova.lastrowid

    def cancelar(self, venda_id):
        return self.mudar("DELETE FROM vendas WHERE id = ?", venda_id).rowcount == 1

    # ---------- relatório ----------

    def somar_por(self, grupo, desde=""):
        return self.buscar(f"""
            SELECT {GRUPOS[grupo]} AS nome, SUM(quantidade * vendas.preco) AS total, COUNT(*) AS vendas
            FROM vendas JOIN produtos ON produtos.id = vendas.produto_id
            WHERE quando >= ?
            GROUP BY 1 ORDER BY 1
        """, desde)

    def resumo(self, desde=""):
        return self.buscar("""
            SELECT COALESCE(SUM(quantidade * preco), 0) AS total, COUNT(*) AS vendas
            FROM vendas WHERE quando >= ?
        """, desde)[0]

    def ultimas(self, quantas=8):
        return self.buscar("""
            SELECT vendas.id, quando, produtos.nome AS produto, tipo, quantidade, quantidade * vendas.preco AS total
            FROM vendas JOIN produtos ON produtos.id = vendas.produto_id
            ORDER BY vendas.id DESC LIMIT ?
        """, quantas)

    def marca(self):
        """Muda a cada venda feita ou cancelada. A página usa para saber se precisa buscar tudo de novo."""
        return self.buscar("SELECT COUNT(*) || '-' || COALESCE(MAX(id), 0) AS marca FROM vendas")[0]["marca"]

    # ---------- vendas inventadas, para experimentar ----------

    def encher_com_exemplo(self, agora=None, dias=180):
        if self.resumo()["vendas"]:
            raise ValueError("Já existem vendas aqui.")
        agora, sorteio = agora or datetime.now(), random.Random(7)
        produtos, vendas = self.produtos(), []
        horas = list(range(7, 21))
        movimento = [5, 8, 6, 4, 6, 8, 4, 3, 3, 4, 8, 11, 9, 4]  # mais gente de manhã cedo, no almoço e no fim da tarde
        for atras in range(dias, -1, -1):
            dia = (agora - timedelta(days=atras)).replace(minute=0, second=0, microsecond=0)
            quantas = sorteio.randint(8, 14) + (6 if dia.weekday() == 5 else 0) - (5 if dia.weekday() == 6 else 0)
            for _ in range(quantas):
                quando = dia.replace(hour=sorteio.choices(horas, movimento)[0], minute=sorteio.randrange(60), second=sorteio.randrange(60))
                produto = sorteio.choices(produtos, [6, 4, 5, 9, 6, 10, 4, 2])[0]
                tipo = sorteio.choices(TIPOS, [70, 20, 10])[0]
                if quando <= agora:
                    vendas.append((quando.isoformat(sep=" "), produto["id"], tipo, sorteio.choices([1, 2, 3, 4], [60, 25, 10, 5])[0], produto["preco"]))
        self.mudar_varios("INSERT INTO vendas (quando, produto_id, tipo, quantidade, preco) VALUES (?, ?, ?, ?, ?)", sorted(vendas))
        return len(vendas)
