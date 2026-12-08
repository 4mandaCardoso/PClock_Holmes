"""Compõe comparações usando somente fatos recuperados do catálogo."""
from decimal import Decimal


def formatar_valor(value, unit):
    """Exibe uma quantidade sem misturar separador decimal e unidade."""
    if isinstance(value, Decimal):
        display = format(value.normalize(), 'f').replace('.', ',')
    elif isinstance(value, float):
        display = str(value).replace('.', ',')
    else:
        display = str(value)
    return f'{display} {unit}' if unit else display


def comparar_evidencias(products, fields, labels, alternatives, lacunas=None):
    """Gera conclusões sobre atributos comparáveis e marca lacunas por produto."""
    differences = []
    shared = []
    sources = {}
    pending = list(dict.fromkeys(fields))
    while pending:
        field = pending.pop(0)
        group = next((group for group in alternatives if field in group), (field,))
        keys = [key for key in group if key == field or key in pending]
        pending = [key for key in pending if key not in keys]
        _, label, _ = labels[field]
        if len(keys) > 1 and 'ram_gb' in keys and any(product['kind'] != 'microcontroller' for product in products):
            label = 'memória RAM'
        facts = []
        missing = []
        for product in products:
            key = next((key for key in keys if product.get(key) is not None), None)
            if key is None or product.get('verification') != 'verified' or not product.get('source_url'):
                missing.append(product['model'])
                if lacunas is not None:
                    lacunas.setdefault(product['id'], []).extend(keys)
                continue
            facts.append((product['model'], product[key], labels[key][2]))
            sources.setdefault(product['source_url'], []).append(product['model'])

        if not facts:
            differences.append(f'Não encontrei {label} verificável para esses modelos.')
            continue
        heading = label[0].upper() + label[1:]
        values = ' · '.join(f'{name}: {formatar_valor(value, unit)}' for name, value, unit in facts)
        if missing:
            differences.append(f'{heading}: {values}. Falta confirmar esse dado para ' + ' e '.join(missing) + '.')
            continue
        if all(fact[1:] == facts[0][1:] for fact in facts):
            shared.append(f'{label}: {formatar_valor(*facts[0][1:])}')
            continue
        difference_line = f'{heading}: {values}.'
        if (len(facts) == 2 and facts[0][2] and facts[0][2] == facts[1][2]
                and all(isinstance(value, (int, float)) for _, value, _ in facts)):
            larger, smaller = sorted(facts, key=lambda row: row[1], reverse=True)
            difference = Decimal(str(larger[1])) - Decimal(str(smaller[1]))
            quantity = formatar_valor(format(difference.normalize(), 'f'), larger[2]).replace('.', ',')
            difference_line += f' {larger[0]} tem {quantity} a mais nesse critério.'
        differences.append(difference_line)

    if shared:
        names = ', '.join(product['model'] for product in products[:-1]) + ' e ' + products[-1]['model']
        differences.append(f'{names} têm em comum ' + '; '.join(shared) + '.')

    if sources:
        citations = []
        for url, names in sources.items():
            unique_names = ', '.join(dict.fromkeys(names))
            citations.append(f'{unique_names}: {url}')
        differences.append('Fontes oficiais:\n' + '\n'.join(citations))
    return '\n\n'.join(differences)
