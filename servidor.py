"""Abre o relatório de vendas no navegador. Só este computador consegue acessar."""

import json
import os
import sys
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from banco import TIPOS, Banco

PORTA = 8795
AQUI = os.path.dirname(os.path.abspath(__file__))
ARQUIVOS = {"/": ("index.html", "text/html"), "/estilo.css": ("estilo.css", "text/css"), "/tela.js": ("tela.js", "text/javascript")}


def comeco_do_periodo(periodo, agora):
    dias = {"hoje": 0, "7": 6, "30": 29}
    return (agora - timedelta(days=dias[periodo])).date().isoformat() if periodo in dias else ""


def relatorio(banco, periodo, agora):
    desde = comeco_do_periodo(periodo, agora)
    return {
        "marca": banco.marca(),
        "agora": agora.date().isoformat(),
        "resumo": banco.resumo(desde),
        "tipo": banco.somar_por("tipo", desde),
        "horario": banco.somar_por("horario", desde),
        "produto": banco.somar_por("produto", desde),
        "dia": banco.somar_por("dia", comeco_do_periodo("30", agora)),
        "mes": banco.somar_por("mes"),
        "ultimas": banco.ultimas(),
    }


def criar_servidor(banco, porta=PORTA):
    class Pedido(BaseHTTPRequestHandler):
        def do_GET(self):
            endereco = urlparse(self.path)
            if not self.daqui():
                return self.responder(403, {"erro": "Pedido recusado."})
            if endereco.path in ARQUIVOS:
                nome, formato = ARQUIVOS[endereco.path]
                with open(os.path.join(AQUI, "pagina", nome), "rb") as arquivo:
                    self.responder(200, arquivo.read(), formato)
            elif endereco.path == "/api/marca":
                self.responder(200, {"marca": banco.marca()})
            elif endereco.path == "/api/inicio":
                self.responder(200, {"produtos": banco.produtos(), "tipos": TIPOS})
            elif endereco.path == "/api/relatorio":
                periodo = parse_qs(endereco.query).get("periodo", [""])[0]
                self.responder(200, relatorio(banco, periodo, datetime.now()))
            else:
                self.responder(404, {"erro": "Não encontrado."})

        def do_POST(self):
            # outro site aberto no navegador não consegue mandar JSON para cá
            if not self.daqui() or self.headers.get_content_type() != "application/json":
                return self.responder(403, {"erro": "Pedido recusado."})
            try:
                tamanho = int(self.headers.get("Content-Length", 0))
                pedido = json.loads(self.rfile.read(min(tamanho, 2000)) or b"{}")
                if self.path == "/api/vender":
                    self.responder(200, {"id": banco.vender(pedido["produto"], pedido["tipo"], pedido["quantidade"])})
                elif self.path == "/api/cancelar":
                    self.responder(200, {"cancelada": banco.cancelar(pedido["id"])})
                elif self.path == "/api/exemplo":
                    self.responder(200, {"vendas": banco.encher_com_exemplo()})
                else:
                    self.responder(404, {"erro": "Não encontrado."})
            except (ValueError, KeyError, TypeError) as erro:
                self.responder(400, {"erro": str(erro) if type(erro) is ValueError else "Faltou alguma informação."})

        def daqui(self):
            return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

        def responder(self, codigo, corpo, formato="application/json"):
            if not isinstance(corpo, bytes):
                corpo = json.dumps(corpo, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", f"{formato}; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", porta), Pedido)


if __name__ == "__main__":
    endereco = f"http://localhost:{PORTA}"
    try:
        servidor = criar_servidor(Banco(os.path.join(AQUI, "vendas.db")))
    except OSError:
        print("O relatório já está aberto em", endereco)
        webbrowser.open(endereco)
        sys.exit()
    print("Relatório aberto em", endereco)
    print("Deixe esta janela aberta enquanto usar. Para fechar: Ctrl + C.")
    if "--sem-abrir" not in sys.argv:
        webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
