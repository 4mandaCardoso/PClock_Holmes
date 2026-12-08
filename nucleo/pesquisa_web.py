"""Pesquisa na internet com fonte verificável (Wikipédia em português).

Não usa nenhum modelo de linguagem externo: apenas consulta a API pública da
Wikipédia e devolve o resumo com o link da página para o usuário conferir.
"""

import json
import re
from datetime import datetime, timezone
from time import monotonic
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from .rede import consultar_em_paralelo
from .metricas import medir

HOST = 'pt.wikipedia.org'
CABECALHOS = {
    'Accept': 'application/json',
    'User-Agent': 'PClockHolmes/1.0 (assistente local academico; UESC)',
}
LIMITE_BYTES = 1_000_000


def _ler_json(url: str, timeout: float):
    pedido = Request(url, headers=CABECALHOS)
    with urlopen(pedido, timeout=timeout) as resposta:
        if urlsplit(resposta.geturl()).netloc.lower() != HOST:
            raise ValueError('A pesquisa foi redirecionada para outro site.')
        dados = resposta.read(LIMITE_BYTES + 1)
    if len(dados) > LIMITE_BYTES:
        raise ValueError('Resposta da pesquisa excedeu o limite.')
    return json.loads(dados.decode('utf-8'))


def _resumir(texto: str, limite: int = 700) -> str:
    """Mantém frases inteiras até o limite de caracteres."""
    frases = re.split(r'(?<=[.!?])\s+', texto.strip())
    saida = ''
    for frase in frases:
        if len(saida) + len(frase) > limite and saida:
            break
        saida = (saida + ' ' + frase).strip()
    return saida


def _palavras_relevantes(texto: str) -> set[str]:
    ignoradas = {
        'o', 'a', 'os', 'as', 'um', 'uma', 'uns', 'umas', 'de', 'da', 'do', 'das', 'dos',
        'em', 'no', 'na', 'nos', 'nas', 'por', 'para', 'pra', 'com', 'sem', 'que', 'qual',
        'quais', 'como', 'quero', 'comprar', 'ver', 'fazer', 'sobre', 'isso', 'este', 'esta',
        'bom', 'boa', 'acha', 'acho', 'voce', 'você', 'melhor', 'pior', 'vale', 'pena',
        'desse', 'dessa', 'desses', 'dessas', 'aqui', 'agora', 'tudo', 'mais', 'menos',
        'muito', 'pouco', 'outro', 'outra', 'outros', 'outras', 'pode', 'posso', 'quero',
    }
    return {
        p for p in re.findall(r'[a-zA-ZÀ-ÿ0-9]{3,}', texto.casefold())
        if p not in ignoradas
    }


def _buscar_em_host(termo: str, host: str, palavras_busca: set[str], timeout: float):
    busca = _ler_json_host(
        f'https://{host}/w/api.php?' + urlencode({
            'action': 'query', 'list': 'search', 'srsearch': termo,
            'srlimit': 3, 'format': 'json', 'utf8': 1,
        }),
        host,
        timeout,
    )
    for item in busca.get('query', {}).get('search', []):
        titulo = str(item.get('title') or '').strip()
        if not titulo:
            continue
        resumo = _ler_json_host(
            f'https://{host}/api/rest_v1/page/summary/' + quote(titulo.replace(' ', '_'), safe=''),
            host,
            timeout,
        )
        if resumo.get('type') == 'disambiguation':
            continue
        extrato = str(resumo.get('extract') or '').strip()
        url = (resumo.get('content_urls') or {}).get('desktop', {}).get('page') or ''
        if not extrato or urlsplit(url).netloc.lower() != host:
            continue
        alvo = _palavras_relevantes(f'{titulo} {extrato[:240]}')
        if not (palavras_busca & alvo):
            continue
        return {'titulo': str(resumo.get('title') or titulo), 'resumo': _resumir(extrato), 'url': url, 'idioma': host.split('.')[0]}
    return None


