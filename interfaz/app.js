/* Seudónimo · interfaz
   Sin frameworks. Habla con el servicio local (127.0.0.1) con un token efímero.
   En la ventana de escritorio (Tauri) usa los diálogos nativos; en modo navegador, el servicio. */
"use strict";

const T = window.__TAURI__ || null;

// ------------------------------------------------------------------ apariencia: claro, oscuro o como el sistema
const TEMAS = { sistema: "Como el sistema", claro: "Claro", oscuro: "Oscuro" };
function temaGuardado() {
  try { const t = localStorage.getItem("seudonimo.tema"); return TEMAS[t] ? t : "sistema"; } catch (e) { return "sistema"; }
}
function aplicarTema(t) {
  if (t === "claro") document.documentElement.dataset.theme = "light";
  else if (t === "oscuro") document.documentElement.dataset.theme = "dark";
  else delete document.documentElement.dataset.theme;
  // la barra de título de la ventana sigue al mismo tema
  try { T?.window?.getCurrentWindow?.().setTheme(t === "claro" ? "light" : t === "oscuro" ? "dark" : null)?.catch?.(() => {}); } catch (e) { /* fuera de la app de escritorio */ }
}
aplicarTema(temaGuardado());
function elegirTema(t) {
  try { if (t === "sistema") localStorage.removeItem("seudonimo.tema"); else localStorage.setItem("seudonimo.tema", t); } catch (e) { /* sin almacenamiento */ }
  aplicarTema(t);
}
function menuApariencia(boton) {
  const actual = temaGuardado();
  abrirMenu(boton, Object.entries(TEMAS).map(([k, v]) => ({ texto: `${k === actual ? "● " : ""}${v}`, accion: () => elegirTema(k) })));
}
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const E = {
  conexion: null,
  salud: null,
  modelos: [],
  proyectos: [],
  proyecto: null,        // ficha completa del proyecto activo
  conversacion: null,    // id
  conversaciones: {},    // pid -> lista
  trabajos: {},          // id -> estado
  sondeo: null,
  enviando: false,
};

const fondo = () => E.proyecto?.perfil === "intensivo";       // «Revisión a fondo» se elige en los ajustes del expediente
const modeloActual = () => E.proyecto?.modelo || E.modeloDefecto;

const ESTADOS = {
  nuevo: "Sin tratar", no_admitido: "No admitido", en_cola: "En cola", procesando: "Procesando",
  sin_hallazgos: "Lista", revision: "Revísala", error: "Error", cancelado: "Cancelado", pendiente: "Pendiente",
  interrumpido: "Interrumpido (se cerró la aplicación)", parcial: "Copia de algunas páginas",
};

// ------------------------------------------------------------------ conexión

async function conectar() {
  if (window.SEUDONIMO_CONEXION) return { base: "", token: window.SEUDONIMO_CONEXION.token };
  if (T) {
    const c = await T.core.invoke("conexion");   // puerto y token que ha elegido la ventana
    const base = `http://127.0.0.1:${c.puerto}`;
    for (let i = 0; i < 180; i++) {               // el servicio tarda unos segundos en arrancar
      try {
        const r = await fetch(base + "/api/salud", { headers: { "X-Seudonimo-Token": c.token } });
        if (r.ok) return { base, token: c.token };
      } catch (e) { /* aún arranca */ }
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  throw new Error("El servicio local no responde. Cierra la aplicación y vuelve a abrirla.");
}

async function api(metodo, ruta, cuerpo) {
  const r = await fetch(E.conexion.base + ruta, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Seudonimo-Token": E.conexion.token },
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  });
  let datos = null;
  try { datos = await r.json(); } catch (e) { /* vacío */ }
  if (!r.ok) throw new Error((datos && datos.error) || `Error ${r.status}`);
  return datos;
}

async function elegir(tipo) {
  if (T && T.dialog) {
    if (tipo === "carpeta") return [].concat((await T.dialog.open({ directory: true, multiple: true, canCreateDirectories: true, title: "Elige las carpetas" })) || []);
    if (tipo === "archivos") return [].concat((await T.dialog.open({ multiple: true, title: "Elige los archivos" })) || []);
    if (tipo === "carpeta_salida") return [].concat((await T.dialog.open({ directory: true, canCreateDirectories: true, title: "Carpeta de resultados (puedes crear una nueva)" })) || []);
    if (tipo === "guardar") return [].concat((await T.dialog.save({ title: "Guardar la tabla de correspondencias", defaultPath: "Tabla de correspondencias.csv" })) || []);
  }
  const r = await api("POST", "/api/sistema/elegir", { tipo: tipo === "carpeta_salida" ? "carpeta" : tipo });
  return r.rutas || [];
}

// ------------------------------------------------------------------ arranque

// Intro en una casilla de texto de una ventana no la cierra por su primer botón (que suele ser «Cancelar» o «Cerrar»):
// pulsa el botón principal si es el de aceptar la ventana o si lleva data-intro; si no, no hace nada.
// Antes, al escribir el nombre de una voz y pulsar Intro se cerraba la revisión y se perdía lo escrito.
const TIPOS_TEXTO = new Set(["text", "search", "email", "number", "tel", "url", "password", ""]);
document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Enter" || ev.defaultPrevented || ev.isComposing || ev.shiftKey || ev.altKey) return;
  const i = ev.target;
  if (!(i instanceof HTMLInputElement) || !TIPOS_TEXTO.has(i.type)) return;
  const f = i.form;
  if (!f || f.method !== "dialog") return;
  ev.preventDefault();
  if (i.type === "search") return;
  if (i.list && i.list.options.length && !ev.metaKey && !ev.ctrlKey) return;   // con sugerencias, Intro elige una
  const b = $("[data-intro]", f) || $(".boton-principal", f);
  if (!b || b.disabled || b.hidden || b.offsetParent === null) return;
  if (b.type === "submit" || b.hasAttribute("data-intro")) b.click();
});

// mientras la conversación está vacía, la caja de escribir va en el centro, debajo del saludo (como en Claude)
new MutationObserver(() => {
  const vacia = !!$("#hilo .vacio.guia");
  $(".centro").classList.toggle("inicio", vacia);
}).observe(document.getElementById("hilo") || document.body, { childList: true });

// barra lateral plegable (⌘. o Ctrl+.), como en Claude
function plegarLateral(plegada) {
  const app = $("#app");
  if (plegada === undefined) plegada = !app.classList.contains("sin-lateral");
  app.classList.toggle("sin-lateral", plegada);
  const b = $("#plegar-lateral");
  b.setAttribute("aria-expanded", String(!plegada));
  b.title = plegada ? "Mostrar la barra lateral (⌘.)" : "Ocultar la barra lateral (⌘.)";
  try { localStorage.setItem("seudonimo.lateral", plegada ? "plegada" : ""); } catch (e) { /* sin almacenamiento */ }
}

