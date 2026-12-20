// Herramientas del expediente: resumen de una grabación, ordenar y cronología, comparar dos versiones,
// rellenar plantillas y buscar en todos los expedientes. También lo que las da a conocer: el botón
// «Herramientas», las sugerencias en el momento justo, la ventana de novedades y el expediente de ejemplo.
// Usa las utilidades de app.js ($, esc, api, E, abrirMenu, alerta, confirmar, avisoFlotante…).

const HERR = { tarea: null, sondeo: null, sugerencias: [], sugProyecto: null };
const VER_EN = () => (EN_MAC ? "Ver en el Finder" : "Ver en su carpeta");

const HERRAMIENTAS = [
  { id: "transcribir", titulo: "Transcribir una grabación", texto: "Pasa a texto un juicio, una reunión o una nota de voz, con el minuto de cada intervención y quién habla." },
  { id: "resumen", titulo: "Resumen de una grabación", texto: "De una grabación ya transcrita: lo que pide y dice cada uno, la prueba y lo que acuerda el tribunal, con el minuto y frases para citar." },
  { id: "ordenar", titulo: "Ordenar los documentos y cronología", texto: "Reconoce qué es cada documento que manda el cliente, le pone fecha y un nombre claro, hace un índice numerado y la cronología del asunto." },
  { id: "comparar", titulo: "Comparar dos versiones", texto: "Qué ha cambiado entre dos documentos (el borrador y la carta definitiva, el contrato y el anexo), en colores y explicado." },
  { id: "rellenar", titulo: "Rellenar una plantilla", texto: "Pone en tus plantillas Word los datos del expediente (nombre, DNI, fechas, salario…), diciendo de qué documento sale cada uno." },
  { id: "caso_sintetico", titulo: "Caso sintético", texto: "Un informe con los hechos del caso y sin nada que identifique a las personas, para trabajarlo con cualquier IA." },
  { id: "buscar", titulo: "Buscar en todos los expedientes", texto: "Encuentra en qué expediente y documento aparece una palabra o una frase. También en las transcripciones." },
];

// ------------------------------------------------------------------ abrir una herramienta

async function abrirHerramienta(id, archivos = []) {
  if (!E.proyecto && id !== "buscar") return alerta("Abre antes un expediente.");
  const audios = () => (E.proyecto.archivos || []).filter((a) => a.audio);
  if (id === "transcribir") {
    const as = archivos.length ? audios().filter((a) => archivos.includes(a.id)) : audios();
    if (!as.length) return alerta("Este expediente no tiene grabaciones. Añade el audio o el vídeo con «+ Añadir» y aparecerá en «Grabaciones».", "No hay grabaciones");
    if (as.length === 1) return abrirTranscribir(as[0].id);
    return elegirDeLista("¿Qué grabación?", as.map((a) => ({ texto: a.rel.split(/[\\/]/).pop(), accion: () => abrirTranscribir(a.id) })));
  }
  if (id === "resumen") {
    let ts = TRANS.lista || [];
    if (!ts.length) { await refrescarTranscripciones(); ts = TRANS.lista || []; }
    if (archivos.length) {
      const rutas = audios().filter((a) => archivos.includes(a.id)).map((a) => a.ruta);
      if (rutas.length) ts = ts.filter((t) => rutas.includes(t.audio));
    }
    if (!ts.length) {
      if (audios().length) return alerta("Primero hay que transcribir la grabación: pulsa «Transcribir» junto a ella, en «Grabaciones». Después podrás hacer el resumen.", "Aún no está transcrita");
      return alerta("Este expediente no tiene grabaciones transcritas.", "No hay transcripciones");
    }
    if (ts.length === 1) return abrirResumen(ts[0].clave);
    return elegirDeLista("¿De qué grabación?", ts.map((t) => ({ texto: t.nombre, accion: () => abrirResumen(t.clave) })));
  }
  if (id === "ordenar" || id === "cronologia") return abrirOrdenar();
  if (id === "comparar") return abrirComparar(archivos[0], archivos[1]);
  if (id === "rellenar") return abrirRellenar();
  if (id === "caso_sintetico") return abrirSintetico();
  if (id === "buscar") return abrirBuscar("");
}

function elegirDeLista(titulo, opciones) {
  const d = $("#dlg-herramientas");
  $("#herr-titulo").textContent = titulo;
  $("#herr-cuerpo").innerHTML = `<div class="herr-lista">${opciones.map((o, i) => `<button type="button" class="herr-tarjeta" data-i="${i}"><b>${esc(o.texto)}</b></button>`).join("")}</div>`;
  $("#herr-cuerpo").onclick = (ev) => { const b = ev.target.closest("[data-i]"); if (b) { d.close(); opciones[+b.dataset.i].accion(); } };
  if (!d.open) d.showModal();
}

function abrirHerramientas() {
  const d = $("#dlg-herramientas");
  $("#herr-titulo").textContent = "Herramientas del expediente";
  const p = E.proyecto;
  const hay = { transcribir: (p.archivos || []).some((a) => a.audio), resumen: (TRANS.lista || []).length > 0,
    documentos: (p.archivos || []).some((a) => a.admitido) };
  $("#herr-cuerpo").innerHTML = `<p class="nota">Todas trabajan en este ordenador, con los documentos de «${esc(p.nombre)}». Los originales no se tocan.</p>
    <div class="herr-lista">${HERRAMIENTAS.map((h) => {
      const falta = (h.id === "transcribir" && !hay.transcribir) ? "Añade antes una grabación"
        : (h.id === "resumen" && !hay.resumen) ? (hay.transcribir ? "Transcribe antes la grabación" : "Necesita una grabación transcrita")
        : (["ordenar", "comparar", "rellenar", "caso_sintetico"].includes(h.id) && !hay.documentos) ? "Añade antes documentos" : "";
      return `<button type="button" class="herr-tarjeta${falta ? " apagada" : ""}" data-herr="${h.id}"><b>${esc(h.titulo)}</b><span>${esc(h.texto)}</span>${falta ? `<em>${esc(falta)}</em>` : ""}</button>`;
    }).join("")}</div>`;
  $("#herr-cuerpo").onclick = (ev) => { const b = ev.target.closest("[data-herr]"); if (b) { d.close(); abrirHerramienta(b.dataset.herr); } };
  if (!d.open) d.showModal();
}

// ------------------------------------------------------------------ tareas en segundo plano

async function seguirTarea(t, pintar) {
  HERR.tarea = t;
  clearTimeout(HERR.sondeo);
  pintar(t);
  if (t.fase !== "trabajando") return;
  const paso = async () => {
    try { t = await api("GET", `/api/tareas/${t.id}`); } catch (e) { return; }
    HERR.tarea = t;
    pintar(t);
    if (t.fase === "trabajando") HERR.sondeo = setTimeout(paso, 1200);
    else {
      refrescarCola();
      refrescarSugerencias();
      if (t.fase === "hecho" && !document.querySelector("dialog[open]")) avisoAccion(`${t.nombre}: listo.`, "Ver", () => reabrirTarea(t));
    }
  };
  HERR.sondeo = setTimeout(paso, 1000);
}

