"""Consulta dados de ofertas publicados por lojas brasileiras conhecidas."""
import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote, urlencode, urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from .metricas import medir


STORES = (
    ('ibyte', 'www.ibyte.com.br', 'lojaibyte.vteximg.com.br'),
    ('Bemol', 'www.bemol.com.br', 'bemol.vteximg.com.br'),
    ('Americanas', 'www.americanas.com.br', 'americanas.vteximg.com.br'),
)
KABUM = ('KaBuM!', 'www.kabum.com.br', 'images.kabum.com.br')
KABUM_ROUTES = {
    'ram': 'memoria-ram', 'cpu': 'processador', 'gpu': 'placa-de-video',
    'ssd': 'ssd', 'motherboard': 'placa-mae', 'psu': 'fonte',
    'case': 'gabinete', 'laptop': 'notebook', 'phone': 'smartphone', 'console': 'console',
    'microcontroller': 'arduino', 'monitor': 'monitor', 'keyboard': 'teclado',
    'mouse': 'mouse', 'headset': 'headset', 'cooler': 'cooler', 'hdd': 'hd',
    'webcam': 'webcam', 'router': 'roteador', 'tablet': 'tablet',
    'chair': 'cadeira-gamer', 'microphone': 'microfone', 'ups': 'nobreak',
}
POPULAR_STORES = {
    'Mercado Livre': 'https://lista.mercadolivre.com.br/{slug}',
    'Magazine Luiza': 'https://www.magazineluiza.com.br/busca/{slug}/',
    'Amazon': 'https://www.amazon.com.br/s?k={query}',
    'KaBuM!': 'https://www.kabum.com.br/busca/{slug}',
    'Pichau': 'https://www.pichau.com.br/search?q={query}',
    'AliExpress': 'https://pt.aliexpress.com/wholesale?SearchText={query}',
}
STORE_NAMES = {
    'mercado livre': 'Mercado Livre', 'magazine luiza': 'Magazine Luiza', 'magalu': 'Magazine Luiza',
    'amazon': 'Amazon', 'kabum': 'KaBuM!', 'pichau': 'Pichau', 'americanas': 'Americanas',
    'ibyte': 'ibyte', 'bemol': 'Bemol', 'aliexpress': 'AliExpress', 'ali express': 'AliExpress',
}
# As pesquisas são limitadas a categorias de hardware, não a mensagens inteiras do chat.
QUERIES = {
    'ram': ('memoria ram', r'\bmemoria(?:s)?\b'),
    'gpu': ('placa de video', r'\bplacas? de video\b'),
    'cpu': ('processador cpu', r'\b(?:ryzen|athlon|threadripper|epyc|xeon|pentium|celeron|core i[3579]|core ultra|intel processor|(?:processador|cpu) (?:amd|intel))\b'),
    'ssd': ('ssd', r'\bssd\b'),
    'motherboard': ('placa mae', r'\bplacas? mae\b'),
    'psu': ('fonte pc', r'\bfontes?\b'),
    'case': ('gabinete gamer', r'\bgabinetes?\b'),
    'laptop': ('notebook', r'\bnotebooks?\b'),
    'phone': ('smartphone', r'\b(?:smartphones?|celulares?)\b'),
    'console': ('console videogame', r'\b(?:consoles?|videogames?)\b'),
    'microcontroller': ('arduino', r'\b(?:arduino|esp ?32|raspberry|microcontrolador\w*|placa de desenvolvimento)\b'),
    'monitor': ('monitor', r'\bmonitor\w*\b'),
    'keyboard': ('teclado', r'\bteclados?\b'),
    'mouse': ('mouse', r'\bmouses?\b'),
    'headset': ('headset', r'\b(?:headsets?|fones? de ouvido|fones?)\b'),
    'cooler': ('cooler', r'\b(?:coolers?|water ?cooler|air ?cooler|ventoinhas?)\b'),
    'hdd': ('hd interno', r'\b(?:hd|hds|hdd|disco rigido)\b'),
    'webcam': ('webcam', r'\bwebcams?\b'),
    'router': ('roteador wifi', r'\broteadores?\b'),
    'tablet': ('tablet', r'\btablets?\b'),
    'chair': ('cadeira gamer', r'\bcadeiras?\b'),
    'microphone': ('microfone', r'\bmicrofones?\b'),
    'ups': ('nobreak', r'\bnobreaks?\b'),
}

