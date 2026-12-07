"""Amplia corpus técnico com revisões e atribuição, sem tocar nos artigos reservados."""
import hashlib
import json
from pathlib import Path

from coletar_wikipedia import collect

ROOT = Path(__file__).resolve().parents[1]
TITLES = ['Hardware','Computador','Microprocessador','Placa de vídeo','Memória de computador','Memória flash','Disco rígido','Disco de estado sólido','Barramento PCI Express','USB','Serial ATA','M.2','BIOS','UEFI','Chipset','Memória DDR4','Memória DDR5','Monitor de computador','Sistema de arrefecimento','Arrefecimento a água','Fonte de alimentação de computador','Sistema operacional','Linux','Microsoft Windows','Multithreading','Arquitetura de computadores','Armazenamento de dados','Rede de computadores','Gigabyte','Byte']


def principal():
    destination = ROOT / 'dados' / 'corpus_wikipedia_extra'
    destination.mkdir(exist_ok=True)
    for title in TITLES:
        name = hashlib.sha256(title.encode('utf-8')).hexdigest()[:16] + '.json'
        path = destination / name
        if path.exists():
            print('Preservado:', title, flush=True)
            continue
        try:
            article = collect(title)
        except Exception as error:
            print('Falha:', title, str(error), flush=True)
            continue
        path.write_text(json.dumps(article, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Coletado:', article['title'], 'revisão', article['revision_id'], 'caracteres', len(article['text']), flush=True)


if __name__ == '__main__':
    principal()
