"""Prepara textos de aulas de arquitetura de computadores sob CC BY 4.0."""
import hashlib
import json
import zipfile
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://github.com/KsaweryM/Computer-Hardware-Course'


def principal():
    """Extrai somente texto dos quatro primeiros PDFs, mantendo fonte e licença."""
    archive = ROOT / 'artefatos/hardware_course_ccby.zip'
    archive_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    folder = ROOT / 'dados/corpus_wikipedia_extra'
    folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for number in range(1, 5):
            prefix = f'Computer-Hardware-Course-main/builded_presentation/Lecture_{number}_'
            candidates = [x for x in z.namelist() if x.startswith(prefix) and x.endswith('.pdf')]
            if len(candidates) != 1:
                raise SystemExit(f'PDF não encontrado para aula {number}.')
            name = candidates[0]
            output = folder / f'hardware_course_lecture_{number:02}.json'
            if output.exists():
                print('Preservado:', output.name)
                continue
            raw = z.read(name)
            reader = PdfReader(BytesIO(raw))
            text = '\n\n'.join(page.extract_text() or '' for page in reader.pages)
            if len(text) < 1000:
                raise SystemExit(f'Extração insuficiente: {name}')
            digest = hashlib.sha256(raw).hexdigest()
            item = {'title':f'Computer Hardware Course — Lecture {number}', 'page_id':f'ksawery_hardware_lecture_{number}', 'revision_id':digest, 'source_url':SOURCE, 'authors':'Ksawery Możdżyński', 'license':'CC BY 4.0', 'license_url':'https://creativecommons.org/licenses/by/4.0/', 'accessed_at':'2026-12-05', 'pdf_path_in_archive':name, 'pdf_sha256':digest, 'archive_sha256':archive_hash, 'page_count':len(reader.pages), 'note':'Texto extraído dos slides; imagens não foram copiadas. Material em inglês.', 'text':text}
            output.write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding='utf-8')
            print(item['title'], 'páginas', len(reader.pages), 'caracteres', len(text))


if __name__ == '__main__':
    principal()