// ventanas: una × arriba a la derecha que hace lo mismo que Esc
function ponerCruces() {
  for (const d of document.querySelectorAll("dialog.dialogo")) {
    if (["dlg-confirmar", "dlg-texto"].includes(d.id) || d.querySelector(".cerrar-x")) continue;
    const x = document.createElement("button");
    x.type = "button"; x.className = "cerrar-x"; x.title = "Cerrar (Esc)";
    x.setAttribute("aria-label", "Cerrar");
    x.innerHTML = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>`;
    x.addEventListener("click", () => {
      const ev = new Event("cancel", { cancelable: true });
      if (d.dispatchEvent(ev)) d.close("cerrar");
    });
    d.append(x);
  }
}

async function iniciar() {
  try {
    E.conexion = await conectar();
  } catch (e) {
    document.body.innerHTML = `<div class="vacio"><h2>No se ha podido arrancar Seudónimo</h2><p>${esc(e.message || e)}</p></div>`;
    return;
  }
  enlazar();
  prepararTranscripcion();
  prepararHerramientas();
  ponerCruces();
  $("#plegar-lateral").onclick = () => plegarLateral();
  try { if (localStorage.getItem("seudonimo.lateral") === "plegada") plegarLateral(true); } catch (e) { /* sin almacenamiento */ }
  document.addEventListener("keydown", (ev) => {
    if ((ev.metaKey || ev.ctrlKey) && !ev.shiftKey && ev.key === "." && !document.querySelector("dialog[open]")) { ev.preventDefault(); plegarLateral(); }
  });
  $("#redactor-anadir").onclick = (ev) => { ev.stopPropagation(); accion("menu-anadir", ev.currentTarget).catch((e) => alerta(e.message)); };
  await refrescarSalud();
  await refrescarModelos();
  refrescarEquipo();
  await refrescarProyectos();
  if (E.proyectos.length) await abrirProyecto(E.proyectos[0].id);
  else pintarBienvenida();
  setInterval(refrescarSalud, 15000);
  refrescarCola();
  setTimeout(buscarActualizacion, 4000);
  setTimeout(() => mostrarNovedades(false), 900);
  if (T && T.webview) {
    // arrastrar archivos o carpetas sobre la ventana los añade al proyecto
    try {
      T.webview.getCurrentWebview().onDragDropEvent((ev) => {
        document.body.classList.toggle("soltando", ["enter", "over"].includes(ev.payload.type));
        if (ev.payload.type === "drop" && ev.payload.paths?.length) {
          if (E.proyecto) anadirRutas(ev.payload.paths);
          else expedienteDesde(ev.payload.paths).catch((e) => alerta(e.message));
        }
      });
    } catch (e) { /* versión sin soporte */ }
  }
}

async function refrescarSalud() {
  try {
    E.salud = await api("GET", "/api/salud");
    $("#version").textContent = `Versión ${E.salud.version}`;
    const el = $("#estado-motor");
    el.className = "estado-motor " + (E.salud.ollama ? "ok" : "mal");
    el.textContent = E.salud.ollama ? "Motor local activo" : (E.salud.instalado ? "Ollama detenido" : "Falta Ollama");
    pintarAviso();
  } catch (e) { /* sigue */ }
}

async function refrescarModelos() {
  try {
    const r = await api("GET", "/api/modelos");
    E.modelos = r.instalados || [];
    E.modeloDefecto = r.defecto;
    E.catalogo = r;
  } catch (e) { E.modelos = []; }
  pintarAviso();
}

// ------------------------------------------------------------------ ¿llega este ordenador?

async function refrescarEquipo() {
  try { E.equipo = await api("GET", "/api/equipo"); } catch (e) { E.equipo = null; }
  pintarAviso();
  if ($("#dlg-equipo").open) pintarEquipo();
}

function semaforo(nivel) { return `<i class="semaforo ${esc(nivel || "")}" aria-hidden="true"></i>`; }

function lineaEquipo() {
  const q = E.equipo;
  if (!q) return `<span class="equipo-linea nota">Comprobando este ordenador…</span>`;
  return `<span class="equipo-linea">${semaforo(q.nivel)}<b>${esc(q.titulo)}</b>${q.motivos.length ? " " + esc(q.motivos[0]) : ""}
    <button type="button" class="boton-texto" data-accion="ver-equipo">Ver detalles</button></span>`;
}

function pintarEquipo() {
  const q = E.equipo;
  const el = $("#equipo-cuerpo");
  if (!q) { el.innerHTML = `<p class="nota">No he podido comprobar este ordenador.</p>`; return; }
  const num = (x) => String(x).replace(".", ",");
  const filas = [
    ["Sistema", esc(q.sistema)],
    ["Procesador", esc(q.procesador)],
    ["Memoria", q.memoria_gb == null ? "Sin datos" : `${Math.round(q.memoria_gb)} GB <span class="nota">(se recomiendan ${q.memoria_recomendada_gb})</span>`],
    ["Espacio libre", `${num(q.espacio_libre_gb)} GB${q.espacio_necesario_gb ? ` <span class="nota">(hacen falta unos ${q.espacio_necesario_gb})</span>` : ""}`],
  ];
  if (q.plataforma === "Windows") {
    filas.push(["Tarjeta gráfica", q.graficas.length ? q.graficas.map((g) => esc(g.nombre) + (g.acelera ? ' <span class="chip sin_hallazgos">acelera la IA</span>' : "")).join("<br>") : "Sin datos"]);
  }
  el.innerHTML = `<p class="equipo-veredicto ${esc(q.nivel)}">${semaforo(q.nivel)}<b>${esc(q.titulo)}</b></p>
    ${q.motivos.length ? `<ul class="equipo-motivos">${q.motivos.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : `<p>Puedes instalar Ollama y descargar el modelo recomendado sin problema.</p>`}
    <table class="equipo-tabla">${filas.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join("")}</table>
    <p class="nota">Estos datos se leen de tu ordenador y no salen de él.</p>`;
}

async function verEquipo() {
  pintarEquipo();
  $("#dlg-equipo").showModal();
  await refrescarEquipo();
}

function pintarAviso() {
  const b = $("#aviso-banda");
  let html = "";
  const rec = (E.catalogo?.catalogo || []).find((m) => m.recomendado) || (E.catalogo?.catalogo || [])[0];
  const bajando = Object.values(E.catalogo?.descargas || {}).find((d) => d.fase === "trabajando");
  const rojo = E.equipo?.nivel === "rojo";
  const principal = rojo ? "boton-texto" : "boton boton-principal";
  if (E.salud && !E.salud.instalado && !E.salud.ollama) {
    html = `<span class="aviso-texto">${lineaEquipo()}<span><b>Preparar este ordenador · paso 1 de 2.</b> Instala Ollama, el programa gratuito que ejecuta el modelo de IA dentro de este ordenador. Es una sola vez.</span></span><button class="${principal}" data-accion="instalar-ollama">${rojo ? "Instalar de todas formas" : "Instalar Ollama"}</button>`;
  } else if (E.salud && !E.salud.ollama) {
    html = `<span>Ollama está instalado pero detenido. Ábrelo (está en Aplicaciones) y Seudónimo lo detectará solo.</span>`;
  } else if (E.salud && E.salud.ollama && !E.modelos.length) {
    html = bajando ? `<span><b>Preparar este ordenador · paso 2 de 2.</b> Descargando el modelo… ${Math.round((bajando.progreso || 0) * 100)} %. Puedes ir creando el expediente mientras tanto.</span>`
      : `<span class="aviso-texto">${lineaEquipo()}<span><b>Preparar este ordenador · paso 2 de 2.</b> Descarga el modelo de IA${rec ? ` recomendado (${esc(rec.nombre)}, unos ${rec.memoria} GB de memoria)` : ""}. Después funciona sin conexión.</span></span>
        <span class="botones">${rec ? `<button class="${principal}" data-descargar="${esc(rec.nombre)}">${rojo ? "Descargar de todas formas" : "Descargar el modelo"}</button>` : ""}<button class="boton-texto" data-accion="abrir-modelos">Elegir otro</button></span>`;
    if (bajando) setTimeout(async () => { await refrescarModelos(); }, 2000);
  } else if (E.proyecto && E.modelos.length && !E.modelos.some((m) => m.nombre === modeloActual())) {
    html = `<span>El modelo de este expediente (${esc(E.proyecto.modelo)}) no está descargado.</span><button class="boton" data-accion="abrir-modelos">Gestionar modelos</button>`;
  }
  b.innerHTML = html;
  b.hidden = !html;
}

// ------------------------------------------------------------------ proyectos y conversaciones

async function refrescarProyectos() {
  E.proyectos = await api("GET", "/api/proyectos");
  await Promise.all(E.proyectos.map(async (p) => { E.conversaciones[p.id] = await api("GET", `/api/proyectos/${p.id}/conversaciones`); }));
  pintarLateral();
}

function pintarLateral() {
  const el = $("#lista-proyectos");
  if (!E.proyectos.length) { el.innerHTML = `<p class="nota" style="padding:8px">Todavía no hay expedientes.</p>`; return; }
  el.innerHTML = E.proyectos.map((p) => {
    const activo = E.proyecto && E.proyecto.id === p.id;
    // un expediente es un chat: las conversaciones anteriores están en «Expediente ▾ > Conversaciones»
    return `<div class="proyecto${activo ? " activo" : ""}">
      <div class="fila">
        <button class="proyecto-cab" data-proyecto="${p.id}">${esc(p.nombre)}${p.temporal ? ' <span class="temporal">temporal</span>' : ""}</button>
        <button class="mas" data-menu-proyecto="${p.id}" aria-label="Opciones del expediente ${esc(p.nombre)}" title="Opciones">⋯</button>
      </div>
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ menús de proyectos y conversaciones

function abrirMenu(boton, opciones) {
  cerrarMenu();
  const m = document.createElement("div");
  m.className = "menu";
  m.id = "menu";
  m.setAttribute("role", "menu");
  m.innerHTML = opciones.map((o, i) => `<button role="menuitem" class="${o.peligro ? "peligro" : ""}" data-i="${i}">${esc(o.texto)}</button>`).join("");
  document.body.append(m);
  const r = boton.getBoundingClientRect();
  const abajo = r.bottom + 4 + m.offsetHeight <= window.innerHeight - 8;
  m.style.top = (abajo ? r.bottom + 4 : Math.max(8, r.top - m.offsetHeight - 4)) + "px";
  m.style.left = Math.min(r.left, window.innerWidth - m.offsetWidth - 8) + "px";
  m.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-i]");
    if (!b) return;
    ev.stopPropagation();
    cerrarMenu();
    try { await opciones[+b.dataset.i].accion(); } catch (e) { alerta(e.message); }
  });
  m.querySelector("button")?.focus();
}

function cerrarMenu() { $("#menu")?.remove(); }

function pedirTexto(titulo, valor, aceptar = "Guardar") {
  const d = $("#dlg-texto");
  $("#texto-titulo").textContent = titulo;
  $("#texto-aceptar").textContent = aceptar;
  const i = $("#texto-valor");
  i.value = valor || "";
  d.showModal();
  i.select();
  return new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "si" ? i.value.trim() : null), { once: true }));
}

function menuProyecto(boton, pid) {
  const p = E.proyectos.find((x) => x.id === pid);
  abrirMenu(boton, [
    { texto: "Renombrar", accion: async () => {
      const n = await pedirTexto("Renombrar el expediente", p.nombre);
      if (!n) return;
      await api("PATCH", `/api/proyectos/${pid}`, { nombre: n });
      await refrescarProyectos();
      if (E.proyecto?.id === pid) { E.proyecto.nombre = n; $("#titulo-proyecto").textContent = n; }
    } },
    { texto: "Ajustes del expediente", accion: async () => { if (E.proyecto?.id !== pid) await abrirProyecto(pid); abrirDialogoProyecto(true); } },
    { texto: "Eliminar expediente", peligro: true, accion: () => eliminarProyecto(pid) },
  ]);
}

function menuConversacion(boton, cid) {
  const c = (E.conversaciones[E.proyecto.id] || []).find((x) => x.id === cid);
  const otros = E.proyectos.filter((p) => p.id !== E.proyecto.id);
  abrirMenu(boton, [
    { texto: "Renombrar", accion: async () => {
      const n = await pedirTexto("Renombrar la conversación", c.titulo);
      if (!n) return;
      await api("PATCH", `/api/conversaciones/${cid}`, { titulo: n });
      await refrescarConversaciones();
    } },
    ...(otros.length ? [{ texto: "Mover a otro expediente…", accion: () => moverConversacion(cid, otros) }] : []),
    { texto: "Eliminar conversación", peligro: true, accion: async () => {
      if (!await confirmar("Eliminar la conversación", `Se eliminará «${c.titulo}» con todos sus mensajes. Los documentos del expediente y las copias seudonimizadas no se tocan.`, "Eliminar")) return;
      await api("DELETE", `/api/conversaciones/${cid}`);
      await refrescarConversaciones();
      if (E.conversacion === cid) {
        const resto = E.conversaciones[E.proyecto.id];
        if (resto.length) await abrirConversacion(resto[0].id);
        else { E.conversacion = null; $("#titulo-conversacion").textContent = ""; pintarVacioProyecto(); pintarLateral(); }
      }
    } },
  ]);
}

async function moverConversacion(cid, otros) {
  const d = $("#dlg-mover");
  $("#mover-destino").innerHTML = otros.map((p) => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("");
  d.showModal();
  const ok = await new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "si"), { once: true }));
  if (!ok) return;
  const destino = +$("#mover-destino").value;
  await api("PATCH", `/api/conversaciones/${cid}`, { proyecto: destino });
  await refrescarProyectos();
  await abrirProyecto(destino, cid);
}

async function refrescarConversaciones() {
  E.conversaciones[E.proyecto.id] = await api("GET", `/api/proyectos/${E.proyecto.id}/conversaciones`);
  const c = E.conversaciones[E.proyecto.id].find((x) => x.id === E.conversacion);
  $("#titulo-conversacion").textContent = c ? c.titulo : "";
  pintarLateral();
}

async function eliminarProyecto(pid) {
  const p = E.proyectos.find((x) => x.id === pid);
  const ok = await confirmar("Eliminar el expediente", `Se eliminarán «${p.nombre}», sus conversaciones, su lista de datos tapados y la clave que permite recuperar los nombres. Tus documentos originales y las copias ya guardadas no se tocan.`, "Eliminar expediente");
  if (!ok) return;
  if ($("#dlg-proyecto").open) $("#dlg-proyecto").close("cancelar");
  await api("DELETE", `/api/proyectos/${pid}`);
  if (E.proyecto?.id === pid) { E.proyecto = null; E.conversacion = null; }
  await refrescarProyectos();
  if (E.proyecto) pintarLateral();
  else if (E.proyectos.length) await abrirProyecto(E.proyectos[0].id);
  else pintarBienvenida();
}

async function abrirProyecto(pid, conv) {
  E.proyecto = await api("GET", `/api/proyectos/${pid}`);
  $("#titulo-conversacion").textContent = "";
  E.conversaciones[pid] = await api("GET", `/api/proyectos/${pid}/conversaciones`);
  $("#titulo-proyecto").textContent = E.proyecto.nombre;
  $("#menu-expediente").hidden = false;
  $("#redactor").hidden = false;
  await refrescarModelos();
  const convs = E.conversaciones[pid];
  E.conversacion = conv || (convs[0] && convs[0].id) || null;
  pintarLateral();
  HERR.sugerencias = []; HERR.sugProyecto = null;
  pintarArchivos();
  TRANS.lista = [];
  await refrescarOperaciones();
  refrescarTranscripciones().then(refrescarSugerencias);
  if (E.conversacion) await abrirConversacion(E.conversacion);
  else pintarVacioProyecto();
}

async function abrirConversacion(cid) {
  E.conversacion = cid;
  const c = await api("GET", `/api/conversaciones/${cid}`);
  $("#titulo-conversacion").textContent = (E.conversaciones[E.proyecto.id] || []).length > 1 ? (c.titulo || "") : "";
  const hilo = $("#hilo");
  hilo.innerHTML = "";
  if (!c.mensajes.length) pintarVacioProyecto();
  for (const m of c.mensajes) {
    if (m.rol === "usuario") hilo.append(nodoUsuario(m.contenido));
    else hilo.append(nodoAsistente(m));
  }
  pintarLateral();
  hilo.scrollTop = hilo.scrollHeight;
}

async function nuevaConversacion() {
  const c = await api("POST", `/api/proyectos/${E.proyecto.id}/conversaciones`);
  E.conversaciones[E.proyecto.id] = await api("GET", `/api/proyectos/${E.proyecto.id}/conversaciones`);
  E.conversacion = c.id;
  pintarLateral();
  $("#titulo-conversacion").textContent = "";
  $("#hilo").innerHTML = "";
  pintarVacioProyecto();
  $("#entrada").focus();
}

function pintarBienvenida() {
  $("#titulo-proyecto").textContent = "Seudónimo";
  $("#titulo-conversacion").textContent = "";
  $("#redactor").hidden = true;
  $("#menu-expediente").hidden = true;
  $("#hilo").innerHTML = `<div class="vacio bienvenida">
    <h2>Tus expedientes, sin salir de este ordenador</h2>
    <p>Seudónimo cambia los nombres, DNI, direcciones y demás datos de tus documentos por marcadores ([PERSONA_001]…) para que puedas usarlos con otra IA sin que salgan datos de tus clientes. Todo ocurre en este ordenador.</p>
    <div class="zona-soltar grande"><b>Arrastra aquí la carpeta de un expediente</b><span>Se crea el expediente con el nombre de la carpeta. Los originales no se tocan.</span></div>
    <div class="plan-acciones centrado"><button class="boton boton-principal" data-accion="nuevo-proyecto">Nuevo expediente</button><button class="boton" data-accion="expediente-desde-carpeta">Elegir la carpeta…</button><button class="boton-texto" data-accion="ejemplo">Probar con un expediente de ejemplo</button></div>
    ${ejemplosChat("Y después se lo pides al asistente con tus palabras, escribiendo o dictando:", false)}
  </div>`;
  $("#panel-archivos").innerHTML = `<p class="nota">Crea un expediente para añadir sus documentos.</p>`;
}

const EJEMPLOS = [
  "Seudonimiza todos los documentos",
  "En la página 2 se ve \"Rodríguez\", tápalo",
  "¿Dónde está la copia de la carta de despido?",
  "Hazme el resumen del juicio",
  "Ordena los documentos y hazme la cronología",
  "Compara el borrador con la carta definitiva",
  "¿En qué expediente sale Distribuciones Atlánticas?",
  "¿Qué más sabes hacer?",
];

function ejemplosChat(titulo, activos = true) {
  return `<div class="ejemplos"><p>${esc(titulo)}</p><div class="sugerencias">${EJEMPLOS.map((x) => activos
    ? `<button class="sugerencia" data-rellenar="${esc(x)}">${esc(x)}</button>` : `<span class="sugerencia muda">${esc(x)}</span>`).join("")}</div></div>`;
}

function pendientes() {
  return (E.proyecto?.archivos || []).filter((a) => a.admitido && ["nuevo", "error", "cancelado", "interrumpido"].includes(a.estado));
}

function pintarVacioProyecto() {
  const adm = (E.proyecto.archivos || []).filter((a) => a.admitido);
  const pend = pendientes();
  const hechos = adm.filter((a) => ["sin_hallazgos", "revision", "parcial"].includes(a.estado)).length;
  const enCurso = adm.filter((a) => ["en_cola", "procesando"].includes(a.estado)).length;
  const situacion = enCurso
    ? `<p>Seudonimizando ${enCurso === 1 ? "un documento" : enCurso + " documentos"}. El avance se ve en la lista de la derecha; al terminar te dejo aquí el resumen con las copias.</p>`
    : !adm.length
    ? `<p>Añade los documentos del asunto: arrástralos a esta ventana o pulsa «Añadir» en la lista de la derecha. Los originales nunca se modifican.</p>
       <div class="plan-acciones centrado"><button class="boton boton-principal" data-accion="adjuntar-carpeta">Añadir una carpeta</button><button class="boton" data-accion="adjuntar-archivos">Añadir archivos</button></div>`
    : pend.length
    ? `<p>${pend.length === 1 ? "Hay un documento pendiente" : `Hay ${pend.length} documentos pendientes`}. Pulsa el botón o pídemelo abajo.</p>
       <div class="plan-acciones centrado"><button class="boton boton-principal boton-grande" data-accion="seudonimizar-pendientes">Seudonimizar ${pend.length === 1 ? "el documento" : "los " + pend.length + " documentos"}</button></div>`
    : hechos ? `<p>${hechos === 1 ? "El documento está seudonimizado" : `Los ${hechos} documentos están seudonimizados`}. Las copias están en la lista de la derecha: «Abrir copia» las abre.</p>` : "";
  $("#hilo").innerHTML = `<div class="vacio guia">
    <h2>${esc(E.proyecto.nombre)}</h2>
    ${situacion}
  </div>`;
  pintarIdeas();
}

// ideas para empezar: debajo de la caja de escribir mientras la conversación está vacía
const IDEAS = ["Hazme el resumen del juicio", "Ordena los documentos y hazme la cronología", "Compara el borrador con la carta definitiva",
  "¿Dónde está la copia de la carta de despido?", "¿Qué más sabes hacer?"];
function pintarIdeas() {
  const audios = (E.proyecto?.archivos || []).some((a) => a.audio);
  const ideas = IDEAS.filter((x) => audios || !/juicio/.test(x));
  $("#ideas").innerHTML = ideas.map((x) => `<button type="button" class="idea" data-rellenar="${esc(x)}">${esc(x)}</button>`).join("");
}

// ------------------------------------------------------------------ mensajes

function nodoUsuario(texto) {
  const d = document.createElement("div");
  d.className = "msg msg-usuario";
  d.innerHTML = `<div class="burbuja">${esc(texto)}</div>`;
  return d;
}

const ACCIONES_MSG = `<div class="msg-acciones"><button type="button" class="boton-icono" data-copiar-msg title="Copiar la respuesta" aria-label="Copiar la respuesta">
  <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><rect x="6.75" y="6.75" width="9.5" height="9.5" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M13.25 6.5V5.25a1.5 1.5 0 0 0-1.5-1.5h-6.5a1.5 1.5 0 0 0-1.5 1.5v6.5a1.5 1.5 0 0 0 1.5 1.5H6.5" fill="none" stroke="currentColor" stroke-width="1.5"/></svg></button></div>`;

function nodoAsistente(m) {
  const d = document.createElement("div");
  d.className = "msg msg-asistente";
  const datos = m.datos || {};
  const herr = (datos.herramientas || []).map((h) => `<div class="herramienta${h.ok ? "" : " error"}">${esc(nombreHerramienta(h.nombre))}${h.resumen ? ": " + esc(h.resumen) : ""}</div>`).join("");
  d.innerHTML = `${herr}<div class="prosa">${markdown(m.contenido || "")}</div>
${m.contenido ? ACCIONES_MSG : ""}`;
  for (const plan of datos.planes || []) d.append(nodoPlan(plan, m.id, datos));
  if (datos.resultado) d.append(nodoResultado(datos.resultado));
  return d;
}

function nombreHerramienta(n) {
  return { inspeccionar_carpeta: "Inventario del expediente", inspeccionar_documento: "Ficha del documento", extraer_texto: "Lectura del documento",
    seudonimizar: "Plan de seudonimización", estado_trabajos: "Estado de los trabajos", verificar_documento: "Auditoría del documento",
    tapar: "Datos para tapar", donde_esta: "Dónde están", guardar_copia: "Guardar en otra carpeta" }[n] || n;
}

// ------------------------------------------------------------------ resultados: componentes

const EN_MAC = /Mac/i.test(navigator.platform || navigator.userAgent);
const EXPLORADOR = EN_MAC ? "Finder" : "su carpeta";

function filaResultado(c) {
  // c: {id, original, nombre, ruta, estado}
  const nombre = c.nombre || (c.ruta || "").split(/[\\/]/).pop();
  const estado = c.estado === "sin_hallazgos" ? "Lista" : c.estado === "revision" ? "Revísala antes de usarla" : c.estado === "parcial" ? "Solo unas páginas" : ESTADOS[c.estado] || c.estado;
  return `<div class="resultado-doc">
    <span class="punto ${esc(c.estado)}" aria-hidden="true"></span>
    <div class="resultado-info"><b title="${esc(c.ruta || "")}">${esc(nombre)}</b><span class="nota">${esc(estado)} · original: ${esc(c.original || "")}</span></div>
    <div class="botones-fila">
      <button class="boton boton-chico" data-abrir="${esc(c.ruta)}">Abrir copia</button>
      ${c.id ? `<button class="boton boton-chico${c.estado === "revision" ? " aviso" : ""}" data-revisar="${c.id}" title="Ver la copia y tapar a mano lo que falte">Revisar</button>
      <button class="boton boton-chico" data-contexto="${c.id}" title="¿Se podría reconocer a la persona por la suma de datos indirectos?">Comprobar riesgo</button>` : ""}
      <button class="boton-texto mas-doc" data-menu-copia="${esc(c.ruta)}" data-doc="${c.id || ""}" data-nombre="${esc(c.original || nombre)}" aria-haspopup="menu" aria-label="Más opciones de la copia" title="Más: ver en su carpeta, guardar en otro sitio…">⋯</button>
    </div></div>`;
}

function bloqueCarpetas(carpetas, certificado) {
  if (!carpetas.length && !certificado) return "";
  return `<div class="resultado-donde">
    ${carpetas.map((c) => `<div class="donde-fila"><span class="nota">Guardados en</span> <code title="${esc(c)}">${esc(c)}</code> <button class="boton-texto" data-abrir="${esc(c)}">Abrir la carpeta</button></div>`).join("")}
    ${certificado ? `<div class="donde-fila"><span class="nota">Certificado de la seudonimización</span> <button class="boton-texto" data-abrir="${esc(certificado)}">Abrir</button> <button class="boton-texto" data-guardar-en="${esc(certificado)}">Guardar en…</button></div>` : ""}
  </div>`;
}

function nodoResultado(res) {
  // tarjeta «Listo» al terminar una seudonimización pedida desde el chat
  const d = document.createElement("div");
  d.className = "plan tarjeta-listo";
  const hechos = (res.documentos || []).filter((x) => x.copia);
  const fallos = (res.documentos || []).filter((x) => !x.copia);
  const rev = hechos.filter((x) => x.estado === "revision").length;
  d.innerHTML = `<h4>${hechos.length ? (rev ? `Listo · ${rev === 1 ? "una copia necesita" : rev + " copias necesitan"} revisión` : `Listo · ${hechos.length === 1 ? "documento seudonimizado" : hechos.length + " documentos seudonimizados"}`) : "No se ha podido generar ninguna copia"}</h4>
    ${hechos.map((x) => filaResultado({ id: x.id, original: x.original, ruta: x.copia, estado: x.estado })).join("")}
    ${fallos.length ? `<ul class="doc-motivos">${fallos.map((x) => `<li>${esc(x.original)}: ${esc(ESTADOS[x.estado] || x.estado)}${x.motivos && x.motivos.length ? " — " + esc(x.motivos[0]) : ""}</li>`).join("")}</ul>` : ""}
    ${bloqueCarpetas(res.carpeta ? [res.carpeta] : [], res.certificado)}
    ${res.aviso ? `<p class="aviso-campo">${esc(res.aviso)}</p>` : ""}
    ${hechos.length > 1 ? `<div class="plan-acciones"><button class="boton" data-guardar-en="${esc(hechos.map((x) => x.copia).join("\n"))}">Guardar todas en…</button></div>` : ""}`;
  return d;
}

function nodoUbicacion(plan) {
  const d = document.createElement("div");
  d.className = "plan tarjeta-listo";
  d.innerHTML = `<h4>Dónde ${plan.documentos.length === 1 ? "está" : "están"}</h4>
    ${plan.documentos.map((x) => filaResultado({ id: x.id, original: x.original, nombre: x.nombre, ruta: x.copia, estado: x.estado })).join("")}
    ${bloqueCarpetas(plan.carpetas || [], plan.certificado)}`;
  return d;
}

function nodoGuardar(plan, mid, datos) {
  const d = document.createElement("div");
  d.className = "plan";
  const n = plan.documentos.length;
  const titulo = `Guardar ${n === 1 ? "una copia" : n + " copias"} en ${plan.crear && !plan.estado ? "una carpeta nueva: " : ""}${plan.destino}`;
  if (plan.estado) {
    d.classList.add("cerrado");
    d.innerHTML = `<h4>${esc(titulo)}</h4><p class="resultado">${plan.estado === "confirmado" ? "Hecho: guardadas en esa carpeta. Las copias del expediente siguen también donde estaban." : "Descartado."}</p>
      ${plan.estado === "confirmado" ? `<div class="plan-acciones"><button class="boton-texto" data-abrir="${esc(plan.destino)}">Abrir la carpeta</button></div>` : ""}`;
    return d;
  }
  d.innerHTML = `<h4>${esc(titulo)}</h4>
    <ul class="plan-archivos">${plan.documentos.map((x) => `<li>${esc(x.nombre)}</li>`).join("")}</ul>
    <p class="nota">${plan.crear ? "Se crea la carpeta y se guarda dentro la copia seudonimizada." : "Se guarda la copia seudonimizada; si ya hay un archivo con ese nombre, no se sobrescribe."}</p>
    <div class="plan-acciones"><button class="boton boton-principal" data-confirmar>Guardar</button><button class="boton" data-descartar>Descartar</button></div>`;
  $("[data-confirmar]", d).onclick = async () => {
    try {
      await api("POST", "/api/guardar_en", { rutas: plan.documentos.map((x) => x.copia), destino: plan.destino, crear: !!plan.crear });
      plan.estado = "confirmado";
      await guardarPlanes(mid, datos);
      d.replaceWith(nodoGuardar(plan, mid, datos));
    } catch (e) { alerta(e.message); }
  };
  $("[data-descartar]", d).onclick = async () => { plan.estado = "descartado"; await guardarPlanes(mid, datos); d.replaceWith(nodoGuardar(plan, mid, datos)); };
  return d;
}

async function guardarEn(rutas) {
  const r = await elegir("carpeta_salida");
  if (!r[0]) return;
  const res = await api("POST", "/api/guardar_en", { rutas, destino: r[0] });
  avisoFlotante(`${res.copiados.length === 1 ? "Guardado" : res.copiados.length + " archivos guardados"} en ${res.carpeta}`);
}

// ------------------------------------------------------------------ riesgo por contexto (opcional)

const NIVELES = { bajo: "Riesgo bajo", medio: "Riesgo medio", alto: "Riesgo alto" };
const NIVEL_FRASE = {
  bajo: "Con lo que queda a la vista, difícilmente alguien reconocería a la persona.",
  medio: "Con lo que queda a la vista, alguien de su entorno podría llegar a reconocerla.",
  alto: "Con lo que queda a la vista, alguien de su entorno (compañeros, la empresa, vecinos) reconocería a la persona aunque no aparezca su nombre.",
};

async function riesgoContexto(aid) {
  const d = $("#dlg-contexto");
  const cuerpo = $("#contexto-cuerpo");
  const boton = $("#contexto-aplicar");
  boton.disabled = true;
  boton.textContent = "Aplicar";
  $("#contexto-nota").textContent = "";
  cuerpo.innerHTML = `<p class="cargando">Leyendo la copia con el modelo local… En un documento largo puede tardar un par de minutos.</p>`;
  if (!d.open) d.showModal();
  let r;
  try { r = await api("POST", `/api/proyectos/${E.proyecto.id}/contexto/${aid}/analizar`); }
  catch (e) { cuerpo.innerHTML = `<p class="aviso-campo">${esc(e.message)}</p>`; return; }
  const fila = (h, i) => `<div class="riesgo-fila${h.aplicada ? " aplicada" : ""}">
      <label class="interruptor-grande"><input type="checkbox" data-i="${i}"${h.aplicada || h.recomendado ? " checked" : ""}><span class="pista-int"></span></label>
      <div class="riesgo-texto">
        <div>${h.aplicada ? "Ya cambiado" : "Se ve"} <b class="riesgo-de">«${esc(h.texto)}»</b>${h.veces > 1 ? ` <span class="nota">(${h.veces} veces)</span>` : ""} <span class="nota">· ${esc(h.nombre_categoria.toLowerCase())}</span></div>
        <div class="riesgo-a">${h.aplicada ? "ahora pone" : "se cambiaría por"} <button type="button" class="riesgo-prop" data-e="${i}" title="Pulsa para escribir otra cosa">«<span data-txt="${i}">${esc(h.generalizado)}</span>»</button><input class="contexto-a" data-r="${i}" value="${esc(h.generalizado)}" hidden aria-label="Cómo queda"></div>
      </div></div>`;
  const huerfanas = (r.aplicadas || []).filter((g) => !r.hallazgos.some((h) => h.aplicada && (h.original || h.texto).toLowerCase() === g.texto.toLowerCase()));
  cuerpo.innerHTML = `<div class="contexto-nivel ${esc(r.nivel)}"><span class="semaforo" aria-hidden="true"></span><div><b>${NIVELES[r.nivel]}</b><p>${esc(NIVEL_FRASE[r.nivel] || r.explicacion)}</p></div></div>
    ${r.hallazgos.length ? `<p class="nota">Deja activado lo que quieras cambiar. Vienen activados los datos que delatan a la persona sin aportar nada al asunto; las fechas, los importes, el puesto y la salud los decides tú, porque pueden ser necesarios para el caso.</p>
      <div class="riesgo-lista">${r.hallazgos.map(fila).join("")}</div>` : `<p class="nota">No queda ningún dato indirecto que cambiar.</p>`}
    ${huerfanas.length ? `<h3>Cambiados antes en este expediente</h3><div class="riesgo-lista">${huerfanas.map((g) => `<div class="riesgo-fila aplicada"><label class="interruptor-grande"><input type="checkbox" data-ya="${esc(g.texto)}" checked><span class="pista-int"></span></label><div class="riesgo-texto"><div>«${esc(g.texto)}» → «${esc(g.reemplazo)}»</div></div></div>`).join("")}</div><p class="nota">Desactiva uno para volver a dejarlo como estaba.</p>` : ""}`;
  $$(".riesgo-prop", cuerpo).forEach((b) => (b.onclick = () => {
    const inp = $(`input[data-r="${b.dataset.e}"]`, cuerpo);
    b.hidden = true; inp.hidden = false; inp.focus(); inp.select();
    inp.onblur = () => { $(`[data-txt="${b.dataset.e}"]`, cuerpo).textContent = inp.value; inp.hidden = true; b.hidden = false; contar(); };
    inp.onkeydown = (ev) => { if (ev.key === "Enter") { ev.preventDefault(); inp.blur(); } };
  }));
  const contar = () => {
    const poner = r.hallazgos.filter((h, i) => !h.aplicada && $(`input[data-i="${i}"]`, cuerpo).checked).length;
    const quitar = r.hallazgos.filter((h, i) => h.aplicada && !$(`input[data-i="${i}"]`, cuerpo).checked).length + $$("input[data-ya]", cuerpo).filter((x) => !x.checked).length;
    const cambios = r.hallazgos.filter((h, i) => h.aplicada && $(`input[data-i="${i}"]`, cuerpo).checked && $(`input[data-r="${i}"]`, cuerpo).value !== h.generalizado).length;
    const total = poner + quitar + cambios;
    boton.disabled = !total;
    boton.textContent = total ? `Aplicar ${total === 1 ? "el cambio" : total + " cambios"}` : "Aplicar";
    $("#contexto-nota").textContent = total ? "La copia se actualiza al momento." : "";
  };
  cuerpo.oninput = contar;
  contar();
  boton.onclick = async () => {
    const poner = r.hallazgos.map((h, i) => ({ h, i })).filter(({ i }) => $(`input[data-i="${i}"]`, cuerpo).checked)
      .map(({ h, i }) => ({ texto: h.original || h.texto, reemplazo: $(`input[data-r="${i}"]`, cuerpo).value.trim(), categoria: h.categoria }))
      .filter((x) => x.reemplazo);
    const quitar = r.hallazgos.filter((h, i) => h.aplicada && !$(`input[data-i="${i}"]`, cuerpo).checked).map((h) => h.original || h.texto)
      .concat($$("input[data-ya]", cuerpo).filter((x) => !x.checked).map((x) => x.dataset.ya));
    try {
      const res = await api("POST", `/api/proyectos/${E.proyecto.id}/contexto/aplicar`, { archivo: aid, poner, quitar, conversacion: E.conversacion });
      d.close();
      if (!$("#mesa").hidden && MESA.actual?.id === aid) seguirTrabajoMesa(res.id, "Actualizando la copia…", { texto: "Copia actualizada con los cambios." });
      else { avisoFlotante("Actualizando la copia con los cambios…"); await refrescarOperaciones(); }
    } catch (e) { alerta(e.message); }
  };
}

function nodoTapar(plan, mid, datos) {
  // Plan «tapar»: datos que el usuario ha visto a la vista en una copia y quiere tapados
  const d = document.createElement("div");
  d.className = "plan";
  const n = plan.datos.length;
  const titulo = `Tapar ${n === 1 ? "un dato" : n + " datos"} en ${plan.nombres[0]}`;
  if (plan.estado) {
    d.classList.add("cerrado");
    d.innerHTML = `<h4>${esc(titulo)}</h4><p class="resultado">${plan.estado === "confirmado"
      ? "En marcha: la copia se está rehaciendo con esos datos tapados. El avance se ve en la lista de documentos." : "Descartado."}</p>`;
    return d;
  }
  d.innerHTML = `<h4>${esc(titulo)}</h4>
    <ul class="plan-archivos">${plan.datos.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <p class="nota">Se tapan en todo el documento${plan.pagina ? ` (también fuera de la página ${plan.pagina})` : ""}, dentro de las imágenes incluidas. El original no se toca.</p>
    <div class="plan-acciones">
      <button class="boton boton-principal" data-confirmar>Tapar</button>
      <button class="boton" data-descartar>Descartar</button>
    </div>`;
  $("[data-confirmar]", d).onclick = async () => {
    try {
      const r = await api("POST", `/api/proyectos/${E.proyecto.id}/tapar`, { archivo: plan.archivos[0], datos: plan.datos, tipo: plan.tipo, perfil: plan.perfil, conversacion: E.conversacion });
      plan.estado = "confirmado"; plan.trabajo = r.id;
      await guardarPlanes(mid, datos);
      d.replaceWith(nodoTapar(plan, mid, datos));
      E.trabajos[r.id] = r.estado;
      mostrarPestana("operaciones");
      await refrescarOperaciones();
    } catch (e) { alerta(e.message); }
  };
  $("[data-descartar]", d).onclick = async () => {
    plan.estado = "descartado";
    await guardarPlanes(mid, datos);
    d.replaceWith(nodoTapar(plan, mid, datos));
  };
  return d;
}

function nodoPlan(plan, mid, datos) {
  if (plan.accion === "herramienta") return nodoHerramienta(plan);
  if (plan.accion === "tapar") return nodoTapar(plan, mid, datos);
  if (plan.accion === "ubicacion") return nodoUbicacion(plan);
  if (plan.accion === "guardar") return nodoGuardar(plan, mid, datos);
  const d = document.createElement("div");
  d.className = "plan";
  const n = plan.archivos.length;
  const estado = plan.estado;   // confirmado | descartado | undefined
  const pags = plan.paginas && plan.paginas.length ? plan.paginas : null;
  const uni = plan.unidad || "página", unis = plan.unidades || "páginas";
  const textoPags = pags ? (pags.length === 1 ? `la ${uni} ${pags[0]}` : `las ${unis} ${pags.join(", ")}`) : "";
  const titulo = pags ? `${plan.solo_paginas ? "Seudonimizar solo" : "Repasar"} ${textoPags} de ${plan.nombres[0]}`
    : `Seudonimizar ${n} archivo${n === 1 ? "" : "s"}`;
  if (estado) {
    d.classList.add("cerrado");
    d.innerHTML = `<h4>${esc(pags ? titulo : `Seudonimización de ${n} archivo${n === 1 ? "" : "s"}`)}</h4>
      <p class="resultado">${estado === "confirmado" ? `En marcha${plan.perfil === "intensivo" ? " (revisión a fondo)" : ""}. El avance se ve en la lista de documentos; allí puedes cancelarlo. Los originales no se tocan.` : estado === "otro_proyecto" ? "Esto era del expediente de origen de la conversación. Si lo necesitas aquí, vuelve a pedirlo." : "Descartada."}</p>`;
    return d;
  }
  const intensivo = plan.perfil === "intensivo";
  d.innerHTML = `<h4>${esc(titulo)}</h4>
    ${pags ? `<fieldset class="plan-perfil plan-alcance">
        <label class="opcion"><input type="radio" name="alcance-${mid}" value="solo"${plan.solo_paginas ? " checked" : ""}> <span><b>Solo ${esc(textoPags)}.</b> La copia tendrá únicamente ${pags.length === 1 ? "esa " + uni : "esas " + unis}, seudonimizada${pags.length === 1 ? "" : "s"} y verificada${pags.length === 1 ? "" : "s"}.</span></label>
        <label class="opcion"><input type="radio" name="alcance-${mid}" value="completo"${plan.solo_paginas ? "" : " checked"}> <span><b>Documento completo.</b> Repasa ${esc(textoPags)} dentro del documento ya seudonimizado; la copia sale con todas las ${unis}.</span></label>
      </fieldset>`
      : `<ul class="plan-archivos">${plan.nombres.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`}
    <div class="plan-opciones">
      <label class="opcion"><input type="radio" name="perfil-${mid}" value="estandar"${intensivo ? "" : " checked"}> <span>Revisión normal</span></label>
      <label class="opcion"><input type="radio" name="perfil-${mid}" value="intensivo"${intensivo ? " checked" : ""}> <span>Revisión a fondo (más lenta)</span></label>
    </div>
    <p class="nota">Las copias se guardan ${E.proyecto?.guardar_efectivo === "carpeta" ? "en la carpeta elegida para este expediente" : "junto a los originales, en una carpeta «Seudonimizados»"}. Los originales no se tocan.</p>
    <div class="plan-acciones">
      <button class="boton boton-principal" data-confirmar>${pags ? "Confirmar" : `Seudonimizar ${n} archivo${n === 1 ? "" : "s"}`}</button>
      <button class="boton" data-descartar>Descartar</button>
    </div>`;
  $("[data-confirmar]", d).onclick = async () => {
    const perfil = $(`input[name="perfil-${mid}"]:checked`, d).value;
    try {
      const solo = pags ? ($(`input[name="alcance-${mid}"]:checked`, d) || {}).value === "solo" : false;
      const r = await api("POST", `/api/proyectos/${E.proyecto.id}/trabajos`, { archivos: plan.archivos, perfil, conversacion: E.conversacion, ...(pags ? { paginas: pags, solo_paginas: solo } : {}) });
      plan.estado = "confirmado"; plan.perfil = perfil; plan.trabajo = r.id; if (pags) plan.solo_paginas = solo;
      await guardarPlanes(mid, datos);
      d.replaceWith(nodoPlan(plan, mid, datos));
      E.trabajos[r.id] = r.estado;
      mostrarPestana("operaciones");
      await refrescarOperaciones();
    } catch (e) { alerta(e.message); }
  };
  $("[data-descartar]", d).onclick = async () => {
    plan.estado = "descartado";
    await guardarPlanes(mid, datos);
    d.replaceWith(nodoPlan(plan, mid, datos));
  };
  return d;
}

async function guardarPlanes(mid, datos) {
  if (mid) { try { await api("PATCH", `/api/mensajes/${mid}`, { datos }); } catch (e) { /* no crítico */ } }
}

async function enviar(texto) {
  texto = (texto || "").trim();
  if (!texto || E.enviando) return;
  if (!E.conversacion) {
    const c = await api("POST", `/api/proyectos/${E.proyecto.id}/conversaciones`);
    E.conversacion = c.id;
  }
  if (fondo() && /seudonim|anonim/i.test(texto) && !/intensiv|a fondo/i.test(texto)) texto += " (con verificación intensiva)";
  E.enviando = true;
  $("#enviar").disabled = true;
  const hilo = $("#hilo");
  if (hilo.querySelector(".vacio")) hilo.innerHTML = "";
  hilo.append(nodoUsuario(texto));
  const nodo = document.createElement("div");
  nodo.className = "msg msg-asistente";
  nodo.innerHTML = `<div class="herramientas"></div><div class="prosa cursor"></div>`;
  hilo.append(nodo);
  hilo.scrollTop = hilo.scrollHeight;
  let acumulado = "";
  const planes = [];
  try {
    const r = await fetch(E.conexion.base + `/api/conversaciones/${E.conversacion}/mensajes`, {
      method: "POST", headers: { "Content-Type": "application/json", "X-Seudonimo-Token": E.conexion.token },
      body: JSON.stringify({ texto, modelo: modeloActual() }),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `Error ${r.status}`);
    const lector = r.body.getReader();
    const dec = new TextDecoder();
    let resto = "";
    for (;;) {
      const { value, done } = await lector.read();
      if (done) break;
      resto += dec.decode(value, { stream: true });
      let i;
      while ((i = resto.indexOf("\n")) >= 0) {
        const linea = resto.slice(0, i); resto = resto.slice(i + 1);
        if (!linea.trim()) continue;
        const ev = JSON.parse(linea);
        if (ev.t === "texto") { acumulado += ev.v; $(".prosa", nodo).innerHTML = markdown(acumulado); }
        else if (ev.t === "herramienta") pintarHerramienta(nodo, ev);
        else if (ev.t === "plan") planes.push(ev);
        else if (ev.t === "fin") {
          $(".prosa", nodo).classList.remove("cursor");
          const datos = { herramientas: [], planes };
          for (const p of planes) {
            const tarjeta = nodoPlan(p, ev.mensaje, datos);
            nodo.append(tarjeta);
            // lo que pide el usuario se hace sin pedir confirmación: nada toca los originales y todo se puede cancelar o deshacer
            const b = $("[data-confirmar]", tarjeta);
            if (b) b.click();
          }
        }
        hilo.scrollTop = hilo.scrollHeight;
      }
    }
  } catch (e) {
    $(".prosa", nodo).innerHTML = markdown(acumulado + `\n\n*${e.message}*`);
  } finally {
    $(".prosa", nodo).classList.remove("cursor");
    if (acumulado.trim() && !$(".msg-acciones", nodo)) $(".prosa", nodo).insertAdjacentHTML("afterend", ACCIONES_MSG);
    E.enviando = false;
    $("#enviar").disabled = false;
    E.conversaciones[E.proyecto.id] = await api("GET", `/api/proyectos/${E.proyecto.id}/conversaciones`);
    const c = (E.conversaciones[E.proyecto.id] || []).find((x) => x.id === E.conversacion);
    if (c) $("#titulo-conversacion").textContent = c.titulo;
    pintarLateral();
  }
}

function pintarHerramienta(nodo, ev) {
  const cont = $(".herramientas", nodo);
  let el = $$(".herramienta", cont).find((x) => x.dataset.nombre === ev.nombre && x.classList.contains("trabajando"));
  if (!el) { el = document.createElement("div"); el.className = "herramienta"; el.dataset.nombre = ev.nombre; cont.append(el); }
  el.className = "herramienta" + (ev.estado === "inicio" ? " trabajando" : ev.estado === "error" ? " error" : "");
  el.textContent = nombreHerramienta(ev.nombre) + (ev.estado === "inicio" ? "…" : ev.resumen ? ": " + ev.resumen : "");
}

// Markdown mínimo y seguro (todo se escapa antes de dar formato)
function markdown(md) {
  const lineas = esc(md).split("\n");
  let html = "", lista = null, parrafo = [];
  const cerrarP = () => { if (parrafo.length) { html += `<p>${inline(parrafo.join("<br>"))}</p>`; parrafo = []; } };
  const cerrarL = () => { if (lista) { html += `</${lista}>`; lista = null; } };
  for (const l of lineas) {
    let m;
    if ((m = l.match(/^\s*[-*•]\s+(.*)/))) { cerrarP(); if (lista !== "ul") { cerrarL(); html += "<ul>"; lista = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { cerrarP(); if (lista !== "ol") { cerrarL(); html += "<ol>"; lista = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^#{1,4}\s+(.*)/))) { cerrarP(); cerrarL(); html += `<h4>${inline(m[1])}</h4>`; }
    else if ((m = l.match(/^&gt;\s?(.*)/))) { cerrarP(); cerrarL(); html += `<blockquote>${inline(m[1])}</blockquote>`; }
    else if (!l.trim()) { cerrarP(); cerrarL(); }
    else { cerrarL(); parrafo.push(l); }
  }
  cerrarP(); cerrarL();
  return html;
}
function inline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([A-Z_]+_\d{1,4}|LOGO O SELLO|CARA|TAPADO)\]/g, '<span class="tachon">[$1]</span>');
}

// ------------------------------------------------------------------ panel: archivos

function pintarArchivos() {
  // Una sola lista: cada documento con su estado y, si ya está hecho, «Abrir copia» y «⋯»
  const p = E.proyecto;
  if (!p) return;
  const el = $("#panel-archivos");
  const adm = p.archivos.filter((a) => a.admitido);
  const fuera = p.archivos.filter((a) => !a.admitido && !a.audio);
  const audios = p.archivos.filter((a) => a.audio);
  const R = E.resultados || { copias: [], carpetas: [], certificados: [] };
  const copia = Object.fromEntries((R.copias || []).map((c) => [c.id, c]));
  const vivos = Object.values(E.trabajos).filter(Boolean).filter((t) => (E.historial || []).some((h) => h.id === t.id));
  const activos = vivos.filter((t) => ["pendiente", "procesando"].includes(t.estado));
  const pend = pendientes();
  let html = "";
  html += activos.sort((a, b) => b.id.localeCompare(a.id)).map((t) => `<div class="trabajo en-curso">
      <div class="trabajo-cab"><b><i class="punto-vivo"></i> Seudonimizando ${t.docs.length === 1 ? "un documento" : t.docs.length + " documentos"} · ${Math.round(t.progreso * 100)} %</b><button class="boton-texto peligro" data-cancelar="${t.id}">Cancelar</button></div>
      <div class="progreso"><i style="width:${Math.round(t.progreso * 100)}%"></i></div><div class="trabajo-msg">${esc(t.mensaje)}</div></div>`).join("");
  if (!activos.length) html += htmlSugerencia();
  if (pend.length && !activos.length) html += `<button class="boton boton-principal boton-grande ancho" data-accion="seudonimizar-pendientes">Seudonimizar ${pend.length === 1 ? "el documento pendiente" : "los " + pend.length + " documentos pendientes"}</button>`;
  html += `<div class="docs-cab"><h3>Documentos${adm.length ? ` · ${adm.length}` : ""}</h3><span class="docs-cab-botones">${(adm.length || audios.length) && !activos.length ? `<button class="boton boton-chico" data-accion="herramientas" title="Resumen del juicio, ordenar y cronología, comparar dos versiones, rellenar plantillas, caso sintético…">Herramientas</button>` : ""}<button class="boton boton-chico" data-accion="menu-anadir" aria-haspopup="menu">+ Añadir</button></span></div>`;
  if (!adm.length) {
    html += `<div class="zona-soltar grande"><b>Arrastra aquí documentos o una carpeta</b><span>PDF, Word, Excel, PowerPoint, correos, imágenes… y grabaciones para transcribir. Los originales no se tocan.</span>
      <div class="plan-acciones centrado"><button class="boton boton-principal" data-accion="adjuntar-carpeta">Añadir una carpeta</button><button class="boton" data-accion="adjuntar-archivos">Añadir archivos</button></div></div>`;
  }
  const orden = { revision: 0, procesando: 1, en_cola: 2, error: 3, interrumpido: 3, nuevo: 4, cancelado: 4, parcial: 5, sin_hallazgos: 6 };
  html += adm.slice().sort((a, b) => (orden[a.estado] ?? 9) - (orden[b.estado] ?? 9) || a.rel.localeCompare(b.rel)).map((a) => {
    const c = copia[a.id];
    const estado = a.estado === "nuevo" ? "Pendiente" : a.estado === "revision" ? "Revísala antes de usarla" : a.estado === "parcial" ? "Copia de algunas páginas" : ESTADOS[a.estado] || a.estado;
    return `<div class="resultado-doc">
      <span class="punto ${esc(a.estado)}" aria-hidden="true"></span>
      <div class="resultado-info"><b title="${esc(a.rel)}">${esc(a.rel.split(/[\\/]/).pop())}</b><span class="nota">${esc(estado)}${a.motivo && !c ? " · " + esc(a.motivo) : ""}</span></div>
      ${c ? `<div class="botones-fila">
        <button class="boton boton-chico" data-abrir="${esc(c.ruta)}">Abrir copia</button>
        <button class="boton boton-chico${a.estado === "revision" ? " aviso" : ""}" data-revisar="${a.id}" title="Ver la copia y tapar a mano lo que falte">Revisar</button>
        <button class="boton boton-chico" data-contexto="${a.id}" title="¿Se podría reconocer a la persona por la suma de datos indirectos?">Comprobar riesgo</button>
        <button class="boton-texto mas-doc" data-menu-copia="${esc(c.ruta)}" data-doc="${a.id}" data-nombre="${esc(a.rel.split(/[\\/]/).pop())}" aria-haspopup="menu" aria-label="Más opciones de la copia" title="Más: ver en su carpeta, guardar en otro sitio…">⋯</button></div>` : ""}
    </div>`;
  }).join("");
  if (audios.length) html += pintarGrabaciones(audios);
  if (fuera.length) html += `<details class="plegable"><summary>${fuera.length === 1 ? "Un archivo no se puede tratar" : fuera.length + " archivos no se pueden tratar"}</summary>
    ${fuera.map((a) => `<div class="archivo"><span class="nombre">${esc(a.rel)}</span><span class="chip no_admitido">No admitido</span>${a.motivo ? `<span class="motivo">${esc(a.motivo)}</span>` : ""}</div>`).join("")}</details>`;
  // dónde están las copias
  if ((R.copias || []).length) {
    const donde = p.guardar_efectivo === "carpeta" ? "en la carpeta que elegiste" : "junto a los originales, en «Seudonimizados»";
    html += `<div class="pie-docs"><p class="nota">Las copias se guardan ${donde}.</p>
      <div class="plan-acciones">${(R.carpetas || []).slice(0, 3).map((c) => `<button class="boton-texto" data-abrir="${esc(c)}" title="${esc(c)}">Abrir ${R.carpetas.length > 1 ? "«" + esc(c.split(/[\\/]/).slice(-2, -1)[0] || c) + "»" : "la carpeta"}</button>`).join("")}
        ${R.copias.length > 1 ? `<button class="boton-texto" data-guardar-en="${esc(R.copias.map((c) => c.ruta).join("\n"))}">Guardar todas en…</button>` : ""}
        ${(R.certificados || []).length ? `<button class="boton-texto" data-abrir="${esc(R.certificados[0].ruta)}" title="Certificado de la última seudonimización">Certificado</button>` : ""}</div></div>`;
  }
  if (p.vigilar) html += `<p class="nota vigilada">Carpeta vigilada: lo que llegue a las carpetas del expediente se seudonimiza solo.</p>`;
  if (p.carpetas.length) html += `<details class="plegable"><summary>Carpetas y archivos del expediente</summary>
    ${p.carpetas.map((c) => `<div class="carpeta"><span>${esc(c.ruta)}</span><button class="boton-texto" data-quitar-carpeta="${c.id}" title="Quitar del expediente (no borra nada del disco)">Quitar</button></div>`).join("")}
    <button class="boton-texto" data-accion="actualizar-carpetas" title="Volver a leer las carpetas">Volver a leer las carpetas</button></details>`;
  html += detalleTecnico(activos);
  el.innerHTML = html;
  pintarGuia(el, { adm: adm.length, pend: pend.length, activos: activos.length, hechos: (R.copias || []).length });
}

// Tres globos la primera vez: qué hacer ahora. Desaparecen al pulsar «Entendido» en el último.
function guiaVista() { try { return !!localStorage.getItem("seudonimo.guia"); } catch (e) { return true; } }
function pintarGuia(el, n) {
  if (guiaVista() || !E.proyecto) return;
  const paso = !n.adm ? 1 : (n.pend || n.activos) && !n.hechos ? 2 : n.hechos ? 3 : 0;
  if (!paso) return;
  const textos = {
    1: ["Paso 1 de 3", "Arrastra aquí los documentos del asunto, o pulsa «+ Añadir». Los originales nunca se tocan."],
    2: ["Paso 2 de 3", n.activos ? "Ya está trabajando. Al terminar, cada documento tendrá su copia sin datos." : "Pulsa «Seudonimizar». Tarda un rato y puedes seguir usando el ordenador."],
    3: ["Paso 3 de 3", "«Abrir copia» abre el documento sin datos. Si ves algo sin tapar, pulsa «Revisar», haz doble clic encima y «Tapar». Y en el chat puedes pedir lo que quieras con tus palabras."],
  }[paso];
  el.insertAdjacentHTML("afterbegin", `<div class="globo"><b>${textos[0]}</b><p>${textos[1]}</p>${paso === 3 ? `<button class="boton boton-chico" data-accion="guia-vista">Entendido</button>` : `<button class="boton-texto boton-chico" data-accion="guia-vista">No mostrar más</button>`}</div>`);
}

async function expedienteDesde(rutas) {
  // Sin expediente abierto: se propone uno con el nombre de la carpeta (o del primer archivo)
  if (!rutas.length) return;
  const nombre = rutas[0].replace(/[\\/]+$/, "").split(/[\\/]/).pop().replace(/\.[^.]+$/, "");
  E.rutasPendientes = rutas;
  abrirDialogoProyecto(false);
  $("#form-proyecto").nombre.value = nombre;
  $("#form-proyecto").nombre.select();
}

async function anadirRutas(rutas) {
  if (!rutas.length) return;
  try {
    await api("POST", `/api/proyectos/${E.proyecto.id}/carpetas`, { rutas });
    E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`);
    pintarArchivos();
    if ($("#hilo .vacio")) pintarVacioProyecto();
  } catch (e) { alerta(e.message); }
}

// ------------------------------------------------------------------ panel: operaciones

async function refrescarOperaciones() {
  if (!E.proyecto) return;
  const r = await api("GET", `/api/proyectos/${E.proyecto.id}/trabajos`);
  try { E.resultados = await api("GET", `/api/proyectos/${E.proyecto.id}/resultados`); } catch (e) { E.resultados = null; }
  E.historial = r.historial;
  for (const t of r.activos) E.trabajos[t.id] = t;
  // los trabajos vivos de este proyecto, con su detalle
  const vivos = r.historial.filter((h) => ["en_cola", "procesando", "pendiente"].includes(h.estado) || E.trabajos[h.id]);
  for (const h of vivos) {
    try { E.trabajos[h.id] = await api("GET", `/api/trabajos/${h.id}`); } catch (e) { /* de una sesión anterior */ }
  }
  const hayActivos = Object.values(E.trabajos).some((t) => t && ["pendiente", "procesando"].includes(t.estado));
  if (hayActivos) { try { E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`); } catch (e) { /* sigue */ } }
  pintarArchivos();
  clearTimeout(E.sondeo);
  if (hayActivos) E.sondeo = setTimeout(async () => {
    const antes = Object.values(E.trabajos).filter((t) => t && ["pendiente", "procesando"].includes(t.estado)).length;
    await refrescarOperaciones();
    const despues = Object.values(E.trabajos).filter((t) => t && ["pendiente", "procesando"].includes(t.estado)).length;
    if (despues < antes) {            // algún trabajo ha terminado
      E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`);
      pintarArchivos();
      // la tarjeta «Listo» llega como mensaje a la conversación desde la que se pidió
      if (E.conversacion && !E.enviando) await abrirConversacion(E.conversacion);
      avisoFlotante("Seudonimización terminada: «Abrir copia» en la lista de documentos.");
    }
  }, 2000);
}

function certificadoDe(tid) {
  return ((E.historial || []).find((h) => h.id === tid) || {}).certificado || null;
}

function pistaDoc(d) {
  return (d.pasadas || []).map((p) => {
    if (p.tipo === "deteccion") return `<span class="paso${p.nuevos ? " nuevos" : ""}" title="Detección ${p.n}: ${p.nuevos} dato(s) nuevo(s)">D${p.n}</span>`;
    const cls = p.restos || p.incidencias_graves ? "restos" : p.nuevos || p.caras ? "nuevos" : "limpio";
    return `<span class="paso ${cls}" title="Verificación ${p.ciclo} (método ${p.metodo}): ${p.nuevos} nuevo(s), ${p.restos} resto(s), ${p.incidencias_graves} incidencia(s) grave(s)${p.caras ? `, ${p.caras} cara(s) aún visible(s), se tapan en el ciclo siguiente` : ""}">V${p.ciclo}</span>`;
  }).join("");
}

function detalleTecnico(activos) {
  const terminados = (E.historial || []).filter((h) => !activos.some((v) => v.id === h.id));
  if (!terminados.length) return "";
  return `<details class="tecnico plegable"><summary>Detalle técnico de cada seudonimización</summary>` + terminados.map((h) => {
    const t = E.trabajos[h.id];
    return `<div class="trabajo">
      <div class="trabajo-cab"><b>${esc(new Date((h.terminado || h.creado) * 1000).toLocaleString("es-ES"))} · revisión ${h.perfil === "intensivo" ? "a fondo" : "normal"}</b>${h.certificado ? `<button class="boton-texto" data-abrir="${esc(h.certificado)}">Certificado</button>` : ""}</div>
      ${h.resumen ? `<p class="nota">${h.resumen.recuento.sin_hallazgos} listos · ${h.resumen.recuento.revision} para revisar · ${h.resumen.recuento.error} con error</p>` : `<p class="nota">${esc(ESTADOS[h.estado] || h.estado)}</p>`}
      ${t && t.docs ? t.docs.map((d) => `<div class="doc"><div class="doc-cab"><span>${esc(d.rel)}${d.paginas && d.paginas.length ? ` <span class="nota">· ${d.solo_paginas ? "solo" : "repaso de"} ${d.paginas.join(", ")}</span>` : ""}</span><span class="chip ${esc(d.estado)}">${esc(ESTADOS[d.estado] || d.estado)}</span></div>
        <div class="pista">${pistaDoc(d)}</div>${d.motivos && d.motivos.length ? `<ul class="doc-motivos">${d.motivos.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : ""}</div>`).join("") : ""}
    </div>`;
  }).join("") + `<p class="leyenda">D = lectura del documento · V = comprobación de la copia. Dorado: encontró datos nuevos; verde: limpia; ámbar: quedan restos.</p></details>`;
}

function menuCopia(boton) {
  const d = boton.dataset;
  const aid = +d.doc || null;
  abrirMenu(boton, [
    { texto: EN_MAC ? "Ver en el Finder" : "Ver en su carpeta", accion: () => api("POST", "/api/mostrar", { ruta: d.menuCopia }) },
    { texto: "Guardar una copia en… (Escritorio, USB, otra carpeta)", accion: () => guardarEn([d.menuCopia]) },
    ...(aid ? [
      { texto: "Pedirle algo al asistente sobre este documento…", accion: () => rellenar(`En «${d.nombre}», `) },
    ] : []),
  ]);
}

function menuExpediente(boton) {
  const p = E.proyecto;
  const hayCopias = (E.resultados?.copias || []).length > 0;
  abrirMenu(boton, [
    { texto: "Ajustes del expediente", accion: () => abrirDialogoProyecto(true) },
    ...(hayCopias ? [{ texto: "Revisar las copias", accion: () => abrirMesa() }] : []),
    ...(hayCopias ? [{ texto: "Copiar las copias para otra IA", accion: copiarParaIA }] : []),
    ...(p.archivos.some((a) => a.admitido) ? [{ texto: "Crear un caso sintético (sin datos que identifiquen)…", accion: abrirSintetico }] : []),
    { texto: "Volver a poner los nombres en una respuesta de otra IA…", accion: abrirNombres },
    ...(p.tabla === "cifrada" ? [{ texto: "Exportar la lista de nombres y etiquetas…", accion: () => accion("exportar-tabla") }] : []),
    { texto: "Empezar una conversación nueva", accion: nuevaConversacion },
    ...((E.conversaciones[p.id] || []).length > 1 ? [{ texto: "Conversaciones anteriores…", accion: () => menuConversaciones(boton) }] : []),
  ]);
}

function menuConversaciones(boton) {
  const convs = (E.conversaciones[E.proyecto.id] || []).slice(0, 12);
  abrirMenu(boton, convs.map((c) => ({
    texto: `${c.id === E.conversacion ? "● " : ""}${c.titulo}`,
    accion: () => abrirConversacion(c.id),
  })).concat([{ texto: "Gestionar la conversación actual…", accion: () => menuConversacion(boton, E.conversacion) }]));
}

function menuAjustes(boton) {
  abrirMenu(boton, [
    { texto: "Modelos y dictado", accion: abrirModelos },
    { texto: "Comprobar este ordenador", accion: verEquipo },
    { texto: "Listas del despacho (nunca / siempre tapar)", accion: abrirListas },
    { texto: "Buscar en todos los expedientes…", accion: ajustesBusqueda },
    { texto: "Novedades y expediente de ejemplo", accion: () => mostrarNovedades(true) },
    { texto: `Apariencia: ${TEMAS[temaGuardado()].toLowerCase()}…`, accion: () => menuApariencia(boton) },
    ...(E.proyecto ? [{ texto: "Ajustes de este expediente", accion: () => abrirDialogoProyecto(true) }] : []),
    { texto: "Buscar actualizaciones", accion: acercaDe },
  ]);
}

function rellenar(texto) {
  const e = $("#entrada");
  if ($("#redactor").hidden) return;
  e.value = texto;
  e.dispatchEvent(new Event("input"));
  e.focus();
  e.setSelectionRange(e.value.length, e.value.length);
}

// ------------------------------------------------------------------ lista de datos tapados (dentro de la revisión)

function pintarRevision(el = $("#mesa-datos")) {
  const r = MESA.registro;
  if (!E.proyecto || !r) return;
  const grupos = {};
  for (const e of r.entidades) (grupos[e.tipo] = grupos[e.tipo] || []).push(e);
  const tipos = Object.keys(r.etiquetas);
  el.innerHTML = `<div class="mesa-datos-cab"><h3>Datos tapados</h3><button type="button" class="boton-texto" id="mesa-datos-cerrar" aria-label="Ocultar">✕</button></div>
    <p class="nota">Todo lo que se tapa en este expediente. Lo que apuntes aquí se tapa en esta copia ahora y en las demás cuando se actualicen.</p>
    <form class="form-anadir">
      <input name="texto" placeholder="Dato que se ha escapado" required>
      <button class="boton">Tapar</button>
      <select name="tipo" aria-label="Qué es">${tipos.map((t) => `<option value="${t}"${t === "PERSONA" ? " selected" : ""}>${esc(r.etiquetas[t])}</option>`).join("")}</select>
    </form>
    <input class="filtro-datos" type="search" placeholder="Buscar un dato o una etiqueta">
    ${r.entidades.length ? "" : `<p class="nota">Todavía no hay datos detectados en este expediente.</p>`}
    <div class="grupos-datos">${Object.entries(grupos).map(([tipo, ents]) => `<div class="grupo-tipo"><h3>${esc(r.etiquetas[tipo] || tipo)} · ${ents.filter((e) => e.activo).length}</h3>
      ${ents.map((e) => {
        const visible = !e.activo || e.conservado || e.en_lista;
        return `<div class="entidad${visible ? " inactiva" : ""}" data-buscar="${esc((e.marcador + " " + etiquetaMarca(e.marcador) + " " + e.formas.join(" ")).toLowerCase())}">
        <span class="tachon${visible ? " descartado" : ""}" title="En el archivo: ${esc(e.marcador)}">${esc(etiquetaMarca(e.marcador))}</span>
        <span class="formas">${e.formas.map(esc).join(" · ")}</span>
        ${e.zona ? `<span class="nota" title="Para destaparlo, pulsa ✕ sobre la zona en la página">tapado a mano</span>` : !e.activo ? `<button class="boton-texto" data-reactivar-ent="${e.id}">Volver a tapar</button>` : (e.conservado || e.en_lista) ? `<span></span>` : `<button class="boton-texto" data-descartar-ent="${e.id}" title="No es un dato personal">Dejar a la vista</button>`}
        <span class="meta">${e.conservado ? "a la vista por el tipo de asunto · " : ""}${e.en_lista ? "en la lista «Nunca tapar» · " : ""}${e.docs.length} documento${e.docs.length === 1 ? "" : "s"} · ${esc(e.origenes.join(", "))}${e.ambigua ? " · ambigua: revisa si es la misma persona" : ""}</span>
      </div>`; }).join("")}</div>`).join("")}</div>`;
  $("#mesa-datos-cerrar", el).onclick = () => alternarDatosMesa(false);
  $(".form-anadir", el).onsubmit = async (ev) => {
    ev.preventDefault();
    if (MESA.trabajo) return;
    const f = new FormData(ev.target);
    try {
      const r2 = await api("POST", `/api/proyectos/${E.proyecto.id}/registro`, { texto: f.get("texto"), tipo: f.get("tipo"), rehacer: MESA.actual?.id, conversacion: E.conversacion });
      await cargarRegistroMesa();
      const marca = r2.nuevas?.[0]?.marcador;
      if (r2.trabajo) seguirTrabajoMesa(r2.trabajo, "Tapando…", marca ? { texto: `Tapado como «${etiquetaMarca(marca)}».`, etiqueta: "Deshacer", accion: () => deshacerTapado(marca) } : { texto: "Ese dato ya estaba en la lista." });
    } catch (e) { alerta(e.message); }
  };
  const filtro = $(".filtro-datos", el);
  if (filtro) filtro.oninput = () => {
    const q = filtro.value.trim().toLowerCase();
    $$(".entidad", el).forEach((n) => (n.hidden = q && !n.dataset.buscar.includes(q)));
  };
}

function alternarDatosMesa(abrir) {
  MESA.datosAbiertos = abrir === undefined ? !MESA.datosAbiertos : abrir;
  $("#mesa").classList.toggle("con-datos", MESA.datosAbiertos);
  try { localStorage.setItem("seudonimo.datosMesa", MESA.datosAbiertos ? "1" : ""); } catch (e) { /* sin almacenamiento */ }
}

// ------------------------------------------------------------------ diálogos

function alerta(texto, titulo = "No se ha podido hacer") {
  return confirmar(titulo, texto, "Entendido", true);
}

function confirmar(titulo, texto, si = "Aceptar", soloAceptar = false) {
  const d = $("#dlg-confirmar");
  $("#confirmar-titulo").textContent = titulo;
  $("#confirmar-texto").textContent = texto;
  $("#confirmar-si").textContent = si;
  $("button[value=no]", d).hidden = soloAceptar;
  d.showModal();
  return new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "si"), { once: true }));
}

let PLANTILLAS = null;

async function prepararPlantillas(f, p) {
  if (!PLANTILLAS) PLANTILLAS = await api("GET", "/api/plantillas");
  const sel = f.plantilla;
  sel.innerHTML = PLANTILLAS.plantillas.map((x) => `<option value="${x.id}">${esc(x.nombre)}</option>`).join("");
  sel.value = p.plantilla || "general";
  const marcar = (lista) => {
    $("#conservar-tipos").innerHTML = Object.entries(PLANTILLAS.etiquetas).map(([k, v]) =>
      `<label class="opcion"><input type="checkbox" value="${k}"${lista.includes(k) ? " checked" : ""}> <span>${esc(v)}</span></label>`).join("");
    resumir();
  };
  const resumir = () => {
    const n = $$("#conservar-tipos input:checked").map((x) => PLANTILLAS.etiquetas[x.value]);
    $("#conservar-resumen").textContent = n.length ? `· a la vista: ${n.join(", ")}` : "· se tapa todo";
  };
  const desc = () => { $("#plantilla-desc").textContent = (PLANTILLAS.plantillas.find((x) => x.id === sel.value) || {}).descripcion || ""; };
  sel.onchange = () => { marcar((PLANTILLAS.plantillas.find((x) => x.id === sel.value) || {}).conservar || []); desc(); };
  $("#conservar-tipos").onchange = resumir;
  marcar(Array.isArray(p.conservar) ? p.conservar : (() => { try { return JSON.parse(p.conservar || "[]"); } catch (e) { return []; } })());
  desc();
}

function abrirDialogoProyecto(editar) {
  const d = $("#dlg-proyecto");
  const f = $("#form-proyecto");
  d.className = "dialogo " + (editar ? "edicion" : "alta");
  $("#dlg-proyecto-titulo").textContent = editar ? "Ajustes del expediente" : "Nuevo expediente";
  $("#guardar-proyecto").textContent = editar ? "Guardar" : "Crear expediente";
  $("#mas-opciones").open = !!editar;
  const sel = $("#proyecto-modelo");
  const nombres = E.modelos.map((m) => m.nombre);
  const actual = editar ? E.proyecto.modelo : E.modeloDefecto;
  if (actual && !nombres.includes(actual)) nombres.unshift(actual);
  sel.innerHTML = nombres.map((n) => `<option${n === actual ? " selected" : ""}>${esc(n)}</option>`).join("");
  const p = editar ? E.proyecto : { nombre: "", perfil: "estandar", tabla: "cifrada", salida: "", instrucciones: "", logos: 1, plantilla: "general", conservar: [] };
  prepararPlantillas(f, p);
  f.nombre.value = p.nombre;
  f.perfil.value = p.perfil;
  f.tabla.value = p.tabla;
  f.salida.value = editar ? (p.salida || "") : "";
  f.guardar.value = editar ? (p.guardar_efectivo || "junto") : "junto";
  f.instrucciones.value = p.instrucciones || "";
  f.logos.checked = !!p.logos;
  f.vigilar.checked = !!p.vigilar;
  f.temporal.checked = false;
  $("#aviso-salida").hidden = !(editar && p.salida_sincronizada);
  d.showModal();
  d.onclose = async () => {
    if (d.returnValue !== "aceptar") { E.rutasPendientes = null; return; }
    const datos = { nombre: f.nombre.value.trim(), modelo: sel.value, perfil: f.perfil.value, tabla: f.tabla.value,
      plantilla: f.plantilla.value, conservar: $$("#conservar-tipos input:checked").map((x) => x.value),
      guardar: f.guardar.value, salida: f.guardar.value === "carpeta" ? (f.salida.value || null) : null };
    if (datos.guardar === "carpeta" && !datos.salida) { alerta("Elige la carpeta donde quieres guardar las copias, o marca «Junto a los originales».", "Falta la carpeta"); return; }
    if (!editar && E.rutasPendientes) datos.rutas = E.rutasPendientes;
    try {
      if (editar) {
        if (E.proyecto.tabla === "cifrada" && datos.tabla === "sin_tabla") {
          const ok = await confirmar("Dejar de guardar la clave", "Se destruirá la clave de este expediente: ya no se podrán volver a poner los nombres en las copias generadas ni en las respuestas de otra IA.", "Destruir la clave");
          if (!ok) return;
        }
        Object.assign(datos, { instrucciones: f.instrucciones.value, logos: f.logos.checked ? 1 : 0, vigilar: f.vigilar.checked });
        await api("PATCH", `/api/proyectos/${E.proyecto.id}`, datos);
        await refrescarProyectos();
        await abrirProyecto(E.proyecto.id, E.conversacion);
      } else {
        datos.temporal = f.temporal.checked;
        const rutas = datos.rutas; delete datos.rutas;
        E.rutasPendientes = null;
        const nuevo = await api("POST", "/api/proyectos", datos);
        await refrescarProyectos();
        await abrirProyecto(nuevo.id);
        if (rutas && rutas.length) await anadirRutas(rutas);
      }
    } catch (e) { alerta(e.message); }
  };
}

async function abrirModelos() {
  await refrescarModelos();
  pintarModelos();
  api("GET", "/api/voz").then(pintarVoz).catch(() => {});
  $("#dlg-modelos").showModal();
  const vigilar = async () => {
    if (!$("#dlg-modelos").open) return;
    const activas = Object.values(E.catalogo?.descargas || {}).some((d) => d.fase === "trabajando");
    if (activas) { await refrescarModelos(); pintarModelos(); }
    setTimeout(vigilar, 1500);
  };
  vigilar();
}

function capacidades(caps) {
  const n = { completion: "texto", tools: "herramientas", vision: "imágenes", thinking: "razonamiento", audio: "audio", embedding: "vectores" };
  return `<div class="capacidades">${(caps || []).map((c) => `<span class="chip">${esc(n[c] || c)}</span>`).join("")}</div>`;
}

function pintarModelos() {
  const c = E.catalogo || {};
  const gb = (b) => (b / 1e9).toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " GB";
  const q = E.equipo;
  const tuyo = q ? `<p class="equipo-modelos">${semaforo(q.nivel)}Tu ordenador: ${q.memoria_gb == null ? "" : `${Math.round(q.memoria_gb)} GB de memoria · `}${String(q.espacio_libre_gb).replace(".", ",")} GB libres · ${esc(q.procesador)}. <button type="button" class="boton-texto" data-accion="ver-equipo">Ver detalles</button></p>` : "";
  $("#ollama-estado").innerHTML = (c.error ? `<p class="aviso-campo" style="margin:0 0 10px">${esc(c.error)}</p>` : "") + (tuyo || (c.error ? "" : `<p class="nota">Espacio libre: ${String(c.espacio_libre_gb ?? "?").replace(".", ",")} GB.</p>`));
  $("#modelos-instalados").innerHTML = E.modelos.length ? E.modelos.map((m) => `<div class="modelo">
      <span><b>${esc(m.nombre)}</b>${m.nombre === E.modeloDefecto ? ' <span class="chip sin_hallazgos">por defecto</span>' : ""} <span class="nota">${gb(m.tamano)} · ${esc(m.parametros || "")} · ${esc(m.cuantizacion || "")}</span></span>
      <span class="botones">
        ${m.nombre === E.modeloDefecto ? "" : `<button type="button" class="boton-texto" data-defecto="${esc(m.nombre)}">Usar por defecto</button>`}
        <button type="button" class="boton-texto" data-licencia="${esc(m.nombre)}">Licencia</button>
        <button type="button" class="boton-texto peligro" data-borrar-modelo="${esc(m.nombre)}">Borrar</button>
      </span>
      ${capacidades(m.capacidades)}
    </div>`).join("") : `<p class="nota">Ninguno todavía.</p>`;
  const desc = c.descargas || {};
  $("#modelos-catalogo").innerHTML = (c.catalogo || []).filter((m) => !m.instalado || desc[m.nombre]?.fase === "trabajando").map((m) => {
    const d = desc[m.nombre];
    return `<div class="modelo">
      <span><b>${esc(m.nombre)}</b>${m.recomendado ? ' <span class="chip en_cola">recomendado</span>' : ""}</span>
      <span class="botones">${d && d.fase === "trabajando" ? `<span class="nota">${Math.round(d.progreso * 100)} %</span>` : `<button type="button" class="boton" data-descargar="${esc(m.nombre)}">Descargar</button>`}</span>
      <span class="desc">${esc(m.descripcion)} Memoria recomendada: ${m.memoria} GB.${d && d.fase !== "trabajando" && d.error ? ` <b style="color:var(--rojo)">${esc(d.error)}</b>` : ""}${d && d.fase === "trabajando" ? ` ${esc(d.mensaje)}` : ""}</span>
    </div>`;
  }).join("") || `<p class="nota">Tienes todos los del catálogo.</p>`;
}

async function verLicencia(nombre) {
  try {
    const f = await api("GET", `/api/modelos/ficha?nombre=${encodeURIComponent(nombre)}`);
    $("#licencia-titulo").textContent = `Licencia de ${nombre}`;
    $("#licencia-texto").textContent = f.licencia || "El modelo no declara licencia en su ficha. Consúltala en ollama.com antes de usarlo profesionalmente.";
    $("#dlg-licencia").showModal();
  } catch (e) { alerta(e.message); }
}

function mostrarPestana() {
  // ya no hay pestañas: la lista de documentos lo enseña todo (en pantallas estrechas, se abre)
  $("#app").classList.remove("sin-panel");
  return refrescarOperaciones();
}

// ------------------------------------------------------------------ dictado por voz
// Se graba en la ventana, se convierte a WAV mono de 16 kHz y lo transcribe Whisper en este
// ordenador. El texto se escribe en la caja de mensaje para revisarlo antes de enviarlo.

const DICTADO = { estado: "parado", flujo: null, ctx: null, nodo: null, trozos: [], tasa: 48000, t0: 0, reloj: null };
const MAX_DICTADO = 180;

async function alternarDictado() {
  if (DICTADO.estado === "grabando") return pararDictado();
  if (DICTADO.estado !== "parado") return;
  const v = await api("GET", "/api/voz");
  if (!v.binario) return alerta("Esta instalación no incluye el programa de dictado.", "Dictado no disponible");
  if (!v.listo) {
    const m = v.modelos.find((x) => x.nombre === v.activo) || v.modelos[0];
    if (v.descarga.fase === "trabajando") return alerta(`Se está descargando el modelo de voz (${Math.round(v.descarga.progreso * 100)} %). Prueba en un momento.`, "Un momento");
    const ok = await confirmar("Activar el dictado",
      `Para dictar hace falta el modelo de voz «${m.nombre}» (${m.mb} MB). Se descarga una sola vez y después todo funciona sin internet: tu voz nunca sale de este ordenador.`, "Descargar");
    if (!ok) return;
    await api("POST", "/api/voz/descargar", { nombre: m.nombre });
    seguirDescargaVoz();
    return;
  }
  try {
    DICTADO.flujo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    return alerta("No tengo permiso para usar el micrófono, o no hay ninguno conectado. En Mac: Ajustes del Sistema > Privacidad y seguridad > Micrófono, y activa Seudónimo.", "Micrófono no disponible");
  }
  const Ctx = window.AudioContext || window.webkitAudioContext;
  DICTADO.ctx = new Ctx();
  DICTADO.tasa = DICTADO.ctx.sampleRate;
  const fuente = DICTADO.ctx.createMediaStreamSource(DICTADO.flujo);
  DICTADO.nodo = DICTADO.ctx.createScriptProcessor(4096, 1, 1);
  DICTADO.trozos = [];
  DICTADO.nodo.onaudioprocess = (ev) => {
    const datos = ev.inputBuffer.getChannelData(0);
    DICTADO.trozos.push(new Float32Array(datos));
    let pico = 0;
    for (let i = 0; i < datos.length; i += 64) pico = Math.max(pico, Math.abs(datos[i]));
    $("#dictar").style.setProperty("--nivel", Math.min(1, pico * 4).toFixed(2));
  };
  fuente.connect(DICTADO.nodo);
  DICTADO.nodo.connect(DICTADO.ctx.destination);
  DICTADO.estado = "grabando";
  DICTADO.t0 = Date.now();
  pintarDictado();
  DICTADO.reloj = setInterval(() => {
    const s = Math.round((Date.now() - DICTADO.t0) / 1000);
    if (s >= MAX_DICTADO) pararDictado();
    else pintarDictado();
  }, 500);
}

function cancelarDictado() {
  if (DICTADO.estado !== "grabando") return;
  limpiarGrabacion();
  DICTADO.estado = "parado";
  pintarDictado();
}

function limpiarGrabacion() {
  clearInterval(DICTADO.reloj);
  try { DICTADO.nodo && DICTADO.nodo.disconnect(); } catch (e) { /* ya */ }
  try { DICTADO.flujo && DICTADO.flujo.getTracks().forEach((t) => t.stop()); } catch (e) { /* ya */ }
  try { DICTADO.ctx && DICTADO.ctx.close(); } catch (e) { /* ya */ }
  $("#dictar").style.removeProperty("--nivel");
}

async function pararDictado() {
  limpiarGrabacion();
  DICTADO.estado = "transcribiendo";
  pintarDictado();
  try {
    const wav = aWav(DICTADO.trozos, DICTADO.tasa);
    DICTADO.trozos = [];
    const r = await fetch(E.conexion.base + "/api/voz/transcribir", {
      method: "POST", headers: { "Content-Type": "audio/wav", "X-Seudonimo-Token": E.conexion.token }, body: wav,
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "No se ha podido transcribir.");
    if (d.texto) {
      const e = $("#entrada");
      e.value = (e.value.trim() ? e.value.trim() + " " : "") + d.texto;
      e.dispatchEvent(new Event("input"));
      e.focus();
    } else {
      alerta("No he entendido nada en la grabación. Comprueba el micrófono y vuelve a probar.", "Sin texto");
    }
  } catch (e) {
    alerta(e.message);
  } finally {
    DICTADO.estado = "parado";
    pintarDictado();
  }
}

function pintarDictado() {
  const b = $("#dictar");
  const s = Math.round((Date.now() - DICTADO.t0) / 1000);
  b.classList.toggle("grabando", DICTADO.estado === "grabando");
  b.disabled = DICTADO.estado === "transcribiendo";
  $("#dictar-texto").textContent = DICTADO.estado === "grabando" ? `Parar · ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`
    : DICTADO.estado === "transcribiendo" ? "Transcribiendo…" : "Dictar";
  b.setAttribute("aria-pressed", String(DICTADO.estado === "grabando"));
}

// Mezcla los trozos, baja a 16 kHz (media por bloques) y escribe un WAV PCM de 16 bits
function aWav(trozos, tasa) {
  const total = trozos.reduce((n, t) => n + t.length, 0);
  const todo = new Float32Array(total);
  let o = 0;
  for (const t of trozos) { todo.set(t, o); o += t.length; }
  const paso = tasa / 16000;
  const n = Math.floor(total / paso);
  const pcm = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * paso), b = Math.min(total, Math.floor((i + 1) * paso));
    let s = 0;
    for (let k = a; k < b; k++) s += todo[k];
    const v = Math.max(-1, Math.min(1, s / Math.max(1, b - a)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2);
  const dv = new DataView(buf);
  const txt = (p, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(p + i, s.charCodeAt(i)); };
  txt(0, "RIFF"); dv.setUint32(4, 36 + pcm.length * 2, true); txt(8, "WAVE"); txt(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, 16000, true);
  dv.setUint32(28, 32000, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); txt(36, "data");
  dv.setUint32(40, pcm.length * 2, true);
  new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: "audio/wav" });
}

function seguirDescargaVoz() {
  const b = $("#aviso-banda");
  const paso = async () => {
    const v = await api("GET", "/api/voz");
    const d = v.descarga;
    if (d.fase === "trabajando") {
      b.hidden = false;
      b.innerHTML = `<span>${esc(d.mensaje || "Descargando el modelo de voz…")}</span><span>${Math.round(d.progreso * 100)} %</span>`;
      setTimeout(paso, 1000);
    } else if (d.fase === "error") {
      b.hidden = false;
      b.innerHTML = `<span>${esc(d.error)}</span>`;
    } else {
      pintarAviso();
      if (d.fase === "listo") alerta("Ya puedes dictar: pulsa «Dictar», habla y vuelve a pulsar para terminar.", "Dictado listo");
    }
    if ($("#dlg-modelos").open) pintarVoz(v);
  };
  paso();
}

function pintarVoz(v) {
  const el = $("#voz-modelos");
  if (!el) return;
  if (!v.binario) { el.innerHTML = `<p class="nota">Esta instalación no incluye el programa de dictado.</p>`; return; }
  el.innerHTML = v.modelos.map((m) => {
    const bajando = v.descarga.fase === "trabajando" && v.descarga.nombre === m.nombre;
    return `<div class="modelo">
      <span><b>Whisper ${esc(m.nombre)}</b>${m.nombre === v.activo ? ' <span class="chip sin_hallazgos">en uso</span>' : ""} <span class="nota">${m.mb} MB</span></span>
      <span class="botones">${bajando ? `<span class="nota">${Math.round(v.descarga.progreso * 100)} %</span>`
        : !m.descargado ? `<button type="button" class="boton" data-voz-descargar="${m.nombre}">Descargar</button>`
        : m.nombre !== v.activo ? `<button type="button" class="boton-texto" data-voz-usar="${m.nombre}">Usar</button>` : ""}</span>
      <span class="desc">${esc(m.descripcion)}</span>
    </div>`;
  }).join("");
}

// ------------------------------------------------------------------ revisión de la copia
// La copia seudonimizada entera. Doble clic (o selección) sobre lo que se ha escapado y «Tapar»:
// la copia se rehace en el acto, con «Deshacer». Clic en una etiqueta para ver qué tapa y dejarla a
// la vista si no es un dato personal (también en el acto). Nada queda «pendiente».

const MESA = { copias: [], actual: null, datos: null, registro: null, trabajo: null, sondeo: null, paginas: new Set(), datosAbiertos: false,
  visor: null };
const RE_MARCA = /\[(?:[A-Z_]+_\d{1,4}|LOGO O SELLO|CARA|TAPADO)\]/g;

function etiquetaMarca(m) {
  // [PERSONA_001] → «Persona 1»: lo que ve quien revisa; el archivo conserva el marcador
  if (m === "[LOGO O SELLO]") return "Logo o sello";
  if (m === "[CARA]") return "Cara";
  if (m === "[TAPADO]") return "Tapado a mano";
  const x = /^\[([A-Z_]+)_(\d{1,4})\]$/.exec(m);
  if (!x) return m;
  const etq = (MESA.registro?.etiquetas || E.etiquetas || {})[x[1]] || x[1].charAt(0) + x[1].slice(1).toLowerCase().replace(/_/g, " ");
  return `${etq} ${parseInt(x[2], 10)}`;
}

async function abrirMesa(aid) {
  if (!E.proyecto) return;
  MESA.copias = await api("GET", `/api/proyectos/${E.proyecto.id}/copias`);
  if (!MESA.copias.length) return alerta("Todavía no hay copias seudonimizadas en este expediente. Pide primero que seudonimice los documentos.", "Nada que revisar");
  $("#mesa").hidden = false;
  document.body.classList.add("con-mesa");
  $("#mesa").classList.toggle("con-datos", MESA.datosAbiertos);
  await cargarRegistroMesa();
  const elegido = MESA.copias.find((c) => c.id === aid) || MESA.copias.find((c) => c.estado === "revision") || MESA.copias[0];
  await verCopia(elegido.id);
  pintarEstadoMesa();
}

function cerrarMesa() {
  $("#mesa").hidden = true;
  $("#mesa-pop").hidden = true;
  document.body.classList.remove("con-mesa");
  refrescarOperaciones();
}

async function cargarRegistroMesa() {
  MESA.registro = await api("GET", `/api/proyectos/${E.proyecto.id}/registro`);
  pintarRevision($("#mesa-datos"), true);
  const n = (MESA.registro.entidades || []).filter((e) => e.activo).length;
  $("#mesa-datos-toggle").textContent = `Datos tapados${n ? " · " + n : ""}`;
}

function pintarDocsMesa() {
  const el = $("#mesa-docs");
  el.hidden = MESA.copias.length < 2;
  el.innerHTML = `<h3>Documentos</h3>` + MESA.copias.map((c) => `<button class="mesa-doc${MESA.actual && c.id === MESA.actual.id ? " activo" : ""}" data-mesa-doc="${c.id}">
      <span class="nombre">${esc(c.original)}</span><span class="chip ${esc(c.estado)}">${esc(c.estado === "revision" ? "Revísala" : ESTADOS[c.estado] || c.estado)}</span></button>`).join("");
  $("#mesa-nombre").textContent = MESA.actual ? MESA.actual.original : "";
}

async function verCopia(aid) {
  $("#mesa-pop").hidden = true;
  MESA.paginas.clear();
  pintarRepaso();
  MESA.actual = MESA.copias.find((c) => c.id === aid);
  pintarDocsMesa();
  const hoja = $("#mesa-texto");
  hoja.innerHTML = `<p class="nota">Leyendo la copia${/\.pdf$/i.test(MESA.actual.copia) ? " (las páginas escaneadas pasan por el OCR: puede tardar unos segundos)" : ""}…</p>`;
  const cont = $("#mesa-paginas");
  cont.hidden = false;
  cont.innerHTML = `<p class="nota ayuda-rotulador">Dibujando las páginas…${/\.(docx|pptx|xlsx)$/i.test(MESA.actual.copia) ? " Las de Word, PowerPoint y Excel las dibuja el propio programa: la primera vez tarda un poco y puede abrirse un momento." : ""}</p>`;
  MESA.visor = null;
  try {
    MESA.datos = await api("GET", `/api/proyectos/${E.proyecto.id}/copias/${aid}`);
  } catch (e) { hoja.innerHTML = `<p class="nota">${esc(e.message)}</p>`; return; }
  pintarHoja();
  try { MESA.visor = await api("GET", `/api/proyectos/${E.proyecto.id}/copias/${aid}/paginas`); } catch (e) { MESA.visor = { visor: false }; }
  if (MESA.actual?.id === aid) pintarVisor();
}

// ---- visor: la página tal como ha quedado, con una capa de texto invisible encima para poder
// seleccionar palabras (doble clic → «Tapar») y, en los PDF, el rotulador para tapar una zona.
function pintarVisor() {
  const v = MESA.visor;
  const hay = !!(v && v.visor);
  $("#mesa-texto").hidden = hay;
  const cont = $("#mesa-paginas");
  cont.hidden = !hay;
  if (!hay) { cont.innerHTML = ""; return; }
  const d = MESA.datos || { escapados: [] };
  const zonas = v.zonas || [];
  const n = d.escapados.length;
  const ayuda = v.rotulador
    ? `Haz doble clic en una palabra (o selecciónala) y pulsa «Tapar». Para tapar una zona, un sello o una foto, arrastra el ratón por encima como con un rotulador. Todo se aplica en el acto y se puede deshacer.`
    : `Así ha quedado la copia${v.programa ? ` (la dibuja ${esc(v.programa)})` : ""}. Haz doble clic en una palabra (o selecciónala) y pulsa «Tapar». Se aplica en el acto y se puede deshacer.`;
  const u = d.unidad || "página", U = u.charAt(0).toUpperCase() + u.slice(1);
  cont.innerHTML = (n && !MESA.trabajo ? `<div class="aviso-hoja"><span>Esta copia es anterior a ${n === 1 ? "un cambio" : n + " cambios"} de la lista de datos.</span><button class="boton boton-principal" data-actualizar-copia>Actualizar esta copia</button></div>` : "")
    + `<p class="nota ayuda-rotulador">${ayuda}</p>`
    + v.paginas.map(([w, h], i) => {
      const num = i + 1;
      const zsPag = zonas.filter((z) => z.pagina === num);
      const marcasZona = new Set(zsPag.map((z) => z.marcador).filter(Boolean));
      const zs = zsPag.map((z) => `<div class="zona-manual" style="left:${(z.rect[0] / w * 100).toFixed(3)}%;top:${(z.rect[1] / h * 100).toFixed(3)}%;width:${((z.rect[2] - z.rect[0]) / w * 100).toFixed(3)}%;height:${((z.rect[3] - z.rect[1]) / h * 100).toFixed(3)}%" title="Tapado a mano${z.marcador ? ": en el archivo " + esc(z.marcador) : ""}"><span>${z.marcador ? esc(etiquetaMarca(z.marcador)) : "Tapado a mano"}</span><button type="button" class="quitar-zona" data-quitar-zona="${esc(z.id)}" title="Quitar este tapado">✕</button></div>`).join("");
      const pals = ((v.palabras || [])[i] || []).filter((p) => p[4] !== "[TAPADO]" && !(marcasZona.has(p[4]) && zsPag.some((z) => (p[0] + p[2]) / 2 >= z.rect[0] && (p[0] + p[2]) / 2 <= z.rect[2] && (p[1] + p[3]) / 2 >= z.rect[1] && (p[1] + p[3]) / 2 <= z.rect[3]))).map(([x0, y0, x1, y1, t]) => {
        const caja = `left:${(x0 / w * 100).toFixed(3)}%;top:${(y0 / h * 100).toFixed(3)}%;width:${((x1 - x0) / w * 100).toFixed(3)}%;height:${((y1 - y0) / h * 100).toFixed(3)}%`;
        const alto = ((y1 - y0) / h * 100).toFixed(3);
        const st = `${caja};font-size:${alto}cqh`;
        return RE_MARCA.test(t) && (RE_MARCA.lastIndex = 0, true)
          ? `<button type="button" class="tachon marca pal-marca" data-marca="${esc(t)}" style="${caja};font-size:clamp(7px, ${alto}cqh * 0.72, 12px)" title="En el archivo: ${esc(t)}. Clic para ver qué tapa.">${esc(etiquetaMarca(t))}</button>`
          : `<span class="pal" style="${st}" data-b="${x0},${y0},${x1},${y1}">${esc(t)} </span>`;
      }).join("");
      return `<figure class="pag-vista" data-n="${num}" data-w="${w}" data-h="${h}">
        ${v.paginas.length > 1 ? `<figcaption><span>${U} ${num} de ${v.paginas.length}</span><label class="opcion repaso" title="El modelo vuelve a leer solo esta ${u} buscando datos que se le escaparan"><input type="checkbox" data-repasar-pagina="${num}"${MESA.paginas.has(num) ? " checked" : ""}> <span>Volver a leer esta ${u}</span></label></figcaption>` : ""}
        <div class="pag-marco${v.rotulador ? "" : " solo-ver"}" style="aspect-ratio:${w} / ${h}"><img data-src="${E.conexion.base}/api/proyectos/${E.proyecto.id}/copias/${MESA.actual.id}/pagina/${num}.png?dpi=120&v=${v.version}" alt="${U} ${num}" draggable="false"><div class="capa">${zs}<div class="dibujo" hidden></div></div><div class="texto-capa">${pals}</div></div>
      </figure>`;
    }).join("");
  // las imágenes se piden con el token: se cargan a mano
  $$("img", cont).forEach(async (img) => {
    try {
      const r = await fetch(img.dataset.src, { headers: { "X-Seudonimo-Token": E.conexion.token } });
      if (r.ok) img.src = URL.createObjectURL(await r.blob());
    } catch (e) { /* se queda en blanco */ }
  });
  $$("[data-repasar-pagina]", cont).forEach((c) => (c.onchange = () => {
    const p = +c.dataset.repasarPagina;
    if (c.checked) MESA.paginas.add(p); else MESA.paginas.delete(p);
    pintarRepaso();
  }));
  if (v.rotulador) $$(".capa", cont).forEach(enlazarRotulador);
}

function enlazarRotulador(capa) {
  let ini = null;
  const dib = $(".dibujo", capa);
  const pct = (ev) => {
    const r = capa.getBoundingClientRect();
    return [Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height))];
  };
  const pintar = (a, b) => {
    dib.hidden = false;
    dib.style.left = Math.min(a[0], b[0]) * 100 + "%"; dib.style.top = Math.min(a[1], b[1]) * 100 + "%";
    dib.style.width = Math.abs(a[0] - b[0]) * 100 + "%"; dib.style.height = Math.abs(a[1] - b[1]) * 100 + "%";
  };
  capa.addEventListener("pointerdown", (ev) => {
    if (MESA.trabajo || ev.button !== 0 || ev.target.closest(".quitar-zona")) return;
    ev.preventDefault();
    $("#mesa-pop").hidden = true;
    ini = pct(ev);
    capa.setPointerCapture(ev.pointerId);
    pintar(ini, ini);
  });
  capa.addEventListener("pointermove", (ev) => { if (ini) pintar(ini, pct(ev)); });
  capa.addEventListener("pointerup", (ev) => {
    if (!ini) return;
    const fin = pct(ev);
    const a = ini; ini = null;
    const fig = capa.closest(".pag-vista");
    const w = +fig.dataset.w, h = +fig.dataset.h;
    const rect = [Math.min(a[0], fin[0]) * w, Math.min(a[1], fin[1]) * h, Math.max(a[0], fin[0]) * w, Math.max(a[1], fin[1]) * h];
    if (rect[2] - rect[0] < 4 || rect[3] - rect[1] < 4) { dib.hidden = true; return; }
    $("#mesa-pop").innerHTML = `<div class="pop-titulo">Tapar esta zona</div>
      <p class="nota">Se tapa con un recuadro «Tapado» en esta página. Si tapa texto, ese texto desaparece del archivo.</p>
      <div class="plan-acciones"><button type="button" class="boton boton-principal" id="pop-zona">Tapar</button><button type="button" class="boton" id="pop-zona-no">Cancelar</button></div>`;
    situarPop(dib.getBoundingClientRect());
    $("#pop-zona-no").onclick = () => { dib.hidden = true; $("#mesa-pop").hidden = true; };
    $("#pop-zona").onclick = async () => {
      $("#mesa-pop").hidden = true;
      try {
        const r = await api("POST", `/api/proyectos/${E.proyecto.id}/zonas`, { archivo: MESA.actual.id, pagina: +fig.dataset.n, rect, conversacion: E.conversacion });
        dib.classList.add("fijado");
        const id = r.zona?.id;
        seguirTrabajoMesa(r.trabajo, "Tapando la zona…", { texto: "Zona tapada.", etiqueta: "Deshacer", accion: () => quitarZona(id) });
      } catch (e) { dib.hidden = true; alerta(e.message); }
    };
  });
  capa.addEventListener("pointercancel", () => { ini = null; dib.hidden = true; });
}

async function quitarZona(id) {
  if (!id || !MESA.actual) return;
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/zonas`, { archivo: MESA.actual.id, accion: "quitar", id, conversacion: E.conversacion });
  seguirTrabajoMesa(r.trabajo, "Quitando el tapado…", { texto: "Tapado quitado: vuelve a verse." });
}



function pintarHoja() {
  const d = MESA.datos;
  const t = d.texto || "";
  // tramos: los datos conocidos que siguen a la vista (rojo) y las etiquetas (tachón)
  const tramos = d.escapados.map((x) => ({ ini: x.ini, fin: x.fin, tipo: "escapado", marca: x.marcador }));
  for (const m of t.matchAll(RE_MARCA)) tramos.push({ ini: m.index, fin: m.index + m[0].length, tipo: "marca", marca: m[0] });
  tramos.sort((a, b) => a.ini - b.ini || b.fin - a.fin);
  const cortes = d.paginas && d.paginas.length ? d.paginas : [0];
  const pintarTramo = (a, b) => {
    let html = "", pos = a;
    for (const s of tramos) {
      if (s.ini < pos || s.ini >= b) continue;
      html += esc(t.slice(pos, s.ini));
      const trozo = esc(t.slice(s.ini, Math.min(s.fin, b)));
      html += s.tipo === "marca"
        ? `<button type="button" class="tachon marca" data-marca="${esc(s.marca)}" title="En el archivo: ${esc(s.marca)}. Clic para ver qué tapa.">${esc(etiquetaMarca(s.marca))}</button>`
        : `<mark class="escapado" data-marca="${esc(s.marca)}" title="Este dato ya está en la lista (${esc(etiquetaMarca(s.marca))}) pero esta copia es anterior: pulsa «Actualizar esta copia».">${trozo}</mark>`;
      pos = Math.min(s.fin, b);
    }
    return html + esc(t.slice(pos, b));
  };
  const enRojo = (a, b) => d.escapados.some((x) => x.ini >= a && x.ini < b);
  let html = "";
  cortes.forEach((ini, i) => {
    const fin = i + 1 < cortes.length ? cortes[i + 1] : t.length;
    const cuerpo = pintarTramo(ini, fin).replace(/\n+$/, "");
    if (cortes.length === 1) { html += `<div class="texto-copia">${cuerpo}</div>`; return; }
    const n = i + 1;
    const u = d.unidad || "página", U = u.charAt(0).toUpperCase() + u.slice(1);
    html += `<section class="pagina${enRojo(ini, fin) ? " con-restos" : ""}" id="pagina-${n}">
      <header class="pagina-cab"><span>${U} ${n} de ${cortes.length}</span>
        <label class="opcion repaso" title="El modelo vuelve a leer solo esta ${u} buscando datos que se le escaparan"><input type="checkbox" data-repasar-pagina="${n}"${MESA.paginas.has(n) ? " checked" : ""}> <span>Volver a leer esta ${u}</span></label></header>
      <div class="texto-copia">${cuerpo || `<span class="nota">${U} sin texto legible.</span>`}</div></section>`;
  });
  const n = d.escapados.length;
  $("#mesa-texto").innerHTML = (n && !MESA.trabajo ? `<div class="aviso-hoja"><span>Esta copia es anterior a ${n === 1 ? "un cambio" : n + " cambios"} de la lista de datos (en rojo).</span><button class="boton boton-principal" data-actualizar-copia>Actualizar esta copia</button></div>` : "")
    + (cortes.length > 1 ? "" : "")
    + (html || '<span class="nota">La copia no tiene texto legible.</span>')
    + `<p class="nota ayuda-mesa">¿Algo sin tapar? Haz doble clic encima (o selecciónalo) y pulsa «Tapar». ¿Una etiqueta que no debería estar? Haz clic en ella y elige «Dejar a la vista». Los cambios se aplican en el acto y se pueden deshacer.${cortes.length > 1 ? ` Si en una ${d.unidad || "página"} falta mucho, marca «Volver a leer esta ${d.unidad || "página"}».` : ""}</p>`;
  $$("[data-repasar-pagina]").forEach((c) => (c.onchange = () => {
    const p = +c.dataset.repasarPagina;
    if (c.checked) MESA.paginas.add(p); else MESA.paginas.delete(p);
    pintarRepaso();
  }));
  $("#mesa-hoja").scrollTop = 0;
}

function tipoProbable(s) {
  const x = s.replace(/[\s.-]/g, "");
  if (/^[XYZ]?\d{7,8}[A-Z]$/i.test(x)) return "DNI";
  if (/^[A-HJ-NP-SUVW]\d{7}[0-9A-J]$/i.test(x)) return "NIF";
  if (/^ES\d{22}$/i.test(x)) return "IBAN";
  if (/@/.test(s)) return "EMAIL";
  if (/^\+?\d{9,12}$/.test(x)) return "TELEFONO";
  if (/^\d{12}$/.test(x) || /^\d{2}\/?\d{8}\/?\d{2}$/.test(x)) return "NAF";
  if (/\b(calle|c\/|avda|avenida|plaza|camino|carretera|urb)/i.test(s)) return "DOMICILIO";
  if (/\b(s\.?l\.?u?|s\.?a\.?|s\.?c\.?p|s\.?coop|sociedad)\b/i.test(s)) return "EMPRESA";
  if (/^[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñü'-]+(\s+(de|del|la|y)?\s*[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñü'-]+){0,4}$/.test(s.trim())) return "PERSONA";
  return "OTRO";
}

function situarPop(rect) {
  const pop = $("#mesa-pop");
  pop.hidden = false;
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let x = rect.left + rect.width / 2 - w / 2, y = rect.bottom + 8;
  if (y + h > innerHeight - 8) y = rect.top - h - 8;
  pop.style.left = Math.max(8, Math.min(x, innerWidth - w - 8)) + "px";
  pop.style.top = Math.max(8, y) + "px";
}

// Lo seleccionado, siempre en palabras enteras (al arrastrar sobre la página es fácil empezar a mitad
// de una). Devuelve {piezas: [frase…], lineas: [{pagina, rect}], palabras: n, muestra}.
function seleccionMesa() {
  const sel = getSelection();
  if (!sel.rangeCount || sel.isCollapsed) return null;
  const rango = sel.getRangeAt(0);
  const enVisor = $("#mesa-paginas").contains(rango.commonAncestorContainer) || $("#mesa-paginas").contains(sel.anchorNode);
  if (enVisor) {
    // la selección (un doble clic, sobre todo) puede rozar solo el espacio final de la palabra de
    // al lado: esa palabra no cuenta («Tapar «de pisos,»» al hacer doble clic en «pisos,»)
    const soloRoza = (n) => {
      const t = n.firstChild;
      if (rango.startContainer === n && rango.startOffset >= n.childNodes.length) return true;
      if (rango.endContainer === n && rango.endOffset === 0) return true;
      if (!t || t.nodeType !== 3) return false;
      if (rango.startContainer === t && !t.data.slice(rango.startOffset).trim()) return true;
      if (rango.endContainer === t && !t.data.slice(0, rango.endOffset).trim()) return true;
      return false;
    };
    const nodos = $$("#mesa-paginas .pal, #mesa-paginas .pal-marca").filter((n) => rango.intersectsNode(n) && !soloRoza(n));
    if (!nodos.length) return null;
    // se ve elegido exactamente lo que se va a tapar: palabras enteras
    $$("#mesa-paginas .pal.elegida").forEach((n) => n.classList.remove("elegida"));
    nodos.forEach((n) => n.classList.add("elegida"));
    const piezas = [], lineas = {}, porLinea = {};
    let actual = [];
    for (const n of nodos) {
      if (n.classList.contains("pal-marca")) { if (actual.length) piezas.push(actual); actual = []; continue; }
      actual.push(n.textContent.trim());
      const fig = n.closest(".pag-vista");
      const [x0, y0, x1, y1] = n.dataset.b.split(",").map(Number);
      const k = fig.dataset.n + ":" + Math.round((y0 + y1) / 2 / 3);
      (porLinea[k] = porLinea[k] || []).push(n.textContent.trim());
      const l = lineas[k] || (lineas[k] = { pagina: +fig.dataset.n, rect: [x0, y0, x1, y1] });
      l.rect = [Math.min(l.rect[0], x0), Math.min(l.rect[1], y0), Math.max(l.rect[2], x1), Math.max(l.rect[3], y1)];
    }
    if (actual.length) piezas.push(actual);
    const palabras = piezas.reduce((a, p) => a + p.length, 0);
    if (!palabras) return null;
    const texto = piezas.map((p) => p.join(" ")).join(" … ");
    return { piezas: piezas.map((p) => p.join(" ")), lineas: Object.values(lineas), porLinea: Object.values(porLinea).map((w) => w.join(" ")),
      palabras, muestra: texto, visor: true, rect: rango.getBoundingClientRect() };
  }
  if (!$("#mesa-texto").contains(sel.anchorNode)) return null;
  // vista de texto: se amplía a palabras enteras dentro de cada nodo de texto
  let t = sel.toString();
  const ini = rango.startContainer, fin = rango.endContainer;
  if (ini.nodeType === 3) { const pre = ini.data.slice(0, rango.startOffset).match(/[\wÀ-ÿ'’-]+$/); if (pre) t = pre[0] + t; }
  if (fin.nodeType === 3) { const post = fin.data.slice(rango.endOffset).match(/^[\wÀ-ÿ'’-]+/); if (post) t = t + post[0]; }
  t = t.replace(/\s+/g, " ").trim();
  if (RE_MARCA.test(t)) { RE_MARCA.lastIndex = 0; return null; }
  if (t.length < 2) return null;
  return { piezas: [t], lineas: [], palabras: t.split(" ").length, muestra: t, visor: false, rect: rango.getBoundingClientRect() };
}

function popTapar() {
  if (MESA.trabajo) return;
  const x = seleccionMesa();
  if (!x) return;
  const etiquetas = MESA.registro?.etiquetas || {};
  const corto = (t) => esc(t.length > 70 ? t.slice(0, 67) + "…" : t);
  // un párrafo o varias líneas en un PDF: se tapa la zona de cada línea (en este documento);
  // unas pocas palabras: se tapan como dato (aquí y en las demás copias del expediente)
  const comoZona = x.visor && MESA.visor?.rotulador && (x.palabras > 6 || x.lineas.length > 2);
  if (comoZona) {
    $("#mesa-pop").innerHTML = `<div class="pop-titulo">Tapar ${x.lineas.length === 1 ? "esta línea" : `estas ${x.lineas.length} líneas`}</div>
      <p class="pop-formas">«${corto(x.muestra)}»</p>
      <div class="plan-acciones"><button type="button" class="boton boton-principal" id="pop-tapar">Tapar</button></div>
      <p class="nota">Se tapa con un recuadro en esta copia. Para que un nombre o un dato se tape en todos los documentos, selecciona solo ese dato.</p>`;
  } else {
    const tipo = tipoProbable(x.piezas[0]);
    $("#mesa-pop").innerHTML = `<div class="pop-titulo">Tapar «${corto(x.muestra)}»</div>
      <div class="fila-campo"><select id="pop-tipo" aria-label="Qué es">${Object.entries(etiquetas).map(([k, v]) => `<option value="${k}"${k === tipo ? " selected" : ""}>${esc(v)}</option>`).join("")}</select>
      <button type="button" class="boton boton-principal" id="pop-tapar">Tapar</button></div>
      <p class="nota">Se tapa ahora en esta copia y, cuando se actualicen, en las demás del expediente.</p>`;
  }
  situarPop(x.rect);
  $("#pop-tapar").onclick = async () => {
    $("#mesa-pop").hidden = true;
    getSelection().removeAllRanges();
    try {
      if (comoZona) {
        const r = await api("POST", `/api/proyectos/${E.proyecto.id}/zonas`, { archivo: MESA.actual.id, rects: x.lineas.map((l) => ({ pagina: l.pagina, rect: [l.rect[0] - 3, l.rect[1] - 1.5, l.rect[2] + 6, l.rect[3] + 1.5] })), conversacion: E.conversacion });
        const ids = r.ids || [];
        seguirTrabajoMesa(r.trabajo, "Tapando…", { texto: x.lineas.length === 1 ? "Línea tapada." : `${x.lineas.length} líneas tapadas.`, etiqueta: "Deshacer", accion: () => quitarZonas(ids) });
        return;
      }
      // frases largas en un documento de Office: una por línea, para que cada una se encuentre en su párrafo
      const textos = x.piezas.length === 1 && x.palabras > 8 && x.lineas.length > 1 && x.visor ? x.porLinea : x.piezas;
      const r = await api("POST", `/api/proyectos/${E.proyecto.id}/registro`, { textos, tipo: $("#pop-tipo")?.value || "OTRO", doc: MESA.actual.id, rehacer: MESA.actual.id, conversacion: E.conversacion });
      await cargarRegistroMesa();
      const marcas = (r.nuevas || []).map((n) => n.marcador);
      if (r.trabajo) seguirTrabajoMesa(r.trabajo, "Tapando…", marcas.length
        ? { texto: marcas.length === 1 ? `Tapado como «${etiquetaMarca(marcas[0])}».` : `${marcas.length} datos tapados.`, etiqueta: "Deshacer", accion: () => deshacerTapados(marcas) }
        : { texto: "Eso ya estaba en la lista; la copia se actualiza." });
    } catch (e) { alerta(e.message); }
  };
}

async function quitarZonas(ids) {
  if (!ids.length || !MESA.actual) return;
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/zonas`, { archivo: MESA.actual.id, accion: "quitar", ids, conversacion: E.conversacion });
  seguirTrabajoMesa(r.trabajo, "Deshaciendo…", { texto: "Vuelve a verse." });
}

async function deshacerTapados(marcas) {
  let ultimo = null;
  for (const m of marcas) {
    const e = (MESA.registro?.entidades || []).find((x) => x.marcador === m);
    if (!e) continue;
    const ultimoDe = m === marcas[marcas.length - 1];
    ultimo = await api("POST", `/api/proyectos/${E.proyecto.id}/registro/${e.id}/descartar`, ultimoDe ? { rehacer: MESA.actual.id, conversacion: E.conversacion } : {});
  }
  await cargarRegistroMesa();
  if (ultimo?.trabajo) seguirTrabajoMesa(ultimo.trabajo, "Deshaciendo…", { texto: "Vuelve a verse." });
}

async function deshacerTapado(marca) {
  const e = (MESA.registro?.entidades || []).find((x) => x.marcador === marca);
  if (!e) return;
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/registro/${e.id}/descartar`, { rehacer: MESA.actual.id, conversacion: E.conversacion });
  await cargarRegistroMesa();
  if (r.trabajo) seguirTrabajoMesa(r.trabajo, "Deshaciendo…", { texto: "Vuelve a verse." });
}

function popMarca(boton) {
  const marca = boton.dataset.marca;
  const e = (MESA.registro?.entidades || []).find((x) => x.marcador === marca);
  const etq = MESA.registro?.etiquetas || {};
  $("#mesa-pop").innerHTML = e ? `<div class="pop-titulo"><span class="tachon">${esc(etiquetaMarca(marca))}</span> <span class="nota">${esc(etq[e.tipo] || e.tipo)} · en el archivo ${esc(marca)}</span></div>
      <p class="pop-formas">${e.formas.map(esc).join(" · ")}</p>
      <p class="nota">Aparece en ${e.docs.length} documento${e.docs.length === 1 ? "" : "s"} · ${esc(e.origenes.join(", "))}</p>
      ${e.zona ? `<p class="nota">Tapado a mano con el rotulador. Para destaparlo, pulsa ✕ sobre la zona en la página.</p>`
        : e.activo ? `<button type="button" class="boton" data-descartar-ent="${e.id}"${MESA.trabajo ? " disabled" : ""}>Dejar a la vista (no es un dato personal)</button>`
        : `<p class="nota">Se deja a la vista.</p><button type="button" class="boton-texto" data-reactivar-ent="${e.id}">Volver a taparlo</button>`}`
    : `<div class="pop-titulo"><span class="tachon">${esc(etiquetaMarca(marca))}</span></div><p class="nota">Etiqueta de una revisión anterior.</p>`;
  situarPop(boton.getBoundingClientRect());
}

async function cambiarEntidadMesa(eid, accion) {
  $("#mesa-pop").hidden = true;
  const e = (MESA.registro?.entidades || []).find((x) => x.id === eid);
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/registro/${eid}/${accion}`, { rehacer: MESA.actual?.id, conversacion: E.conversacion });
  await cargarRegistroMesa();
  const nombre = e ? etiquetaMarca(e.marcador) : "";
  if (r.trabajo) seguirTrabajoMesa(r.trabajo, accion === "descartar" ? "Dejando a la vista…" : "Tapando…",
    accion === "descartar" ? { texto: `«${nombre}» vuelve a verse.`, etiqueta: "Deshacer", accion: () => cambiarEntidadMesa(eid, "reactivar") }
      : { texto: `«${nombre}» vuelve a estar tapado.`, etiqueta: "Deshacer", accion: () => cambiarEntidadMesa(eid, "descartar") });
}

function pintarEstadoMesa() {
  const el = $("#mesa-estado-trabajo");
  el.hidden = !MESA.trabajo;
  el.textContent = MESA.trabajo || "";
  document.body.classList.toggle("mesa-ocupada", !!MESA.trabajo);
  pintarRepaso();
}

function pintarRepaso() {
  const b = $("#mesa-repasar");
  const n = MESA.paginas.size;
  b.hidden = !n;
  b.disabled = !!MESA.trabajo;
  const u = MESA.datos?.unidad || "página", us = MESA.datos?.unidades || "páginas";
  b.textContent = n === 1 ? `Volver a leer la ${u} ${[...MESA.paginas][0]}` : `Volver a leer ${n} ${us}`;
}

async function repasarPaginas() {
  const pags = [...MESA.paginas].sort((a, b) => a - b);
  if (!pags.length || !MESA.actual) return;
  await rehacer([MESA.actual.id], pags);
  MESA.paginas.clear();
  pintarRepaso();
}

async function rehacer(ids, paginas) {
  const perfil = fondo() ? "intensivo" : "estandar";
  const cuerpo = paginas ? { archivos: ids, paginas, perfil, conversacion: E.conversacion }
    : { archivos: ids, solo_ciclos: true, perfil, conversacion: E.conversacion };
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/trabajos`, cuerpo);
  seguirTrabajoMesa(r.id, paginas ? "Volviendo a leer…" : "Actualizando la copia…", { texto: paginas ? "Páginas leídas de nuevo y copia actualizada." : "Copia actualizada." });
}

function seguirTrabajoMesa(tid, texto, aviso) {
  MESA.trabajo = texto;
  pintarEstadoMesa();
  clearTimeout(MESA.sondeo);
  const seguir = async () => {
    let t;
    try { t = await api("GET", `/api/trabajos/${tid}`); } catch (e) { t = null; }
    if (t && ["pendiente", "procesando"].includes(t.estado)) {
      MESA.trabajo = `${texto} ${Math.round(t.progreso * 100)} %`;
      pintarEstadoMesa();
      MESA.sondeo = setTimeout(seguir, 1200);
      return;
    }
    MESA.trabajo = null;
    pintarEstadoMesa();
    E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`);
    await refrescarOperaciones();
    if ($("#mesa").hidden) return;
    const actual = MESA.actual?.id;
    MESA.copias = await api("GET", `/api/proyectos/${E.proyecto.id}/copias`);
    await cargarRegistroMesa();
    const y = $("#mesa-hoja").scrollTop;
    await verCopia(MESA.copias.some((c) => c.id === actual) ? actual : MESA.copias[0].id);
    $("#mesa-hoja").scrollTop = y;
    if (aviso) avisoAccion(aviso.texto, aviso.etiqueta, aviso.accion);
  };
  seguir();
}

