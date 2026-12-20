# -*- coding: utf-8 -*-
"""Transcripción y diarización de audios, todo en este ordenador.

Un audio o vídeo (juicio, reunión, nota de voz…) se convierte a WAV mono de 16 kHz (PyAV), whisper.cpp lo
transcribe con marcas de tiempo por palabra, sherpa-onnx separa las voces (segmentación pyannote 3.0 y huellas
de voz TitaNet) y cada palabra se asigna a quien hablaba en ese momento. El resultado se guarda en el expediente
y se escribe un Word con quién habla y a qué minuto, y unos subtítulos (.srt) para ir al momento exacto.

El audio no sale del equipo: los modelos se descargan una sola vez y todo se ejecuta en local."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import wave

import requests

import rutas
import voz

# Formatos que se pueden transcribir (audio y vídeo: de los vídeos se toma solo el sonido)
AUDIO = {".mp3", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".aac", ".flac", ".wma", ".amr", ".3gp", ".aiff", ".aif",
         ".caf", ".mp4", ".m4v", ".mov", ".mkv", ".avi", ".wmv", ".webm", ".mpeg", ".mpg", ".mts"}
LIMITE_BYTES = 8 * 1024 ** 3          # 8 GB: un juicio grabado en vídeo puede ocupar varios GB
FRECUENCIA = 16000

CARPETA = os.path.join(rutas.DATOS, "transcripcion")
# Modelos de la diarización (se descargan una vez, unos 46 MB en total)
_REL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
MODELOS = [
    {"id": "segmentacion", "archivo": "segmentacion-pyannote-3.0.onnx", "mb": 6,
     "url": _REL + "speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",
     "dentro": "sherpa-onnx-pyannote-segmentation-3-0/model.onnx",
     "descripcion": "Detecta cuándo cambia la persona que habla (pyannote 3.0, licencia MIT)."},
    {"id": "voces", "archivo": "voces-titanet-small.onnx", "mb": 40,
     "url": _REL + "speaker-recongition-models/nemo_en_titanet_small.onnx",
     "descripcion": "Distingue unas voces de otras (TitaNet-S de NVIDIA, licencia Apache 2.0 de NeMo)."},
]
# Sin detector de silencios (VAD) de whisper: en whisper.cpp b5454 los tiempos salen sin los silencios y no casarían
# con la separación de voces, que trabaja sobre el audio entero.
UMBRAL_VOCES = 0.6      # parecido mínimo entre dos voces para tratarlas como la misma persona (si no se dice cuántas hay)

# Vocabulario que orienta a whisper hacia los términos de una vista o una reunión del despacho
VOCABULARIO = ("Señoría, parte actora, parte demandada, graduado social, letrado, letrada, testigo, perito, interrogatorio, "
               "documental, conclusiones, visto para sentencia, despido, Seguridad Social, convenio, finiquito, nómina.")

DESCARGA = {"fase": None, "progreso": 0.0, "mensaje": "", "error": None}
ESTADO = {"fase": None}           # el trabajo en curso (uno cada vez: ocupa mucho el procesador)
_CERROJO = threading.Lock()
_PROCESO = {"p": None}
_CANCELAR = threading.Event()


class Cancelado(Exception):
    pass


# ------------------------------------------------------------------ modelos

def _ruta_modelo(m):
    return os.path.join(CARPETA, m["archivo"])


def _modelo(ident):
    return next(m for m in MODELOS if m["id"] == ident)


def estado_modelos():
    ms = [dict(m, descargado=os.path.isfile(_ruta_modelo(m))) for m in MODELOS]
    falta_voz = not any(os.path.isfile(os.path.join(voz.CARPETA, v["archivo"])) for v in voz.MODELOS)
    return {"modelos": ms, "listo": all(m["descargado"] for m in ms),
            "whisper": bool(voz.binario()), "modelos_voz": [dict(v, descargado=os.path.isfile(os.path.join(voz.CARPETA, v["archivo"])))
                                                            for v in voz.MODELOS],
            "falta_modelo_voz": falta_voz, "descarga": DESCARGA, "diarizacion": _hay_sherpa(), "lector_audio": _hay_av()}


def _hay_sherpa():
    try:
        import sherpa_onnx  # noqa
        return True
    except Exception:
        return False


def _hay_av():
    try:
        import av  # noqa
        return True
    except Exception:
        return False


def descargar_modelos():
    """Descarga en segundo plano los modelos que falten para separar voces."""
    if DESCARGA.get("fase") == "trabajando":
        return
    faltan = [m for m in MODELOS if not os.path.isfile(_ruta_modelo(m))]
    if not faltan:
        DESCARGA.update(fase="listo", progreso=1.0, mensaje="Modelos listos.", error=None)
        return
    os.makedirs(CARPETA, exist_ok=True)
    DESCARGA.update(fase="trabajando", progreso=0.0, error=None, mensaje="Empezando la descarga…")

    def hilo():
        total = sum(m["mb"] for m in faltan) or 1
        hecho_mb = 0.0
        try:
            for m in faltan:
                destino = _ruta_modelo(m)
                parcial = destino + ".parcial"
                with requests.get(m["url"], stream=True, timeout=(15, 600)) as r:
                    r.raise_for_status()
                    tam = int(r.headers.get("Content-Length") or m["mb"] * 1e6)
                    leido = 0
                    with open(parcial, "wb") as f:
                        for trozo in r.iter_content(1 << 20):
                            f.write(trozo)
                            leido += len(trozo)
                            DESCARGA.update(progreso=min(0.99, (hecho_mb + m["mb"] * leido / tam) / total),
                                            mensaje="Descargando los modelos para separar voces (%d de %d MB)"
                                            % (hecho_mb + m["mb"] * leido / tam, total))
                if m.get("dentro"):     # viene en un .tar.bz2: se extrae solo el modelo
                    with tarfile.open(parcial, "r:bz2") as t:
                        miembro = t.getmember(m["dentro"])
                        with t.extractfile(miembro) as f, open(destino + ".tmp", "wb") as g:
                            shutil.copyfileobj(f, g)
                    os.remove(parcial)
                    os.replace(destino + ".tmp", destino)
                else:
                    os.replace(parcial, destino)
                hecho_mb += m["mb"]
            DESCARGA.update(fase="listo", progreso=1.0, mensaje="Modelos listos.")
        except Exception as e:  # noqa
            for m in faltan:
                for suf in (".parcial", ".tmp"):
                    try:
                        os.remove(_ruta_modelo(m) + suf)
                    except OSError:
                        pass
            DESCARGA.update(fase="error", error="No se han podido descargar los modelos: %s" % str(e)[:160])
    threading.Thread(target=hilo, daemon=True).start()


# ------------------------------------------------------------------ audio

def decodificar(ruta, avance=None):
    """Muestras de 16 bits, mono y a 16 kHz (numpy) del audio o del sonido de un vídeo."""
    import av
    import numpy as np
    trozos = []
    with av.open(ruta) as c:
        if not c.streams.audio:
            raise ValueError("Este archivo no tiene sonido.")
        s = c.streams.audio[0]
        dur = float(c.duration / 1e6) if c.duration else 0.0
        rs = av.AudioResampler(format="s16", layout="mono", rate=FRECUENCIA)
        n = 0
        for fr in c.decode(s):
            if _CANCELAR.is_set():
                raise Cancelado()
            for o in rs.resample(fr):
                a = o.to_ndarray().reshape(-1)
                trozos.append(a)
                n += len(a)
            if avance and dur and len(trozos) % 200 == 0:
                avance(min(1.0, n / FRECUENCIA / dur))
        for o in rs.resample(None):
            trozos.append(o.to_ndarray().reshape(-1))
    if not trozos:
        raise ValueError("No se ha podido leer el sonido de este archivo.")
    return np.concatenate(trozos).astype("int16")


def escribir_wav(muestras, ruta):
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FRECUENCIA)
        w.writeframes(muestras.tobytes())


# ------------------------------------------------------------------ transcripción (whisper.cpp)

def _ruta_segura(ruta):
    """En Windows, una ruta sin tildes para whisper-cli y ONNX Runtime (nombre corto 8.3 si hace falta)."""
    if not rutas.ES_WINDOWS:
        return ruta
    import ocr
    ruta = rutas.sin_prefijo_largo(ruta)
    return ruta if ocr._es_ascii(ruta) else ocr._ruta_corta(ruta)


def _hilos():
    return str(max(2, (os.cpu_count() or 4) - 1))


def transcribir_wav(wav, modelo, avance=None):
    """Segmentos y palabras con tiempos (segundos) que devuelve whisper-cli (salida JSON completa)."""
    exe = voz.binario()
    m = voz._modelo(modelo) or voz.MODELOS[0]
    if not exe:
        raise RuntimeError("Falta el programa de transcripción (whisper-cli).")
    if not os.path.isfile(voz._ruta(m)):
        raise RuntimeError("Falta el modelo de voz «%s»: descárgalo en «Ajustes › Modelos y dictado»." % m["nombre"])
    base = wav[:-4]
    args = [exe, "-m", _ruta_segura(voz._ruta(m)), "-l", "es", "-t", _hilos(), "-ojf", "-of", base, "-pp", "-np",
            "--prompt", VOCABULARIO, "-f", wav]
    p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=rutas.SIN_VENTANA)
    _PROCESO["p"] = p
    resto = b""
    ultimas = []
    try:
        while True:
            trozo = p.stderr.read(512)
            if not trozo:
                break
            resto += trozo
            *lineas, resto = re.split(rb"[\r\n]", resto)
            for l in lineas:
                t = l.decode("utf-8", "replace")
                if t.strip():
                    ultimas = (ultimas + [t])[-6:]
                mm = re.search(r"progress\s*=\s*(\d+)%", t)
                if mm and avance:
                    avance(int(mm.group(1)) / 100)
            if _CANCELAR.is_set():
                p.kill()
                raise Cancelado()
        p.wait()
    finally:
        _PROCESO["p"] = None
    if _CANCELAR.is_set():
        raise Cancelado()
    if p.returncode != 0 or not os.path.isfile(base + ".json"):
        raise RuntimeError("La transcripción ha fallado (código %s): %s" % (p.returncode, " ".join(ultimas)[-200:]))
    with open(base + ".json", "rb") as f:
        datos = json.loads(f.read().decode("utf-8", "surrogateescape"))
    return palabras_de_whisper(datos)


_ESPECIAL = re.compile(r"^\[_?[A-Z_0-9]+_?\]$|^\[_TT_\d+\]$")
# Frases que whisper se inventa en silencios o música (vienen de los subtítulos con los que se entrenó)
_ALUCINACION = re.compile(r"amara\.org|subt[ií]tulos (realizados |hechos )?(por|de) |gracias por ver|suscr[ií]bete|"
                          r"no olvides suscribirte|dale (a )?like|www\.|\.com\b", re.I)
_RUIDO = ("[BLANK_AUDIO]", "[ Silencio ]", "[Música]", "(música)", "[MÚSICA]", "[música]", "(Música)", "[Aplausos]")


def palabras_de_whisper(datos):
    """Palabras con su inicio y su fin (segundos) a partir de los tokens de whisper.

    Los tokens pueden partir una letra con tilde en dos trozos de bytes; se recomponen por bytes."""
    palabras = []
    for seg in datos.get("transcription", []):
        if _ALUCINACION.search(seg.get("text", "")):
            continue
        actual, t0, t1 = b"", None, None
        toks = [t for t in seg.get("tokens", []) if not _ESPECIAL.match(t.get("text", "").strip())]
        if not toks:      # sin tokens (versiones antiguas): el segmento entero, repartido por palabras
            texto = seg.get("text", "").strip()
            a, b = seg["offsets"]["from"] / 1000, seg["offsets"]["to"] / 1000
            ws = texto.split()
            for i, w in enumerate(ws):
                palabras.append({"t": w, "a": a + (b - a) * i / max(1, len(ws)), "b": a + (b - a) * (i + 1) / max(1, len(ws))})
            continue
        for tk in toks:
            crudo = tk.get("text", "").encode("utf-8", "surrogateescape")
            a, b = tk["offsets"]["from"] / 1000, tk["offsets"]["to"] / 1000
            if crudo.startswith(b" ") and actual.strip():
                palabras.append({"t": actual.decode("utf-8", "replace").strip(), "a": t0, "b": t1})
                actual, t0 = b"", None
            actual += crudo
            t0 = a if t0 is None else t0
            t1 = b
        if actual.strip():
            palabras.append({"t": actual.decode("utf-8", "replace").strip(), "a": t0, "b": t1})
    return [p for p in palabras if p["t"] and p["t"] not in _RUIDO and p["b"] >= p["a"]]


# ------------------------------------------------------------------ diarización (sherpa-onnx)

def diarizar(muestras, hablantes=0, avance=None):
    """Tramos (inicio, fin, número de hablante) de quién habla en cada momento."""
    import numpy as np
    import sherpa_onnx
    n = int(_hilos())
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=_ruta_segura(_ruta_modelo(_modelo("segmentacion")))),
            num_threads=n),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=_ruta_segura(_ruta_modelo(_modelo("voces"))), num_threads=n),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=int(hablantes) if hablantes and int(hablantes) > 0 else -1,
                                                    threshold=UMBRAL_VOCES),
        min_duration_on=0.3, min_duration_off=0.5)
    if not cfg.validate():
        raise RuntimeError("Faltan los modelos para separar las voces.")
    sd = sherpa_onnx.OfflineSpeakerDiarization(cfg)

    def cb(hechos, total):
        if avance and total:
            avance(hechos / total)
        return 1 if _CANCELAR.is_set() else 0
    x = muestras.astype(np.float32) / 32768.0
    r = sd.process(x, callback=cb).sort_by_start_time()
    if _CANCELAR.is_set():
        raise Cancelado()
    return [(s.start, s.end, s.speaker) for s in r]


# ------------------------------------------------------------------ unir: quién dice cada palabra

def frases(palabras):
    """Frases: palabras hasta un punto, una interrogación o una exclamación (o una pausa larga)."""
    res, actual = [], []
    for i, p in enumerate(palabras):
        if actual and p["a"] - actual[-1]["b"] > 1.2:     # pausa: aunque no haya punto, empieza otra frase
            res.append(actual)
            actual = []
        actual.append(p)
        if re.search(r"[.?!…]['»\")]?$", p["t"]) or i == len(palabras) - 1:
            res.append(actual)
            actual = []
    if actual:
        res.append(actual)
    return res


def asignar(palabras, tramos, pausa=2.5):
    """Intervenciones: frases seguidas de la misma persona. Cada frase es de quien más habla durante ella
    (los cambios de turno casi siempre caen al acabar una frase, y el tiempo de cada palabra es aproximado).
    Sin tramos de voces, todo es de una sola voz («H1»)."""
    import bisect
    inicios = [t[0] for t in tramos]

    def quien(a, b):
        if not tramos:
            return 0
        votos = {}
        i = bisect.bisect_right(inicios, b)
        j = i - 1
        while j >= 0 and tramos[j][1] > a - 30:     # los tramos que pueden tocar la frase
            s_, e_, h = tramos[j]
            o = min(b, e_) - max(a, s_)
            if o > 0:
                votos[h] = votos.get(h, 0) + o
            j -= 1
        if votos:
            return max(votos, key=votos.get)
        medio = (a + b) / 2           # en un hueco: la voz del tramo más cercano
        k = min(range(len(tramos)), key=lambda k: min(abs(tramos[k][0] - medio), abs(tramos[k][1] - medio)))
        return tramos[k][2]

    turnos = []
    for fr in frases(palabras):
        a, b = fr[0]["a"], fr[-1]["b"]
        h = quien(a, b)
        texto = " ".join(p["t"] for p in fr)
        if turnos and turnos[-1]["_h"] == h and a - turnos[-1]["fin"] < pausa:
            turnos[-1]["texto"] += " " + texto
            turnos[-1]["fin"] = b
        else:
            turnos.append({"_h": h, "inicio": a, "fin": b, "texto": texto})
    # numeración por orden de aparición: H1 es quien habla primero
    orden = {}
    for t in turnos:
        orden.setdefault(t["_h"], "H%d" % (len(orden) + 1))
        t["hablante"] = orden[t.pop("_h")]
        t["texto"] = _limpiar(t["texto"])
        t["inicio"], t["fin"] = round(t["inicio"], 2), round(t["fin"], 2)
    return [t for t in turnos if t["texto"]]


def _limpiar(texto):
    texto = re.sub(r"\s+([,.;:?!)»])", r"\1", texto)
    texto = re.sub(r"([¿¡(«])\s+", r"\1", texto)
    return re.sub(r"\s{2,}", " ", texto).strip()


# ------------------------------------------------------------------ resultado: guardar y escribir

def clave(ruta):
    return hashlib.sha1(os.path.abspath(ruta).encode("utf-8")).hexdigest()[:16]


def _carpeta_proyecto(pid):
    return os.path.join(rutas.PROYECTOS, str(pid), "transcripciones")


def _json(pid, k):
    return os.path.join(_carpeta_proyecto(pid), k + ".json")


def guardar(pid, datos):
    os.makedirs(_carpeta_proyecto(pid), exist_ok=True)
    tmp = _json(pid, datos["clave"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(tmp, _json(pid, datos["clave"]))


def leer(pid, k):
    if not re.fullmatch(r"[0-9a-f]{16}", k or ""):
        return None
    try:
        with open(_json(pid, k), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def lista(pid):
    res = []
    try:
        nombres = os.listdir(_carpeta_proyecto(pid))
    except OSError:
        return res
    for n in nombres:
        if n.endswith(".json"):
            d = leer(pid, n[:-5])
            if d:
                res.append(resumen(d))
    return sorted(res, key=lambda d: -d.get("creado", 0))


def resumen(d):
    """Lo que necesita el panel, sin el texto."""
    return {k: d.get(k) for k in ("clave", "audio", "nombre", "duracion", "creado", "word", "srt", "modelo", "segundos",
                                  "nombres", "hablantes", "diarizado")} | {
        "intervenciones": len(d.get("turnos", [])),
        "word_existe": bool(d.get("word")) and os.path.isfile(d["word"]),
        "acta": ({"word": d["acta"].get("word"), "modo": d["acta"].get("modo"), "puntos": len(d["acta"].get("puntos") or []),
                  "desfasado": bool(d["acta"].get("desfasado")),
                  "word_existe": bool(d["acta"].get("word")) and os.path.isfile(d["acta"]["word"])} if d.get("acta") else None)}


def nombre_de(d, h):
    return (d.get("nombres") or {}).get(h) or "Hablante %s" % h[1:]


def hhmmss(s):
    s = int(round(s))
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def _srt_t(s):
    ms = int(round(s * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms % 3600000 // 60000, ms % 60000 // 1000, ms % 1000)


def escribir_srt(d, ruta):
    lineas = []
    n = 0
    for t in d["turnos"]:
        # subtítulos de unas 14 palabras como mucho, repartidos en el tiempo de la intervención
        ws = t["texto"].split()
        trozos = [ws[i:i + 14] for i in range(0, len(ws), 14)] or [[]]
        dur = max(0.5, t["fin"] - t["inicio"])
        for i, tr in enumerate(trozos):
            a = t["inicio"] + dur * i / len(trozos)
            b = t["inicio"] + dur * (i + 1) / len(trozos)
            n += 1
            quien = nombre_de(d, t["hablante"]) if d.get("diarizado") else ""
            lineas += [str(n), "%s --> %s" % (_srt_t(a), _srt_t(b)), ("%s: " % quien if quien and i == 0 else "") + " ".join(tr), ""]
    with open(ruta, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lineas))


def escribir_txt(d):
    """Texto plano: para copiar y pegar, o para seudonimizar."""
    out = []
    for t in d["turnos"]:
        quien = nombre_de(d, t["hablante"]) if d.get("diarizado") else ""
        out.append("[%s] %s%s" % (hhmmss(t["inicio"]), quien + ": " if quien else "", t["texto"]))
    return "\n\n".join(out)


def escribir_docx(d, ruta):
    """Un Word limpio: título, datos de la grabación, quién interviene y la transcripción por intervenciones."""
    import zipfile
    from xml.sax.saxutils import escape as e

    def run(t, negrita=False, color=None, tam=None, cursiva=False):
        pr = ("<w:b/>" if negrita else "") + ("<w:i/>" if cursiva else "") + \
             ('<w:color w:val="%s"/>' % color if color else "") + ('<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (tam, tam) if tam else "")
        return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (("<w:rPr>%s</w:rPr>" % pr) if pr else "", e(t))

    def par(contenido, estilo=None, antes=0, despues=120, sangria=0):
        pp = ('<w:pStyle w:val="%s"/>' % estilo if estilo else "") + '<w:spacing w:before="%d" w:after="%d"/>' % (antes, despues)
        if sangria:
            pp += '<w:ind w:left="%d"/>' % sangria
        return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (pp, contenido)

    colores = ["94701E", "2F5D8C", "7A3E8E", "2E7D5B", "A8341E", "5B6770", "8C6D1F", "1F6F8C"]
    hablantes = sorted({t["hablante"] for t in d["turnos"]}, key=lambda h: int(h[1:]))
    color = {h: colores[i % len(colores)] for i, h in enumerate(hablantes)}
    cuerpo = [par(run("Transcripción"), "Title"),
              par(run(d["nombre"], negrita=True)),
              par(run("Duración %s · %s · transcrita el %s con %s %s en este ordenador (modelo %s)" % (
                  hhmmss(d.get("duracion") or 0),
                  ("%d %s" % (len(hablantes), "voz" if len(hablantes) == 1 else "voces distintas")) if d.get("diarizado") else "sin separar voces",
                  time.strftime("%d/%m/%Y", time.localtime(d.get("creado") or time.time())), rutas.NOMBRE, d.get("version", ""),
                  d.get("modelo", "")), color="57534E", tam=17), despues=160),
              par(run("Transcripción automática: puede contener errores, sobre todo en nombres propios, cifras y palabras "
                      "que se pisan. Compruebe con la grabación cualquier frase que vaya a citar.", color="57534E", tam=16,
                      cursiva=True), despues=240)]
    if d.get("diarizado"):
        cuerpo.append(par(run("Intervienen"), "Heading1"))
        for h in hablantes:
            n = sum(1 for t in d["turnos"] if t["hablante"] == h)
            seg = sum(t["fin"] - t["inicio"] for t in d["turnos"] if t["hablante"] == h)
            cuerpo.append(par(run(nombre_de(d, h), negrita=True, color=color[h]) +
                              run("  ·  %d %s, %s" % (n, "intervención" if n == 1 else "intervenciones", hhmmss(seg)), color="78716C", tam=17),
                              despues=40))
    cuerpo.append(par(run("Transcripción"), "Heading1"))
    for t in d["turnos"]:
        cab = run(hhmmss(t["inicio"]), color="A8A29E", tam=16)
        if d.get("diarizado"):
            cab += run("   " + nombre_de(d, t["hablante"]), negrita=True, color=color[t["hablante"]], tam=19)
        cuerpo.append(par(cab, despues=20, antes=100))
        cuerpo.append(par(run(t["texto"]), despues=60))

    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    documento = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s'
                 '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1247" w:bottom="1134" w:left="1247" '
                 'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>') % (W, "".join(cuerpo))
    estilos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles %s>'
               '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/>'
               '<w:szCs w:val="22"/><w:color w:val="1C1917"/><w:lang w:val="es-ES"/></w:rPr></w:rPrDefault>'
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
    tmp = ruta + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", documento)
        z.writestr("word/styles.xml", estilos)
        z.writestr("word/_rels/document.xml.rels", rels_doc)
    os.replace(tmp, ruta)


def carpeta_salida(audio):
    """Las transcripciones se guardan junto a la grabación, en «Transcripciones»."""
    return os.path.join(os.path.dirname(os.path.abspath(audio)), "Transcripciones")


def escribir_archivos(d):
    """(Re)escribe el Word y los subtítulos con los nombres actuales de los hablantes."""
    carpeta = carpeta_salida(d["audio"])
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.splitext(os.path.basename(d["audio"]))[0]
    d["word"] = d.get("word") or os.path.join(carpeta, "%s (transcripción).docx" % base)
    d["srt"] = d.get("srt") or os.path.join(carpeta, "%s (subtítulos).srt" % base)
    escribir_docx(d, d["word"])
    escribir_srt(d, d["srt"])
    return d


# ------------------------------------------------------------------ el trabajo completo

def ocupado():
    return ESTADO.get("fase") == "trabajando"


def cancelar():
    if not ocupado():
        return False
    _CANCELAR.set()
    p = _PROCESO.get("p")
    if p:
        try:
            p.kill()
        except OSError:
            pass
    return True


def iniciar(pid, audio, nombre, modelo="small", hablantes=0, version=""):
    """Lanza la transcripción en segundo plano. Solo una cada vez."""
    with _CERROJO:
        if ocupado():
            raise RuntimeError("Ya hay una transcripción en marcha. Espera a que termine o cancélala.")
        _CANCELAR.clear()
        ESTADO.clear()
        ESTADO.update(fase="trabajando", proyecto=pid, audio=audio, nombre=nombre, clave=clave(audio), progreso=0.0,
                      paso="Leyendo el audio…", empezado=time.time(), error=None, modelo=modelo)
    threading.Thread(target=_trabajo, args=(pid, audio, nombre, modelo, hablantes, version), daemon=True).start()
    return dict(ESTADO)


def _trabajo(pid, audio, nombre, modelo, hablantes, version):
    # Reparto del progreso: leer 5 %, transcribir 70 %, separar voces 22 %, escribir 3 %
    def fase(base, peso, texto):
        def f(x):
            ESTADO.update(progreso=round(base + peso * max(0.0, min(1.0, x)), 3), paso=texto)
        f(0)
        return f
    tmpdir = tempfile.mkdtemp(prefix="transcripcion-", dir=_trabajo_dir())
    t0 = time.time()
    try:
        muestras = decodificar(audio, fase(0.0, 0.05, "Leyendo el audio…"))
        duracion = len(muestras) / FRECUENCIA
        ESTADO.update(duracion=duracion)
        wav = os.path.join(tmpdir, "audio.wav")
        escribir_wav(muestras, wav)
        diarizar_ = _hay_sherpa() and all(os.path.isfile(_ruta_modelo(_modelo(i))) for i in ("segmentacion", "voces"))
        peso_t = 0.70 if diarizar_ else 0.92
        palabras = transcribir_wav(wav, modelo, fase(0.05, peso_t, "Transcribiendo (%s de audio)…" % hhmmss(duracion)))
        tramos = []
        if diarizar_ and hablantes != 1:
            tramos = diarizar(muestras, hablantes, fase(0.05 + peso_t, 0.22, "Separando las voces…"))
        del muestras
        ESTADO.update(paso="Escribiendo la transcripción…", progreso=0.97)
        turnos = asignar(palabras, tramos)
        if not turnos:
            raise RuntimeError("No se ha entendido ninguna palabra en este audio.")
        previo = leer(pid, clave(audio)) or {}
        d = {"clave": clave(audio), "audio": os.path.abspath(audio), "nombre": nombre, "duracion": round(duracion, 1),
             "creado": time.time(), "modelo": modelo, "version": version, "segundos": round(time.time() - t0),
             "diarizado": bool(tramos), "turnos": turnos,
             "hablantes": sorted({t["hablante"] for t in turnos}, key=lambda h: int(h[1:])),
             "nombres": {}, "word": previo.get("word"), "srt": previo.get("srt")}
        escribir_archivos(d)
        guardar(pid, d)
        ESTADO.update(fase="listo", progreso=1.0, paso="Transcripción lista.", resultado=resumen(d))
    except Cancelado:
        ESTADO.update(fase="cancelado", paso="Transcripción cancelada.", error=None)
    except Exception as e:  # noqa
        ESTADO.update(fase="error", error=str(e)[:400] or e.__class__.__name__, paso="No se ha podido transcribir.")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _trabajo_dir():
    """Carpeta temporal del WAV y de la salida de whisper: en Windows, con ruta sin tildes."""
    if rutas.ES_WINDOWS:
        import ocr
        c = ocr.carpeta_ascii()
    else:
        c = rutas.TRABAJO
    os.makedirs(c, exist_ok=True)
    return c


# ------------------------------------------------------------------ cambios del usuario

def poner_nombres(pid, k, nombres):
    d = leer(pid, k)
    if not d:
        raise KeyError(k)
    limpio = {}
    for h, n in (nombres or {}).items():
        n = re.sub(r"\s+", " ", str(n or "")).strip()[:60]
        if h in d["hablantes"] and n:
            limpio[h] = n
    d["nombres"] = limpio
    escribir_archivos(d)
    if d.get("acta"):            # el resumen dice quién es quién: se rehace su Word con los nombres nuevos
        try:
            import acta
            acta.escribir_word(d, d["acta"])
        except Exception:  # noqa
            pass
    guardar(pid, d)
    return d


def corregir(pid, k, turnos):
    """Guarda la transcripción revisada a mano: quién dice cada intervención, su texto y las divisiones.

    turnos: la lista completa [{hablante, texto, inicio, fin}] tal como queda en la revisión."""
    d = leer(pid, k)
    if not d:
        raise KeyError(k)
    dur = float(d.get("duracion") or 0) or 10 ** 9
    nuevos = []
    for t in turnos or []:
        if not isinstance(t, dict):
            continue
        h = str(t.get("hablante") or "")
        texto = re.sub(r"\s+", " ", str(t.get("texto") or "")).strip()
        try:
            a, b = float(t.get("inicio")), float(t.get("fin"))
        except (TypeError, ValueError):
            continue
        if not re.fullmatch(r"H\d{1,2}", h) or not texto or not (0 <= a <= b <= dur + 1):
            continue
        nuevos.append({"hablante": h, "inicio": round(a, 2), "fin": round(b, 2), "texto": texto[:20000]})
    if not nuevos:
        raise ValueError("La transcripción revisada está vacía.")
    nuevos.sort(key=lambda t: t["inicio"])
    # intervenciones seguidas de la misma persona tras los cambios: se unen
    unidos = []
    for t in nuevos:
        if unidos and unidos[-1]["hablante"] == t["hablante"] and t["inicio"] - unidos[-1]["fin"] < 2.5:
            unidos[-1]["texto"] += " " + t["texto"]
            unidos[-1]["fin"] = max(unidos[-1]["fin"], t["fin"])
        else:
            unidos.append(t)
    d["turnos"] = unidos
    d["hablantes"] = sorted({t["hablante"] for t in unidos}, key=lambda h: int(h[1:]))
    d["nombres"] = {h: n for h, n in (d.get("nombres") or {}).items() if h in d["hablantes"]}
    d["diarizado"] = d.get("diarizado") or len(d["hablantes"]) > 1
    if d.get("acta"):
        d["acta"]["desfasado"] = True      # las intervenciones han cambiado: el resumen ya no casa del todo
    escribir_archivos(d)
    guardar(pid, d)
    return d


def muestras_por_hablante(d, maximo=6, caracteres=900):
    """Frases de cada hablante para reconocerle (o para que el modelo proponga quién es)."""
    res = {}
    for h in d["hablantes"]:
        frases, n = [], 0
        for t in d["turnos"]:
            if t["hablante"] == h and n < caracteres:
                frases.append(t["texto"][:300])
                n += len(frases[-1])
            if len(frases) >= maximo:
                break
        res[h] = frases
    return res


ESQUEMA_PAPELES = {"type": "object", "properties": {"hablantes": {"type": "array", "items": {
    "type": "object", "properties": {"id": {"type": "string"}, "papel": {"type": "string"}, "motivo": {"type": "string"}},
    "required": ["id", "papel"]}}}, "required": ["hablantes"]}


def sugerir_papeles(d, prov, modelo):
    """Propuesta (que el usuario revisa) de quién es cada voz: magistrada, letrado de la actora, testigo…"""
    muestras = muestras_por_hablante(d)
    inicio = escribir_txt({"turnos": d["turnos"][:40], "diarizado": True, "nombres": {}})[:6000]
    bloques = "\n\n".join("%s:\n%s" % (h, "\n".join("- " + f for f in fr)) for h, fr in muestras.items())
    mensajes = [
        {"role": "system", "content": (
            "Eres un asistente de un despacho laboralista español. Te doy fragmentos de la transcripción automática de una "
            "grabación (un juicio, una conciliación o una reunión) con las voces separadas (H1, H2…). Propón qué papel tiene "
            "cada voz según lo que dice: «Magistrada» o «Magistrado», «Letrado de la parte actora», «Graduado social de la "
            "empresa», «Testigo», «Perito», «Letrada de la Administración de Justicia», «Cliente»… Usa el nombre propio solo "
            "si la propia grabación lo dice claramente (por ejemplo, «Testigo (Sergio Saavedra)»). Si no se puede saber, "
            "deja el papel vacío. Responde solo con el JSON pedido.")},
        {"role": "user", "content": "Inicio de la grabación:\n%s\n\nFrases de cada voz:\n%s" % (inicio, bloques)}]
    r = prov.estructurado(modelo, mensajes, ESQUEMA_PAPELES, opciones={"num_predict": 500})
    res = {}
    for x in (r or {}).get("hablantes", []) if isinstance(r, dict) else []:
        h = str(x.get("id", "")).strip().upper()
        papel = re.sub(r"\s+", " ", str(x.get("papel") or "")).strip()[:60]
        if h in d["hablantes"] and papel:
            res[h] = {"papel": papel, "motivo": str(x.get("motivo") or "")[:200]}
    return res
