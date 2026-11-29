# -*- coding: utf-8 -*-
"""Caso sintético: un informe nuevo que cuenta el caso con todo lo que importa para trabajarlo
(fechas exactas, resoluciones, prestaciones, cuantías, datos médicos, profesión, plazos) y sin nada
que permita saber de quién se habla (nombres, sexo, nacionalidad, empresa, lugares, números de
documento o de expediente…).

Todo ocurre en el ordenador. Se lee el ORIGINAL de cada documento (las copias seudonimizadas
pueden tener tapadas fechas o cuantías que hacen falta), el modelo local extrae los hechos
trozo a trozo con su página, y el informe resultante pasa por tres filtros antes de guardarse:
los datos ya conocidos del expediente, las reglas de identificadores y una pasada del modelo
para cazar nombres o direcciones sueltas. Cada hecho lleva su fuente («Doc. 2 · pág. 3») para
poder comprobarlo; los nombres de los archivos no salen en el informe."""
import json
import os
import re
import threading
import time

import correo
import formatos
import motor
import proveedores
import rutas
from version import VERSION

TAM = 4500                    # letras de original por llamada al modelo
SALIDA_HECHOS = 3000          # tope de tokens de cada respuesta: sin él, el modelo puede quedarse repitiendo sin fin
SALIDA_RESUMEN = 2500
CARPETA = "Casos sintéticos"

TIPOS = {
    "resolucion": "Resoluciones y actos de la Administración",
    "it": "Incapacidad temporal: bajas, altas y prórrogas",
    "medico": "Datos médicos: diagnósticos, síntomas, pruebas, tratamientos y limitaciones",
    "laboral": "Relación laboral: profesión, categoría, puesto y funciones",
    "prestacion": "Prestaciones, bases reguladoras y cuantías",
    "retribucion": "Retribuciones, nóminas, bases de cotización y datos fiscales",
    "procedimiento": "Procedimiento: solicitudes, reclamaciones, recursos y plazos",
    "otro": "Otros hechos relevantes",
}

ESQUEMA_HECHOS = {
    "type": "object",
    "properties": {"hechos": {"type": "array", "maxItems": 30, "items": {"type": "object", "properties": {
        "fecha": {"type": "string"}, "pagina": {"type": "integer"},
        "tipo": {"type": "string", "enum": list(TIPOS)}, "hecho": {"type": "string"}},
        "required": ["fecha", "pagina", "tipo", "hecho"]}}},
    "required": ["hechos"],
}

PROMPT_HECHOS = """Trabajas en un despacho laboralista español. Vas a leer una parte de un expediente (resoluciones, informes médicos, escritos, correos…). Las páginas van marcadas como [[Página N]].

Extrae los HECHOS que hacen falta para trabajar jurídicamente el caso. Cada hecho es una frase completa, autónoma y en tercera persona, en español.

CONSERVA EXACTAMENTE, tal como aparecen:
- las fechas (escríbelas en formato dd/mm/aaaa; si solo consta el mes, mm/aaaa) y los plazos;
- los importes, porcentajes, bases reguladoras, grados de incapacidad y contingencias;
- los diagnósticos (con su código si consta), patologías, síntomas, pruebas, tratamientos, evolución, secuelas y limitaciones funcionales;
- la fecha en que se notificó o se accedió a cada resolución, si consta (de ella dependen los plazos);
- la profesión habitual, la categoría profesional y las funciones del puesto (en forma neutra: «responsable de almacén», no «jefa»);
- el sentido de cada resolución, solicitud, reclamación o recurso, y las normas y artículos citados;
- los organismos públicos por su nombre genérico (el INSS, la TGSS, el SEPE, el servicio público de salud, el juzgado, el equipo de valoración de incapacidades).

NO ESCRIBAS NUNCA:
- nombres de personas (di «la persona trabajadora», «un familiar», «el facultativo», «el inspector médico»);
- el sexo o el género de nadie: usa siempre expresiones neutras («la persona trabajadora», «la persona solicitante»);
- nacionalidad, domicilio, localidad, provincia, isla ni el nombre de la dirección provincial;
- el nombre de la empresa (di «la empresa»), de la mutua (di «la mutua colaboradora»), del hospital o centro médico (di «un centro hospitalario»), del despacho ni del juzgado concreto;
- DNI, NIE, NAF, números de expediente, de registro, de afiliación, de historia clínica o de autos, códigos CSV, teléfonos, correos, cuentas bancarias ni firmas;
- la fecha de nacimiento: si aparece, indica solo la edad en años en la fecha de la resolución principal;
- organismos o nombres que delaten la comunidad autónoma o la isla (cabildo, ayuntamiento de un sitio, servicio canario o andaluz de salud, gobierno o consejería de una comunidad): di «una administración pública» o «el servicio público de salud»;
- anticonceptivos ni tratamientos que dejen ver el sexo (el resto de la medicación sí se conserva, con su dosis).

NO EXTRAIGAS el texto genérico de los impresos: obligaciones o plazos de la declaración de la renta, protección de datos, instrucciones de notificación electrónica o de acceso a la sede, horas de acceso, pies de recurso repetidos.

NÓMINAS, CERTIFICADOS Y MOVIMIENTOS: de cada nómina, UN solo hecho con el periodo, el total devengado, la base de cotización por contingencias comunes y el líquido, y los complementos de antigüedad, categoría o incapacidad temporal si los hay; nada de cuotas de la empresa ni de deducciones una a una. De un certificado fiscal, un hecho con lo percibido y lo retenido en el ejercicio. De los movimientos bancarios, solo los cobros de prestaciones, uno por cobro.

TIPO: usa «retribucion» para nóminas, bases de cotización, certificados fiscales y cobros; «prestacion» para lo que reconoce o paga la Seguridad Social; «medico» para todo lo clínico.

LA FECHA DE CADA HECHO es la del día en que ocurrió (una baja, una resolución, un informe, un cobro). Los datos permanentes (diagnóstico de base, categoría, régimen, lateralidad, antigüedad ya reconocida) van sin fecha: no les pongas la fecha del documento.

En «pagina» pon el número N de la marca [[Página N]] donde está el hecho. Si un hecho no tiene fecha, deja «fecha» vacía. Como mucho 30 hechos, cada uno una sola vez (si el mismo dato se repite en varias páginas, escríbelo una vez) y en una o dos frases. No inventes nada que no esté en el texto, no repitas el texto legal genérico de los impresos (pies de recurso, protección de datos) y no saques hechos de portadas o membretes. Si no hay hechos relevantes, devuelve una lista vacía."""