def _ler_json_host(url: str, host: str, timeout: float):
    pedido = Request(url, headers=CABECALHOS)
    with urlopen(pedido, timeout=timeout) as resposta:
        if urlsplit(resposta.geturl()).netloc.lower() != host:
            raise ValueError('A pesquisa foi redirecionada para outro site.')
        dados = resposta.read(LIMITE_BYTES + 1)
    if len(dados) > LIMITE_BYTES:
        raise ValueError('Resposta da pesquisa excedeu o limite.')
    return json.loads(dados.decode('utf-8'))


RELEVANCIA_HARDWARE = re.compile(
    r'\b(?:hardware|computador\w*|inform[aá]tica|processador\w*|cpu|gpu|placa de v[ií]deo|placa[- ]m[aã]e|'
    r'mem[oó]ria|ram|ddr[345]|vram|sram|ssd|nvme|hdd|disco r[ií]gido|armazenamento|fonte de alimenta|'
    r'gabinete|cooler|dissipador|ventoinha|monitor\w*|teclado|mouse|headset|notebook|laptop|smartphone|'
    r'celular|console|microcontrolador\w*|arduino|raspberry|esp32|eletr[oô]nica|circuito|chip|chipset|'
    r'semicondutor|trans[ií]stor|pcie|usb|hdmi|displayport|bios|uefi|firmware|driver|overclock|tdp|'
    r'nvidia|geforce|rtx|amd|radeon|ryzen|intel|core|linux|windows|wi-fi|bluetooth|roteador|rede|'
    r'graphics|processor|motherboard|memory|storage|microcontroller|semiconductor)\b',
    re.IGNORECASE,
)


def eh_relevante_para_hardware(titulo: str, resumo: str) -> bool:
    """Confere se o conteúdo encontrado na web pertence ao propósito técnico do PClock Holmes."""
    return bool(RELEVANCIA_HARDWARE.search(f'{titulo} {resumo}'))


def _buscar_duckduckgo(termo: str, palavras_busca: set[str], timeout: float):
    """Consulta a API pública Instant Answer do DuckDuckGo (sem chave, com URL oficial)."""
    host = 'api.duckduckgo.com'
    url = f'https://{host}/?' + urlencode({
        'q': termo, 'format': 'json', 'no_html': 1, 'skip_disambig': 1,
    })
    dados = _ler_json_host(url, host, timeout)
    extrato = str(dados.get('AbstractText') or '').strip()
    fonte_url = str(dados.get('AbstractURL') or '').strip()
    titulo = str(dados.get('Heading') or termo).strip()
    if not extrato or not fonte_url.startswith('https://'):
        for topico in dados.get('RelatedTopics') or []:
            if isinstance(topico, dict) and topico.get('Text') and topico.get('FirstURL'):
                extrato = str(topico['Text']).strip()
                fonte_url = str(topico['FirstURL']).strip()
                break
    if not extrato or not fonte_url.startswith('https://'):
        return None
    if not (palavras_busca & _palavras_relevantes(f'{titulo} {extrato[:240]}')):
        return None
    return {
        'titulo': titulo,
        'resumo': _resumir(extrato),
        'url': fonte_url,
        'idioma': 'web',
        'fonte': 'DuckDuckGo',
    }


def _buscar_superuser(termo: str, palavras_busca: set[str], timeout: float):
    """Consulta perguntas técnicas respondidas na API pública do SuperUser (Stack Exchange)."""
    host = 'api.stackexchange.com'
    url = f'https://{host}/2.3/search/advanced?' + urlencode({
        'order': 'desc', 'sort': 'relevance', 'q': termo,
        'accepted': 'True', 'site': 'superuser', 'pagesize': 3,
    })
    pedido = Request(url, headers={**CABECALHOS, 'Accept-Encoding': 'identity'})
    with urlopen(pedido, timeout=timeout) as resposta:
        if urlsplit(resposta.geturl()).netloc.lower() != host:
            return None
        bruto = resposta.read(LIMITE_BYTES + 1)
    if len(bruto) > LIMITE_BYTES:
        return None
    dados = json.loads(bruto.decode('utf-8'))
    for item in dados.get('items') or []:
        titulo = str(item.get('title') or '').strip()
        link = str(item.get('link') or '').strip()
        tags = ', '.join(item.get('tags') or [])
        if not titulo or not link.startswith('https://superuser.com/'):
            continue
        if not (palavras_busca & _palavras_relevantes(f'{titulo} {tags}')):
            continue
        resumo = (
            f'Discussão técnica respondida na comunidade SuperUser (tags: {tags}). '
            f'Tópico: {titulo}. Abra o link abaixo para conferir a solução completa votada pela comunidade.'
        )
        return {
            'titulo': titulo,
            'resumo': _resumir(resumo),
            'url': link,
            'idioma': 'en',
            'fonte': 'SuperUser',
        }
    return None


