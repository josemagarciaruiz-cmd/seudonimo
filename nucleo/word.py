# -*- coding: utf-8 -*-
"""Un Word sencillo y limpio escrito a mano (sin dependencias), para los informes de la aplicación:
título, datos, aviso, apartados, párrafos con trozos de distinto estilo y tablas.

Los trozos de texto son cadenas o tuplas (texto, estilo) con estilo un dict:
  negrita, cursiva, color ("A8341E"), tam (medios puntos: 18 = 9 pt), fondo ("FFF3B0"),
  tachado, subrayado."""
import os
import zipfile
from xml.sax.saxutils import escape

import rutas

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
GRIS = "57534E"
GRIS_CLARO = "78716C"
ROJO = "A8341E"
VERDE = "2E7D5B"
ORO = "94701E"


def _limpio(t):
    # caracteres que XML no admite (llegan a veces del OCR o de un PDF)
    return "".join(c for c in str(t) if c in "\t\n" or ord(c) >= 32)


def trozo(texto, **estilo):
    return (texto, estilo)


def _run(t):
    if isinstance(t, tuple):
        texto, e = t
    else:
        texto, e = t, {}
    pr = ""
    if e.get("negrita"):
        pr += "<w:b/>"
    if e.get("cursiva"):
        pr += "<w:i/>"
    if e.get("tachado"):
        pr += "<w:strike/>"
    if e.get("subrayado"):
        pr += '<w:u w:val="single"/>'
    if e.get("color"):
        pr += '<w:color w:val="%s"/>' % e["color"]
    if e.get("tam"):
        pr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (e["tam"], e["tam"])
    if e.get("fondo"):
        pr += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % e["fondo"]
    partes = _limpio(texto).split("\n")
    xml = []
    for i, p in enumerate(partes):
        if i:
            xml.append("<w:br/>")
        xml.append('<w:t xml:space="preserve">%s</w:t>' % escape(p))
    return "<w:r>%s%s</w:r>" % (("<w:rPr>%s</w:rPr>" % pr) if pr else "", "".join(xml))


def _par(trozos, estilo=None, antes=0, despues=120, sombra=None, sangria=0, mantener=False):
    if not isinstance(trozos, (list, tuple)) or (isinstance(trozos, tuple) and len(trozos) == 2 and isinstance(trozos[1], dict)):
        trozos = [trozos]
    pp = ""
    if estilo:
        pp += '<w:pStyle w:val="%s"/>' % estilo
    if mantener:
        pp += "<w:keepNext/>"
    if sombra:
        pp += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % sombra
    pp += '<w:spacing w:before="%d" w:after="%d"/>' % (antes, despues)
    if sangria:
        pp += '<w:ind w:left="%d"/>' % sangria
    return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (pp, "".join(_run(t) for t in trozos))


class Documento:
    def __init__(self, titulo, datos=None, aviso=None):
        self.cuerpo = [_par(titulo, "Title")]
        if datos:
            self.cuerpo.append(_par(trozo(datos, color=GRIS, tam=17), despues=160))
        if aviso:
            self.cuerpo.append(_par(trozo(aviso, color=GRIS, tam=16, cursiva=True), sombra="FBF6EA", despues=240))

    def apartado(self, texto):
        self.cuerpo.append(_par(texto, "Heading1"))

    def subapartado(self, texto):
        self.cuerpo.append(_par(texto, "Heading2"))

    def parrafo(self, trozos, **kw):
        self.cuerpo.append(_par(trozos, **kw))

    def nota(self, texto):
        self.cuerpo.append(_par(trozo(texto, color=GRIS, tam=17, cursiva=True)))

    def vineta(self, trozos):
        if not isinstance(trozos, list):
            trozos = [trozos]
        self.cuerpo.append(_par(["•  "] + trozos, sangria=240, despues=60))

    def tabla(self, filas, anchos, cabecera=None):
        """filas: listas de celdas; cada celda, una lista de trozos (o un solo trozo)."""
        total = sum(anchos)
        borde = '<w:top w:val="nil"/><w:left w:val="nil"/><w:right w:val="nil"/><w:bottom w:val="single" w:sz="4" w:color="E7E5E4"/>'
        xml = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
               '<w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/>'
               '<w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>%s</w:tblGrid>'
               % (total, "".join('<w:gridCol w:w="%d"/>' % a for a in anchos))]

        def fila(celdas, cab=False):
            xml.append("<w:tr><w:trPr><w:cantSplit/>%s</w:trPr>" % ("<w:tblHeader/>" if cab else ""))
            for c, a in zip(celdas, anchos):
                if not isinstance(c, list):
                    c = [c]
                if cab:
                    c = [trozo(x if isinstance(x, str) else x[0], negrita=True, tam=17, color=GRIS) for x in c]
                xml.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:tcBorders>%s</w:tcBorders>%s</w:tcPr>%s</w:tc>'
                           % (a, borde, '<w:shd w:val="clear" w:color="auto" w:fill="F5F5F4"/>' if cab else "", _par(c, despues=0)))
            xml.append("</w:tr>")

        if cabecera:
            fila(cabecera, True)
        for f in filas:
            fila(f)
        xml.append("</w:tbl>")
        self.cuerpo.append("".join(xml))
        self.cuerpo.append(_par("", despues=60))

    def guardar(self, ruta):
        documento = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s'
                     '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                     'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>') % (W, "".join(self.cuerpo))
        estilos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles %s>'
                   '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="21"/>'
                   '<w:szCs w:val="21"/><w:color w:val="1C1917"/><w:lang w:val="es-ES"/></w:rPr></w:rPrDefault>'
                   '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
                   '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
                   '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="80"/></w:pPr>'
                   '<w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/><w:b/><w:sz w:val="44"/><w:szCs w:val="44"/></w:rPr></w:style>'
                   '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
                   '<w:pPr><w:keepNext/><w:spacing w:before="320" w:after="120"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="4" w:color="D4A853"/></w:pBdr>'
                   '<w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/><w:b/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>'
                   '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
                   '<w:pPr><w:keepNext/><w:spacing w:before="200" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr>'
                   '<w:rPr><w:b/><w:color w:val="94701E"/><w:sz w:val="23"/><w:szCs w:val="23"/></w:rPr></w:style>'
                   '</w:styles>') % W
        tipos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>'
                 '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                 '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                 '</Types>')
        rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                '</Relationships>')
        drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                 '</Relationships>')
        os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
        tmp = ruta + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", tipos)
            z.writestr("_rels/.rels", rels)
            z.writestr("word/document.xml", documento)
            z.writestr("word/styles.xml", estilos)
            z.writestr("word/_rels/document.xml.rels", drels)
        os.replace(tmp, ruta)
        return ruta


def pie_de_version():
    import version
    return "%s %s" % (rutas.NOMBRE, version.VERSION)


def nombre_libre(carpeta, base, ext):
    """«base.ext» y, si ya existe, «base (2).ext», «base (3).ext»…"""
    base = nombre_valido(base)
    ruta = os.path.join(carpeta, base + ext)
    n = 2
    while os.path.exists(ruta):
        ruta = os.path.join(carpeta, "%s (%d)%s" % (base, n, ext))
        n += 1
    return ruta


def nombre_valido(texto, maximo=110):
    """Un nombre de archivo que valga en Mac y en Windows."""
    import re
    t = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "-", str(texto or "")).strip().rstrip(". ")
    t = re.sub(r"\s+", " ", t)
    if len(t) > maximo:
        t = t[:maximo].rstrip(" .-")
    if t.upper() in {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}:
        t = "_" + t
    return t or "Documento"
