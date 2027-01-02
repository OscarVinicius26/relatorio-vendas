# Relatório de vendas: detalhes

[Voltar](README.md)

- **Mais vendidos por período:** os três primeiros em cada parte do dia, dia da semana ou mês, e o produto que vende mais que o normal ali.
- **Totais:** por tipo de venda, horário, dia, mês e produto.
- **Na hora:** com mais de uma janela aberta, a venda feita em uma aparece nas outras em cerca de um segundo.
- **Banco de dados:** SQLite, com as tabelas `produtos` e `vendas`. Os totais saem de consultas SQL, em [banco.py](banco.py).
- **Produtos e preços:** dá para criar, mudar e tirar pela página. Se o produto mudar de preço, as vendas antigas continuam certas.

## Como usar

Instale o [Python](https://www.python.org/downloads) e abra `abrir.bat`, ou rode `python servidor.py`. Não precisa instalar mais nada. O botão **Experimentar com vendas inventadas** cria seis meses de vendas.

As vendas ficam no arquivo `vendas.db`, neste computador.

Testes: `python -m unittest discover testes`

## O que ainda falta

- Não controla o estoque.
- Funciona em um computador só, sem senha.