function reabrirTarea(t) {
  if (t.tipo === "resumen") return abrirResumen(t.datos.clave);
  if (t.tipo === "ordenar") return abrirOrdenar();
  if (t.tipo === "comparar") return abrirComparar(t.datos.a, t.datos.b, t);
  if (t.tipo === "rellenar") return abrirRellenar(t);
}

function htmlProgreso(t, texto) {
  return `<div class="trabajo en-curso"><div class="trabajo-cab"><b><i class="punto-vivo"></i> ${esc(texto)} · ${Math.round((t.progreso || 0) * 100)} %</b>
    <button type="button" class="boton-texto peligro" data-tarea-cancelar="${t.id}">Cancelar</button></div>
    <div class="progreso"><i style="width:${Math.round((t.progreso || 0) * 100)}%"></i></div><div class="trabajo-msg">${esc(t.mensaje || "")}</div></div>
    <p class="nota">Lo hace el modelo de IA de este ordenador y puede tardar unos minutos. Puedes cerrar esta ventana y seguir trabajando: te aviso al terminar.</p>`;
}

function htmlError(t) {
  if (!t || !["error", "cancelado"].includes(t.fase)) return "";
  return t.fase === "error" ? `<p class="aviso-error">${esc(t.mensaje || "")} ${esc(t.error || "")}</p>` : `<p class="nota">Se canceló el último intento.</p>`;
}

async function cancelarTarea(id) {
  await api("POST", `/api/tareas/${id}/cancelar`);
  avisoFlotante("Cancelando…");
}

async function tareaEnCurso(tipo) {
  // si la última tarea de este tipo en el expediente sigue en marcha, se continúa siguiéndola
  try {
    const t = await api("GET", `/api/proyectos/${E.proyecto.id}/tareas/${tipo}`);
    return t;
  } catch (e) { return null; }
}

// ------------------------------------------------------------------ resumen de una grabación

const RES = { clave: null, datos: null };

async function abrirResumen(clave) {
  RES.clave = clave;
  const d = $("#dlg-resumen");
  $("#resumen-cuerpo").innerHTML = `<p class="nota">Cargando…</p>`;
  if (!d.open) d.showModal();
  d.onclose = () => clearTimeout(HERR.sondeo);
  const t = await tareaEnCurso("resumen");
  if (t && t.fase === "trabajando" && t.datos.clave === clave) return seguirTarea(t, pintarResumen);
  await cargarResumen(t && t.datos && t.datos.clave === clave ? t : null);
}

async function cargarResumen(t) {
  const r = await api("GET", `/api/proyectos/${E.proyecto.id}/transcripciones/${RES.clave}/resumen`);
  RES.datos = r;
  pintarResumen(t && t.fase !== "hecho" ? t : null);
}

function pintarResumen(t) {
  const el = $("#resumen-cuerpo");
  const tr = (TRANS.lista || []).find((x) => x.clave === RES.clave) || {};
  $("#resumen-titulo").textContent = `Resumen de «${tr.nombre || "la grabación"}»`;
  if (t && t.fase === "trabajando") { el.innerHTML = htmlProgreso(t, "Haciendo el resumen"); return; }
  if (t && t.fase === "hecho") { cargarResumen(null); return; }
  const a = RES.datos && RES.datos.acta;
  if (!a) {
    const sinNombres = tr.diarizado && !Object.keys(tr.nombres || {}).length;
    const modoDef = tr.diarizado && (tr.hablantes || []).length > 2 ? "juicio" : "reunion";
    const modos = (RES.datos && RES.datos.modos) || { juicio: "Vista o juicio", reunion: "Reunión, llamada o nota de voz" };
    el.innerHTML = `${htmlError(t)}
      <p>Seudónimo lee la transcripción y prepara un acta de trabajo: qué ha pasado, qué sostiene cada uno y los momentos importantes, cada uno con su minuto y, si la hay, la frase exacta para citarla. Todo en este ordenador.</p>
      <fieldset class="campo"><legend>¿Qué es la grabación?</legend>
        ${Object.entries(modos).map(([k, v]) => `<label class="opcion"><input type="radio" name="res-modo" value="${k}"${k === modoDef ? " checked" : ""}> <span><b>${esc(v)}</b><br><span class="nota">${k === "juicio" ? "Lo que pide y alega cada parte, la prueba, lo que declara cada uno, las incidencias, las conclusiones y lo que acuerda el tribunal." : "Lo que se cuenta, lo que se pide, lo que se acuerda y lo que queda pendiente."}</span></span></label>`).join("")}
      </fieldset>
      ${sinNombres ? `<p class="aviso-suave">Las voces aún se llaman «Hablante 1», «Hablante 2»… Si antes les pones nombre en «Revisar», el resumen dirá quién es quién. <button type="button" class="boton-texto" id="res-revisar">Revisar primero</button></p>` : ""}
      <p class="nota">Un juicio de dos horas puede tardar entre 15 y 30 minutos en un Mac con chip Apple, y bastante más en un ordenador sin tarjeta gráfica.</p>
      <div class="sint-botones"><button type="button" class="boton boton-principal" id="res-hacer">Hacer el resumen</button></div>`;
    if ($("#res-revisar")) $("#res-revisar").onclick = () => { $("#dlg-resumen").close(); abrirTranscripcion(RES.clave); };
    $("#res-hacer").onclick = async () => {
      try {
        const modo = ($("input[name=res-modo]:checked") || {}).value;
        const t2 = await api("POST", `/api/proyectos/${E.proyecto.id}/transcripciones/${RES.clave}/resumen`, { modo });
        refrescarCola();
        seguirTarea(t2, pintarResumen);
      } catch (e) { alerta(e.message); }
    };
    return;
  }
  const nombres = a.nombres || {};
  const titulos = ((RES.datos.titulos || {})[a.modo]) || {};
  const quien = (p) => nombres[p.hablante] || "";
  const secciones = Object.entries(titulos).map(([tipo, tit]) => {
    const ps = a.puntos.filter((p) => p.tipo === tipo);
    if (!ps.length) return "";
    return `<h3>${esc(tit)}</h3><div class="acta-puntos">${ps.map((p) => `<div class="acta-punto">
      <span class="acta-min">${esc(hhmmss(p.inicio))}</span><span class="acta-quien">${esc(quien(p))}</span>
      <div class="acta-texto">${esc(p.resumen)}${p.cita ? `<blockquote>«${esc(p.cita)}» <button type="button" class="boton-texto" data-copiar-cita="${esc(p.cita)}" title="Copiar la frase">Copiar</button></blockquote>` : ""}
      ${(p.comprobar || []).length ? `<span class="comprobar">Comprobar: ${esc(p.comprobar.join(", "))}</span>` : ""}</div></div>`).join("")}</div>`;
  }).join("");
  el.innerHTML = `<div class="sint-listo"><b>Resumen listo</b> · ${a.puntos.length} punto${a.puntos.length === 1 ? "" : "s"}.${a.desfasado ? ` <span class="sint-dudosos">La transcripción ha cambiado después: conviene rehacerlo.</span>` : ""}</div>
    <div class="sint-botones">
      ${a.word_existe ? `<button type="button" class="boton boton-principal" data-abrir="${esc(a.word)}">Abrir el Word</button><button type="button" class="boton-texto" data-mostrar="${esc(a.word)}">${VER_EN()}</button>` : ""}
      <button type="button" class="boton" id="res-copiar">Copiar el resumen</button>
      <button type="button" class="boton-texto" id="res-rehacer">Rehacerlo</button></div>
    <p class="nota">Lo redacta el modelo de IA a partir de la transcripción automática: compruébalo en la grabación (el minuto va en cada punto) antes de usarlo o citarlo. Las frases entre comillas están tal cual en la transcripción.</p>
    ${a.resumen ? `<h3>Qué ha pasado</h3>${a.resumen.split(/\n+/).filter(Boolean).map((x) => `<p>${esc(x)}</p>`).join("")}` : ""}
    ${(a.comprobar_resumen || []).length ? `<p class="comprobar">Cifras del resumen que no aparecen tal cual en la grabación: ${esc(a.comprobar_resumen.join(", "))}</p>` : ""}
    ${(a.posiciones || []).length ? `<h3>Quién interviene y qué sostiene</h3><ul class="acta-posiciones">${a.posiciones.map((x) => `<li><b>${esc(x.quien)}:</b> ${esc(x.posicion)}</li>`).join("")}</ul>` : ""}
    ${secciones}`;
  $("#res-copiar").onclick = async () => {
    const lineas = [a.resumen || "", ...(a.posiciones || []).map((x) => `${x.quien}: ${x.posicion}`), "",
      ...a.puntos.map((p) => `[${hhmmss(p.inicio)}] ${quien(p) ? quien(p) + " · " : ""}${p.resumen}${p.cita ? ` «${p.cita}»` : ""}`)];
    await copiarAlPortapapeles(lineas.join("\n").trim());
    avisoFlotante("Resumen copiado. Lleva los datos reales: para otra IA, seudonimiza antes el Word.");
  };
  $("#res-rehacer").onclick = () => { RES.datos.acta = null; pintarResumen(null); };
}

