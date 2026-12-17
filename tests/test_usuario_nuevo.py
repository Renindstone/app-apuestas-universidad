"""«Mis apuestas» hace dos peticiones a la vez: la primera visita de una cuenta crea su fila dos veces. Necesita PostgreSQL."""

import threading
import time
from uuid import uuid4

from sqlalchemy.orm import Session

from apuestas.db.session import get_engine
from apuestas.services import tracker


def test_dos_peticiones_a_la_vez_de_una_cuenta_nueva():
    nombre, ids, fallos = f"prueba-{uuid4().hex[:12]}", [], []

    def segunda():
        try:
            with Session(get_engine()) as s:
                ids.append(tracker.get_or_create_user(s, nombre).id)
                s.commit()
        except Exception as e:  # noqa: BLE001
            fallos.append(type(e).__name__)

    with Session(get_engine()) as s:
        primera = tracker.get_or_create_user(s, nombre)
        hilo = threading.Thread(target=segunda)
        hilo.start()
        time.sleep(0.5)  # la segunda ya no la encontró y espera para insertarla
        s.commit()
        hilo.join(10)
        assert (fallos, ids) == ([], [primera.id])
        s.delete(primera)
        s.commit()
