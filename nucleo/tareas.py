# -*- coding: utf-8 -*-
"""Tareas en segundo plano de las herramientas del expediente (resumen del juicio, ordenar,
comparar, rellenar una plantilla). Una cada vez: todas usan el modelo local y el ordenador
no da para dos a la vez. La interfaz pregunta cómo van y puede cancelarlas."""
import threading
import time
import traceback
import uuid

NOMBRES = {"resumen": "Resumen", "ordenar": "Ordenando los documentos", "comparar": "Comparando",
           "rellenar": "Rellenando la plantilla"}


class Cancelada(Exception):
    pass


class Tarea:
    def __init__(self, tipo, proyecto, nombre, datos=None):
        self.id = uuid.uuid4().hex[:12]
        self.tipo, self.proyecto, self.nombre = tipo, proyecto, nombre
        self.datos = datos or {}
        self.fase, self.progreso, self.mensaje, self.error, self.resultado = "trabajando", 0.0, "Empezando…", None, None
        self.empezado, self.terminado = time.time(), None
        self._cancelar = False

    def paso(self, progreso, mensaje=None):
        self.comprobar()
        self.progreso = round(max(0.0, min(0.99, progreso)), 3)
        if mensaje:
            self.mensaje = mensaje

    def comprobar(self):
        if self._cancelar:
            raise Cancelada()

    def cancelar(self):
        self._cancelar = True

    def como_dict(self):
        return {"id": self.id, "tipo": self.tipo, "proyecto": self.proyecto, "nombre": self.nombre, "datos": self.datos,
                "fase": self.fase, "progreso": self.progreso, "mensaje": self.mensaje, "error": self.error,
                "resultado": self.resultado, "empezado": self.empezado, "terminado": self.terminado}


_TAREAS = {}
_CERROJO = threading.Lock()


class Ocupado(Exception):
    pass


def en_marcha():
    return next((t for t in _TAREAS.values() if t.fase == "trabajando"), None)


def lanzar(tipo, proyecto, nombre, funcion, datos=None):
    """funcion(tarea) hace el trabajo y devuelve el resultado (algo que se pueda pasar a JSON)."""
    with _CERROJO:
        actual = en_marcha()
        if actual:
            raise Ocupado("Ya hay una tarea en marcha (%s). Espera a que termine o cancélala." % actual.nombre)
        t = Tarea(tipo, proyecto, nombre, datos)
        _TAREAS[t.id] = t
        # se guardan pocas: las terminadas más antiguas se olvidan
        viejas = sorted((x for x in _TAREAS.values() if x.fase != "trabajando"), key=lambda x: x.empezado)
        for x in viejas[:-30]:
            _TAREAS.pop(x.id, None)

    def correr():
        try:
            t.resultado = funcion(t)
            t.fase, t.progreso, t.mensaje = "hecho", 1.0, "Listo."
        except Cancelada:
            t.fase, t.mensaje = "cancelado", "Cancelado."
        except Exception as e:  # noqa
            traceback.print_exc()
            t.fase, t.error, t.mensaje = "error", str(e)[:400], "No se ha podido terminar."
        t.terminado = time.time()

    threading.Thread(target=correr, daemon=True, name="tarea-" + tipo).start()
    return t


def obtener(tid):
    return _TAREAS.get(tid)


def ultima(proyecto, tipo=None):
    xs = [t for t in _TAREAS.values() if t.proyecto == proyecto and (tipo is None or t.tipo == tipo)]
    return max(xs, key=lambda t: t.empezado) if xs else None


def cancelar(tid):
    t = _TAREAS.get(tid)
    if t:
        t.cancelar()
    return t