// ------------------------------------------------------------------ ordenar y cronología

const ORD = { propuesta: null, resultado: null, tipos: {} };

async function abrirOrdenar() {
  const d = $("#dlg-ordenar");
  $("#ordenar-cuerpo").innerHTML = `<p class="nota">Cargando…</p>`;
  if (!d.open) d.showModal();
  d.onclose = () => clearTimeout(HERR.sondeo);
  ORD.resultado = null;
  const t = await tareaEnCurso("ordenar");
  const r = await api("GET", `/api/proyectos/${E.proyecto.id}/ordenar`);
  ORD.propuesta = r.propuesta; ORD.tipos = r.tipos;
  if (t && t.fase === "trabajando") return seguirTarea(t, pintarOrdenar);
  pintarOrdenar(t && t.fase !== "hecho" ? t : null);
}

function pintarOrdenar(t) {
  const el = $("#ordenar-cuerpo");
  if (t && t.fase === "trabajando") { el.innerHTML = htmlProgreso(t, "Ordenando los documentos"); return; }
  if (t && t.fase === "hecho") { ORD.propuesta = t.resultado; ORD.resultado = null; }
  if (ORD.resultado) return pintarOrdenado();
  const p = ORD.propuesta;
  const docs = (E.proyecto.archivos || []).filter((a) => a.admitido);
  if (!p || (t && t.fase !== "hecho")) {
    el.innerHTML = `${htmlError(t)}
      <p>Seudónimo lee cada documento, reconoce qué es (contrato, nómina, carta de despido, parte de baja, vida laboral…), busca su fecha y te propone un nombre claro. Después, con tu visto bueno, hace copias ordenadas y numeradas con un índice, y la cronología del asunto con de dónde sale cada hecho. Los originales no se tocan.</p>
      <h3>Documentos que entran${docs.length > 1 ? ` · <button type="button" class="boton-texto" id="ord-todos">todos</button> · <button type="button" class="boton-texto" id="ord-ninguno">ninguno</button>` : ""}</h3>
      <div class="sint-docs">${docs.map((a) => `<label class="opcion"><input type="checkbox" data-ord-doc="${a.id}" checked> <span>${esc(a.rel)}</span></label>`).join("")}</div>
      <label class="opcion"><input type="checkbox" id="ord-cron" checked> <span><b>Hacer también la cronología</b> (tarda más: lee los documentos enteros; las nóminas y los convenios no entran)</span></label>
      <div class="sint-botones"><button type="button" class="boton boton-principal" id="ord-analizar">Analizar los documentos</button></div>
      ${p ? `<p class="nota">Ya hay un análisis anterior. <button type="button" class="boton-texto" id="ord-anterior">Verlo</button></p>` : ""}`;
    const marcar = (v) => $$("[data-ord-doc]", el).forEach((c) => (c.checked = v));
    if ($("#ord-todos")) { $("#ord-todos").onclick = () => marcar(true); $("#ord-ninguno").onclick = () => marcar(false); }
    if ($("#ord-anterior")) $("#ord-anterior").onclick = () => pintarOrdenar({ fase: "hecho", resultado: p });
    $("#ord-analizar").onclick = async () => {
      const ids = $$("[data-ord-doc]:checked", el).map((c) => +c.dataset.ordDoc);
      if (!ids.length) return alerta("Marca al menos un documento.");
      try {
        const t2 = await api("POST", `/api/proyectos/${E.proyecto.id}/ordenar`, { archivos: ids, cronologia: $("#ord-cron").checked });
        refrescarCola();
        seguirTarea(t2, pintarOrdenar);
      } catch (e) { alerta(e.message); }
    };
    return;
  }
  const opcionesTipo = (sel) => Object.entries(ORD.tipos).map(([k, v]) => `<option value="${k}"${k === sel ? " selected" : ""}>${esc(v)}</option>`).join("");
  el.innerHTML = `<p>Revisa lo que propone. Puedes cambiar el tipo, el nombre y el orden (con las flechas). Las fechas en rojo no se han encontrado escritas en el documento: compruébalas.</p>
    <div class="ord-tabla" id="ord-tabla">${p.docs.map((d, i) => `<div class="ord-fila" data-ord-id="${d.id}">
      <span class="ord-n">${i + 1}</span>
      <span class="ord-fecha${d.fecha ? "" : d.fecha_dudosa ? " dudosa" : " sin"}" title="${d.fecha ? "Fecha encontrada en el documento" : d.fecha_dudosa ? "Esta fecha no está escrita en el documento: compruébala" : "Sin fecha"}">${esc(d.fecha || d.fecha_dudosa || "sin fecha")}</span>
      <select class="ord-tipo" aria-label="Tipo de documento">${opcionesTipo(d.tipo)}</select>
      <input class="ord-nombre" value="${esc(d.propuesto)}" aria-label="Nombre de la copia" maxlength="90">
      <span class="ord-orig nota" title="${esc(d.rel)}">${esc(d.rel)}${d.leido ? "" : " · no se ha podido leer"}</span>
      <span class="ord-mover"><button type="button" class="boton-texto" data-ord-subir title="Subir">↑</button><button type="button" class="boton-texto" data-ord-bajar title="Bajar">↓</button></span>
    </div>`).join("")}</div>
    ${p.cronologia ? `<details class="sint-clave"${p.hechos.length ? "" : " open"}><summary>Cronología: ${p.hechos.length} hecho${p.hechos.length === 1 ? "" : "s"} con fecha${p.hechos.some((h) => h.comprobar.length) ? ` (${p.hechos.filter((h) => h.comprobar.length).length} para comprobar)` : ""}</summary>
      ${p.hechos.length ? `<ul class="ord-cron">${p.hechos.map((h) => `<li><b>${esc(h.fecha)}</b> ${esc(h.hecho)} <span class="nota">· ${esc((p.docs.find((d) => d.id === h.doc) || {}).rel || "")}, p. ${h.pagina}</span>${h.comprobar.length ? ` <span class="comprobar">comprobar</span>` : ""}</li>`).join("")}</ul>` : `<p class="nota">No se han encontrado hechos con fecha.</p>`}</details>` : ""}
    <label class="opcion"><input type="checkbox" id="ord-copias" checked> <span>Hacer copias con estos nombres, numeradas, en una carpeta «Ordenados» junto a los documentos</span></label>
    ${p.cronologia ? `<label class="opcion"><input type="checkbox" id="ord-con-cron" checked> <span>Escribir la cronología en Word</span></label>` : ""}
    <div class="sint-botones"><button type="button" class="boton boton-principal" id="ord-aplicar">Ordenar</button><button type="button" class="boton-texto" id="ord-otra">Volver a analizar</button></div>`;
  const tabla = $("#ord-tabla");
  const renumerar = () => $$(".ord-fila", tabla).forEach((f, i) => ($(".ord-n", f).textContent = i + 1));
  tabla.onclick = (ev) => {
    const f = ev.target.closest(".ord-fila");
    if (!f) return;
    if (ev.target.closest("[data-ord-subir]") && f.previousElementSibling) f.parentNode.insertBefore(f, f.previousElementSibling);
    if (ev.target.closest("[data-ord-bajar]") && f.nextElementSibling) f.parentNode.insertBefore(f.nextElementSibling, f);
    renumerar();
  };
  tabla.onchange = (ev) => {
    // al cambiar el tipo, si el nombre era el propuesto, se ajusta
    const s = ev.target.closest(".ord-tipo");
    if (!s) return;
    const f = s.closest(".ord-fila");
    const d = p.docs.find((x) => x.id === +f.dataset.ordId);
    const i = $(".ord-nombre", f);
    if (i.value === d.propuesto) i.value = `${(d.fecha || d.fecha_dudosa) ? d.propuesto.split(" ")[0] + " " : ""}${ORD.tipos[s.value]}`;
  };
  $("#ord-otra").onclick = () => { ORD.propuesta = null; pintarOrdenar(null); };
  $("#ord-aplicar").onclick = async () => {
    const docs2 = $$(".ord-fila", tabla).map((f) => ({ id: +f.dataset.ordId, nombre: $(".ord-nombre", f).value.trim(), tipo: $(".ord-tipo", f).value }));
    try {
      ORD.resultado = await api("POST", `/api/proyectos/${E.proyecto.id}/ordenar/aplicar`,
        { docs: docs2, copias: $("#ord-copias").checked, cronologia: !!($("#ord-con-cron") && $("#ord-con-cron").checked) });
      pintarOrdenado();
      refrescarSugerencias();
    } catch (e) { alerta(e.message); }
  };
}

