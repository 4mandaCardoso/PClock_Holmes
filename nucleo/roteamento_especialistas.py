"""Agrupa ações do agente em domínios de especialização do gerador."""

import re


ACOES_POR_DOMINIO = {
    'catalogo': ('catalog_facts', 'catalog_disambiguate', 'catalog_compare_needs_model',
                 'compare_catalog', 'remember_catalog_item'),
    'diagnostico': ('diagnose_error', 'diagnose_symptom', 'diagnose_power', 'ask_stop_code',
                    'unlisted_stop_code'),
    'compras': ('compare_purchase', 'describe_goal', 'build_questions', 'search_retail',
                'ask_retail_category', 'suggest_gpu', 'suggest_category', 'offers'),
    'encaixe': ('compare_gpu_clearance', 'compatibility'),
}
DOMINIOS_ESPECIALIZADOS = (*ACOES_POR_DOMINIO, 'conversa')


def dominio_da_acao(action):
    """Aceita o nome original da ação ou seu marcador com subtipo."""
    for family, actions in ACOES_POR_DOMINIO.items():
        if any(action == key or action.startswith(key + '_') for key in actions):
            return family
    return 'conversa'


def dominio_do_contexto(context):
    match = re.match(r'Ação: zaction_([a-z_]+)', context)
    if match is None:
        raise ValueError('O contexto de treino não possui marcador de ação.')
    return dominio_da_acao(match.group(1))
