# -*- coding: utf-8 -*-
"""Texto de los documentos de los expedientes, para las herramientas y para buscar en todos a la vez.

El texto de cada documento (página a página, con OCR si está escaneado) se guarda CIFRADO con la clave
de su expediente, en la carpeta interna de la aplicación: así no hay que volver a leer un PDF escaneado
cada vez, y la búsqueda no deja el texto de los documentos a la vista en el disco. Para buscar se
descifra en memoria. Si se borra el expediente (y con él su clave), ese texto ya no se puede leer.

Un lector en segundo plano va preparando los documentos que faltan, de uno en uno y solo cuando el
ordenador no está seudonimizando ni transcribiendo. Se puede apagar en Ajustes."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unicodedata

import cifrado
import correo
import formatos
import rutas

MAX_MB = 80                     # documentos más grandes no se leen en segundo plano
_MEMORIA = {}                   # (pid, aid) -> (huella, páginas): lo ya descifrado en esta sesión
_CERROJO = threading.Lock()


def _carpeta(pid):
    return os.path.join(rutas.PROYECTOS, str(pid), "textos")


def _huella(a):
    return [round(float(a.get("modificado") or 0), 3), int(a.get("tamano") or 0), a.get("ruta") or ""]


def _indice(pid):
    try:
        with open(os.path.join(_carpeta(pid), "indice.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _guardar_indice(pid, ind):
    os.makedirs(_carpeta(pid), exist_ok=True)
    tmp = os.path.join(_carpeta(pid), "indice.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ind, f)
    os.replace(tmp, os.path.join(_carpeta(pid), "indice.json"))


def al_dia(pid, a):
    return _indice(pid).get(str(a["id"])) == _huella(a)


def leer_original(a, trabajo=None):
    """Páginas de texto de un documento del expediente (PDF y Word por páginas, PowerPoint por diapositivas,
    Excel por hojas; el resto, una sola). Se trabaja sobre una copia temporal: el original no se toca."""
    ruta, ext = a["ruta"], os.path.splitext(a["ruta"])[1].lower()
    if ext == ".eml":
        return [correo.eml_a_texto(ruta)[0]]
    if ext == ".msg":
        return [correo.msg_a_texto(ruta)[0]]
    if ext == ".zip":
        return [correo.chat_de_zip(ruta)[0] or ""]
    if ext in formatos.TEXTO:
        return [formatos.leer_plano(ruta)[0]]
    os.makedirs(trabajo or rutas.TRABAJO, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=trabajo or rutas.TRABAJO) as tmp:
        copia = os.path.join(tmp, "doc" + ext)
        shutil.copy2(ruta, copia)
        r, ext2, _ = formatos.preparar(copia, tmp)
        return formatos.paginas_por_filas(r, ext2)


def paginas(pid, a, trabajo=None):
    """Las páginas de un documento: de la copia cifrada si el archivo no ha cambiado; si no, se lee y se guarda."""
    clave = (pid, a["id"])
    h = _huella(a)
    m = _MEMORIA.get(clave)
    if m and m[0] == h:
        return m[1]
    ind = _indice(pid)
    datos = os.path.join(_carpeta(pid), "%d.bin" % a["id"])
    if ind.get(str(a["id"])) == h and os.path.isfile(datos):
        try:
            with open(datos, "rb") as f:
                pags = json.loads(cifrado.descifrar(pid, f.read()).decode("utf-8"))
            _MEMORIA[clave] = (h, pags)
            return pags
        except Exception:  # noqa  (clave perdida o archivo dañado: se vuelve a leer)
            pass
    pags = [p or "" for p in leer_original(a, trabajo)]
    guardar(pid, a, pags)
    return pags


def guardar(pid, a, pags):
    h = _huella(a)
    try:
        os.makedirs(_carpeta(pid), exist_ok=True)
        datos = os.path.join(_carpeta(pid), "%d.bin" % a["id"])
        with open(datos + ".tmp", "wb") as f:
            f.write(cifrado.cifrar(pid, json.dumps(pags, ensure_ascii=False).encode("utf-8")))
        os.replace(datos + ".tmp", datos)
        with _CERROJO:
            ind = _indice(pid)
            ind[str(a["id"])] = h
            _guardar_indice(pid, ind)
    except Exception:  # noqa  (sin copia guardada se sigue igual: solo se pierde la rapidez)
        pass
    _MEMORIA[(pid, a["id"])] = (h, pags)


def olvidar_todo(alm):
    """Borra los textos guardados de todos los expedientes (Ajustes › Buscar en todos los expedientes)."""
    _MEMORIA.clear()
    n = 0
    for p in alm.proyectos():
        c = _carpeta(p["id"])
        if os.path.isdir(c):
            shutil.rmtree(c, ignore_errors=True)
            n += 1
    return n


# ------------------------------------------------------------------ búsqueda

def plano(s):
    """Minúsculas y sin tildes, letra a letra (misma longitud que el original, para recortar el fragmento)."""
    return "".join(unicodedata.normalize("NFD", c)[0].lower() if c else c for c in (s or ""))


def terminos(consulta):
    """«frases entre comillas» y palabras sueltas (de dos letras o más)."""
    t = consulta or ""
    frases = [plano(x).strip() for x in re.findall(r'"([^"]+)"|«([^»]+)»', t) for x in x if x]
    resto = re.sub(r'"[^"]*"|«[^»]*»', " ", t)
    palabras = [plano(x) for x in re.findall(r"[\wÁÉÍÓÚÜÑáéíóúüñ@.\-/]+", resto)]
    palabras = [p.strip(".-/") for p in palabras if len(p.strip(".-/")) >= 2]
    return [x for x in dict.fromkeys(frases + palabras) if x]


def _fragmento(texto, plano_txt, pos, largo, ancho=110):
    a = max(0, pos - ancho)
    b = min(len(texto), pos + largo + ancho)
    while a > 0 and not texto[a - 1].isspace() and pos - a < ancho + 25:
        a -= 1
    while b < len(texto) and not texto[b].isspace() and b - pos < largo + ancho + 25:
        b += 1
    frag = re.sub(r"\s+", " ", texto[a:b]).strip()
    return ("… " if a > 0 else "") + frag + (" …" if b < len(texto) else "")


def buscar_en(paginas_, terms, maximo=3):
    """(coincidencias, fragmentos [{pagina, texto}]) si TODOS los términos aparecen en el documento."""
    planos = [plano(p) for p in paginas_]
    total = 0
    for t in terms:
        n = sum(p.count(t) for p in planos)
        if not n:
            return 0, []
        total += n
    guia = max(terms, key=len)
    frags = []
    for i, (p, pl) in enumerate(zip(paginas_, planos), 1):
        pos = pl.find(guia)
        if pos >= 0:
            frags.append({"pagina": i, "texto": _fragmento(p, pl, pos, len(guia))})
            if len(frags) >= maximo:
                break
    return total, frags


def buscar(alm, consulta, extras=None, limite=80):
    """Busca en el texto (ya preparado) de los documentos de todos los expedientes, en los nombres de
    archivo y en las transcripciones. extras: [(pid, tipo, nombre, ruta, paginas, rotulos)] que no son documentos."""
    terms = terminos(consulta)
    if not terms:
        return {"terminos": [], "resultados": [], "sin_leer": 0}
    res, sin_leer = [], 0
    for p in alm.proyectos():
        pid = p["id"]
        ind = _indice(pid)
        for a in alm.archivos(pid):
            if not a.get("admitido"):
                continue
            nombre = a.get("rel") or a.get("nombre") or ""
            en_nombre = all(t in plano(nombre) for t in terms)
            pags = None
            if ind.get(str(a["id"])) == _huella(a):
                try:
                    pags = paginas(pid, a)
                except Exception:  # noqa
                    pags = None
            else:
                sin_leer += 1
            n, frags = buscar_en(pags, terms) if pags else (0, [])
            if n or en_nombre:
                res.append({"proyecto": pid, "nombre_proyecto": p["nombre"], "tipo": "documento", "archivo": a["id"],
                            "nombre": nombre, "ruta": a["ruta"], "coincidencias": n + (5 if en_nombre else 0),
                            "fragmentos": frags})
    for pid, tipo, nombre, ruta, pags, rotulos in extras or []:
        n, frags = buscar_en(pags, terms)
        if n:
            for f in frags:
                f["rotulo"] = rotulos[f["pagina"] - 1] if rotulos and f["pagina"] <= len(rotulos) else ""
            nombres = {p["id"]: p["nombre"] for p in alm.proyectos()}
            res.append({"proyecto": pid, "nombre_proyecto": nombres.get(pid, ""), "tipo": tipo, "nombre": nombre, "ruta": ruta,
                        "coincidencias": n, "fragmentos": frags})
    res.sort(key=lambda r: -r["coincidencias"])
    return {"terminos": terms, "resultados": res[:limite], "total": len(res), "sin_leer": sin_leer}


# ------------------------------------------------------------------ lector en segundo plano

class Lector:
    """Prepara, de uno en uno, el texto de los documentos que aún no lo tienen."""

    def __init__(self, alm, ocupado, activado):
        self.alm, self.ocupado, self.activado = alm, ocupado, activado
        self.estado = {"fase": "esperando", "hechos": 0, "total": 0, "actual": None}
        self._despertar = threading.Event()
        self._hilo = None

    def arrancar(self, espera=25):
        if self._hilo:
            return
        self._hilo = threading.Thread(target=self._bucle, args=(espera,), daemon=True, name="lector-textos")
        self._hilo.start()

    def avisar(self):
        self._despertar.set()

    def pendientes(self):
        res = []
        for p in self.alm.proyectos():
            ind = _indice(p["id"])
            for a in self.alm.archivos(p["id"]):
                if a.get("admitido") and ind.get(str(a["id"])) != _huella(a) and (a.get("tamano") or 0) < MAX_MB * 1e6 \
                        and a.get("ruta") and os.path.isfile(a["ruta"]):
                    res.append((p["id"], a))
        return res

    def _bucle(self, espera):
        self._despertar.wait(espera)
        while True:
            self._despertar.clear()
            try:
                if not self.activado():
                    self.estado.update(fase="apagado", actual=None)
                else:
                    pend = self.pendientes()
                    total = sum(1 for p in self.alm.proyectos() for a in self.alm.archivos(p["id"]) if a.get("admitido"))
                    self.estado.update(total=total, hechos=total - len(pend))
                    for pid, a in pend:
                        while self.ocupado():
                            self.estado.update(fase="en_pausa", actual=None)
                            time.sleep(5)
                        if not self.activado():
                            break
                        self.estado.update(fase="leyendo", actual=a.get("rel") or a.get("nombre"))
                        try:
                            if self.alm.archivo(pid, a["id"]) and not al_dia(pid, a):
                                paginas(pid, a)
                        except Exception:  # noqa  (un documento que no se puede leer se salta; se reintenta otro día)
                            guardar(pid, a, [])
                        self.estado["hechos"] += 1
                        time.sleep(0.4)
                    self.estado.update(fase="al_dia" if self.activado() else "apagado", actual=None)
            except Exception:  # noqa
                self.estado.update(fase="esperando", actual=None)
            self._despertar.wait(120)
