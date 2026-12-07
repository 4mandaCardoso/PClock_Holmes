"""Pesquisa na internet com fonte verificável (Wikipédia em português).

Não usa nenhum modelo de linguagem externo: apenas consulta a API pública da
Wikipédia e devolve o resumo com o link da página para o usuário conferir.
"""

import json
import re
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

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


def pesquisar_wikipedia(termo: str, timeout: float = 5.0):
    """Devolve {'titulo', 'resumo', 'url'} ou None quando não há resultado ou conexão."""
    termo = (termo or '').strip()
    if not termo or len(termo) > 120:
        return None
    palavras_busca = _palavras_relevantes(termo)
    if not palavras_busca:
        return None
    try:
        busca = _ler_json(
            f'https://{HOST}/w/api.php?' + urlencode({
                'action': 'query', 'list': 'search', 'srsearch': termo,
                'srlimit': 3, 'format': 'json', 'utf8': 1,
            }),
            timeout,
        )
        resultados = busca.get('query', {}).get('search', [])
        for item in resultados:
            titulo = str(item.get('title') or '').strip()
            if not titulo:
                continue
            resumo = _ler_json(
                f'https://{HOST}/api/rest_v1/page/summary/' + quote(titulo.replace(' ', '_'), safe=''),
                timeout,
            )
            if resumo.get('type') == 'disambiguation':
                continue
            extrato = str(resumo.get('extract') or '').strip()
            url = (resumo.get('content_urls') or {}).get('desktop', {}).get('page') or ''
            if not extrato or urlsplit(url).netloc.lower() != HOST:
                continue
            alvo = _palavras_relevantes(f'{titulo} {extrato[:240]}')
            if not (palavras_busca & alvo):
                continue
            return {'titulo': str(resumo.get('title') or titulo), 'resumo': _resumir(extrato), 'url': url}
    except (OSError, ValueError, TypeError, AttributeError):
        return None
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
