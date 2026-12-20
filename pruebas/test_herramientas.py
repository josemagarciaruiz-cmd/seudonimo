# -*- coding: utf-8 -*-
"""Pruebas de las herramientas del expediente (resumen, ordenar, comparar, rellenar, buscar, sugerencias),
con un modelo falso: python -m pytest pruebas"""
import os
import shutil
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nucleo"))
os.environ.setdefault("SEUDONIMO_DATOS", tempfile.mkdtemp())
os.environ.setdefault("PYTHON_KEYRING_BACKEND", "keyring.backends.fail.Keyring")

import word  # noqa: E402
import tareas  # noqa: E402

EJEMPLO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nucleo", "ejemplo")


class TareaFalsa:
    def __init__(self):
        self.pasos = []

    def paso(self, p, m=None):
        self.pasos.append((p, m))

    def comprobar(self):
        pass


def _texto_docx(ruta):
    import re
    with zipfile.ZipFile(ruta) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    import html
    return html.unescape("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml)))


def _archivo(ruta, aid):
    st = os.stat(ruta)
    return {"id": aid, "ruta": ruta, "rel": os.path.basename(ruta), "nombre": os.path.basename(ruta),
            "ext": os.path.splitext(ruta)[1].lower(), "tamano": st.st_size, "modificado": st.st_mtime, "admitido": 1}


def test_word_documento(tmp_path):
    d = word.Documento("Título", "datos", "aviso")
    d.apartado("Apartado")
    d.parrafo(["normal ", word.trozo("rojo & <tachado>", tachado=True, color=word.ROJO)])
    d.tabla([[["a"], ["b\nc"]]], [3000, 3000], ["X", "Y"])
    r = d.guardar(str(tmp_path / "x.docx"))
    t = _texto_docx(r)
    assert "Título" in t and "rojo & <tachado>" in t and "b" in t
    assert word.nombre_valido('a/b:c*?"d') == "a-b-c---d"
    assert word.nombre_libre(str(tmp_path), "x", ".docx").endswith("x (2).docx")


def test_tareas_una_cada_vez():
    t = tareas.lanzar("prueba", 1, "Prueba", lambda t: (time.sleep(0.3), {"ok": 1})[1])
    try:
        tareas.lanzar("prueba", 1, "Otra", lambda t: 1)
        assert False, "no debía dejar"
    except tareas.Ocupado:
        pass
    for _ in range(40):
        if t.fase != "trabajando":
            break
        time.sleep(0.05)
    assert t.fase == "hecho" and t.resultado == {"ok": 1}
    t2 = tareas.lanzar("prueba", 1, "Falla", lambda t: 1 / 0)
    for _ in range(40):
        if t2.fase != "trabajando":
            break
        time.sleep(0.05)
    assert t2.fase == "error" and "division" in t2.error


def test_textos_cifrados_y_busqueda(tmp_path, monkeypatch):
    import rutas
    monkeypatch.setattr(rutas, "PROYECTOS", str(tmp_path / "proyectos"))
    import textos
    import almacen
    alm = almacen.Almacen(str(tmp_path / "bd.sqlite3"))
    pid = alm.crear_proyecto("Asunto Ñúñez")
    c = tmp_path / "docs"
    c.mkdir()
    (c / "Carta.txt").write_text("Distribuciones Atlánticas comunica el DESPIDO por disminución del rendimiento.", encoding="utf-8")
    (c / "Otra.txt").write_text("Nada que ver.", encoding="utf-8")
    import herramientas
    car = alm.anadir_carpeta(pid, str(c))
    alm.guardar_inventario(pid, car["id"], herramientas.inventariar(str(c)))
    a = next(x for x in alm.archivos(pid) if x["nombre"] == "Carta.txt")
    assert not textos.al_dia(pid, a)
    pags = textos.paginas(pid, a)
    assert "Atlánticas" in pags[0] and textos.al_dia(pid, a)
    crudo = open(os.path.join(textos._carpeta(pid), "%d.bin" % a["id"]), "rb").read()
    assert b"Atl" not in crudo and b"DESPIDO" not in crudo          # el texto se guarda cifrado
    textos._MEMORIA.clear()
    assert textos.paginas(pid, a) == pags                             # y se recupera descifrándolo
    r = textos.buscar(alm, "disminucion del RENDIMIENTO atlanticas")
    assert [x["nombre"] for x in r["resultados"]] == ["Carta.txt"] and r["sin_leer"] == 1
    assert "rendimiento" in r["resultados"][0]["fragmentos"][0]["texto"]
    assert textos.buscar(alm, '"rendimiento atlanticas"')["resultados"] == []      # frase exacta: no está así
    assert textos.terminos('"frase exacta" y Ñu') == ["frase exacta", "nu"]
    # si el archivo cambia, hay que volver a leerlo
    time.sleep(0.01)
    (c / "Carta.txt").write_text("Texto nuevo", encoding="utf-8")
    alm.guardar_inventario(pid, car["id"], herramientas.inventariar(str(c)))
    a = next(x for x in alm.archivos(pid) if x["nombre"] == "Carta.txt")
    assert not textos.al_dia(pid, a)


class FalsoActa:
    def estructurado(self, modelo, mensajes, esquema, opciones=None):
        props = esquema["properties"]
        if "puntos" in props:
            return {"puntos": [
                {"intervencion": 1, "tipo": "resolucion", "resumen": "La magistrada abre la vista del despido.",
                 "cita": "se abre la vista del procedimiento de despido"},
                {"intervencion": 2, "tipo": "peticion", "resumen": "El graduado social pide 99.000 euros.",
                 "cita": "una frase que nadie ha dicho en la sala"},
                {"intervencion": 9, "tipo": "peticion", "resumen": "Intervención que no existe en el tramo."}]}
        return {"resumen": "Se celebra la vista.", "posiciones": [{"quien": "Magistrada", "posicion": "Dirige la vista."}]}


def test_resumen_de_la_grabacion(tmp_path):
    import acta
    audio = tmp_path / "Vista.m4a"
    audio.write_bytes(b"x")
    d = {"audio": str(audio), "nombre": "Vista.m4a", "duracion": 30.0, "diarizado": True, "hablantes": ["H1", "H2"],
         "nombres": {"H1": "Magistrada"},
         "turnos": [{"hablante": "H1", "inicio": 0.0, "fin": 5.0, "texto": "Buenos días. Se abre la vista del procedimiento de despido."},
                    {"hablante": "H2", "inicio": 65.0, "fin": 70.0, "texto": "Me ratifico en la demanda."}]}
    r = acta.hacer(TareaFalsa(), d, "juicio", prov=FalsoActa(), modelo="x")
    assert [p["intervencion"] for p in r["puntos"]] == [1, 2]                # la intervención 9 no existe: fuera
    p1, p2 = r["puntos"]
    assert p1["cita"] == "Se abre la vista del procedimiento de despido." and p1["hablante"] == "H1"
    assert p2["cita"] == "" and p2["comprobar"] == ["99.000"] and p2["inicio"] == 65.0   # cita inventada fuera; cifra sin respaldo
    t = _texto_docx(r["word"])
    assert "Magistrada" in t and "1:05" in t and "Hablante 2" in t and r["word"].endswith(os.path.join("Transcripciones", "Vista (resumen).docx"))


class FalsoOrdenar:
    def estructurado(self, modelo, mensajes, esquema, opciones=None):
        props = esquema["properties"]
        txt = mensajes[-1]["content"]
        if "tipo" in props:
            if "Contrato" in txt or "CONTRATO" in txt:
                return {"tipo": "contrato", "fecha": "01/03/2014", "descripcion": "Contrato indefinido de jefa de almacén"}
            if "extinción" in txt or "extinguir" in txt:
                return {"tipo": "carta_despido", "fecha": "28/11/2026", "descripcion": "Carta de despido objetivo"}
            return {"tipo": "otro", "fecha": "05/05/2099", "descripcion": "Algo"}        # fecha que no está en el documento
        if "hechos" in props:
            if "extinguir" in txt:
                return {"hechos": [{"fecha": "15/12/2026", "hecho": "Efectos del despido objetivo de la trabajadora.", "pagina": 1},
                                   {"fecha": "01/01/2030", "hecho": "Un hecho con una fecha que no aparece en la carta.", "pagina": 1}]}
            return {"hechos": [{"fecha": "01/03/2014", "hecho": "Inicio de la relación laboral como jefa de almacén.", "pagina": 1}]}
        return {}


def test_ordenar_y_cronologia(tmp_path, monkeypatch):
    import rutas
    monkeypatch.setattr(rutas, "PROYECTOS", str(tmp_path / "proyectos"))
    import almacen
    import herramientas
    import ordenar
    import proveedores
    alm = almacen.Almacen(str(tmp_path / "bd.sqlite3"))
    c = tmp_path / "Asunto"
    c.mkdir()
    for n in ("Contrato de trabajo.pdf", "Carta de despido.pdf"):
        shutil.copy(os.path.join(EJEMPLO, n), c / n)
    (c / "nota.txt").write_text("Apuntes sin fecha.", encoding="utf-8")
    pid = alm.crear_proyecto("Despido Lorenzo")
    car = alm.anadir_carpeta(pid, str(c))
    alm.guardar_inventario(pid, car["id"], herramientas.inventariar(str(c)))
    p = alm.proyecto(pid)
    docs = [a for a in alm.archivos(pid) if a["admitido"]]
    antes = proveedores.actual
    proveedores.actual = lambda: FalsoOrdenar()
    try:
        prop = ordenar.analizar(TareaFalsa(), alm, p, docs, True, modelo="x")
    finally:
        proveedores.actual = antes
    tipos = [d["tipo"] for d in prop["docs"]]
    assert tipos == ["contrato", "carta_despido", "otro"]                     # por fecha; el que no tiene fecha, al final
    otro = prop["docs"][2]
    assert otro["fecha"] == "" and otro["fecha_dudosa"] == "05/05/2099"
    assert prop["docs"][0]["propuesto"] == "2014-03-01 Contrato indefinido de jefa de almacén"
    hechos = {h["fecha"]: h for h in prop["hechos"]}
    assert hechos["15/12/2026"]["comprobar"] == [] and hechos["01/01/2030"]["comprobar"] == ["01/01/2030"]
    assert ordenar.leer_propuesta(pid)["docs"][0]["id"] == prop["docs"][0]["id"]
    elegidos = [{"id": d["id"], "nombre": d["propuesto"]} for d in prop["docs"]]
    elegidos[2]["nombre"] = "Apuntes del cliente"
    r = ordenar.aplicar(alm, p, docs, prop, elegidos)
    nombres = sorted(os.listdir(r["carpeta"]))
    assert "01 2014-03-01 Contrato indefinido de jefa de almacén.pdf" in nombres and "03 Apuntes del cliente.txt" in nombres
    assert os.path.basename(r["carpeta"]) == "Ordenados" and os.path.dirname(r["carpeta"]) == str(c)
    assert "Doc. 2 · p. 1" in _texto_docx(r["cronologia"]) and "Contrato de trabajo" in _texto_docx(r["indice"])
    # las copias ordenadas no se toman como documentos nuevos del expediente
    assert all("Ordenados" not in f["ruta"] for f in herramientas.inventariar(str(c)))
    r2 = ordenar.aplicar(alm, p, docs, prop, elegidos)
    assert os.path.basename(r2["carpeta"]) == "Ordenados (2)"


class FalsoComparar:
    def estructurado(self, modelo, mensajes, esquema, opciones=None):
        import re
        ns = [int(x) for x in re.findall(r"CAMBIO (\d+)", mensajes[-1]["content"])]
        return {"cambios": [{"n": n, "importancia": "alta", "explicacion": "Cambia la fecha de efectos."} for n in ns]}


def test_comparar_versiones(tmp_path, monkeypatch):
    import rutas
    monkeypatch.setattr(rutas, "PROYECTOS", str(tmp_path / "proyectos"))
    import comparar
    a = ["Le comunicamos el despido con efectos del 30 de noviembre de 2026.\nLa indemnización es de 16.200,00 euros."]
    b = ["Le comunicamos el despido con efectos del 15 de diciembre de 2026.\nLa indemnización es de 16.200,00 euros.\nPreaviso de quince días."]
    trozos = comparar.diferencias(a, b)
    assert "16.200" not in " ".join(x for t, x in trozos if t == "-")
    cs = comparar.cambios(trozos)
    assert len(cs) == 2 and cs[0]["antes"].endswith("efectos del")
    assert cs[0]["quitado"] == "30 de noviembre" and cs[0]["anadido"] == "15 de diciembre" and "Preaviso" in cs[1]["anadido"]
    import almacen
    import textos
    alm = almacen.Almacen(str(tmp_path / "bd.sqlite3"))
    pid = alm.crear_proyecto("X")
    fa, fb = tmp_path / "Borrador.txt", tmp_path / "Definitiva.txt"
    fa.write_text(a[0], encoding="utf-8")
    fb.write_text(b[0], encoding="utf-8")
    A, B = _archivo(str(fa), 101), _archivo(str(fb), 102)
    textos._MEMORIA.clear()
    res = comparar.comparar(TareaFalsa(), {"id": pid, "nombre": "X"}, A, B, prov=FalsoComparar(), modelo="x")
    assert all(c.get("explicacion") == "Cambia la fecha de efectos." for c in res["cambios"])
    ruta = comparar.escribir_word(alm, {"id": pid, "nombre": "X"}, [A, B], res)
    t = _texto_docx(ruta)
    assert "Cambia la fecha de efectos." in t and "15 de diciembre" in t and os.path.basename(os.path.dirname(ruta)) == "Comparaciones"
    assert comparar.parecido_rapido(a, b) > 0.6 and comparar.parecido_rapido(a, ["Otra cosa muy distinta del todo."]) < 0.5


class FalsoRellenar:
    def estructurado(self, modelo, mensajes, esquema, opciones=None):
        return {"valores": [{"campo": "Nombre y apellidos de la persona trabajadora", "valor": "Marta Lorenzo Brito"},
                            {"campo": "DNI o NIE de la persona trabajadora", "valor": "12345678Z"},
                            {"campo": "Salario bruto", "valor": "2150,00 euros"},          # escrito distinto: valen las cifras
                            {"campo": "Fecha de inicio de la relación laboral", "valor": "01/01/1999"},   # no está: fuera
                            {"campo": "Campo que no existe", "valor": "x"}]}


def test_rellenar_plantilla(tmp_path, monkeypatch):
    import rutas
    monkeypatch.setattr(rutas, "PROYECTOS", str(tmp_path / "proyectos"))
    import almacen
    import rellenar
    import textos
    alm = almacen.Almacen(str(tmp_path / "bd.sqlite3"))
    pls = rellenar.lista(alm)
    ej = next(x for x in pls if x["nombre"] == rellenar.EJEMPLO)
    assert "DNI o NIE de la persona trabajadora" in ej["campos"] and "Fecha de hoy" in ej["campos"]
    # un hueco partido por Word en varios trozos de texto, y dos huecos en el mismo párrafo
    plant = tmp_path / "Mi plantilla.docx"
    shutil.copy(ej["ruta"], plant)
    with zipfile.ZipFile(plant) as z:
        partes = {n: z.read(n) for n in z.namelist()}
    xml = partes["word/document.xml"].decode("utf-8")
    xml = xml.replace("</w:body>", '<w:p><w:r><w:t>Yo, {{Nombre y ape</w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>llidos de la persona trabajadora}}'
                      '</w:t></w:r><w:r><w:t>, con {{DNI o NIE de la persona trabajadora}}, firmo.</w:t></w:r></w:p></w:body>')
    partes["word/document.xml"] = xml.encode("utf-8")
    with zipfile.ZipFile(plant, "w") as z:
        for n, d in partes.items():
            z.writestr(n, d)
    r = rellenar.anadir(str(plant))
    assert "Nombre y apellidos de la persona trabajadora" in r["campos"]
    try:
        vacia = tmp_path / "vacia.docx"
        word.Documento("Sin huecos").guardar(str(vacia))
        rellenar.anadir(str(vacia))
        assert False, "una plantilla sin huecos no vale"
    except ValueError:
        pass
    pid = alm.crear_proyecto("Despido Lorenzo")
    doc = tmp_path / "Contrato.txt"
    doc.write_text("Contrato de Marta Lorenzo Brito, con DNI 12345678Z. Retribución: 2.150,00 euros brutos mensuales.", encoding="utf-8")
    A = _archivo(str(doc), 201)
    textos._MEMORIA.clear()
    cs = rellenar.campos(rellenar.ruta_de(r["nombre"]))
    vals = rellenar.buscar_valores(TareaFalsa(), {"id": pid, "nombre": "Despido Lorenzo"}, [A], cs, prov=FalsoRellenar(), modelo="x")
    v = {x["campo"]: x for x in vals}
    assert v["Nombre y apellidos de la persona trabajadora"]["valor"] == "Marta Lorenzo Brito"
    assert v["Nombre y apellidos de la persona trabajadora"]["origen"]["documento"] == "Contrato.txt"
    assert v["Salario bruto"]["valor"] == "2.150,00 euros"         # la cifra tal como está en el documento
    assert v["Fecha de inicio de la relación laboral"]["valor"] == ""
    assert v["Fecha de hoy"]["valor"] == time.strftime("%d/%m/%Y") and v["Nombre del expediente"]["valor"] == "Despido Lorenzo"
    valores = {k: x["valor"] for k, x in v.items()}
    g = rellenar.generar(alm, {"id": pid, "nombre": "Despido Lorenzo", "guardar": "carpeta", "salida": str(tmp_path / "salida")},
                         [A], r["nombre"], valores)
    t = _texto_docx(g["ruta"])
    assert "Yo, Marta Lorenzo Brito, con 12345678Z, firmo." in t
    assert "{{" not in t and "[falta: Fecha de inicio de la relación laboral]" in t
    assert "Fecha de inicio de la relación laboral" in g["faltan"]


def test_servidor_herramientas(tmp_path, monkeypatch):
    import servidor as srv
    import herramientas
    import transcripcion
    cli = srv.app.test_client()
    cab = {"X-Seudonimo-Token": srv.TOKEN, "Host": "127.0.0.1"}
    monkeypatch.setattr(srv.rutas, "SALIDAS", str(tmp_path / "Seudónimo"))
    r = cli.post("/api/ejemplo", headers=cab, json={}).get_json()
    pid = r["id"]
    assert r["nuevo"] and cli.post("/api/ejemplo", headers=cab, json={}).get_json() == {"id": pid, "nuevo": False}
    p = cli.get("/api/proyectos/%d" % pid, headers=cab).get_json()
    nombres = {a["nombre"] for a in p["archivos"]}
    assert "Juicio (grabación de la vista).m4a" in nombres and "Carta de despido (borrador).docx" in nombres
    s = cli.get("/api/proyectos/%d/sugerencias" % pid, headers=cab).get_json()["sugerencias"]
    ids = [x["id"] for x in s]
    assert ids[0].startswith("transcribir:") and "ordenar" in ids and "rellenar" in ids
    cli.post("/api/proyectos/%d/sugerencias/descartar" % pid, headers=cab, json={"id": "ordenar"})
    s = cli.get("/api/proyectos/%d/sugerencias" % pid, headers=cab).get_json()["sugerencias"]
    assert "ordenar" not in [x["id"] for x in s]
    # una transcripción hecha: su carpeta se puede abrir desde la aplicación (antes no se podía)
    audio = next(a["ruta"] for a in p["archivos"] if a["nombre"].endswith(".m4a"))
    d = {"clave": transcripcion.clave(audio), "audio": audio, "nombre": os.path.basename(audio), "duracion": 9.0, "creado": 0,
         "modelo": "small", "version": "x", "diarizado": False, "nombres": {}, "hablantes": ["H1"],
         "turnos": [{"hablante": "H1", "inicio": 0.0, "fin": 9.0, "texto": "Se abre la vista del procedimiento de despido."}]}
    transcripcion.escribir_archivos(d)
    transcripcion.guardar(pid, d)
    assert srv._permitida(d["word"])
    s = cli.get("/api/proyectos/%d/sugerencias" % pid, headers=cab).get_json()["sugerencias"]
    assert any(x["id"].startswith("resumen:") for x in s)
    # buscar: con los textos ya preparados, también en las transcripciones
    import textos
    for a in srv.ALM.archivos(pid):
        if a["admitido"] and a["ext"] in (".pdf", ".docx", ".eml"):
            textos.paginas(pid, a)
    b = cli.get("/api/buscar?q=Saavedra", headers=cab).get_json()
    assert {x["nombre"] for x in b["resultados"]} >= {"Carta de despido.pdf", "Contrato de trabajo.pdf"}
    b = cli.get("/api/buscar?q=procedimiento de despido", headers=cab).get_json()
    assert any(x["tipo"] == "transcripcion" and x["fragmentos"][0]["rotulo"] == "minuto 0:00" for x in b["resultados"])
    # las dos cartas parecen dos versiones: se sugiere compararlas
    s = cli.get("/api/proyectos/%d/sugerencias" % pid, headers=cab).get_json()["sugerencias"]
    comp = [x for x in s if x["id"].startswith("comparar:")]
    assert comp and "Carta de despido" in comp[0]["texto"]
    # el asistente encuentra la herramienta y busca en todos los expedientes
    ctx = {"almacen": srv.ALM, "gestor": srv.GESTOR, "proyecto": srv.ALM.proyecto(pid), "trabajo": None}
    r = herramientas.ejecutar("abrir_herramienta", {"herramienta": "comparar", "archivos": ["borrador", "Carta de despido.pdf"]}, ctx)
    assert r["plan"] and r["accion"] == "herramienta" and len(r["archivos"]) == 2
    r = herramientas.ejecutar("buscar_en_expedientes", {"consulta": "Saavedra"}, ctx)
    assert r["resultados"] and r["resultados"][0]["expediente"].startswith("Ejemplo")
    # plantillas
    pl = cli.get("/api/plantillas-word", headers=cab).get_json()["plantillas"]
    assert any(x["nombre"] == "Ficha del asunto (ejemplo).docx" for x in pl)
    assert cli.post("/api/proyectos/%d/comparar" % pid, headers=cab, json={"a": 1, "b": 1}).status_code == 400