ESQUEMA_RESUMEN = {
    "type": "object",
    "properties": {"resumen": {"type": "string"}, "cuestiones": {"type": "array", "items": {"type": "string"}}},
    "required": ["resumen", "cuestiones"],
}

PROMPT_RESUMEN = """Eres un graduado social español. Con la lista de HECHOS de un expediente (ya sin datos personales), escribe:
- «resumen»: el caso contado en dos o tres párrafos claros (sin añadir calificativos que no estén en los HECHOS: si un hecho no dice que una base es diaria o mensual, tú tampoco), en orden cronológico, con las fechas exactas, cuantías y datos médicos que importen. Usa siempre «la persona trabajadora» y expresiones neutras en cuanto al género, también en la profesión («responsable de almacén», no «jefa»). No añadas nada que no esté en los HECHOS.
- «cuestiones»: de tres a seis cuestiones jurídicas concretas que convendría analizar (plazos, requisitos, grado, contingencia, base reguladora, recurso procedente…), cada una en una frase.
No escribas nombres de personas, empresas, lugares ni números de documentos."""

GENERICOS = {
    "PERSONA": "[nombre omitido]", "EMPRESA": "la empresa", "DOMICILIO": "[domicilio omitido]",
    "F_NACIMIENTO": "[fecha de nacimiento omitida]", "DEPARTAMENTO": "un centro de trabajo",
}
OMITIDO = "[dato omitido]"

LUGARES = [
    "Álava", "Araba", "Albacete", "Alicante", "Almería", "Asturias", "Ávila", "Badajoz", "Barcelona", "Burgos", "Cáceres",
    "Cádiz", "Cantabria", "Castellón", "Ciudad Real", "Córdoba", "Cuenca", "Girona", "Gerona", "Granada", "Guadalajara",
    "Gipuzkoa", "Guipúzcoa", "Huelva", "Huesca", "Illes Balears", "Islas Baleares", "Jaén", "La Coruña", "A Coruña", "La Rioja",
    "Las Palmas", "León", "Lleida", "Lérida", "Lugo", "Madrid", "Málaga", "Murcia", "Navarra", "Ourense", "Orense", "Palencia",
    "Pontevedra", "Salamanca", "Santa Cruz de Tenerife", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo",
    "Valencia", "Valladolid", "Bizkaia", "Vizcaya", "Zamora", "Zaragoza", "Ceuta", "Melilla",
    "Lanzarote", "Fuerteventura", "Gran Canaria", "Tenerife", "La Palma", "La Gomera", "El Hierro", "Arrecife",
    "Las Palmas de Gran Canaria", "Puerto del Rosario", "San Bartolomé", "Tías", "Teguise", "Yaiza", "Tinajo", "Haría",
    "Playa Honda", "Mallorca", "Menorca", "Ibiza", "Formentera",
]
RX_LUGAR = re.compile(r"(?<![\wÁÉÍÓÚÜÑáéíóúüñ])(?:%s)(?![\wÁÉÍÓÚÜÑáéíóúüñ])" % "|".join(
    re.escape(x) for x in sorted(LUGARES, key=len, reverse=True)), re.I)
RX_PROVINCIAL = re.compile(r"(?i)(direcci[oó]n\s+provincial|delegaci[oó]n\s+provincial|subdelegaci[oó]n\s+del\s+gobierno)\s+(?:de\s+|en\s+)?(?:la\s+|las\s+|los\s+|el\s+)?\[lugar omitido\]")
RX_FECHA = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})")
RX_MES = re.compile(r"^\s*(\d{1,2})[/.-](\d{4})\s*$")
# organismos que delatan la comunidad o la isla, y su forma genérica
INSTITUCIONES = [
    (r"servicio\s+(?:canario|andaluz|madrile[ñn]o|gallego|vasco|murciano|riojano|aragon[eé]s|navarro|extreme[ñn]o|cántabro|cantabro)\s+de\s+(?:la\s+)?salud|\bSCS\b|\bSAS\b|\bSERMAS\b|\bSERGAS\b|\bSESCAM\b|\bSACYL\b|\bOsakidetza\b|\bICS\b|Institut\s+Catal[àa]\s+de\s+la\s+Salut|Servei\s+de\s+Salut[\w\s]{0,20}", "el servicio público de salud"),
    (r"(?:excelent[íi]simo\s+)?cabildo(?:\s+insular)?(?:\s+de\s+\[lugar omitido\])?|consell\s+insular|diputaci[óo]n\s+(?:provincial|foral)(?:\s+de\s+\[lugar omitido\])?", "una administración pública"),
    (r"(?:gobierno|junta|xunta|generalitat|comunidad\s+aut[óo]noma|principado)\s+(?:de\s+)?(?:canarias|andaluc[íi]a|galicia|catalunya|cataluña|valenciana|castilla[\w\s-]{0,12}|extremadura|arag[óo]n|asturias|murcia|navarra|madrid|cantabria|la\s+rioja|euskadi|pa[íi]s\s+vasco|illes\s+balears|\[lugar omitido\])", "una administración autonómica"),
    (r"ayuntamiento\s+de\s+\[lugar omitido\]", "un ayuntamiento"),
]
RX_INSTITUCIONES = [(re.compile(r"(?:\b(el|la|los|las|del|al)\s+)?(?:%s)" % a, re.I), b) for a, b in INSTITUCIONES]


