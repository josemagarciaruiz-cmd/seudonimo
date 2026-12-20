# -*- coding: utf-8 -*-
"""Pruebas unitarias del núcleo (sin modelo): python -m pytest pruebas"""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nucleo"))
os.environ.setdefault("SEUDONIMO_DATOS", tempfile.mkdtemp())

import motor  # noqa: E402
import registro  # noqa: E402


def test_etiquetas_estables_y_variantes():
    r = registro.Registro(1)
    r.incorporar([{"texto": "Lucía Ferrer Gil", "tipo": "PERSONA"}, {"texto": "FERRER GIL, LUCÍA", "tipo": "PERSONA"},
                  {"texto": "12345678Z", "tipo": "DNI"}])
    r.incorporar([{"texto": "12.345.678-Z", "tipo": "DNI"}])
    marcadores = {e["marcador"] for e in r.entidades}
    assert marcadores == {"[PERSONA_001]", "[DNI_001]"}
    t = motor.reemplazar_texto("Doña Lucía Ferrer Gil (DNI 12 345 678 Z). Ferrer Gil, Lucía.", r.mapa())
    assert "Ferrer" not in t and "12" not in t


def test_no_fusiona_homonimos_ni_nombres_de_pila():
    r = registro.Registro(1)
    r.incorporar([{"texto": "Lucía Ferrer Gil", "tipo": "PERSONA"}, {"texto": "Marcos Ferrer Cabrera", "tipo": "PERSONA"}])
    n = r.incorporar([{"texto": "Ferrer", "tipo": "PERSONA"}, {"texto": "Lucía", "tipo": "PERSONA"}])
    assert all(x["marcador"] not in ("[PERSONA_001]", "[PERSONA_002]") for x in n)
    assert r.entidades[-2].get("ambigua")


def test_descartados_no_vuelven():
    r = registro.Registro(1)
    r.incorporar([{"texto": "Oficina Técnica", "tipo": "DEPARTAMENTO"}])
    r.descartar(0)
    assert r.incorporar([{"texto": "Oficina Técnica", "tipo": "DEPARTAMENTO"}]) == []
    assert r.mapa() == []


def test_marcadores_no_son_datos():
    assert motor.detectar_regex("Código [CSV_001] y [PERSONA_002]") == []
    assert motor.MARCADOR_OCR.sub("#", "CSV: tcsv_001") == "CSV: #"
    assert motor.MARCADOR_OCR.sub("#", "persona 12 años") == "persona 12 años"
    # lecturas reales del OCR de Vision sobre marcadores tachados (regresión del 26/11/2026)
    for leido in ("ICCC.0011", "C.C.C.: ICCC.0011", "(PERSONA_002)", "[DNI.003]", "lIBAN_0011", "[CSV_001]"):
        assert "CCC" not in motor.MARCADOR_OCR.sub("#", leido).replace("C.C.C.", "")
        assert not motor.detectar_regex(motor.MARCADOR_OCR.sub(lambda m: " " * len(m.group(0)), leido))


def test_fragmentar_con_desfase_cambia_los_cortes():
    texto = "\n".join("línea %d con algo de texto" % i for i in range(400))
    a = motor.fragmentar(texto)
    b = motor.fragmentar(texto, desfase=1250)
    assert "".join(a) == "".join(b) == texto + "\n"
    assert len(a[0]) != len(b[0])


def test_cifrado_ida_y_vuelta():
    import cifrado
    datos = registro.Registro(7)
    datos.incorporar([{"texto": "Lucía Ferrer Gil", "tipo": "PERSONA"}])
    sellado = cifrado.cifrar(7, datos.a_bytes())
    assert b"Ferrer" not in sellado
    otra = registro.Registro.de_bytes(cifrado.descifrar(7, sellado), 7)
    assert otra.buscar("Lucía Ferrer Gil")["marcador"] == "[PERSONA_001]"
    cifrado.borrar_clave(7)


def test_validacion_estructural_y_variantes_ocr():
    assert not motor.valido("008", "TELEFONO") and motor.valido("628 111 222", "TELEFONO")
    assert not motor.valido("TELEO0 008", "TELEFONO")
    assert motor.valido("12.345.678-Z", "DNI") and motor.valido("X1234567L", "DNI") and not motor.valido("1234", "DNI")
    assert not motor.valido("Dña.", "PERSONA") and motor.valido("Lucía Ferrer", "PERSONA")
    for ruido in ("Diña", "Dna", "Dofia", "D./Diña", "D1ña", "Doña"):
        assert not motor.valido(ruido, "PERSONA"), ruido
    for nombre in ("Ana", "Eva", "Dina Ruiz", "Doménico"):
        assert motor.valido(nombre, "PERSONA"), nombre
    original = "Datos: DNI 5886S754Z y vive en Arrecife. D./Dña. Lucía Ferrer Gil"
    assert motor.variante_en("58865754Z", original) == "5886S754Z"     # el OCR del original leyó una S
    assert motor.variante_en("Diña", original) is None                  # ruido: no se parece a nada


def test_registro_rechaza_formas_imposibles():
    r = registro.Registro(2)
    assert r.incorporar([{"texto": "008", "tipo": "TELEFONO"}, {"texto": "Dña.", "tipo": "PERSONA"}]) == []


def test_listas_del_despacho_y_tipos_conservados():
    registro.fijar_listas([{"texto": "Tribunal Superior de Justicia de Canarias"}],
                          [{"texto": "Hoteles Volcán Azul S.L.", "tipo": "EMPRESA"}])
    try:
        texto = "Hoteles Volcán Azul S.L. recurre ante el Tribunal Superior de Justicia de Canarias."
        r = registro.Registro(1)
        r.incorporar(registro.de_la_lista(texto) + [{"texto": "Tribunal Superior de Justicia de Canarias", "tipo": "EMPRESA"},
                                                     {"texto": "Oficina Técnica", "tipo": "DEPARTAMENTO"}])
        assert [e["texto"] for e in r.mapa()] == ["Hoteles Volcán Azul S.L.", "Oficina Técnica"]
        r.conservar = {"DEPARTAMENTO"}
        assert [e["texto"] for e in r.mapa()] == ["Hoteles Volcán Azul S.L."]
    finally:
        registro.fijar_listas([], [])


def test_correo_eml_a_texto():
    import correo
    d = tempfile.mkdtemp()
    ruta = os.path.join(d, "c.eml")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("From: Ana Pérez <ana@ejemplo.es>\nSubject: Despido\nContent-Type: text/html; charset=utf-8\n\n"
                "<p>Me han despedido.<br>DNI 12345678Z</p>")
    salida, aviso = correo.a_texto(ruta, d)
    texto = open(salida, encoding="utf-8").read()
    assert salida.endswith(".txt") and "Ana Pérez" in texto and "12345678Z" in texto and "<p>" not in texto


def test_reidentificar_marcadores():
    import re
    r = registro.Registro(1)
    r.incorporar([{"texto": "Lucía Ferrer Gil", "tipo": "PERSONA"}, {"texto": "Ferrer Gil", "tipo": "PERSONA"}])
    marca = re.compile(r"\[\s*([A-Z][A-Z_]*_\d{1,4})\s*\]|(?<![\w\[])([A-Z][A-Z]+(?:_[A-Z]+)*_\d{3})(?![\w\]])")
    sal = marca.sub(lambda m: max(r.por_marcador("[%s]" % (m.group(1) or m.group(2)))["formas"], key=len),
                    "Según [PERSONA_001] y PERSONA_001.")
    assert sal == "Según Lucía Ferrer Gil y Lucía Ferrer Gil."


def test_sin_pensamiento_del_modelo():
    from proveedores.ollama import _sin_pensamiento, limpiar_pensamiento

    def flujo(trozos):
        for x in trozos:
            yield {"contenido": x}
        yield {"fin": True, "llamadas": []}
    salida = "".join(t.get("contenido", "") for t in _sin_pensamiento(flujo(["thou", "ght\nRazono…<chan", "nel|>El plan ", "está listo."])))
    assert salida == "El plan está listo."
    assert "".join(t.get("contenido", "") for t in _sin_pensamiento(flujo(["Hola, ", "qué tal"]))) == "Hola, qué tal"
    assert limpiar_pensamiento("thought\n<channel|>Texto") == "Texto"


def test_recortar_pdf_solo_unas_paginas():
    import formatos
    from reportlab.pdfgen import canvas
    d = tempfile.mkdtemp()
    ruta = os.path.join(d, "doc.pdf")
    c = canvas.Canvas(ruta)
    for i in range(1, 8):
        c.drawString(60, 780, "Contenido de la pagina %d" % i)
        c.showPage()
    c.save()
    salida = formatos.recortar_pdf(ruta, [6], d)
    paginas = formatos.extraer_paginas(salida, ".pdf")
    assert len(paginas) == 1 and "pagina 6" in paginas[0]
    assert formatos.texto_paginas([6, 7]) == "las páginas 6 y 7"
    try:
        formatos.recortar_pdf(ruta, [9], d)
        assert False, "debería fallar"
    except formatos.ErrorFormato as e:
        assert "7 páginas" in str(e)