FORA_DO_VAREJO_TECNICO = re.compile(
    r'\b(?:alimentos?|eletrodomestic\w*|eletroportat\w*|cozinha|liquidificad\w*|multiprocessad\w*|'
    r'triturad\w*|picad\w*|moedor\w*|batedeir\w*|espremed\w*|air fryer|micro ondas|'
    r'processador manual|processador domestico|processador eletrico|jarra|copo processador|fogao|geladeira)\b'
)

EVIDENCIA_HARDWARE = {
    'cpu': QUERIES['cpu'][1],
    'ram': r'\b(?:ram|ddr[345]|sodimm|dimm|lpddr[345])\b',
    'gpu': r'\b(?:gpu|placa de video|geforce|radeon|rtx ?\d{4}|gtx ?\d{3,4}|rx ?\d{4}|arc [ab]\d{3})\b',
    'psu': r'\b(?:atx|sfx|80 plus|fonte (?:de alimentacao )?(?:para )?(?:pc|computador|gamer))\b',
    'case': r'\b(?:gabinete (?:gamer|atx|para pc|para computador)|micro atx|mid tower|mini tower|full tower)\b',
}


def titulo_confere(titulo_normalizado, kind, termo=None, categorias=''):
    """Com um modelo citado, todas as palavras dele precisam aparecer no título do anúncio."""
    if not titulo_em_escopo(titulo_normalizado, kind, categorias):
        return False
    if termo:
        palavras = set(titulo_normalizado.split())
        return all(parte in palavras for parte in normalizar_nome_de_busca(termo).split())
    return bool(kind in EVIDENCIA_HARDWARE or re.search(QUERIES[kind][1], titulo_normalizado))


def titulo_em_escopo(titulo_normalizado, kind, categorias=''):
    if kind not in QUERIES or FORA_DO_VAREJO_TECNICO.search(f'{titulo_normalizado} {categorias}'):
        return False
    if kind == 'gpu':
        if re.search(r'\b(?:notebooks?|computador\w*|pc gamer|desktop)\b', titulo_normalizado):
            return False
        if re.match(r'^(?:suportes?|adaptador\w*|cabos?|riser|dissipador\w*|'
                    r'backplate|cooler|ventoinhas?|water ?block|extensor\w*)\b', titulo_normalizado):
            return False
    if kind == 'cpu' and re.match(r'^(?:(?:(?:air|water) )?cooler|dissipador|pasta termica|ventoinha|'
                                  r'kit (?:upgrade|cooler|placa mae)|pc gamer|computador|notebook|adaptador|suporte)\b',
                                  titulo_normalizado):
        return False
    evidencia = EVIDENCIA_HARDWARE.get(kind)
    if kind in ('psu', 'case') and re.search(r'\b(?:informatica|hardware|computadores)\b', categorias):
        return bool(re.search(QUERIES[kind][1], titulo_normalizado))
    return not evidencia or bool(re.search(evidencia, titulo_normalizado))


def oferta_em_escopo(oferta):
    return titulo_em_escopo(normalizar_nome_de_busca(oferta.get('model', '')), oferta.get('kind'),
                            oferta.get('retail_categories', ''))


def normalizar_nome_de_busca(text):
    """Simplifica acentos e separadores para conferir categorias e títulos."""
    letters = ''.join(char for char in unicodedata.normalize('NFD', str(text).casefold())
                      if not unicodedata.combining(char))
    return ' '.join(re.sub(r'[^\w]+', ' ', letters).split())


def validar_url(value, host):
    """Só aceita HTTPS direto do host da loja ou de seu CDN conhecido."""
    try:
        url = urlsplit(value or '')
        if url.scheme == 'https' and url.netloc.lower() == host and url.path.startswith('/'):
            return value
    except (ValueError, TypeError):
        return None
    return None


def _codigo(valor):
    return re.sub(r"[^a-z0-9]", "", str(valor or "").casefold())