def _institucion(generico):
    """Sustituye el organismo con su artículo: «del cabildo» → «de una administración pública»."""
    def f(m):
        art = (m.group(1) or "").lower()
        return ("de " if art == "del" else "a " if art == "al" else "") + generico
    return f
RX_GENTILICIO = re.compile(r"(?i)\b(?:canari[oa]s?|conejer[oa]s?|majorer[oa]s?|tinerfe[ñn][oa]s?|grancanari[oa]s?|palmer[oa]s?|herre[ñn][oa]s?|gomer[oa]s?)\b")
# medicamentos que dejan ver el sexo (anticonceptivos, hormonales y de próstata o erección)
RX_SEXO_FARMACO = re.compile(r"(?i)\b(?:etinilestradiol|etonogestrel|levonorgestrel|desogestrel|drospirenona|dienogest|noretisterona|nomegestrol|"
                             r"ciproterona|estradiol|estr[oó]geno|progesterona|anticonceptiv\w*|anillo vaginal|diu\b|tamsulosina|finasterida|"
                             r"dutasterida|silodosina|testosterona|sildenafilo|tadalafilo|vardenafilo)\b(?:\s+[\d.,]+\s*(?:mg|mcg|µg|microgramos|g)(?:\s*/\s*[\d.,]+\s*(?:mg|mcg|µg|microgramos))?)?")


# ------------------------------------------------------------------ lectura

def _paginas(a):
    ruta, ext = a["ruta"], os.path.splitext(a["ruta"])[1].lower()
    if ext == ".eml":
        return [correo.eml_a_texto(ruta)[0]]
    if ext == ".msg":
        return [correo.msg_a_texto(ruta)[0]]
    if ext == ".zip":
        return [correo.chat_de_zip(ruta)[0] or ""]
    return formatos.extraer_paginas(ruta, ext)


def _trozos(paginas):
    """[(texto con marcas [[Página N]], primera página)], de unas TAM letras cada uno."""
    res, actual, desde = [], "", 1
    for n, pg in enumerate(paginas, 1):
        bloque = "[[Página %d]]\n%s\n" % (n, (pg or "").strip())
        if len(bloque) > TAM:
            if actual:
                res.append((actual, desde)); actual = ""
            for parte in motor.fragmentar(pg or "", TAM):
                res.append(("[[Página %d]]\n%s\n" % (n, parte), n))
            desde = n + 1
            continue
        if actual and len(actual) + len(bloque) > TAM:
            res.append((actual, desde)); actual, desde = "", n
        if not actual:
            desde = n
        actual += bloque
    if actual.strip():
        res.append((actual, desde))
    return [(t, d) for t, d in res if len(re.sub(r"\[\[Página \d+\]\]|\s", "", t)) > 40]


# ------------------------------------------------------------------ limpieza

def _clave_fecha(f):
    mm = RX_MES.match(f or "")
    if mm:
        return (int(mm.group(2)), int(mm.group(1)), 0)
    m = RX_FECHA.search(f or "")
    if not m:
        return (9999, 99, 99)
    d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if a < 100:
        a += 2000 if a < 70 else 1900
    return (a, mes, d)


def _fecha_normal(f):
    mm = RX_MES.match(f or "")
    if mm and 1 <= int(mm.group(1)) <= 12:
        return "%02d/%s" % (int(mm.group(1)), mm.group(2))       # solo consta el mes: no se inventa el día
    m = RX_FECHA.search(f or "")
    if not m:
        return ""
    a, mes, d = _clave_fecha(f)
    return "%02d/%02d/%04d" % (d, mes, a)


# palabras que delatan el sexo y su forma neutra (solo las de siempre en estos expedientes)
NEUTROS = [(re.compile(r"(?i)\b(?:la|el)\s+%s\b" % a), b) for a, b in (
    (r"trabajador[a]?", "la persona trabajadora"), (r"(?:actora|actor)", "la parte actora"),
    (r"demandante", "la parte demandante"), (r"solicitante", "la persona solicitante"),
    (r"beneficiari[oa]", "la persona beneficiaria"), (r"interesad[oa]", "la persona interesada"),
    (r"afectad[oa]", "la persona afectada"), (r"asegurad[oa]", "la persona asegurada"),
    (r"(?:recurrente)", "la parte recurrente"), (r"paciente", "la persona"))]
NEUTROS.append((re.compile(r"(?i)\bla persona persona\b"), "la persona"))

# categorías y profesiones en femenino: se escriben con el nombre genérico de la categoría (como en los convenios)
PROFESIONES = {"administrativa": "administrativo", "limpiadora": "limpiador", "camarera": "camarero", "cocinera": "cocinero",
               "dependienta": "dependiente", "enfermera": "enfermero", "cajera": "cajero", "recepcionista": "recepcionista",
               "gobernanta": "gobernante", "ayudanta": "ayudante", "encargada": "encargado", "operaria": "operario",
               "peona": "peón", "oficiala": "oficial", "vendedora": "vendedor", "teleoperadora": "teleoperador",
               "cuidadora": "cuidador", "gerocultora": "gerocultor", "auxiliar administrativa": "auxiliar administrativo",
               "técnica": "técnico", "jefa": "jefe", "directora": "director", "coordinadora": "coordinador",
               "supervisora": "supervisor", "conductora": "conductor", "monitora": "monitor", "educadora": "educador",
               "profesora": "profesor", "maestra": "maestro", "abogada": "abogado", "médica": "médico", "psicóloga": "psicólogo",
               "fisioterapeuta": "fisioterapeuta", "contable": "contable", "socorrista": "socorrista"}
RX_PROFESION = re.compile(r"(?i)\b(?:(la|una|esta|dicha)\s+)?(%s)\b" % "|".join(re.escape(k) for k in sorted((k for k, v in PROFESIONES.items() if k != v), key=len, reverse=True)))

ARTICULOS = {"la": "el", "una": "un", "esta": "este", "dicha": "dicho"}


def _profesion(m):
    art, prof = m.group(1), PROFESIONES[m.group(2).lower()]
    if m.group(2)[0].isupper():
        prof = prof[0].upper() + prof[1:]
    if not art:
        return prof
    nuevo = ARTICULOS[art.lower()]
    return (nuevo[0].upper() + nuevo[1:] if art[0].isupper() else nuevo) + " " + prof