def test_escritura_fallida_no_bloquea_la_base():
    import sqlite3
    import threading
    import almacen
    ruta = os.path.join(tempfile.mkdtemp(), "b.sqlite3")
    alm = almacen.Almacen(ruta)
    error = []

    def hilo():   # como un trabajo que escribe en un proyecto que ya no existe
        try:
            alm._x("INSERT INTO archivos(proyecto, carpeta, ruta, nombre) VALUES (?,?,?,?)", (999, 999, "x", "x"))
        except sqlite3.Error as e:
            error.append(e)
        alm._q("SELECT 1")          # el hilo sigue vivo con su conexión, como el gestor de trabajos
        evento.wait(5)

    evento = threading.Event()
    t = threading.Thread(target=hilo)
    t.start()
    time.sleep(0.3)
    otra = sqlite3.connect(ruta, timeout=1)
    otra.execute("CREATE TABLE IF NOT EXISTS prueba(x)")    # fallaría con «database is locked»
    otra.commit()
    evento.set()
    t.join()
    assert error


def test_colegiado_y_webs():
    hallados = {(e["tipo"], e["texto"]) for e in motor.detectar_regex(
        "Graduado Social nº 88. Colegiada nº 1234. Visita josemaria.ai o www.despacho-ejemplo.es/contacto. "
        "Importe 88,50 €. Sede en sede.seg-social.gob.es y www.boe.es. Escribe a ana@josemaria.ai")}
    assert ("COLEGIADO", "nº 88") in hallados and ("COLEGIADO", "Colegiada nº 1234") in hallados
    assert ("WEB", "josemaria.ai") in hallados and ("WEB", "www.despacho-ejemplo.es/contacto") in hallados
    assert not any("seg-social" in t or "boe.es" in t for _, t in hallados)
    assert ("EMAIL", "ana@josemaria.ai") in hallados
    mapa = [{"texto": "nº 88", "tipo": "COLEGIADO", "marcador": "[COLEGIADO_001]"}]
    assert motor.reemplazar_texto("nº 88 y 88,50 €", mapa) == "[COLEGIADO_001] y 88,50 €"


def test_partes_de_office_y_recorte_sin_restos():
    import zipfile
    import pytest
    docx = pytest.importorskip("docx")
    openpyxl = pytest.importorskip("openpyxl")
    pptx = pytest.importorskip("pptx")
    import formatos
    d = tempfile.mkdtemp()
    w = docx.Document()
    for i, t in enumerate(["Uno Ana Ruiz Gil", "Dos Pedro Sanz López", "Tres Lucía Ferrer Gil"]):
        if i:
            w.add_page_break()
        w.add_paragraph(t)
    w.save(os.path.join(d, "w.docx"))
    p = pptx.Presentation()
    for t in ["Uno Ana", "Dos Pedro Sanz", "Tres Lucía"]:
        p.slides.add_slide(p.slide_layouts[1]).shapes.title.text = t
    p.save(os.path.join(d, "p.pptx"))
    wb = openpyxl.Workbook()
    wb.active["A1"] = "Uno"
    wb.create_sheet("B")["A1"] = "Pedro Sanz López"
    wb.create_sheet("C")["A1"] = "Uno"
    wb.save(os.path.join(d, "x.xlsx"))
    for nombre in ("w.docx", "p.pptx", "x.xlsx"):
        ruta, ext = os.path.join(d, nombre), os.path.splitext(nombre)[1]
        assert len(formatos.extraer_paginas(ruta, ext)) == 3
        corte = formatos.recortar(ruta, ext, [1, 3], d)
        assert len(formatos.extraer_paginas(corte, ext)) == 2
        with zipfile.ZipFile(corte) as z:
            assert not any(b"Pedro" in z.read(n) for n in z.namelist())


def test_hojas_de_excel_renombradas_con_sus_formulas():
    import re
    import zipfile
    import pytest
    openpyxl = pytest.importorskip("openpyxl")
    import formatos
    d = tempfile.mkdtemp()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Nóminas Ana Ruiz"
    ws["B1"] = 1500
    wb.create_sheet("Resumen")["B1"] = "='Nóminas Ana Ruiz'!B1"
    ruta, salida = os.path.join(d, "l.xlsx"), os.path.join(d, "s.xlsx")
    wb.save(ruta)
    assert "Nóminas Ana Ruiz" in formatos.extraer_texto(ruta, ".xlsx")
    formatos.aplicar(ruta, salida, ".xlsx", [{"texto": "Ana Ruiz", "tipo": "PERSONA", "marcador": "[PERSONA_001]"}])
    with zipfile.ZipFile(salida) as z:
        todo = b"".join(z.read(n) for n in z.namelist()).decode("utf-8", "ignore")
    assert "Ana Ruiz" not in todo and "N&#243;minas Ana" not in todo
    assert openpyxl.load_workbook(salida).sheetnames == ["Nóminas PERSONA_001", "Resumen"]
    assert re.search(r"<f>'N(ó|&#243;)minas PERSONA_001'!B1</f>", todo)


def test_texto_en_imagenes_de_office():
    import io
    import zipfile
    import pytest
    import ocr
    if not ocr.DISPONIBLE:
        pytest.skip("sin OCR")
    docx = pytest.importorskip("docx")
    from PIL import Image, ImageDraw, ImageFont
    import formatos
    try:
        fuente = ImageFont.truetype("DejaVuSans.ttf", 36)
    except OSError:
        try:
            fuente = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 36)
        except OSError:
            pytest.skip("sin fuente para dibujar")
    im = Image.new("RGB", (900, 180), "white")
    ImageDraw.Draw(im).text((20, 60), "Firmado: Lucía Ferrer Gil", fill="black", font=fuente)
    b = io.BytesIO()
    im.save(b, "PNG")
    b.seek(0)
    d = tempfile.mkdtemp()
    w = docx.Document()
    w.add_paragraph("Carta.")
    w.add_picture(b)
    ruta, salida = os.path.join(d, "f.docx"), os.path.join(d, "s.docx")
    w.save(ruta)
    assert "Ferrer" in formatos.extraer_texto(ruta, ".docx")
    info = formatos.aplicar(ruta, salida, ".docx", [{"texto": "Lucía Ferrer Gil", "tipo": "PERSONA", "marcador": "[PERSONA_001]"}])
    assert info["imagenes_tapadas"] == 1
    assert "Ferrer" not in formatos.extraer_texto(salida, ".docx", verificar=True)


def test_copias_junto_a_los_originales_y_anteriores():
    import multipasada
    import registro as registro_mod
    import trabajos
    d = tempfile.mkdtemp()
    carpeta = os.path.join(d, "Clientes", "Ana Ruiz")
    os.makedirs(carpeta)
    orig = os.path.join(carpeta, "Carta Ana Ruiz.txt")
    open(orig, "w").write("Ana Ruiz")
    reg = registro_mod.Registro()
    reg.incorporar([{"texto": "Ana Ruiz", "tipo": "PERSONA", "origen": "regla"}], 1)
    docs = [{"id": 1, "ruta": orig, "rel": "Ana Ruiz/Carta Ana Ruiz.txt", "nombre": "Carta Ana Ruiz.txt"}]
    finales = []
    for i, estado in enumerate(("sin_hallazgos", "revision")):
        lote = multipasada.TrabajoLote("t%d" % i, docs, reg, destino=os.path.join(d, "informes", str(i)),
                                       guardar=trabajos.modo_guardar({"nombre": "P"}))
        lote.inicio = 0
        doc = lote.docs[0]
        doc.estado, doc.ext, doc.ext_original = estado, ".txt", ".txt"
        doc.salida = os.path.join(d, "copia%d.txt" % i)
        open(doc.salida, "w").write("[PERSONA_001]")
        lote.exportar()
        finales.append(doc.final)
    sal = os.path.join(carpeta, "Seudonimizados")
    assert os.path.dirname(finales[0]) == sal and "Ana Ruiz" not in os.path.basename(finales[0])
    assert finales[1].endswith("(seudonimizado - revisar).txt")
    assert sorted(os.listdir(sal)) == ["Anteriores", "Carta [PERSONA_001] (seudonimizado - revisar).txt", "Certificados"]
    assert len(os.listdir(os.path.join(sal, "Anteriores"))) == 1


