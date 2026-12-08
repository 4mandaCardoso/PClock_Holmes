"""Interpretador estruturado opcional (NLU -> JSON validado) via endpoint LLM compatível.

Papel estrito e auditável:
- NÃO gera texto livre de resposta ao usuário.
- NÃO substitui os 5 especialistas Transformer locais nem inventa fatos, preços ou URLs.
- Atua apenas como tradutor de pedidos informais em português para um objeto JSON
  validado contra o schema fechado de ações do PClock Holmes.
- Fica DESLIGADO por padrão; ativa-se somente quando PCLOCK_LLM_API_KEY (ou
  PCLOCK_LLM_BASE_URL para servidor local como Ollama) é definido no ambiente.
"""

from __future__ import annotations

import json
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from urllib.request import Request, urlopen

from .varejo import QUERIES, links_de_busca_das_lojas
from .metricas import fase

ACOES_PERMITIDAS = frozenset({
    'search_retail',
    'suggest_gpu',
    'suggest_category',
    'describe_goal',
    'build_questions',
    'diagnose_power',
    'diagnose_symptom',
    'explain_component',
    'compare_ram_ssd',
    'ram_for_games',
    'inspect_cart',
    'suggest_next_from_cart',
    'contextual_opinion',
    'about_assistant',
    'out_of_domain',
    'web_lookup',
    'clarify',
})

CRITERIOS_PERMITIDOS = frozenset({'desempenho', 'custo_beneficio', 'preco'})
SINTOMAS_PERMITIDOS = frozenset({'hazard', 'power', 'no_video', 'post', 'thermal'})
USOS_PERMITIDOS = frozenset({'jogos', 'estudos', 'trabalho', 'programação', 'edição e design', 'Blender'})
RESOLUCOES_PERMITIDAS = frozenset({'1080p', '1440p', '4K'})

PROMPT_SISTEMA = (
    'Você é um interpretador estruturado (NLU) para o assistente local de hardware PClock Holmes. '
    'Sua ÚNICA função é converter o pedido em português do usuário em UM objeto JSON válido. '
    'NUNCA escreva explicações, respostas livres ou markdown. Retorne SOMENTE JSON com as chaves:\n'
    '{"acao": one of [search_retail, suggest_gpu, suggest_category, describe_goal, build_questions, '
    'diagnose_power, diagnose_symptom, explain_component, compare_ram_ssd, ram_for_games, '
    'inspect_cart, suggest_next_from_cart, contextual_opinion, about_assistant, out_of_domain, web_lookup, clarify], '
    '"categoria": string|null (ram, gpu, cpu, ssd, motherboard, psu, case, laptop, phone, console, '
    'microcontroller, monitor, keyboard, mouse, headset, cooler, hdd, webcam, router, tablet, chair, microphone, ups), '
    '"criterio": "desempenho"|"custo_beneficio"|"preco"|null, '
    '"marca": string|null, '
    '"termo": string|null, '
    '"orcamento_brl": number|null, '
    '"uso": "jogos"|"estudos"|"trabalho"|"programação"|"edição e design"|"Blender"|null, '
    '"resolucao": "1080p"|"1440p"|"4K"|null, '
    '"inclui_monitor": boolean|null, '
    '"sintoma": "hazard"|"power"|"no_video"|"post"|"thermal"|null}'
)


def interpretador_ativo() -> bool:
    """Retorna True somente se houver configuração explícita fora de pytest."""
    em_pytest = bool(os.environ.get('PYTEST_CURRENT_TEST') or 'pytest' in sys.modules)
    if em_pytest and os.environ.get('PCLOCK_LLM_PERMITIR_PYTEST') != '1':
        return False
    return bool(os.environ.get('PCLOCK_LLM_API_KEY') or os.environ.get('PCLOCK_LLM_BASE_URL'))


