"""Confere que o adaptador recusa anúncios incompletos ou incompatíveis."""
from nucleo.varejo import extrair_oferta_kabum


def test_kabum_requires_sku_stock_currency_and_omits_an_invalid_photo():
    product = {
        'sku': '123', 'name': 'Memória para desktop DDR4 16GB',
        'image': 'https://images.kabum.com.br/produtos/fotos/123/item.jpg',
        'offers': {'url': 'https://www.kabum.com.br/produto/123/item', 'price': 459.9,
                   'availability': 'https://schema.org/InStock', 'priceCurrency': 'BRL'},
    }
    item = extrair_oferta_kabum(product, '123', 'ram', 'DDR4')
    assert item['price_brl'] == '459.9'
    assert extrair_oferta_kabum(product, '321', 'ram', 'DDR4') is None
    assert extrair_oferta_kabum(product, '123', 'ram', 'DDR5') is None
    assert extrair_oferta_kabum(product | {'image': 'https://example.invalid/item.jpg'}, '123', 'ram', 'DDR4')['image_url'] is None
    for field, value in [('availability', 'https://schema.org/OutOfStock'), ('priceCurrency', 'USD')]:
        assert extrair_oferta_kabum(product | {'offers': product['offers'] | {field: value}}, '123', 'ram', 'DDR4') is None
def test_photo_metadata_cannot_advertise_another_memory_generation():
    from nucleo.varejo import foto_coerente_com_memoria

    assert not foto_coerente_com_memoria('https://images.example/ram-ddr3.jpg', 'Memória DDR4', 'ram')
    assert foto_coerente_com_memoria('https://images.example/ram-ddr4.jpg', 'Memória DDR4', 'ram')