function avisoFlotante(texto) { avisoAccion(texto); }

function avisoAccion(texto, etiqueta, accion, ms) {
  const el = $("#aviso-flotante");
  el.innerHTML = `<span>${esc(texto)}</span>${etiqueta ? `<button type="button" class="aviso-accion">${esc(etiqueta)}</button>` : ""}`;
  if (etiqueta) $(".aviso-accion", el).onclick = () => { el.hidden = true; clearTimeout(el._t); Promise.resolve(accion()).catch((e) => alerta(e.message)); };
  el.hidden = false;
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.hidden = true), ms || (etiqueta ? 8000 : 3500));
}

// ------------------------------------------------------------------ copiar para la IA y poner nombres

function copiarAlPortapapeles(texto) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(texto).catch(() => copiarConArea(texto));
  }
  return Promise.resolve(copiarConArea(texto));
}

function copiarConArea(texto) {
  const a = document.createElement("textarea");
  a.value = texto;
  a.style.position = "fixed"; a.style.opacity = "0";
  document.body.appendChild(a);
  a.select();
  const ok = document.execCommand("copy");
  a.remove();
  if (!ok) throw new Error("No he podido copiar al portapapeles.");
}

// ------------------------------------------------------------------ transcripción de grabaciones

const TRANS = { lista: [], estado: null, sondeo: null, actual: null, sucio: false, archivo: null };
const COLORES_VOZ = ["#94701E", "#2F5D8C", "#7A3E8E", "#2E7D5B", "#A8341E", "#5B6770", "#8C6D1F", "#1F6F8C"];