def validar_e_converter_json(dados: dict) -> dict | None:
    """Valida o JSON retornado contra o schema fechado e converte em ação do Agente."""
    if not isinstance(dados, dict):
        return None
    acao = str(dados.get('acao') or '').strip()
    if acao not in ACOES_PERMITIDAS or acao == 'clarify':
        return None

    categoria = dados.get('categoria')
    if not isinstance(categoria, str) or categoria not in QUERIES:
        categoria = None
    criterio = dados.get('criterio')
    if not isinstance(criterio, str) or criterio not in CRITERIOS_PERMITIDOS:
        criterio = 'preco'
    marca = str(dados.get('marca') or '').strip()[:30] or None
    termo = str(dados.get('termo') or '').strip()[:60] or None

    detalhes = {}
    if dados.get('orcamento_brl') is not None:
        try:
            val = Decimal(str(dados['orcamento_brl']))
            if 0 < val <= 10_000_000:
                detalhes['budget_brl'] = str(val)
        except (InvalidOperation, ValueError):
            pass
    uso, resolucao, sintoma = dados.get('uso'), dados.get('resolucao'), dados.get('sintoma')
    if isinstance(uso, str) and uso in USOS_PERMITIDOS:
        detalhes['usage_goal'] = uso
    if isinstance(resolucao, str) and resolucao in RESOLUCOES_PERMITIDAS:
        detalhes['resolution'] = resolucao
    if isinstance(dados.get('inclui_monitor'), bool):
        detalhes['includes_monitor'] = dados['inclui_monitor']

    base = {'via_interpretador_estruturado': True}
    if acao == 'suggest_gpu':
        return {'name': 'suggest_gpu', 'criterio': criterio, **({'details': detalhes} if detalhes else {}),
                **({'marca': marca} if marca else {}), **base}
    if acao == 'suggest_category' and categoria:
        return {'name': 'suggest_category', 'category': categoria, 'criterio': criterio, **({'marca': marca} if marca else {}), **base}
    if acao == 'search_retail' and categoria:
        return {
            'name': 'search_retail',
            'category': categoria,
            'generation': None,
            'preferred': (),
            **({'term': termo} if termo else {}),
            'retail_links': links_de_busca_das_lojas(categoria, None, (), termo),
            'details': detalhes,
            **base,
        }
    if acao == 'describe_goal' and detalhes:
        return {'name': 'describe_goal', 'details': detalhes, **base}
    if acao == 'diagnose_symptom' and isinstance(sintoma, str) and sintoma in SINTOMAS_PERMITIDOS:
        return {'name': 'diagnose_symptom', 'kind': sintoma, **base}
    if acao == 'explain_component' and categoria:
        return {'name': 'explain_component', 'category': categoria, **base}
    if acao == 'web_lookup' and termo:
        return {'name': 'web_lookup', 'query': termo, **base}
    if acao == 'inspect_cart':
        return {'name': 'inspect_cart', 'category': categoria, **base}
    if acao in ('build_questions', 'diagnose_power', 'compare_ram_ssd', 'ram_for_games',
                'suggest_next_from_cart', 'contextual_opinion', 'about_assistant', 'out_of_domain'):
        return {'name': acao, **base}
    return None


def _extrair_objeto_json(conteudo: str) -> dict | None:
    if not conteudo:
        return None
    limpo = conteudo.strip()
    m = re.search(r'\{.*\}', limpo, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def interpretar_pedido_estruturado(texto: str, estado: dict, timeout: float = 6.0) -> dict | None:
    """Chama endpoint OpenAI-compatível exclusivamente para extrair JSON estruturado de intenção."""
    if not interpretador_ativo() or not texto or len(texto.strip()) < 4:
        return None
    base_url = (os.environ.get('PCLOCK_LLM_BASE_URL') or 'https://api.openai.com/v1').rstrip('/')
    api_key = os.environ.get('PCLOCK_LLM_API_KEY') or 'local'
    modelo = os.environ.get('PCLOCK_LLM_MODEL') or 'gpt-4o-mini'

    resumo_estado = {
        'topic': estado.get('topic'),
        'cart_mode': estado.get('cart_mode'),
        'budget_brl': estado.get('budget_brl'),
        'planning': bool(estado.get('planning')),
        'qtd_itens_carrinho': len(estado.get('cart', [])),
    }
    corpo = json.dumps({
        'model': modelo,
        'temperature': 0.0,
        'max_tokens': 180,
        'messages': [
            {'role': 'system', 'content': PROMPT_SISTEMA},
            {'role': 'user', 'content': f'Estado atual: {json.dumps(resumo_estado, ensure_ascii=False)}\nPedido: {texto}'},
        ],
    }).encode('utf-8')
    cabecalhos = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}',
    }
    try:
        req = Request(f'{base_url}/chat/completions', data=corpo, headers=cabecalhos, method='POST')
        with fase("inferencia"):
            with urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read(65536).decode('utf-8'))
        conteudo = payload['choices'][0]['message']['content']
        bruto = _extrair_objeto_json(conteudo)
        return validar_e_converter_json(bruto)
    except Exception:
        return None
