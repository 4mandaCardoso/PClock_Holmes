"""Constrói dados para o gerador sem fornecer uma resposta pronta."""

import re
from decimal import Decimal

from .agente import CAMPOS_DO_CATALOGO, extrair_medidas_de_encaixe
from .catalogo import buscar_por_id
from .evidencias import formatar_valor
from .compras import formatar_reais


def montar_contexto_da_resposta(agent, prompt, action, state, cards, rich_catalog=False):
    """Serializa a ação, o estado relevante e os valores efetivamente consultados."""
    name = action['name']
    parts = ['Ação: ' + name]
    for key in ('kind', 'category', 'capacity', 'known', 'generation'):
        if action.get(key) is not None:
            if key == 'capacity' and name == 'ram_capacity':
                parts.append(f'capacity: {action[key]} GB')
            else:
                parts.append(f'{key}: {action[key]}')
    if action.get('codes'):
        parts.append('códigos: ' + ', '.join(action['codes']))
    if name in ('describe_goal', 'compare_purchase', 'search_retail', 'suggest_category'):
        if state.get('budget_brl'):
            parts.append('teto: ' + formatar_reais(state['budget_brl']))
        for key in ('usage_goal', 'resolution', 'shopping_kind', 'includes_monitor'):
            if key in state:
                parts.append(f'{key}: {state[key]}')
    if name == 'ask_retail_category' and action.get('preferred'):
        parts.append('lojas: ' + ' ou '.join(action['preferred']))
    if name == 'search_retail':
        if action.get('retail_status'):
            parts.append('status_varejo: ' + action['retail_status'])
        if action.get('retail_checked'):
            parts.append('lojas consultadas: ' + ' e '.join(action['retail_checked']))
    if name == 'compare_purchase':
        budget = state.get('budget_brl')
        ordered = sorted(
            state.get('quoted_offers', {}).values(),
            key=lambda offer: (Decimal(offer['price']), offer['model'].casefold()),
        )
        within = []
        for offer in ordered:
            price = Decimal(offer['price'])
            detail = f'{offer["model"]}: {formatar_reais(price)}'
            if budget:
                diff = Decimal(budget) - price
                if diff >= 0:
                    detail += f' (sobram {formatar_reais(diff)})'
                    within.append(offer['model'])
                else:
                    detail += f' (ultrapassa o teto em {formatar_reais(-diff)})'
            parts.append(detail)
        if within:
            parts.append('menor preço dentro do teto: ' + within[0])
    if name == 'compare_gpu_clearance':
        measures = extrair_medidas_de_encaixe(prompt)
        if measures:
            length, limit = measures
            parts.extend((f'GPU: {formatar_valor(length, "mm")}',
                          f'limite: {formatar_valor(limit, "mm")}',
                          f'cabe: {length <= limit}'))
    ids = action.get('ids') or ([action['id']] if action.get('id') else [])
    comparable = {}
    items_info = []
    for key in ids:
        item = buscar_por_id(agent.items, key)
        if not item:
            continue
        verified = item.get('verification') == 'verified'
        seen_labels = {}
        label_order = []
        for field in action.get('fields', ()):
            _, label, unit = CAMPOS_DO_CATALOGO[field]
            value = item.get(field) if verified else None
            if label not in seen_labels:
                label_order.append(label)
                seen_labels[label] = (field, value, unit)
            elif seen_labels[label][1] is None and value is not None:
                seen_labels[label] = (field, value, unit)
        items_info.append((item, verified, label_order, seen_labels))

    any_present_by_label = {}
    for _, verified, label_order, seen_labels in items_info:
        for label in label_order:
            if verified and seen_labels[label][1] is not None:
                any_present_by_label[label] = True
    has_any_present = bool(any_present_by_label)

    for item, verified, label_order, seen_labels in items_info:
        parts.append(f'modelo: {item["model"]} ({item["variant"]})')
        if not verified:
            parts.append('verificação: pendente')
        for label in label_order:
            field, value, unit = seen_labels[label]
            if verified and value is None and has_any_present and (
                name == 'catalog_facts' or (name == 'compare_catalog' and not any_present_by_label.get(label))
            ):
                continue
            parts.append(f'{label}: {formatar_valor(value, unit) if value is not None else "sem dado"}')
            if verified and name == 'compare_catalog' and unit and isinstance(value, (int, float)):
                comparable.setdefault(label, []).append((item['model'], Decimal(str(value)), unit))
        if item.get('source_url') and (
            name != 'compare_catalog' or any(seen_labels[l][1] is not None for l in label_order if verified)
        ):
            parts.append('fonte: ' + item['source_url'])
    for label, measurements in comparable.items():
        if len(measurements) == len(ids) == 2 and measurements[0][2] == measurements[1][2]:
            higher, lower = sorted(measurements, key=lambda fact: fact[1], reverse=True)
            if higher[1] != lower[1]:
                difference = formatar_valor(higher[1] - lower[1], higher[2])
                parts.append(f'diferença de {label}: {difference} a mais para {higher[0]}')
    for card in cards:
        if card.get('merchant'):
            image = ' com foto' if card.get('image_url') else ''
            parts.append(f'{card["merchant"]}: {card["model"]} {formatar_reais(card["price_brl"])}{image}')
    if action.get('retail_links'):
        parts.append('lojas com link: ' + ', '.join(link['merchant'] for link in action['retail_links']))
    return '; '.join(parts)


