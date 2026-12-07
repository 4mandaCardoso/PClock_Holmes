import torch
from torch import nn


class TransformerCausal(nn.Module):
    """Modelo decoder-only: transforma IDs anteriores em escores do próximo token."""
    def __init__(self, vocab_size, dim=96, heads=4, layers=2, context=64, dropout=0.1, ff_dim=None):
        super().__init__()
        self.context = context
        # Cada token e cada posição recebem vetores treináveis de dimensão `dim`.
        self.token_embedding = nn.Embedding(vocab_size, dim)
        self.position_embedding = nn.Embedding(context, dim)
        # O bloco genérico só se torna causal com a máscara passada em forward.
        block = nn.TransformerEncoderLayer(
            dim,
            heads,
            ff_dim if ff_dim is not None else dim * 4,
            dropout,
            batch_first=True,
            norm_first=True,
            activation="gelu",
        )
        self.blocks = nn.TransformerEncoder(block, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)
        self.output = nn.Linear(dim, vocab_size, bias=False)

    def forward(self, ids):
        """Recebe [lote, contexto] e devolve [lote, contexto, vocabulário]."""
        _, length = ids.shape
        if length > self.context:
            raise ValueError(f"{length} tokens excedem contexto {self.context}")
        pos = torch.arange(length, device=ids.device)
        x = self.token_embedding(ids) + self.position_embedding(pos)
        # True acima da diagonal impede acesso a posições futuras.
        mask = torch.triu(
            torch.ones(length, length, device=ids.device, dtype=torch.bool), diagonal=1
        )
        return self.output(self.norm(self.blocks(x, mask=mask, is_causal=True)))


def herdar_pesos(model, original):
    """Amplia parâmetros preservando os pesos anteriores e a saída inicial da FFN."""
    weights = model.state_dict()
    if not set(original) <= set(weights):
        raise ValueError("O checkpoint não corresponde aos blocos do modelo de destino.")
    new_blocks = set(weights) - set(original)
    if any(not name.startswith("blocks.layers.") for name in new_blocks):
        raise ValueError("O modelo de destino adicionou parâmetros fora dos blocos.")
    for name in new_blocks:
        if name.endswith((".self_attn.out_proj.weight", ".self_attn.out_proj.bias",
                          ".linear2.weight", ".linear2.bias")):
            # No bloco pré-normalizado, zerar as saídas deixa apenas o caminho residual.
            weights[name].zero_()
    for name, tensor in original.items():
        target = weights[name]
        if target.shape == tensor.shape:
            target.copy_(tensor)
        elif target.ndim != tensor.ndim or any(new < old for new, old in zip(target.shape, tensor.shape)):
            raise ValueError(f"Não foi possível ampliar {name}.")
        elif name in ("token_embedding.weight", "output.weight", "position_embedding.weight") or name.endswith(
            (".linear1.weight", ".linear1.bias")
        ):
            target[:tensor.shape[0]].copy_(tensor)
        elif name.endswith(".linear2.weight"):
            # A contribuição dos neurônios novos começa em zero e aprende no treino.
            target.zero_()
            target[:, :tensor.shape[1]].copy_(tensor)
        else:
            raise ValueError(f"Não foi possível ampliar {name}.")
    model.load_state_dict(weights)