function pintarOrdenado() {
  const r = ORD.resultado;
  $("#ordenar-cuerpo").innerHTML = `<div class="sint-listo"><b>Ordenado</b> · ${r.documentos} documento${r.documentos === 1 ? "" : "s"}${r.copias.length ? `, con sus copias numeradas` : ""}.</div>
    <p class="nota">Está todo en la carpeta «${esc(r.carpeta.split(/[\\/]/).pop())}», junto a los documentos del expediente. Los originales siguen donde estaban, sin cambios.</p>
    <div class="sint-botones">
      <button type="button" class="boton boton-principal" data-abrir="${esc(r.carpeta)}">Abrir la carpeta</button>
      <button type="button" class="boton" data-abrir="${esc(r.indice)}">Abrir el índice</button>
      ${r.cronologia ? `<button type="button" class="boton" data-abrir="${esc(r.cronologia)}">Abrir la cronología</button>` : ""}
      <button type="button" class="boton-texto" id="ord-volver">Volver a la propuesta</button></div>`;
  $("#ord-volver").onclick = () => { ORD.resultado = null; pintarOrdenar(null); };
}

// ------------------------------------------------------------------ comparar dos versiones

const COMP = { resultado: null, a: null, b: null };

async function abrirComparar(a, b, tareaHecha) {
  const d = $("#dlg-comparar");
  COMP.a = a || null; COMP.b = b || null; COMP.resultado = null;
  if (!d.open) d.showModal();
  d.onclose = () => clearTimeout(HERR.sondeo);
  if (tareaHecha && tareaHecha.fase === "hecho") { COMP.resultado = tareaHecha.resultado; return pintarComparar(null); }
  const t = await tareaEnCurso("comparar");
  if (t && t.fase === "trabajando") return seguirTarea(t, pintarComparar);
  if (t && t.fase === "hecho" && !a && !b) { COMP.resultado = t.resultado; return pintarComparar(null); }
  pintarComparar(t && t.fase !== "hecho" ? t : null);
}