MEASUREMENT = re.compile(
    r'(?<!\w)(?:R\$\s*\d[\d.,]*|\d+(?:[.,]\d+)?\s+(?:polegadas|GHz|MHz|GB|MB|KB|TB|mm|cm)|(?<!Pico\s)\d+(?:[.,]\d+)?\s+W|\b(?:720p|1080p|1440p|2160p|4K)\b)(?!\w)',
    re.IGNORECASE,
)
REFERENCE = re.compile(r'\bzref(\d+)\b', re.IGNORECASE)
REFERENCE_LIKE = re.compile(r'\bzref\w*\b', re.IGNORECASE)


def mapear_valores_para_referencias(context, atomic_actions=False, typed_actions=False, rich_catalog=False):
    """Cria referências que só podem apontar para valores fornecidos pela ferramenta."""
    if atomic_actions:
        action = re.match(r'^Ação: ([a-z_]+)', context)
        if action:
            name = action.group(1)
            subtype = ''
            if typed_actions and name in ('diagnose_symptom', 'diagnose_error', 'compare_gpu_clearance', 'search_retail', 'explain_component'):
                field = {'diagnose_symptom': 'kind', 'diagnose_error': 'códigos',
                         'compare_gpu_clearance': 'cabe', 'search_retail': 'status_varejo',
                         'explain_component': 'category'}[name]
                value = re.search(rf'(?:^|; ){field}: ([^;]+)', context)
                if value:
                    subtype = '_' + re.sub(r'[^a-z_]+', '_', value.group(1).casefold()).strip('_')
            if typed_actions and name == 'catalog_facts':
                if 'sem dado' in context:
                    subtype = '_lacuna'
                else:
                    labels = {label for _, label, _ in CAMPOS_DO_CATALOGO.values()}
                    present_fields = sum(1 for part in context.split('; ') if part.partition(': ')[0] in labels)
                    subtype = '_multi' if present_fields >= 2 else '_confirmado'
            if typed_actions and name == 'compare_catalog':
                if 'sem dado' in context:
                    blocos = context.split('; modelo: ')
                    subtype = '_lacuna_esq' if (len(blocos) >= 2 and 'sem dado' in blocos[1]) else '_lacuna_dir'
                elif 'diferença de ' in context:
                    subtype = '_diferenca'
                else:
                    labels = {label for _, label, _ in CAMPOS_DO_CATALOGO.values()}
                    field_vals = {}
                    for part in context.split('; '):
                        k, sep, v = part.partition(': ')
                        if sep and k in labels:
                            field_vals.setdefault(k, []).append(v)
                    if field_vals and all(len(vs) == 2 and vs[0] == vs[1] for vs in field_vals.values()):
                        subtype = '_iguais'
                    else:
                        subtype = '_geral'
            if typed_actions and name == 'describe_goal':
                has_res = '; resolution: ' in context
                has_mon_false = '; includes_monitor: False' in context
                has_mon_true = '; includes_monitor: True' in context
                mon_tag = '_sopc' if has_mon_false else '_common' if has_mon_true else ''
                res_tag = '_res' if has_res else ''
                subtype = (res_tag + mon_tag) or '_base'
            if typed_actions and name == 'suggest_category' and '; teto: ' in context:
                subtype = '_teto'
            if typed_actions and name == 'compare_purchase':
                has_sobra = 'sobram ' in context
                has_excesso = 'ultrapassa o teto' in context
                if has_sobra and has_excesso:
                    subtype = '_ofertas_misto'
                elif has_sobra:
                    subtype = '_ofertas_dentro'
                elif has_excesso:
                    subtype = '_ofertas_acima'
                else:
                    subtype = '_sem_ofertas'
            context = f'Ação: zaction_{name}{subtype}' + context[action.end():]
    if rich_catalog:
        candidates = []
        is_compare = 'zaction_compare_catalog' in context
        labels = {label for _, label, _ in CAMPOS_DO_CATALOGO.values()}
        for part in context.split('; '):
            label, _, value = part.partition(': ')
            if label == 'modelo':
                model, separator, variant = value.rpartition(' (')
                if is_compare:
                    candidates.append(model if separator else value)
                else:
                    candidates.extend((model, variant.removesuffix(')')) if separator else (value,))
            elif label in ('fonte', 'known') or (label in labels and value != 'sem dado'):
                candidates.append(value)
            elif label.startswith('diferença de '):
                for match in MEASUREMENT.finditer(value):
                    candidates.append(match.group().rstrip('.,'))
    else:
        candidates = []
        if 'zaction_search_retail_offers' in context:
            m_shops = re.search(r'(?:^|; )lojas consultadas: ([^;]+)', context)
            if m_shops:
                candidates.append(m_shops.group(1))
        candidates.extend(match.group().rstrip('.,') for match in MEASUREMENT.finditer(context))
        if 'zaction_compare_purchase_ofertas' in context:
            for part in context.split('; '):
                label, sep, val = part.partition(': ')
                if sep and ('(sobram ' in val or '(ultrapassa o teto' in val):
                    candidates.append(label)
    values = {}
    for value in candidates:
        if value.casefold() not in (existing.casefold() for existing in values.values()):
            values[f'zref{len(values)}'] = value
    mapping = '; '.join(f'{key} = {value}' for key, value in values.items())
    return (f'{context}; referências: {mapping}' if mapping else context), values