RX_FECHA_TEXTO = re.compile(r"(?i)\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|"
                            r"agosto|septiembre|setiembre|octubre|noviembre|diciembre)(?:\s+de(?:l)?\s+\d{4})?\b")


def limpiar(texto, mapa=()):
    """Quita del texto cualquier dato identificativo que haya podido colarse. Conserva las fechas
    (salvo la de nacimiento): mientras se limpia, cada fecha queda guardada aparte para que ninguna
    regla (un domicilio «…, 28») se la lleve por delante."""
    if not texto:
        return texto
    mapa = sorted([e for e in mapa if e.get("texto") and len(e["texto"].strip()) >= 3], key=lambda x: -len(x["texto"]))
    for e in mapa:
        if e.get("tipo") == "F_NACIMIENTO":
            texto = motor.patron(e["texto"], e["tipo"]).sub(GENERICOS["F_NACIMIENTO"], texto)
    guardadas = []

    def guardar(m):
        guardadas.append(m.group(0))
        return chr(0xE100 + len(guardadas) - 1)
    texto = RX_FECHA_TEXTO.sub(guardar, texto)
    for e in mapa:
        if e.get("tipo") != "F_NACIMIENTO":
            texto = motor.patron(e["texto"], e["tipo"]).sub(GENERICOS.get(e["tipo"], OMITIDO), texto)
    for e in motor.detectar_regex(texto):
        if e.get("tipo") and e.get("texto") and len(e["texto"]) > 2 and not re.search("[\ue100-\uf8ff]", e["texto"]):
            texto = motor.patron(e["texto"], e["tipo"]).sub(GENERICOS.get(e["tipo"], OMITIDO), texto)
    texto = re.sub("[\ue100-\uf8ff]", lambda m: guardadas[ord(m.group(0)) - 0xE100] if ord(m.group(0)) - 0xE100 < len(guardadas) else "", texto)
    texto = motor.MARCADOR.sub(lambda m: GENERICOS.get(m.group(0)[1:].rsplit("_", 1)[0], OMITIDO), texto)
    texto = RX_LUGAR.sub("[lugar omitido]", texto)
    for rx, generico in RX_INSTITUCIONES:
        texto = rx.sub(_institucion(generico), texto)
    texto = RX_GENTILICIO.sub("", texto)
    texto = RX_PROVINCIAL.sub(lambda m: m.group(1).lower(), texto)
    texto = RX_SEXO_FARMACO.sub("\ue0ff", texto)
    texto = re.sub(r"(?:\s*(?:,|\by\b)\s*\ue0ff)+|\ue0ff(?:\s*(?:,|\by\b)\s*)?", "", texto)
    texto = re.sub(r"(?i)\b(?:una|la|el|un)\s+(su|un)\s+centro de trabajo", "un centro de trabajo", texto)
    texto = re.sub(r"(?i)\b(?:del|de la|de una)\s+un centro de trabajo", "de un centro de trabajo", texto)
    texto = re.sub(r"\s*\(\s*\[lugar omitido\]\s*\)", "", texto)
    texto = re.sub(r",?\s+(?:de|en|desde|residente en|vecin[oa] de)\s+\[lugar omitido\]", "", texto)
    texto = re.sub(r"(?i),?\s*(?:con|y)\s+(?:el\s+)?(?:DNI|NIE|NIF|NAF|n[úu]mero de afiliaci[óo]n)\s+\[dato omitido\]", "", texto)
    texto = re.sub(r"(?i)\b(?:do[ñn]a|dña\.?|don|d\.|sr\.|sra\.|srta\.|se[ñn]ora?|se[ñn]orita)\s+(?=\[nombre omitido\])", "", texto)
    texto = RX_PROFESION.sub(_profesion, texto)
    texto = re.sub(r"\b(\d{1,3}(?:\.\d{3})+,\d{2})\s?%", r"\1 €", texto)      # un importe de miles no es un porcentaje
    for rx, neutro in NEUTROS:
        texto = rx.sub(lambda m, n=neutro: n[0].upper() + n[1:] if m.group(0)[0].isupper() else n, texto)
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    texto = re.sub(r"\s+([,.;:])", r"\1", texto)
    texto = re.sub(r",([:.;])", r"\1", texto)
    return texto.strip()


VACIAS = set("a al ante bajo con de del desde el en entre es esta este ha han la las le lo los mas no o para por que se segun sin su sus un una y ya "
             "persona trabajadora tiene cuenta con fecha".split())


def _parecidos(a, b, umbral=0.6):
    """Mismo hecho contado de otra manera: comparten la mayoría de las palabras con contenido y todas sus cifras."""
    pa = set(re.findall(r"\w+", motor.clave(a))) - VACIAS
    pb = set(re.findall(r"\w+", motor.clave(b))) - VACIAS
    if not pa or not pb:
        return False
    if {x for x in pa if x[0].isdigit()} ^ {x for x in pb if x[0].isdigit()}:
        return False                                     # cifras distintas: hechos distintos
    return len(pa & pb) / min(len(pa), len(pb)) >= umbral


# ------------------------------------------------------------------ el caso

