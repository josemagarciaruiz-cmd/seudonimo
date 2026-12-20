# -*- coding: utf-8 -*-
"""Rutas de las herramientas del expediente: resumen de una grabación, ordenar y cronología,
comparar dos versiones, rellenar plantillas, buscar en todos los expedientes, sugerencias y el
expediente de ejemplo. Se registran en la aplicación Flask del servidor."""
import os
import re
import shutil

from flask import jsonify, request

import acta
import comparar
import herramientas
import motor
import ordenar
import rellenar
import rutas
import salidas
import tareas
import textos
import transcripcion

LECTOR = None
EJEMPLO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ejemplo")
NOMBRE_EJEMPLO = "Ejemplo · Despido de Marta Lorenzo"
RX_GENERICO = re.compile(r"(?i)^(img|image|imagen|whatsapp|wa\d|scan|escaneo|escaneado|doc|documento|archivo|file|captura|"
                         r"screenshot|foto|photo|pdf|sin t[íi]tulo|untitled|nuevo documento|\d)[\s_\-()\d.]*")


def registrar(app, ALM, GESTOR, _proyecto, _json):
    global LECTOR

    def modelo_de(p):
        return p.get("modelo") or ALM.ajuste("modelo_defecto", motor.MODELO)

    def ocupado():
        return bool(GESTOR.activos()) or transcripcion.ocupado() or tareas.en_marcha() is not None

    LECTOR = textos.Lector(ALM, ocupado, lambda: bool(ALM.ajuste("busqueda_activada", True)))

    def documentos(pid, ids=None):
        """Documentos del expediente que existen en el ordenador (sin grabaciones), opcionalmente solo unos."""
        res = []
        for a in ALM.archivos(pid):
            if ids and a["id"] not in ids:
                continue
            if a.get("admitido") and a.get("ruta") and os.path.isfile(a["ruta"]):
                res.append(a)
        return sorted(res, key=lambda a: (a.get("rel") or "").lower())

    def lanzar(tipo, p, nombre, funcion, datos=None):
        if tipo != "resumen" and GESTOR.activos():
            return jsonify(error="Hay una seudonimización en marcha. Espera a que termine."), 409
        try:
            t = tareas.lanzar(tipo, p["id"], nombre, funcion, datos)
        except tareas.Ocupado as e:
            return jsonify(error=str(e)), 409
        return jsonify(t.como_dict())

    # ------------------------------------------------------------ tareas
    @app.get("/api/tareas/<tid>")
    def ver_tarea(tid):
        t = tareas.obtener(tid)
        return jsonify(t.como_dict()) if t else (jsonify(error="No encuentro esa tarea."), 404)

    @app.post("/api/tareas/<tid>/cancelar")
    def cancelar_tarea(tid):
        tareas.cancelar(tid)
        return jsonify(ok=True)

    @app.get("/api/proyectos/<int:pid>/tareas/<tipo>")
    def ultima_tarea(pid, tipo):
        t = tareas.ultima(pid, tipo)
        return jsonify(t.como_dict() if t else None)

    # ------------------------------------------------------------ resumen de una grabación
    @app.post("/api/proyectos/<int:pid>/transcripciones/<clave>/resumen")
    def hacer_resumen(pid, clave):
        p = _proyecto(pid)
        d = transcripcion.leer(pid, clave)
        if not d:
            return jsonify(error="No encuentro esa transcripción."), 404
        modo = _json().get("modo") or ("juicio" if d.get("diarizado") and len(d.get("hablantes") or []) > 2 else "reunion")
        modelo = modelo_de(p)

        def trabajo(t):
            r = acta.hacer(t, d, modo, modelo=modelo)
            d2 = transcripcion.leer(pid, clave) or d
            d2["acta"] = r
            transcripcion.guardar(pid, d2)
            return {"clave": clave, "word": r["word"], "puntos": len(r["puntos"])}

        return lanzar("resumen", p, "Resumen de «%s»" % d["nombre"], trabajo, {"clave": clave, "modo": modo})

    @app.get("/api/proyectos/<int:pid>/transcripciones/<clave>/resumen")
    def ver_resumen(pid, clave):
        _proyecto(pid)
        d = transcripcion.leer(pid, clave)
        if not d:
            return jsonify(error="No encuentro esa transcripción."), 404
        a = d.get("acta")
        if a:
            a = dict(a, nombres={h: transcripcion.nombre_de(d, h) for h in d.get("hablantes") or []},
                     word_existe=bool(a.get("word")) and os.path.isfile(a["word"]))
        return jsonify(acta=a, modos={k: v["nombre"] for k, v in acta.MODOS.items()},
                       titulos={k: v["tipos"] for k, v in acta.MODOS.items()})

    # ------------------------------------------------------------ ordenar y cronología
    @app.post("/api/proyectos/<int:pid>/ordenar")
    def lanzar_ordenar(pid):
        p = _proyecto(pid)
        ids = set(int(x) for x in (_json().get("archivos") or []))
        docs = documentos(pid, ids or None)
        if not docs:
            return jsonify(error="No hay documentos que ordenar en este expediente."), 400
        cron = bool(_json().get("cronologia", True))
        modelo = modelo_de(p)
        return lanzar("ordenar", p, "Ordenar %d documento%s" % (len(docs), "" if len(docs) == 1 else "s"),
                      lambda t: ordenar.analizar(t, ALM, p, docs, cron, modelo=modelo), {"documentos": len(docs)})

    @app.get("/api/proyectos/<int:pid>/ordenar")
    def ver_ordenar(pid):
        _proyecto(pid)
        return jsonify(propuesta=ordenar.leer_propuesta(pid), tipos=ordenar.TIPOS)

    @app.post("/api/proyectos/<int:pid>/ordenar/aplicar")
    def aplicar_ordenar(pid):
        p = _proyecto(pid)
        prop = ordenar.leer_propuesta(pid)
        if not prop:
            return jsonify(error="Primero hay que analizar los documentos."), 400
        d = _json()
        # el usuario puede cambiar tipo, fecha y descripción de cada documento antes de ordenar
        for e in d.get("docs") or []:
            for x in prop["docs"]:
                if x["id"] == int(e.get("id", 0)):
                    if e.get("tipo") in ordenar.TIPOS:
                        x["tipo"], x["tipo_nombre"] = e["tipo"], ordenar.TIPOS[e["tipo"]]
        try:
            r = ordenar.aplicar(ALM, p, documentos(pid), prop, d.get("docs") or [], bool(d.get("copias", True)),
                                bool(d.get("cronologia", True)))
        except (ValueError, OSError) as e:
            return jsonify(error=str(e)), 400
        return jsonify(r)

    # ------------------------------------------------------------ comparar
    @app.post("/api/proyectos/<int:pid>/comparar")
    def lanzar_comparar(pid):
        p = _proyecto(pid)
        d = _json()
        docs = {a["id"]: a for a in documentos(pid)}
        a, b = docs.get(int(d.get("a") or 0)), docs.get(int(d.get("b") or 0))
        if not a or not b or a["id"] == b["id"]:
            return jsonify(error="Elige dos documentos distintos del expediente."), 400
        modelo = modelo_de(p)

        def trabajo(t):
            r = comparar.comparar(t, p, a, b, modelo=modelo)
            r["word"] = comparar.escribir_word(ALM, p, list(docs.values()), r)
            return r

        return lanzar("comparar", p, "Comparar «%s» y «%s»" % (a.get("nombre"), b.get("nombre")), trabajo, {"a": a["id"], "b": b["id"]})

    # ------------------------------------------------------------ plantillas
    @app.get("/api/plantillas-word")
    def ver_plantillas_word():
        return jsonify(plantillas=[{k: v for k, v in x.items() if k != "ruta"} for x in rellenar.lista(ALM)],
                       carpeta=rellenar.carpeta())

    @app.post("/api/plantillas-word")
    def anadir_plantilla():
        rutas_ = _json().get("rutas") or []
        hechas, errores = [], []
        for r in rutas_:
            try:
                hechas.append(rellenar.anadir(os.path.abspath(r)))
            except Exception as e:  # noqa
                errores.append("%s: %s" % (os.path.basename(r), str(e)[:200]))
        return jsonify(anadidas=hechas, errores=errores)

    @app.delete("/api/plantillas-word/<path:nombre>")
    def quitar_plantilla(nombre):
        try:
            rellenar.quitar(nombre)
        except (ValueError, OSError) as e:
            return jsonify(error=str(e)), 400
        return jsonify(ok=True)

    @app.post("/api/plantillas-word/abrir")
    def abrir_plantilla():
        try:
            r = rellenar.ruta_de(_json().get("nombre"))
        except ValueError as e:
            return jsonify(error=str(e)), 404
        if _json().get("carpeta"):
            rutas.mostrar_en_carpeta(r)
        else:
            rutas.abrir_carpeta(r)
        return jsonify(ok=True)

    @app.post("/api/proyectos/<int:pid>/rellenar")
    def lanzar_rellenar(pid):
        p = _proyecto(pid)
        d = _json()
        try:
            origen = rellenar.ruta_de(d.get("plantilla"))
        except ValueError as e:
            return jsonify(error=str(e)), 400
        cs = rellenar.campos(origen)
        if not cs:
            return jsonify(error="Esa plantilla no tiene huecos entre dobles llaves."), 400
        ids = set(int(x) for x in (d.get("archivos") or []))
        docs = documentos(pid, ids or None)
        if not docs:
            return jsonify(error="No hay documentos en este expediente de donde sacar los datos."), 400
        modelo = modelo_de(p)

        def trabajo(t):
            return {"plantilla": os.path.basename(origen), "campos": rellenar.buscar_valores(t, p, docs, cs, modelo=modelo)}

        return lanzar("rellenar", p, "Rellenar «%s»" % os.path.splitext(os.path.basename(origen))[0], trabajo,
                      {"plantilla": os.path.basename(origen)})

    @app.post("/api/proyectos/<int:pid>/rellenar/generar")
    def generar_relleno(pid):
        p = _proyecto(pid)
        d = _json()
        valores = {str(k): str(v or "").strip() for k, v in (d.get("valores") or {}).items()}
        try:
            r = rellenar.generar(ALM, p, documentos(pid), d.get("plantilla"), valores)
        except (ValueError, OSError) as e:
            return jsonify(error=str(e)), 400
        hechos = set(ALM.ajuste("rellenado_en", []) or [])
        hechos.add(pid)
        ALM.poner_ajuste("rellenado_en", sorted(hechos))
        return jsonify(r)

    # ------------------------------------------------------------ buscar en todos los expedientes
    def extras_transcripciones():
        res = []
        for p in ALM.proyectos():
            for t in transcripcion.lista(p["id"]):
                d = transcripcion.leer(p["id"], t["clave"])
                if not d:
                    continue
                pags = ["%s: %s" % (transcripcion.nombre_de(d, x["hablante"]) if d.get("diarizado") else "", x["texto"])
                        for x in d.get("turnos") or []]
                rot = ["minuto %s" % transcripcion.hhmmss(x["inicio"]) for x in d.get("turnos") or []]
                res.append((p["id"], "transcripcion", "%s (transcripción)" % d["nombre"], d.get("word") or d["audio"], pags, rot))
        return res

    @app.get("/api/buscar")
    def buscar():
        q = (request.args.get("q") or "").strip()[:200]
        r = textos.buscar(ALM, q, extras_transcripciones() if q else None)
        r["lector"] = dict(LECTOR.estado) if LECTOR else None
        r["activada"] = bool(ALM.ajuste("busqueda_activada", True))
        return jsonify(r)

    @app.get("/api/buscar/estado")
    def estado_busqueda():
        return jsonify(lector=dict(LECTOR.estado) if LECTOR else None, activada=bool(ALM.ajuste("busqueda_activada", True)))

    @app.post("/api/buscar/ajuste")
    def ajuste_busqueda():
        on = bool(_json().get("activada"))
        ALM.poner_ajuste("busqueda_activada", on)
        if LECTOR:
            LECTOR.avisar()
        return jsonify(activada=on)

    @app.post("/api/buscar/olvidar")
    def olvidar_busqueda():
        n = textos.olvidar_todo(ALM)
        if LECTOR:
            LECTOR.avisar()
        return jsonify(expedientes=n)

    @app.post("/api/proyectos/<int:pid>/abrir-original")
    def abrir_original(pid):
        """Abre (o enseña en su carpeta) un documento del expediente: lo usa la búsqueda."""
        _proyecto(pid)
        aid = int(_json().get("archivo") or 0)
        a = next((x for x in ALM.archivos(pid) if x["id"] == aid), None)
        if not a or not os.path.isfile(a["ruta"]):
            return jsonify(error="No encuentro ese documento en el ordenador."), 404
        (rutas.mostrar_en_carpeta if _json().get("carpeta") else rutas.abrir_carpeta)(a["ruta"])
        return jsonify(ok=True)

    @app.after_request
    def _avisar_lector(resp):
        if LECTOR and request.method == "POST" and re.search(r"/api/proyectos/\d+/carpetas", request.path or ""):
            LECTOR.avisar()
        return resp

    # ------------------------------------------------------------ sugerencias
    @app.get("/api/proyectos/<int:pid>/sugerencias")
    def sugerencias(pid):
        p = _proyecto(pid)
        descartadas = set((ALM.ajuste("sugerencias_descartadas", {}) or {}).get(str(pid), []))
        archivos = ALM.archivos(pid)
        docs = [a for a in archivos if a.get("admitido") and a.get("ruta") and os.path.isfile(a["ruta"])]
        audios = [a for a in archivos if os.path.splitext(a.get("ruta") or "")[1].lower() in transcripcion.AUDIO
                  and os.path.isfile(a.get("ruta") or "")]
        trans = transcripcion.lista(pid)
        hechas = {t["audio"] for t in trans}
        res = []
        if not transcripcion.ocupado():
            for a in audios:
                if a["ruta"] not in hechas:
                    res.append({"id": "transcribir:%d" % a["id"], "texto": "Hay una grabación sin transcribir: «%s». ¿La paso a texto, "
                                "con el minuto de cada intervención y quién habla?" % a["nombre"],
                                "boton": "Transcribir", "accion": {"tipo": "transcribir", "archivo": a["id"]}})
                    break
        for t in trans:
            d = transcripcion.leer(pid, t["clave"]) or {}
            if not d.get("acta"):
                res.append({"id": "resumen:%s" % t["clave"], "texto": "«%s» ya está transcrita. ¿Te preparo el resumen: lo que dice "
                            "cada uno, con su minuto y las frases para citar?" % t["nombre"],
                            "boton": "Hacer el resumen", "accion": {"tipo": "resumen", "clave": t["clave"]}})
                break
        prop = ordenar.leer_propuesta(pid) if docs else None
        genericos = sum(1 for a in docs if RX_GENERICO.match(os.path.splitext(a["nombre"])[0]))
        if len(docs) >= 3 and not (prop and prop.get("aplicado")) and (genericos >= 1 or len(docs) >= 5):
            res.append({"id": "ordenar", "texto": "¿Ordeno los %d documentos (qué es cada uno, con su fecha y un nombre claro, "
                        "e índice numerado) y te saco la cronología del asunto?" % len(docs),
                        "boton": "Ordenar los documentos", "accion": {"tipo": "ordenar"}})
        # dos versiones del mismo documento (solo con los textos ya preparados: es rápido)
        listos = [a for a in docs if textos.al_dia(pid, a)][:40]
        mejor = None
        for i in range(len(listos)):
            for j in range(i + 1, len(listos)):
                a, b = listos[i], listos[j]
                try:
                    r = comparar.parecido_rapido(textos.paginas(pid, a), textos.paginas(pid, b))
                except Exception:  # noqa
                    continue
                if 0.6 <= r < 0.995 and (not mejor or r > mejor[0]):
                    mejor = (r, a, b)
        if mejor:
            _, a, b = mejor
            # la versión anterior primero: la que dice que es un borrador o una versión antigua; si no, la más vieja
            previa = re.compile(r"(?i)borrador|draft|anterior|antigu|viej|\bv0*1\b|primera|propuesta")
            if previa.search(b["nombre"]) and not previa.search(a["nombre"]):
                a, b = b, a
            elif not previa.search(a["nombre"]) and (a.get("modificado") or 0) > (b.get("modificado") or 0):
                a, b = b, a
            res.append({"id": "comparar:%d:%d" % (a["id"], b["id"]), "texto": "«%s» y «%s» parecen dos versiones del mismo "
                        "documento. ¿Las comparo y te enseño qué ha cambiado?" % (a["nombre"], b["nombre"]),
                        "boton": "Comparar", "accion": {"tipo": "comparar", "a": a["id"], "b": b["id"]}})
        if docs and pid not in set(ALM.ajuste("rellenado_en", []) or []) and rellenar.lista(ALM):
            res.append({"id": "rellenar", "texto": "¿Relleno una de tus plantillas (por ejemplo, la «Ficha del asunto») con los datos "
                        "de los documentos de este expediente?", "boton": "Rellenar una plantilla", "accion": {"tipo": "rellenar"}})
        return jsonify(sugerencias=[s for s in res if s["id"] not in descartadas])

    @app.post("/api/proyectos/<int:pid>/sugerencias/descartar")
    def descartar_sugerencia(pid):
        _proyecto(pid)
        todas = dict(ALM.ajuste("sugerencias_descartadas", {}) or {})
        xs = set(todas.get(str(pid), []))
        xs.add(str(_json().get("id") or ""))
        todas[str(pid)] = sorted(xs)
        ALM.poner_ajuste("sugerencias_descartadas", todas)
        return jsonify(ok=True)

    # ------------------------------------------------------------ expediente de ejemplo
    @app.post("/api/ejemplo")
    def crear_ejemplo():
        destino = os.path.join(rutas.SALIDAS, "Expediente de ejemplo")
        for p in ALM.proyectos():
            if p["nombre"] == NOMBRE_EJEMPLO and any(os.path.abspath(c["ruta"]) == os.path.abspath(destino) for c in ALM.carpetas(p["id"])):
                if os.path.isdir(destino):
                    return jsonify(id=p["id"], nuevo=False)
        try:
            os.makedirs(destino, exist_ok=True)
            for n in os.listdir(EJEMPLO):
                if not os.path.exists(os.path.join(destino, n)):
                    shutil.copy2(os.path.join(EJEMPLO, n), os.path.join(destino, n))
        except OSError as e:
            return jsonify(error="No he podido crear la carpeta del ejemplo: %s" % e), 400
        pid = ALM.crear_proyecto(NOMBRE_EJEMPLO)
        ALM.actualizar_proyecto(pid, instrucciones="Expediente de ejemplo con documentos inventados, para probar las herramientas.")
        c = ALM.anadir_carpeta(pid, destino, "carpeta")
        ALM.guardar_inventario(pid, c["id"], herramientas.inventariar(destino, "carpeta"))
        if LECTOR:
            LECTOR.avisar()
        return jsonify(id=pid, nuevo=True)


def arrancar():
    if LECTOR:
        LECTOR.arrancar()


def carpetas_conocidas(ALM):
    """Carpetas de resultados de las herramientas y de las transcripciones, para poder abrirlas."""
    res = list(salidas.registradas(ALM))
    for p in ALM.proyectos():
        try:
            for t in transcripcion.lista(p["id"]):
                res.append(transcripcion.carpeta_salida(t["audio"]))
        except Exception:  # noqa
            pass
    return res
