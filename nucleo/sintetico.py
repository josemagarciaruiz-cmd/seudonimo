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
import contexto
import formatos
import motor
import proveedores
import rutas
from version import VERSION

TAM = 4500                    # letras de original por llamada al modelo
SALIDA_HECHOS = 3000          # tope de tokens de cada respuesta: sin él, el modelo puede quedarse repitiendo sin fin
SALIDA_RESUMEN = 2500
# lo que «Comprobar riesgo» generaliza solo en el caso sintético: lo que delata a la persona en su entorno y no
# suele hacer falta para el caso (la edad, las fechas, los importes, el puesto y la salud se quedan tal cual)
GENERALIZAR = {"familia", "nacionalidad", "unico", "lugar"}
CLINICO = re.compile(r"(?i)ansi|depres|llant|l[áa]bil|s[íi]ntom|trastorn|diagn[óo]st|dolor|taquicard|insomn|angustia|p[áa]nico|"
                     r"tembl|desesperanz|frustraci|psic|psiq|patolog|lesi[óo]n|fractur|limitaci|secuela|tratamiento|medicaci|"
                     r"enfermedad|incapacidad|baja|discapacidad|minusval")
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
- las fechas (escríbelas en formato dd/mm/aaaa; si solo consta el mes, mm/aaaa) y los plazos; si es un periodo de días («15-17/10/2026», «del 1 al 6 de octubre»), en la fecha pon el primer día y en el hecho el periodo entero; si el documento da el día y el mes sin año («21/09»), pon el año que le corresponde según el resto del documento, nunca uno inventado;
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

NÓMINAS, CERTIFICADOS Y MOVIMIENTOS: de cada nómina, UN solo hecho con el periodo, el total devengado, la base de cotización por contingencias comunes y el líquido, y los complementos de antigüedad, categoría o incapacidad temporal si los hay; nada de cuotas de la empresa ni de deducciones una a una. No confundas el LÍQUIDO A PERCIBIR con el TOTAL A DEDUCIR ni con la base de retención: si no ves claro qué cifra es cada una, no la pongas. De un certificado fiscal, un hecho con lo percibido y lo retenido en el ejercicio. De los movimientos bancarios, solo los cobros de prestaciones, uno por cobro.

TIPO: usa «retribucion» para nóminas, bases de cotización, certificados fiscales y cobros; «prestacion» para lo que reconoce o paga la Seguridad Social; «medico» para todo lo clínico.

LA FECHA DE CADA HECHO es la del día en que ocurrió (una baja, una resolución, un informe, un cobro). Los datos permanentes (diagnóstico de base, categoría, régimen, lateralidad, antigüedad ya reconocida) van sin fecha: no les pongas la fecha del documento.

En «pagina» pon el número N de la marca [[Página N]] donde está el hecho. Si un hecho no tiene fecha, deja «fecha» vacía. Como mucho 30 hechos, cada uno una sola vez (si el mismo dato se repite en varias páginas, escríbelo una vez) y en una o dos frases. No inventes nada que no esté en el texto, no repitas el texto legal genérico de los impresos (pies de recurso, protección de datos) y no saques hechos de portadas o membretes. Si no hay hechos relevantes, devuelve una lista vacía."""

# Tipos de asunto: qué conviene buscar en los documentos y qué datos deberían constar al final.
PLANTILLAS = {
    "general": {"nombre": "General", "foco": "", "clave": []},
    "seguridad_social": {
        "nombre": "Incapacidad o Seguridad Social",
        "foco": "la profesión habitual y sus funciones y requerimientos físicos o psíquicos; el inicio y las prórrogas de la incapacidad "
                "temporal y su contingencia; cada informe médico con su fecha, diagnóstico, exploración, pruebas, tratamiento, evolución y "
                "limitaciones; el dictamen del equipo de valoración; la resolución, su sentido, el grado y la fecha de notificación; la base "
                "reguladora y el porcentaje; la edad.",
        "clave": ["Profesión habitual y sus funciones", "Fecha de inicio de la incapacidad temporal", "Contingencia",
                  "Diagnósticos y limitaciones funcionales", "Dictamen del equipo de valoración", "Resolución, sentido y fecha",
                  "Fecha de notificación de la resolución", "Base reguladora", "Grado solicitado o reconocido", "Edad"]},
    "despido": {
        "nombre": "Despido o sanción",
        "foco": "la fecha de la comunicación y la de efectos; la causa alegada y los hechos que la sostienen; la antigüedad; el salario y su "
                "composición; la categoría, las funciones y la jornada; el tipo de contrato; la indemnización ofrecida o puesta a disposición; "
                "la conciliación, la papeleta o la demanda y sus fechas; situaciones de protección (embarazo, permisos, reducción de jornada, "
                "baja, representación) solo si constan.",
        "clave": ["Fecha de la comunicación", "Fecha de efectos", "Causa alegada", "Antigüedad", "Salario y su composición",
                  "Categoría y funciones", "Jornada y tipo de contrato", "Indemnización ofrecida", "Convenio aplicable"]},
    "cantidad": {
        "nombre": "Reclamación de cantidad",
        "foco": "el periodo reclamado; cada concepto debido con su importe y su origen (convenio, contrato, nómina); el salario pactado o de "
                "convenio; la categoría; los pagos hechos; las reclamaciones previas, la papeleta y sus fechas.",
        "clave": ["Periodo reclamado", "Conceptos y cuantías debidas", "Salario pactado o de convenio", "Categoría profesional",
                  "Convenio aplicable", "Pagos realizados", "Reclamación previa o papeleta"]},
}
PLANTILLAS["conciliacion"] = {
    "nombre": "Adaptación de jornada o conciliación",
    "foco": "la solicitud de adaptación (art. 34.8 ET) o de reducción, su fecha y lo que se pide exactamente (días, horario, "
            "lugar, porcentaje de trabajo a distancia); a quién se cuida, su grado de dependencia o discapacidad y por qué necesita "
            "cuidado; la jornada y el régimen anteriores; la negociación (plazo de quince días) y cada propuesta con su fecha; la "
            "respuesta de la empresa, su fecha y sus razones; el acuerdo, su duración y sus condiciones; el plazo de caducidad de "
            "veinte días hábiles para la demanda del art. 139 LRJS (es de caducidad, no de prescripción).",
    "clave": ["Fecha de la solicitud", "Medida solicitada", "Persona a cargo y su necesidad de cuidado", "Régimen anterior",
              "Respuesta de la empresa y su fecha", "Razones de la empresa", "Acuerdo alcanzado y su duración"]}
EQUIVALENCIAS = {"seguridad_social": "seguridad_social", "despido": "despido", "cantidad": "cantidad", "conciliacion": "conciliacion"}


def plantilla_de(proyecto, elegida=None):
    """La del diálogo si se ha elegido; si no, la que corresponde al tipo de asunto del expediente."""
    if elegida in PLANTILLAS:
        return elegida
    return EQUIVALENCIAS.get((proyecto or {}).get("plantilla") or "", "general")


ESQUEMA_RESUMEN = {
    "type": "object",
    "properties": {"resumen": {"type": "string"}, "cuestiones": {"type": "array", "items": {"type": "string"}}},
    "required": ["resumen", "cuestiones"],
}

PROMPT_RESUMEN = """Eres un graduado social español. Con la lista de HECHOS de un expediente (ya sin datos personales), escribe:
- «resumen»: el caso contado en dos o tres párrafos claros (sin añadir calificativos que no estén en los HECHOS: si un hecho no dice que una base es diaria o mensual, tú tampoco), en orden cronológico, con las fechas exactas, cuantías y datos médicos que importen. Usa siempre «la persona trabajadora» y expresiones neutras en cuanto al género, también en la profesión («responsable de almacén», no «jefa»). No añadas nada que no esté en los HECHOS.
- «cuestiones»: de tres a seis cuestiones jurídicas concretas que convendría analizar, cada una en una frase y propias de ESTE asunto (plazos, requisitos, prueba, recurso procedente…); no metas conceptos de otra materia (grado, contingencia o base reguladora solo si es un asunto de Seguridad Social).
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
    return formatos.paginas_por_filas(ruta, ext)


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


