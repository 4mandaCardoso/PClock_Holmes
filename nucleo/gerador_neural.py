"""Carrega e executa o conjunto de especialistas neurais com auditoria de fidelidade."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import torch

from .metricas import fase
from .agente import CAMPOS_DO_CATALOGO, normalizar_texto
from .diagnostico import ETAPAS_INICIALIZACAO
from .roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_da_acao
from .modelo import TransformerCausal
from .contexto_resposta import (
    mapear_valores_para_referencias,
    montar_contexto_da_resposta,
    restaurar_valores_referenciados,
)
from .tokenizador import TokenizadorBPE

ROOT = Path(__file__).resolve().parents[1]
MANIFESTO_PADRAO = ROOT / 'artefatos' / 'conjunto_especialistas_fp16.json'
MANIFESTO_ALT = ROOT / 'artefatos' / 'expert_ensemble_3x_hibrido_20261206.json'
URL_RE = re.compile(r'https?://[^\s)\]>]+', re.IGNORECASE)
PALAVRA_DA_CATEGORIA = {
    'ram': r'\b(?:ram|memoria)\b', 'ssd': r'\b(?:ssd|armazen\w*)\b', 'cpu': r'\b(?:processador|cpu)\b',
    'gpu': r'\b(?:placa de video|gpu)\b', 'motherboard': r'\bplaca mae\b', 'case': r'\bgabinete\b',
    'psu': r'\bfonte\b', 'laptop': r'\bnotebooks?\b', 'microcontroller': r'\bmicrocontrolador\w*\b',
    'phone': r'\bcelular\w*\b', 'console': r'\bconsoles?\b',
}
_VOCABULARIO: set | None = None


def _vocabulario_conhecido() -> set:
    """Palavras presentes nos textos de treino e no catálogo; carregado uma vez."""
    global _VOCABULARIO
    if _VOCABULARIO is not None:
        return _VOCABULARIO
    palavras: set = set()
    for nome in ('treino_especialistas_3x.jsonl', 'treino_catalogo_rich_3x.jsonl'):
        caminho = ROOT / 'dados' / nome
        if not caminho.exists():
            continue
        for linha in caminho.read_text(encoding='utf-8').splitlines():
            try:
                registro = json.loads(linha)
            except ValueError:
                continue
            for chave in ('response', 'prompt', 'evidence'):
                palavras.update(normalizar_texto(str(registro.get(chave, ''))).split())
    for nome in ('catalogo_real.json', 'catalogo_dispositivos.json'):
        caminho = ROOT / 'dados' / nome
        if caminho.exists():
            palavras.update(normalizar_texto(caminho.read_text(encoding='utf-8')).split())
    _VOCABULARIO = palavras
    return palavras


SIGLAS_PT = (
    (r'\bpclock holmes\b', 'PClock Holmes'),
    (r'\bpc\b', 'PC'),
    (r'\bpcs\b', 'PCs'),
    (r'\bram\b', 'RAM'),
    (r'\bssd\b', 'SSD'),
    (r'\bssds\b', 'SSDs'),
    (r'\bhdd\b', 'HDD'),
    (r'\bgpu\b', 'GPU'),
    (r'\bgpus\b', 'GPUs'),
    (r'\bcpu\b', 'CPU'),
    (r'\bcpus\b', 'CPUs'),
    (r'\bpsu\b', 'PSU'),
    (r'\bbios\b', 'BIOS'),
    (r'\buefi\b', 'UEFI'),
    (r'\busb\b', 'USB'),
    (r'\bwi-fi\b', 'Wi-Fi'),
    (r'\bddr([345])\b', r'DDR\1'),
    (r'\bvram\b', 'VRAM'),
    (r'\bsram\b', 'SRAM'),
    (r'\btdp\b', 'TDP'),
    (r'\bsata\b', 'SATA'),
    (r'\bnvme\b', 'NVMe'),
    (r'\bwindows\b', 'Windows'),
    (r'\blinux\b', 'Linux'),
    (r'\barduino\b', 'Arduino'),
    (r'\besp32\b', 'ESP32'),
    (r'\braspberry pi\b', 'Raspberry Pi'),
    (r'\biphone\b', 'iPhone'),
    (r'\brtx\b', 'RTX'),
    (r'\bgtx\b', 'GTX'),
    (r'\bryzen\b', 'Ryzen'),
    (r'\bintel\b', 'Intel'),
    (r'\bnvidia\b', 'NVIDIA'),
    (r'\bamd\b', 'AMD'),
    (r'\basus\b', 'ASUS'),
    (r'\bcorsair\b', 'Corsair'),
    (r'\bkingston\b', 'Kingston'),
    (r'\bsamsung\b', 'Samsung'),
    (r'\bkabum!?\b', 'KaBuM!'),
)


def _formatar_portugues_neural(texto: str) -> str:
    """Restaura maiúsculas de frases e siglas técnicas preservando URLs intactas."""
    urls: list[str] = []

    def guardar_url(match):
        urls.append(match.group(0))
        return f'__URL_{len(urls) - 1}__'

    protegido = URL_RE.sub(guardar_url, texto)
    protegido = re.sub(r'\s+([:.,;!?])', r'\1', protegido)
    protegido = re.sub(r'\(\s+', '(', protegido)
    protegido = re.sub(r'\s+\)', ')', protegido).strip()
    if protegido:
        protegido = protegido[0].upper() + protegido[1:]
    protegido = re.sub(
        r'([.!?]\s+)([a-záéíóúâêôãõç])',
        lambda m: m.group(1) + m.group(2).upper(),
        protegido,
    )
    for padrao, substituto in SIGLAS_PT:
        protegido = re.sub(padrao, substituto, protegido, flags=re.IGNORECASE)
    for idx, url in enumerate(urls):
        protegido = protegido.replace(f'__URL_{idx}__', url)
    return protegido


def _tem_repeticao(texto: str) -> bool:
    palavras = normalizar_texto(texto).split()
    for i in range(len(palavras) - 7):
        if palavras[i:i + 4] == palavras[i + 4:i + 8]:
            return True
    return False


def _gerar_guloso(model, tokenizer, prompt: str, context: int, device: str,
                  max_new_tokens: int = 256, forbidden_tokens=(),
                  temperatura: float = 0.0, top_p: float = 1.0) -> str:
    ids = tokenizer.codificar(prompt)
    inicio = len(ids)
    for _ in range(max_new_tokens):
        batch = torch.tensor([ids[-context:]], device=device)
        scores = model(batch)[0, -1].clone()
        scores[[0, 1, 3]] = -torch.inf
        if forbidden_tokens:
            scores[list(forbidden_tokens)] = -torch.inf
        gerados = ids[inicio:]
        if len(gerados) >= 5:
            sufixo = gerados[-5:]
            for pos in range(len(gerados) - 5):
                if gerados[pos:pos + 5] == sufixo:
                    scores[gerados[pos + 5]] = -torch.inf
        if temperatura > 0.0:
            probs = torch.softmax(scores / temperatura, dim=-1)
            ordenados, indices = torch.sort(probs, descending=True)
            acum = torch.cumsum(ordenados, dim=-1)
            mascara = acum - ordenados > top_p
            ordenados[mascara] = 0.0
            soma = ordenados.sum()
            if soma > 0:
                ordenados = ordenados / soma
                token = int(indices[torch.multinomial(ordenados, 1)].item())
            else:
                token = int(scores.argmax())
        else:
            token = int(scores.argmax())
        if token == 2:
            break
        ids.append(token)
    return tokenizer.decodificar(ids[inicio:])


def _auditar_resposta_neural(resposta: str, acao: dict, contexto: str,
                             contexto_bruto: str = '', prompt: str = '') -> bool:
    """Confere se a geração neural preservou fontes, medidas e segurança antes de exibir no chat."""
    if not resposta or len(resposta.strip()) < 18 or _tem_repeticao(resposta):
        return False
    plain = normalizar_texto(resposta)
    if re.search(r'\b(?:zref\w*|zaction_\w*)\b', plain):
        return False
    # Palavra repetida em sequência ("teto teto") indica geração degenerada.
    if re.search(r'\b(\w{3,}) \1\b', plain):
        return False
    # Palavras inventadas ("opreco", "dentras", "estopcao") não aparecem no treino nem no contexto.
    # Exige ao menos 2 desconhecidas para não rejeitar flexões normais do português (ex.: "ultrapassam").
    vocabulario = _vocabulario_conhecido()
    if vocabulario:
        permitidas = vocabulario | set(normalizar_texto(contexto_bruto or contexto).split()) | set(normalizar_texto(prompt).split())
        desconhecidas = [p for p in plain.split() if len(p) >= 4 and p.isalpha() and p not in permitidas]
        if len(desconhecidas) >= 2:
            return False
    # Valores em reais só podem vir da ferramenta.
    if contexto_bruto:
        valores_contexto = set(re.findall(r'R\$\s*[\d.,]+\d', contexto_bruto))
        if any(v not in valores_contexto for v in re.findall(r'R\$\s*[\d.,]+\d', resposta)):
            return False
    if 'foge do meu foco' in plain and acao.get('name') != 'out_of_domain':
        return False
    fontes_contexto = {u.rstrip('.,;:') for u in URL_RE.findall(contexto)}
    fontes_resposta = {u.rstrip('.,;:') for u in URL_RE.findall(resposta)}
    if fontes_resposta and not fontes_resposta <= fontes_contexto:
        return False
    nome = acao.get('name', '')
    if nome == 'greet':
        return bool(re.match(r'^(?:oi|ola|opa|bom dia|boa tarde|boa noite)\b', plain))
    if nome == 'about_assistant':
        return bool(re.search(r'\b(?:pclock|holmes|hardware|computador|peca)\b', plain))
    if nome == 'out_of_domain':
        if 'noteboo' in plain:
            return False
        return bool(re.search(r'\b(?:hardware|computador|pc|peca|notebook|manutencao)\b', plain))
    if nome == 'ram_for_games':
        return len(resposta.strip()) >= 40 and bool(re.search(r'\b(?:jogar|jogo|jogos|requisitos|memoria)\b', plain))
    if nome == 'diagnose_power':
        return bool(re.search(r'\b(?:tomada|energia|cabo|carregador|luz|ventoinha)\b', plain))
    if nome == 'ram_capacity' and acao.get('capacity'):
        return f'{acao["capacity"]} gb' in plain
    if nome == 'explain_component':
        termo = PALAVRA_DA_CATEGORIA.get(acao.get('category'))
        if termo and not re.search(termo, plain):
            return False
    if nome == 'search_retail' and acao.get('retail_checked'):
        if not any(normalizar_texto(loja) in plain for loja in acao['retail_checked']):
            return False
    if nome in ('suggest_gpu', 'suggest_category') and 'nao consegui consultar as lojas' in plain:
        return False
    if nome == 'describe_goal':
        if ('includes_monitor: True' in contexto_bruto or 'includes_monitor: False' in contexto_bruto):
            if re.search(r'inclui o monitor ou|so para o pc|so o pc\?', plain):
                return False
        if 'teto:' not in contexto_bruto and re.search(r'\bteto de\b', plain):
            return False
        if 'teto:' not in contexto_bruto and not re.search(r'\b(?:gastar|orcamento)\b', plain):
            return False
    if nome in ('catalog_facts', 'compare_catalog'):
        if fontes_contexto and not fontes_resposta:
            return False
        if 'sem dado' in contexto and not re.search(
            r'\b(?:nao tenho|falta confirmar|sem dado|nao confirmei)\b', plain
        ):
            return False
        labels = {normalizar_texto(detail[1]) for detail in CAMPOS_DO_CATALOGO.values()}
        for parte in contexto.split('; '):
            rotulo, sep, valor = parte.partition(': ')
            if sep and normalizar_texto(rotulo) in labels and valor != 'sem dado':
                if f' {normalizar_texto(valor)} ' not in f' {plain} ':
                    return False
    elif nome == 'compare_gpu_clearance':
        cabe = 'cabe: True' in contexto
        negado = bool(re.search(r'\b(?:nao cabe|excede|excedem|nao entra)\b', plain))
        if cabe and negado:
            return False
        if not cabe and not negado:
            return False
    elif nome == 'diagnose_symptom' and acao.get('kind') == 'hazard':
        if not re.search(r'\b(?:interrompa|pare|desconecte)\b', plain):
            return False
        if re.search(r'\b(?:pode ligar|continue usando|volte a carregar)\b', plain):
            return False
    return True


class GeradorNeuralEspecializado:
    """Roteia cada turno para o Transformer especialista do domínio, com fallback seguro."""

    def __init__(self, manifesto: Path | None = None, dispositivo: str | None = None):
        if manifesto is not None:
            self.manifesto = manifesto
        elif os.environ.get('PCLOCK_MANIFESTO'):
            self.manifesto = Path(os.environ['PCLOCK_MANIFESTO'])
        else:
            self.manifesto = MANIFESTO_PADRAO if MANIFESTO_PADRAO.exists() else MANIFESTO_ALT
        self.dispositivo = dispositivo or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.especialistas: dict = {}
        self.ativo = False
        self.motivo_inativo: str | None = None
        self.ultima_rejeicao: dict | None = None
        if os.environ.get('PCLOCK_NEURAL', '').strip() in ('0', 'false', 'False'):
            self.motivo_inativo = 'Desativado por PCLOCK_NEURAL=0.'
            return
        if (os.environ.get('PYTEST_CURRENT_TEST') or 'pytest' in sys.modules) and os.environ.get('PCLOCK_NEURAL', '').strip() != '1':
            self.motivo_inativo = 'Carregamento neural adiado durante pytest (defina PCLOCK_NEURAL=1 para forçar).'
            return
        self._carregar()

    def _carregar(self) -> None:
        if not self.manifesto.exists():
            self.motivo_inativo = f'Manifesto não encontrado: {self.manifesto.name}.'
            return
        try:
            dados = json.loads(self.manifesto.read_text(encoding='utf-8-sig'))
            if set(dados) != set(DOMINIOS_ESPECIALIZADOS):
                self.motivo_inativo = 'Manifesto incompleto para os cinco domínios.'
                return
            for dominio in DOMINIOS_ESPECIALIZADOS:
                caminho = self.manifesto.parent / dados[dominio]
                if not caminho.exists():
                    self.motivo_inativo = f'Peso ausente para {dominio}: {caminho.name}.'
                    self.especialistas.clear()
                    return
                salvo = torch.load(caminho, map_location=self.dispositivo, weights_only=True)
                cfg = salvo['config']
                tok = TokenizadorBPE(
                    salvo['tokenizer']['vocab'],
                    [tuple(par) for par in salvo['tokenizer']['merges']],
                )
                modelo = TransformerCausal(len(tok.vocab), **cfg).to(self.dispositivo).eval()
                pesos = {k: (v.float() if v.is_floating_point() else v) for k, v in salvo['model'].items()}
                modelo.load_state_dict(pesos)
                self.especialistas[dominio] = (cfg, tok, modelo, salvo.get('dataset_license'))
            self.ativo = True
            self.motivo_inativo = None
        except Exception as exc:
            self.especialistas.clear()
            self.ativo = False
            self.motivo_inativo = f'Falha ao carregar especialistas neurais: {exc}'

    def status(self) -> dict:
        return {
            'neural_ativo': self.ativo,
            'dispositivo': self.dispositivo,
            'manifesto': str(self.manifesto.name),
            'dominios': list(self.especialistas.keys()),
            'motivo_inativo': self.motivo_inativo,
        }

    @torch.inference_mode()
    def gerar(self, agente, prompt: str, acao: dict, estado: dict, cartoes: list,
              max_new_tokens: int = 256) -> tuple[str | None, str | None]:
        """Gera resposta neural para a ação atual. Retorna (texto_ou_None, dominio)."""
        if not self.ativo:
            return None, None
        nome_acao = acao.get('name', '')
        if (nome_acao == 'diagnose_symptom' and acao.get('kind') in ETAPAS_INICIALIZACAO
                and estado.get('diagnostic_clues')):
            # A pergunta verificada considera o que já foi respondido no caso.
            return None, None
        # Ações puramente interativas ou fora do escopo treinado preservam o agente verificável
        if nome_acao in ('clarify', 'offers', 'add_cart', 'check_cart', 'introduce_user',
                         'compatibility', 'image_out_of_scope', 'image_error_unreadable',
                         'image_partial_hardware_label', 'unlisted_stop_code',
                         'explain_concept', 'ask_repeat', 'web_lookup', 'diagnose_next_steps', 'inspect_cart', 'suggest_next_from_cart', 'contextual_opinion', 'top_catalog_answer'):
            return None, None
        if nome_acao == 'ask_retail_category' and not acao.get('preferred'):
            return None, None
        if nome_acao in ('suggest_gpu', 'suggest_category') and estado.get('cart'):
            return None, None
        if nome_acao == 'greet' and (acao.get('followup_greet') or estado.get('user_name') or estado.get('topic') or estado.get('budget_brl')):
            return None, None
        dominio = dominio_da_acao(nome_acao)
        if dominio not in self.especialistas:
            return None, None
        cfg, tok, modelo, licenca = self.especialistas[dominio]
        rich_catalog = licenca == 'local_guided_expert_rich'
        contexto = montar_contexto_da_resposta(
            agente, prompt, acao, estado, cartoes, rich_catalog=rich_catalog,
        )
        contexto_ref, valores = mapear_valores_para_referencias(
            contexto, atomic_actions=True, typed_actions=True, rich_catalog=rich_catalog,
        )
        # Como o estado já foi resolvido na Evidência, mantém no máximo o último turno (2 mensagens)
        # para não sobrecarregar a janela do Transformer em conversas longas.
        historico = ''
        if nome_acao not in (
            'greet', 'about_assistant', 'out_of_domain', 'acknowledge', 'build_questions',
            'explain_component', 'compare_ram_ssd', 'ram_for_games', 'ram_capacity',
            'catalog_facts', 'compare_catalog', 'diagnose_power',
        ):
            for msg in estado.get('messages', [])[-2:]:
                papel = 'Pergunta: ' if msg.get('role') == 'user' else 'Resposta: '
                historico += papel + str(msg.get('text', '')).strip() + ' '
        prefixo = f'{historico}Pergunta: {prompt} Evidência: {contexto_ref} Resposta:'
        indisponiveis = tuple(
            idx for marcador, idx in tok._control_ids.items() if marcador not in valores
        )
        self.ultima_rejeicao = None
        # Decodificação híbrida: amostragem suave em conversa livre, gulosa em fatos/segurança
        usar_amostra = dominio == 'conversa' and nome_acao in (
            'greet', 'about_assistant', 'explain_component', 'compare_ram_ssd', 'acknowledge',
        )
        tentativas = ((0.4, 0.85), (0.0, 1.0)) if usar_amostra else ((0.0, 1.0),)
        ultimo_texto = ''
        with fase("inferencia", f"especialista:{dominio}"):
            for temp, tp in tentativas:
                bruto = _gerar_guloso(
                    modelo, tok, prefixo, cfg['context'], self.dispositivo,
                    max_new_tokens=max_new_tokens, forbidden_tokens=indisponiveis,
                    temperatura=temp, top_p=tp,
                )
                texto = restaurar_valores_referenciados(
                    bruto,
                    valores,
                    strict=nome_acao in ('compare_gpu_clearance', 'catalog_facts'),
                    require_all=nome_acao == 'compare_gpu_clearance',
                )
                ultimo_texto = texto
                if _auditar_resposta_neural(texto, acao, contexto_ref, contexto_bruto=contexto, prompt=prompt):
                    return _formatar_portugues_neural(texto), dominio
        self.ultima_rejeicao = {
            'texto': ultimo_texto,
            'evidencia': contexto_ref,
            'dominio': dominio,
        }
        return None, dominio
