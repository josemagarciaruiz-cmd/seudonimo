# -*- coding: utf-8 -*-
"""Comparar dos versiones de un documento (el contrato firmado y el anexo, el borrador de la carta y la
carta definitiva…). Las diferencias las calcula el programa, palabra a palabra, sin IA: lo que se ha
quitado y lo que se ha añadido es exacto. El modelo local solo explica en una frase los cambios que
más pesan (fechas, cuantías, causas, plazos)."""
import difflib
import os
import re
import time

import proveedores
import salidas
import textos
import word

MAX_EXPLICAR = 24
CONTEXTO = 10              # palabras de alrededor que se enseñan con cada cambio

ESQUEMA = {"type": "object", "properties": {"cambios": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "importancia": {"type": "string", "enum": ["alta", "media", "baja"]},
    "explicacion": {"type": "string"}}, "required": ["n", "importancia", "explicacion"]}}}, "required": ["cambios"]}

PROMPT = """Eres un graduado social español. Te paso los cambios entre dos versiones de un documento («%s» → «%s»). Cada cambio dice el texto de alrededor, lo que se QUITA y lo que se AÑADE.
Para cada cambio, di en una frase de 25 palabras como mucho qué cambia y, si importa, por qué (fecha, cuantía, causa, plazo, obligación, firma…), y su importancia: alta (cambia derechos, cuantías, fechas, causas o plazos), media (cambia el sentido de una frase) o baja (redacción, erratas, formato).
Usa solo lo que está en el cambio: no inventes ni valores quién tiene razón. Devuelve solo el JSON."""


def _palabras(texto):
    return re.findall(r"\S+", texto or "")


def _parrafos(paginas):
    res = []
    for p in paginas:
        for linea in (p or "").split("\n"):
            linea = linea.strip()
            if linea:
                res.append(linea)
    return res


def diferencias(paginas_a, paginas_b):
    """[(«=»|«-»|«+», texto)] palabra a palabra, primero por párrafos y dentro de cada párrafo cambiado por palabras."""
    pa, pb = _parrafos(paginas_a), _parrafos(paginas_b)
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    sm = difflib.SequenceMatcher(None, [norm(x) for x in pa], [norm(x) for x in pb], autojunk=False)
    trozos = []

    def poner(tipo, palabras):
        if not palabras:
            return
        if trozos and trozos[-1][0] == tipo:
            trozos[-1] = (tipo, trozos[-1][1] + palabras)
        else:
            trozos.append((tipo, list(palabras)))

    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for x in pa[i1:i2]:
                poner("=", _palabras(x) + ["\n"])
            continue
        wa = [w for x in pa[i1:i2] for w in _palabras(x) + ["\n"]]
        wb = [w for x in pb[j1:j2] for w in _palabras(x) + ["\n"]]
        sw = difflib.SequenceMatcher(None, [w.strip(".,;:«»\"'()").lower() for w in wa],
                                     [w.strip(".,;:«»\"'()").lower() for w in wb], autojunk=False)
        for op2, a1, a2, b1, b2 in sw.get_opcodes():
            if op2 == "equal":
                poner("=", wb[b1:b2])
            else:
                poner("-", wa[a1:a2])
                poner("+", wb[b1:b2])
    return [(t, _unir(ws)) for t, ws in trozos]


def _unir(ws):
    return " ".join(ws).replace(" \n ", "\n").replace(" \n", "\n").replace("\n ", "\n")


