const $ = id => document.getElementById(id);
const MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
const reais = centavos => (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const vendasEscritas = n => `${n.toLocaleString("pt-BR")} ${n === 1 ? "venda" : "vendas"}`;

function cria(tag, texto, classe) {
  const e = document.createElement(tag);
  if (texto !== undefined) e.textContent = texto;
  if (classe) e.className = classe;
  return e;
}

async function pedir(caminho, dados) {
  const resposta = await fetch(caminho, dados && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados) });
  const corpo = await resposta.json();
  if (!resposta.ok) throw new Error(corpo.erro);
  return corpo;
}

// ---------- registrar ----------

let produtos = [];

function opcao(grupo, valor, classe, marcada, ...conteudo) {
  const label = cria("label", undefined, classe), entrada = cria("input"), dentro = cria("span");
  Object.assign(entrada, { type: "radio", name: grupo, value: valor, checked: marcada });
  dentro.append(...conteudo);
  label.append(entrada, dentro);
  return label;
}

function etiqueta({ id, nome, preco }, marcada) {
  const valor = cria("i");
  valor.append(cria("small", "R$"), (preco / 100).toFixed(2).replace(".", ","));
  return opcao("produto", id, "produto", marcada, cria("b", nome), valor);
}

function mostrarProdutos(novos) {
  const antes = escolhido()?.id;
  produtos = novos;
  $("produtos").replaceChildren($("produtos").firstElementChild, ...produtos.map(p => etiqueta(p, p.id === antes)));
  mostrarValor();
}

const escolhido = () => produtos.find(p => p.id === Number(new FormData($("caixa")).get("produto")));

function mostrarValor() {
  const produto = escolhido(), quantidade = Number($("quantidade").value);
  $("registrar").disabled = !produto || !(quantidade > 0);
  $("registrar").textContent = produto ? `Registrar ${reais(produto.preco * quantidade)}` : "Escolha um produto";
}

$("caixa").addEventListener("input", mostrarValor);
$("caixa").addEventListener("click", e => {
  const soma = Number(e.target.dataset.soma);
  if (!soma) return;
  $("quantidade").value = Math.min(999, Math.max(1, Number($("quantidade").value) + soma));
  mostrarValor();
});
$("caixa").addEventListener("submit", async e => {
  e.preventDefault();
  const produto = escolhido(), quantidade = Number($("quantidade").value), tipo = new FormData(e.target).get("tipo");
  try {
    await pedir("api/vender", { produto: produto.id, tipo, quantidade });
    $("recado").textContent = `Registrada: ${quantidade} × ${produto.nome}`;
    $("quantidade").value = 1;
    mostrarValor();
    atualizar();
  } catch (erro) {
    $("recado").textContent = erro.message || "Não deu para registrar.";
  }
});

// ---------- produtos e preços ----------

function linhaDoProduto({ id, nome = "", preco } = {}) {
  const tr = cria("tr"), campoNome = cria("input"), campoPreco = cria("input"), tirar = cria("button", "Tirar"), celulas = [cria("td"), cria("td"), cria("td")];
  if (id) tr.dataset.id = id;
  Object.assign(campoNome, { value: nome, required: true, maxLength: 40, name: "nome", ariaLabel: "Nome do produto" });
  Object.assign(campoPreco, { value: preco ? (preco / 100).toFixed(2).replace(".", ",") : "", required: true, inputMode: "decimal", name: "preco", ariaLabel: "Preço em reais" });
  tirar.type = "button";
  tirar.setAttribute("aria-label", `Tirar ${nome || "este produto"}`);
  tirar.onclick = () => tr.remove();
  celulas[0].append(campoNome); celulas[1].append(campoPreco); celulas[2].append(tirar);
  tr.append(...celulas);
  return tr;
}

