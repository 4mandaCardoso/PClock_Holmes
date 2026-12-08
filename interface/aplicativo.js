// O estado visual mantém somente o ID do caso; o conteúdo fica no servidor local.
let casoAtual = null,
  produtos = [],
  categoriaSelecionada = "all";
const estiloDaNavegacao = document.createElement("link");
estiloDaNavegacao.rel = "stylesheet";
estiloDaNavegacao.href = "/interface/navegacao.css";
document.head.append(estiloDaNavegacao);
const $ = (id) => document.getElementById(id);
// Ícones SVG locais evitam dependência de serviços externos.
const icones = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  power: '<path d="M12 2v10"/><path d="M6.3 5.7a9 9 0 1 0 11.4 0"/>',
  gpu: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="4"/><path d="M6 8h.01M18 16h.01"/>',
  monitor:
    '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  temp: '<path d="M14 14.8V5a3 3 0 0 0-6 0v9.8a5 5 0 1 0 6 0Z"/><path d="M11 10v7"/>',
  folder: '<path d="M3 7h6l2 2h10l-2 10H3z"/>',
  cart: '<circle cx="9" cy="20" r="1"/><circle cx="18" cy="20" r="1"/><path d="M3 4h2l2 11h12l2-8H6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  arrow: '<path d="M7 17 17 7M8 7h9v9"/>',
  moon: '<path d="M20 14.2A8 8 0 0 1 9.8 4 8 8 0 1 0 20 14.2Z"/>',
  trash: '<path d="M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
};
function criarIcone(name) {
  let s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("fill", "none");
  s.setAttribute("stroke", "currentColor");
  s.setAttribute("stroke-width", "1.7");
  s.setAttribute("stroke-linecap", "round");
  s.setAttribute("stroke-linejoin", "round");
  s.innerHTML = icones[name] || icones.search;
  return s;
}
function criarElemento(tag, text, cls) {
  const n = document.createElement(tag);
  if (text) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
// Centraliza requisições JSON e transforma erros HTTP em mensagens visíveis.
async function api(url, data) {
  const r = await fetch(
    url,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  if (!r.ok) {
    const error = await r.json().catch(() => ({}));
    throw Error(error.error || (r.status === 413 ? "A mensagem está longa demais." : "Não foi possível conectar ao servidor local."));
  }
  return r.json();
}
// Só apaga depois da confirmação; o servidor limita a exclusão ao ID do caso.
async function apagarConversa(x) {
  if (
    !confirm(
      `Apagar o caso “${x.title}”? As mensagens, o carrinho e o feedback deste caso serão removidos permanentemente.`,
    )
  )
    return;
  try {
    const r = await fetch("/api/cases/" + encodeURIComponent(x.id), {
      method: "DELETE",
    });
    if (!r.ok) throw Error("Não foi possível apagar o caso.");
    if (casoAtual === x.id) {
      casoAtual = null;
      $("title").textContent = "Escritório de investigação";
      $("welcome").hidden = false;
      $("messages").hidden = true;
      $("messages").replaceChildren();
      $("case-scroll").scrollTop = 0;
      $("cart").replaceChildren(
        criarElemento(
          "p",
          "Seu carrinho está vazio. Adicione uma peça para começar.",
          "empty-state",
        ),
      );
      $("cartCount").textContent = "0";
    }
    await listarConversas();
  } catch (e) {
    $("status").textContent = e.message;
  }
}
// O mesmo menu atende ao botão direito e ao botão acessível de opções.
function mostrarMenu(x, anchor, event) {
  document.querySelector(".case-menu")?.remove();
  const menu = criarElemento("div", null, "case-menu");
  menu.setAttribute("role", "menu");
  const button = criarElemento("button", null, "case-menu-delete");
  button.setAttribute("role", "menuitem");
  button.append(criarIcone("trash"), document.createTextNode("Apagar conversa"));
  button.onclick = () => {
    menu.remove();
    apagarConversa(x);
  };
  menu.append(button);
  document.body.append(menu);
  const rect = anchor.getBoundingClientRect();
  const px = event?.clientX ?? rect.right,
    py = event?.clientY ?? rect.bottom;
  menu.style.left =
    Math.max(8, Math.min(px, innerWidth - menu.offsetWidth - 8)) + "px";
  menu.style.top =
    Math.max(8, Math.min(py, innerHeight - menu.offsetHeight - 8)) + "px";
  button.focus();
}
document.addEventListener("pointerdown", (e) => {
  if (!e.target.closest(".case-menu"))
    document.querySelector(".case-menu")?.remove();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") document.querySelector(".case-menu")?.remove();
});
let modoSelecaoCasos = false;
const casosSelecionados = new Set();

function limparTelaAtual() {
  casoAtual = null;
  $("title").textContent = "Escritório de investigação";
  $("welcome").hidden = false;
  $("messages").hidden = true;
  $("messages").replaceChildren();
  $("case-scroll").scrollTop = 0;
  $("cart").replaceChildren(
    criarElemento("p", "Seu carrinho está vazio. Adicione uma peça para começar.", "empty-state"),
  );
  $("cartCount").textContent = "0";
}

async function listarConversas() {
  let rows = await api("/api/cases");
  $("cases").replaceChildren();
  rows.forEach((x) => {
    let row = criarElemento("div", null, "case-row" + (x.id === casoAtual ? " active" : ""));
    if (modoSelecaoCasos) {
      const cb = criarElemento("input", null, "case-checkbox");
      cb.type = "checkbox";
      cb.checked = casosSelecionados.has(x.id);
      cb.onchange = () => {
        if (cb.checked) casosSelecionados.add(x.id);
        else casosSelecionados.delete(x.id);
      };
      row.append(cb);
    }
    let b = criarElemento("button", null, "case-open");
    b.append(criarIcone("folder"), criarElemento("span", x.title));
    b.onclick = () => abrirConversa(x.id);
    row.oncontextmenu = (e) => {
      e.preventDefault();
      mostrarMenu(x, row, e);
    };
    let more = criarElemento("button", "⋯", "case-more");
    more.setAttribute("aria-label", "Opções de " + x.title);
    more.onclick = (e) => {
      e.stopPropagation();
      mostrarMenu(x, more);
    };
    row.append(b, more);
    $("cases").append(row);
  });
}
async function garantirConversa() {
  if (!casoAtual) {
    let d = await api("/api/cases", {});
    await abrirConversa(d.id);
  }
}
async function alterarCarrinho(id, operation) {
  try {
    await garantirConversa();
    const conversa = casoAtual;
    await api("/api/cart", { conversation: conversa, item_id: id, operation });
    if (casoAtual === conversa) await abrirConversa(conversa);
  } catch (erro) {
    $("status").textContent = erro.message;
  }
}
const fotosOficiais = new Map();
let pecasNoCarrinho = new Set();
let buscaNoCarrinho = null;
const rotulosEstoque = {
  in_stock: "Em estoque na consulta", unavailable: "Oferta indisponível",
  unknown: "Consulta inconclusiva", not_found: "Nenhuma oferta da variante exata localizada",
  stale: "Estoque e preço precisam ser atualizados",
};

function cartaoDeProduto(x, where) {
  let row = criarElemento(
    "div",
    null,
    where === "suggestion" ? "product-card suggestion-product" : "product-card",
  );
  let copy = criarElemento("div", null, "product-copy");
  const titulo = criarElemento("strong", x.model, "product-title");
  titulo.title = x.model;
  copy.append(titulo, criarElemento("small", x.variant));
  const comercial = x.commercial || (x.merchant ? x : null);
  const statusOferta = x.stock_status || comercial?.availability;
  if (x.recommendation?.length) {
    copy.append(criarElemento("small", x.recommendation.join(" · ")));
  }
  if (comercial) {
    if (comercial.merchant) {
      copy.append(criarElemento("small", "Oferta de " + comercial.merchant +
        (comercial.seller && comercial.seller !== comercial.merchant ? " · " + comercial.seller : "")));
    }
    if (statusOferta) copy.append(criarElemento("small", rotulosEstoque[statusOferta]));
    if (comercial.price_brl != null) {
      const price = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(Number(comercial.price_brl));
      copy.append(criarElemento("strong", statusOferta && statusOferta !== "in_stock" ? "Último preço: " + price : price));
    }
    if (comercial.price_trend && (!statusOferta || statusOferta === "in_stock")) {
      const tr = comercial.price_trend;
      const fmt = (v) => new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(Math.abs(v));
      let textoTrend = `📊 ${tr.observacoes}ª leitura salva`;
      let clsTrend = "price-trend";
      if (tr.direcao === "caiu") {
        textoTrend = `📉 Caiu ${fmt(tr.variacao_brl)} (${tr.observacoes} leituras)`;
        clsTrend += " down";
      } else if (tr.direcao === "subiu") {
        textoTrend = `📈 Subiu ${fmt(tr.variacao_brl)} (${tr.observacoes} leituras)`;
        clsTrend += " up";
      } else if (tr.direcao === "estavel") {
        textoTrend = `➖ Preço estável (${tr.observacoes} leituras)`;
      }
      copy.append(criarElemento("small", textoTrend, clsTrend));
    }
    const instante = new Date(comercial.checked_at || comercial.observed_at);
    if (Number.isFinite(instante.getTime())) {
      copy.append(criarElemento("small", "Consultado em " + instante.toLocaleString("pt-BR", { timeZone: "America/Bahia" })));
    }
    if (comercial.source_url) {
      const link = criarElemento("a", "Ver na loja", "offer-link");
      link.href = comercial.source_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      copy.append(link);
    }
  }
  if (x.technical_url || (!x.merchant && x.source_url)) {
    const ficha = criarElemento("a", "Ver ficha técnica", "offer-link");
    ficha.href = x.technical_url || x.source_url;
    ficha.target = "_blank";
    ficha.rel = "noopener noreferrer";
    copy.append(ficha);
  }
  const miniatura = criarElemento("div", null, "product-thumb-placeholder");
  const categoriaIcone = x.kind === "gpu" ? "gpu" : (["monitor", "laptop"].includes(x.kind) ? "monitor" : "folder");
  miniatura.append(criarIcone(categoriaIcone));
  miniatura.title = "Foto indisponível";
  function mostrarFoto(url) {
    const imagem = criarElemento("img", null, "product-thumb");
    imagem.alt = x.model;
    imagem.loading = "lazy";
    imagem.referrerPolicy = "no-referrer";
    imagem.onerror = () => imagem.replaceWith(miniatura);
    imagem.src = url;
    miniatura.replaceWith(imagem);
  }
  row.append(miniatura);
  const foto = x.merchant ? comercial?.image_url || x.image_url : x.image_url || comercial?.image_url;
  if (foto) {
    mostrarFoto(foto);
  } else if (where === "cart" && !x.merchant) {
    if (!fotosOficiais.has(x.id)) {
      const consulta = api("/api/catalog/" + encodeURIComponent(x.id) + "/photo").catch(() => null);
      fotosOficiais.set(x.id, consulta);
    }
    fotosOficiais.get(x.id).then((d) => {
      if (d?.image_url && miniatura.isConnected) mostrarFoto(d.image_url);
    });
  }
  let b = criarElemento("button", null, "cart-action");
  const noCarrinho = where === "cart";
  const jaAdicionado = !noCarrinho && pecasNoCarrinho.has(x.id);
  b.disabled = jaAdicionado;
  b.append(criarIcone(noCarrinho ? "trash" : "plus"),
    document.createTextNode(noCarrinho ? "Remover" : jaAdicionado ? "No carrinho" : "Adicionar"));
  b.onclick = () => alterarCarrinho(x.id, noCarrinho ? "remove" : "add");
  row.append(copy, b);
  return row;
}
// Filtra o catálogo já carregado por nome, fabricante, variante e categoria.
function renderizarCatalogo() {
  let query = $("productSearch").value.trim().toLocaleLowerCase("pt-BR");
  let filtered = produtos.filter(
    (x) =>
      (categoriaSelecionada === "all" || x.kind === categoriaSelecionada) &&
      `${x.model} ${x.manufacturer} ${x.variant}`
        .toLocaleLowerCase("pt-BR")
        .includes(query),
  );
  $("catalog").replaceChildren();
  if (!filtered.length)
    $("catalog").append(criarElemento("p", "Nenhuma peça encontrada.", "empty-state"));
  filtered.forEach((x) => $("catalog").append(cartaoDeProduto(x, "catalog")));
}
// Reconstrói o histórico e o carrinho a partir do estado persistido do caso.
async function abrirConversa(id) {
  casoAtual = id;
  let d = await api("/api/cases/" + id);
  if (casoAtual !== id) return;
  pecasNoCarrinho = new Set(d.cart.map((x) => x.id));
  mostrarOfertasDoCarrinho();
  $("title").textContent = d.state.title || "Novo caso";
  let msgs = d.state.messages || [];
  $("welcome").hidden = !!msgs.length;
  $("messages").hidden = !msgs.length;
  $("messages").replaceChildren();
  msgs.forEach((x, indice) => {
    let wrap = criarElemento("div", null, "message-row " + x.role);
    if (x.role === "assistant") {
      let avatar = criarElemento("img", null, "message-avatar");
      avatar.src = "/interface/logo.png";
      avatar.alt = "";
      wrap.append(avatar);
    }
    let bubble = criarElemento("div", null, "bubble " + x.role);
    if (x.role === "assistant") {
      bubble.append(criarElemento("strong", "PClock Holmes", "message-author"));
      if (x.etapas?.length || x.tempo_ms != null) {
        const seg = x.tempo_ms != null ? (x.tempo_ms / 1000).toFixed(2).replace(".", ",") + " s" : "";
        const detalhes = criarElemento("details", null, "thinking-trace");
        const resumo = criarElemento(
          "summary",
          seg ? `Respondeu em ${seg}` : "Ver etapas da investigação",
        );
        detalhes.append(resumo);
        const lista = criarElemento("ul");
        (x.etapas || []).forEach((passo) => lista.append(criarElemento("li", passo)));
        const nomesEtapas = { interpretacao: "Interpretação", inferencia: "Inferência", externo: "Consultas externas" };
        Object.entries(x.tempos_ms || {}).forEach(([chave, ms]) => {
          if (ms > 0 && nomesEtapas[chave]) lista.append(criarElemento("li", `${nomesEtapas[chave]} · ${ms} ms`));
        });
        detalhes.append(lista);
        bubble.append(detalhes);
      }
    }
    bubble.append(renderizarTextoFormatado(x.text));
    if (x.chart?.barras?.length) {
      bubble.append(renderizarGrafico(x.chart));
    }
    const listaCards = [
      ...(x.retail_cards || []),
      ...(x.cards || []).flatMap((id) => {
        const produto = produtos.find((p) => p.id === id);
        return produto ? [{ ...produto, recommendation: x.card_recommendations?.[id] }] : [];
      }),
    ];
    if (listaCards.length) {
      const faixa = criarElemento("div", null, "cards-horizontal");
      listaCards.forEach((item) => faixa.append(cartaoDeProduto(item, "suggestion")));
      bubble.append(faixa);
    }
    if (x.retail_links?.length) bubble.append(criarLinksDeLojas(x.retail_links));
    if (x.role === "assistant") {
      const fb = criarElemento("div", null, "feedback-bar");
      const up = criarElemento("button", "👍", "feedback-btn");
      up.type = "button";
      up.title = "Resposta útil";
      const down = criarElemento("button", "👎", "feedback-btn");
      down.type = "button";
      down.title = "Resposta precisa melhorar (salva para revisão/treino)";
      up.onclick = async () => {
        await api("/api/feedback", { conversation: id, message: x.text, message_index: indice, rating: 1 });
        fb.textContent = "Obrigado pelo retorno positivo!";
      };
      down.onclick = async () => {
        await api("/api/feedback", { conversation: id, message: x.text, message_index: indice, rating: -1 });
        fb.textContent = "Registrado na fila de melhoria contínua.";
      };
      fb.append(up, down);
      bubble.append(fb);
    }
    wrap.append(bubble);
    $("messages").append(wrap);
  });
  const scroll = $("case-scroll");
  scroll.scrollTop = msgs.length ? scroll.scrollHeight : 0;
  $("cart").replaceChildren();
  $("cartCount").textContent = d.cart.length;
  renderizarProjetosCarrinho(d);
  renderizarSeletorModo(d);
  renderizarAlertasCarrinho(d.cart_alerts || []);
  renderizarEnergiaCarrinho(d.power_summary);
  const verificacoes = $("cart-checks");
  verificacoes.hidden = !d.cart.length;
  if (d.cart_alerts?.length) verificacoes.open = true;
  if (!d.cart.length)
    $("cart").append(
      criarElemento(
        "p",
        "Seu carrinho está vazio. Adicione uma peça para começar.",
        "empty-state",
      ),
    );
  const carrinhoComercial = d.cart_commerce || d.cart;
  carrinhoComercial.forEach((x) => {
    $("cart").append(cartaoDeProduto(x, "cart"));
    if (x.alternatives?.length) {
      const opcoes = criarElemento("details", null, "product-copy");
      opcoes.append(criarElemento("summary", "Outras ofertas para " + x.model));
      x.alternatives.forEach((oferta) => {
        const motivo = oferta.match === "exact" ? "Mesma variante" : "Mesma categoria · confira a compatibilidade";
        opcoes.append(cartaoDeProduto({ ...oferta, recommendation: [motivo] }, "suggestion"));
      });
      $("cart").append(opcoes);
    }
  });
  const ofertas = carrinhoComercial.filter((peca) => peca.stock_status === "in_stock")
    .map((peca) => peca.commercial).filter((oferta) => oferta?.price_brl != null);
  const resumo = $("cart-overview");
  resumo.replaceChildren(criarElemento("strong", d.cart.length === 1 ? "1 peça selecionada" : `${d.cart.length} peças selecionadas`));
  if (ofertas.length) {
    const centavos = ofertas.reduce((total, peca) => total + Math.round(Number(peca.price_brl) * 100), 0);
    const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(centavos / 100);
    resumo.append(criarElemento("span", `${reais} em ofertas confirmadas · sem frete`));
  } else if (d.cart.length) {
    resumo.append(criarElemento("span", "Sem preços confirmados agora"));
  }
  if (d.cart.length) {
    const acoes = criarElemento("div", null, "cart-bottom-actions");
    const atualizar = criarElemento("button", "Atualizar ofertas", "cart-action cart-primary");
    atualizar.type = "button";
    atualizar.onclick = async () => {
      const id = casoAtual;
      atualizar.disabled = true;
      atualizar.textContent = "Consultando lojas…";
      try {
        await api("/api/cart/refresh", { conversation: id });
        if (casoAtual === id) await abrirConversa(id);
      } catch (erro) {
        if (casoAtual === id) $("status").textContent = erro.message;
      } finally {
        atualizar.disabled = false;
        atualizar.textContent = "Atualizar ofertas";
      }
    };
    const verificar = criarElemento("button", "Verificar carrinho", "cart-action");
    verificar.type = "button";
    verificar.onclick = () => {
      $("input").value = "Verificar o carrinho";
      $("form").requestSubmit();
    };
    const sugerir = criarElemento("button", "Sugerir próximos componentes", "cart-action");
    sugerir.type = "button";
    sugerir.onclick = () => {
      $("input").value = "Quais outros componentes baseado no meu carrinho eu posso comprar?";
      $("form").requestSubmit();
    };
    acoes.append(atualizar, verificar, sugerir);
    resumo.append(acoes);
  }
  await listarConversas();
}

function criarLinksDeLojas(lojas) {
  const links = criarElemento("div", null, "retail-links");
  for (const loja of lojas) {
    const link = criarElemento("a", "Buscar em " + loja.merchant, "offer-link");
    link.href = loja.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    links.append(link);
  }
  return links;
}

function mostrarOfertasDoCarrinho() {
  const resultados = $("cart-store-results");
  resultados.replaceChildren();
  const busca = buscaNoCarrinho?.caso === casoAtual ? buscaNoCarrinho : null;
  $("cart-store-status").textContent = busca?.status || "";
  (busca?.ofertas || []).forEach((oferta) => resultados.append(cartaoDeProduto(oferta, "store")));
  if (busca?.links?.length) resultados.append(criarLinksDeLojas(busca.links));
}

function selecionarOrigemDoCarrinho(ofertas) {
  $("show-store-offers").setAttribute("aria-pressed", String(ofertas));
  $("show-technical-catalog").setAttribute("aria-pressed", String(!ofertas));
  $("cart-store-panel").hidden = !ofertas;
  $("cart-catalog-panel").hidden = ofertas;
}

$("show-store-offers").onclick = () => selecionarOrigemDoCarrinho(true);
$("show-technical-catalog").onclick = () => selecionarOrigemDoCarrinho(false);
Array.from($("productFilter").options).filter((opcao) => opcao.value !== "all")
  .forEach((opcao) => $("store-category").append(opcao.cloneNode(true)));

$("cart-store-search").onsubmit = async (evento) => {
  evento.preventDefault();
  const botao = $("cart-store-submit");
  if (botao.disabled) return;
  botao.disabled = true;
  let id;
  try {
    await garantirConversa();
    id = casoAtual;
    buscaNoCarrinho = { caso: id, status: "Consultando preço e estoque…", ofertas: [] };
    mostrarOfertasDoCarrinho();
    const dados = await api("/api/cart/search", {
      conversation: id, category: $("store-category").value, query: $("store-query").value,
    });
    const n = dados.offers.length;
    const status = n ? `${n === 1 ? "1 oferta verificada" : n + " ofertas verificadas"} · Lojas consultadas: ${dados.stores.join(", ")}`
      : dados.stores.length ? "Nenhuma oferta com preço e estoque confirmados nessa busca."
      : "Nenhuma loja retornou uma cotação. Você pode abrir a busca da loja pelos links abaixo.";
    buscaNoCarrinho = { caso: id, status, ofertas: dados.offers, links: dados.retail_links };
    if (casoAtual === id) mostrarOfertasDoCarrinho();
  } catch (erro) {
    if (!id || casoAtual === id) $("cart-store-status").textContent = erro.message;
  } finally {
    botao.disabled = false;
  }
};

const OPCOES_MODO_CARRINHO = [
  ["montar_pc", "Montar um PC"],
  ["notebook", "Comprar um notebook"],
  ["celular", "Comprar um celular"],
  ["eletronica", "Arduino / Eletrônica"],
  ["livre", "Modo livre"],
];

function formatarValorGrafico(valor, unidade) {
  if (unidade === "R$") {
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(valor);
  }
  const num = Number.isInteger(valor) ? String(valor) : valor.toFixed(1).replace(".", ",");
  return unidade ? `${num} ${unidade}` : num;
}

function renderizarGrafico(chart) {
  const box = criarElemento("div", null, "chart-box");
  box.append(criarElemento("strong", chart.titulo, "chart-title"));
  if (chart.subtitulo) box.append(criarElemento("small", chart.subtitulo, "chart-sub"));
  const max = Math.max(...chart.barras.map((b) => Number(b.valor) || 0), 1);
  chart.barras.forEach((b) => {
    const linha = criarElemento("div", null, "chart-row");
    const topo = criarElemento("div", null, "chart-row-head");
    topo.append(
      criarElemento("span", b.rotulo, "chart-label"),
      criarElemento("strong", formatarValorGrafico(Number(b.valor) || 0, chart.unidade), "chart-val"),
    );
    const trilho = criarElemento("div", null, "chart-track");
    const barra = criarElemento("div", null, "chart-bar-fill " + (b.destaque || "neutro"));
    barra.style.width = Math.max(8, Math.round(((Number(b.valor) || 0) / max) * 100)) + "%";
    trilho.append(barra);
    linha.append(topo, trilho);
    box.append(linha);
  });
  return box;
}

function renderizarProjetosCarrinho(d) {
  const bar = $("cart-projects-bar");
  if (!bar) return;
  bar.replaceChildren();
  const projetos = d.state?.cart_projects || [];
  const ativoId = d.state?.active_cart_id;
  projetos.forEach((p) => {
    const wrapPill = criarElemento("span", null, "cart-project-wrap");
    const pill = criarElemento(
      "button",
      `${p.nome} (${(p.itens || []).length})`,
      "cart-project-pill" + (p.id === ativoId ? " active" : ""),
    );
    pill.type = "button";
    pill.onclick = async () => {
      await api("/api/cart/select", { conversation: casoAtual, project_id: p.id });
      await abrirConversa(casoAtual);
    };
    wrapPill.append(pill);
    if (projetos.length > 1) {
      const del = criarElemento("button", "×", "cart-project-del");
      del.type = "button";
      del.title = `Excluir carrinho ${p.nome}`;
      del.onclick = async (e) => {
        e.stopPropagation();
        if (!window.confirm(`Excluir o carrinho “${p.nome}”?`)) return;
        await fetch(`/api/cart/projects/${encodeURIComponent(p.id)}?conversation=${encodeURIComponent(casoAtual)}`, { method: "DELETE" });
        await abrirConversa(casoAtual);
      };
      wrapPill.append(del);
    }
    bar.append(wrapPill);
  });
  const novo = criarElemento("button", "+ Novo projeto", "cart-project-pill add");
  novo.type = "button";
  novo.onclick = async () => {
    const nome = window.prompt("Nome do novo carrinho de projeto (ex.: PC Gamer, Notebook Estudos):", "");
    if (nome === null) return;
    await api("/api/cart/projects", { conversation: casoAtual, name: nome.trim() || "Novo projeto", mode: "" });
    await abrirConversa(casoAtual);
  };
  bar.append(novo);
  if (projetos.length >= 2) {
    const cmp = criarElemento("button", "⚖️ Comparar projetos", "cart-project-pill add");
    cmp.type = "button";
    cmp.onclick = async () => {
      const res = await api("/api/cart/compare", { conversation: casoAtual });
      if (res.comparison) renderizarComparacaoProjetos(res.comparison);
    };
    bar.append(cmp);
  }
}

function renderizarEnergiaCarrinho(p) {
  const box = $("cart-power");
  if (!box) return;
  box.replaceChildren();
  if (!p) return;
  box.append(criarElemento("strong", `⚡ Consumo estimado: ~${p.consumo_w} W`, "power-title"));
  const pct = p.percentual_carga != null ? Math.min(100, p.percentual_carga) : Math.min(100, Math.round((p.consumo_w / p.recomendada_w) * 100));
  const trilho = criarElemento("div", null, "chart-track");
  const barra = criarElemento("div", null, "chart-bar-fill " + (p.status || "neutro"));
  barra.style.width = Math.max(10, pct) + "%";
  trilho.append(barra);
  box.append(trilho, criarElemento("small", p.nota_energia, "power-note"));
  if (p.gargalo) box.append(criarElemento("small", "⚖️ " + p.gargalo, "power-note"));
}

function renderizarComparacaoProjetos(comp) {
  const box = $("cart-compare");
  if (!box) return;
  box.replaceChildren();
  const cols = criarElemento("div", null, "compare-grid");
  [comp.projeto_a, comp.projeto_b].forEach((p) => {
    const card = criarElemento("div", null, "compare-card");
    card.append(
      criarElemento("strong", p.nome),
      criarElemento("small", `${p.modo} · ${p.qtd_itens} itens · ${p.total_fmt}`),
    );
    const lista = criarElemento("ul");
    (p.pros || []).forEach((x) => lista.append(criarElemento("li", "✅ " + x)));
    (p.contras || []).forEach((x) => lista.append(criarElemento("li", "⚠️ " + x)));
    card.append(lista);
    cols.append(card);
  });
  box.append(cols);
  if (comp.chart) box.append(renderizarGrafico(comp.chart));
}

function renderizarSeletorModo(d) {
  const box = $("cart-mode-picker");
  if (!box) return;
  box.replaceChildren();
  const modo = d.state?.cart_mode || "";
  if (modo) {
    const nomeModo = (OPCOES_MODO_CARRINHO.find(([k]) => k === modo) || [, modo])[1];
    const resumo = criarElemento("div", null, "cart-mode-active");
    resumo.append(criarElemento("span", `Objetivo: ${nomeModo}`));
    const trocar = criarElemento("button", "Trocar", "cart-mode-change");
    trocar.type = "button";
    trocar.onclick = () => {
      box.replaceChildren();
      montarBotoesModo(box);
    };
    resumo.append(trocar);
    box.append(resumo);
    return;
  }
  montarBotoesModo(box);
}

function montarBotoesModo(box) {
  box.append(criarElemento("p", "O que você deseja fazer neste carrinho?", "cart-mode-question"));
  const grid = criarElemento("div", null, "cart-mode-grid");
  OPCOES_MODO_CARRINHO.forEach(([codigo, rotulo]) => {
    const btn = criarElemento("button", rotulo, "cart-mode-btn");
    btn.type = "button";
    btn.onclick = async () => {
      if (!casoAtual) {
        let criado = await api("/api/cases", {});
        casoAtual = criado.id;
      }
      await api("/api/cart/mode", { conversation: casoAtual, mode: codigo });
      await abrirConversa(casoAtual);
    };
    grid.append(btn);
  });
  box.append(grid);
}

function renderizarAlertasCarrinho(alertas) {
  const box = $("cart-alerts");
  if (!box) return;
  box.replaceChildren();
  (alertas || []).forEach((a) => {
    const item = criarElemento(
      "div",
      (a.severidade === "erro" ? "⚠️ " : "ℹ️ ") + a.mensagem,
      "cart-alert " + (a.severidade || "aviso"),
    );
    box.append(item);
  });
}
async function iniciarInterface() {
  document.querySelectorAll(".logo,.mascot").forEach((n) => {
    let img = criarElemento("img");
    img.src = "/interface/logo.png";
    img.alt = "PClock Holmes";
    n.replaceChildren(img);
  });
  $("new").replaceChildren(criarIcone("plus"), document.createTextNode("Novo caso"));
  $("theme").replaceChildren(
    criarIcone("moon"),
    document.createTextNode("Modo escuro"),
  );
  document.querySelectorAll(".suggestions button").forEach((b, i) => {
    let text = b.dataset.prompt,
      desc = b.querySelector("small").textContent;
    b.replaceChildren();
    let badge = criarElemento("span", null, "suggestion-icon");
    badge.append(criarIcone(["power", "gpu", "monitor", "temp"][i]));
    let copy = criarElemento("span", null, "suggestion-copy");
    copy.append(criarElemento("b", text), criarElemento("small", desc));
    b.append(badge, copy, criarIcone("arrow"));
    b.onclick = () => {
      $("input").value = text;
      $("input").focus();
    };
  });
  produtos = await api("/api/catalog");
  renderizarCatalogo();
  await listarConversas();
}
$("new").onclick = async () => {
  let d = await api("/api/cases", {});
  abrirConversa(d.id);
};
const botaoEnviar = $("send-message");
botaoEnviar.append(criarIcone("search"));
// Preserva Shift+Enter e a confirmação de caracteres por métodos de composição.
$("input").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && !botaoEnviar.disabled) $("form").requestSubmit(botaoEnviar);
});