def mesma_variante(peca, oferta):
    """Casa GTIN ou MPN; nomes só contam quando identificam toda a variante."""
    if peca.get("kind") != oferta.get("kind"):
        return False
    coincide = False
    for campo in ("ean", "mpn"):
        a, b = _codigo(peca.get(campo)), _codigo(oferta.get(campo))
        if campo == "ean":
            a, b = a.lstrip("0"), b.lstrip("0")
        if a and b and a != b:
            return False
        if a and a == b:
            coincide = True
    if coincide:
        return True
    if peca.get("merchant"):
        return peca.get("id") == oferta.get("id")
    variante = peca.get("mpn") or peca.get("variant", "")
    modelo = normalizar_nome_de_busca(peca.get("model", ""))
    titulo = normalizar_nome_de_busca(oferta.get("model", ""))
    marca = normalizar_nome_de_busca(peca.get("manufacturer", ""))
    if not variante or "reference" in variante or "não confirmad" in variante:
        return False
    if _codigo(variante) and _codigo(variante) == _codigo(oferta.get("mpn")):
        return True
    codigo_de_peca = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9/-]{4,44}", variante) and re.search(r"[0-9]", variante)
    if codigo_de_peca and not oferta.get("mpn") and re.search(
        r"(?<![a-z0-9/-])" + re.escape(variante.casefold()) + r"(?![a-z0-9/-])",
        str(oferta.get("model") or "").casefold(),
    ):
        return True
    return bool(marca and modelo and normalizar_nome_de_busca(variante) == modelo and modelo == titulo
                and marca == normalizar_nome_de_busca(oferta.get("manufacturer", "")))


def preco_valido_ate(expira, agora=None):
    if not expira:
        return True
    agora = agora or datetime.now(timezone.utc)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(expira)):
        return agora.astimezone(timezone(timedelta(hours=-3))).date() <= date.fromisoformat(expira)
    validade = datetime.fromisoformat(expira)
    return agora <= (validade if validade.tzinfo else validade.replace(tzinfo=timezone(timedelta(hours=-3))))


def foto_coerente_com_memoria(url, titulo, categoria):
    """Descarta fotos cujo caminho declara outra geração de RAM."""
    if categoria != 'ram':
        return True
    padrao = r'\bddr\s*([345])\b'
    geracoes_oferta = set(re.findall(padrao, normalizar_nome_de_busca(titulo)))
    geracoes_foto = set(re.findall(padrao, normalizar_nome_de_busca(urlsplit(url).path)))
    return not (geracoes_oferta and geracoes_foto and geracoes_oferta.isdisjoint(geracoes_foto))


def links_de_busca_das_lojas(kind, generation=None, preferred=(), termo=None):
    """Monta atalhos de busca sem atribuir preço ou disponibilidade."""
    query = (termo or QUERIES[kind][0]) + (' ' + generation if generation else '')
    safe_query = quote(query)
    slug = quote(query.replace(' ', '-'))
    return [{'merchant': name, 'url': template.format(query=safe_query, slug=slug)}
            for name, template in POPULAR_STORES.items() if not preferred or name in preferred]


class ProdutosEstruturados(HTMLParser):
    """Extrai apenas objetos Product no JSON-LD publicado pela loja."""

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.current is not None:
            try:
                block = json.loads(''.join(self.current))
            except ValueError:
                block = []
            self.blocks.extend(block if isinstance(block, list) else [block])
            self.current = None


def ler_produtos(url, host, timeout):
    """Lê marcação pública com limite de tamanho e valida a origem da resposta."""
    request = Request(url, headers={'Accept': 'text/html', 'User-Agent': 'PClock-Holmes/1.0'})
    with urlopen(request, timeout=timeout) as response:
        if not validar_url(response.geturl(), host):
            raise ValueError('A página redirecionou a consulta.')
        data = response.read(3_000_001)
    if len(data) > 3_000_000:
        raise ValueError('Página da loja excedeu o limite.')
    parser = ProdutosEstruturados()
    parser.feed(data.decode('utf-8', errors='replace'))
    return list(produtos_json_ld(parser.blocks))


def produtos_json_ld(obj):
    if isinstance(obj, list):
        for elemento in obj:
            yield from produtos_json_ld(elemento)
    elif isinstance(obj, dict):
        tipo = obj.get("@type", "")
        if tipo == "Product" or (isinstance(tipo, list) and "Product" in tipo):
            yield obj
        yield from produtos_json_ld(obj.get("@graph"))