class Caso:
    def __init__(self, proyecto, archivos, mapa, modelo=None):
        self.proyecto, self.archivos, self.mapa = proyecto, archivos, list(mapa or [])
        self.modelo = modelo or motor.MODELO
        self.estado = {"fase": "trabajando", "progreso": 0.0, "mensaje": "Empezando…", "error": None, "resultado": None}
        self._cancelar = False

    def cancelar(self):
        self._cancelar = True

    def _paso(self, prog, msg):
        self.estado.update(progreso=round(min(prog, 0.99), 3), mensaje=msg)

    def ejecutar(self, destino):
        try:
            self.estado["resultado"] = self._ejecutar(destino)
            self.estado.update(fase="hecho", progreso=1.0, mensaje="Caso sintético listo.")
        except Cancelado:
            self.estado.update(fase="cancelado", mensaje="Cancelado.")
        except Exception as e:  # noqa
            self.estado.update(fase="error", error=str(e)[:300], mensaje="No se ha podido crear el caso sintético.")
        return self.estado

    def _extraer(self, prov, texto, nivel=0):
        """Hechos de un trozo. Si la respuesta llega vacía o cortada (el tope de salida la deja sin
        cerrar), se parte el trozo en dos por un salto de página o de línea y se pide cada mitad."""
        self._comprobar()
        mensajes = [{"role": "system", "content": PROMPT_HECHOS}, {"role": "user", "content": 'TEXTO:\n"""\n' + texto + '\n"""'}]
        try:
            r = prov.estructurado(self.modelo, mensajes, ESQUEMA_HECHOS, opciones={"num_predict": SALIDA_HECHOS})
        except Exception:  # noqa
            r = None
        if isinstance(r, dict) and isinstance(r.get("hechos"), list):
            paginas = re.split(r"(?=\[\[Página \d+\]\])", texto)
            paginas = [x for x in paginas if len(re.sub(r"\[\[Página \d+\]\]|\s", "", x)) > 40]
            if not r["hechos"] and nivel == 0 and len(paginas) > 1:
                # una hoja genérica (protección de datos, instrucciones) puede hacer que el modelo
                # descarte el trozo entero: se pregunta página a página
                return [h for x in paginas for h in self._extraer(prov, x, 3)]
            return r["hechos"]
        if nivel >= 2 or len(texto) < 1200:
            return []
        mitad = len(texto) // 2
        corte = texto.rfind("[[Página", 0, mitad + len(texto) // 4)
        if corte <= len(texto) // 4:
            corte = texto.rfind("\n", 0, mitad) if texto.rfind("\n", 0, mitad) > len(texto) // 4 else mitad
        a, b = texto[:corte], texto[corte:]
        if not b.lstrip().startswith("[[Página"):
            previa = re.findall(r"\[\[Página \d+\]\]", a)
            if previa:
                b = previa[-1] + "\n" + b         # que la segunda mitad sepa en qué página está
        return self._extraer(prov, a, nivel + 1) + self._extraer(prov, b, nivel + 1)

    def _comprobar(self):
        if self._cancelar:
            raise Cancelado()

    def _ejecutar(self, destino):
        prov = proveedores.actual()
        docs = []
        for i, a in enumerate(self.archivos, 1):
            self._comprobar()
            self._paso(0.02 + 0.13 * (i - 1) / max(1, len(self.archivos)), "Leyendo el documento %d de %d…" % (i, len(self.archivos)))
            try:
                paginas = _paginas(a)
            except Exception:  # noqa  (un documento que no se puede leer no tumba el caso)
                paginas = []
            docs.append({"n": i, "ext": os.path.splitext(a["ruta"])[1].lower(), "paginas": paginas, "id": a.get("id"), "nombre": a.get("rel") or a.get("nombre")})
        trozos = [(d, t, p) for d in docs for t, p in _trozos(d["paginas"])]
        hechos = []
        for k, (d, texto, desde) in enumerate(trozos, 1):
            self._comprobar()
            self._paso(0.15 + 0.7 * (k - 1) / max(1, len(trozos)), "Sacando los hechos: parte %d de %d…" % (k, len(trozos)))
            for h in self._extraer(prov, texto):
                txt = limpiar(str(h.get("hecho", "")).strip(), self.mapa)
                if len(txt) < 12:
                    continue
                pag = h.get("pagina") if isinstance(h.get("pagina"), int) and 1 <= h.get("pagina") <= len(d["paginas"]) else desde
                hechos.append({"fecha": _fecha_normal(str(h.get("fecha", ""))), "tipo": h.get("tipo") if h.get("tipo") in TIPOS else "otro",
                               "hecho": txt, "doc": d["n"], "pagina": pag})
        self._comprobar()
        # fuera los repetidos (el mismo hecho contado en dos documentos)
        unicos = []
        for h in hechos:
            if any((u["fecha"] == h["fecha"] or not u["fecha"] or not h["fecha"]) and _parecidos(u["hecho"], h["hecho"],
                   0.6 if u["fecha"] == h["fecha"] else 0.85) for u in unicos):
                continue
            unicos.append(h)
        unicos.sort(key=lambda h: (_clave_fecha(h["fecha"]), h["doc"], h["pagina"]))
        for h in unicos:
            h["comprobar"] = cifras_sin_respaldo(h["hecho"], docs[h["doc"] - 1]["paginas"], h["pagina"])
        if not unicos:
            raise RuntimeError("No he encontrado hechos en los documentos. ¿Se pueden leer (no están protegidos ni en blanco)?")

        self._paso(0.87, "Redactando el resumen del caso…")
        lineas, total = [], 0
        for h in unicos:            # que quepa en la memoria del modelo (unas 10.000 palabras)
            l = "- %s%s" % (("%s · " % h["fecha"]) if h["fecha"] else "", h["hecho"][:350])
            if total + len(l) > 36000:
                break
            lineas.append(l)
            total += len(l) + 1
        lista = "\n".join(lineas)
        resumen, cuestiones = "", []
        try:
            r = prov.estructurado(self.modelo, [{"role": "system", "content": PROMPT_RESUMEN},
                                                {"role": "user", "content": "HECHOS:\n" + lista}],
                                  ESQUEMA_RESUMEN, opciones={"num_ctx": 16384, "num_predict": SALIDA_RESUMEN})
            resumen = limpiar(str(r.get("resumen", "")), self.mapa)
            cuestiones = [limpiar(str(c), self.mapa) for c in (r.get("cuestiones") or []) if str(c).strip()][:8]
        except Exception:  # noqa  (sin resumen, el informe sigue sirviendo)
            pass

        self._comprobar()
        self._paso(0.93, "Repasando que no quede ningún dato que identifique…")
        todo = "\n".join([resumen] + cuestiones + [h["hecho"] for h in unicos])
        try:
            extra = motor.detectar_gemma(
                todo, modelo=self.modelo, cancelado=lambda: self._cancelar,
                progreso=lambda i, n: self._paso(0.93 + 0.04 * i / max(1, n), "Repasando que no quede ningún dato que identifique: parte %d de %d…" % (i, n)))
        except Exception:  # noqa
            extra = []
        extra = [e for e in extra if e.get("tipo") != "F_NACIMIENTO" or not RX_FECHA.fullmatch(e.get("texto", "").strip())]
        if extra:
            resumen = limpiar(resumen, extra)
            cuestiones = [limpiar(c, extra) for c in cuestiones]
            for h in unicos:
                h["hecho"] = limpiar(h["hecho"], extra)

        en_hechos = {_norm_cifra(x) for h in unicos for x in RX_IMPORTE.findall(h["hecho"])}
        resumen_comprobar = sorted({x for x in RX_IMPORTE.findall(resumen) if _norm_cifra(x) not in en_hechos})
        caso = {
            "resumen_comprobar": resumen_comprobar,
            "fecha": time.strftime("%d/%m/%Y %H:%M"), "version": VERSION, "modelo": self.modelo,
            "documentos": [{"n": d["n"], "tipo": _tipo_doc(d["ext"]), "paginas": len(d["paginas"]), "nombre": d["nombre"], "id": d["id"]} for d in docs],
            "resumen": resumen, "cuestiones": cuestiones, "hechos": unicos,
        }
        self._comprobar()
        self._paso(0.98, "Guardando el Word y el PDF…")
        os.makedirs(destino, exist_ok=True)
        base = os.path.join(destino, "Caso sintético %s" % time.strftime("%Y-%m-%d %H.%M"))
        n = 2
        while os.path.exists(base + ".docx") or os.path.exists(base + ".pdf"):
            base = os.path.join(destino, "Caso sintético %s (%d)" % (time.strftime("%Y-%m-%d %H.%M"), n))
            n += 1
        escribir_docx(caso, base + ".docx")
        escribir_pdf(caso, base + ".pdf")
        caso["docx"], caso["pdf"], caso["texto"] = base + ".docx", base + ".pdf", como_texto(caso)
        # la ficha (con la clave de qué archivo es cada «Doc. N») se queda en los datos de la aplicación,
        # no junto al Word y el PDF: así la carpeta que se comparte no lleva los nombres de los archivos
        caso["id"] = time.strftime("%Y%m%d-%H%M%S")
        carpeta = _carpeta_fichas(self.proyecto["id"])
        os.makedirs(carpeta, exist_ok=True)
        with open(os.path.join(carpeta, caso["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in caso.items() if k != "texto"}, f, ensure_ascii=False, indent=1)
        return caso


class Cancelado(Exception):
    pass


def _tipo_doc(ext):
    return {".pdf": "PDF", ".docx": "Word", ".doc": "Word", ".odt": "Documento", ".xlsx": "Excel", ".xls": "Excel",
            ".pptx": "PowerPoint", ".eml": "Correo", ".msg": "Correo", ".zip": "Chat", ".txt": "Texto"}.get(ext, "Imagen" if ext in formatos.IMAGENES else "Documento")


RX_IMPORTE = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?![\d,])")


RX_CIFRA_OCR = re.compile(r"(?<![\d.,])\d{1,3}(?:[. ]?\d{3})*[.,] ?\d{2}(?!\d)")


def _norm_cifra(x):
    """Solo las cifras: el OCR escribe «8.188,43», «8188,43», «8.188.43» o «8 188, 43»."""
    return re.sub(r"\D", "", x)


def cifras_sin_respaldo(hecho, paginas, pagina):
    """Importes del hecho que no aparecen en el documento original (el modelo puede copiar mal una cifra de
    un escaneado). Se comparan solo las cifras de cada importe con las de todos los importes del documento citado."""
    cifras = RX_IMPORTE.findall(hecho)
    if not cifras or not paginas:
        return []
    en_doc = {_norm_cifra(x) for x in RX_CIFRA_OCR.findall(" ".join(paginas))}
    return [x for x in dict.fromkeys(cifras) if _norm_cifra(x) not in en_doc]


def fuente(h):
    base = "Doc. %d · pág. %d" % (h["doc"], h["pagina"])
    if h.get("comprobar"):
        base += " · comprobar " + ", ".join(h["comprobar"])
    return base


# ------------------------------------------------------------------ salidas

AVISO = ("Caso sintético elaborado en local por Seudónimo a partir de los documentos del expediente. Conserva las fechas, "
         "importes, datos médicos y demás hechos necesarios para trabajar el caso y omite los datos que permitirían "
         "identificar a las personas. Revíselo antes de usarlo: lo ha redactado un modelo de IA y cada hecho indica de qué "
         "documento y página procede. Si un hecho dice «comprobar», alguna de sus cifras no aparece tal cual en el original: "
         "compruébela antes de usarla.")


def secciones(caso):
    """[(titulo, [hechos])]: la cronología y, aparte, los hechos sin fecha agrupados por tipo."""
    con = [h for h in caso["hechos"] if h["fecha"]]
    sin = [h for h in caso["hechos"] if not h["fecha"]]
    res = [("Cronología", con)] if con else []
    for t, titulo in TIPOS.items():
        grupo = [h for h in sin if h["tipo"] == t]
        if grupo:
            res.append((titulo, grupo))
    return res


def como_texto(caso):
    """El caso en texto plano, para copiarlo y pegarlo en otra IA."""
    l = ["CASO SINTÉTICO", "", AVISO, ""]
    if caso["resumen"]:
        l += ["RESUMEN DEL CASO", caso["resumen"]]
        if caso.get("resumen_comprobar"):
            l.append("Cifras del resumen que no están en ningún hecho (compruébelas): " + ", ".join(caso["resumen_comprobar"]))
        l.append("")
    for titulo, hechos in secciones(caso):
        l.append(titulo.upper())
        for h in hechos:
            l.append("- %s%s (%s)" % (("%s · " % h["fecha"]) if h["fecha"] else "", h["hecho"], fuente(h)))
        l.append("")
    if caso["cuestiones"]:
        l.append("CUESTIONES A ANALIZAR")
        l += ["- " + c for c in caso["cuestiones"]]
        l.append("")
    l.append("DOCUMENTOS DE ORIGEN")
    l += ["- Doc. %d: %s, %d %s" % (d["n"], d["tipo"], d["paginas"], "página" if d["paginas"] == 1 else "páginas") for d in caso["documentos"]]
    return "\n".join(l).strip() + "\n"


def escribir_pdf(caso, ruta):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape as e

    tinta, oro, gris, linea = colors.HexColor("#1C1917"), colors.HexColor("#A07D25"), colors.HexColor("#57534E"), colors.HexColor("#E7E5E4")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=14, textColor=tinta)
    tit = ParagraphStyle("t", parent=base, fontName="Times-Bold", fontSize=24, leading=28, spaceAfter=4)
    sub = ParagraphStyle("s", parent=base, fontSize=9, textColor=gris, leading=12)
    h2 = ParagraphStyle("h2", parent=base, fontName="Times-Bold", fontSize=14, leading=18, textColor=tinta, spaceBefore=14, spaceAfter=6)
    aviso = ParagraphStyle("a", parent=base, fontSize=8.5, leading=11.5, textColor=gris, backColor=colors.HexColor("#FBF6EA"),
                           borderPadding=(6, 8, 6, 8), spaceBefore=6, spaceAfter=10)
    celda = ParagraphStyle("c", parent=base, fontSize=9, leading=12)
    celda_f = ParagraphStyle("cf", parent=celda, fontName="Helvetica-Bold")
    celda_g = ParagraphStyle("cg", parent=celda, fontSize=7.5, leading=10, textColor=gris)

    doc = SimpleDocTemplate(ruta, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Caso sintético", author=rutas.NOMBRE)
    h = [Paragraph("Caso sintético", tit),
         Paragraph("Elaborado el %s con %s %s · %d documento(s), %d página(s)" % (
             e(caso["fecha"]), e(rutas.NOMBRE), e(caso["version"]), len(caso["documentos"]), sum(d["paginas"] for d in caso["documentos"])), sub),
         Paragraph(e(AVISO), aviso)]
    if caso["resumen"]:
        h.append(Paragraph("Resumen del caso", h2))
        for par in [p for p in caso["resumen"].split("\n") if p.strip()]:
            h += [Paragraph(e(par), base), Spacer(1, 4)]
        if caso.get("resumen_comprobar"):
            h.append(Paragraph(e("Cifras del resumen que no están en ningún hecho (compruébelas): " + ", ".join(caso["resumen_comprobar"])), sub))
    for titulo, hechos in secciones(caso):
        h.append(Paragraph(e(titulo), h2))
        filas = [[Paragraph(e(x["fecha"] or "—"), celda_f), Paragraph(e(x["hecho"]), celda), Paragraph(e(fuente(x)), celda_g)] for x in hechos]
        t = Table(filas, colWidths=[24 * mm, 122 * mm, 24 * mm], repeatRows=0)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, linea),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        h.append(t)
    if caso["cuestiones"]:
        h.append(Paragraph("Cuestiones a analizar", h2))
        h.append(Paragraph("Propuestas por el modelo a partir de los hechos; revíselas.", sub))
        for c in caso["cuestiones"]:
            h.append(Paragraph("• " + e(c), base))
    h.append(Paragraph("Documentos de origen", h2))
    for d in caso["documentos"]:
        h.append(Paragraph("Doc. %d: %s, %d %s" % (d["n"], e(d["tipo"]), d["paginas"], "página" if d["paginas"] == 1 else "páginas"), base))

    def pie(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(gris)
        canvas.drawString(20 * mm, 10 * mm, "Caso sintético · sin datos identificativos · revisar antes de usar")
        canvas.setFillColor(oro)
        canvas.drawRightString(190 * mm, 10 * mm, str(doc_.page))
        canvas.restoreState()
    doc.build(h, onFirstPage=pie, onLaterPages=pie)


def escribir_docx(caso, ruta):
    """Un Word sencillo y limpio, escrito a mano (sin dependencias): títulos, párrafos y tablas."""
    import zipfile
    from xml.sax.saxutils import escape as e

    def run(t, negrita=False, color=None, tam=None, cursiva=False):
        pr = ""
        if negrita:
            pr += "<w:b/>"
        if cursiva:
            pr += "<w:i/>"
        if color:
            pr += '<w:color w:val="%s"/>' % color
        if tam:
            pr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (tam, tam)
        return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (("<w:rPr>%s</w:rPr>" % pr) if pr else "", e(t))

    def par(contenido, estilo=None, antes=0, despues=120, sombra=None):
        pp = ""
        if estilo:
            pp += '<w:pStyle w:val="%s"/>' % estilo
        if sombra:
            pp += '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % sombra
        pp += '<w:spacing w:before="%d" w:after="%d"/>' % (antes, despues)
        return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (pp, contenido)

    def tabla(filas):
        anchos = [1500, 6400, 1500]
        borde = '<w:top w:val="nil"/><w:left w:val="nil"/><w:right w:val="nil"/><w:bottom w:val="single" w:sz="4" w:color="E7E5E4"/>'
        xml = ['<w:tbl><w:tblPr><w:tblW w:w="9400" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
               '<w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar>'
               '</w:tblPr><w:tblGrid>%s</w:tblGrid>' % "".join('<w:gridCol w:w="%d"/>' % a for a in anchos)]
        for f in filas:
            xml.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>")
            for (txt, neg, col, tam), a in zip(f, anchos):
                xml.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/><w:tcBorders>%s</w:tcBorders></w:tcPr>%s</w:tc>'
                           % (a, borde, par(run(txt, neg, col, tam), despues=0)))
            xml.append("</w:tr>")
        xml.append("</w:tbl>")
        return "".join(xml) + par("", despues=60)

    cuerpo = [par(run("Caso sintético"), "Title"),
              par(run("Elaborado el %s con %s %s · %d documento(s), %d página(s)" % (
                  caso["fecha"], rutas.NOMBRE, caso["version"], len(caso["documentos"]), sum(d["paginas"] for d in caso["documentos"])),
                  color="57534E", tam=18), despues=200),
              par(run(AVISO, color="57534E", tam=17, cursiva=True), sombra="FBF6EA", despues=240)]
    if caso["resumen"]:
        cuerpo.append(par(run("Resumen del caso"), "Heading1"))
        cuerpo += [par(run(p)) for p in caso["resumen"].split("\n") if p.strip()]
        if caso.get("resumen_comprobar"):
            cuerpo.append(par(run("Cifras del resumen que no están en ningún hecho (compruébelas): " + ", ".join(caso["resumen_comprobar"]), color="A8341E", tam=17, cursiva=True)))
    for titulo, hechos in secciones(caso):
        cuerpo.append(par(run(titulo), "Heading1"))
        cuerpo.append(tabla([[(h["fecha"] or "—", True, None, 19), (h["hecho"], False, None, 19), (fuente(h), False, "78716C", 15)] for h in hechos]))
    if caso["cuestiones"]:
        cuerpo.append(par(run("Cuestiones a analizar"), "Heading1"))
        cuerpo.append(par(run("Propuestas por el modelo a partir de los hechos; revíselas.", color="57534E", tam=17, cursiva=True)))
        cuerpo += [par(run("•  " + c)) for c in caso["cuestiones"]]
    cuerpo.append(par(run("Documentos de origen"), "Heading1"))
    cuerpo += [par(run("Doc. %d: %s, %d %s" % (d["n"], d["tipo"], d["paginas"], "página" if d["paginas"] == 1 else "páginas")), despues=60)
               for d in caso["documentos"]]

    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    documento = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s'
                 '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1247" w:bottom="1134" w:left="1247" '
                 'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>') % (W, "".join(cuerpo))
    estilos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles %s>'
               '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="21"/>'
               '<w:szCs w:val="21"/><w:color w:val="1C1917"/><w:lang w:val="es-ES"/></w:rPr></w:rPrDefault>'
               '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="288" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
               '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
               '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="80"/></w:pPr>'
               '<w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/><w:b/><w:sz w:val="48"/><w:szCs w:val="48"/></w:rPr></w:style>'
               '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
               '<w:pPr><w:keepNext/><w:spacing w:before="320" w:after="120"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="4" w:color="D4A853"/></w:pBdr><w:outlineLvl w:val="0"/></w:pPr>'
               '<w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/><w:b/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>'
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
    rels_doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '</Relationships>')
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", documento)
        z.writestr("word/styles.xml", estilos)
        z.writestr("word/_rels/document.xml.rels", rels_doc)