$("form").onsubmit = async (e) => {
  e.preventDefault();
  let text = $("input").value.trim();
  if (!text || botaoEnviar.disabled) return;
  // Bloqueia envios duplicados enquanto o caso é criado ou a resposta chega.
  botaoEnviar.disabled = true;
  let mensagemPendente;
  let user;
  try {
    await garantirConversa();
    const caseId = casoAtual;
    $("input").value = "";
    $("welcome").hidden = true;
    $("messages").hidden = false;
    user = criarElemento("div", null, "message-row user");
    const bubble = criarElemento("div", text, "bubble user");
    user.append(bubble);
    $("messages").append(user);
    mensagemPendente = criarElemento("div", null, "investigating");
    mensagemPendente.setAttribute("role", "status");
    const inicioEnvio = performance.now();
    const textoPensando = criarElemento("span", "Pensando e investigando as pistas... 0,0 s");
    mensagemPendente.append(criarIcone("search"), textoPensando);
    const cronometro = setInterval(() => {
      const decorrido = ((performance.now() - inicioEnvio) / 1000).toFixed(1).replace(".", ",");
      textoPensando.textContent = `Pensando e investigando as pistas... ${decorrido} s`;
    }, 100);
    $("messages").append(mensagemPendente);
    const scroll = $("case-scroll");
    scroll.scrollTop = scroll.scrollHeight;
    try {
      await api("/api/chat", { conversation: caseId, text });
    } finally {
      clearInterval(cronometro);
    }
    if (casoAtual === caseId) {
      await abrirConversa(caseId);
      if (casoAtual === caseId) $("status").textContent = "♧  Suas pistas ficam salvas neste caso";
    }
  } catch (e) {
    if (mensagemPendente) mensagemPendente.remove();
    if (user) user.remove();
    if (!$("messages").childElementCount) {
      $("messages").hidden = true;
      $("welcome").hidden = false;
    }
    if (!$("input").value) $("input").value = text;
    $("status").textContent = e.message;
  } finally {
    botaoEnviar.disabled = false;
  }
};
if (localStorage.getItem("theme") === "dark")
  document.body.classList.add("dark");