def cambios(trozos):
    """Los cambios agrupados, cada uno con un poco del texto de alrededor."""
    res = []
    i = 0
    while i < len(trozos):
        t, x = trozos[i]
        if t == "=":
            i += 1
            continue
        quitado = anadido = ""
        j = i
        while j < len(trozos):
            tj, xj = trozos[j]
            if tj == "=":
                # dos o menos palabras iguales entre dos cambios («30 de noviembre» → «15 de diciembre»): un solo cambio
                if len(xj.split()) <= 2 and "\n" not in xj and j + 1 < len(trozos) and trozos[j + 1][0] != "=":
                    quitado += " " + xj
                    anadido += " " + xj
                    j += 1
                    continue
                break
            if tj == "-":
                quitado += (" " if quitado else "") + xj
            else:
                anadido += (" " if anadido else "") + xj
            j += 1
        antes = trozos[i - 1][1].split() if i > 0 else []
        despues = trozos[j][1].split() if j < len(trozos) else []
        q, a = quitado.strip(), anadido.strip()
        if q or a:
            res.append({"n": len(res) + 1, "antes": " ".join(antes[-CONTEXTO:]), "quitado": q, "anadido": a,
                        "despues": " ".join(despues[:CONTEXTO])})
        i = j
    return res


RX_PESO = re.compile(r"\d|€|euro|fecha|plazo|d[ií]as?|causa|despid|indemniz|salari|jornada|categor|antig|art[ií]culo|"
                     r"firma|efectos|vacaciones|horas|sanci|readmis|improceden|nulidad|baja|alta", re.I)


def _peso(c):
    texto = c["quitado"] + " " + c["anadido"]
    return len(RX_PESO.findall(texto)) * 40 + min(len(texto), 400)


def comparar(tarea, proyecto, a, b, prov=None, modelo=None):
    tarea.paso(0.05, "Leyendo «%s»…" % (a.get("nombre") or ""))
    pa = textos.paginas(proyecto["id"], a)
    tarea.paso(0.2, "Leyendo «%s»…" % (b.get("nombre") or ""))
    pb = textos.paginas(proyecto["id"], b)
    if not "".join(pa).strip() or not "".join(pb).strip():
        raise RuntimeError("Uno de los dos documentos no tiene texto que se pueda leer.")
    tarea.paso(0.35, "Buscando las diferencias…")
    trozos = diferencias(pa, pb)
    cs = cambios(trozos)
    iguales = sum(len(x.split()) for t, x in trozos if t == "=")
    total = iguales + sum(len(x.split()) for t, x in trozos if t != "=")
    parecido = round(iguales / max(1, total), 3)
    if cs:
        prov = prov or proveedores.actual()
        elegidos = sorted(cs, key=_peso, reverse=True)[:MAX_EXPLICAR]
        for k in range(0, len(elegidos), 8):
            tanda = sorted(elegidos[k:k + 8], key=lambda c: c["n"])
            tarea.paso(0.45 + 0.45 * k / max(1, len(elegidos)), "Explicando los cambios importantes…")
            txt = "\n\n".join("CAMBIO %d\nAlrededor: …%s [AQUÍ] %s…\nSE QUITA: %s\nSE AÑADE: %s" % (
                c["n"], c["antes"], c["despues"], c["quitado"][:700] or "(nada)", c["anadido"][:700] or "(nada)") for c in tanda)
            try:
                r = prov.estructurado(modelo, [{"role": "system", "content": PROMPT % (a.get("nombre"), b.get("nombre"))},
                                               {"role": "user", "content": txt}], ESQUEMA, opciones={"num_predict": 1500}) or {}
            except proveedores.ErrorProveedor:
                raise
            except Exception:  # noqa  (sin explicación, el cambio se ve igual)
                r = {}
            validos = {c["n"] for c in tanda}
            for x in r.get("cambios") or []:
                if isinstance(x, dict) and x.get("n") in validos and str(x.get("explicacion") or "").strip():
                    c = cs[x["n"] - 1]
                    c["explicacion"] = re.sub(r"\s+", " ", str(x["explicacion"])).strip()[:300]
                    c["importancia"] = x.get("importancia") if x.get("importancia") in ("alta", "media", "baja") else "media"
    tarea.paso(0.93, "Escribiendo el Word…")
    res = {"a": {"id": a["id"], "nombre": a.get("nombre"), "rel": a.get("rel")},
           "b": {"id": b["id"], "nombre": b.get("nombre"), "rel": b.get("rel")},
           "parecido": parecido, "cambios": cs, "trozos": trozos, "creado": time.time(), "modelo": modelo}
    return res