function pintarComparar(t) {
  const el = $("#comparar-cuerpo");
  if (t && t.fase === "trabajando") { el.innerHTML = htmlProgreso(t, "Comparando"); return; }
  if (t && t.fase === "hecho") COMP.resultado = t.resultado;
  const r = COMP.resultado;
  const docs = (E.proyecto.archivos || []).filter((x) => x.admitido);
  if (!r) {
    const opc = (sel) => docs.map((x) => `<option value="${x.id}"${x.id === sel ? " selected" : ""}>${esc(x.rel)}</option>`).join("");
    const a = COMP.a || (docs[0] || {}).id, b = COMP.b || (docs.find((x) => x.id !== a) || {}).id;
    el.innerHTML = `${htmlError(t)}
      <p>Las diferencias las calcula el programa palabra a palabra: lo que se quita y lo que se añade es exacto. El modelo de IA solo explica en una frase los cambios que más pesan.</p>
      <label class="campo">Versión anterior (antes)<select id="comp-a">${opc(a)}</select></label>
      <label class="campo">Versión nueva (después)<select id="comp-b">${opc(b)}</select></label>
      <div class="sint-botones"><button type="button" class="boton boton-principal" id="comp-hacer"${docs.length < 2 ? " disabled" : ""}>Comparar</button></div>
      ${docs.length < 2 ? `<p class="nota">Hacen falta al menos dos documentos en el expediente.</p>` : ""}`;
    $("#comp-hacer").onclick = async () => {
      const a2 = +$("#comp-a").value, b2 = +$("#comp-b").value;
      if (a2 === b2) return alerta("Elige dos documentos distintos.");
      try {
        const t2 = await api("POST", `/api/proyectos/${E.proyecto.id}/comparar`, { a: a2, b: b2 });
        refrescarCola();
        seguirTarea(t2, pintarComparar);
      } catch (e) { alerta(e.message); }
    };
    return;
  }
  const marca = (tipo, x) => tipo === "=" ? esc(x) : `<${tipo === "-" ? "del" : "ins"}>${esc(x)}</${tipo === "-" ? "del" : "ins"}>`;
  const altas = r.cambios.filter((c) => c.importancia === "alta").length;
  el.innerHTML = `<div class="sint-listo"><b>${r.cambios.length ? `${r.cambios.length} cambio${r.cambios.length === 1 ? "" : "s"}` : "Sin diferencias en el texto"}</b>${altas ? ` · ${altas} importante${altas === 1 ? "" : "s"}` : ""} · ${Math.round(r.parecido * 100)} % del texto en común.</div>
    ${r.parecido < 0.3 ? `<p class="sint-dudosos">Estos dos documentos se parecen poco: quizá no sean dos versiones del mismo.</p>` : ""}
    <p class="nota">Antes: ${esc(r.a.nombre)} → Después: ${esc(r.b.nombre)}. En rojo tachado lo que se quita; en verde lo que se añade.</p>
    <div class="sint-botones">
      ${r.word ? `<button type="button" class="boton boton-principal" data-abrir="${esc(r.word)}">Abrir el Word</button><button type="button" class="boton-texto" data-mostrar="${esc(r.word)}">${VER_EN()}</button>` : ""}
      <button type="button" class="boton-texto" id="comp-otra">Comparar otros dos</button></div>
    <div class="comp-cambios">${r.cambios.map((c) => `<div class="comp-cambio${c.importancia === "alta" ? " alta" : ""}">
      <span class="comp-n">${c.n}</span><div>
      ${c.explicacion ? `<p class="comp-expl">${esc(c.explicacion)}${c.importancia ? ` <span class="chip-imp ${esc(c.importancia)}">${esc(c.importancia)}</span>` : ""}</p>` : ""}
      <p class="comp-dif"><span class="nota">…${esc(c.antes)}</span> ${c.quitado ? `<del>${esc(c.quitado)}</del>` : ""} ${c.anadido ? `<ins>${esc(c.anadido)}</ins>` : ""} <span class="nota">${esc(c.despues)}…</span></p></div></div>`).join("")}</div>
    <details class="sint-clave"><summary>Ver el texto completo con los cambios</summary><div class="comp-texto">${r.trozos.map(([tp, x]) => marca(tp, x)).join(" ").replace(/\n/g, "<br>")}</div></details>`;
  $("#comp-otra").onclick = () => { COMP.resultado = null; COMP.a = r.a.id; COMP.b = r.b.id; pintarComparar(null); };
}

// ------------------------------------------------------------------ rellenar una plantilla

const REL = { plantillas: [], elegida: null, campos: null, resultado: null };

async function abrirRellenar(tareaHecha) {
  const d = $("#dlg-rellenar");
  $("#rellenar-cuerpo").innerHTML = `<p class="nota">Cargando…</p>`;
  if (!d.open) d.showModal();
  d.onclose = () => clearTimeout(HERR.sondeo);
  REL.resultado = null; REL.campos = null;
  await cargarPlantillas();
  if (tareaHecha && tareaHecha.fase === "hecho") return pintarRellenar(tareaHecha);
  const t = await tareaEnCurso("rellenar");
  if (t && t.fase === "trabajando") return seguirTarea(t, pintarRellenar);
  pintarRellenar(t && t.fase !== "hecho" ? t : null);
}

async function cargarPlantillas() {
  const r = await api("GET", "/api/plantillas-word");
  REL.plantillas = r.plantillas;
  if (!REL.plantillas.some((p) => p.nombre === REL.elegida)) REL.elegida = (REL.plantillas[0] || {}).nombre || null;
}

