# Relatório de vendas

Registra cada venda na hora, em um banco de dados, e mostra os totais por tipo, horário, dia, mês e produto.

![Etiquetas dos produtos para registrar a venda e os gráficos do período](telas/relatorio.png)

- **Na hora:** com mais de uma janela aberta, a venda feita em uma aparece nas outras em cerca de um segundo.
- **Banco de dados:** SQLite, com as tabelas `produtos` e `vendas`. Os totais saem de consultas SQL, em [banco.py](banco.py).
- **Preço guardado na venda:** se o produto mudar de preço, as vendas antigas continuam certas.

Os produtos e as vendas da imagem são inventados.

## Como usar

Instale o [Python](https://www.python.org/downloads) e abra `abrir.bat`, ou rode `python servidor.py`. Não precisa instalar mais nada. O botão **Experimentar com vendas inventadas** cria seis meses de vendas.

As vendas ficam no arquivo `vendas.db`, neste computador.

Testes: `python -m unittest discover testes`

## O que ainda falta

- Os produtos e os preços ainda são mudados direto no banco, sem uma tela.
- Funciona em um computador só, sem senha.