RX_RANGO = re.compile(r"^\s*(\d{1,2})\s*(?:[-–]|al?|y)\s*\d{1,2}\s*([/.-]\d{1,2}[/.-]\d{2,4})")


def _fecha_normal(f):
    r = RX_RANGO.match(f or "")
    if r:
        f = r.group(1) + r.group(2)          # «15-17/10/2026»: el hecho empieza el 15 (antes salía 15/17/2010)
    mm = RX_MES.match(f or "")
    if mm and 1 <= int(mm.group(1)) <= 12:
        return "%02d/%s" % (int(mm.group(1)), mm.group(2))       # solo consta el mes: no se inventa el día
    m = RX_FECHA.search(f or "")
    if not m:
        return ""
    a, mes, d = _clave_fecha(f)
    if not (1 <= mes <= 12 and 1 <= d <= 31):
        return ""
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
               "jefa": "jefe", "directora": "director", "coordinadora": "coordinador",
               "supervisora": "supervisor", "conductora": "conductor", "monitora": "monitor", "educadora": "educador",
               "profesora": "profesor", "maestra": "maestro", "abogada": "abogado", "psicóloga": "psicólogo",
               "fisioterapeuta": "fisioterapeuta", "contable": "contable", "socorrista": "socorrista"}
RX_PROFESION = re.compile(r"(?i)\b(?:(la|una|esta|dicha)\s+)?(%s)\b" % "|".join(re.escape(k) for k in sorted((k for k, v in PROFESIONES.items() if k != v), key=len, reverse=True)))

ARTICULOS = {"la": "el", "una": "un", "esta": "este", "dicha": "dicho"}
RX_PROFESION_FEM = re.compile(r"(?i)\b(?:(la|una|esta|dicha)\s+)?(t[ée]cnica|m[ée]dica|qu[íi]mica|f[íi]sica|mec[áa]nica|inform[áa]tica|"
                              r"psic[óo]loga|abogada|economista|ingeniera|arquitecta|educadora|monitora|conductora|"
                              r"trabajadora social)(?=\s+(?:en\b|superior|intermedi[oa]|especialista|sanitari[oa]|titulad[oa]|colegiad[oa]|"
                              r"de\s+(?:prevenci|riesgos|laboratorio|sistemas|empleo|recursos|selecci|familia|guardia|atenci|urgencias|"
                              r"cabecera|nivel|grado|formaci|calidad|mantenimiento|obra|proyectos)))")
FEM_A_GEN = {"tecnica": "técnico", "técnica": "técnico", "medica": "médico", "médica": "médico", "quimica": "químico",
             "química": "químico", "fisica": "físico", "física": "físico", "mecanica": "mecánico", "mecánica": "mecánico",
             "informatica": "informático", "informática": "informático", "psicologa": "psicólogo", "psicóloga": "psicólogo",
             "abogada": "abogado", "economista": "economista", "ingeniera": "ingeniero", "arquitecta": "arquitecto",
             "educadora": "educador", "monitora": "monitor", "conductora": "conductor", "trabajadora social": "trabajador social"}


def _profesion_fem(m):
    art, prof = m.group(1), FEM_A_GEN[m.group(2).lower()]
    if m.group(2)[0].isupper():
        prof = prof[0].upper() + prof[1:]
    if not art:
        return prof
    nuevo = ARTICULOS[art.lower()]
    return (nuevo[0].upper() + nuevo[1:] if art[0].isupper() else nuevo) + " " + prof


RX_ASCENDIENTE = re.compile(r"(?i)\b(?:la|el|una|un|su)\s+(?:persona\s+)?(?:ascendiente|descendiente|progenitor[a]?)"
                            r"(\s+(?:de|en)\s+(?:primer|segundo|1\.?er|2\.?º)\s+grado(?:\s+(?:por|de)\s+(?:consanguinidad|afinidad))?)?")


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
    texto = RX_PROFESION_FEM.sub(_profesion_fem, texto)
    texto = RX_ASCENDIENTE.sub(lambda m: ("Un" if m.group(0)[0].isupper() else "un") + " familiar" + (m.group(1) or ""), texto)
    texto = re.sub(r"\b(\d{1,3}(?:\.\d{3})+,\d{2})\s?%", r"\1 €", texto)      # un importe de miles no es un porcentaje
    for rx, neutro in NEUTROS:
        texto = rx.sub(lambda m, n=neutro: n[0].upper() + n[1:] if m.group(0)[0].isupper() else n, texto)
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    texto = re.sub(r"\s+([,.;:])", r"\1", texto)
    texto = re.sub(r",([:.;])", r"\1", texto)
    return pulir(texto.strip())


