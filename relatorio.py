# coluna 0 = mês, 1 = produto, 2 = quantidade, 3 = preço

def ler_vendas():
    vendas = []
    arquivo = open("vendas.csv", encoding="utf-8")
    arquivo.readline()  # pula o cabeçalho

    for linha in arquivo:
        linha = linha.strip()
        if linha != "":
            vendas.append(linha.split(","))

    arquivo.close()
    return vendas


def somar(vendas, coluna):
    totais = {}
    for venda in vendas:
        nome = venda[coluna]
        valor = int(venda[2]) * float(venda[3])

        if nome in totais:
            totais[nome] = totais[nome] + valor
        else:
            totais[nome] = valor
    return totais


def achar_maior(totais):
    maior = ""
    for nome in totais:
        if maior == "" or totais[nome] > totais[maior]:
            maior = nome
    return maior


def reais(valor):
    texto = f"{valor:,.2f}"  # sai como 1,234.50
    texto = texto.replace(",", " ").replace(".", ",").replace(" ", ".")
    return "R$ " + texto


def montar_barras(totais):
    maior = totais[achar_maior(totais)]
    html = ""
    for nome in totais:
        largura = totais[nome] / maior * 100
        html += '<div class="linha">'
        html += f'<span class="nome">{nome}</span>'
        html += f'<span class="fundo"><span class="barra" style="width: {largura:.0f}%"></span></span>'
        html += f'<span class="valor">{reais(totais[nome])}</span>'
        html += '</div>\n'
    return html


vendas = ler_vendas()
meses = somar(vendas, 0)
produtos = somar(vendas, 1)

total = 0
for mes in meses:
    total = total + meses[mes]

media = total / len(meses)

print("Total vendido:", reais(total))
print("Média por mês:", reais(media))
print("Melhor mês:", achar_maior(meses))
print("Produto que mais rendeu:", achar_maior(produtos))

arquivo = open("modelo.html", encoding="utf-8")
pagina = arquivo.read()
arquivo.close()

pagina = pagina.replace("{{total}}", reais(total))
pagina = pagina.replace("{{media}}", reais(media))
pagina = pagina.replace("{{melhor_mes}}", achar_maior(meses))
pagina = pagina.replace("{{melhor_produto}}", achar_maior(produtos))
pagina = pagina.replace("{{meses}}", montar_barras(meses))
pagina = pagina.replace("{{produtos}}", montar_barras(produtos))

arquivo = open("index.html", "w", encoding="utf-8")
arquivo.write(pagina)
arquivo.close()

print("Página criada: index.html")