function pintarRellenar(t) {
  const el = $("#rellenar-cuerpo");
  if (t && t.fase === "trabajando") { el.innerHTML = htmlProgreso(t, "Buscando los datos"); return; }
  if (t && t.fase === "hecho") { REL.campos = t.resultado.campos; REL.elegida = t.resultado.plantilla; }
  if (REL.resultado) return pintarRellenado();
  if (REL.campos) return pintarCampos();
  const docs = (E.proyecto.archivos || []).filter((a) => a.admitido);
  el.innerHTML = `${htmlError(t)}
    <p>Elige una plantilla. Seudónimo busca cada dato en los documentos del expediente y te enseña de dónde sale antes de crear el Word. Solo rellena huecos: no redacta nada.</p>
    <div class="rel-plantillas">${REL.plantillas.length ? REL.plantillas.map((p) => `<label class="opcion rel-plantilla"><input type="radio" name="rel-pl" value="${esc(p.nombre)}"${p.nombre === REL.elegida ? " checked" : ""}>
      <span><b>${esc(p.titulo)}</b><br><span class="nota">${p.campos.length} hueco${p.campos.length === 1 ? "" : "s"}: ${esc(p.campos.slice(0, 5).join(", "))}${p.campos.length > 5 ? "…" : ""}</span></span>
      <span class="rel-acciones"><button type="button" class="boton-texto" data-rel-abrir="${esc(p.nombre)}">Abrir</button><button type="button" class="boton-texto peligro" data-rel-quitar="${esc(p.nombre)}">Quitar</button></span></label>`).join("")
      : `<p class="nota">No tienes plantillas todavía.</p>`}</div>
    <p class="nota">Una plantilla es un Word cualquiera con los huecos entre dobles llaves, por ejemplo <code>{{Nombre de la persona trabajadora}}</code>, <code>{{Fecha de efectos del despido}}</code> o <code>{{Fecha de hoy}}</code>. Escribe el hueco como lo diría una persona: así la IA sabe qué buscar.
      <button type="button" class="boton-texto" id="rel-anadir">Añadir una plantilla…</button></p>
    <details class="sint-clave"><summary>Documentos de donde sacar los datos (${docs.length})</summary>
      <div class="sint-docs">${docs.map((a) => `<label class="opcion"><input type="checkbox" data-rel-doc="${a.id}" checked> <span>${esc(a.rel)}</span></label>`).join("")}</div></details>
    <div class="sint-botones"><button type="button" class="boton boton-principal" id="rel-buscar"${REL.plantillas.length && docs.length ? "" : " disabled"}>Buscar los datos</button></div>`;
  el.onchange = (ev) => { if (ev.target.name === "rel-pl") REL.elegida = ev.target.value; };
  el.onclick = async (ev) => {
    const ab = ev.target.closest("[data-rel-abrir]"), qu = ev.target.closest("[data-rel-quitar]");
    if (ab) { ev.preventDefault(); await api("POST", "/api/plantillas-word/abrir", { nombre: ab.dataset.relAbrir }); }
    if (qu) {
      ev.preventDefault();
      if (!(await confirmar("Quitar la plantilla", `«${qu.dataset.relQuitar}» deja de estar en tus plantillas de Seudónimo. Tu archivo original, si lo añadiste desde otra carpeta, sigue donde estaba.`, "Quitar"))) return;
      try { await api("DELETE", `/api/plantillas-word/${encodeURIComponent(qu.dataset.relQuitar)}`); await cargarPlantillas(); pintarRellenar(null); } catch (e) { alerta(e.message); }
    }
  };
  $("#rel-anadir").onclick = async () => {
    const rutas = await elegir("archivos");
    if (!rutas.length) return;
    const r = await api("POST", "/api/plantillas-word", { rutas });
    if (r.errores.length) alerta(r.errores.join("\n"), "Alguna plantilla no se ha añadido");
    if (r.anadidas.length) REL.elegida = r.anadidas[0].nombre;
    await cargarPlantillas();
    pintarRellenar(null);
  };
  $("#rel-buscar").onclick = async () => {
    const ids = $$("[data-rel-doc]:checked", el).map((c) => +c.dataset.relDoc);
    if (!REL.elegida) return alerta("Elige una plantilla.");
    if (!ids.length) return alerta("Marca al menos un documento.");
    try {
      const t2 = await api("POST", `/api/proyectos/${E.proyecto.id}/rellenar`, { plantilla: REL.elegida, archivos: ids });
      refrescarCola();
      seguirTarea(t2, pintarRellenar);
    } catch (e) { alerta(e.message); }
  };
}

function pintarCampos() {
  const el = $("#rellenar-cuerpo");
  const cs = REL.campos;
  const encontrados = cs.filter((c) => c.valor).length;
  el.onclick = null; el.onchange = null;
  el.innerHTML = `<p><b>${esc((REL.elegida || "").replace(/\.docx$/i, ""))}</b> · ${encontrados} de ${cs.length} dato${cs.length === 1 ? "" : "s"} encontrado${encontrados === 1 ? "" : "s"}. Revísalos y corrige lo que haga falta; lo que dejes vacío saldrá como «[falta: …]» para que lo veas.</p>
    <div class="rel-campos">${cs.map((c, i) => `<div class="rel-campo${c.valor ? "" : " sin-dato"}">
      <label for="rel-v${i}">${esc(c.campo)}</label>
      <input id="rel-v${i}" data-rel-campo="${esc(c.campo)}" value="${esc(c.valor)}" list="rel-l${i}" placeholder="No consta en los documentos">
      <datalist id="rel-l${i}">${(c.alternativas || []).map((x) => `<option value="${esc(x.valor)}">${esc(x.documento || "")}${x.pagina ? ", p. " + x.pagina : ""}</option>`).join("")}</datalist>
      <span class="nota">${c.origen === "automático" ? "Automático" : c.origen ? `De «${esc(c.origen.documento)}», p. ${c.origen.pagina}${c.veces > 1 ? ` (y ${c.veces - 1} ${c.veces > 2 ? "veces" : "vez"} más)` : ""}` : "No encontrado"}${(c.alternativas || []).length ? ` · <span class="comprobar">en otro documento pone otra cosa: ${esc(c.alternativas.map((x) => "«" + x.valor + "»").join(", "))}</span>` : ""}</span>
    </div>`).join("")}</div>
    <div class="sint-botones"><button type="button" class="boton boton-principal" id="rel-crear">Crear el Word</button><button type="button" class="boton-texto" id="rel-volver">Elegir otra plantilla</button></div>`;
  $("#rel-volver").onclick = () => { REL.campos = null; pintarRellenar(null); };
  $("#rel-crear").onclick = async () => {
    const valores = Object.fromEntries($$("[data-rel-campo]", el).map((i) => [i.dataset.relCampo, i.value.trim()]));
    try {
      REL.resultado = await api("POST", `/api/proyectos/${E.proyecto.id}/rellenar/generar`, { plantilla: REL.elegida, valores });
      pintarRellenado();
      refrescarSugerencias();
    } catch (e) { alerta(e.message); }
  };
}

function pintarRellenado() {
  const r = REL.resultado;
  $("#rellenar-cuerpo").innerHTML = `<div class="sint-listo"><b>Word creado</b>${r.faltan.length ? ` · <span class="sint-dudosos">${r.faltan.length === 1 ? "Falta un dato" : `Faltan ${r.faltan.length} datos`}: ${esc(r.faltan.join(", "))}</span>` : ""}</div>
    <p class="nota">Está en la carpeta «${esc(r.carpeta.split(/[\\/]/).pop())}», junto a los documentos del expediente. Léelo antes de usarlo.</p>
    <div class="sint-botones"><button type="button" class="boton boton-principal" data-abrir="${esc(r.ruta)}">Abrir el Word</button>
      <button type="button" class="boton-texto" data-mostrar="${esc(r.ruta)}">${VER_EN()}</button>
      <button type="button" class="boton-texto" id="rel-otra">Rellenar otra plantilla</button></div>`;
  $("#rel-otra").onclick = () => { REL.resultado = null; REL.campos = null; pintarRellenar(null); };
}

// ------------------------------------------------------------------ buscar en todos los expedientes

const BUS = { reloj: null, ultima: "" };

function abrirBuscar(q) {
  const d = $("#dlg-buscar");
  $("#buscar-q").value = q || $("#buscar-q").value || "";
  if (!d.open) d.showModal();
  d.onclose = () => clearTimeout(BUS.reloj);
  $("#buscar-q").focus();
  buscarAhora();
}

