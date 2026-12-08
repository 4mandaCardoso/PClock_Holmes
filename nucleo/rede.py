"""Limita o tempo da requisição mesmo quando um provedor externo não responde."""
from concurrent.futures import ThreadPoolExecutor, wait
from threading import BoundedSemaphore


_workers = ThreadPoolExecutor(max_workers=12, thread_name_prefix="pclock-rede")
_slots = BoundedSemaphore(12)


def consultar_em_paralelo(tarefas, timeout):
    futures = {}
    for chave, tarefa in tarefas.items():
        if _slots.acquire(blocking=False):
            future = _workers.submit(tarefa)
            future.add_done_callback(lambda _: _slots.release())
            futures[future] = chave
    if not futures:
        return {}
    concluidas, pendentes = wait(futures, timeout=max(0, timeout))
    for future in pendentes:
        future.cancel()
    resultados = {}
    for future in concluidas:
        try:
            resultados[futures[future]] = future.result()
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return resultados