function hhmmss(seg) {
  const s = Math.round(seg || 0);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}` : `${m}:${String(r).padStart(2, "0")}`;
}

function colorVoz(h) { return COLORES_VOZ[(parseInt(String(h).slice(1), 10) - 1) % COLORES_VOZ.length] || COLORES_VOZ[0]; }

function nombreVoz(d, h) { return (d.nombres || {})[h] || `Hablante ${String(h).slice(1)}`; }

async function refrescarTranscripciones() {
  clearTimeout(TRANS.sondeo);
  if (!E.proyecto) return;
  const pid = E.proyecto.id;
  const antes = TRANS.estado;
  try {
    const r = await api("GET", `/api/proyectos/${pid}/transcripciones`);
    if (!E.proyecto || E.proyecto.id !== pid) return;
    TRANS.lista = r.transcripciones || [];
    TRANS.estado = r.estado;
  } catch (e) { return; }
  const T = TRANS.estado || {};
  if (antes && antes.fase === "trabajando" && T.fase !== "trabajando" && T.proyecto === pid) {
    if (T.fase === "listo") { avisoFlotante("Transcripción lista: pulsa «Abrir Word» o «Revisar» junto a la grabación."); refrescarSugerencias(); }
    else if (T.fase === "error") alerta(T.error || "No se ha podido transcribir.", "No se ha podido transcribir");
  }
  pintarArchivos();
  if (T.fase === "trabajando") TRANS.sondeo = setTimeout(refrescarTranscripciones, 1500);
}

function pintarGrabaciones(audios) {
  const T = TRANS.estado || {};
  const porRuta = Object.fromEntries((TRANS.lista || []).map((t) => [t.audio, t]));
  let h = `<div class="docs-cab"><h3>Grabaciones · ${audios.length}</h3></div>`;
  h += audios.slice().sort((a, b) => a.rel.localeCompare(b.rel)).map((a) => {
    const t = porRuta[a.ruta];
    const enCurso = T.fase === "trabajando" && T.audio === a.ruta;
    const nombre = a.rel.split(/[\\/]/).pop();
    let estado = "sin", nota = "Sin transcribir", botones = "";
    if (enCurso) {
      estado = "procesando";
      nota = `${T.paso || "Transcribiendo…"} · ${Math.round((T.progreso || 0) * 100)} %`;
      botones = `<div class="progreso ancho"><i style="width:${Math.round((T.progreso || 0) * 100)}%"></i></div>
        <div class="botones-fila"><button class="boton-texto peligro" data-trans-cancelar="1">Cancelar</button></div>`;
    } else if (t) {
      estado = t.word_existe ? "sin_hallazgos" : "error";
      const voces = t.diarizado ? `${(t.hablantes || []).length} ${(t.hablantes || []).length === 1 ? "voz" : "voces"}` : "sin separar voces";
      nota = t.word_existe ? `Transcrita · ${hhmmss(t.duracion)} · ${voces}` : "Transcrita, pero el Word ya no está en su carpeta";
      botones = `<div class="botones-fila">
        ${t.word_existe ? `<button class="boton boton-chico" data-abrir="${esc(t.word)}">Abrir Word</button>` : ""}
        <button class="boton boton-chico" data-trans-revisar="${esc(t.clave)}" title="Leer la transcripción, poner nombre a cada voz y corregir">Revisar</button>
        <button class="boton boton-chico" data-trans-resumen="${esc(t.clave)}" title="Lo que dice cada uno, con su minuto y las frases para citar">${t.acta ? "Ver resumen" : "Resumen"}</button>
        ${t.word_existe ? `<button class="boton boton-chico" data-trans-seud="${esc(t.clave)}" title="Una copia del Word sin datos personales, para trabajarla con una IA">Seudonimizar</button>` : ""}
        <button class="boton-texto mas-doc" data-menu-trans="${esc(t.clave)}" data-archivo="${a.id}" aria-haspopup="menu" aria-label="Más opciones de la transcripción" title="Más: subtítulos, ver en su carpeta, volver a transcribir…">⋯</button></div>`;
    } else {
      const otro = T.fase === "trabajando";
      botones = `<div class="botones-fila"><button class="boton boton-chico${otro ? "" : " boton-principal"}" data-transcribir="${a.id}"${otro ? ` disabled title="Ya hay otra transcripción en marcha"` : ""}>Transcribir</button></div>`;
    }
    return `<div class="resultado-doc grabacion">
      <span class="punto ${estado}" aria-hidden="true"></span>
      <div class="resultado-info"><b title="${esc(a.rel)}">${esc(nombre)}</b><span class="nota">${esc(nota)}</span></div>
      ${botones}
    </div>`;
  }).join("");
  return h;
}

function menuTranscripcion(boton) {
  const t = (TRANS.lista || []).find((x) => x.clave === boton.dataset.menuTrans);
  if (!t) return;
  const items = [
    { texto: "Copiar el texto de la transcripción", accion: () => copiarTranscripcion(t.clave) },
  ];
  if (t.srt) items.push({ texto: "Abrir los subtítulos (.srt)", accion: () => api("POST", "/api/abrir", { ruta: t.srt }) });
  if (t.word_existe) items.push({ texto: EN_MAC ? "Ver en el Finder" : "Ver en su carpeta", accion: () => api("POST", "/api/mostrar", { ruta: t.word }) });
  items.push({ texto: "Volver a transcribir…", accion: () => abrirTranscribir(+boton.dataset.archivo) });
  abrirMenu(boton, items);
}

async function copiarTranscripcion(clave) {
  const d = await api("GET", `/api/proyectos/${E.proyecto.id}/transcripciones/${clave}`);
  const texto = d.turnos.map((t) => `[${hhmmss(t.inicio)}] ${d.diarizado ? nombreVoz(d, t.hablante) + ": " : ""}${t.texto}`).join("\n\n");
  try { await navigator.clipboard.writeText(texto); } catch (e) { copiarConArea(texto); }
  avisoFlotante("Transcripción copiada. Lleva los datos reales: para una IA, usa la copia seudonimizada.");
}

// --- elegir cómo transcribir

async function abrirTranscribir(aid) {
  const a = E.proyecto.archivos.find((x) => x.id === aid);
  if (!a) return;
  TRANS.archivo = a;
  const e = await api("GET", "/api/transcripcion");
  TRANS.estado = Object.assign(TRANS.estado || {}, e);
  $("#transcribir-titulo").textContent = `Transcribir «${a.rel.split(/[\\/]/).pop()}»`;
  const voces = e.modelos_voz || [];
  const elegido = voces.some((m) => m.nombre === e.voz_modelo) ? e.voz_modelo : "large-v3-turbo";
  const desc = { "small": ["Rápida", "Buena con voces claras. Un juicio de dos horas tarda unos 15 minutos en un Mac con chip Apple."],
                 "large-v3-turbo": ["Precisa (recomendada para juicios)", "Entiende mejor nombres, cifras, ruido y voces lejanas del micrófono. Tarda más, sobre todo en un ordenador sin tarjeta gráfica."] };
  const faltaDiar = (e.modelos || []).filter((m) => !m.descargado);
  $("#transcribir-cuerpo").innerHTML = `
    <fieldset class="campo"><legend>Calidad</legend>
      ${voces.map((m) => `<label class="opcion"><input type="radio" name="trans-modelo" value="${esc(m.nombre)}"${m.nombre === elegido ? " checked" : ""}>
        <span><b>${esc((desc[m.nombre] || [m.nombre])[0])}</b>${m.descargado ? "" : ` <span class="nota">· se descarga una vez (${m.mb} MB)</span>`}<br><span class="nota">${esc((desc[m.nombre] || ["", m.descripcion])[1])}</span></span></label>`).join("")}
    </fieldset>
    <label class="campo">¿Cuántas personas hablan?
      <select id="trans-hablantes">
        <option value="0">No lo sé: que lo averigüe Seudónimo</option>
        <option value="1">Solo una (no separar voces)</option>
        ${[2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}">${n}</option>`).join("")}
      </select></label>
    ${!e.diarizacion ? `<p class="nota aviso">Esta instalación no puede separar las voces: se transcribirá todo como una sola voz.</p>` :
      faltaDiar.length ? `<p class="nota">Para separar las voces se descargan una sola vez unos ${faltaDiar.reduce((x, m) => x + m.mb, 0)} MB de modelos.</p>` : ""}
    <p class="nota">Todo se hace en este ordenador: la grabación no sale de él. Mientras tanto puedes seguir usando Seudónimo, y el Word queda en una carpeta «Transcripciones» junto a la grabación.</p>
    <div id="transcribir-descarga" class="nota" hidden></div>`;
  $("#transcribir-empezar").disabled = false;
  $("#dlg-transcribir").showModal();
}

async function esperarDescarga(ruta, clave, texto) {
  const caja = $("#transcribir-descarga");
  caja.hidden = false;
  for (;;) {
    const r = await api("GET", ruta);
    const d = clave ? r[clave] : r;
    caja.textContent = d.mensaje || texto;
    if (d.fase === "error") throw new Error(d.error || "No se ha podido descargar.");
    if (d.fase !== "trabajando") return;
    await new Promise((ok) => setTimeout(ok, 1000));
  }
}

async function empezarTranscripcion() {
  const a = TRANS.archivo;
  const modelo = ($('input[name="trans-modelo"]:checked') || {}).value || "small";
  const hablantes = +$("#trans-hablantes").value;
  const b = $("#transcribir-empezar");
  b.disabled = true;
  try {
    let e = await api("GET", "/api/transcripcion");
    if (!(e.modelos_voz || []).find((m) => m.nombre === modelo && m.descargado)) {
      await api("POST", "/api/voz/descargar", { nombre: modelo });
      await esperarDescarga("/api/voz", "descarga", "Descargando el modelo de voz…");
    }
    if (hablantes !== 1 && e.diarizacion && (e.modelos || []).some((m) => !m.descargado)) {
      await api("POST", "/api/transcripcion/descargar");
      await esperarDescarga("/api/transcripcion", "descarga", "Descargando los modelos para separar voces…");
    }
    TRANS.estado = await api("POST", `/api/proyectos/${E.proyecto.id}/transcribir`, { archivo: a.id, modelo, hablantes });
    $("#dlg-transcribir").close();
    avisoFlotante("Transcribiendo. Puedes seguir trabajando: el avance se ve junto a la grabación.");
    refrescarTranscripciones();
  } catch (err) {
    b.disabled = false;
    alerta(err.message, "No se ha podido transcribir");
  }
}

// --- revisar: quién habla y correcciones

async function abrirTranscripcion(clave) {
  const d = await api("GET", `/api/proyectos/${E.proyecto.id}/transcripciones/${clave}`);
  TRANS.actual = d;
  TRANS.copia = JSON.parse(JSON.stringify(d.turnos));      // la copia de trabajo: aquí van los cambios
  TRANS.voces = d.hablantes.slice();
  $("#trans-titulo").textContent = d.nombre;
  pintarDatosTranscripcion();
  $("#trans-buscar").value = "";
  pintarHablantes();
  pintarTurnos();
  marcarSucio(false);
  $("#dlg-transcripcion").showModal();
}

function pintarDatosTranscripcion() {
  const d = TRANS.actual, n = TRANS.voces.length;
  $("#trans-datos").textContent = `${hhmmss(d.duracion)} · ${TRANS.copia.length} intervenciones · ${d.diarizado || n > 1 ? n + (n === 1 ? " voz" : " voces") : "sin separar voces"}`;
}

function pintarHablantes(sugerencias = {}) {
  const d = TRANS.actual;
  const n = {};
  TRANS.copia.forEach((t) => { n[t.hablante] = (n[t.hablante] || 0) + 1; });
  const previos = Object.fromEntries($$("[data-nombre-h]").map((i) => [i.dataset.nombreH, i.value]));
  $("#trans-lista-hablantes").innerHTML = TRANS.voces.map((h) => {
    const primera = (TRANS.copia.find((t) => t.hablante === h) || {}).texto || "";
    const s = sugerencias[h];
    const valor = h in previos ? previos[h] : ((d.nombres || {})[h] || "");
    return `<div class="trans-voz" style="--c:${colorVoz(h)}">
      <label class="campo"><span class="trans-chip">Hablante ${h.slice(1)} · ${n[h] || 0} ${n[h] === 1 ? "intervención" : "intervenciones"}</span>
        <input type="text" data-nombre-h="${h}" value="${esc(valor || (s ? s.papel : ""))}" placeholder="Nombre o papel (p. ej., Magistrada)" maxlength="60"${s && !valor ? ' class="sugerido"' : ""}></label>
      ${s && s.motivo && !valor ? `<p class="nota">Propuesta: ${esc(s.motivo)}</p>` : ""}
      ${primera ? `<p class="nota trans-muestra">«${esc(primera.slice(0, 140))}${primera.length > 140 ? "…" : ""}»</p>` : `<p class="nota trans-muestra">Sin intervenciones: no saldrá en el Word.</p>`}
      ${TRANS.voces.length > 1 && n[h] ? `<select class="trans-unir" data-unir="${h}" aria-label="Unir con otra voz">
        <option value="">Es la misma persona que…</option>${TRANS.voces.filter((x) => x !== h).map((x) => `<option value="${x}">${esc(nombreVozActual(x))}</option>`).join("")}</select>` : ""}</div>`;
  }).join("");
}

function pintarTurnos() {
  const d = TRANS.actual;
  const q = ($("#trans-buscar").value || "").trim().toLowerCase();
  const varias = d.diarizado || TRANS.voces.length > 1;
  const opciones = (sel) => TRANS.voces.map((h) => `<option value="${h}"${h === sel ? " selected" : ""}>${esc(nombreVozActual(h))}</option>`).join("")
    + `<option value="nuevo">Otra persona…</option>`;
  let visibles = 0;
  $("#trans-turnos").innerHTML = TRANS.copia.map((t, i) => {
    if (q && !t.texto.toLowerCase().includes(q)) return "";
    visibles++;
    return `<div class="trans-turno" style="--c:${colorVoz(t.hablante)}">
      <div class="trans-meta"><span class="trans-tiempo">${hhmmss(t.inicio)}</span>
        ${varias ? `<select data-turno-h="${i}" aria-label="Quién habla">${opciones(t.hablante)}</select>` : ""}
        <button type="button" class="boton-texto trans-dividir" data-dividir="${i}" title="Haz clic en el texto donde empieza otra persona y pulsa aquí">Dividir aquí</button></div>
      <p class="trans-frase" contenteditable="plaintext-only" spellcheck="true" data-turno-t="${i}">${esc(t.texto)}</p></div>`;
  }).join("") || `<p class="nota">${q ? "No aparece «" + esc(q) + "» en la transcripción." : "Sin intervenciones."}</p>`;
  $("#trans-cuenta").textContent = q ? `${visibles} de ${TRANS.copia.length}` : "";
  pintarDatosTranscripcion();
}

function nombreVozActual(h) {
  const i = $(`[data-nombre-h="${h}"]`);
  return (i && i.value.trim()) || nombreVoz(TRANS.actual, h);
}

function marcarSucio(s = true) {
  TRANS.sucio = s;
  $("#trans-guardar").disabled = !s;
  $("#trans-cerrar").textContent = s ? "Cerrar sin guardar" : "Cerrar";
}

function vozNueva() {
  const h = "H" + (Math.max(0, ...TRANS.voces.map((x) => +x.slice(1))) + 1);
  TRANS.voces.push(h);
  return h;
}

// Parte una intervención en dos por donde está el cursor: la segunda parte es de otra persona
TRANS.ultimoCursor = null;
function dividirTurno(i) {
  const t = TRANS.copia[i];
  const p = $(`[data-turno-t="${i}"]`);
  let pos = null;
  const c = TRANS.ultimoCursor;
  if (c && c.i === i) pos = c.pos;
  if (pos == null || pos <= 0 || pos >= t.texto.length) {
    alerta("Haz clic en el texto justo donde empieza a hablar otra persona y pulsa «Dividir aquí».", "¿Dónde la divido?");
    return;
  }
  const a = t.texto.slice(0, pos).trim(), b = t.texto.slice(pos).trim();
  if (!a || !b) return;
  const corte = t.inicio + (t.fin - t.inicio) * (a.length / (a.length + b.length));
  // la segunda parte: de quien hable en la intervención siguiente, o de una voz nueva
  const sig = TRANS.copia[i + 1];
  const otro = sig && sig.hablante !== t.hablante ? sig.hablante : (TRANS.voces.find((h) => h !== t.hablante) || vozNueva());
  TRANS.copia.splice(i, 1, { hablante: t.hablante, inicio: t.inicio, fin: +corte.toFixed(2), texto: a },
                           { hablante: otro, inicio: +corte.toFixed(2), fin: t.fin, texto: b });
  TRANS.ultimoCursor = null;
  marcarSucio(true);
  pintarHablantes();
  pintarTurnos();
  const s = $(`[data-turno-h="${i + 1}"]`);
  if (s) s.focus();
  if (p) p.blur();
}

async function sugerirVoces() {
  const b = $("#trans-sugerir");
  b.disabled = true;
  const antes = b.textContent;
  b.textContent = "Pensando… (puede tardar un minuto)";
  try {
    const r = await api("POST", `/api/proyectos/${E.proyecto.id}/transcripciones/${TRANS.actual.clave}/sugerir`);
    const s = r.sugerencias || {};
    if (!Object.keys(s).length) { avisoFlotante("El modelo no ha sabido proponer quién es cada voz."); return; }
    // solo se rellenan las casillas vacías; lo que ya escribió el usuario no se toca
    pintarHablantes(s);
    marcarSucio(true);
    pintarTurnos();
    avisoFlotante("Propuesta lista: revísala antes de guardar.");
  } catch (e) { alerta(e.message); }
  finally { b.disabled = false; b.textContent = antes; }
}

async function guardarTranscripcion() {
  const d = TRANS.actual;
  const pid = E.proyecto.id;
  const nombres = Object.fromEntries($$("[data-nombre-h]").map((i) => [i.dataset.nombreH, i.value.trim()]).filter(([, v]) => v));
  const b = $("#trans-guardar");
  b.disabled = true;
  try {
    let r = await api("POST", `/api/proyectos/${pid}/transcripciones/${d.clave}/corregir`, { turnos: TRANS.copia });
    const n = {};
    for (const [h, v] of Object.entries(nombres)) if (r.hablantes.includes(h)) n[h] = v;
    r = await api("PUT", `/api/proyectos/${pid}/transcripciones/${d.clave}/nombres`, { nombres: n });
    TRANS.actual = r;
    TRANS.copia = JSON.parse(JSON.stringify(r.turnos));
    TRANS.voces = r.hablantes.slice();
    $("#trans-lista-hablantes").innerHTML = "";
    pintarHablantes();
    pintarTurnos();
    marcarSucio(false);
    avisoFlotante("Guardado: el Word y los subtítulos ya llevan los cambios.");
    refrescarTranscripciones();
  } catch (e) { b.disabled = false; alerta(e.message); }
}

async function seudonimizarTranscripcion(clave) {
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/transcripciones/${clave}/seudonimizar`);
  E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`);
  avisoFlotante("Seudonimizando el Word de la transcripción: aparecerá en la lista de documentos con su copia.");
  if (r.id) E.trabajos[r.id] = r.estado;
  await refrescarOperaciones();
}

function prepararTranscripcion() {
  $("#transcribir-empezar").addEventListener("click", empezarTranscripcion);
  $("#trans-sugerir").addEventListener("click", sugerirVoces);
  $("#trans-guardar").addEventListener("click", guardarTranscripcion);
  $("#trans-abrir-word").addEventListener("click", () => TRANS.actual && TRANS.actual.word && api("POST", "/api/abrir", { ruta: TRANS.actual.word }).catch((e) => alerta(e.message)));
  $("#trans-buscar").addEventListener("input", () => pintarTurnos());
  $("#trans-lista-hablantes").addEventListener("input", (ev) => {
    if (ev.target.dataset.nombreH) { ev.target.classList.remove("sugerido"); marcarSucio(true); }
  });
  $("#trans-lista-hablantes").addEventListener("change", (ev) => {
    const de = ev.target.dataset.unir, a = ev.target.value;
    if (de && a) {     // la separación partió a una persona en dos voces: todas sus intervenciones pasan a la otra
      TRANS.copia.forEach((t) => { if (t.hablante === de) t.hablante = a; });
      marcarSucio(true);
      pintarHablantes();
      avisoFlotante(`Unidas: las intervenciones de ${nombreVozActual(de)} pasan a ${nombreVozActual(a)}.`);
    }
    pintarTurnos();
  });
  $("#trans-turnos").addEventListener("change", (ev) => {
    const i = ev.target.dataset.turnoH;
    if (i == null) return;
    TRANS.copia[+i].hablante = ev.target.value === "nuevo" ? vozNueva() : ev.target.value;
    marcarSucio(true);
    pintarHablantes();
    pintarTurnos();
  });
  $("#trans-turnos").addEventListener("input", (ev) => {
    const i = ev.target.dataset.turnoT;
    if (i == null) return;
    TRANS.copia[+i].texto = ev.target.textContent;
    marcarSucio(true);
  });
  // dónde estaba el cursor (el botón «Dividir aquí» se lo lleva al pulsarlo)
  const cursor = () => {
    const sel = getSelection();
    const p = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement)?.closest("[data-turno-t]");
    if (!p) return;
    const r = document.createRange();
    r.selectNodeContents(p);
    r.setEnd(sel.anchorNode, sel.anchorOffset);
    TRANS.ultimoCursor = { i: +p.dataset.turnoT, pos: r.toString().length };
  };
  $("#trans-turnos").addEventListener("keyup", cursor);
  $("#trans-turnos").addEventListener("mouseup", cursor);
  $("#trans-turnos").addEventListener("mousedown", (ev) => { if (ev.target.closest("[data-dividir]")) ev.preventDefault(); });
  $("#trans-turnos").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-dividir]");
    if (b) { ev.stopPropagation(); dividirTurno(+b.dataset.dividir); }
  });
  // con Esc y cambios sin guardar no se cierra: hay que elegir «Guardar cambios» o «Cerrar sin guardar»
  $("#dlg-transcripcion").addEventListener("cancel", async (ev) => {
    if (!TRANS.sucio) return;
    ev.preventDefault();
    if (await confirmar("Hay cambios sin guardar", "Los nombres de las voces y las correcciones que has hecho se perderán si cierras sin guardar.", "Guardar y cerrar")) {
      await guardarTranscripcion();
      if (!TRANS.sucio) $("#dlg-transcripcion").close();
    }
  });
}

// ------------------------------------------------------------------ caso sintético

const SINT = { estado: null, temporizador: null, caso: null };

async function abrirSintetico() {
  const d = $("#dlg-sintetico");
  SINT.caso = null;
  $("#sintetico-cuerpo").innerHTML = `<p class="nota">Cargando…</p>`;
  if (!d.open) d.showModal();
  d.onclose = () => { clearTimeout(SINT.temporizador); };
  await refrescarSintetico();
}

async function refrescarSintetico() {
  clearTimeout(SINT.temporizador);
  if (!E.proyecto || !$("#dlg-sintetico").open) return;
  try {
    SINT.estado = await api("GET", `/api/proyectos/${E.proyecto.id}/sintetico`);
  } catch (e) { $("#sintetico-cuerpo").innerHTML = `<p class="nota">${esc(e.message)}</p>`; return; }
  if (SINT.estado.fase === "hecho" && SINT.estado.resultado && !SINT.caso) SINT.caso = SINT.estado.resultado;
  pintarSintetico();
  if (SINT.estado.fase === "trabajando") SINT.temporizador = setTimeout(refrescarSintetico, 1500);
}

function pintarSintetico() {
  const e = SINT.estado || {};
  const el = $("#sintetico-cuerpo");
  const adm = E.proyecto.archivos.filter((a) => a.admitido);
  const previos = (e.previos || []).filter((x) => !SINT.caso || x.id !== SINT.caso.id);
  const listaPrevios = previos.length ? `<h3>Casos sintéticos anteriores</h3><ul class="sint-previos">${previos.map((x) =>
    `<li><span>${esc(x.fecha)} · ${x.hechos} hecho${x.hechos === 1 ? "" : "s"}</span><button type="button" class="boton-texto" data-sint-ver="${esc(x.id)}">Ver</button></li>`).join("")}</ul>` : "";
  if (e.fase === "trabajando") {
    el.innerHTML = `<div class="trabajo en-curso"><div class="trabajo-cab"><b><i class="punto-vivo"></i> Creando el caso sintético · ${Math.round((e.progreso || 0) * 100)} %</b>
      <button type="button" class="boton-texto peligro" id="sint-cancelar">Cancelar</button></div>
      <div class="progreso"><i style="width:${Math.round((e.progreso || 0) * 100)}%"></i></div><div class="trabajo-msg">${esc(e.mensaje || "")}</div></div>
      <p class="nota">Puede tardar unos minutos por cada documento largo. Puedes cerrar esta ventana: sigue trabajando y lo verás al volver a abrirla.</p>`;
    $("#sint-cancelar").onclick = async () => { await api("POST", `/api/proyectos/${E.proyecto.id}/sintetico/cancelar`, {}); refrescarSintetico(); };
    return;
  }
  if (SINT.caso) {
    const c = SINT.caso;
    const dudosos = c.hechos.filter((h) => (h.comprobar || []).length && !h.revisado).length + ((c.resumen_comprobar || []).length ? 1 : 0);
    el.innerHTML = `<div class="sint-listo"><b>Caso sintético listo</b> · ${c.hechos.length} hecho${c.hechos.length === 1 ? "" : "s"} de ${c.documentos.length} documento${c.documentos.length === 1 ? "" : "s"}.${dudosos ? ` <span class="sint-dudosos">${dudosos === 1 ? "Uno lleva" : dudosos + " llevan"} «comprobar»: alguna cifra no aparece tal cual en el original.</span>` : ""}</div>
      ${(c.faltan || []).length ? `<p class="sint-dudosos">Para un asunto de ${esc((c.nombre_plantilla || "").toLowerCase())} no constan: ${c.faltan.map(esc).join("; ")}.</p>` : ""}
      <div class="sint-botones">
        <button type="button" class="boton boton-principal" id="sint-revisar">Revisar y corregir</button>
        <button type="button" class="boton" id="sint-copiar">Copiar para otra IA</button>
        <button type="button" class="boton" data-sint-abrir="${esc(c.docx)}">Abrir el Word</button>
        <button type="button" class="boton" data-sint-abrir="${esc(c.pdf)}">Abrir el PDF</button>
        <button type="button" class="boton-texto" data-sint-mostrar="${esc(c.pdf)}">${EN_MAC ? "Ver en el Finder" : "Ver en su carpeta"}</button>
      </div>
      <pre class="sint-vista" tabindex="0">${esc(c.texto)}</pre>
      ${(c.discrepancias || []).length ? `<p class="sint-dudosos">${c.discrepancias.length === 1 ? "Un dato no coincide" : c.discrepancias.length + " datos no coinciden"} entre documentos (${c.discrepancias.map((d) => esc(d.dato.toLowerCase())).join(", ")}): están al final del informe para que los compruebes.</p>` : ""}
      ${(c.generalizado || []).length ? `<details class="sint-clave"><summary>Lo que se ha dicho de forma más general para que no se reconozca a la persona (solo lo ves tú)</summary>
        <ul>${c.generalizado.map((g) => `<li>«${esc(g.texto)}» → «${esc(g.generalizado)}»</li>`).join("")}</ul></details>` : ""}
      <details class="sint-clave"><summary>¿Qué archivo es cada «Doc.»? (solo lo ves tú, no va en el informe)</summary>
        <ul>${c.documentos.map((x) => `<li>Doc. ${x.n}: ${esc(x.nombre || "")}</li>`).join("")}</ul></details>
      <p class="nota">Antes de pegarlo en otra IA, léelo: si ves algo que identifique a alguien, bórralo en el Word o en el texto copiado.</p>
      <div class="sint-otra"><button type="button" class="boton-texto" id="sint-nuevo">Crear otro caso sintético</button></div>${listaPrevios}`;
    $("#sint-copiar").onclick = async () => { await copiarAlPortapapeles(c.texto); avisoFlotante("Caso sintético copiado. Pégalo en el chat de la IA."); };
    $("#sint-revisar").onclick = () => abrirRevisionSintetico(c);
    $("#sint-nuevo").onclick = () => { SINT.caso = null; SINT.estado = { ...e, fase: "nada" }; pintarSintetico(); };
  } else {
    const error = e.fase === "error" ? `<p class="aviso-error">${esc(e.mensaje || "")} ${esc(e.error || "")}</p>` : e.fase === "cancelado" ? `<p class="nota">Se canceló el último intento.</p>` : "";
    const docs = e.documentos || adm.map((a) => ({ id: a.id, nombre: a.rel || a.nombre }));
    const plantillas = e.plantillas || [{ id: "general", nombre: "General" }];
    el.innerHTML = `${error}
      <label class="campo">Tipo de asunto <select id="sint-plantilla">${plantillas.map((p) => `<option value="${esc(p.id)}"${p.id === e.plantilla_defecto ? " selected" : ""}>${esc(p.nombre)}</option>`).join("")}</select></label>
      <p class="nota">Según el asunto, el caso busca unos datos u otros (en una incapacidad, la profesión habitual y las limitaciones; en un despido, la causa, la fecha de efectos y el salario) y al final dice cuáles no constan.</p>
      <h3>Documentos que entran${docs.length > 1 ? ` · <button type="button" class="boton-texto" id="sint-todos">todos</button> · <button type="button" class="boton-texto" id="sint-ninguno">ninguno</button>` : ""}</h3>
      <div class="sint-docs">${docs.map((d) => `<label class="opcion"><input type="checkbox" data-sint-doc="${d.id}" checked> <span>${esc(d.nombre)}</span></label>`).join("")}</div>
      <p class="nota">Quita lo que no haga falta para el caso (nóminas repetidas, documentos de otro asunto): tarda menos y sale más limpio. Se leen los originales; no hace falta haberlos seudonimizado, aunque si ya lo están, lo tapado también se quita del caso.</p>
      <div class="sint-botones"><button type="button" class="boton boton-principal" id="sint-crear">Crear el caso sintético</button></div>${listaPrevios}`;
    const marcar = (v) => $$("[data-sint-doc]", el).forEach((c) => (c.checked = v));
    if ($("#sint-todos")) { $("#sint-todos").onclick = () => marcar(true); $("#sint-ninguno").onclick = () => marcar(false); }
    $("#sint-crear").onclick = async () => {
      const elegidos = $$("[data-sint-doc]", el).filter((c) => c.checked).map((c) => +c.dataset.sintDoc);
      if (!elegidos.length) return alerta("Marca al menos un documento.", "Sin documentos");
      try {
        SINT.caso = null;
        SINT.estado = await api("POST", `/api/proyectos/${E.proyecto.id}/sintetico`, {
          archivos: elegidos.length === docs.length ? [] : elegidos, plantilla: $("#sint-plantilla").value });
        pintarSintetico();
        SINT.temporizador = setTimeout(refrescarSintetico, 1000);
      } catch (err) { alerta(err.message); }
    };
  }
  $$("[data-sint-abrir]", el).forEach((b) => (b.onclick = () => api("POST", "/api/abrir", { ruta: b.dataset.sintAbrir }).catch((err) => alerta(err.message))));
  $$("[data-sint-mostrar]", el).forEach((b) => (b.onclick = () => api("POST", "/api/mostrar", { ruta: b.dataset.sintMostrar }).catch((err) => alerta(err.message))));
  $$("[data-sint-ver]", el).forEach((b) => (b.onclick = async () => {
    try { SINT.caso = await api("GET", `/api/proyectos/${E.proyecto.id}/sintetico/${b.dataset.sintVer}`); pintarSintetico(); }
    catch (err) { alerta(err.message); }
  }));
}

// ------------------------------------------------------------------ revisión del caso sintético

const REV = { caso: null, cambios: new Map(), resumen: null, actual: null, pagina: 1, paginas: 1 };
const RX_CIFRA = /\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d{2}\/\d{2}\/\d{4}/g;

function abrirRevisionSintetico(caso) {
  REV.caso = caso; REV.cambios = new Map(); REV.resumen = null; REV.actual = null;
  const d = $("#dlg-sint-revisar");
  $("#sint-rev-solo").checked = caso.hechos.some((h) => (h.comprobar || []).length && !h.revisado);
  $("#sint-rev-solo").onchange = pintarRevisionSintetico;
  $("#sint-rev-guardar").onclick = guardarRevisionSintetico;
  $("#sint-rev-pagina").innerHTML = `<p class="nota">Pulsa «Ver en el original» en un hecho: aquí verás la página de la que sale, con sus cifras y fechas señaladas en amarillo.</p>`;
  $("#sint-rev-titulo").textContent = "";
  d.onclose = () => { if (REV.cambios.size || REV.resumen !== null) avisoFlotante("Los cambios sin guardar se han descartado."); };
  pintarRevisionSintetico();
  if (!d.open) d.showModal();
}

function cambio(i) {
  if (!REV.cambios.has(i)) REV.cambios.set(i, { i });
  return REV.cambios.get(i);
}

function pintarRevisionSintetico() {
  const c = REV.caso, solo = $("#sint-rev-solo").checked;
  const dudosos = c.hechos.filter((h) => (h.comprobar || []).length && !h.revisado).length;
  $("#sint-rev-cuenta").textContent = dudosos ? `${dudosos} por comprobar` : "Nada pendiente de comprobar";
  const lista = $("#sint-rev-lista");
  const filas = c.hechos.map((h, i) => {
    const ch = REV.cambios.get(i) || {};
    const pendiente = (h.comprobar || []).length && !h.revisado && !ch.revisado;
    if (solo && !pendiente) return "";
    return `<div class="sint-hecho${pendiente ? " dudoso" : ""}${ch.borrar ? " borrado" : ""}${(h.revisado || ch.revisado) ? " revisado" : ""}${REV.actual === i ? " actual" : ""}" data-i="${i}">
      <div class="sint-hecho-cab"><input class="sint-fecha" value="${esc(ch.fecha !== undefined ? ch.fecha : h.fecha)}" placeholder="sin fecha" aria-label="Fecha">
        <span class="sint-fuente">Doc. ${h.doc} · pág. ${h.pagina}</span>
        ${pendiente ? `<span class="sint-aviso">Comprobar ${esc(h.comprobar.join(", "))}</span>` : (h.revisado || ch.revisado) ? `<span class="sint-ok">Revisado</span>` : ""}</div>
      <textarea class="sint-texto" rows="2" aria-label="Hecho">${esc(ch.hecho !== undefined ? ch.hecho : h.hecho)}</textarea>
      <div class="sint-hecho-botones"><button type="button" class="boton boton-chico" data-ver>Ver en el original</button>
        ${pendiente ? `<button type="button" class="boton-texto" data-bueno>Está bien</button>` : ""}
        <button type="button" class="boton-texto peligro" data-quitar>${ch.borrar ? "Volver a poner" : "Quitar"}</button></div>
    </div>`;
  }).join("");
  lista.innerHTML = `<details class="sint-rev-resumen"${REV.resumen !== null ? " open" : ""}><summary>Resumen del caso</summary>
      <textarea id="sint-rev-res" rows="7">${esc(REV.resumen !== null ? REV.resumen : c.resumen || "")}</textarea></details>`
    + (filas || `<p class="nota">No queda nada por comprobar. Quita la marca de arriba para ver todos los hechos.</p>`);
  $("#sint-rev-res").oninput = (ev) => (REV.resumen = ev.target.value);
  $$(".sint-hecho", lista).forEach((n) => {
    const i = +n.dataset.i;
    $(".sint-texto", n).oninput = (ev) => { cambio(i).hecho = ev.target.value; };
    $(".sint-fecha", n).oninput = (ev) => { cambio(i).fecha = ev.target.value; };
    $("[data-ver]", n).onclick = () => { REV.actual = i; $$(".sint-hecho.actual", lista).forEach((x) => x.classList.remove("actual")); n.classList.add("actual"); verOriginal(c.hechos[i], c.hechos[i].pagina); };
    const bueno = $("[data-bueno]", n);
    if (bueno) bueno.onclick = () => { cambio(i).revisado = true; pintarRevisionSintetico(); };
    $("[data-quitar]", n).onclick = () => { const ch = cambio(i); ch.borrar = !ch.borrar; pintarRevisionSintetico(); };
  });
  $("#sint-rev-guardar").disabled = false;
}

async function verOriginal(h, pagina) {
  const c = REV.caso, cont = $("#sint-rev-pagina");
  REV.pagina = pagina;
  const marcar = [...new Set([...(h.hecho.match(RX_CIFRA) || []), ...(/^\d{2}\/\d{2}\/\d{4}$/.test(h.fecha || "") ? [h.fecha] : []), ...(h.comprobar || [])])];
  const doc = c.documentos.find((d) => d.n === h.doc) || {};
  $("#sint-rev-titulo").innerHTML = `<b>Doc. ${h.doc}</b> · ${esc(doc.nombre || "")} · pág. ${pagina} de ${doc.paginas || "?"}
    <span class="hueco"></span><button type="button" class="boton-texto" id="sint-rev-ant"${pagina <= 1 ? " disabled" : ""}>◀ Anterior</button>
    <button type="button" class="boton-texto" id="sint-rev-sig"${pagina >= (doc.paginas || 1) ? " disabled" : ""}>Siguiente ▶</button>`;
  $("#sint-rev-ant").onclick = () => verOriginal(h, pagina - 1);
  $("#sint-rev-sig").onclick = () => verOriginal(h, pagina + 1);
  cont.innerHTML = `<p class="nota">Cargando la página…</p>`;
  const url = `${E.conexion.base}/api/proyectos/${E.proyecto.id}/sintetico/${c.id}/original?doc=${h.doc}&pag=${pagina}&marcar=${encodeURIComponent(marcar.join("|"))}`;
  try {
    const r = await fetch(url, { headers: { "X-Seudonimo-Token": E.conexion.token } });
    if (!r.ok) { let m = "No he podido abrir el original."; try { m = (await r.json()).error || m; } catch (e) { /* */ } cont.innerHTML = `<p class="aviso-error">${esc(m)}</p>`; return; }
    if ((r.headers.get("Content-Type") || "").startsWith("image/")) {
      const n = +(r.headers.get("X-Marcas") || 0);
      cont.innerHTML = `<p class="nota">${marcar.length ? (n ? "Señalado en amarillo: " + marcar.map(esc).join(", ") + "." : "No encuentro " + marcar.map(esc).join(", ") + " en esta página: búscalo tú o mira la página de al lado.") : ""}</p><img alt="Página ${pagina} del original">`;
      $("img", cont).src = URL.createObjectURL(await r.blob());
    } else {
      const d = await r.json();
      let t = esc(d.texto || "");
      marcar.forEach((m) => { t = t.split(esc(m)).join(`<mark>${esc(m)}</mark>`); });
      cont.innerHTML = `<pre class="sint-rev-texto">${t}</pre>`;
    }
  } catch (e) { cont.innerHTML = `<p class="aviso-error">${esc(e.message)}</p>`; }
}

async function guardarRevisionSintetico() {
  const cambios = [...REV.cambios.values()].filter((ch) => Object.keys(ch).length > 1);
  if (!cambios.length && REV.resumen === null) return avisoFlotante("No hay cambios que guardar.");
  const b = $("#sint-rev-guardar"); b.disabled = true; b.textContent = "Guardando…";
  try {
    const cuerpo = { hechos: cambios };
    if (REV.resumen !== null) cuerpo.resumen = REV.resumen;
    const caso = await api("PATCH", `/api/proyectos/${E.proyecto.id}/sintetico/${REV.caso.id}`, cuerpo);
    REV.caso = caso; REV.cambios = new Map(); REV.resumen = null;
    SINT.caso = caso;
    pintarRevisionSintetico();
    if ($("#dlg-sintetico").open) pintarSintetico();
    avisoFlotante("Guardado. El Word y el PDF ya llevan las correcciones.");
  } catch (e) { alerta(e.message); }
  b.textContent = "Guardar cambios"; b.disabled = false;
}

async function copiarParaIA() {
  const r = await api("POST", `/api/proyectos/${E.proyecto.id}/copias/texto`, {});
  await copiarAlPortapapeles(r.texto);
  const miles = Math.round(r.caracteres / 1000);
  avisoFlotante(`Copiado: ${r.documentos} documento${r.documentos === 1 ? "" : "s"} seudonimizado${r.documentos === 1 ? "" : "s"} (${miles || 1} mil caracteres). Pégalo en el chat de la IA.`);
}

function abrirNombres() {
  const d = $("#dlg-nombres");
  if (E.proyecto.tabla !== "cifrada") return alerta("Este expediente no guarda la clave para recuperar los nombres, así que no se pueden poner. Actívala en «Ajustes del expediente» (Más opciones) para los próximos trabajos.", "Sin clave");
  $("#nombres-entrada").value = "";
  $("#nombres-salida").value = "";
  $("#nombres-resumen").textContent = "";
  $("#nombres-copiar").disabled = true;
  let t = null;
  $("#nombres-entrada").oninput = () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const texto = $("#nombres-entrada").value;
      if (!texto.trim()) { $("#nombres-salida").value = ""; $("#nombres-resumen").textContent = ""; $("#nombres-copiar").disabled = true; return; }
      try {
        const r = await api("POST", `/api/proyectos/${E.proyecto.id}/reidentificar`, { texto });
        $("#nombres-salida").value = r.texto;
        $("#nombres-copiar").disabled = false;
        $("#nombres-resumen").textContent = `${r.sustituidos} etiqueta${r.sustituidos === 1 ? "" : "s"} sustituida${r.sustituidos === 1 ? "" : "s"} (${r.distintos} dato${r.distintos === 1 ? "" : "s"} distinto${r.distintos === 1 ? "" : "s"}).`
          + (r.desconocidos.length ? ` Estas etiquetas no son de este expediente: ${r.desconocidos.join(", ")}.` : "");
      } catch (e) { $("#nombres-resumen").textContent = e.message; }
    }, 250);
  };
  $("#nombres-copiar").onclick = async () => { await copiarAlPortapapeles($("#nombres-salida").value); avisoFlotante("Copiado con los datos reales."); };
  d.showModal();
}

// ------------------------------------------------------------------ listas del despacho

const LISTAS = { nunca: [], siempre: [], etiquetas: {} };

async function abrirListas() {
  const [l, pl] = await Promise.all([api("GET", "/api/listas"), api("GET", "/api/plantillas")]);
  LISTAS.nunca = l.nunca || []; LISTAS.siempre = l.siempre || []; LISTAS.etiquetas = pl.etiquetas;
  $("#siempre-tipo").innerHTML = Object.entries(pl.etiquetas).map(([k, v]) => `<option value="${k}"${k === "PERSONA" ? " selected" : ""}>${esc(v)}</option>`).join("");
  pintarListas();
  const anadir = (cual) => {
    const inp = $(`#${cual}-texto`);
    const texto = inp.value.trim();
    if (texto.length < 2) return;
    if (LISTAS[cual].some((x) => x.texto.toLowerCase() === texto.toLowerCase())) { inp.value = ""; return; }
    LISTAS[cual].unshift(cual === "siempre" ? { texto, tipo: $("#siempre-tipo").value } : { texto });
    inp.value = "";
    inp.focus();
    pintarListas();
  };
  $("#nunca-anadir").onclick = () => anadir("nunca");
  $("#siempre-anadir").onclick = () => anadir("siempre");
  $("#nunca-texto").onkeydown = (ev) => { if (ev.key === "Enter") { ev.preventDefault(); anadir("nunca"); } };
  $("#siempre-texto").onkeydown = (ev) => { if (ev.key === "Enter") { ev.preventDefault(); anadir("siempre"); } };
  const d = $("#dlg-listas");
  d.showModal();
  d.onclose = async () => {
    if (d.returnValue !== "guardar") return;
    try { await api("PUT", "/api/listas", { nunca: LISTAS.nunca, siempre: LISTAS.siempre }); avisoFlotante("Listas guardadas."); }
    catch (e) { alerta(e.message); }
  };
}

