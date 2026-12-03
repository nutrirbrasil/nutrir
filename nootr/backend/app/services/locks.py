"""
Um pedido de IA de cada vez por pessoa.

Os limites diários são conferidos antes da chamada de IA e só contados depois:
sem essa trava, vários pedidos disparados ao mesmo tempo passavam todos pela
conferência. Vale pra um processo só (como a API roda hoje). Com mais de um
processo, essa contagem precisa ir pro banco.
"""
import threading
from contextlib import contextmanager

from fastapi import HTTPException

_guard = threading.Lock()
_busy: set[tuple[str, str]] = set()


@contextmanager
def one_at_a_time(user_id: str, scope: str):
    key = (user_id, scope)
    with _guard:
        if key in _busy:
            raise HTTPException(status_code=429, detail="Ainda estou no seu pedido anterior. Aguarde um instante.")
        _busy.add(key)
    try:
        yield
    finally:
        with _guard:
            _busy.discard(key)