def test_caras_y_logotipos_en_office():
    import io
    import zipfile
    import pytest
    import rostros
    if not rostros.DISPONIBLE:
        pytest.skip("sin detector de caras")
    docx = pytest.importorskip("docx")
    from docx.shared import Cm
    from PIL import Image
    import formatos
    foto = os.path.join(os.path.dirname(__file__), "datos", "astronauta.jpg")
    assert rostros.caras(Image.open(foto)), "no ha visto la cara"
    logo = io.BytesIO()
    Image.new("RGB", (300, 120), (20, 60, 140)).save(logo, "PNG")
    logo.seek(0)
    d = tempfile.mkdtemp()
    w = docx.Document()
    w.add_picture(logo, width=Cm(3))
    w.add_picture(foto, width=Cm(12))
    ruta, salida = os.path.join(d, "f.docx"), os.path.join(d, "s.docx")
    w.save(ruta)
    info = formatos.aplicar(ruta, salida, ".docx", [], {"logos": True})
    assert info["logos"] == 1 and info["caras"] == 1
    with zipfile.ZipFile(salida) as z:
        fotos = [Image.open(io.BytesIO(z.read(n))) for n in z.namelist() if n.startswith("word/media/")]
    grande = max(fotos, key=lambda i: i.width)
    assert not rostros.caras(grande.convert("RGB")), "la cara sigue a la vista"


def test_verificacion_de_caras_y_segundo_ciclo():
    """Una cara que la edición no tapó (aquí, con la opción desactivada) la ve la verificación,
    y con esas zonas el ciclo siguiente la tapa: en PDF y en Word."""
    import pytest
    import rostros
    if not rostros.DISPONIBLE:
        pytest.skip("sin detector de caras")
    from reportlab.pdfgen import canvas
    import formatos
    foto = os.path.join(os.path.dirname(__file__), "datos", "astronauta.jpg")
    d = tempfile.mkdtemp()
    pdf = os.path.join(d, "dni.pdf")
    c = canvas.Canvas(pdf)
    c.drawString(72, 780, "Copia del documento de identidad")
    c.drawImage(foto, 72, 400, 250, 250)
    c.save()
    copia = os.path.join(d, "c1.pdf")
    formatos.aplicar(pdf, copia, ".pdf", [], {"logos": False})
    caras = formatos.caras_en(copia, ".pdf")
    assert caras, "la verificación no ve la cara"
    extra = {p: [(r, "[CARA]") for r in rs] for p, rs in caras.items()}
    copia2 = os.path.join(d, "c2.pdf")
    formatos.aplicar(pdf, copia2, ".pdf", [], {"logos": False, "extra": extra})
    assert not formatos.caras_en(copia2, ".pdf")
    docx = pytest.importorskip("docx")
    from docx.shared import Cm
    w = docx.Document()
    w.add_picture(foto, width=Cm(12))
    ruta = os.path.join(d, "f.docx")
    w.save(ruta)
    s1 = os.path.join(d, "s1.docx")
    formatos.aplicar(ruta, s1, ".docx", [], {"logos": False})
    medios = formatos.caras_en(s1, ".docx")
    assert medios
    s2 = os.path.join(d, "s2.docx")
    formatos.aplicar(ruta, s2, ".docx", [], {"logos": False, "extra_medios": medios})
    assert not formatos.caras_en(s2, ".docx")


def test_riesgo_por_contexto_reglas_modelo_y_generalizacion():
    import contexto
    import proveedores
    texto = ("[PERSONA_001], de 54 años, trabaja como jefa de almacén en el centro de Arrecife desde el "
             "3 de marzo de 2015 con un salario de 1.832,45 €. Tiene una antigüedad de 11 años. "
             "Está de baja desde el 12/02/2026 por un trastorno adaptativo.")
    r = {(h["categoria"], h["texto"]) for h in contexto.por_reglas(texto)}
    assert ("edad", "54 años") in r and ("fecha", "3 de marzo de 2015") in r and ("fecha", "12/02/2026") in r
    assert ("importe", "1.832,45 €") in r and not any(t == "11 años" for _, t in r)

    class Falso:
        def estructurado(self, modelo, mensajes, esquema):
            return {"datos": [{"texto": "jefa de almacén", "categoria": "puesto", "generalizado": "mando intermedio"},
                              {"texto": "Arrecife", "categoria": "lugar", "generalizado": "un municipio de Lanzarote"},
                              {"texto": "trastorno adaptativo", "categoria": "salud", "generalizado": "un proceso de salud mental"},
                              {"texto": "inventado por el modelo", "categoria": "otro", "generalizado": "x"},
                              {"texto": "[PERSONA_001]", "categoria": "otro", "generalizado": "alguien"}]}
    antes = proveedores.actual
    proveedores.actual = lambda: Falso()
    try:
        a = contexto.analizar(texto)
    finally:
        proveedores.actual = antes
    textos = {h["texto"] for h in a["hallazgos"]}
    assert {"jefa de almacén", "Arrecife", "trastorno adaptativo", "54 años"} <= textos
    assert "inventado por el modelo" not in textos and "[PERSONA_001]" not in textos
    assert a["nivel"] == "alto"
    mapa = contexto.como_mapa([{"texto": "54 años", "reemplazo": "entre 50 y 59 años"},
                               {"texto": "Arrecife", "reemplazo": "un municipio de Lanzarote"}])
    assert motor.reemplazar_texto(texto, mapa).startswith("[PERSONA_001], de entre 50 y 59 años, trabaja como jefa de almacén en el centro de un municipio de Lanzarote")


def test_contexto_no_repite_lo_ya_generalizado_ni_duplica():
    import contexto
    import proveedores

    class Falso:
        def estructurado(self, modelo, mensajes, esquema):
            return {"datos": [{"texto": "un proceso de salud mental", "categoria": "salud", "generalizado": "algo"},
                              {"texto": "desde el 12/02/2026", "categoria": "fecha", "generalizado": "desde 2026"}]}
    antes = proveedores.actual
    proveedores.actual = lambda: Falso()
    try:
        a = contexto.analizar("De entre 50 y 59 años, de baja desde el 12/02/2026 por un proceso de salud mental.",
                              aplicadas=[{"texto": "trastorno adaptativo", "reemplazo": "un proceso de salud mental"},
                                         {"texto": "54 años", "reemplazo": "entre 50 y 59 años"}])
    finally:
        proveedores.actual = antes
    assert [(h["categoria"], h["texto"]) for h in a["hallazgos"]] == [("fecha", "12/02/2026")]


def test_contexto_unicidad_por_regla_y_con_generalizaciones_previas():
    import contexto
    import proveedores
    r = {(h["texto"], h["generalizado"]) for h in contexto._unicidad(
        "Es la única mujer con categoría de jefa de almacén en la isla dentro del grupo empresarial. "
        "Era la más antigua de la plantilla. Es el único que habla alemán en la oficina. "
        "La única prueba aportada es el correo. Lo único que consta es la carta.")}
    assert ("la única mujer con categoría de jefa de almacén en la isla dentro del grupo empresarial",
            "una mujer con categoría de jefa de almacén") in r
    assert ("la más antigua de la plantilla", "una de las personas con más antigüedad") in r
    assert ("el único que habla alemán en la oficina", "alguien que habla alemán") in r
    assert len(r) == 3            # ni «la única prueba» ni «lo único que consta»

    class Falso:
        def estructurado(self, modelo, mensajes, esquema):
            # el modelo señala un trozo de la misma frase y propone algo que sigue siendo único
            return {"datos": [{"texto": "única mujer con categoría de mando intermedio en la isla", "categoria": "unico",
                               "generalizado": "única persona con categoría de mando intermedio en la zona"}]}
    assert contexto._sin_unicidad("única persona con categoría de mando intermedio en la zona") == "una persona con categoría de mando intermedio"
    antes = proveedores.actual
    proveedores.actual = lambda: Falso()
    try:
        # segunda pasada: la copia ya lleva «mando intermedio» en lugar de «jefa de almacén»
        copia = "Es la única mujer con categoría de mando intermedio en la isla dentro del grupo empresarial."
        a = contexto.analizar(copia, aplicadas=[{"texto": "jefa de almacén", "reemplazo": "mando intermedio",
                                                 "categoria": "puesto"}])
    finally:
        proveedores.actual = antes
    h = [x for x in a["hallazgos"] if x["categoria"] == "unico"]
    assert len(h) == 1            # el trozo que señala el modelo está dentro de la frase de la regla
    assert h[0]["recomendado"] and h[0]["generalizado"] == "una mujer con categoría de mando intermedio"
    assert h[0]["original"] == "la única mujer con categoría de jefa de almacén en la isla dentro del grupo empresarial"
    original = "Es la única mujer con categoría de jefa de almacén en la isla dentro del grupo empresarial."
    mapa = contexto.como_mapa([{"texto": "jefa de almacén", "reemplazo": "mando intermedio"},
                               {"texto": h[0]["original"], "reemplazo": h[0]["generalizado"]}])
    assert motor.reemplazar_texto(original, mapa) == "Es una mujer con categoría de mando intermedio."


def test_tapar_a_mano_dentro_de_una_generalizacion():
    import multipasada
    base = [{"texto": "proceso", "tipo": "OTRO", "marcador": "[OTRO_001]"}]
    mapa = multipasada.mapa_completo(base, [{"texto": "trastorno adaptativo", "reemplazo": "un proceso de salud mental"}])
    original = "Está de baja por un trastorno adaptativo derivado del conflicto."
    assert motor.reemplazar_texto(original.replace("un trastorno", "trastorno"), mapa) == \
        "Está de baja por un [OTRO_001] de salud mental derivado del conflicto."