function pintarListas() {
  const fila = (cual, x, i) => `<li><span>${esc(x.texto)}</span>${x.tipo ? `<span class="chip">${esc(LISTAS.etiquetas[x.tipo] || x.tipo)}</span>` : ""}
    <button type="button" class="boton-texto" data-quitar-lista="${cual}:${i}" title="Quitar de la lista">Quitar</button></li>`;
  $("#nunca-lista").innerHTML = LISTAS.nunca.map((x, i) => fila("nunca", x, i)).join("") || `<li class="nota">Vacía.</li>`;
  $("#siempre-lista").innerHTML = LISTAS.siempre.map((x, i) => fila("siempre", x, i)).join("") || `<li class="nota">Vacía.</li>`;
}

// ------------------------------------------------------------------ panel redimensionable

function enlazarTirador() {
  const t = $("#tirador");
  const fijar = (w) => {
    w = Math.max(300, Math.min(w, Math.round(innerWidth * 0.55), 760));
    document.documentElement.style.setProperty("--ancho-panel", w + "px");
    try { localStorage.setItem("seudonimo.anchoPanel", String(w)); } catch (e) { /* sin almacenamiento */ }
  };
  try { const w = +localStorage.getItem("seudonimo.anchoPanel"); if (w) fijar(w); } catch (e) { /* sin almacenamiento */ }
  t.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    t.setPointerCapture(ev.pointerId);
    document.body.classList.add("arrastrando");
    const mover = (e) => fijar(innerWidth - e.clientX);
    const soltar = () => { t.removeEventListener("pointermove", mover); document.body.classList.remove("arrastrando"); };
    t.addEventListener("pointermove", mover);
    t.addEventListener("pointerup", soltar, { once: true });
  });
  t.addEventListener("keydown", (ev) => {
    const w = $("#panel").offsetWidth;
    if (ev.key === "ArrowLeft") fijar(w + 24);
    if (ev.key === "ArrowRight") fijar(w - 24);
  });
  t.addEventListener("dblclick", () => fijar($("#panel").offsetWidth < 500 ? 560 : 400));
}

