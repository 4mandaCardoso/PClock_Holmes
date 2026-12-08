"""Lê texto de um anexo local sem guardar o arquivo no histórico."""
import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path


MAX_IMAGE_BYTES = 8 * 1024 * 1024
BRIDGE = Path(__file__).resolve().parents[1] / 'ferramentas' / 'ler_ocr_windows.ps1'


class ErroDeLeituraDeImagem(ValueError):
    """Falha de validação ou indisponibilidade do OCR."""


def ler_texto_da_imagem(stream):
    """Aceita PNG, JPEG e BMP por assinatura e delega a leitura ao Windows OCR."""
    payload = stream.read(MAX_IMAGE_BYTES + 1)
    if len(payload) > MAX_IMAGE_BYTES:
        raise ErroDeLeituraDeImagem('A imagem ultrapassa 8 MB. Envie um recorte menor.')
    signatures = ((b'\x89PNG\r\n\x1a\n', '.png'), (b'\xff\xd8\xff', '.jpg'), (b'BM', '.bmp'))
    extension = next((ext for prefix, ext in signatures if payload.startswith(prefix)), None)
    if not extension:
        raise ErroDeLeituraDeImagem('Envie uma imagem PNG, JPEG ou BMP válida.')
    if os.name != 'nt':
        with tempfile.TemporaryDirectory(prefix='pclock-ocr-') as directory:
            path = Path(directory) / ('upload' + extension)
            path.write_bytes(payload)
            try:
                res = subprocess.run(
                    ['tesseract', str(path), 'stdout', '-l', 'por+eng'],
                    capture_output=True, encoding='utf-8', errors='replace', timeout=20, check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise ErroDeLeituraDeImagem('O OCR local não está disponível neste ambiente Linux (instale tesseract-ocr).') from exc
        if res.returncode:
            raise ErroDeLeituraDeImagem('Não consegui ler a imagem via Tesseract. Tente um recorte nítido ou cole o código.')
        return (res.stdout or '')[:16000]

    with tempfile.TemporaryDirectory(prefix='pclock-ocr-') as directory:
        path = Path(directory) / ('upload' + extension)
        path.write_bytes(payload)
        try:
            # O comando contém só código do projeto. O nome do arquivo vai como dado no ambiente.
            script = base64.b64encode(BRIDGE.read_text(encoding='utf-8').encode('utf-16le')).decode('ascii')
            result = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', script],
                env={**os.environ, 'PCLOCK_OCR_INPUT': str(path)},
                capture_output=True, encoding='utf-8', errors='replace', timeout=20, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ErroDeLeituraDeImagem('O OCR local não ficou disponível. Você pode colar o código ou o modelo no chat.') from exc
    if result.returncode:
        if 'size limit' in result.stderr:
            raise ErroDeLeituraDeImagem('A imagem é grande demais para a leitura local. Recorte a área do código ou da etiqueta.')
        raise ErroDeLeituraDeImagem('Não consegui ler a imagem no Windows. Tente um recorte nítido ou cole o código ou modelo.')
    try:
        return str(json.loads(result.stdout)['text'] or '')[:16000]
    except (ValueError, KeyError) as exc:
        raise ErroDeLeituraDeImagem('O OCR local não conseguiu retornar o texto.') from exc