async function buscarAhora() {
  const q = $("#buscar-q").value.trim();
  BUS.ultima = q;
  const el = $("#buscar-resultados");
  if (!q) {
    const e = await api("GET", "/api/buscar/estado");
    el.innerHTML = `<p class="nota">Escribe una o varias palabras: salen los documentos que las tienen todas, sin importar mayúsculas ni tildes. Para una frase exacta, ponla entre comillas: <code>"disminución del rendimiento"</code>.</p>`;
    pintarEstadoBusqueda(e);
    return;
  }
  el.innerHTML = `<p class="nota">Buscando…</p>`;
  let r;
  try { r = await api("GET", `/api/buscar?q=${encodeURIComponent(q)}`); } catch (e) { el.innerHTML = `<p class="aviso-error">${esc(e.message)}</p>`; return; }
  if (q !== BUS.ultima) return;
  pintarEstadoBusqueda(r);
  const rx = r.terminos.length ? new RegExp("(" + r.terminos.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "gi") : null;
  const resaltar = (s) => {
    const plano = s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    if (!rx || plano.length !== s.length) return esc(s);
    let out = "", ult = 0;
    for (const m of plano.matchAll(rx)) { out += esc(s.slice(ult, m.index)) + "<mark>" + esc(s.slice(m.index, m.index + m[0].length)) + "</mark>"; ult = m.index + m[0].length; }
    return out + esc(s.slice(ult));
  };
  if (!r.resultados.length) {
    el.innerHTML = `<p>No aparece en ningún documento ya leído.</p>${r.sin_leer ? `<p class="nota">Aún quedan ${r.sin_leer} documento${r.sin_leer === 1 ? "" : "s"} por leer: vuelve a probar dentro de un rato.</p>` : ""}`;
    return;
  }
  const grupos = {};
  for (const x of r.resultados) (grupos[x.proyecto] = grupos[x.proyecto] || { nombre: x.nombre_proyecto, xs: [] }).xs.push(x);
  el.innerHTML = `<p class="nota">${r.total} resultado${r.total === 1 ? "" : "s"}${r.total > r.resultados.length ? ` (se ven los ${r.resultados.length} con más coincidencias)` : ""}.</p>` +
    Object.entries(grupos).map(([pid, g]) => `<div class="bus-grupo"><div class="bus-exp"><b>${esc(g.nombre)}</b><button type="button" class="boton-texto" data-bus-ir="${pid}">Ir al expediente</button></div>
      ${g.xs.map((x) => `<div class="bus-doc"><div class="bus-doc-cab"><span>${x.tipo === "transcripcion" ? "🎙 " : ""}${esc(x.nombre)}</span>
        ${x.tipo === "documento" ? `<button type="button" class="boton-texto" data-bus-abrir="${pid}:${x.archivo}">Abrir</button><button type="button" class="boton-texto" data-bus-ver="${pid}:${x.archivo}">${VER_EN()}</button>` : `<button type="button" class="boton-texto" data-abrir="${esc(x.ruta)}">Abrir el Word</button>`}</div>
        ${x.fragmentos.map((f) => `<p class="bus-frag"><span class="nota">${esc(f.rotulo || (x.tipo === "documento" ? "p. " + f.pagina : ""))}</span> ${resaltar(f.texto)}</p>`).join("")}</div>`).join("")}</div>`).join("");
}

function pintarEstadoBusqueda(r) {
  const l = r.lector || {};
  const el = $("#buscar-estado");
  if (!r.activada) { el.innerHTML = `La búsqueda está apagada. <button type="button" class="boton-texto" data-bus-encender>Encenderla</button>`; return; }
  const falta = Math.max(0, (l.total || 0) - (l.hechos || 0));
  el.textContent = l.fase === "leyendo" ? `Preparando la búsqueda: ${l.hechos} de ${l.total} documentos leídos (ahora, «${l.actual || ""}»).`
    : l.fase === "en_pausa" ? `Preparando la búsqueda: en pausa mientras se seudonimiza o se transcribe (${falta} por leer).`
    : falta && l.fase !== "al_dia" ? `Quedan ${falta} documentos por leer; se leen poco a poco, sin molestar.` : `Todos los documentos de tus expedientes están listos para buscar.`;
  clearTimeout(BUS.reloj);
  if (["leyendo", "en_pausa", "esperando"].includes(l.fase) && $("#dlg-buscar").open) BUS.reloj = setTimeout(async () => pintarEstadoBusqueda(await api("GET", "/api/buscar/estado")), 4000);
}

async function ajustesBusqueda() {
  const e = await api("GET", "/api/buscar/estado");
  const on = e.activada;
  const ok = await confirmar("Buscar en todos los expedientes",
    on ? "Para poder buscar, Seudónimo guarda el texto de cada documento cifrado con la clave de su expediente, dentro de la carpeta de la aplicación, y lo va leyendo poco a poco cuando el ordenador está libre. Si la apagas, deja de leer documentos nuevos y se borra el texto guardado (los documentos no se tocan)."
      : "Está apagada. Si la enciendes, Seudónimo irá leyendo poco a poco el texto de los documentos de tus expedientes (cuando el ordenador esté libre) y lo guardará cifrado para poder buscar en todos a la vez.",
    on ? "Apagarla y borrar el texto guardado" : "Encenderla");
  if (!ok) return;
  await api("POST", "/api/buscar/ajuste", { activada: !on });
  if (on) await api("POST", "/api/buscar/olvidar");
  avisoFlotante(on ? "Búsqueda apagada y texto guardado borrado." : "Búsqueda encendida: irá leyendo los documentos poco a poco.");
}

// ------------------------------------------------------------------ sugerencias en el momento justo

async function refrescarSugerencias() {
  if (!E.proyecto) return;
  const pid = E.proyecto.id;
  try {
    const r = await api("GET", `/api/proyectos/${pid}/sugerencias`);
    if (!E.proyecto || E.proyecto.id !== pid) return;
    HERR.sugerencias = r.sugerencias || [];
    HERR.sugProyecto = pid;
  } catch (e) { return; }
  pintarSugerencia();
}

function htmlSugerencia() {
  if (!E.proyecto || HERR.sugProyecto !== E.proyecto.id) return "";
  const s = HERR.sugerencias[0];
  if (!s) return "";
  return `<div class="sugerencia-franja" id="sugerencia"><p>${esc(s.texto)}</p>
    <div class="botones-fila"><button type="button" class="boton boton-chico boton-principal" data-sug-hacer="${esc(s.id)}">${esc(s.boton)}</button>
    <button type="button" class="boton-texto boton-chico" data-sug-no="${esc(s.id)}">No, gracias</button>
    ${HERR.sugerencias.length > 1 ? `<span class="nota">1 de ${HERR.sugerencias.length}</span><button type="button" class="boton-texto boton-chico" data-sug-otra>Otra</button>` : ""}</div></div>`;
}