// ------------------------------------------------------------------ cola de trabajos (todos los proyectos)

async function refrescarCola() {
  clearTimeout(E.colaReloj);
  let activos = [];
  try {
    activos = await api("GET", "/api/trabajos/activos");
    // la lista de proyectos puede cambiar desde fuera (carpeta vigilada, otro proceso): se refresca
    const lista = await api("GET", "/api/proyectos");
    const firma = (l) => l.map((p) => p.id + ":" + p.nombre).sort().join("|");
    if (firma(lista) !== firma(E.proyectos)) { E.proyectos = lista; pintarLateral(); }
  } catch (e) { /* servicio ocupado: se reintenta */ }
  const el = $("#cola");
  if (!activos.length) { el.hidden = true; }
  else {
    const curso = activos.find((t) => t.estado === "procesando") || activos[0];
    const enCola = activos.length - 1;
    el.hidden = false;
    el.dataset.colaProyecto = curso.proyecto;
    el.innerHTML = `<span class="cola-titulo"><i class="punto-vivo"></i>${({ transcripcion: "Transcribiendo", resumen: "Haciendo el resumen", ordenar: "Ordenando", comparar: "Comparando", rellenar: "Rellenando" })[curso.tipo] || "Seudonimizando"} · ${Math.round(curso.progreso * 100)} %</span>
      <span class="cola-detalle">${esc(curso.nombre_proyecto)}${enCola ? ` · ${enCola} más en cola` : ""}</span>
      <span class="progreso"><i style="width:${Math.round(curso.progreso * 100)}%"></i></span>`;
    el.title = activos.map((t, i) => `${i ? "En cola" : "En curso"}: ${t.nombre_proyecto} (${t.tipo === "transcripcion" ? "transcripción de " + (t.nombre || "una grabación") : t.tipo ? t.nombre : t.documentos + " documento" + (t.documentos === 1 ? "" : "s")})`).join("\n");
  }
  E.colaReloj = setTimeout(refrescarCola, activos.length ? 4000 : 12000);
}

