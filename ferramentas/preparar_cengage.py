"""Extrai texto do capítulo de hardware do livro Cengage CC BY 4.0."""
import hashlib
import json
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://oercommons.s3.amazonaws.com/media/editor/179572/OpenNowCengage_IntroComputingNarrative.pdf'


def principal():
    """Salva as páginas PDF 37–65 como um documento, sem imagens."""
    path = ROOT / 'artefatos/cengage_open_computing.pdf'
    output = ROOT / 'dados/corpus_wikipedia_extra/cengage_hardware_ccby.json'
    if output.exists():
        raise SystemExit('Documento já existe; não será sobrescrito.')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    reader = PdfReader(path)
    pages = [{'pdf_page': i + 1, 'text': reader.pages[i].extract_text() or ''} for i in range(36, 65)]
    if len(pages) != 29 or any(len(page['text']) < 100 for page in pages):
        raise SystemExit('Extração incompleta: verifique o PDF antes de usá-lo.')
    document = {'title':'OpenNow Introduction to Computing — Module 3: Hardware','page_id':'cengage_hardware_ccby','revision_id':digest,'source_url':SOURCE,'license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/','authors':'Cengage Learning; outros créditos identificados no documento original','accessed_at':'2026-12-05','page_range_pdf':'37-65','pdf_sha256':digest,'note':'Extração de texto das páginas indicadas; figuras não foram extraídas. Material em inglês, pode conter informação desatualizada.','text':'\n\n'.join(page['text'] for page in pages)}
    output.write_text(json.dumps(document,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'title':document['title'],'pages':len(pages),'characters':len(document['text']),'sha256':digest,'output':str(output)},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    principal()