# ------------------------------------------------------------------ dónde se guarda

def _carpeta_fichas(pid):
    return os.path.join(rutas.PROYECTOS, str(pid), "sinteticos")


def previos(pid):
    """Casos sintéticos ya creados en este expediente (los que conservan su Word o su PDF)."""
    res = []
    carpeta = _carpeta_fichas(pid)
    try:
        nombres = os.listdir(carpeta)
    except OSError:
        return res
    for n in nombres:
        if not n.endswith(".json"):
            continue
        try:
            c = cargar(pid, n[:-5])
        except (OSError, ValueError, KeyError):
            continue
        if os.path.isfile(c.get("docx", "")) or os.path.isfile(c.get("pdf", "")):
            res.append({"id": c["id"], "fecha": c["fecha"], "hechos": len(c["hechos"]), "docx": c.get("docx"), "pdf": c.get("pdf")})
    return sorted(res, key=lambda x: x["id"], reverse=True)


def cargar(pid, ident):
    if not re.fullmatch(r"\d{8}-\d{6}", ident or ""):
        raise KeyError(ident)
    with open(os.path.join(_carpeta_fichas(pid), ident + ".json"), encoding="utf-8") as f:
        caso = json.load(f)
    caso["texto"] = como_texto(caso)
    return caso


def carpetas_posibles(proyecto, archivos, modo):
    """Dónde puede haber casos sintéticos de este expediente (para poder abrirlos desde la aplicación)."""
    res = [os.path.join(modo["base"], CARPETA)]
    if modo.get("modo") != "carpeta":
        dirs = [os.path.dirname(a["ruta"]) for a in archivos if a.get("ruta")]
        try:
            comun = os.path.commonpath(dirs) if dirs else None
        except ValueError:
            comun = dirs[0] if dirs else None
        if comun:
            res.insert(0, os.path.join(comun, "Seudonimizados", CARPETA))
    return res


