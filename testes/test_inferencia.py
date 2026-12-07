import torch

from nucleo.inferencia import ALLOWED, ModeloLocalDeAcao
from nucleo.modelo import TransformerCausal, herdar_pesos
from nucleo.tokenizador import TokenizadorBPE


def test_tokenizer_can_preserve_a_registered_source_url():
    url = 'https://example.org/Specs/Controller'
    tokenizer = TokenizadorBPE().treinar([f'fonte: {url}'], target_size=32)
    token = url + '</w>'
    tokenizer.vocab.setdefault(token, len(tokenizer.vocab))
    tokenizer = TokenizadorBPE(tokenizer.vocab, tokenizer.merges)

    ids = tokenizer.codificar(f'fonte: {url}')

    assert ids[-1] == tokenizer.vocab[token]
    assert tokenizer.decodificar(ids) == f'fonte: {url}'


def test_control_tokens_stay_atomic_next_to_punctuation():
    tokenizer = TokenizadorBPE().treinar(['ação: zaction_compare_gpu; zref0.'], target_size=32)
    for marker in ('zaction_compare_gpu', 'zref0'):
        tokenizer.vocab.setdefault(marker + '</w>', len(tokenizer.vocab))
    tokenizer = TokenizadorBPE(tokenizer.vocab, tokenizer.merges)

    ids = tokenizer.codificar('Ação: zaction_compare_gpu; zref0.')

    assert ids.count(tokenizer.vocab['zaction_compare_gpu</w>']) == 1
    assert ids.count(tokenizer.vocab['zref0</w>']) == 1


def test_local_model_scores_only_allowed_actions(tmp_path):
    text = "teste ação: "
    tokenizer = TokenizadorBPE().treinar([text + action for action in ALLOWED] * 3, 256)
    cfg = {"dim": 16, "heads": 4, "layers": 1, "context": 64}
    model = TransformerCausal(len(tokenizer.vocab), **cfg)
    path = tmp_path / "test.pt"
    torch.save(
        {
            "model": model.state_dict(),
            "config": cfg,
            "tokenizer": {"vocab": tokenizer.vocab, "merges": tokenizer.merges},
        },
        path,
    )
    scorer = ModeloLocalDeAcao(path)
    result = scorer.pontuar("teste")
    assert result["status"] == "experimental"
    assert result["action"] in ALLOWED
    assert set(result["scores"]) == set(ALLOWED)
    assert scorer.pontuar("🙂")["status"] == "fallback"


def test_wider_feed_forward_preserves_the_original_predictions():
    agente_de_referencia = TransformerCausal(21, dim=16, heads=4, layers=2, context=8).eval()
    expanded = TransformerCausal(21, dim=16, heads=4, layers=4, context=8, ff_dim=128).eval()
    herdar_pesos(expanded, agente_de_referencia.state_dict())
    inputs = torch.tensor([[1, 2, 3, 4], [4, 2, 6, 7]])
    with torch.no_grad():
        torch.testing.assert_close(expanded(inputs), agente_de_referencia(inputs))
    assert sum(p.numel() for p in expanded.parameters()) > sum(p.numel() for p in agente_de_referencia.parameters())