def pulir(texto):
    """Retoques de redacción tras quitar o generalizar datos: «de el» → «del», «a el» → «al», la misma
    expresión repetida en una enumeración («de un familiar, de un familiar») y la mayúscula del principio."""
    if not texto:
        return texto
    texto = re.sub(r"\b([Dd])e el\b", r"\1el", texto)
    texto = re.sub(r"\b([Aa]) el\b", r"\1l", texto)
    texto = re.sub(r"(?i)\b((?:de |a |con )?(?:un|una) (?:familiar|persona|centro de trabajo|empresa)),\s+\1\b", r"\1", texto)
    texto = re.sub(r"(?i)\b((?:de |a )?(?:un|una) familiar)(?:\s*,\s*\1)+", r"\1", texto)
    if texto[:1].islower():
        texto = texto[0].upper() + texto[1:]
    return texto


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
    def __init__(self, proyecto, archivos, mapa, modelo=None, plantilla=None):
        self.proyecto, self.archivos, self.mapa = proyecto, archivos, list(mapa or [])
        self.plantilla = plantilla_de(proyecto, plantilla)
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
        mensajes = [{"role": "system", "content": self._prompt_hechos()}, {"role": "user", "content": 'TEXTO:\n"""\n' + texto + '\n"""'}]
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

    def _esperar_permiso(self, ruta, i):
        """macOS pide permiso la primera vez (y tras cada actualización) para leer el Escritorio, Documentos o
        Descargas, y mientras el aviso está abierto la lectura se queda parada sin error. Si abrir el archivo
        tarda, se dice en la ventana qué pasa y qué hay que pulsar."""
        hecho = threading.Event()

        def abrir():
            try:
                with open(ruta, "rb") as f:
                    f.read(1)
            except OSError:
                pass
            hecho.set()
        threading.Thread(target=abrir, daemon=True).start()
        if hecho.wait(4):
            return
        carpeta = os.path.basename(os.path.dirname(ruta)) or ruta
        self.estado["mensaje"] = ("Esperando permiso para leer «%s». Busca el aviso de macOS «Seudónimo quiere acceder a…» "
                                  "(puede estar detrás de otras ventanas) y pulsa «Permitir»." % carpeta)
        self.estado["permiso"] = True
        while not hecho.wait(1):
            self._comprobar()
        self.estado.pop("permiso", None)
        self._paso(self.estado["progreso"], "Leyendo el documento %d de %d…" % (i, len(self.archivos)))

    def _repasar_nominas(self, prov, docs, hechos):
        """Segunda lectura de cada página de nómina: solo el periodo y las cuatro cifras del pie. Si cuadran
        (devengado − deducciones = líquido) y están en la página, sustituyen a lo que el modelo sacó de esa
        página en la primera lectura, que suele cruzar el líquido con el total a deducir."""
        nominas = [(d, n) for d in docs for n, pg in enumerate(d["paginas"], 1) if es_nomina(pg)]
        for k, (d, n) in enumerate(nominas, 1):
            self._comprobar()
            self._paso(0.85, "Repasando las cifras de las nóminas: %d de %d…" % (k, len(nominas)))
            nueva = self._leer_nomina(prov, d["paginas"], n)
            if not nueva:
                continue
            hechos = [h for h in hechos if not (h["doc"] == d["n"] and h["pagina"] == n and RX_NOMINA_HECHO.search(h["hecho"]))]
            hechos.append(dict(nueva, doc=d["n"], pagina=n))
        return hechos

    def _datos_que_faltan(self, prov, hechos, clave):
        """Los datos clave del asunto que no constan en los hechos. Preguntar «qué falta» hace que el modelo dé
        por ausente casi todo (en una prueba, 6 de 7 que sí estaban); por eso se le pide lo contrario: en qué hecho
        consta cada dato, con su número, y falta lo que no sabe situar en un hecho que exista."""
        lineas, total = [], 0
        for i, h in enumerate(hechos, 1):
            l = "%d. %s%s" % (i, ("%s · " % h["fecha"]) if h["fecha"] else "", h["hecho"][:300])
            if total + len(l) > 36000:
                break
            lineas.append(l)
            total += len(l) + 1
        esquema = {"type": "object", "properties": {"constan": {"type": "array", "items": {
            "type": "object", "properties": {"dato": {"type": "string", "enum": clave}, "hecho": {"type": "integer"}},
            "required": ["dato", "hecho"]}}}, "required": ["constan"]}
        prompt = ("Tienes la lista numerada de HECHOS de un expediente y una lista de DATOS. Para cada DATO, di el número del hecho "
                  "en el que consta (aunque esté dicho con otras palabras o solo en parte). Si de verdad no consta en ningún hecho, "
                  "pon 0.\nDATOS: " + "; ".join(clave))
        try:
            r = prov.estructurado(self.modelo, [{"role": "system", "content": prompt},
                                                {"role": "user", "content": "HECHOS:\n" + "\n".join(lineas)}],
                                  esquema, opciones={"num_ctx": 16384, "num_predict": 800})
        except Exception:  # noqa  (sin respuesta, mejor no decir nada que decir que falta todo)
            return []
        situados = {x.get("dato") for x in (r.get("constan") or []) if isinstance(x, dict)
                    and isinstance(x.get("hecho"), int) and 1 <= x["hecho"] <= len(lineas)}
        if not (r.get("constan") or []):
            return []
        return [x for x in clave if x not in situados]

    def _leer_nomina(self, prov, paginas, n):
        texto = pie_de_nomina(paginas[n - 1])
        mensajes = [{"role": "system", "content": PROMPT_NOMINA}, {"role": "user", "content": 'NÓMINA:\n"""\n' + texto + '\n"""'}]
        try:
            r = prov.estructurado(self.modelo, mensajes, ESQUEMA_NOMINA, opciones={"num_predict": 300})
        except Exception:  # noqa
            return None
        return hecho_de_nomina(r if isinstance(r, dict) else {}, paginas, n)

    def _prompt_hechos(self):
        pl = PLANTILLAS.get(getattr(self, "plantilla", "general"), PLANTILLAS["general"])
        if not pl["foco"]:
            return PROMPT_HECHOS
        return PROMPT_HECHOS + "\n\nES UN ASUNTO DE %s. Busca especialmente: %s" % (pl["nombre"].upper(), pl["foco"])

    def _comprobar(self):
        if self._cancelar:
            raise Cancelado()

    def _ejecutar(self, destino):
        prov = proveedores.actual()
        docs = []
        for i, a in enumerate(self.archivos, 1):
            self._comprobar()
            self._paso(0.02 + 0.13 * (i - 1) / max(1, len(self.archivos)), "Leyendo el documento %d de %d…" % (i, len(self.archivos)))
            self._esperar_permiso(a["ruta"], i)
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
        hechos = self._repasar_nominas(prov, docs, hechos)
        self._comprobar()
        for h in hechos:
            pags = docs[h["doc"] - 1]["paginas"]
            h["fecha"] = corregir_anios(h["fecha"], pags, h["pagina"]) if RX_FECHA.fullmatch(h["fecha"] or "") else h["fecha"]
            h["hecho"] = corregir_anios(h["hecho"], pags, h["pagina"])
            h["tipo"] = tipo_corregido(h["tipo"], h["hecho"])
        # fuera los repetidos (el mismo hecho contado en dos documentos)
        unicos = []
        for h in hechos:
            if any((u["fecha"] == h["fecha"] or not u["fecha"] or not h["fecha"]) and _parecidos(u["hecho"], h["hecho"],
                   0.6 if u["fecha"] == h["fecha"] else 0.85) for u in unicos):
                continue
            unicos.append(h)
        unicos.sort(key=lambda h: (_clave_fecha(h["fecha"]), h["doc"], h["pagina"]))
        for h in unicos:
            pags = docs[h["doc"] - 1]["paginas"]
            if h.get("nomina"):
                h["comprobar"] = list(h.get("comprobar_nomina") or []) + fechas_sin_respaldo(h["hecho"] + " " + h["fecha"], pags)
                continue
            h["comprobar"] = cifras_sin_respaldo(h["hecho"], pags, h["pagina"]) + \
                fechas_sin_respaldo(h["hecho"] + (" " + h["fecha"] if h["fecha"] and h["fecha"] not in h["hecho"] else ""), pags)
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
        resumen, cuestiones, faltan = "", [], []
        try:
            pl = PLANTILLAS[self.plantilla]
            esquema, prompt = ESQUEMA_RESUMEN, PROMPT_RESUMEN
            if pl["clave"]:
                prompt = PROMPT_RESUMEN + ("\nEs un asunto de %s. Enfoca el resumen y las cuestiones en lo que importa para ese asunto."
                                           % pl["nombre"].lower())
            r = prov.estructurado(self.modelo, [{"role": "system", "content": prompt},
                                                {"role": "user", "content": "HECHOS:\n" + lista}],
                                  esquema, opciones={"num_ctx": 16384, "num_predict": SALIDA_RESUMEN})
            resumen = limpiar(str(r.get("resumen", "")), self.mapa)
            cuestiones = [limpiar(str(c), self.mapa) for c in (r.get("cuestiones") or []) if str(c).strip()][:8]
        except Exception:  # noqa  (sin resumen, el informe sigue sirviendo)
            pass
        if PLANTILLAS[self.plantilla]["clave"]:
            self._comprobar()
            faltan = self._datos_que_faltan(prov, unicos, PLANTILLAS[self.plantilla]["clave"])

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

        self._comprobar()
        self._paso(0.97, "Comprobando si se podría reconocer a la persona…")
        generalizado = []
        try:
            riesgo = contexto.analizar("\n".join([resumen] + [h["hecho"] for h in unicos]), modelo=self.modelo,
                                       cancelado=lambda: self._cancelar,
                                       progreso=lambda i, n: self._paso(0.97 + 0.02 * i / max(1, n), "Comprobando si se podría reconocer a la persona: parte %d de %d…" % (i, n)))
            for x in sorted(riesgo["hallazgos"], key=lambda x: -len(x["texto"])):
                x["generalizado"] = generalizacion_sintetica(x)
                if x["categoria"] in GENERALIZAR and x.get("generalizado") and x["texto"] != x["generalizado"]:
                    resumen = aplicar_generalizacion(resumen, x["texto"], x["generalizado"])
                    for h in unicos:
                        h["hecho"] = pulir(aplicar_generalizacion(h["hecho"], x["texto"], x["generalizado"]))
                    generalizado.append({"categoria": x.get("nombre_categoria", x["categoria"]), "texto": x["texto"],
                                         "generalizado": x["generalizado"]})
        except Exception:  # noqa  (si el análisis falla, el informe se guarda igual)
            pass

        en_hechos = {_norm_cifra(x) for h in unicos for x in RX_IMPORTE.findall(h["hecho"])}
        resumen_comprobar = sorted({x for x in RX_IMPORTE.findall(resumen) if _norm_cifra(x) not in en_hechos})
        caso = {
            "resumen_comprobar": resumen_comprobar, "generalizado": generalizado, "discrepancias": discrepancias(unicos),
            "plantilla": self.plantilla, "nombre_plantilla": PLANTILLAS[self.plantilla]["nombre"], "faltan": faltan,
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
    malas = [x for x in dict.fromkeys(cifras) if _norm_cifra(x) not in en_doc]
    return malas + [x for x in cifras_fuera_de_fila(hecho, paginas, pagina) if x not in malas]


MESES_N = {m: i for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
MESES_N["setiembre"] = 9
_MES = "|".join(MESES_N)
_MES_ABREV = r"(?:%s|ene|feb|mar|abr|may|jun|jul|ago|sep|sept|oct|nov|dic)\.?" % _MES


def _mes(m):
    m = m.lower().rstrip(".")
    return MESES_N.get(m) or next(v for k, v in MESES_N.items() if k.startswith(m[:3]))


def _anio(a):
    a = int(a)
    return a + 2000 if a < 70 else a + 1900 if a < 100 else a


def fechas_del_documento(texto):
    """(días, meses): fechas exactas (d, m, a) y meses (m, a) que aparecen en el texto, escritas de cualquier forma."""
    dias, meses = set(), set()
    # con lookahead para no perder una fecha pegada a otro número («8 - 16/04/2023»), y el mismo separador dos veces
    for d, _, m, a in re.findall(r"(?=(?<!\d)(\d{1,2}) ?([/.-]) ?(\d{1,2}) ?\2 ?(\d{4}|\d{2})(?!\d))", texto):
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
            dias.add((int(d), int(m), _anio(a)))
            meses.add((int(m), _anio(a)))
    for d1, d2, m, a in re.findall(r"(?i)(\d{1,2})(?:\s+(?:al|a|y)\s+(\d{1,2}))?\s+de\s+(%s)\s+(?:de(?:l)?\s+)?(\d{4})" % _MES, texto):
        for d in (d1, d2):
            if d:
                dias.add((int(d), MESES_N[m.lower()], int(a)))
        meses.add((MESES_N[m.lower()], int(a)))
    for m, a in re.findall(r"(?i)\b(%s)\s*(?:de(?:l)?\s+|[/-]\s?)?(\d{4}|\d{2})\b" % _MES_ABREV, texto):
        meses.add((_mes(m), _anio(a)))
    for d1, d2, m, a in re.findall(r"(?<!\d)(\d{1,2})\s?[-–]\s?(\d{1,2})\s?/\s?(\d{1,2})\s?/\s?(\d{4})(?!\d)", texto):
        if 1 <= int(m) <= 12:
            for d in range(int(d1), int(d2) + 1) if 0 < int(d2) - int(d1) < 31 else (int(d1),):
                if 1 <= d <= 31:
                    dias.add((d, int(m), int(a)))
    for m, a in re.findall(r"(?<![\d/.-])(\d{1,2})\s?[/.-]\s?(\d{4})(?!\d)", texto):
        if 1 <= int(m) <= 12:
            meses.add((int(m), int(a)))
    return dias, meses


RX_DINERO = re.compile(r"(?i)€|\beuros?\b|salari|retribu|n[óo]mina|sueldo|devengad|l[íi]quido|\bpagas?\b|\bplus\b|complemento|"
                       r"irpf|honorario|cuota|abon|\bpago|importe|compensaci[óo]n|cotizaci[óo]n|base reguladora|finiquito|indemnizaci")


def tipo_corregido(tipo, hecho):
    """El modelo pone «retribucion» a casi todo: si el hecho no habla de dinero, es un hecho de la relación laboral."""
    if tipo == "retribucion" and not RX_DINERO.search(hecho or ""):
        return "laboral"
    return tipo


def corregir_anios(texto, paginas, pagina):
    """Una fecha «21/09» sin año en el original (una tabla de mensajes) a la que el modelo le ha puesto un año
    que no está en el documento: si ese día y mes aparecen en el documento con un solo año, se pone ese; si no,
    y la página citada lo escribe sin año, el año más frecuente del documento. Si no hay base, se deja (y saldrá
    con «comprobar»)."""
    if not paginas or not texto:
        return texto
    dias, _ = fechas_del_documento(" ".join(paginas))
    if not dias:
        return texto
    frecuencia = {}
    for _, _, a in dias:
        frecuencia[a] = frecuencia.get(a, 0) + 1
    mas = max(frecuencia, key=lambda a: frecuencia[a])
    pag = paginas[pagina - 1] if 1 <= pagina <= len(paginas) else ""

    def f(m):
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if (d, mes, a) in dias:
            return m.group(0)
        anios = {x for (dd, mm, x) in dias if dd == d and mm == mes}
        if len(anios) == 1:
            return "%02d/%02d/%04d" % (d, mes, anios.pop())
        if not anios and a not in frecuencia and re.search(r"(?<![\d/.-])0?%d\s?/\s?0?%d(?![\d]|\s?/\s?\d)" % (d, mes), pag):
            return "%02d/%02d/%04d" % (d, mes, mas)
        return m.group(0)
    return re.sub(r"(?<!\d)(\d{2})/(\d{2})/(\d{4})(?!\d)", f, texto)


def fechas_sin_respaldo(hecho, paginas):
    """Fechas del hecho que no están en el documento original. El primer o el último día de un mes valen si
    el documento nombra ese mes (periodos de nómina: «agosto 2026» → «01/08/2026 al 31/08/2026»)."""
    if not paginas:
        return []
    dias, meses = fechas_del_documento(" ".join(paginas))
    res = []
    for d, m, a in re.findall(r"(?<!\d)(\d{2})/(\d{2})/(\d{4})(?!\d)", hecho):
        d, m, a = int(d), int(m), int(a)
        if (d, m, a) in dias or ((d == 1 or d >= 28) and (m, a) in meses):
            continue
        res.append("%02d/%02d/%04d" % (d, m, a))
    for x in re.finditer(r"(?<![\d/])(\d{2})/(\d{4})(?!\d)", hecho):
        m, a = x.group(1), x.group(2)
        if not 1 <= int(m) <= 12 or re.search(r"(?i)(?:ley|decreto|orden|real|rdl?|lo|org[áa]nica|sentencia|recurso|auto|n\.?[ºo°]|"
                                                  r"expediente|art[íi]culo|directiva|reglamento)\W{0,3}(?:\w+\W{1,3}){0,2}$", hecho[:x.start()]):
            continue                       # «Ley 36/2011», «RDL 8/2015»: no son meses
        if (int(m), int(a)) not in meses:
            res.append("%s/%s" % (m, a))
    return list(dict.fromkeys(res))


# conceptos de nómina y de certificado que tienen su propia fila (rótulo e importes en la misma línea)
CONCEPTOS = [
    (r"salario\s+base", r"SALAR|SUELDO"),
    (r"plus\s+de\s+transporte|plus\s+transporte", r"TRANSP|PLUS\s+DE\s+T"),
    (r"(?:complemento\s+(?:de|por)\s+)?antig[üu]edad(?!\s+(?:reconocida|desde|de\s+trabajo|en\s+la\s+empresa|laboral))", r"ANTIG"),
    (r"diferencia\s+de\s+categor[íi]a", r"DIFEREN"),
    (r"prorrata", r"PRORR|RORRAT|P\.?\s?EXTRA"),
    (r"retenci[óo]n(?:es)?(?:\s+(?:por|de|del))?\s+(?:el\s+)?irpf|retenci[óo]n(?:es)?\s+practicadas?", r"RETENC|IRPF|RETENCI"),
    (r"l[íi]quido(?:\s+a\s+percibir)?", r"L[IÍ1]QU|PERCIBIR"),
    (r"total\s+devengado", r"DEVENG"),
]
RX_CONCEPTOS = [(re.compile(r"(?i)\b(?:%s)\b[^.;:]{0,45}?(%s)" % (a, RX_IMPORTE.pattern)), re.compile(b, re.I)) for a, b in CONCEPTOS]


RX_NOMINA_HECHO = re.compile(r"(?i)l[íi]quido|devengad|base\s+de\s+cotizaci|retribuci[óo]n\s+total|remuneraci[óo]n\s+total|total\s+a\s+deducir|n[óo]mina")
ESQUEMA_NOMINA = {"type": "object", "properties": {k: {"type": "string"} for k in (
    "periodo", "total_devengado", "total_a_deducir", "liquido", "base_contingencias_comunes")},
    "required": ["periodo", "total_devengado", "total_a_deducir", "liquido", "base_contingencias_comunes"]}
PROMPT_NOMINA = """Es el pie de una nómina española escaneada, reconstruido por filas (« | » separa columnas; los rótulos de una tabla suelen ir en una fila y sus cifras en la de debajo, en el mismo orden).
Copia EXACTAMENTE, como aparecen, estas cifras: el TOTAL DEVENGADO, el TOTAL A DEDUCIR, el LÍQUIDO A PERCIBIR y la BASE de cotización por CONTINGENCIAS COMUNES; y el periodo de la nómina como mm/aaaa.
Comprueba que el total devengado menos el total a deducir da el líquido. Si no ves clara una cifra, déjala vacía: no la deduzcas ni la calcules."""


def es_nomina(texto):
    t = texto or ""
    return bool(re.search(r"(?i)DEVENG", t) and re.search(r"(?i)L[IÍ1]QU|PERCIBIR|A\s+DEDUCIR", t) and re.search(r"(?i)COTIZ|CONTINGENC|BASE", t))


def pie_de_nomina(texto):
    """De la nómina, desde la primera fila de totales o de bases (y la tabla de conceptos si la página es corta)."""
    filas = (texto or "").splitlines()
    for i, l in enumerate(filas):
        if re.search(r"(?i)REMUNERACI|BASES?\s+DE\s+COTIZ|TOTAL\s+DEVENG|DEVENGADO", l):
            inicio = max(0, i - 3)
            pie = "\n".join(filas[inicio:])
            return pie if len(pie) > 200 else "\n".join(filas[max(0, i - 12):])
    return "\n".join(filas)[-2500:]


def _centimos(x):
    x = (x or "").strip()
    m = RX_CIFRA_OCR.search(x) or re.search(r"\d+[.,]\d{2}", x)
    if not m:
        return None
    d = _norm_cifra(m.group(0))
    return int(d) if d.isdigit() and len(d) >= 3 else None


def _euros(c):
    e, ct = divmod(c, 100)
    return "{:,}".format(e).replace(",", ".") + ",%02d" % ct


def hecho_de_nomina(r, paginas, n):
    """El hecho de una nómina a partir de la segunda lectura, solo con cifras que están en la página.
    Si devengado − deducciones = líquido, sale sin aviso; si no cuadra, todas sus cifras llevan «comprobar»."""
    pagina = paginas[n - 1]
    en_pagina = {_norm_cifra(x) for x in RX_CIFRA_OCR.findall(pagina)}
    v = {}
    for k in ("total_devengado", "total_a_deducir", "liquido", "base_contingencias_comunes"):
        c = _centimos(str(r.get(k, "")))
        v[k] = c if c is not None and str(c) in en_pagina else None
    dev, ded, liq, base = v["total_devengado"], v["total_a_deducir"], v["liquido"], v["base_contingencias_comunes"]
    pie = _unir_cifras_partidas(pie_de_nomina(pagina))
    base_fp, irpf = bases_del_pie(pie)
    if base_fp is not None and _norm_cifra(_euros(base_fp)) in en_pagina and pie.count(_euros(base_fp)) >= 2:
        base = base_fp                      # la base de formación profesional, impresa también en su columna de bases
    trio = trio_de_nomina(pie, (dev, ded, liq))
    if trio:
        dev, ded, liq = trio
        cuadra = True
    else:
        if dev is not None and ded is not None and (liq is None or dev - ded != liq) and str(dev - ded) in en_pagina:
            liq = dev - ded                 # el líquido impreso es por definición devengado − deducciones
        if dev is None and liq is None:
            return None
        cuadra = dev is not None and ded is not None and liq is not None and dev - ded == liq
        if not cuadra and liq is not None and dev is not None and ded is None and str(dev - liq) in en_pagina:
            ded, cuadra = dev - liq, True
        if cuadra and base_fp is not None and dev == base_fp and irpf != dev:
            cuadra = False                  # base − prorrata = remuneración: la suma de las bases, no la de la nómina
    periodo = ""
    m = re.match(r"^\s*(\d{1,2})[/.-](\d{4})\s*$", str(r.get("periodo", "")))
    if m and 1 <= int(m.group(1)) <= 12:
        periodo = "%02d/%s" % (int(m.group(1)), m.group(2))
    dias, meses = fechas_del_documento(pagina)
    if periodo and (int(periodo[:2]), int(periodo[3:])) not in meses:
        periodo = ""
    if not periodo:
        cands = re.findall(r"(?i)\b\d{1,2}\s+(?:al|a)\s+\d{1,2}\s+de\s+(%s)\s+(?:de(?:l)?\s+)?(\d{4})" % _MES, pagina)
        if cands:
            periodo = "%02d/%s" % (MESES_N[cands[0][0].lower()], cands[0][1])
    partes = []
    if dev is not None:
        partes.append("total devengado de %s €" % _euros(dev))
    if ded is not None:
        partes.append("total a deducir de %s €" % _euros(ded))
    if liq is not None:
        partes.append("líquido a percibir de %s €" % _euros(liq))
    if base is not None:
        partes.append("base de cotización por contingencias comunes de %s €" % _euros(base))
    if periodo:
        nombre_mes = [k for k, x in MESES_N.items() if x == int(periodo[:2]) and k != "setiembre"][0]
        cab = "Nómina de %s de %s" % (nombre_mes, periodo[3:])
    else:
        cab = "Nómina"
    texto = cab + ": " + ", ".join(partes[:-1]) + (" y " if len(partes) > 1 else "") + partes[-1] + "."
    return {"fecha": periodo, "tipo": "retribucion", "hecho": texto, "nomina": True, "cuadra": cuadra,
            "comprobar_nomina": [] if cuadra else [_euros(x) for x in (dev, ded, liq, base) if x is not None]}


RX_PARTIDA_MILES = re.compile(r"(?<![\d.,])(\d{1,3})\.\s+(\d{3},\d{2})(?!\d)")
RX_PARTIDA_CENT = re.compile(r"(?<![\d,])(\d{1,3}(?:\.\d{3})*),\s+(\d{2})(?![\d,])")


def _unir_cifras_partidas(texto):
    """El OCR parte a veces una cifra con un espacio («2. 751,60», «401, 31»): se recompone."""
    texto = RX_PARTIDA_MILES.sub(r"\1.\2", texto or "")
    return RX_PARTIDA_CENT.sub(r"\1,\2", texto)


def _mayor_de_linea(pie, rx):
    for l in (pie or "").splitlines():
        if rx.search(l):
            cs = [c for c in (_centimos(x) for x in RX_CIFRA_OCR.findall(l)) if c and c >= 10000]
            if cs:
                return max(cs)
    return None


def bases_del_pie(pie):
    """La base de formación profesional (la mayor cifra de su línea, junto al 0,10 %) y la base sujeta a IRPF
    (la mayor de la línea del IRPF), que en el recibo oficial coincide con el total devengado salvo exentos."""
    return (_mayor_de_linea(pie, re.compile(r"(?i)FORMACI[OÓ]N|APORTACI[OÓ]N")),
            _mayor_de_linea(pie, re.compile(r"(?i)I\.?R\.?P\.?F")))


def trio_de_nomina(pie, pistas=()):
    """Las tres cifras del pie de la nómina que cuadran: devengado = deducciones + líquido. El OCR mezcla los
    rótulos, pero la aritmética no engaña. Trampa conocida: en el bloque de bases, remuneración + prorrata = base
    de cotización, que también suma. Por eso se prefiere el trío cuyo mayor es la base sujeta a IRPF (el
    devengado), se descartan los que suman a la base de formación profesional y, si quedan varios, solo se toma
    el que contenga alguna cifra leída por el modelo. Si no queda uno solo, no se adivina."""
    pie = _unir_cifras_partidas(pie)
    cifras = sorted({c for c in (_centimos(x) for x in RX_CIFRA_OCR.findall(pie)) if c and c >= 1000})
    if len(cifras) > 40:
        return None
    conjunto = set(cifras)
    trios = set()
    for i, b in enumerate(cifras):
        for c in cifras[i:]:
            if b + c in conjunto:
                trios.add((b + c, min(b, c), max(b, c)))
    if not trios:
        return None
    base_fp, irpf = bases_del_pie(pie)
    con_irpf = {t for t in trios if irpf and t[0] == irpf}
    if len(con_irpf) == 1:
        return next(iter(con_irpf))
    if base_fp:
        trios = {t for t in trios if t[0] != base_fp}
    pistas = {x for x in pistas if x}
    if len(trios) > 1 and pistas:
        con_pista = {t for t in trios if pistas & set(t)}
        if con_pista:
            trios = con_pista
    if len(trios) != 1:
        return None
    return next(iter(trios))


def cifras_fuera_de_fila(hecho, paginas, pagina):
    """Importes que el hecho atribuye a un concepto («salario base de 1.099,98 €») y que en la página citada
    (o sus vecinas) no están en la fila de ese concepto ni en las dos de debajo de su rótulo: el modelo los ha cruzado."""
    if not paginas or not 1 <= pagina <= len(paginas):
        return []
    filas = [l for k in (pagina - 1, pagina - 2, pagina) if 0 <= k < len(paginas) for l in [None] + paginas[k].splitlines()]
    res = []
    for rx, rotulo in RX_CONCEPTOS:
        for m in rx.finditer(hecho):
            cifra = _norm_cifra(m.group(1))
            vista, bien = False, False
            for i, l in enumerate(filas):
                if l is None or cifra not in {_norm_cifra(x) for x in RX_CIFRA_OCR.findall(l)}:
                    continue
                vista = True
                if rotulo.search(l):
                    bien = True
                    break
                # rótulos en una fila y cifras debajo (pie de nómina, certificado): se mira hasta dos filas
                # más arriba, pero sin pasar por otra fila con importes (sería otra línea de la tabla)
                for j in (i - 1, i - 2):
                    if j < 0 or not filas[j] or RX_CIFRA_OCR.search(filas[j]):
                        break
                    if rotulo.search(filas[j]):
                        bien = True
                        break
                if bien:
                    break
            if vista and not bien and m.group(1) not in res:
                res.append(m.group(1))
    return res


def fuente(h):
    base = "Doc. %d · pág. %d" % (h["doc"], h["pagina"])
    if h.get("comprobar") and not h.get("revisado"):
        base += " · comprobar " + ", ".join(h["comprobar"])
    return base


# ------------------------------------------------------------------ salidas

AVISO = ("Caso sintético elaborado en local por Seudónimo a partir de los documentos del expediente. Conserva las fechas, "
         "importes, datos médicos y demás hechos necesarios para trabajar el caso y omite los datos que permitirían "
         "identificar a las personas. Revíselo antes de usarlo: lo ha redactado un modelo de IA y cada hecho indica de qué "
         "documento y página procede. Si un hecho dice «comprobar», alguna de sus cifras no aparece tal cual en el original "
         "o no está en la fila del concepto al que se atribuye: compruébela antes de usarla. Los detalles personales que "
         "no hacen falta para el caso (situación familiar, origen, rasgos) se escriben de forma más general.")


ATRIBUTOS = [
    ("Categoría profesional", re.compile(r"(?i)categor[íi]a(?:\s+profesional)?\s+(?:de\s+|como\s+)?([a-záéíóúñ][^.,;()\d]{3,60}?)(?=\s+(?:y|en|con|desde|para|que|el|la|del)\b|[.,;()]|$)"), "texto"),
    ("Fecha de antigüedad", re.compile(r"(?i)antig[üu]edad[^.;]{0,40}?(\d{2}/\d{2}/\d{4})"), "fecha"),
    ("Fecha de alta", re.compile(r"(?i)\bfecha\s+de\s+alta[^.;]{0,25}?(\d{2}/\d{2}/\d{4})"), "fecha"),
    ("Base reguladora", re.compile(r"(?i)base\s+reguladora[^.;]{0,30}?(%s)" % RX_IMPORTE.pattern), "cifra"),
    ("Grado o contingencia", re.compile(r"(?i)\b(?:por\s+)?(enfermedad\s+com[úu]n|accidente\s+no\s+laboral|accidente\s+de\s+trabajo|enfermedad\s+profesional)\b"), "texto"),
]
_RUIDO_CATEGORIA = re.compile(r"(?i)^(?:la|el|una|un)\s+|\s+(?:del|de\s+la|en\s+el)\s+r[ée]gimen.*$")


PARENTESCO = re.compile(r"(?i)\b(?:(?:su|la|el|sus|los|las|al|del|de\s+la|de\s+su|a\s+su|a\s+la)\s+)?(madre|padre|hij[oa]s?|herman[oa]s?|espos[oa]|marido|mujer|pareja|"
                        r"abuel[oa]s?|nieto?a?s?|t[íi][oa]s?|suegr[oa]s?|cuñad[oa]s?|primo?a?s?|sobrin[oa]s?|progenitor(?:a|es)?)\b")


def generalizacion_sintetica(x):
    """Cómo se generaliza un hallazgo de «Comprobar riesgo» en el caso sintético. La situación familiar se
    escribe sin parentesco («la madre» → «un familiar»), que conserva lo que pasó (un fallecimiento, una
    enfermedad) sin decir quién; la lateralidad no se toca (cuenta en muchas incapacidades) y «única» solo
    se generaliza si de verdad dice que es la única o la más… del entorno."""
    t, cat = x["texto"], x["categoria"]
    if cat != "familia" and CLINICO.search(t):
        return t                         # lo clínico es el caso: nunca se generaliza
    if cat == "rasgo" and re.search(r"(?i)diestr|zurd|lateralidad|ambidiestr", t):
        return t
    if cat == "unico" and not re.search(r"(?i)\b(?:únic[oa]s?|unic[oa]s?|sol[oa]\b|m[aá]s\s)", t):
        return t
    if cat == "familia":
        def f(m):
            pre = m.group(0)[:m.start(1) - m.start(0)].lower().strip()
            return ("de un familiar" if pre.startswith("de") or pre == "del" else "a un familiar" if pre.startswith("a") else "un familiar")
        nuevo = PARENTESCO.sub(f, t)
        return nuevo                     # sin parentesco no hay nada que quitar («situación familiar» se queda)
    return x.get("generalizado") or t


def aplicar_generalizacion(texto, dato, general):
    """Cambia el dato por su forma general cuidando el artículo de delante: «de la madre por…» con
    «un familiar por…» queda «de un familiar por…», no «de la un familiar»."""
    if not re.match(r"(?i)un[ao]?\s", general):
        return texto.replace(dato, general)
    rx = re.compile(r"(?i)(?:\b(de\s+la|de\s+las|de\s+los|del|de\s+su|de\s+sus|a\s+la|a\s+su|al|la|el|las|los|su|sus)\s+)?" + re.escape(dato))

    def f(m):
        art = (m.group(1) or "").lower()
        pre = "de " if art.startswith("de") else "a " if art.startswith("a") else ""
        if m.group(0)[:1].isupper() and not pre:
            return general[0].upper() + general[1:]
        return (m.group(0)[0] if pre and m.group(0)[0].isupper() else "") + (pre[1:] if pre and m.group(0)[0].isupper() else pre) + general
    return rx.sub(f, texto)


def discrepancias(hechos):
    """Datos que deberían ser uno solo (categoría, antigüedad, base reguladora…) y aparecen con valores
    distintos en documentos distintos: [{"dato", "valores": [{"valor", "fuentes"}]}]."""
    res = []
    for nombre, rx, clase in ATRIBUTOS:
        vistos = {}
        for h in hechos:
            for m in rx.finditer(h["hecho"]):
                v = m.group(1).strip()
                if nombre == "Categoría profesional" and (re.search(r"(?i)diferencia\s+de\s*$", h["hecho"][:m.start()][-20:])
                                                          or re.match(r"(?i)(?:o|y|e|u|-)\b", v)):
                    continue
                if clase == "texto":
                    v = _RUIDO_CATEGORIA.sub("", v).strip().lower()
                    clave = motor.clave(re.sub(r"(?i)\b(?:de|con|en|los|las|el|la)\b", " ", v))
                    clave = re.sub(r"s\b", "", re.sub(r"\s+", " ", clave)).strip()   # «empleados administrativos» = «empleado administrativo»
                else:
                    clave = _norm_cifra(v)
                if len(clave) < 3:
                    continue
                e = vistos.setdefault(clave, {"valor": v, "fuentes": [], "docs": set()})
                if fuente_corta(h) not in e["fuentes"]:
                    e["fuentes"].append(fuente_corta(h))
                e["docs"].add(h["doc"])
        if len(vistos) > 1:
            res.append({"dato": nombre, "valores": [{"valor": e["valor"], "fuentes": e["fuentes"][:4]} for e in vistos.values()]})
    return res


def fuente_corta(h):
    return "Doc. %d · pág. %d" % (h["doc"], h["pagina"])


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
    l = ["CASO SINTÉTICO"] + (["Asunto: " + caso["nombre_plantilla"]] if caso.get("plantilla", "general") != "general" else []) + ["", AVISO, ""]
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
    if caso.get("faltan"):
        l.append("DATOS QUE NO CONSTAN EN LOS DOCUMENTOS (%s)" % caso.get("nombre_plantilla", "").upper())
        l += ["- " + x for x in caso["faltan"]]
        l.append("")
    if caso.get("discrepancias"):
        l.append("DATOS QUE NO COINCIDEN ENTRE DOCUMENTOS (COMPRUÉBELOS)")
        for d in caso["discrepancias"]:
            l.append("- %s: %s" % (d["dato"], "; ".join("«%s» (%s)" % (v["valor"], ", ".join(v["fuentes"])) for v in d["valores"])))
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
         Paragraph(("Asunto: %s · " % e(caso["nombre_plantilla"]) if caso.get("plantilla", "general") != "general" else "") +
                   "Elaborado el %s con %s %s · %d documento(s), %d página(s)" % (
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
    if caso.get("faltan"):
        h.append(Paragraph("Datos que no constan en los documentos", h2))
        h.append(Paragraph("Para un asunto de %s convendría tener estos datos, que no aparecen en los documentos tratados." % e(caso.get("nombre_plantilla", "").lower()), sub))
        for x in caso["faltan"]:
            h.append(Paragraph("• " + e(x), base))
    if caso.get("discrepancias"):
        h.append(Paragraph("Datos que no coinciden entre documentos", h2))
        h.append(Paragraph("El mismo dato aparece con valores distintos según el documento; compruébelo en los originales.", sub))
        for d in caso["discrepancias"]:
            h.append(Paragraph("<b>%s:</b> %s" % (e(d["dato"]), e("; ".join("«%s» (%s)" % (v["valor"], ", ".join(v["fuentes"])) for v in d["valores"]))), base))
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
              par(run(("Asunto: %s · " % caso["nombre_plantilla"] if caso.get("plantilla", "general") != "general" else "") +
                      "Elaborado el %s con %s %s · %d documento(s), %d página(s)" % (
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
    if caso.get("faltan"):
        cuerpo.append(par(run("Datos que no constan en los documentos"), "Heading1"))
        cuerpo.append(par(run("Para un asunto de %s convendría tener estos datos, que no aparecen en los documentos tratados." % caso.get("nombre_plantilla", "").lower(), color="57534E", tam=17, cursiva=True)))
        cuerpo += [par(run("•  " + x)) for x in caso["faltan"]]
    if caso.get("discrepancias"):
        cuerpo.append(par(run("Datos que no coinciden entre documentos"), "Heading1"))
        cuerpo.append(par(run("El mismo dato aparece con valores distintos según el documento; compruébelo en los originales.", color="57534E", tam=17, cursiva=True)))
        cuerpo += [par(run(d["dato"] + ": ", negrita=True) + run("; ".join("«%s» (%s)" % (v["valor"], ", ".join(v["fuentes"])) for v in d["valores"]))) for d in caso["discrepancias"]]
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


def guardar_cambios(pid, ident, cambios, mapa=(), modelo=None):
    """Aplica las correcciones hechas en la revisión: cada hecho se puede reescribir, cambiar de fecha, dar por
    bueno o borrar; el resumen y las cuestiones, reescribir. Lo escrito a mano pasa también por la limpieza
    (por si se cuela un nombre) y el Word y el PDF se vuelven a generar en el mismo sitio."""
    caso = cargar(pid, ident)
    hechos = caso["hechos"]
    por_indice = {int(c["i"]): c for c in cambios.get("hechos", []) if str(c.get("i", "")).isdigit()}
    # lo escrito a mano: datos del expediente, reglas y una pasada del modelo, como el resto del informe
    escritos = [str(c["hecho"]) for c in por_indice.values() if str(c.get("hecho", "")).strip()]
    if "resumen" in cambios:
        escritos.append(str(cambios["resumen"]))
    extra = list(mapa or [])
    if escritos and modelo:
        try:
            extra += [x for x in motor.detectar_gemma("\n".join(escritos), modelo=modelo, costura=False)
                      if x.get("tipo") != "F_NACIMIENTO" or not RX_FECHA.fullmatch(x.get("texto", "").strip())]
        except Exception:  # noqa
            pass
    nuevos = []
    for i, h in enumerate(hechos):
        c = por_indice.get(i)
        if c:
            if c.get("borrar"):
                continue
            if "hecho" in c and str(c["hecho"]).strip() and str(c["hecho"]).strip() != h["hecho"]:
                h["hecho"] = limpiar(str(c["hecho"]).strip()[:2000], extra)
                h["editado"] = True
            if "fecha" in c:
                f = str(c["fecha"]).strip()
                h["fecha"] = _fecha_normal(f) if f else ""
            if c.get("revisado") or h.get("editado"):
                h["revisado"], h["comprobar"] = True, []
        nuevos.append(h)
    nuevos.sort(key=lambda h: (_clave_fecha(h["fecha"]), h["doc"], h["pagina"]))
    caso["hechos"] = nuevos
    if "resumen" in cambios:
        caso["resumen"] = limpiar(str(cambios["resumen"])[:8000], extra)
        caso["resumen_comprobar"] = []
    if "cuestiones" in cambios:
        caso["cuestiones"] = [limpiar(str(x)[:600]) for x in cambios["cuestiones"] if str(x).strip()][:10]
    caso["discrepancias"] = discrepancias(nuevos)
    caso["revisado"] = time.strftime("%d/%m/%Y %H:%M")
    for ruta, escribir in ((caso.get("docx"), escribir_docx), (caso.get("pdf"), escribir_pdf)):
        if ruta and os.path.isdir(os.path.dirname(ruta)):
            escribir(caso, ruta)
    caso.pop("texto", None)
    with open(os.path.join(_carpeta_fichas(pid), ident + ".json"), "w", encoding="utf-8") as f:
        json.dump(caso, f, ensure_ascii=False, indent=1)
    caso["texto"] = como_texto(caso)
    c = _CASOS.get(pid)
    if c and (c.estado.get("resultado") or {}).get("id") == ident:
        c.estado["resultado"] = caso
    return caso


def cifras_y_fechas(texto):
    """Lo que conviene señalar en el original: los importes y las fechas del hecho."""
    return RX_IMPORTE.findall(texto or "") + re.findall(r"(?<!\d)\d{2}/\d{2}/\d{4}(?!\d)", texto or "")


def rx_en_original(dato):
    """Cómo puede estar escrito un importe o una fecha en el original (el OCR pone o quita puntos y espacios)."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", dato)
    if m:
        d, mm, a = m.groups()
        mes = [k for k, v in MESES_N.items() if v == int(mm)]
        return re.compile(r"(?i)(?<!\d)0?%d ?[/.-] ?0?%d ?[/.-] ?(?:%s|%s)(?!\d)|(?<!\d)0?%d\s+de\s+(?:%s)\s+(?:de(?:l)?\s+)?%s"
                          % (int(d), int(mm), a, a[2:], int(d), "|".join(mes), a))
    digitos = re.sub(r"\D", "", dato)
    return re.compile(r"(?<!\d)" + r"[ .,]?".join(digitos[:-2]) + r" ?[.,] ?" + r"".join(digitos[-2:]) + r"(?!\d)")


def lineas_de_palabras(palabras):
    """Las palabras de una página con texto (x0, y0, x1, y1, texto, bloque, línea, n.º) agrupadas en líneas con
    el mismo formato que el OCR: {"texto", "rect", "palabras": [(Rect, inicio, fin)]}."""
    from pdfdoc import Rect
    lineas = {}
    for w in palabras:
        lineas.setdefault((w[5], w[6]), []).append(w)
    res = []
    for _, ws in sorted(lineas.items()):
        texto, pals, r = "", [], None
        for w in sorted(ws, key=lambda w: w[0]):
            if texto:
                texto += " "
            caja = Rect(w[0], w[1], w[2], w[3])
            pals.append((caja, len(texto), len(texto) + len(w[4])))
            texto += w[4]
            r = caja if r is None else r | caja
        res.append({"texto": texto, "rect": r, "palabras": pals})
    return res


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


def lanzar(proyecto, archivos, mapa, modo, modelo=None, plantilla=None):
    with _CERROJO:
        c = _CASOS.get(proyecto["id"])
        if c and c.estado["fase"] == "trabajando":
            return c.estado
        c = Caso(proyecto, archivos, mapa, modelo, plantilla)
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