// aceita 12,5  12,50  12.50 e 1.250,00
function emCentavos(texto) {
  let t = texto.replace(/R\$|\s/g, "");
  if (t.includes(",") || /^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "").replace(",", ".");
  return /^\d+(\.\d{1,2})?$/.test(t) ? Math.round(Number(t) * 100) : null;
}

$("mudar").onclick = () => {
  $("aviso").textContent = "";
  $("linhas").replaceChildren(...produtos.map(linhaDoProduto));
  $("cadastro").showModal();
};
$("fechar").onclick = () => $("cadastro").close();
$("novo").onclick = () => {
  $("linhas").append(linhaDoProduto());
  $("linhas").lastChild.querySelector("input").focus();
};
$("lista-produtos").addEventListener("submit", async e => {
  e.preventDefault();
  const linhas = [...$("linhas").rows], ficaram = new Set(linhas.map(l => Number(l.dataset.id)));
  const lista = linhas.map(l => ({ id: Number(l.dataset.id) || null, nome: l.querySelector("[name=nome]").value, preco: emCentavos(l.querySelector("[name=preco]").value), linha: l }));
  const errado = lista.find(p => !p.preco);
  if (errado) {
    $("aviso").textContent = `Confira o preço de ${errado.nome}. Exemplo: 12,50`;
    return errado.linha.querySelector("[name=preco]").focus();
  }
  try {
    const mudou = lista.filter(p => { const antes = produtos.find(a => a.id === p.id); return !antes || antes.nome !== p.nome || antes.preco !== p.preco; });
    const salvo = await pedir("api/produtos", { produtos: mudou.map(({ id, nome, preco }) => ({ id, nome, preco })), tirar: produtos.filter(p => !ficaram.has(p.id)).map(p => p.id) });
    mostrarProdutos(salvo.produtos);
    $("cadastro").close();
    atualizar();
  } catch (erro) {
    $("aviso").textContent = erro.message || "Não deu para salvar.";
  }
});

// ---------- mais vendidos ----------

const SEMANA = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
const CORTES = {
  parte: { nome: "Parte do dia", ordem: ["manha", "tarde", "noite"], titulo: p => ({ manha: "Manhã, até 12h", tarde: "Tarde, das 12h às 18h", noite: "Noite, depois das 18h" })[p] },
  semana: { nome: "Dia da semana", ordem: ["1", "2", "3", "4", "5", "6", "0"], titulo: p => SEMANA[p] },
  mes: { nome: "Mês", titulo: p => nomeDoMes(p) },
};
let mais = {};

const porCento = n => `${Math.round(n)}%`;

function mostrarMais() {
  const corte = $("cortes").querySelector(":checked").value, { ordem, titulo } = CORTES[corte], linhas = mais[corte];
  const partes = (ordem || [...new Set(linhas.map(l => l.parte))].slice(-12)).filter(p => linhas.some(l => l.parte === p));
  $("prateleiras").replaceChildren(...partes.map(parte => {
    const aqui = linhas.filter(l => l.parte === parte), caixa = cria("article"), lista = cria("ol");
    lista.append(...aqui.filter(l => l.lugar <= 3).map(l => {
      const item = cria("li");
      item.append(cria("b", l.nome), cria("span", l.unidades.toLocaleString("pt-BR")));
      comDica(item, `${l.nome}: ${reais(l.total)}`);
      return item;
    }));
    const nome = cria("h4", titulo(parte));
    nome.append(cria("small", "Unidades"));
    caixa.append(nome, lista);
    const forte = aqui.filter(l => l.destaque).sort((a, b) => b.aqui / b.normal - a.aqui / a.normal)[0];
    if (forte) {
      const p = cria("p", "Vende mais que o normal:");
      p.append(cria("br"), cria("b", forte.nome), cria("br"), `${porCento(forte.aqui)} das unidades aqui, ${porCento(forte.normal)} no geral`);
      caixa.append(p);
    }
    return caixa;
  }));
  $("nada").hidden = partes.length > 0;
}

