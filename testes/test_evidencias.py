import json
from nucleo.catalogo import carregar_catalogo, ROOT
from nucleo.agente import Agente


def test_verified_evidence_matches_catalog():
    products = {p["id"]: p for p in carregar_catalogo()}
    evidence = json.loads((ROOT / "dados/evidencias.json").read_text(encoding="utf-8"))
    for entry in evidence:
        assert entry["product_id"] in products
        assert products[entry["product_id"]].get(entry["field"]) == entry["value"]
        assert entry["url"] and entry["accessed_at"] and entry["status"]


def test_chat_flags_missing_gpu_measurement_and_cites_source():
    agent = Agente()
    state = {
        "selected_id": "gpu-nvidia-rtx-4070-reference",
        "cart": ["case-cooler-master-q300l-v2"],
    }
    answer, _ = agent.executar_acao(agent.escolher_acao("ela cabe?", state), state, "ela cabe?")
    assert "insufficient" in answer and "ausente" in answer and "https://" in answer


def test_bios_condition_is_reported_without_claiming_installed_version():
    agent = Agente()
    state = {
        "selected_id": "cpu-intel-i5-14600k",
        "cart": ["mb-asus-prime-b760m-a-wifi-d4"],
    }
    answer, _ = agent.executar_acao(agent.escolher_acao("é compatível?", state), state, "é compatível?")
    assert (
        "1205" in answer and "versão instalada ainda precisa ser verificada" in answer
    )