def test_zona_manual_del_rotulador_se_tapa_en_la_copia(tmp_path):
    import formatos
    from reportlab.pdfgen import canvas
    import multipasada
    import pdfdoc
    ruta = str(tmp_path / "doc.pdf")
    c = canvas.Canvas(ruta, pagesize=(595, 842))
    c.drawString(72, 760, "Cabecera de la empresa")
    c.drawString(72, 700, "Texto que se queda a la vista")
    c.save()
    # el rotulador tapa la cabecera (coordenadas de pantalla: origen arriba a la izquierda)
    doc = multipasada.TrabajoDocumento({"id": 7, "ruta": ruta, "rel": "doc.pdf", "nombre": "doc.pdf"}, None,
                                       {"zonas": {"7": [{"id": "a1", "pagina": 1, "rect": [60, 842 - 775, 300, 842 - 750]}]}}, str(tmp_path))
    doc._sembrar_zonas_manuales()
    assert 0 in doc.zonas_extra and doc.zonas_extra[0][0][1] == multipasada.MARCA_MANUAL
    salida = str(tmp_path / "copia.pdf")
    formatos.aplicar(ruta, salida, ".pdf", [], {"logos": False, "extra": doc.zonas_extra})
    texto = formatos.extraer_paginas(salida, ".pdf")[0]
    assert "Cabecera" not in texto and "a la vista" in texto and "[TAPADO]" in texto
    with pdfdoc.abrir(salida) as d:
        assert len(d) == 1 and d[0].renderizar(50).size[0] > 0


def test_zona_manual_entra_en_la_tabla_de_correspondencias(tmp_path):
    """Lo tapado a mano con el rotulador figura en la tabla con su etiqueta y lo que tapa; la copia
    lleva esa misma etiqueta en la zona; al quitar la zona deja de figurar."""
    import formatos
    from reportlab.pdfgen import canvas
    import multipasada
    import registro as registro_mod
    ruta = str(tmp_path / "doc.pdf")
    c = canvas.Canvas(ruta, pagesize=(595, 842))
    c.drawString(72, 760, "Bodega Inventada Lanzarote")
    c.drawString(72, 700, "Texto que se queda a la vista")
    c.drawString(72, 640, "Mario Ficticio Prueba")
    c.save()
    r = registro_mod.Registro(1)
    r.incorporar([{"texto": "Mario Ficticio Prueba", "tipo": "PERSONA"}], 7)
    zonas = [{"id": "a1", "pagina": 1, "rect": [60, 842 - 775, 300, 842 - 750]},   # texto nuevo
             {"id": "b2", "pagina": 1, "rect": [60, 842 - 655, 300, 842 - 630]},   # dato ya registrado
             {"id": "c3", "pagina": 1, "rect": [400, 400, 500, 450]}]              # zona en blanco (foto, sello)
    doc = multipasada.TrabajoDocumento({"id": 7, "ruta": ruta, "rel": "doc.pdf", "nombre": "doc.pdf"}, r,
                                       {"zonas": {"7": zonas}}, str(tmp_path))
    doc.ruta, doc.ext = ruta, ".pdf"
    doc._sembrar_zonas_manuales()
    marcas = r.marcadores_de_zonas(7)
    assert marcas["b2"] == "[PERSONA_001]" and marcas["a1"] == "[OTRO_001]" and marcas["c3"] == "[OTRO_002]"
    tabla = {f["marcador"]: f for f in r.tabla()}
    assert tabla["[OTRO_001]"]["formas"] == ["Bodega Inventada Lanzarote"]
    assert tabla["[OTRO_001]"]["detectado_por"] == ["Tapado a mano"]
    assert "sin texto legible" in tabla["[OTRO_002]"]["formas"][0] and "página 1" in tabla["[OTRO_002]"]["formas"][0]
    assert len(tabla) == 3
    # se tapa por su zona: el texto no se busca en el resto de documentos
    assert all(m["marcador"] != "[OTRO_001]" for m in r.mapa())
    salida = str(tmp_path / "copia.pdf")
    formatos.aplicar(ruta, salida, ".pdf", r.mapa(), {"logos": False, "extra": doc.zonas_extra})
    texto = formatos.extraer_paginas(salida, ".pdf")[0]
    assert "Bodega" not in texto and "[OTRO_001]" in texto and "a la vista" in texto
    # la tabla se guarda cifrada y se recupera igual
    r2 = registro_mod.Registro.de_bytes(r.a_bytes(), 1)
    assert r2.marcadores_de_zonas(7) == marcas and len(r2.tabla()) == 3 and r2.buscar("Bodega Inventada Lanzarote") is None
    # quitar la zona (✕): sale de la tabla; volver a taparla: recupera su etiqueta
    r.sincronizar_zonas(7, ["7:b2", "7:c3"])
    assert "[OTRO_001]" not in {f["marcador"] for f in r.tabla()} and "a1" not in r.marcadores_de_zonas(7)
    assert r.anadir_zona(7, "7:a1", "Bodega Inventada Lanzarote", "") == "[OTRO_001]"
    # dos zonas con el mismo texto comparten etiqueta; la forma del dato da el tipo
    assert r.anadir_zona(7, "7:d4", "Bodega  Inventada Lanzarote", "") == "[OTRO_001]"
    assert r.anadir_zona(7, "7:e5", "12345678Z", "") == "[DNI_001]"