function pintarSugerencia() {
  const el = $("#panel-archivos");
  if (!el) return;
  const viejo = $("#sugerencia", el);
  const h = htmlSugerencia();
  if (viejo) { if (h) viejo.outerHTML = h; else viejo.remove(); }
  else if (h) {
    const ancla = $(".docs-cab", el);
    if (ancla) ancla.insertAdjacentHTML("beforebegin", h); else el.insertAdjacentHTML("afterbegin", h);
  }
}

async function hacerSugerencia(id) {
  const s = HERR.sugerencias.find((x) => x.id === id);
  if (!s) return;
  const a = s.accion;
  if (a.tipo === "transcribir") return abrirTranscribir(a.archivo);
  if (a.tipo === "resumen") return abrirResumen(a.clave);
  if (a.tipo === "comparar") return abrirComparar(a.a, a.b);
  return abrirHerramienta(a.tipo);
}

async function descartarSugerencia(id) {
  HERR.sugerencias = HERR.sugerencias.filter((x) => x.id !== id);
  pintarSugerencia();
  try { await api("POST", `/api/proyectos/${E.proyecto.id}/sugerencias/descartar`, { id }); } catch (e) { /* no pasa nada */ }
}

// ------------------------------------------------------------------ novedades y expediente de ejemplo

const NOVEDADES = {
  "0.13": {
    titulo: "Novedades de Seudónimo",
    entradilla: "Cinco herramientas nuevas en cada expediente, todas en este ordenador. Las tienes en el botón «Herramientas», encima de la lista de documentos, y Seudónimo te las propondrá cuando vengan bien.",
    puntos: [
      ["Resumen de un juicio o de una grabación", "Después de transcribir: lo que pide y dice cada uno, la prueba y lo que acuerda el tribunal, con el minuto y las frases exactas para citar."],
      ["Ordenar lo que manda el cliente", "Reconoce cada documento (contrato, nómina, carta, parte de baja…), le pone fecha y un nombre claro, hace un índice numerado y la cronología del asunto."],
      ["Comparar dos versiones", "Qué ha cambiado entre el borrador y la carta definitiva, o entre el contrato y el anexo, en colores y explicado."],
      ["Rellenar plantillas", "Tus Word con huecos {{así}} se rellenan con los datos del expediente, diciendo de qué documento sale cada uno."],
      ["Buscar en todos los expedientes", "Arriba a la izquierda: en qué expediente y documento aparece una palabra o una frase."],
    ],
  },
};

function versionCorta() { return ((E.salud && E.salud.version) || "").split(".").slice(0, 2).join("."); }

function mostrarNovedades(forzar) {
  const v = versionCorta();
  const n = NOVEDADES[v] || NOVEDADES[Object.keys(NOVEDADES).pop()];
  let vista = "";
  try { vista = localStorage.getItem("seudonimo.novedades") || ""; } catch (e) { vista = v; }
  if (!forzar && (vista === v || !NOVEDADES[v])) return;
  const d = $("#dlg-novedades");
  $("#novedades-cuerpo").innerHTML = `<h2>${esc(n.titulo)}</h2><p>${esc(n.entradilla)}</p>
    <ul class="novedades">${n.puntos.map(([t, x]) => `<li><b>${esc(t)}</b><span>${esc(x)}</span></li>`).join("")}</ul>
    <p class="nota">¿Quieres probarlas sin tocar nada de tus clientes? El expediente de ejemplo trae documentos y una grabación inventados.</p>`;
  if (!d.open) d.showModal();
  const marcar = () => { try { localStorage.setItem("seudonimo.novedades", v); } catch (e) { /* sin almacenamiento */ } };
  $("#novedades-probar").onclick = async () => { marcar(); d.close(); await abrirEjemplo(); };
  d.onclose = marcar;
}

async function abrirEjemplo() {
  try {
    const r = await api("POST", "/api/ejemplo");
    await refrescarProyectos();
    await abrirProyecto(r.id);
    avisoFlotante(r.nuevo ? "Expediente de ejemplo creado, con documentos y una grabación inventados. Prueba el botón «Herramientas»." : "Este es el expediente de ejemplo.");
  } catch (e) { alerta(e.message); }
}

// ------------------------------------------------------------------ preparar

function prepararHerramientas() {
  const q = $("#buscar-lateral");
  if (q) q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); abrirBuscar(q.value); q.value = ""; } });
  const b = $("#buscar-q");
  let reloj = null;
  b.addEventListener("input", () => { clearTimeout(reloj); reloj = setTimeout(buscarAhora, 350); });
  b.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); buscarAhora(); } });
  document.addEventListener("click", async (ev) => {
    const t = ev.target.closest("button");
    if (!t) return;
    const d = t.dataset;
    try {
      if (d.tareaCancelar) await cancelarTarea(d.tareaCancelar);
      else if (d.copiarCita) { await copiarAlPortapapeles(d.copiarCita); avisoFlotante("Frase copiada."); }
      else if (d.sugHacer) await hacerSugerencia(d.sugHacer);
      else if (d.sugNo) await descartarSugerencia(d.sugNo);
      else if (d.sugOtra !== undefined) { HERR.sugerencias.push(HERR.sugerencias.shift()); pintarSugerencia(); }
      else if (d.transResumen) await abrirResumen(d.transResumen);
      else if (d.herrAbrir) await abrirHerramienta(d.herrAbrir, (d.herrArchivos || "").split(",").filter(Boolean).map(Number));
      else if (d.busIr) { $("#dlg-buscar").close(); await abrirProyecto(+d.busIr); }
      else if (d.busAbrir) { const [p, a] = d.busAbrir.split(":"); await api("POST", `/api/proyectos/${p}/abrir-original`, { archivo: +a }); }
      else if (d.busVer) { const [p, a] = d.busVer.split(":"); await api("POST", `/api/proyectos/${p}/abrir-original`, { archivo: +a, carpeta: true }); }
      else if (d.busEncender !== undefined) { await api("POST", "/api/buscar/ajuste", { activada: true }); buscarAhora(); }
      else return;
      ev.stopPropagation();
    } catch (e) { alerta(e.message); }
  }, true);
}

// tarjeta del asistente cuando propone abrir una herramienta
function nodoHerramienta(plan) {
  const d = document.createElement("div");
  d.className = "plan plan-herramienta";
  const h = HERRAMIENTAS.find((x) => x.id === (plan.herramienta === "cronologia" ? "ordenar" : plan.herramienta)) || {};
  d.innerHTML = `<h4>${esc(plan.titulo || h.titulo || "Herramienta")}</h4><p class="nota">${esc(h.texto || "")}${(plan.nombres || []).length ? ` · ${esc(plan.nombres.join(" y "))}` : ""}</p>
    <div class="plan-acciones"><button type="button" class="boton boton-principal" data-herr-abrir="${esc(plan.herramienta)}" data-herr-archivos="${(plan.archivos || []).join(",")}">Abrir</button></div>`;
  return d;
}
