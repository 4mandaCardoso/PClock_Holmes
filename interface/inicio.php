<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1" />
    <title>PClock Holmes — Seu detetive de hardware</title>
    <link rel="icon" type="image/png" href="/interface/logo.png" />
    <link rel="stylesheet" href="/interface/estilo.css" />
  </head>
  <body>
    <!-- Cabeçalho persistente: identidade, tema e acesso ao carrinho do caso. -->
    <header class="header">
      <div class="brand">
        <span class="logo"></span>
        <div>
          <strong>PClock Holmes</strong
          ><small>Elementar, meu caro Wattson</small>
        </div>
      </div>
      <div class="header-actions">
        <span class="ready">Pronto para investigar</span
        ><button id="theme" class="ghost"></button
        ><button id="cartToggle" class="ghost cart-toggle">
          Carrinho <span id="cartCount">0</span></button
        ><span class="profile">◉ &nbsp; Perfil teste</span>
      </div>
    </header>
    <div class="layout">
      <!-- A lista de casos é preenchida pelo JavaScript a partir do SQLite. -->
      <aside class="sidebar">
        <button id="new" class="primary"></button>
        <div class="cases-head-row">
          <p class="label">◷ &nbsp; Arquivo de casos</p>
          <button id="toggleBulkCases" type="button" class="bulk-toggle">Gerenciar</button>
        </div>
        <div id="bulkCasesBar" class="bulk-cases-bar" hidden>
          <button id="deleteSelectedCases" type="button" class="bulk-btn danger">Excluir selecionados</button>
          <button id="deleteAllCases" type="button" class="bulk-btn">Limpar tudo</button>
        </div>
        <nav id="cases"></nav>
        <div class="note">
          <div class="note-icon">⌕</div>
          <p>
            “Não há mistério que<br />
            uma boa pista não resolva.”
          </p>
          <small>— PClock Holmes</small>
          <div class="account">
            <span class="account-icon">♙</span>
            <div>
              <strong>Meu escritório</strong><small>Perfil teste</small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <!-- O conteúdo central alterna entre apresentação e mensagens. -->
        <div class="top">
          <span>▱ &nbsp;<span id="title">Escritório de investigação</span></span
          ><span class="top-code">HARDWARE · LÓGICA · DEDUÇÃO</span>
        </div>
        <!-- A mesma área rola na apresentação e durante a conversa. -->
        <div id="case-scroll" tabindex="0" role="region" aria-label="Conteúdo do caso">
          <section id="welcome">
            <div class="mascot"></div>
            <div class="eyebrow">Seu detetive de hardware</div>
            <h1>Qual é o mistério de hoje?</h1>
            <p>
              Um PC que não liga, uma peça suspeita ou o setup perfeito.<br />Conte-me
              o caso. Vamos juntar as pistas.
            </p>
            <div class="suggestions">
              <button data-prompt="Meu PC não liga">
                <small>Vamos seguir as primeiras pistas.</small></button
              ><button data-prompt="Qual placa de vídeo comprar?">
                <small>A peça certa para o seu objetivo.</small></button
              ><button data-prompt="Monte meu setup">
                <small>Cada componente no seu devido lugar.</small></button
              ><button data-prompt="Diagnosticar superaquecimento">
                <small>Um caso quente pede investigação.</small>
              </button>
            </div>
            <div class="signoff">
              ⌕ &nbsp; Toda grande solução começa com uma boa pergunta.
            </div>
          </section>
          <section id="messages" hidden></section>
        </div>
        <!-- O formulário envia uma mensagem para o agente local. -->
        <form id="form">
          <textarea
            id="input"
            placeholder="Descreva seu caso, meu caro investigador..."
          ></textarea>
          <input id="image-input" type="file" accept="image/png,image/jpeg,image/bmp" hidden />
          <p id="attachment-note" hidden>
            <span id="attachment-name"></span>
            <button type="button" id="remove-attachment" aria-label="Remover imagem">×</button>
          </p>
          <div>
            <button type="button" id="attach-image" aria-label="Anexar imagem" title="Anexar imagem ou colar um print"></button>
            <span id="status" role="status" aria-live="polite">♧ &nbsp; Suas pistas ficam salvas neste caso</span>
            <button type="submit" id="send-message" aria-label="Enviar mensagem"></button>
          </div>
        </form>
        <footer>♧ &nbsp; Caso resolvido com lógica e hardware.</footer>
      </main>
      <!-- Carrinho e busca são independentes para cada conversa. -->
      <aside class="cart">
        <div class="cart-head">
          <div>
            <div class="cart-kicker">PEÇAS DA INVESTIGAÇÃO</div>
            <h2>Carrinho do caso</h2>
          </div>
          <button
            id="closeCart"
            class="close-cart"
            aria-label="Fechar carrinho"
          >
            ×
          </button>
        </div>
        <p class="cart-intro">
          As peças aqui ajudam a orientar as próximas decisões.
        </p>
        <div id="cart-projects-bar" class="cart-projects-bar"></div>
        <div id="cart-mode-picker" class="cart-mode-picker"></div>
        <div id="cart-alerts" class="cart-alerts"></div>
        <div id="cart-power" class="cart-power"></div>
        <div id="cart-compare" class="cart-compare"></div>
        <div id="cart"></div>
        <div class="catalog-head">
          <h3>Buscar peças</h3>
          <p>Encontre um componente no catálogo.</p>
        </div>
        <label class="search-box"
          ><span>⌕</span
          ><input
            id="productSearch"
            type="search"
            placeholder="Buscar peça ou modelo"
            aria-label="Buscar peça ou modelo" /></label
        ><label class="filter-label" for="productFilter">Categoria</label
        ><select id="productFilter">
          <option value="all">Todas as categorias</option>
          <option value="cpu">Processadores</option>
          <option value="gpu">Placas de vídeo</option>
          <option value="motherboard">Placas-mãe</option>
          <option value="ram">Memórias RAM</option>
          <option value="case">Gabinetes</option>
          <option value="psu">Fontes</option>
          <option value="ssd">SSDs</option>
          <option value="laptop">Notebooks</option>
          <option value="microcontroller">Microcontroladores</option>
          <option value="phone">Celulares</option>
          <option value="console">Consoles</option>
        </select>
        <div id="catalog"></div>
        <div class="cart-footnote">
          Preços e disponibilidade dependem de fontes verificadas.
        </div>
      </aside>
    </div>
    <script src="/interface/aplicativo.js"></script>
  </body>
</html>