def test_marca_de_agua_en_diagonal_fuera_del_visor(tmp_path):
    """Una marca de agua girada da cajas enormes que tapaban las palabras en el visor: se quitan."""
    from reportlab.pdfgen import canvas
    import pdfdoc
    ruta = str(tmp_path / "marca.pdf")
    c = canvas.Canvas(ruta, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    for i in range(20):
        c.drawString(72, 760 - 14 * i, "La persona trabajadora prestará sus servicios como camarera de pisos")
    c.saveState()
    c.translate(300, 420)
    c.rotate(35)
    c.setFont("Helvetica-Bold", 60)
    c.drawCentredString(0, 0, "DOCUMENTO FICTICIO")
    c.restoreState()
    c.save()
    with pdfdoc.abrir(ruta) as d:
        todas = [w[4] for w in d[0].palabras()]
        lectura = [w[4] for w in pdfdoc.palabras_de_lectura(d[0])]
    assert "DOCUMENTO" in todas and "DOCUMENTO" not in lectura and "FICTICIO" not in lectura
    assert lectura.count("camarera") == 20


def test_zonas_manuales_del_proyecto():
    import trabajos
    assert trabajos.zonas_manuales({"zonas": None}) == {}
    assert trabajos.zonas_manuales({"zonas": "no es json"}) == {}
    assert trabajos.zonas_manuales({"zonas": '{"7": [{"id": "a", "pagina": 1, "rect": [1, 2, 3, 4]}]}'})["7"][0]["pagina"] == 1


def test_vista_office_solo_si_hay_programa():
    import oficina
    # en este equipo de pruebas no hay Office: la copia se ve en texto y a_pdf no hace nada
    assert oficina.programa(".txt") is None
    if oficina.programa(".docx") is None:
        assert oficina.a_pdf("/no/existe.docx") is None


def test_equipo_semaforo(monkeypatch):
    """¿Llega este ordenador? Verde, amarillo y rojo según memoria, espacio, procesador y gráfica."""
    import equipo
    import rutas

    def fijar(mac=False, win=False, mem=16.0, cpu_ok=True, graficas=(), libre=100.0, so_ok=True):
        monkeypatch.setattr(rutas, "ES_MAC", mac)
        monkeypatch.setattr(rutas, "ES_WINDOWS", win)
        monkeypatch.setattr(equipo, "espacio_libre_gb", lambda: libre)
        monkeypatch.setattr(equipo, "_fijos", lambda: {"memoria_gb": mem, "procesador": "X", "procesador_ok": cpu_ok,
                                                       "sistema": "S", "sistema_ok": so_ok, "graficas": list(graficas)})

    fijar(mac=True, mem=16)
    assert equipo.comprobar(False, False)["nivel"] == "verde"
    fijar(mac=True, mem=8)
    r = equipo.comprobar(False, False)
    assert r["nivel"] == "rojo" and "8 GB" in r["motivos"][0]
    fijar(mac=True, mem=12)
    assert equipo.comprobar()["nivel"] == "amarillo"
    fijar(mac=True, cpu_ok=False)
    assert "Intel" in equipo.comprobar()["motivos"][0]
    fijar(mac=True, libre=10)
    r = equipo.comprobar(False, False)
    assert r["nivel"] == "rojo" and r["espacio_necesario_gb"] == 16
    fijar(mac=True, libre=10)
    assert equipo.comprobar(True, True)["nivel"] == "verde"       # ya está todo descargado
    fijar(win=True, mem=16, graficas=[{"nombre": "Intel UHD", "vram_gb": None, "acelera": False}])
    r = equipo.comprobar()
    assert r["nivel"] == "amarillo" and "tarjeta gráfica" in r["motivos"][0]
    fijar(win=True, mem=32, graficas=[{"nombre": "NVIDIA RTX 4060", "vram_gb": 8, "acelera": True}])
    assert equipo.comprobar()["nivel"] == "verde"
    fijar(win=True, mem=32, graficas=[{"nombre": "NVIDIA RTX 4060", "vram_gb": 8, "acelera": True}], so_ok=False)
    assert "Windows Update" in equipo.comprobar()["motivos"][0]


def test_caso_sintetico(tmp_path):
    """El caso sintético conserva fechas, cuantías y datos médicos y quita nombres, DNI, lugares y empresa."""
    import re
    import zipfile
    import xml.dom.minidom
    import proveedores
    import sintetico
    doc = tmp_path / "Resolución INSS.txt"
    doc.write_text("Doña Marta Lorenzo Brito, DNI 12345678Z, con domicilio en Arrecife (Las Palmas), solicitó el "
                   "15/01/2026 la incapacidad permanente. El INSS dictó resolución el 03/03/2026 denegándola. "
                   "Diagnóstico: hernia discal L4-L5 con radiculopatía. Base reguladora 1.523,40 euros. "
                   "Trabaja en Distribuciones Atlánticas SL como responsable de almacén.", encoding="utf-8")

    class Falso:
        def estructurado(self, modelo, mensajes, esquema, opciones=None):
            props = esquema.get("properties", {})
            txt = mensajes[-1]["content"]
            if "hechos" in props:
                return {"hechos": [
                    {"fecha": "03/03/2026", "pagina": 1, "tipo": "resolucion",
                     "hecho": "El INSS de Las Palmas denegó a Marta Lorenzo Brito la incapacidad permanente."},
                    {"fecha": "15/01/2026", "pagina": 1, "tipo": "procedimiento",
                     "hecho": "La persona trabajadora, con DNI 12345678Z, solicitó la incapacidad permanente."},
                    {"fecha": "", "pagina": 7, "tipo": "medico",
                     "hecho": "Presenta hernia discal L4-L5 con radiculopatía; base reguladora de 1.523,40 euros."},
                    {"fecha": "", "pagina": 1, "tipo": "laboral",
                     "hecho": "Presta servicios en Distribuciones Atlánticas SL como responsable de almacén."},
                    {"fecha": "3/3/26", "pagina": 1, "tipo": "resolucion",
                     "hecho": "El INSS de Las Palmas denegó a Marta Lorenzo Brito la incapacidad permanente."}]}
            if "resumen" in props:
                return {"resumen": "Caso de Marta Lorenzo Brito, de Arrecife: el 03/03/2026 se denegó la incapacidad.",
                        "cuestiones": ["Plazo de la reclamación previa frente a la resolución de 03/03/2026."]}
            if "datos" in props:
                return {"datos": [{"texto": m.group(0), "tipo": "PERSONA"} for m in re.finditer(r"Marta Lorenzo Brito", txt)]}
            return {}
    antes = proveedores.actual
    proveedores.actual = lambda: Falso()
    try:
        archivos = [{"id": 1, "ruta": str(doc), "rel": doc.name}]
        mapa = [{"texto": "Distribuciones Atlánticas SL", "tipo": "EMPRESA", "marcador": "[EMPRESA_001]"},
                {"texto": "03/03/2026", "tipo": "OTRO", "marcador": "[OTRO_001]"}]
        c = sintetico.Caso({"id": 99, "nombre": "Prueba"}, archivos, mapa, "falso")
        e = c.ejecutar(str(tmp_path / "salida"))
    finally:
        proveedores.actual = antes
    assert e["fase"] == "hecho", e
    r = e["resultado"]
    texto = r["texto"]
    for prohibido in ("Marta", "Lorenzo", "12345678Z", "Arrecife", "Las Palmas", "Distribuciones", "Resolución INSS.txt"):
        assert prohibido not in texto, prohibido
    for exigido in ("03/03/2026", "15/01/2026", "1.523,40", "hernia discal L4-L5", "responsable de almacén", "la empresa"):
        assert exigido in texto, exigido
    assert len(r["hechos"]) == 4                               # el repetido (3/3/26) se ha quitado
    assert [h["fecha"] for h in r["hechos"][:2]] == ["15/01/2026", "03/03/2026"]
    assert r["hechos"][2]["pagina"] == 1                       # una página que no existe pasa a la del trozo
    assert os.path.getsize(r["pdf"]) > 1000
    with zipfile.ZipFile(r["docx"]) as z:
        xml.dom.minidom.parseString(z.read("word/document.xml"))
        assert "Marta" not in z.read("word/document.xml").decode("utf-8")
    assert not os.path.exists(os.path.splitext(r["docx"])[0] + ".json")   # la clave de archivos no va junto al Word
    assert sintetico.previos(99) and sintetico.cargar(99, r["id"])["texto"] == texto
    assert all(not h["comprobar"] for h in r["hechos"])
    assert sintetico.cifras_sin_respaldo("Base de 1.111,81 € e importe de 1.523,40 €.", ["Base reguladora 1523,40 euros"], 1) == ["1.111,81"]
    assert sintetico.cifras_sin_respaldo("Importe de 8.188,43 €.", ["Total 8.188, 43"], 1) == []
    limpio = sintetico.limpiar("Doña Ana Gil, de Tías, con domicilio en Calle Mayor 3, Arrecife, 28 de noviembre de 2026. La trabajadora "
                               "nació el 01/02/1970.", [{"texto": "Ana Gil", "tipo": "PERSONA"}, {"texto": "01/02/1970", "tipo": "F_NACIMIENTO"}])
    assert "28 de noviembre de 2026" in limpio and "1970" not in limpio and "Doña" not in limpio and "Tías" not in limpio
    assert "La persona trabajadora" in limpio
    limpio = sintetico.limpiar("Administrativo para el cabildo; seguimiento en el Servicio Canario de la Salud. Tratamiento: Captopril 25 mg, "
                               "Etonogestrel 0.12 mg, Etinilestradiol 0.015 mg y Sertralina 50 mg. Trabaja en la su centro de trabajo.")
    assert "cabildo" not in limpio.lower() and "Canario" not in limpio and "una administración pública" in limpio
    assert "Etonogestrel" not in limpio and "Etinilestradiol" not in limpio and "Captopril 25 mg" in limpio and "Sertralina 50 mg" in limpio
    assert "la su" not in limpio and "un centro de trabajo" in limpio
    assert sintetico._fecha_normal("05/2026") == "05/2026" and sintetico._clave_fecha("05/2026") < sintetico._clave_fecha("01/06/2026")
    assert sintetico._parecidos("La persona trabajadora cuenta con antigüedad en la empresa desde el 12/12/2000.",
                                "La persona trabajadora tiene una fecha de antigüedad de 12/12/2000.")
    assert not sintetico._parecidos("La base de cotización es de 2.222,95 €.", "La base de cotización es de 3.333,68 €.")
    limpio = sintetico.limpiar("Categoría de auxiliar administrativa. La jefa de sala avisó a una encargada. Retención de 3.535,09 %; IRPF del 15,68%.")
    assert "administrativa" not in limpio and "El jefe de sala" in limpio and "un encargado" in limpio
    assert "3.535,09 €" in limpio and "15,68%" in limpio


def test_caso_sintetico_respuesta_cortada_se_parte():
    """Si el modelo devuelve una respuesta vacía o cortada, el trozo se parte en dos y no se pierden hechos."""
    import sintetico
    llamadas = []

    class Falso:
        def estructurado(self, modelo, mensajes, esquema, opciones=None):
            txt = mensajes[-1]["content"]
            llamadas.append((len(txt), (opciones or {}).get("num_predict")))
            if len(txt) > 3000:
                return {}                                   # como una respuesta cortada por el tope
            pags = [int(x) for x in re.findall(r"\[\[Página (\d+)\]\]", txt)]
            return {"hechos": [{"fecha": "", "pagina": pags[-1], "tipo": "otro", "hecho": "Hecho de la página %d del documento." % pags[-1]}]}
    import re
    texto = "".join("[[Página %d]]\n%s\n" % (n, "texto de relleno " * 100) for n in (1, 2, 3))
    c = sintetico.Caso({"id": 1, "nombre": "x"}, [], [])
    hechos = c._extraer(Falso(), texto)
    assert len(hechos) >= 2 and {h["pagina"] for h in hechos} >= {1, 3}
    assert all(n == sintetico.SALIDA_HECHOS for _, n in llamadas)


def test_caso_sintetico_trozo_vacio_se_pregunta_por_paginas():
    """Una hoja genérica junto a otra con hechos puede dejar el trozo vacío: se reintenta página a página."""
    import re
    import sintetico

    class Falso:
        def estructurado(self, modelo, mensajes, esquema, opciones=None):
            txt = mensajes[-1]["content"]
            pags = re.findall(r"\[\[Página (\d+)\]\]", txt)
            if len(pags) > 1:
                return {"hechos": []}
            return {"hechos": [{"fecha": "10/04/2026", "pagina": int(pags[0]), "tipo": "resolucion", "hecho": "Acuse de la página %s." % pags[0]}]}
    texto = "[[Página 4]]\n%s\n[[Página 5]]\n%s\n" % ("protección de datos " * 20, "acuse de notificación " * 20)
    hechos = sintetico.Caso({"id": 1, "nombre": "x"}, [], [])._extraer(Falso(), texto)
    assert [h["pagina"] for h in hechos] == [4, 5]


def test_caso_sintetico_filas_cifras_cruzadas_y_discrepancias():
    """Filas por posición, cifras atribuidas al concepto equivocado y datos que no coinciden entre documentos."""
    import formatos
    import sintetico
    from pdfdoc import Rect
    filas = formatos.filas_por_posicion([(Rect(50, 100, 150, 110), "SALARIO BASE"), (Rect(50, 115, 150, 125), "PLUS TRANSPORTE"),
                                         (Rect(300, 101, 350, 111), "1.050,00"), (Rect(300, 116, 350, 126), "156,11")])
    assert filas.splitlines() == ["SALARIO BASE | 1.050,00", "PLUS TRANSPORTE | 156,11"]
    pags = [filas]
    assert sintetico.cifras_sin_respaldo("Salario base de 1.050,00 € y plus de transporte de 156,11 €.", pags, 1) == []
    assert sintetico.cifras_sin_respaldo("Salario base de 156,11 € y plus de transporte de 1.050,00 €.", pags, 1) == ["156,11", "1.050,00"]
    hechos = [{"hecho": "La persona trabajadora ostenta la categoría profesional de empleados administrativos en el régimen general.", "doc": 1, "pagina": 1},
              {"hecho": "La persona trabajadora ostenta la categoría de auxiliar administrativo.", "doc": 3, "pagina": 3},
              {"hecho": "La persona trabajadora tiene la categoría de auxiliar administrativo y antigüedad desde el 12/12/2000.", "doc": 4, "pagina": 4},
              {"hecho": "Cuenta con antigüedad reconocida desde el 02/12/2000.", "doc": 4, "pagina": 1}]
    d = {x["dato"]: x for x in sintetico.discrepancias(hechos)}
    assert len(d["Categoría profesional"]["valores"]) == 2 and len(d["Fecha de antigüedad"]["valores"]) == 2
    assert "Base reguladora" not in d
    pie = ["REMUNERACION TOTAL | BASE CONTINGENCIAS COMUNES | TOTAL DEVENGADO\n2.237,33 | 1.234,56 | 2.237,33\nLIQUIDO A PERCIBIR\n1.900,10"]
    assert sintetico.cifras_sin_respaldo("Total devengado de 2.237,33 € y líquido a percibir de 1.900,10 €.", pie, 1) == []
    assert sintetico.cifras_sin_respaldo("Líquido a percibir de 1.234,56 €.", pie, 1) == ["1.234,56"]


def test_caso_sintetico_fechas_y_generalizacion():
    import sintetico
    pags = ["Nómina AGOSTO 2026. Periodo del 01 al 31 de agosto de 2026. Notificado 10-04-2026. Del 11 al 30 de abril de 2026."]
    assert sintetico.fechas_sin_respaldo("Del 01/08/2026 al 31/08/2026; el 10/04/2026; 11/04/2026 al 30/04/2026.", pags) == []
    assert sintetico.fechas_sin_respaldo("Periodo del 01/08/2024 al 31/08/2024; 05/2026.", pags) == ["01/08/2024", "31/08/2024", "05/2026"]
    g = sintetico.generalizacion_sintetica({"texto": "fallecimiento de su madre", "categoria": "familia", "generalizado": "hecho familiar"})
    assert sintetico.aplicar_generalizacion("Angustia por el fallecimiento de su madre.", "fallecimiento de su madre", g) == "Angustia por el fallecimiento de un familiar."
    d = "madre por Parkinson"
    assert sintetico.aplicar_generalizacion("Empeoramiento de la madre por Parkinson.", d,
                                            sintetico.generalizacion_sintetica({"texto": d, "categoria": "familia"})) == "Empeoramiento de un familiar por Parkinson."
    assert sintetico.generalizacion_sintetica({"texto": "diestra", "categoria": "rasgo", "generalizado": "una lateralidad"}) == "diestra"
    assert sintetico.generalizacion_sintetica({"texto": "grupo 4", "categoria": "unico", "generalizado": "un grupo"}) == "grupo 4"
    hechos = [{"hecho": "Percibe complemento de antigüedad y diferencia de categoría o incapacidad temporal.", "doc": 5, "pagina": 3},
              {"hecho": "Tiene la categoría de auxiliar administrativo.", "doc": 3, "pagina": 3}]
    assert sintetico.discrepancias(hechos) == []
    assert sintetico.fechas_sin_respaldo("Trienio 16/04/2023; 11/2021; Ley 36/2011; Ley 10/2021.",
                                         ["12/12/2000|16/04/1999| 8 - 16/04/2023 CONSULTA EN NOVIEMBRE/2021"]) == []
    assert sintetico.generalizacion_sintetica({"texto": "muy ansiosa, con tendencia al llanto", "categoria": "rasgo", "generalizado": "x"}) == "muy ansiosa, con tendencia al llanto"
    assert sintetico.generalizacion_sintetica({"texto": "situación familiar", "categoria": "familia", "generalizado": "situación personal"}) == "situación familiar"
    assert "rasgo" not in sintetico.GENERALIZAR


def test_caso_sintetico_nominas_plantillas_y_correcciones(tmp_path):
    import json as _json
    import proveedores
    import sintetico
    pie = ("CONCEPTOS | UNIDADES | DEVENGOS | DEDUCCIONES\nSALARIO BASE | 30,00 | 1.050,00\n"
           "REMUNERACION TOTAL | BASE CONTINGENCIAS COMUNES BASE HORAS EXTRAS ESTRUC. TOTAL DEVENGADO\n"
           "2.715,00 | 2.715,00 | 2.640,00\nTOTAL A DEDUCIR\n560,00\nLIQUIDO A PERCIBIR\n2.080,00\n"
           "Del 01 al 31 de agosto de 2026")
    assert sintetico.es_nomina(pie) and not sintetico.es_nomina("Resolución del INSS por la que se deniega.")
    ok = sintetico.hecho_de_nomina({"periodo": "08/2026", "total_devengado": "2.640,00", "total_a_deducir": "560,00",
                                    "liquido": "560,00", "base_contingencias_comunes": "2.715,00"}, [pie], 1)
    assert ok["cuadra"] and "líquido a percibir de 2.080,00 €" in ok["hecho"] and ok["fecha"] == "08/2026"
    assert ok["hecho"].startswith("Nómina de agosto de 2026: total devengado de 2.640,00 €")
    raro = sintetico.hecho_de_nomina({"periodo": "", "total_devengado": "2.640,00", "total_a_deducir": "",
                                      "liquido": "9.999,99", "base_contingencias_comunes": "1,00"}, [pie], 1)
    assert raro["fecha"] == "08/2026" and "9.999,99" not in raro["hecho"] and "1,00" not in raro["hecho"]
    assert sintetico.rx_en_original("1.234,56").search("BASE | 1234, 56 |") and sintetico.rx_en_original("10/04/2026").search("10-04-26")

    doc = tmp_path / "nomina.txt"
    doc.write_text("Resolución del INSS de 09/04/2026 que deniega la incapacidad permanente.\n" + pie, encoding="utf-8")

    class Falso:
        def estructurado(self, modelo, mensajes, esquema, opciones=None):
            props = esquema.get("properties", {})
            if "hechos" in props:
                assert "ES UN ASUNTO DE INCAPACIDAD" in mensajes[0]["content"]
                return {"hechos": [{"fecha": "09/04/2026", "pagina": 1, "tipo": "resolucion", "hecho": "El INSS deniega la incapacidad permanente."},
                                   {"fecha": "01/08/2026", "pagina": 1, "tipo": "retribucion", "hecho": "Nómina de agosto con un líquido de 560,00 €."}]}
            if "periodo" in props:
                return {"periodo": "08/2026", "total_devengado": "2.640,00", "total_a_deducir": "560,00", "liquido": "2.080,00",
                        "base_contingencias_comunes": "2.715,00"}
            if "resumen" in props:
                return {"resumen": "Denegación de la incapacidad.", "cuestiones": ["Plazo."]}
            if "constan" in props:
                clave = props["constan"]["items"]["properties"]["dato"]["enum"]
                assert "1. 09/04/2026" in mensajes[-1]["content"]
                return {"constan": [{"dato": d, "hecho": 99 if d == "Edad" else 1} for d in clave if d != "Base reguladora"]}
            return {}
    antes = proveedores.actual
    proveedores.actual = lambda: Falso()
    try:
        c = sintetico.Caso({"id": 77, "nombre": "x", "plantilla": "seguridad_social"}, [{"id": 1, "ruta": str(doc), "rel": "nomina.txt"}], [], "falso")
        e = c.ejecutar(str(tmp_path / "salida"))
    finally:
        proveedores.actual = antes
    assert e["fase"] == "hecho", e
    r = e["resultado"]
    assert r["plantilla"] == "seguridad_social" and r["faltan"] == ["Base reguladora", "Edad"]
    textos = [h["hecho"] for h in r["hechos"]]
    assert not any("560,00 €." in t and "líquido de 560,00" in t for t in textos)          # el líquido cruzado se ha sustituido
    assert any(t.startswith("Nómina de agosto de 2026") and "2.080,00" in t for t in textos)
    assert "DATOS QUE NO CONSTAN" in r["texto"] and "Asunto: Incapacidad o Seguridad Social" in r["texto"]
    i = next(k for k, h in enumerate(r["hechos"]) if "deniega" in h["hecho"])
    class Detector:
        def estructurado(self, modelo, mensajes, esquema, opciones=None):
            return {"datos": [{"texto": "Marta Lorenzo", "tipo": "PERSONA"}]} if "Marta Lorenzo" in mensajes[-1]["content"] else {"datos": []}
    proveedores.actual = lambda: Detector()
    try:
        nuevo = sintetico.guardar_cambios(77, r["id"], {"hechos": [{"i": i, "hecho": "El INSS de Marta Lorenzo deniega la incapacidad permanente el 09/04/2026.", "fecha": "09/04/2026"}],
                                                        "resumen": "Resumen corregido."}, [], "falso")
    finally:
        proveedores.actual = antes
    assert not any("Marta" in h["hecho"] for h in nuevo["hechos"])
    h = next(h for h in nuevo["hechos"] if "deniega" in h["hecho"])
    assert h["revisado"] and h["editado"] and nuevo["resumen"] == "Resumen corregido."
    assert os.path.getmtime(r["pdf"]) > 0 and _json.load(open(os.path.join(sintetico._carpeta_fichas(77), r["id"] + ".json")))["resumen"] == "Resumen corregido."
    j = next(k for k, h in enumerate(nuevo["hechos"]) if "deniega" in h["hecho"])
    otra = sintetico.guardar_cambios(77, r["id"], {"hechos": [{"i": j, "borrar": True}]})
    assert not any("deniega" in h["hecho"] for h in otra["hechos"])


def test_caso_sintetico_trio_de_nomina_por_aritmetica():
    import sintetico as s
    # bloque de bases: remuneración 2.300 + prorrata 600 = base 2.900 (también suma: es la trampa)
    pie = ("APORTACION FORMACION PROFESIONAL | 0,10% 2.900,00 | 2,90\n· I.R.P.F. | 15,00% 2.400,00 | 360,00\n"
           "2.400,00 | 500,00\nPRORRATA · 2.300,00 | 2.900,00\n600,00 | 2.900,00 | 500,00\n· | 1. 900,00\n2.900,00 | 7")
    assert s.trio_de_nomina(pie) == (240000, 50000, 190000)
    pagina = "TOTAL DEVENGADO\n" + pie + "\nDel 01 al 31 de agosto de 2026"
    # el modelo cruza las cifras con las del bloque de bases: la aritmética las corrige
    r = s.hecho_de_nomina({"periodo": "08/2026", "total_devengado": "2.900,00", "total_a_deducir": "600,00",
                           "base_contingencias_comunes": "2.300,00"}, [pagina], 1)
    assert r["cuadra"] and r["comprobar_nomina"] == []
    assert "devengado de 2.400,00" in r["hecho"] and "líquido a percibir de 1.900,00" in r["hecho"]
    assert "contingencias comunes de 2.900,00" in r["hecho"] and r["fecha"] == "08/2026"
    # sin trío posible: no se adivina y todas las cifras van a comprobar
    r2 = s.hecho_de_nomina({"periodo": "08/2026", "total_devengado": "1.500,00", "liquido": "1.200,00"},
                           ["TOTAL DEVENGADO 1.500,00\nLIQUIDO 1.200,00\nagosto de 2026"], 1)
    assert not r2["cuadra"] and set(r2["comprobar_nomina"]) == {"1.500,00", "1.200,00"}


def test_correo_sin_dominio():
    import motor
    hallados = [(x["tipo"], x["texto"]) for x in motor.detectar_regex("Contacto: ABCD.pepe.perez@ · 600 000 000 y luis@empresa.es")]
    assert ("EMAIL", "ABCD.pepe.perez@") in hallados and ("EMAIL", "luis@empresa.es") in hallados
    assert motor.valido("ABCD.pepe.perez@", "EMAIL") and not motor.valido("5@", "EMAIL")
    assert not [x for x in motor.detectar_regex("Mencionó a @usuario y pidió 5@ unidades") if x["tipo"] == "EMAIL"]


def test_caso_sintetico_rangos_anios_tipos_y_pulido():
    import sintetico as s
    assert s._fecha_normal("15-17/10/2026") == "15/10/2026" and s._fecha_normal("01-06/10/2026") == "01/10/2026"
    assert s._fecha_normal("15/17/2010") == "" and s._fecha_normal("21/09/2026") == "21/09/2026"
    pags = ["Cronología\n21/09/2026 Solicitud\n15-17/10/2026 Aporta documentos\n10/11/2026 vence", "Mensajes\n01 21/09 A → B hola\n09 15/10 B → A ok\n02 03/03 A → B"]
    assert s.corregir_anios("21/09/2024", pags, 2) == "21/09/2026"
    assert s.corregir_anios("Envía el borrador con vencimiento el 10/11/2024.", pags, 2) == "Envía el borrador con vencimiento el 10/11/2026."
    assert s.corregir_anios("03/03/2024", pags, 2) == "03/03/2026"          # sin la fecha completa: el año del documento
    assert s.corregir_anios("16/10/2026", pags, 1) == "16/10/2026"          # dentro del rango 15-17/10/2026
    assert s.corregir_anios("05/05/2019", pags, 1) == "05/05/2019"          # sin base: se deja
    assert s.tipo_corregido("retribucion", "La persona trabajadora firma el acuerdo.") == "laboral"
    assert s.tipo_corregido("retribucion", "Se abonaron 428,00 € por transferencia.") == "retribucion"
    assert s.pulir("un centro de trabajo envía el horario de el cuidador y documentos de un familiar, de un familiar y el NASS.") == \
        "Un centro de trabajo envía el horario del cuidador y documentos de un familiar y el NASS."
    assert "conciliacion" in s.PLANTILLAS and s.PLANTILLAS["conciliacion"]["clave"]


def test_caso_sintetico_profesion_femenina_y_ascendiente():
    import sintetico as s
    assert s.limpiar("La persona trabajadora, técnica en prevención, inició") == "La persona trabajadora, técnico en prevención, inició"
    assert s.limpiar("la oficina técnica de la empresa") == "La oficina técnica de la empresa"
    assert s.limpiar("La persona ascendiente de primer grado por consanguinidad necesita cuidado.") == \
        "Un familiar de primer grado por consanguinidad necesita cuidado."
    assert "base reguladora solo si" in s.PROMPT_RESUMEN


def test_ocr_windows_rutas_sin_tildes(tmp_path, monkeypatch):
    import ocr, rutas
    origen = tmp_path / "Seudónimo" / "recursos" / "tesseract" / "tessdata"
    origen.mkdir(parents=True)
    (origen / "spa.traineddata").write_bytes(b"x" * 100)
    destino = tmp_path / "SeudonimoOCR"
    monkeypatch.setattr(rutas, "ES_WINDOWS", True)
    monkeypatch.setattr(ocr, "_TESSDATA", str(origen))
    monkeypatch.setattr(ocr, "_CARPETA_ASCII", str(destino))
    t = ocr.tessdata_ascii()
    assert t == str(destino / "tessdata") and (destino / "tessdata" / "spa.traineddata").stat().st_size == 100
    monkeypatch.setattr(ocr, "_TESSDATA", str(tmp_path))     # ya ASCII: se usa tal cual
    assert ocr.tessdata_ascii() == str(tmp_path)


def test_nombre_de_carpeta_nueva():
    import herramientas as h
    assert h.nombre_de_carpeta("«Despido López»") == "Despido López"
    assert h.nombre_de_carpeta("Expedientes/2026: Pérez?") == "Expedientes 2026 Pérez"
    assert h.nombre_de_carpeta("..") == "" and h.nombre_de_carpeta("CON") == "" and h.nombre_de_carpeta("  ") == ""
    assert h.nombre_de_carpeta("Caso Laura. ") == "Caso Laura"


def test_rutas_largas_de_windows_sin_prefijo():
    # la ventana de Windows da «\\?\C:\…»: con ese prefijo Tesseract no abría «…\tessdata/spa.traineddata»
    import rutas
    f = rutas.sin_prefijo_largo
    assert f("\\\\?\\C:\\Users\\Ana\\AppData\\Local\\Seudónimo\\recursos", True) == "C:\\Users\\Ana\\AppData\\Local\\Seudónimo\\recursos"
    assert f("\\\\?\\UNC\\servidor\\datos\\x", True) == "\\\\servidor\\datos\\x"
    assert f("C:\\a\\b", True) == "C:\\a\\b"
    assert f("\\\\?\\C:\\a", False) == "\\\\?\\C:\\a"   # en Mac no se toca
    assert f("", True) == "" and f(None, True) is None


def test_ollama_reintenta_si_se_cae_el_modelo(monkeypatch):
    from proveedores import ollama as mod

    class R:
        def __init__(self, codigo, texto, datos=None):
            self.status_code, self.text, self._d = codigo, texto, datos or {}

        def json(self):
            return self._d

    caida = '{"error":"error reading llama-server response: read tcp 127.0.0.1:51233->127.0.0.1:58559: wsarecv: Se ha forzado la interrupción de una conexión existente por el host remoto."}'
    llamadas = []
    respuestas = [R(500, caida), R(200, "", {"message": {"content": "hola"}})]

    def post(url, json=None, **kw):
        llamadas.append(dict(json["options"]))
        return respuestas.pop(0)
    monkeypatch.setattr(mod.requests, "post", post)
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    o = mod.Ollama.__new__(mod.Ollama)
    o.url, o._caps, o._cerrojo = "http://x", {"m": {"completion"}}, __import__("threading").Lock()
    r = o.chat("m", [{"role": "user", "content": "hola"}], opciones={"num_ctx": 16384})
    assert r["contenido"] == "hola"
    assert len(llamadas) == 2 and llamadas[1]["num_ctx"] < llamadas[0]["num_ctx"]   # reintento con menos memoria

    respuestas[:] = [R(500, caida), R(500, caida)]
    try:
        o.chat("m", [{"role": "user", "content": "hola"}])
        assert False, "debía fallar"
    except mod.ErrorProveedor as e:
        assert "se ha cerrado de golpe" in str(e) and "{" not in str(e).split("Detalle")[0]


# ---------------------------------------------------------------- transcripción de grabaciones

def test_transcripcion_palabras_y_frases():
    import transcripcion as T
    datos = {"transcription": [
        {"offsets": {"from": 0, "to": 3000}, "tokens": [
            {"text": "[_BEG_]", "offsets": {"from": 0, "to": 0}},
            {"text": " Buenos", "offsets": {"from": 0, "to": 500}},
            {"text": " días.", "offsets": {"from": 500, "to": 900}},
            {"text": " ¿Comparecen", "offsets": {"from": 1000, "to": 1800}},
            {"text": " las", "offsets": {"from": 1800, "to": 2100}},
            {"text": " partes?", "offsets": {"from": 2100, "to": 3000}}]},
        {"offsets": {"from": 4000, "to": 6000}, "tokens": [
            {"text": " Sí,", "offsets": {"from": 4000, "to": 4600}},
            {"text": " señor", "offsets": {"from": 4600, "to": 5300}},
            {"text": "ía.", "offsets": {"from": 5300, "to": 6000}},
            {"text": "[_TT_300]", "offsets": {"from": 6000, "to": 6000}}]}]}
    pal = T.palabras_de_whisper(datos)
    assert [p["t"] for p in pal] == ["Buenos", "días.", "¿Comparecen", "las", "partes?", "Sí,", "señoría."]
    assert pal[-1]["a"] == 4.6 and pal[-1]["b"] == 6.0
    fr = T.frases(pal)
    assert [" ".join(p["t"] for p in f) for f in fr] == ["Buenos días.", "¿Comparecen las partes?", "Sí, señoría."]
    # dos voces: la frase va entera a quien más habla durante ella, aunque los tiempos de palabra bailen
    turnos = T.asignar(pal, [(0.0, 3.2, 7), (3.9, 6.1, 2)])
    assert [(t["hablante"], t["texto"]) for t in turnos] == [("H1", "Buenos días. ¿Comparecen las partes?"), ("H2", "Sí, señoría.")]
    # sin separar voces: todo de una
    assert [t["hablante"] for t in T.asignar(pal, [])] == ["H1"]


def test_transcripcion_bytes_partidos_por_whisper():
    import transcripcion as T
    # whisper puede partir una letra con tilde entre dos tokens: el JSON trae bytes sueltos
    crudo = ('{"transcription":[{"offsets":{"from":0,"to":900},"tokens":['
             '{"text":" Buenos","offsets":{"from":0,"to":500}},'
             '{"text":" d\xc3","offsets":{"from":500,"to":600}},{"text":"\xadas.","offsets":{"from":600,"to":900}}]}]}')
    datos = json.loads(crudo.encode("latin-1").decode("utf-8", "surrogateescape"))
    assert [p["t"] for p in T.palabras_de_whisper(datos)] == ["Buenos", "días."]
    # lo que whisper se inventa en los silencios no entra en la transcripción
    inventado = {"transcription": [{"offsets": {"from": 0, "to": 900}, "text": " Subtítulos realizados por la comunidad de Amara.org",
                                    "tokens": [{"text": " Subtítulos", "offsets": {"from": 0, "to": 900}}]}]}
    assert T.palabras_de_whisper(inventado) == []


def test_transcripcion_word_subtitulos_y_revision(tmp_path, monkeypatch):
    import zipfile
    import transcripcion as T
    monkeypatch.setattr(T.rutas, "PROYECTOS", str(tmp_path / "proyectos"))
    audio = tmp_path / "Vista oral.m4a"
    audio.write_bytes(b"x")
    d = {"clave": T.clave(str(audio)), "audio": str(audio), "nombre": "Vista oral.m4a", "duracion": 70.0, "creado": 0,
         "modelo": "small", "version": "0.12.0", "diarizado": True, "nombres": {},
         "turnos": [{"hablante": "H1", "inicio": 0.0, "fin": 5.0, "texto": "Se abre la vista. Tiene la palabra."},
                    {"hablante": "H2", "inicio": 6.0, "fin": 9.0, "texto": "Me ratifico en la demanda."}],
         "hablantes": ["H1", "H2"]}
    T.escribir_archivos(d)
    T.guardar(7, d)
    assert d["word"].endswith(os.path.join("Transcripciones", "Vista oral (transcripción).docx"))
    with zipfile.ZipFile(d["word"]) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert "Hablante 2" in xml and "Me ratifico en la demanda." in xml
    srt = open(d["srt"], encoding="utf-8-sig").read()
    assert srt.startswith("1\n00:00:00,000 --> ") and "Hablante 1: Se abre la vista." in srt
    # nombres: van al Word
    d = T.poner_nombres(7, d["clave"], {"H1": "Magistrada", "H9": "No existe"})
    assert d["nombres"] == {"H1": "Magistrada"}
    with zipfile.ZipFile(d["word"]) as z:
        assert "Magistrada" in z.read("word/document.xml").decode("utf-8")
    # revisión: se divide la primera intervención y la segunda parte pasa a ser de H2, que se une con la siguiente
    turnos = [{"hablante": "H1", "inicio": 0.0, "fin": 2.5, "texto": "Se abre la vista."},
              {"hablante": "H2", "inicio": 2.5, "fin": 5.0, "texto": "Tiene la palabra."},
              {"hablante": "H2", "inicio": 6.0, "fin": 9.0, "texto": "Me ratifico en la demanda."},
              {"hablante": "H1; rm", "inicio": 1, "fin": 2, "texto": "basura"}]
    d = T.corregir(7, d["clave"], turnos)
    assert [(t["hablante"], t["texto"]) for t in d["turnos"]] == [
        ("H1", "Se abre la vista."), ("H2", "Tiene la palabra. Me ratifico en la demanda.")]
    assert T.lista(7)[0]["intervenciones"] == 2
    assert T.leer(7, "../../etc") is None


def test_inventario_no_trata_transcripciones_ni_audios(tmp_path):
    import herramientas
    (tmp_path / "Transcripciones").mkdir()
    (tmp_path / "Transcripciones" / "Vista (transcripción).docx").write_bytes(b"x")
    (tmp_path / "Vista.m4a").write_bytes(b"x")
    (tmp_path / "Carta.txt").write_text("hola")
    filas = herramientas.inventariar(str(tmp_path))
    nombres = {f["nombre"]: f for f in filas}
    assert "Vista (transcripción).docx" not in nombres          # la transcripción no se toma como original
    assert nombres["Carta.txt"]["admitido"] and not nombres["Vista.m4a"]["admitido"]


def test_diarizacion_con_modelos_si_estan():
    # con los modelos descargados (desarrollo), separa dos voces de verdad; si no están, se salta
    import transcripcion as T
    if not T._hay_sherpa() or not all(os.path.isfile(T._ruta_modelo(T._modelo(i))) for i in ("segmentacion", "voces")):
        import pytest
        pytest.skip("sin modelos de diarización en este equipo")
    import numpy as np
    t = np.arange(16000 * 4) / 16000
    a = (np.sin(2 * np.pi * 140 * t) * 0.3 * 32767).astype("int16")
    tramos = T.diarizar(np.concatenate([a, np.zeros(16000, "int16")]), 0)
    assert isinstance(tramos, list)