// ------------------------------------------------------------------ actualizaciones

const PAGINA_VERSIONES = "https://github.com/josemagarciaruiz-cmd/seudonimo/releases";

async function acercaDe() {
  const actual = E.salud?.version || "";
  let r = null;
  try { r = await api("GET", "/api/actualizacion"); } catch (e) { /* sin conexión */ }
  const texto = r && r.nueva ? `Tienes instalada la versión ${actual}. Hay una más reciente: la ${r.version}.`
    : r && r.version ? `Tienes instalada la versión ${actual}, que es la última publicada.`
    : `Tienes instalada la versión ${actual}. No he podido consultar si hay otra más reciente (¿sin conexión?).`;
  if (r && r.nueva) { ACTUALIZACION = r; pintarActualizacion(); }
  const ok = await confirmar(`Seudónimo ${actual}`, texto + "\n\nLas versiones publicadas, con sus novedades, están en GitHub.",
    r && r.nueva ? "Actualizar ahora" : "Ver las versiones en GitHub");
  if (!ok) return;
  if (r && r.nueva) return actualizarAhora();
  await api("POST", "/api/actualizacion/descargar", { url: PAGINA_VERSIONES });
}

let ACTUALIZACION = null;

async function buscarActualizacion() {
  try {
    const r = await api("GET", "/api/actualizacion");
    ACTUALIZACION = r.nueva ? r : null;
  } catch (e) { return; }   // sin conexión: nada que avisar
  pintarActualizacion();
  clearTimeout(E.relojAct);
  E.relojAct = setTimeout(buscarActualizacion, 6 * 3600 * 1000);   // y cada seis horas
}

