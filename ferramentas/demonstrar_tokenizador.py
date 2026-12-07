from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nucleo.tokenizador import TokenizadorBPE

t = TokenizadorBPE.carregar(Path(__file__).resolve().parents[1] / "artefatos/tokenizer.json")
s = "Uma GPU precisa caber no gabinete."
print(s)
print(t.codificar(s))
print(t.decodificar(t.codificar(s)))