$("cortes").append(...Object.entries(CORTES).map(([id, c], i) => opcao("corte", id, "corte", i === 0, c.nome)));
$("cortes").addEventListener("change", mostrarMais);

// ---------- relatório ----------

let marca = "", maiorId = Infinity, mostrado;

function barras(lugar, linhas) {
  const maior = Math.max(...linhas.map(l => l.total), 1);
  lugar.replaceChildren(...linhas.flatMap(l => {
    const trilho = cria("div", undefined, "trilho"), barra = cria("i");
    barra.style.width = `${l.total / maior * 100}%`;
    trilho.append(barra);
    comDica(trilho, `${l.nome}: ${vendasEscritas(l.vendas)}`);
    return [cria("span", l.nome), trilho, cria("span", reais(l.total), "valor")];
  }));
}

function colunas(lugar, linhas, cada) {
  const maior = Math.max(...linhas.map(l => l.total), 1), melhor = linhas.findIndex(l => l.total === maior);
  lugar.replaceChildren(...linhas.map((l, i) => {
    const caixa = cria("div"), barra = cria("i");
    barra.style.height = `${l.total / maior * 100}%`;
    caixa.append(barra);
    if (i === melhor) { const valor = cria("b", reais(l.total)); valor.style.top = "0"; caixa.append(valor); }
    if (i % cada === 0) caixa.append(cria("span", l.curto));
    comDica(caixa, `${l.nome}: ${reais(l.total)}, ${vendasEscritas(l.vendas)}`);
    return caixa;
  }));
}

// o banco só devolve o que teve venda; os horários e dias parados entram aqui com zero
const completar = (nomes, linhas) => nomes.map(n => ({ ...(linhas.find(l => l.nome === n.id) || { total: 0, vendas: 0 }), nome: n.nome, curto: n.curto }));

function horarios(linhas) {
  const horas = linhas.map(l => Number(l.nome)), de = Math.min(7, ...horas), ate = Math.max(20, ...horas);
  return completar(Array.from({ length: ate - de + 1 }, (_, i) => ({ id: String(de + i).padStart(2, "0"), nome: `Das ${de + i}h às ${de + i + 1}h`, curto: `${de + i}h` })), linhas);
}

function dias(linhas, [primeiro, ultimo]) {
  const quantos = Math.round((new Date(`${ultimo}T12:00:00`) - new Date(`${primeiro}T12:00:00`)) / 864e5) + 1;
  return completar(Array.from({ length: quantos }, (_, i) => {
    const d = new Date(`${primeiro}T12:00:00`);
    d.setDate(d.getDate() + i);
    const doisNumeros = n => String(n).padStart(2, "0"), curto = `${doisNumeros(d.getDate())}/${doisNumeros(d.getMonth() + 1)}`;
    return { id: `${d.getFullYear()}-${doisNumeros(d.getMonth() + 1)}-${doisNumeros(d.getDate())}`, nome: curto, curto };
  }), linhas);
}

const nomeDoMes = id => `${MESES[Number(id.slice(5)) - 1]} de ${id.slice(0, 4)}`;

