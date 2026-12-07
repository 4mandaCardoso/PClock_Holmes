from nucleo.compatibilidade import verificar_compatibilidade, buscar_montagens, montagens_exaustivas
from nucleo.catalogo import carregar_catalogo


def test_gpu_320_rejected_by_300_case():
    items = carregar_catalogo(True)
    a = {x["id"]: x for x in items}
    r = verificar_compatibilidade([a["test-gpu-320mm"], a["test-case-300mm"]])
    assert r["status"] == "incompatible"
    assert "320 mm excede limite de 300 mm" in r["checks"][0]["message"]


def test_dfs_equals_exhaustive():
    items = carregar_catalogo(True)
    a = {x["id"]: x for x in items}
    good = dict(a["test-board-am5"], id="test-board-lga1700", socket="LGA1700")
    domains = [[a["test-cpu-lga1700"]], [a["test-board-am5"], good]]
    got = buscar_montagens(domains)
    full = montagens_exaustivas(domains)
    assert {tuple(p["id"] for p in x) for x in got["solutions"]} == {
        tuple(p["id"] for p in x) for x in full
    }
    assert got["pruned"]