def codificar_referencias_de_valores(text, values, rich_catalog=False):
    """Ensina o modelo a mencionar um valor conferido apontando para sua referência."""
    references = {value.casefold(): key for key, value in values.items()}

    def substituir_por_referencia(match):
        value = match.group().rstrip('.,')
        return references.get(value.casefold(), value) + match.group()[len(value):]

    has_text_refs = any(not MEASUREMENT.fullmatch(v) for v in values.values())
    if (rich_catalog or has_text_refs) and references:
        options = sorted(references, key=len, reverse=True)
        literals = re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, options)) + r')(?!\w)',
                              flags=re.IGNORECASE)
        return literals.sub(substituir_por_referencia, text)
    return MEASUREMENT.sub(substituir_por_referencia, text)


def restaurar_valores_referenciados(text, values, strict=False, require_all=False):
    """Troca referências por valores exatos. Uma referência desconhecida invalida a saída."""
    if re.search(r'\bzaction_', text, re.IGNORECASE) or any(
        match.group().lower() not in values for match in REFERENCE_LIKE.finditer(text)
    ):
        return ''
    answer = REFERENCE.sub(lambda match: values[match.group().lower()], text)
    allowed = {value.casefold() for value in values.values()}
    for value in values.values():
        for match in MEASUREMENT.finditer(value):
            allowed.add(match.group().rstrip('.,').casefold())
    present = {match.group().rstrip('.,').casefold() for match in MEASUREMENT.finditer(answer)}
    if (strict and not present <= allowed) or (require_all and not allowed <= present):
        return ''
    return re.sub(r'\s+([.,;!?])', r'\1', answer)