def escribir_word(alm, proyecto, archivos, res):
    carpeta = salidas.carpeta(proyecto, archivos, "Comparaciones")
    salidas.registrar(alm, carpeta)
    na, nb = os.path.splitext(res["a"]["nombre"] or "A")[0], os.path.splitext(res["b"]["nombre"] or "B")[0]
    doc = word.Documento("Comparación de dos versiones", "Antes: %s · Después: %s · %s · %s" % (
        res["a"]["nombre"], res["b"]["nombre"], time.strftime("%d/%m/%Y"), word.pie_de_version()),
        "Las diferencias (en rojo tachado lo que se quita, en verde lo que se añade) las calcula el programa palabra a palabra. "
        "La explicación de cada cambio la redacta un modelo de IA: compruébela en el texto.")
    if res["parecido"] < 0.3:
        doc.nota("Ojo: estos dos documentos se parecen poco (%d %% del texto en común). Quizá no sean dos versiones del mismo documento." % round(res["parecido"] * 100))
    doc.apartado("Cambios")
    if not res["cambios"]:
        doc.parrafo("No hay diferencias en el texto.")
    filas = []
    for c in res["cambios"]:
        t = []
        if c.get("explicacion"):
            t += [word.trozo(c["explicacion"], negrita=c.get("importancia") == "alta"), "\n"]
        if c["quitado"]:
            t += [word.trozo(c["quitado"][:600], tachado=True, color=word.ROJO)]
        if c["quitado"] and c["anadido"]:
            t += ["  →  "]
        if c["anadido"]:
            t += [word.trozo(c["anadido"][:600], color=word.VERDE, subrayado=True)]
        filas.append([[word.trozo(str(c["n"]), negrita=True)],
                      [word.trozo({"alta": "Alta", "media": "Media", "baja": "Baja"}.get(c.get("importancia"), "—"),
                                  color=word.ROJO if c.get("importancia") == "alta" else word.GRIS, tam=17)], t])
    if filas:
        doc.tabla(filas, [500, 1300, 7800], ["Nº", "Importancia", "Qué cambia"])
    doc.apartado("El texto de «%s» con los cambios" % res["b"]["nombre"])
    for parrafo in _parrafos_marcados(res["trozos"]):
        doc.parrafo(parrafo, despues=80)
    ruta = doc.guardar(word.nombre_libre(carpeta, "Comparación - %s - %s" % (na[:45], nb[:45]), ".docx"))
    return ruta


def _parrafos_marcados(trozos):
    """Los trozos repartidos en párrafos, cada uno con sus marcas de color."""
    pars, actual = [], []
    for t, x in trozos:
        estilo = {"=": {}, "-": {"tachado": True, "color": word.ROJO}, "+": {"color": word.VERDE, "subrayado": True}}[t]
        partes = x.split("\n")
        for k, parte in enumerate(partes):
            if k:
                pars.append(actual)
                actual = []
            if parte.strip():
                if actual:
                    actual.append(" ")
                actual.append(word.trozo(parte.strip(), **estilo))
    if actual:
        pars.append(actual)
    return [p for p in pars if p]


def parecido_rapido(pa, pb):
    """Cuánto se parecen dos textos (0–1), rápido: para sugerir comparar dos versiones."""
    wa, wb = textos.plano(" ".join(pa)).split()[:4000], textos.plano(" ".join(pb)).split()[:4000]
    if not wa or not wb or not 0.5 <= len(wa) / len(wb) <= 2:
        return 0.0
    sa, sb = set(wa), set(wb)
    jac = len(sa & sb) / max(1, len(sa | sb))
    if jac < 0.5:
        return jac
    return difflib.SequenceMatcher(None, wa, wb, autojunk=False).quick_ratio() * 0.5 + jac * 0.5
