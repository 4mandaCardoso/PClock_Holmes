"""Compara preços em reais informados no caso, sem converter moedas ou inventar ofertas."""
import re
from decimal import Decimal


DEVICE_TERMS = {
    'computador': r'\b(?:pc|computador|desktop|setup)\b',
    'notebook': r'\b(?:notebook|laptop)\b',
    'celular': r'\b(?:celular|smartphone|telefone)\b',
    'console': r'\b(?:console|videogame)\b',
}
PRICE = r'(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?'
OFFER = re.compile(
    rf'^\s*(?:[-•]\s*)?(?P<model>[\w][\w .+()/\-]{{0,74}}?)\s+por\s+'
    rf'R\$\s*(?P<price>{PRICE})\s*$', re.IGNORECASE
)


def formatar_reais(amount):
    """Formata centavos e separadores com a convenção brasileira."""
    return 'R$ ' + format(Decimal(amount), ',.2f').translate(str.maketrans(',.', '.,'))


def ler_ofertas(text):
    """Aceita uma oferta por linha ou ponto e vírgula, no formato Modelo por R$ valor."""
    offers = {}
    for line in re.split(r'[;\n]', text):
        match = OFFER.fullmatch(line)
        if not match:
            continue
        price = Decimal(match['price'].replace('.', '').replace(',', '.'))
        if 0 < price <= 10_000_000:
            name = match['model'].strip()
            offers[name.casefold()] = {'model': name, 'price': str(price)}
    return offers


def comparar_ofertas(offers, budget):
    """Compara somente o custo declarado. Sem teto, ainda ordena os valores."""
    ordered = sorted(offers, key=lambda offer: (Decimal(offer['price']), offer['model'].casefold()))
    if not ordered:
        return []
    result = []
    for offer in ordered:
        price = Decimal(offer['price'])
        status = ''
        if budget:
            difference = Decimal(budget) - price
            status = (
                f' (sobram {formatar_reais(difference)})' if difference >= 0
                else f' (ultrapassa o teto em {formatar_reais(-difference)})'
            )
        result.append(f'• {offer["model"]}: {formatar_reais(price)}{status}')
    return result
