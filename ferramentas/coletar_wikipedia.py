"""Coleta textos técnicos da Wikipédia com versão e atribuição para estudo local."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API = 'https://pt.wikipedia.org/w/api.php'
TITLES = ['Unidade central de processamento', 'Memória de acesso aleatório', 'Placa-mãe', 'Unidade de processamento gráfico', 'Disco de estado sólido', 'Fonte de alimentação', 'Computador portátil', 'Gabinete de computador']


def coletar_artigo(title):
    """Obtém texto simples e último identificador de revisão de um artigo."""
    params = {'action':'query','format':'json','formatversion':'2','prop':'extracts|revisions|info','explaintext':'1','rvprop':'ids|timestamp','inprop':'url','redirects':'1','titles':title}
    request = Request(API + '?' + urlencode(params), headers={'User-Agent':'PClockHolmesEducational/1.0 (local research project)'})
    with urlopen(request, timeout=30) as response:
        page = json.load(response)['query']['pages'][0]
    if page.get('missing') or not page.get('extract') or not page.get('revisions'):
        raise ValueError('Artigo sem texto ou revisão: ' + title)
    revision = page['revisions'][0]
    return {'title':page['title'],'page_id':page['pageid'],'revision_id':revision['revid'],'revision_timestamp':revision['timestamp'],'source_url':page['fullurl'],'revision_url':'https://pt.wikipedia.org/?oldid='+str(revision['revid']),'authors_url':page['fullurl']+'?action=history','license':'CC BY-SA 4.0','license_url':'https://creativecommons.org/licenses/by-sa/4.0/','attribution':'Contribuidores da Wikipédia; histórico de autores no endereço informado.','accessed_at':datetime.now(timezone.utc).isoformat(),'text':page['extract']}


def principal():
    destination = ROOT / 'dados' / 'corpus_wikipedia'
    destination.mkdir(exist_ok=True)
    for index, title in enumerate(TITLES):
        path = destination / f'article_{index+1:02}.json'
        if path.exists():
            print('Preservado:', path.name)
            continue
        try:
            article = coletar_artigo(title)
        except Exception as error:
            print('Falha:', title, str(error))
            continue
        path.write_text(json.dumps(article,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Coletado:', article['title'], 'revisão', article['revision_id'], 'caracteres', len(article['text']))


if __name__ == '__main__':
    principal()