def extrair_oferta_kabum(product, sku, kind, generation, termo=None):
    """Uma oferta precisa ter estoque explícito e preço em BRL na ficha."""
    name, host, cdn = KABUM
    if str(product.get('sku')) != sku:
        return None
    title = unescape(str(product.get('name') or '')).strip()
    content = normalizar_nome_de_busca(title)
    if not titulo_confere(content, kind, termo):
        return None
    if generation and not re.search(r'\b' + re.escape(generation.casefold()) + r'\b', content):
        return None
    photos = product.get('image') or []
    photos = photos if isinstance(photos, list) else [photos]
    image = next((url for value in photos if isinstance(value, str) and (url := validar_url(value, cdn))
                  and foto_coerente_com_memoria(url, title, kind)), None)
    offer = product.get('offers')
    if not isinstance(offer, dict) or offer.get('priceCurrency') != 'BRL':
        return None
    if offer.get('availability') not in {'https://schema.org/InStock', 'http://schema.org/InStock', 'InStock'}:
        return None
    url = validar_url(offer.get('url'), host)
    if not url or not urlsplit(url).path.startswith('/produto/' + sku + '/'):
        return None
    try:
        price = Decimal(str(offer.get('price')))
        expires = offer.get('priceValidUntil')
        if not preco_valido_ate(expires):
            return None
        if not price.is_finite() or not 0 < price <= 10_000_000:
            return None
    except (InvalidOperation, TypeError, ValueError):
        return None
    brand = product.get('brand')
    return {
        'id': f'retail-kabum-{sku}', 'kind': kind, 'model': title[:180],
        'variant': f'SKU da loja {sku}', 'manufacturer': str(brand.get('name') or '')[:70] if isinstance(brand, dict) else '',
        'merchant': name, 'seller': '', 'price_brl': str(price), 'source_url': url, 'image_url': image,
        'observed_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'verification': 'store_listing',
        'retail_sku': sku, 'ean': product.get('gtin13') or product.get('gtin14') or product.get('gtin'),
        'mpn': product.get('mpn'), 'availability': 'in_stock', 'price_valid_until': expires,
    }


def consultar_kabum(kind, generation, termo=None):
    """Confirma um recorte curto dos anúncios nas fichas públicas de produto."""
    _, host, _ = KABUM
    # Rotas sem query string, conforme as regras publicadas pela loja.
    rota = quote(normalizar_nome_de_busca(termo).replace(' ', '-')) if termo else KABUM_ROUTES[kind]
    listings = ler_produtos(f'https://{host}/busca/{rota}', host, 4)
    pages = {}
    for product in listings:
        sku = str(product.get('sku') or '')
        offer = product.get('offers')
        title = normalizar_nome_de_busca(product.get('name') or '')
        if not re.fullmatch(r'\d{1,18}', sku) or not isinstance(offer, dict):
            continue
        if generation and not re.search(r'\b' + re.escape(generation.casefold()) + r'\b', title):
            continue
        if not titulo_confere(title, kind, termo):
            continue
        url = validar_url(offer.get('url'), host)
        if url and urlsplit(url).path.startswith('/produto/' + sku + '/') and not urlsplit(url).query:
            pages[sku] = url
        if len(pages) >= 4:
            break

    def inspecionar_produto(sku, url):
        try:
            return next((row for product in ler_produtos(url, host, 4)
                         if (row := extrair_oferta_kabum(product, sku, kind, generation, termo))), None)
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    with ThreadPoolExecutor(max_workers=4) as workers:
        return [row for row in workers.map(lambda item: inspecionar_produto(*item), pages.items()) if row]


def interpretar_produtos(products, store, kind, generation=None, termo=None, sku_exato=None):
    """Aceita apenas itens com categoria, foto, estoque e preço coerentes."""
    name, host, cdn = store
    offers = []
    for product in products:
        title = str(product.get('productName') or '').strip()
        url = validar_url(product.get('link'), host)
        categories = normalizar_nome_de_busca(' '.join(product.get('categories') or []))
        pattern = QUERIES[kind][1]
        titulo = normalizar_nome_de_busca(title)
        if not url or not title or not titulo_em_escopo(titulo, kind, categories):
            continue
        if not sku_exato and not termo and kind not in EVIDENCIA_HARDWARE and not re.search(pattern, categories):
            continue
        if generation and not re.search(r'\b' + re.escape(generation.casefold()) + r'\b', normalizar_nome_de_busca(title)):
            continue
        for sku in product.get('items') or []:
            sku_id = str(sku.get('itemId') or '')
            if not re.fullmatch(r'[\w-]{1,40}', sku_id):
                continue
            if sku_exato and sku_id != sku_exato:
                continue
            image = next((value for row in sku.get('images') or []
                          if (value := validar_url(row.get('imageUrl'), cdn))
                          and foto_coerente_com_memoria(value, title, kind)), None)
            mpn = next((ref.get('Value') for ref in sku.get('referenceId') or []
                        if str(ref.get('Key', '')).casefold() in ('mpn', 'manufacturerpartnumber')), None)
            if not sku_exato and not titulo_confere(titulo, kind, termo, categories):
                if not termo or _codigo(termo) not in {_codigo(sku.get('ean')), _codigo(mpn)}:
                    continue
            for seller in sku.get('sellers') or []:
                quote = seller.get('commertialOffer') or {}
                if quote.get('IsAvailable') is not True:
                    continue
                try:
                    price = Decimal(str(quote.get('Price')))
                    expires = quote.get('PriceValidUntil')
                    if not preco_valido_ate(expires) or not price.is_finite() or not 0 < price <= 10_000_000:
                        continue
                except (InvalidOperation, ValueError, TypeError):
                    continue
                offers.append({
                    'id': f'retail-{name.lower()}-{sku_id}', 'kind': kind,
                    'model': title[:180], 'variant': f'SKU da loja {sku_id}',
                    'manufacturer': str(product.get('brand') or '')[:70],
                    'merchant': name, 'seller': str(seller.get('sellerName') or name)[:80],
                    'price_brl': str(price), 'source_url': url, 'image_url': image,
                    'observed_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    'verification': 'store_listing',
                    'retail_sku': sku_id, 'ean': sku.get('ean'), 'mpn': mpn,
                    'seller_id': str(seller.get('sellerId') or ''), 'availability': 'in_stock',
                    'price_valid_until': expires,
                    'retail_categories': categories,
                })
    return offers


