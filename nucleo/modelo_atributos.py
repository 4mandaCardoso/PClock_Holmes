"""Transformer pequeno que identifica o atributo de hardware pedido."""

import hashlib
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import torch
from torch import nn


FIELDS = {
    'length': ('length_mm',),
    'vram': ('vram_gb',),
    'socket': ('socket',),
    'capacity': ('capacity_gb',),
    'power': ('watts',),
    'chip': ('chip',),
    'clock': ('clock_mhz',),
    'sram': ('sram_kb',),
    'ram': ('ram_gb',),
    'flash': ('flash_kb', 'flash_mb'),
    'storage': ('storage_options', 'storage_gb'),
    'screen': ('screen_inches',),
    'wireless': ('wireless',),
    'cores': ('cores',),
    'threads': ('threads',),
    'unknown': (),
}
# Cues literais independentes são usados para limitar uma seleção que irá à ficha.
CUES = {
    'length': ('comprimento', 'milímetros', 'medida de ponta a ponta', 'tamanho físico'),
    'vram': ('memória de vídeo', 'vram', 'memória gráfica'),
    'socket': ('soquete', 'socket', 'encaixe do processador', 'encaixe da cpu'),
    'capacity': ('capacidade', 'capacidade do disco'),
    'power': ('potência nominal', 'potência', 'watts'),
    'chip': ('chip', 'soc', 'qual processador', 'qual microcontrolador'),
    'clock': ('clock', 'frequência', 'mhz'),
    'sram': ('sram', 'ram estática', 'memória estática'),
    'ram': ('memória ram', 'ram', 'memória principal', 'memória do sistema'),
    'flash': ('flash', 'memória de programa'),
    'storage': ('armazenamento', 'ssd interno', 'espaço interno para arquivos', 'espaço para arquivos'),
    'screen': ('diagonal', 'tamanho da tela', 'polegadas', 'display'),
    'wireless': ('conectividade sem fio', 'wi fi', 'bluetooth', 'conexão wireless'),
    'cores': ('núcleos', 'cores'),
    'threads': ('threads', 'processadores lógicos', 'linhas de execução'),
}
BUCKETS = 4096
MAX_LENGTH = 64


def extrair_palavras(text):
    """Aplica a mesma normalização de palavras em pistas e perguntas."""
    plain = unicodedata.normalize('NFKD', text.casefold())
    plain = ''.join(ch for ch in plain if not unicodedata.combining(ch))
    return re.findall(r'[a-z0-9]+', plain)


def codificar_atributo(text):
    """Codifica palavras e pares de palavras em índices estáveis."""
    tokens = extrair_palavras(text)
    features = tokens + [left + ' ' + right for left, right in zip(tokens, tokens[1:])]
    ids = [1, *(2 + int.from_bytes(hashlib.blake2s(feature.encode(), digest_size=4).digest(), 'big') % BUCKETS
                for feature in features[:MAX_LENGTH - 1])]
    return ids + [0] * (MAX_LENGTH - len(ids))


class TransformerDeAtributos(nn.Module):
    """Resume a pergunta com atenção bidirecional e escolhe uma classe de atributo."""

    def __init__(self):
        super().__init__()
        self.embedding = nn.Embedding(BUCKETS + 2, 64, padding_idx=0)
        block = nn.TransformerEncoderLayer(64, 4, 128, dropout=0.1, batch_first=True)
        self.encoder = nn.TransformerEncoder(block, 2, enable_nested_tensor=False)
        self.output = nn.Linear(64, len(FIELDS))

    def forward(self, ids):
        padding = ids.eq(0)
        hidden = self.encoder(self.embedding(ids), src_key_padding_mask=padding)
        return self.output(hidden.masked_fill(padding.unsqueeze(-1), -torch.inf).amax(dim=1))


def identificar_grupo_pela_pista(text):
    """Exige um atributo explícito e não escolhe arbitrariamente entre dois pedidos."""
    plain = ' '.join(extrair_palavras(text))
    # A ficha tem diagonal de tela. Largura ou altura são medidas diferentes.
    if re.search(r'\b(?:largura|altura) (?:da|do) (?:tela|display)\b', plain):
        return None
    groups = {key for key, cues in CUES.items() if any(
        re.search(r'\b' + re.escape(' '.join(extrair_palavras(cue))) + r'\b', plain) for cue in cues
    )}
    # 'Chip' em 'frequência do chip' identifica o componente, enquanto 'e' pode
    # indicar duas perguntas. Mantemos qualquer combinação restante como ambígua.
    if 'clock' in groups and 'chip' in groups and not re.search(r'\b(?:e|tambem|alem)\b', plain):
        groups.remove('chip')
    if 'sram' in groups and 'ram estatica' in plain:
        groups.discard('ram')
    return next(iter(groups)) if len(groups) == 1 else None


@torch.inference_mode()
def confirmar_grupo_pela_pista(model, question, device):
    """Valida o sinal lexical com o voto do Transformer sobre o atributo normalizado."""
    cue = identificar_grupo_pela_pista(question)
    if cue is None:
        return 'unknown'
    classes = list(FIELDS)
    canonical = CUES[cue][0]
    predicted = classes[int(model(torch.tensor([codificar_atributo(canonical)], device=device))[0].argmax())]
    return predicted if predicted == cue else 'unknown'


@lru_cache(maxsize=1)
def grupos_confirmados():
    """Carrega o leitor local e confirma as classes canônicas em um único lote."""
    path = Path(__file__).with_name('leitor_atributos.pt')
    if not path.is_file():
        return frozenset()
    model = TransformerDeAtributos().eval()
    model.load_state_dict(torch.load(path, map_location='cpu', weights_only=True))
    classes = list(FIELDS)
    with torch.inference_mode():
        batch = torch.tensor([codificar_atributo(cues[0]) for cues in CUES.values()])
        predicted = model(batch).argmax(-1).tolist()
    return frozenset(key for key, index in zip(CUES, predicted) if key == classes[index])


def ler_campo_verificado(question, product):
    """Só habilita a leitura quando há uma pista única e o campo existe na ficha."""
    if product.get('verification') != 'verified' or not product.get('source_url'):
        return None
    plain = ' '.join(extrair_palavras(question))
    if re.search(r'\b(?:nao|preco|frete|quanto custa|entrega)\b', plain):
        return None
    group = identificar_grupo_pela_pista(question)
    if group is None or group not in grupos_confirmados():
        return None
    return next((field for field in FIELDS[group] if product.get(field) is not None), None)