@medir("externo")
def pesquisar_wikipedia(termo: str, timeout: float = 5.0):
    return consultar_em_paralelo(
        {"resultado": lambda: _pesquisar_fontes(termo, timeout)}, timeout
    ).get("resultado")


def _pesquisar_fontes(termo: str, timeout: float):
    """Consulta banco local (web_knowledge) e, se necessário, busca em Wikipédia PT/EN, DuckDuckGo e SuperUser."""
    from .banco import consultar_conhecimento_web, salvar_conhecimento_web

    termo = (termo or '').strip()
    if not termo or len(termo) > 120:
        return None
    chave_norm = ' '.join(termo.casefold().split())
    salvo = consultar_conhecimento_web(chave_norm)
    if salvo:
        return salvo
    palavras_busca = _palavras_relevantes(termo)
    if not palavras_busca:
        return None
    limite = monotonic() + timeout
    buscadores = (
        lambda prazo: _buscar_em_host(termo, HOST, palavras_busca, prazo),
        lambda prazo: _buscar_em_host(termo, 'en.wikipedia.org', palavras_busca, prazo),
        lambda prazo: _buscar_duckduckgo(termo, palavras_busca, prazo),
        lambda prazo: _buscar_superuser(termo, palavras_busca, prazo),
    )
    for buscar in buscadores:
        restante = limite - monotonic()
        if restante <= 0:
            break
        try:
            achado = buscar(min(1.25, restante))
            if achado:
                achado["consultado_em"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                if eh_relevante_para_hardware(achado['titulo'], achado['resumo']):
                    salvar_conhecimento_web(
                        chave_norm, achado['titulo'], achado['resumo'], achado['url'], achado.get('idioma', 'pt')
                    )
                    achado['salvo_no_banco'] = True
                else:
                    achado['salvo_no_banco'] = False
                return achado
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return None


PREFIXOS_DE_PESQUISA = re.compile(
    r'^(?:(?:por favor|ei|holmes)[, ]+)*'
    r'(?:(?:pesquis[ae]|pesquisar|procur[ae]|busc[ae]|d[aá] uma pesquisada|veja|v[eê])'
    r'(?: (?:pra mim|para mim))?(?: (?:na|no) (?:internet|web|google|wikip[eé]dia))?(?: (?:pra mim|para mim))?'
    r'(?: (?:sobre|por))?[ ,:]*)?'
    r'(?:(?:voc[eê] )?sabe )?(?:me (?:diz|fala|explica) )?'
    r'(?:o que (?:[eé]|s[aã]o|significa|quer dizer|seria)|quem (?:[eé]|foi|s[aã]o|eram)|'
    r'o que voc[eê] sabe sobre|sobre)?\s*',
    re.IGNORECASE,
)


def extrair_termo_de_pesquisa(texto: str) -> str:
    """Remove o pedido ("pesquisa na internet o que é") e artigos, mantendo o assunto."""
    especifico = re.search(
        r'\b(?:qual (?:[eé] )?a capital d[aeo]s?|onde fica(?:m)?(?: [oa]s?)?|quando (?:foi|aconteceu)(?: [oa]s?)?)\s+(.+)',
        texto.strip(), re.IGNORECASE,
    )
    if especifico:
        return especifico.group(1).strip(' ?!.,;:"\'')
    termo = PREFIXOS_DE_PESQUISA.sub('', texto.strip())
    termo = re.sub(r'\b(?:na|no) (?:internet|web|google|wikip[eé]dia)\b', '', termo, flags=re.IGNORECASE)
    termo = re.sub(r'^(?:um|uma|o|a|os|as)\s+', '', termo.strip(), flags=re.IGNORECASE)
    return termo.strip(' ?!.,;:"\'')