$("theme").onclick = () => {
  document.body.classList.toggle("dark");
  localStorage.setItem(
    "theme",
    document.body.classList.contains("dark") ? "dark" : "light",
  );
};
$("productSearch").oninput = renderizarCatalogo;
$("productFilter").onchange = (e) => {
  categoriaSelecionada = e.target.value;
  renderizarCatalogo();
};
$("cartToggle").onclick = () => document.body.classList.toggle("cart-open");
$("closeCart").onclick = () => document.body.classList.remove("cart-open");
iniciarInterface().catch((e) => {
  $("status").textContent = e.message;
});


// Gerenciamento em massa de conversas (selecionar e excluir)
if ($("toggleBulkCases")) {
  $("toggleBulkCases").onclick = async () => {
    modoSelecaoCasos = !modoSelecaoCasos;
    casosSelecionados.clear();
    $("bulkCasesBar").hidden = !modoSelecaoCasos;
    $("toggleBulkCases").textContent = modoSelecaoCasos ? "Concluir" : "Gerenciar";
    await listarConversas();
  };
}
if ($("deleteSelectedCases")) {
  $("deleteSelectedCases").onclick = async () => {
    const ids = Array.from(casosSelecionados);
    if (!ids.length) return;
    if (!window.confirm(`Apagar ${ids.length} conversa(s) selecionada(s)?`)) return;
    await api("/api/cases/bulk_delete", { ids });
    if (ids.includes(casoAtual)) limparTelaAtual();
    casosSelecionados.clear();
    await listarConversas();
  };
}
if ($("deleteAllCases")) {
  $("deleteAllCases").onclick = async () => {
    if (!window.confirm("Apagar TODAS as conversas salvas neste computador?")) return;
    await api("/api/cases/bulk_delete", { all: true });
    limparTelaAtual();
    casosSelecionados.clear();
    modoSelecaoCasos = false;
    $("bulkCasesBar").hidden = true;
    $("toggleBulkCases").textContent = "Gerenciar";
    await listarConversas();
  };
}


function renderizarTextoFormatado(texto) {
  const p = criarElemento("p", null, "message-text");
  const linhas = String(texto || "").split("\n");
  linhas.forEach((linha, idx) => {
    const limpa = linha.replace(/^\s*\*\s+/, "• ");
    const partes = limpa.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)\]>]+)/g);
    partes.forEach((parte) => {
      if (!parte) return;
      if (parte.startsWith("**") && parte.endsWith("**") && parte.length > 4) {
        p.append(criarElemento("strong", parte.slice(2, -2)));
      } else if (/^https?:\/\//.test(parte)) {
        const a = criarElemento("a", parte, "offer-link");
        a.href = parte;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        p.append(a);
      } else {
        p.append(document.createTextNode(parte));
      }
    });
    if (idx < linhas.length - 1) p.append(document.createElement("br"));
  });
  return p;
}