function pintarActualizacion() {
  const r = ACTUALIZACION;
  const banda = $("#banda-actualizacion"), lateral = $("#actualizacion");
  banda.hidden = lateral.hidden = !r || E.actualizacionOculta === r?.version;
  if (!r) return;
  lateral.innerHTML = `<b>Actualización disponible</b><span>Versión ${esc(r.version)} · pulsa para actualizar</span>`;
  lateral.onclick = actualizarAhora;
  banda.innerHTML = `<span class="act-icono" aria-hidden="true">⬆</span>
    <span class="act-texto"><b>Actualización disponible:</b> Seudónimo ${esc(r.version)} (tienes la ${esc(r.actual)}).</span>
    <button class="boton boton-actualizar" data-act="instalar">Actualizar</button>
    <button class="boton-texto" data-act="novedades">Novedades</button>
    <button class="boton-texto cerrar-banda" data-act="ocultar" title="Ocultar hasta la próxima vez" aria-label="Ocultar">✕</button>`;
  banda.onclick = (ev) => {
    const a = ev.target.closest("[data-act]")?.dataset.act;
    if (a === "instalar") actualizarAhora();
    else if (a === "novedades") alerta((r.notas || "Sin notas.").replace(/[*#`]/g, "").trim(), `Novedades de la ${r.version}`);
    else if (a === "ocultar") { E.actualizacionOculta = r.version; pintarActualizacion(); }
  };
}

async function actualizarAhora() {
  const r = ACTUALIZACION;
  if (!r) return;
  if (!r.instalable) {
    const ok = await confirmar(`Actualizar a la ${r.version}`, "Se abrirá la descarga en el navegador. Después, instálala igual que la primera vez: tus expedientes y datos se conservan.", "Descargar");
    if (ok) await api("POST", "/api/actualizacion/descargar", { url: r.descarga || PAGINA_VERSIONES });
    return;
  }
  const ok = await confirmar(`Actualizar a la ${r.version}`,
    "Seudónimo descargará la versión nueva desde GitHub, comprobará que el archivo es el publicado, se cerrará y volverá a abrirse ya actualizado. Tarda un minuto. Tus expedientes, conversaciones y datos se conservan.", "Actualizar ahora");
  if (!ok) return;
  try { await api("POST", "/api/actualizacion/instalar"); } catch (e) { return alerta(e.message); }
  const banda = $("#banda-actualizacion");
  const seguir = async () => {
    let s;
    try { s = await api("GET", "/api/actualizacion/estado"); } catch (e) { return; }   // la aplicación ya se está cerrando
    if (s.fase === "error") { banda.innerHTML = `<span class="act-texto">${esc(s.error)}</span>`; return; }
    banda.innerHTML = `<span class="act-icono" aria-hidden="true">⬆</span><span class="act-texto">${esc(s.mensaje || "Actualizando…")}</span>
      <span class="progreso act-progreso"><i style="width:${Math.round((s.progreso || 0) * 100)}%"></i></span>`;
    setTimeout(seguir, 800);
  };
  seguir();
}

// ------------------------------------------------------------------ eventos

function enlazar() {
  $("#nuevo-proyecto").onclick = () => abrirDialogoProyecto(false);
  $("#ajustes").onclick = (ev) => { ev.stopPropagation(); menuAjustes($("#ajustes")); };
  $("#menu-expediente").onclick = (ev) => { ev.stopPropagation(); menuExpediente($("#menu-expediente")); };
  $("#version").onclick = () => acercaDe().catch((e) => alerta(e.message));
  $("#cola").onclick = async () => {
    const pid = +$("#cola").dataset.colaProyecto;
    if (pid && (!E.proyecto || E.proyecto.id !== pid)) await abrirProyecto(pid);
    mostrarPestana("operaciones");
  };

  $("#mesa-cerrar").onclick = cerrarMesa;
  $("#mesa-repasar").onclick = () => repasarPaginas().catch((e) => alerta(e.message));
  $("#mesa-datos-toggle").onclick = () => alternarDatosMesa();

  try { MESA.datosAbiertos = !!localStorage.getItem("seudonimo.datosMesa"); } catch (e) { /* sin almacenamiento */ }
  $("#mesa-contexto").onclick = () => MESA.actual && riesgoContexto(MESA.actual.id).catch((e) => alerta(e.message));
  $("#mesa-abrir").onclick = () => MESA.actual && api("POST", "/api/abrir", { ruta: MESA.actual.ruta }).catch((e) => alerta(e.message));
  $("#mesa-finder").textContent = EN_MAC ? "Ver en el Finder" : "Ver en su carpeta";
  $("#mesa-finder").onclick = () => MESA.actual && api("POST", "/api/mostrar", { ruta: MESA.actual.ruta }).catch((e) => alerta(e.message));
  $("#mesa-guardar").onclick = () => MESA.actual && guardarEn([MESA.actual.ruta]).catch((e) => alerta(e.message));
  $("#mesa-texto").addEventListener("mouseup", () => setTimeout(popTapar, 0));
  $("#mesa-paginas").addEventListener("mouseup", () => setTimeout(popTapar, 0));
  $("#mesa-hoja").addEventListener("scroll", () => { $("#mesa-pop").hidden = true; });
  enlazarTirador();
  $("#alternar-panel").onclick = () => {
    const app = $("#app");
    app.classList.toggle("sin-panel");
    $("#alternar-panel").setAttribute("aria-expanded", String(!app.classList.contains("sin-panel")));
  };

  const entrada = $("#entrada");
  entrada.addEventListener("input", () => { entrada.style.height = "auto"; entrada.style.height = Math.min(entrada.scrollHeight, 240) + "px"; });
  entrada.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); $("#redactor").requestSubmit(); }
  });
  $("#redactor").onsubmit = (ev) => { ev.preventDefault(); const t = entrada.value; entrada.value = ""; entrada.style.height = "auto"; enviar(t); };
  $("#dictar").onclick = () => alternarDictado().catch((e) => alerta(e.message));
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && DICTADO.estado === "grabando") cancelarDictado();
    // ⌘/Ctrl + Mayúsculas + D: empezar o terminar de dictar
    if ((ev.metaKey || ev.ctrlKey) && ev.shiftKey && ev.key.toLowerCase() === "d" && !$("#redactor").hidden) { ev.preventDefault(); alternarDictado().catch((e) => alerta(e.message)); }
  });

  $("#elegir-salida").onclick = async () => {
    const r = await elegir("carpeta_salida");
    if (r[0]) { $("#form-proyecto").salida.value = r[0]; $("#form-proyecto").guardar.value = "carpeta"; }
  };
  $("#borrar-proyecto").onclick = () => eliminarProyecto(E.proyecto.id);
  $("#descargar-libre").onclick = async () => {
    const n = $("#modelo-libre").value.trim();
    if (!n) return;
    try { await api("POST", "/api/modelos/descargar", { nombre: n }); $("#modelo-libre").value = ""; await refrescarModelos(); pintarModelos(); } catch (e) { alerta(e.message); }
  };

  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape") return;
    cerrarMenu();
    if (!$("#mesa").hidden && !document.querySelector("dialog[open]")) {
      ev.preventDefault();
      if (!$("#mesa-pop").hidden) $("#mesa-pop").hidden = true; else setTimeout(cerrarMesa, 0);
    }
  });
  document.addEventListener("click", async (ev) => {
    if (!ev.target.closest("#menu")) cerrarMenu();
    if (!ev.target.closest("#mesa-pop") && !ev.target.closest(".marca") && !ev.target.closest(".capa") && !getSelection().toString()) {
      $("#mesa-pop").hidden = true;
      $$("#mesa-paginas .pal.elegida").forEach((n) => n.classList.remove("elegida"));
    }
    const b = ev.target.closest("button, [data-proyecto]");
    if (!b) return;
    const d = b.dataset;
    try {
      if (d.menuProyecto) { ev.stopPropagation(); menuProyecto(b, +d.menuProyecto); }
      else if (d.menuConv) { ev.stopPropagation(); menuConversacion(b, +d.menuConv); }
      else if (d.proyecto) await abrirProyecto(+d.proyecto);
      else if (d.conv) await abrirConversacion(+d.conv);
      else if (d.nuevaConv) await nuevaConversacion();
      else if (d.sugerencia) enviar(d.sugerencia);
      else if (d.rellenar) rellenar(d.rellenar);
      else if (d.copiarMsg !== undefined) { await copiarAlPortapapeles(b.closest(".msg").querySelector(".prosa").innerText.trim()); avisoFlotante("Respuesta copiada."); }
      else if (d.menuCopia) { ev.stopPropagation(); menuCopia(b); }
      else if (d.transcribir) abrirTranscribir(+d.transcribir);
      else if (d.transRevisar) await abrirTranscripcion(d.transRevisar);
      else if (d.transSeud) await seudonimizarTranscripcion(d.transSeud);
      else if (d.transCancelar) { await api("POST", "/api/transcripcion/cancelar"); refrescarTranscripciones(); }
      else if (d.menuTrans) { ev.stopPropagation(); menuTranscripcion(b); }
      else if (d.quitarCarpeta) { await api("DELETE", `/api/proyectos/${E.proyecto.id}/carpetas/${d.quitarCarpeta}`); E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`); pintarArchivos(); }
      else if (d.cancelar) { await api("POST", `/api/trabajos/${d.cancelar}/cancelar`); avisoFlotante("Cancelado. Lo ya terminado se conserva."); refrescarOperaciones(); }
      else if (d.abrir) await api("POST", "/api/abrir", { ruta: d.abrir });
      else if (d.mostrar) await api("POST", "/api/mostrar", { ruta: d.mostrar });
      else if (d.contexto) await riesgoContexto(+d.contexto);
      else if (d.guardarEn) await guardarEn(d.guardarEn.split("\n"));
      else if (d.descartarEnt || d.reactivarEnt) {
        if (MESA.trabajo) return;
        await cambiarEntidadMesa(+(d.descartarEnt || d.reactivarEnt), d.descartarEnt ? "descartar" : "reactivar");
      }
      else if ("actualizarCopia" in d) { if (MESA.actual && !MESA.trabajo) await rehacer([MESA.actual.id]); }
      else if (d.quitarZona) { if (!MESA.trabajo) await quitarZona(d.quitarZona); }
      else if (d.marca) popMarca(b);
      else if (d.mesaDoc) await verCopia(+d.mesaDoc);
      else if (d.revisar) await abrirMesa(+d.revisar);
      else if (d.quitarLista) { const [cual, i] = d.quitarLista.split(":"); LISTAS[cual].splice(+i, 1); pintarListas(); }
      else if (d.descargar) { await api("POST", "/api/modelos/descargar", { nombre: d.descargar }); await refrescarModelos(); pintarModelos(); }
      else if (d.defecto) { await api("POST", "/api/modelos/defecto", { nombre: d.defecto }); await refrescarModelos(); pintarModelos(); }
      else if (d.vozDescargar) { await api("POST", "/api/voz/descargar", { nombre: d.vozDescargar }); seguirDescargaVoz(); }
      else if (d.vozUsar) pintarVoz(await api("POST", "/api/voz/modelo", { nombre: d.vozUsar }));
      else if (d.licencia) await verLicencia(d.licencia);
      else if (d.borrarModelo) {
        if (await confirmar("Borrar el modelo", `Se borrará ${d.borrarModelo} de este ordenador y se liberará su espacio. Podrás volver a descargarlo.`, "Borrar")) {
          await api("DELETE", "/api/modelos", { nombre: d.borrarModelo }); await refrescarModelos(); pintarModelos();
        }
      }
      else if (d.accion) await accion(d.accion, b);
    } catch (e) { alerta(e.message); }
  });
}

async function accion(a, boton = null) {
  if (a === "nuevo-proyecto") abrirDialogoProyecto(false);
  else if (a === "abrir-modelos") abrirModelos();
  else if (a === "ver-equipo") await verEquipo();
  else if (a === "recomprobar-equipo") await refrescarEquipo();
  else if (a === "adjuntar-carpeta") anadirRutas(await elegir("carpeta"));
  else if (a === "adjuntar-archivos") anadirRutas(await elegir("archivos"));
  else if (a === "actualizar-carpetas") { await api("POST", `/api/proyectos/${E.proyecto.id}/carpetas/actualizar`); E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`); pintarArchivos(); }
  else if (a === "instalar-ollama") {
    await api("POST", "/api/instalacion/ollama");
    const b = $("#aviso-banda");
    const seguir = async () => {
      const s = await api("GET", "/api/instalacion");
      b.innerHTML = `<span>${esc(s.error || s.mensaje || "Instalando Ollama…")}</span>`;
      if (s.fase === "trabajando") setTimeout(seguir, 1500); else { await refrescarSalud(); await refrescarModelos(); refrescarEquipo(); }
    };
    seguir();
  }
  else if (a === "abrir-mesa") await abrirMesa();
  else if (a === "ver-resultados") await mostrarPestana();
  else if (a === "caso-sintetico") await abrirSintetico();
  else if (a === "herramientas") abrirHerramientas();
  else if (a === "ejemplo") await abrirEjemplo();
  else if (a === "novedades") mostrarNovedades(true);
  else if (a === "menu-anadir") abrirMenu(boton || $('[data-accion="menu-anadir"]'), [
    { texto: "Una carpeta…", accion: async () => anadirRutas(await elegir("carpeta")) },
    { texto: "Archivos sueltos…", accion: async () => anadirRutas(await elegir("archivos")) },
  ]);
  else if (a === "expediente-desde-carpeta") await expedienteDesde(await elegir("carpeta"));
  else if (a === "guia-vista") { try { localStorage.setItem("seudonimo.guia", "1"); } catch (e) { /* sin almacenamiento */ } pintarArchivos(); }
  else if (a === "cambiar-destino") abrirDialogoProyecto(true);
  else if (a === "seudonimizar-pendientes") {
    const pend = pendientes();
    if (!pend.length) return;
    if (!E.conversacion) {
      const c = await api("POST", `/api/proyectos/${E.proyecto.id}/conversaciones`, { titulo: `Seudonimización · ${new Date().toLocaleDateString("es-ES")}` });
      E.conversacion = c.id;
    }
    await api("POST", `/api/proyectos/${E.proyecto.id}/trabajos`, { archivos: pend.map((x) => x.id), perfil: fondo() ? "intensivo" : "estandar", conversacion: E.conversacion });
    E.proyecto = await api("GET", `/api/proyectos/${E.proyecto.id}`);
    pintarArchivos();
    await refrescarConversaciones();
    mostrarPestana("operaciones");
    await refrescarOperaciones();
    if ($("#hilo .vacio")) pintarVacioProyecto();
    avisoFlotante(`Seudonimizando ${pend.length === 1 ? "el documento" : pend.length + " documentos"}. Los originales no se tocan; puedes cancelarlo en la lista.`);
  }
  else if (a === "exportar-tabla") {
    const ok = await confirmar("Exportar la lista de nombres y etiquetas", "Es una hoja con cada etiqueta y el dato real al que sustituye: permite deshacer la seudonimización. Guárdala en el expediente, fuera de carpetas sincronizadas, y no la subas nunca a ninguna IA.", "Elegir dónde guardarla");
    if (!ok) return;
    const r = await elegir("guardar");
    if (!r[0]) return;
    const res = await api("POST", `/api/proyectos/${E.proyecto.id}/tabla/exportar`, { ruta: r[0] });
    if (res.sincronizada) alerta("La lista se ha guardado en una carpeta que parece sincronizada con la nube. Muévela a una carpeta local.", "Lista exportada");
  }
}

iniciar();