function mostrar(r) {
  const nenhuma = r.marca.startsWith("0-");
  $("vazio").hidden = !nenhuma;
  $("graficos").hidden = nenhuma;
  $("total").textContent = reais(r.resumo.total);
  $("contas").textContent = r.resumo.vendas ? `${vendasEscritas(r.resumo.vendas)}, média de ${reais(r.resumo.total / r.resumo.vendas)}` : "Nenhuma venda neste período";
  const doMaior = linhas => [...linhas].sort((a, b) => b.total - a.total);
  barras($("tipo"), doMaior(r.tipo));
  barras($("produto"), doMaior(r.produto));
  barras($("mes"), r.mes.slice(-12).map(l => ({ ...l, nome: nomeDoMes(l.nome) })));
  colunas($("horario"), horarios(r.horario), 2);
  const porDia = dias(r.dia, r.dias);
  colunas($("dia"), porDia, Math.ceil(porDia.length / (innerWidth < 820 ? 7 : 15)));
  $("titulo-dia").textContent = `Por dia, de ${porDia[0].nome} a ${porDia.at(-1).nome}`;
  mais = r.mais;
  mostrarMais();
  $("ultimas").replaceChildren(...r.ultimas.map(v => {
    const tr = cria("tr"), cancelar = cria("button", "Cancelar"), acao = cria("td"), hoje = v.quando.startsWith(r.agora);
    if (v.id > maiorId) tr.className = "nova";
    cancelar.type = "button";
    cancelar.onclick = () => confirmar(acao, v.id);
    acao.append(cancelar);
    tr.append(cria("td", hoje ? v.quando.slice(11, 16) : `${v.quando.slice(8, 10)}/${v.quando.slice(5, 7)} ${v.quando.slice(11, 16)}`), cria("td", v.produto), cria("td", v.tipo), cria("td", v.quantidade, "n"), cria("td", reais(v.total), "n"), acao);
    return tr;
  }));
  maiorId = Math.max(0, ...r.ultimas.map(v => v.id));
  marca = r.marca;
  mostrado = r;
}

function confirmar(lugar, id) {
  const sim = cria("button", "Cancelar venda"), nao = cria("button", "Voltar");
  sim.onclick = async () => { await pedir("api/cancelar", { id }).catch(() => {}); atualizar(); };
  nao.onclick = atualizar;
  lugar.style.whiteSpace = "nowrap";
  lugar.replaceChildren(sim, nao);
}

async function atualizar() {
  const pedido = new URLSearchParams({ periodo: $("periodo").value });
  if ($("periodo").value === "datas") {
    if (!$("de").value || !$("ate").value) return;
    pedido.set("de", $("de").value);
    pedido.set("ate", $("ate").value);
  }
  mostrar(await pedir(`api/relatorio?${pedido}`));
}

function trocarPeriodo() {
  const datas = $("periodo").value === "datas";
  $("datas").hidden = !datas;
  if (datas && !$("de").value) { [$("de").value, $("ate").value] = mostrado.dias; }
  atualizar().catch(erro => { $("contas").textContent = erro.message; });
}

// Pergunta a cada segundo se entrou venda por outra janela. Só busca tudo de novo quando entrou.
async function vigiar() {
  try {
    const nova = (await pedir("api/marca")).marca;
    if (nova !== marca) {
      if (nova.split("-")[2] !== marca.split("-")[2]) mostrarProdutos((await pedir("api/inicio")).produtos);
      await atualizar();
      marca = nova;
    }
    if ($("recado").dataset.queda) { $("recado").textContent = ""; delete $("recado").dataset.queda; }
  } catch {
    $("recado").textContent = "O programa foi fechado. Abra de novo para registrar.";
    $("recado").dataset.queda = "1";
  }
  setTimeout(vigiar, 1000);
}

function comDica(e, texto) {
  e.onpointermove = ev => {
    const d = $("dica");
    d.textContent = texto;
    d.hidden = false;
    d.style.left = `${Math.min(innerWidth - d.offsetWidth - 8, ev.clientX + 12)}px`;
    d.style.top = `${Math.max(8, ev.clientY - 44)}px`;
  };
  e.onpointerleave = () => { $("dica").hidden = true; };
}

$("periodo").onchange = $("de").onchange = $("ate").onchange = trocarPeriodo;
$("exemplo").onclick = async () => { await pedir("api/exemplo", {}); atualizar(); };

(async () => {
  const inicio = await pedir("api/inicio");
  mostrarProdutos(inicio.produtos);
  $("tipos").append(...inicio.tipos.map((t, i) => opcao("tipo", t, "tipo", i === 0, t)));
  await atualizar();
  vigiar();
})();
