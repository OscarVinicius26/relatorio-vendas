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
    preco INTEGER NOT NULL CHECK (preco > 0),
    ativo INTEGER NOT NULL DEFAULT 1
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

# Jeitos de dividir o tempo para saber o que vende mais em cada parte.
CORTES = {
    "parte": "CASE WHEN strftime('%H', quando) < '12' THEN 'manha' WHEN strftime('%H', quando) < '18' THEN 'tarde' ELSE 'noite' END",
    "semana": "strftime('%w', quando)",
    "mes": "strftime('%Y-%m', quando)",
}
SEMPRE = ("", "9999")


class Banco:
    def __init__(self, arquivo):
        self.trava = threading.Lock()  # duas janelas podem registrar ao mesmo tempo
        self.conexao = sqlite3.connect(arquivo, check_same_thread=False)
        self.conexao.row_factory = sqlite3.Row
        self.conexao.execute("PRAGMA foreign_keys = ON")
        self.conexao.executescript(TABELAS)
        self.mudancas = 0  # conta as mudanças nos produtos, para as outras janelas saberem
        if "ativo" not in [coluna["name"] for coluna in self.buscar("PRAGMA table_info(produtos)")]:
            self.mudar("ALTER TABLE produtos ADD COLUMN ativo INTEGER NOT NULL DEFAULT 1")  # banco da primeira versão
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
        return self.buscar("SELECT id, nome, preco FROM produtos WHERE ativo ORDER BY id")

    def salvar_produtos(self, produtos, tirar=()):
        """Muda, cria e tira produtos de uma vez. Se um deles estiver errado, nada é salvo."""
        certos = []
        for p in produtos:
            nome, preco = " ".join(str(p["nome"]).split()), p["preco"]
            if not 1 <= len(nome) <= 40:
                raise ValueError("O nome do produto vai de 1 a 40 letras.")
            if type(preco) is not int or not 1 <= preco <= 9_999_999:
                raise ValueError(f"Confira o preço de {nome}.")
            certos.append((p.get("id"), nome, preco))
        if any(type(i) is not int for i in [*tirar, *(i for i, _, _ in certos if i is not None)]):
            raise TypeError("O id do produto é um número.")
        try:
            with self.trava, self.conexao:
                # quem sai continua no banco, porque as vendas antigas ainda precisam do nome
                self.conexao.executemany("UPDATE produtos SET ativo = 0 WHERE id = ?", [(i,) for i in tirar])
                for i, nome, preco in certos:
                    if i is not None:
                        self.conexao.execute("UPDATE produtos SET nome = ?, preco = ? WHERE id = ?", (nome, preco, i))
                    elif not self.conexao.execute("UPDATE produtos SET preco = ?, ativo = 1 WHERE nome = ? AND NOT ativo", (preco, nome)).rowcount:
                        self.conexao.execute("INSERT INTO produtos (nome, preco) VALUES (?, ?)", (nome, preco))
                if not self.conexao.execute("SELECT 1 FROM produtos WHERE ativo").fetchone():
                    raise ValueError("Deixe pelo menos um produto.")
        except sqlite3.IntegrityError:
            raise ValueError("Já existe um produto com este nome.") from None
        self.mudancas += 1

    def vender(self, produto_id, tipo, quantidade, quando=None):
        if tipo not in TIPOS:
            raise ValueError("Escolha o tipo da venda.")
        if type(quantidade) is not int or not 1 <= quantidade <= 999:
            raise ValueError("A quantidade vai de 1 a 999.")
        quando = (quando or datetime.now()).isoformat(sep=" ", timespec="seconds")
        nova = self.mudar("""
            INSERT INTO vendas (quando, produto_id, tipo, quantidade, preco)
            SELECT ?, id, ?, ?, preco FROM produtos WHERE id = ? AND ativo
        """, quando, tipo, quantidade, produto_id)
        if nova.rowcount == 0:
            raise ValueError("Este produto não existe.")
        return nova.lastrowid

    def cancelar(self, venda_id):
        return self.mudar("DELETE FROM vendas WHERE id = ?", venda_id).rowcount == 1

    # ---------- relatório ----------

    def somar_por(self, grupo, periodo=SEMPRE):
        return self.buscar(f"""
            SELECT {GRUPOS[grupo]} AS nome, SUM(quantidade * vendas.preco) AS total, COUNT(*) AS vendas
            FROM vendas JOIN produtos ON produtos.id = vendas.produto_id
            WHERE quando >= ? AND quando < ?
            GROUP BY 1 ORDER BY 1
        """, *periodo)

    def mais_vendidos(self, corte, periodo=SEMPRE):
        """Os três produtos com mais unidades em cada parte do tempo.

        Também traz quem vende bem mais ali do que costuma: o leite pode ser o primeiro em todos os dias,
        e o que interessa no sábado é o refrigerante, que passa de 10% para 20% das unidades.
        """
        return self.buscar(f"""
            WITH somas AS (
                SELECT {CORTES[corte]} AS parte, produto_id, SUM(quantidade) AS unidades, SUM(quantidade * preco) AS total
                FROM vendas WHERE quando >= ? AND quando < ?
                GROUP BY 1, 2
            ), lugares AS (
                SELECT *,
                    ROW_NUMBER() OVER (PARTITION BY parte ORDER BY unidades DESC, total DESC, produto_id) AS lugar,
                    100.0 * unidades / SUM(unidades) OVER (PARTITION BY parte) AS aqui,
                    100.0 * SUM(unidades) OVER (PARTITION BY produto_id) / SUM(unidades) OVER () AS normal
                FROM somas
            )
            SELECT parte, nome, unidades, total, lugar, aqui, normal, unidades >= 20 AND aqui >= normal * 1.4 AS destaque
            FROM lugares JOIN produtos ON produtos.id = produto_id
            WHERE lugar <= 3 OR destaque
            ORDER BY parte, lugar
        """, *periodo)

    def resumo(self, periodo=SEMPRE):
        return self.buscar("""
            SELECT COALESCE(SUM(quantidade * preco), 0) AS total, COUNT(*) AS vendas
            FROM vendas WHERE quando >= ? AND quando < ?
        """, *periodo)[0]

    def ultimas(self, quantas=8):
        return self.buscar("""
            SELECT vendas.id, quando, produtos.nome AS produto, tipo, quantidade, quantidade * vendas.preco AS total
            FROM vendas JOIN produtos ON produtos.id = vendas.produto_id
            ORDER BY vendas.id DESC LIMIT ?
        """, quantas)

    def marca(self):
        """Muda a cada venda ou produto mexido. A página usa para saber se precisa buscar tudo de novo."""
        return self.buscar("SELECT COUNT(*) || '-' || COALESCE(MAX(id), 0) || '-' || ? AS marca FROM vendas", self.mudancas)[0]["marca"]

    # ---------- vendas inventadas, para experimentar ----------

    def encher_com_exemplo(self, agora=None, dias=180):
        if self.resumo()["vendas"]:
            raise ValueError("Já existem vendas aqui.")
        agora, sorteio = agora or datetime.now(), random.Random(7)
        produtos, vendas = self.produtos(), []
        comum = dict(zip([nome for nome, _ in PRODUTOS], [6, 4, 5, 9, 5, 9, 4, 2]))

        def procura(nome, quando):
            """Pão e café saem mais cedo, refrigerante no fim de semana e no calor, sabão no sábado."""
            hora, fim_de_semana, vezes = quando.hour, quando.weekday() >= 5, 1
            if nome.startswith("Pão"): vezes = 2 if hora < 10 else 1.3 if hora >= 17 else 0.5
            if nome.startswith("Café"): vezes = 1.8 if hora < 11 else 0.8
            if nome.startswith("Refrigerante"): vezes = (2.6 if fim_de_semana else 0.8) * (1.4 if quando.month in (10, 11, 12, 1, 2) else 0.8) * (1.5 if hora >= 11 else 0.4)
            if nome.startswith(("Arroz", "Feijão")): vezes = 1.6 if 10 <= hora < 14 else 1
            if nome.startswith("Sabão"): vezes = 3 if quando.weekday() == 5 else 0.8
            return comum.get(nome, 3) * vezes

        horas = list(range(7, 21))
        movimento = [5, 8, 6, 4, 6, 8, 4, 3, 3, 4, 8, 11, 9, 4]  # mais gente de manhã cedo, no almoço e no fim da tarde
        for atras in range(dias, -1, -1):
            dia = (agora - timedelta(days=atras)).replace(minute=0, second=0, microsecond=0)
            quantas = sorteio.randint(8, 14) + (6 if dia.weekday() == 5 else 0) - (5 if dia.weekday() == 6 else 0)
            for _ in range(quantas):
                quando = dia.replace(hour=sorteio.choices(horas, movimento)[0], minute=sorteio.randrange(60), second=sorteio.randrange(60))
                produto = sorteio.choices(produtos, [procura(p["nome"], quando) for p in produtos])[0]
                tipo = sorteio.choices(TIPOS, [70, 20, 10])[0]
                if quando <= agora:
                    vendas.append((quando.isoformat(sep=" "), produto["id"], tipo, sorteio.choices([1, 2, 3, 4], [60, 25, 10, 5])[0], produto["preco"]))
        self.mudar_varios("INSERT INTO vendas (quando, produto_id, tipo, quantidade, preco) VALUES (?, ?, ?, ?, ?)", sorted(vendas))
        return len(vendas)