def consultar_loja(store, kind, generation, termo=None, sku_exato=None):
    """Busca somente a primeira página e mantém a espera de cada loja limitada."""
    _, host, _ = store
    query = (termo or QUERIES[kind][0]) + (' ' + generation if generation else '')
    filtro = {'fq': 'skuId:' + sku_exato} if sku_exato else {'ft': query, '_from': 0, '_to': 19}
    params = urlencode(filtro, quote_via=quote)
    url = f'https://{host}/api/catalog_system/pub/products/search?{params}'
    request = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'PClock-Holmes/1.0'})
    with urlopen(request, timeout=5) as response:
        if not validar_url(response.geturl(), host):
            raise ValueError('A loja redirecionou a consulta.')
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError('Resposta da loja excedeu o limite.')
        payload = json.loads(data)
    if not isinstance(payload, list):
        raise ValueError('Formato de catálogo inesperado.')
    return interpretar_produtos(payload, store, kind, generation, termo, sku_exato)


def consultar_anuncio_salvo(peca):
    """Consulta o SKU da mesma loja, distinguindo indisponibilidade de falha de rede."""
    loja = next((row for row in (*STORES, KABUM) if row[0] == peca.get("merchant")), None)
    if loja is None or peca["kind"] not in QUERIES:
        return None
    nome, host, _ = loja
    prefixo = f"retail-{'kabum' if loja == KABUM else nome.lower()}-"
    sku = str(peca.get("retail_sku") or peca["id"].removeprefix(prefixo))
    if not re.fullmatch(r"[\w-]{1,40}", sku) or (not peca.get("retail_sku") and not peca["id"].startswith(prefixo)):
        return None
    if loja == KABUM:
        url = validar_url(peca.get("source_url"), host)
        if not url or not urlsplit(url).path.startswith(f"/produto/{sku}/"):
            return None
        try:
            produtos = [produto for produto in ler_produtos(url, host, 3) if str(produto.get("sku")) == sku]
            if not produtos:
                return None
            return [oferta for produto in produtos if (oferta := extrair_oferta_kabum(produto, sku, peca["kind"], None))]
        except HTTPError as exc:
            if exc.code in (404, 410):
                return []
            raise
    return consultar_loja(loja, peca["kind"], None, sku_exato=sku)


@medir("externo")
def buscar_ofertas(kind, generation=None, preferred=(), termo=None):
    """Ordena ofertas comparáveis por preço, sem misturar versões da memória."""
    if kind not in QUERIES:
        return [], []
    offers, checked = {}, []
    with ThreadPoolExecutor(max_workers=len(STORES) + 1) as workers:
        pending = [(store[0], workers.submit(consultar_loja, store, kind, generation, termo))
                   for store in STORES if not preferred or store[0] in preferred]
        if not preferred or KABUM[0] in preferred:
            pending.append((KABUM[0], workers.submit(consultar_kabum, kind, generation, termo)))
        for store, task in pending:
            try:
                rows = task.result()
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            checked.append(store)
            for offer in rows:
                previous = offers.get(offer['id'])
                if previous is None or Decimal(offer['price_brl']) < Decimal(previous['price_brl']):
                    offers[offer['id']] = offer
    return sorted(offers.values(), key=lambda row: Decimal(row['price_brl'])), checked


