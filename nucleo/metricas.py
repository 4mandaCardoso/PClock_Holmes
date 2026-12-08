"""Registra latências do chat, sem guardar o texto das mensagens."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from math import ceil
from statistics import median
from threading import Lock
from time import perf_counter


MEDICAO = ContextVar("medicao_chat", default=None)
_modelos_usados = set()
_lock = Lock()


@contextmanager
def fase(nome, motor=None):
    medicao = MEDICAO.get()
    inicio = perf_counter()
    if medicao is not None and motor:
        with _lock:
            medicao["motores"][motor] = "aquecido" if motor in _modelos_usados else "frio"
            _modelos_usados.add(motor)
    try:
        yield
    finally:
        if medicao is not None:
            medicao["intervalos"].append((nome, inicio, perf_counter()))


def medir(nome):
    def decorar(funcao):
        @wraps(funcao)
        def medida(*args, **kwargs):
            with fase(nome):
                return funcao(*args, **kwargs)
        return medida
    return decorar


def informar_ollama(modelo, carga_ns):
    medicao = MEDICAO.get()
    if medicao is not None and isinstance(carga_ns, int):
        # Registra o carregamento observado no payload do Ollama.
        medicao["motores"][modelo] = "frio" if carga_ns >= 1_000_000_000 else "aquecido"


def tempos_ms(medicao):
    intervalos = medicao["intervalos"]
    pontos = sorted({ponto for _, inicio, fim in intervalos for ponto in (inicio, fim)})
    tempos = {etapa: 0.0 for etapa in ("interpretacao", "inferencia", "externo")}
    for a, b in zip(pontos, pontos[1:]):
        ativas = {fase for fase, inicio, fim in intervalos if inicio <= a and b <= fim}
        etapa = next((etapa for etapa in ("externo", "inferencia", "interpretacao") if etapa in ativas), None)
        if etapa:
            tempos[etapa] += (b - a) * 1000
    return {etapa: round(valor, 2) for etapa, valor in tempos.items()}


def resumir_latencias(amostras):
    grupos = {}
    for registro in amostras:
        for motor, temperatura in (registro["motores"] or {"regras": "sem_modelo"}).items():
            grupos.setdefault((motor, temperatura), []).append(registro["tempos_ms"])
    return [
        {"motor": motor, "perfil": perfil, "amostras": len(linhas), "latencias_ms": {
            fase: {"p50": round(median(valores), 2), "p95": round(valores[ceil(len(valores) * .95) - 1], 2)}
            for fase in linhas[0]
            if (valores := sorted(linha[fase] for linha in linhas))
        }}
        for (motor, perfil), linhas in sorted(grupos.items())
    ]