def destino(proyecto, archivos, modo):
    """Junto a los originales («Seudonimizados/Casos sintéticos» de su carpeta común) o en la carpeta
    de resultados del expediente. Si no se puede escribir, en la carpeta de respaldo."""
    cands = carpetas_posibles(proyecto, archivos, modo)
    for c in cands:
        try:
            os.makedirs(c, exist_ok=True)
            if os.access(c, os.W_OK):
                return c
        except OSError:
            continue
    return cands[-1]


_CASOS = {}
_CERROJO = threading.Lock()


def lanzar(proyecto, archivos, mapa, modo, modelo=None):
    with _CERROJO:
        c = _CASOS.get(proyecto["id"])
        if c and c.estado["fase"] == "trabajando":
            return c.estado
        c = Caso(proyecto, archivos, mapa, modelo)
        _CASOS[proyecto["id"]] = c
    dest = destino(proyecto, archivos, modo)
    threading.Thread(target=c.ejecutar, args=(dest,), daemon=True).start()
    return c.estado


def en_marcha():
    return any(c.estado["fase"] == "trabajando" for c in _CASOS.values())


def estado(pid):
    c = _CASOS.get(pid)
    return c.estado if c else None


def cancelar(pid):
    c = _CASOS.get(pid)
    if c:
        c.cancelar()