def selecionar_ofertas_do_carrinho(ofertas, limite=12, por_modelo=False):
    """Dá espaço a outros modelos antes de repetir a mesma variante em outra loja."""
    unicas, repetidas = [], []
    familias = {}
    for oferta in ofertas:
        titulo = normalizar_nome_de_busca(oferta['model'])
        if any(mesma_variante(anterior, oferta) or (
            not any(anterior.get(campo) or oferta.get(campo) for campo in ('ean', 'mpn'))
            and normalizar_nome_de_busca(anterior['model']) == titulo
        ) for anterior in unicas):
            repetidas.append(oferta)
            continue
        unicas.append(oferta)
        if not por_modelo and oferta.get('kind') == 'gpu':
            familia = re.search(r'\b(rtx|gtx|rx|arc)\s*(?:[ab])?\d{3,4}\b', titulo)
            if familia:
                familias.setdefault(familia[1], oferta)
        elif not por_modelo and oferta.get('kind') == 'cpu':
            fabricante = re.search(r'\b(amd|ryzen|intel|core)\b', titulo)
            if fabricante:
                familias.setdefault('amd' if fabricante[1] in ('amd', 'ryzen') else 'intel', oferta)
    primeiros = list(familias.values())
    return (primeiros + [o for o in unicas if o not in primeiros] + repetidas)[:limite]


def pontuacao_desempenho_oferta(oferta: dict) -> tuple[int, Decimal]:
    """Estima faixa de desempenho pelo nome do modelo e preço para diferenciar entrada vs topo."""
    titulo = normalizar_nome_de_busca(oferta.get('model', ''))
    preco = Decimal(str(oferta.get('price_brl') or '0'))
    pontos = 0
    faixas = (
        (r'\b(?:rtx 5090|rtx 4090|rx 7900 xtx)\b', 100),
        (r'\b(?:rtx 5080|rtx 4080|rx 7900 xt)\b', 92),
        (r'\b(?:rtx 5070|rtx 4070 ti|rx 7800 xt|rx 9070)\b', 84),
        (r'\b(?:rtx 4070|rx 7700 xt|rtx 3080)\b', 76),
        (r'\b(?:rtx 5060|rtx 4060 ti|rx 7600 xt|rtx 3070)\b', 68),
        (r'\b(?:rtx 4060|rx 7600|rtx 3060|rx 6650|rx 6600)\b', 60),
        (r'\b(?:rtx 3050|gtx 1660|rx 6500)\b', 45),
        (r'\b(?:ryzen 9|core i9|ultra 9)\b', 95),
        (r'\b(?:ryzen 7|core i7|ultra 7)\b', 82),
        (r'\b(?:ryzen 5|core i5|ultra 5)\b', 68),
        (r'\b(?:gt 210|gt 610|gt 710|gt 730|r5 220|r5 230)\b', 5),
    )
    for padrao, peso in faixas:
        if re.search(padrao, titulo):
            pontos = peso
            break
    vram = re.search(r'\b(\d{1,2})\s*gb\b', titulo)
    if vram and oferta.get('kind') == 'gpu':
        pontos += min(int(vram.group(1)), 24)
    return pontos, preco


def ordenar_ofertas_por_criterio(ofertas: list[dict], criterio: str = 'preco',
                                 marca: str | None = None) -> list[dict]:
    """Ordena e filtra ofertas segundo o critério pedido (desempenho, custo-benefício, marca ou preço)."""
    lista = list(ofertas)
    if marca:
        filtradas = [o for o in lista if marca.lower() in normalizar_nome_de_busca(o.get('model', ''))]
        if filtradas:
            lista = filtradas
    if criterio == 'desempenho':
        # Evita placas de vídeo obsoletas de entrada quando o usuário pede desempenho
        modernas = [o for o in lista if pontuacao_desempenho_oferta(o)[0] > 10]
        base = modernas or lista
        return sorted(base, key=pontuacao_desempenho_oferta, reverse=True)
    if criterio == 'custo_beneficio':
        modernas = [o for o in lista if pontuacao_desempenho_oferta(o)[0] >= 45]
        base = modernas or lista
        return sorted(
            base,
            key=lambda o: (Decimal(str(o.get('price_brl') or '999999')) / Decimal(max(pontuacao_desempenho_oferta(o)[0], 1))),
        )
    return sorted(lista, key=lambda row: Decimal(row['price_brl']))
