# -*- coding: utf-8 -*-
"""Dónde dejan sus resultados las herramientas del expediente (ordenar, comparar, rellenar):
junto a los documentos del expediente, en una carpeta con su nombre, o en la carpeta de resultados
que se haya elegido para el expediente. Los originales nunca se tocan."""
import os

import rutas
import trabajos
import word

# carpetas que crea la aplicación junto a los originales: no son documentos del cliente
PROPIAS = ("seudonimizados", "transcripciones", "ordenados", "comparaciones", "rellenados")


def es_propia(nombre):
    n = (nombre or "").strip().lower()
    return any(n == p or n.startswith(p + " (") for p in PROPIAS)


def base(proyecto, archivos):
    modo = trabajos.modo_guardar(proyecto)
    if modo.get("modo") == "carpeta":
        return modo["base"]
    dirs = [os.path.dirname(a["ruta"]) for a in archivos if a.get("ruta")]
    try:
        comun = os.path.commonpath(dirs) if dirs else None
    except ValueError:                  # documentos en discos distintos (Windows)
        comun = dirs[0] if dirs else None
    return comun or modo["base"]


def carpeta(proyecto, archivos, nombre, nueva=False):
    """La carpeta «nombre» del expediente, creada. Con «nueva», si ya existe se usa «nombre (2)», «nombre (3)»…"""
    candidatas = [base(proyecto, archivos), trabajos.modo_guardar(proyecto)["base"]]
    for b in candidatas:
        try:
            c = os.path.join(b, nombre)
            if nueva and os.path.exists(c):
                n = 2
                while os.path.exists(os.path.join(b, "%s (%d)" % (nombre, n))):
                    n += 1
                c = os.path.join(b, "%s (%d)" % (nombre, n))
            os.makedirs(c, exist_ok=True)
            if os.access(c, os.W_OK):
                return c
        except OSError:
            continue
    c = os.path.join(rutas.SALIDAS, word.nombre_valido(proyecto["nombre"]), nombre)
    os.makedirs(c, exist_ok=True)
    return c


def registrar(alm, ruta):
    """Recuerda una carpeta de resultados para poder abrirla después desde la aplicación."""
    xs = list(alm.ajuste("salidas_herramientas", []) or [])
    r = os.path.abspath(ruta)
    if r not in xs:
        xs.append(r)
        alm.poner_ajuste("salidas_herramientas", xs[-500:])


def registradas(alm):
    return list(alm.ajuste("salidas_herramientas", []) or [])
