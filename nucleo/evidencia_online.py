"""Recupera atributos e imagens vinculados à variante na página oficial."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from io import BytesIO
import json
import re
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .banco import consultar_conhecimento_web, salvar_conhecimento_web
from .metricas import medir
from .rede import consultar_em_paralelo
from .varejo import normalizar_nome_de_busca, produtos_json_ld


NUMERICOS = {
    "length_mm": (r"(?:card length|graphics card length|comprimento(?: da gpu)?)", "mm"),
    "vram_gb": (r"(?:video memory|memory size|standard memory config|memoria de video)", "gb"),
    "watts": (r"(?:rated power|total power|continuous power(?: w)?|potencia nominal)", r"w(?:atts?)?"),
    "sram_kb": (r"(?:internal sram|sram)", "kb"),
    "flash_kb": (r"(?:flash memory|memoria flash|flash)", "kb"),
    "flash_mb": (r"(?:flash memory|memoria flash|flash)", "mb"),
    "clock_mhz": (r"(?:clock speed|max frequency|clock|frequencia maxima)", "mhz"),
    "cores": (r"(?:total cores|cpu cores|numero de nucleos|nucleos)", ""),
    "threads": (r"(?:total threads|threads)", ""),
}
TEXTUAIS = {"socket": {"socket", "cpu socket", "soquete"}, "chip": {"chip", "processor", "processador", "microcontroller"}}


class PaginaOficial(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.linhas, self.blocos = [], []
        self.elemento = self.partes = None

    def handle_starttag(self, tag, attrs):
        if self.elemento is None and (tag in ("tr", "li", "p", "title") or
                (tag == "script" and dict(attrs).get("type") == "application/ld+json")):
            self.elemento, self.partes = tag, []

    def handle_data(self, data):
        if self.partes is not None:
            self.partes.append(data)

    def handle_endtag(self, tag):
        if self.elemento != tag:
            return
        if tag == "script":
            try:
                self.blocos.append(json.loads("".join(self.partes)))
            except ValueError:
                pass
        else:
            self.linhas.append(" ".join(" ".join(self.partes).split()))
        self.elemento = self.partes = None


class MesmoHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destino = urlsplit(newurl)
        if destino.scheme != "https" or destino.netloc != urlsplit(req.full_url).netloc:
            raise ValueError("A fonte redirecionou para outro domínio.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ler_fonte(url, timeout):
    if urlsplit(url).scheme != "https":
        return "", [], []
    req = Request(url, headers={"User-Agent": "PClockHolmes/1.0", "Accept": "text/html, application/pdf"})
    with build_opener(MesmoHost()).open(req, timeout=timeout) as resposta:
        dados = resposta.read(4_000_001)
        endereco = resposta.geturl()
    if len(dados) > 4_000_000:
        return "", [], []
    if dados.startswith(b"%PDF"):
        try:
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
        except ImportError:
            return endereco, [], []
        try:
            leitor = PdfReader(BytesIO(dados))
            linhas = [linha for pagina in leitor.pages[:12] for linha in (pagina.extract_text() or "").splitlines()]
        except (PdfReadError, ValueError, NotImplementedError):
            linhas = []
        return endereco, linhas, []
    pagina = PaginaOficial()
    pagina.feed(dados.decode("utf-8", errors="replace"))
    return endereco, pagina.linhas, list(produtos_json_ld(pagina.blocos))


def _contem(texto, termo):
    return bool(termo and f" {normalizar_nome_de_busca(termo)} " in f" {normalizar_nome_de_busca(texto)} ")


def _produto_exato(item, produto):
    codigos = {str(item[key]).upper() for key in ("ean", "mpn") if item.get(key)}
    publicados = {str(produto[key]).upper() for key in ("sku", "mpn", "gtin", "gtin13", "gtin14") if produto.get(key)}
    return bool(codigos & publicados or (
        _contem(produto.get("name", ""), item["model"]) and
        (_contem(produto.get("name", ""), item["variant"]) or item["variant"].upper() in publicados)
    ))


def _valor(campo, linha):
    if campo in NUMERICOS:
        rotulo, unidade = NUMERICOS[campo]
        unidade = rf"\s*{unidade}" if unidade else ""
        normalized = re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", linha.casefold()))
        quantidade = r"(\d+(?:[.,]\d+)?)"
        m = (re.fullmatch(rf"\s*{rotulo}\s*[:=]?\s*{quantidade}{unidade}\s*", normalized)
             or re.fullmatch(rf"\s*{quantidade}{unidade}\s+{rotulo}\s*", normalized))
        if m:
            val = float(m[1].replace(",", "."))
            return int(val) if val.is_integer() else val
    if campo in TEXTUAIS:
        chave, _, valor = linha.partition(":")
        if normalizar_nome_de_busca(chave) in TEXTUAIS[campo] and 0 < len(valor.strip()) <= 80:
            return valor.strip()
    return None


def _extrair(item, campos, url, timeout):
    url, linhas, produtos = _ler_fonte(url, timeout)
    exatos = [produto for produto in produtos if _produto_exato(item, produto)]
    propriedades, imagens = [], []
    for produto in exatos:
        props = produto.get("additionalProperty") or []
        for prop in props if isinstance(props, list) else [props]:
            if isinstance(prop, dict):
                unidade = prop.get("unitText") or ""
                propriedades.append(f"{prop.get('name', '')}: {prop.get('value', '')} {unidade}")
        image = produto.get("image") or []
        imagens.extend(image if isinstance(image, list) else [image])
    # Uma ficha de família pode conter dados de vários modelos na mesma tabela.
    # Use texto livre apenas quando o endereço identificar o SKU ou a variante.
    variante = item.get("mpn") or item["variant"]
    codigo_na_ficha = any(re.match(r"\s*(?:SKU|MPN|Model|Modelo)\s*:", linha, re.I) and _contem(linha, variante)
                         for linha in linhas)
    if codigo_na_ficha or (_contem(unquote(urlsplit(url).path), variante) and _contem(" ".join(linhas), item["model"])):
        propriedades.extend(linhas)
    valores = {campo: list({v for linha in propriedades if (v := _valor(campo, linha)) is not None})
               for campo in campos}
    foto = None
    for entrada in imagens:
        img = (entrada.get("contentUrl") or entrada.get("url")) if isinstance(entrada, dict) else entrada
        if isinstance(img, str):
            candidata = urljoin(url, img)
            host = urlsplit(candidata)
            if host.scheme == "https" and host.netloc and not host.username and not host.password:
                foto = candidata
                break
    return {"url": url, "valores": valores, "foto": foto}


@medir("externo")
def consultar_ficha(item, campos, timeout=2.5):
    """Retorna somente evidências de fontes oficiais cadastradas, com conflito explícito."""
    campos = tuple(sorted(set(campos)))
    urls = tuple(dict.fromkeys(url for url in (item.get("source_url"), *item.get("official_urls", ())) if url))
    chave = f"oficial:{item['id']}:{','.join(campos)}:{' '.join(urls)}"
    salvo = consultar_conhecimento_web(chave, validade_segundos=86400 if not campos else 7 * 86400)
    if salvo:
        return {**json.loads(salvo["resumo"]), "consultado_em": salvo["consultado_em"]}
    resultados = consultar_em_paralelo(
        {url: lambda url=url: _extrair(item, campos, url, min(timeout, 2)) for url in urls}, timeout
    )
    fatos, conflitos = {}, []
    for campo in campos:
        encontrados = {valor: resultados[url]["url"] for url in reversed(urls) if url in resultados
                       for valor in resultados[url]["valores"][campo]}
        if len(encontrados) > 1:
            conflitos.append({"campo": campo, "fontes": list(dict.fromkeys(encontrados.values()))})
        elif len(encontrados) == 1:
            valor, fonte = next(iter(encontrados.items()))
            fatos[campo] = {"valor": valor, "url": fonte}
    foto = next((resultados[url]["foto"] for url in urls if url in resultados and resultados[url]["foto"]), None)
    relatorio = {"fatos": fatos, "conflitos": conflitos, "foto": foto}
    if urls and (fatos or conflitos or foto or len(resultados) == len(urls)):
        serializado = json.dumps(relatorio, ensure_ascii=False)
        if len(serializado) <= 1200:
            salvar_conhecimento_web(chave, item["model"], serializado, urls[0])
    return {**relatorio, "consultado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
