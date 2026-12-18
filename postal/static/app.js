"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

// Estado de la interfaz (el de verdad vive en el servidor: proyecto.json).
const E = {
  datos: null, // respuesta de /api/estado
  persona: null, // id de la persona elegida
  caja: null, // [x0, y0, x1, y1] de la cabeza, en píxeles de la escena
  trabajo: null, // candidatos de la cara en curso
  candidato: null,
  previa: null, // {persona, img, x, y, lado}: parche que se está probando
  escala: 1,
  arrastre: null,
  dibujoN: 0,
  procesoN: 0,
  controlesListos: false,
  av: {}, // persona -> {trabajo, candidatos, elegido}
  es: null, // {trabajo, candidatos, elegido}
};

// ------------------------------------------------------------------ utilidades

const cacheImg = new Map();
function cargarImagen(src) {
  if (!cacheImg.has(src)) {
    cacheImg.set(src, new Promise((ok, mal) => {
      const i = new Image();
      i.onload = () => ok(i);
      i.onerror = () => { cacheImg.delete(src); mal(new Error("No se pudo cargar " + src)); };
      i.src = src;
    }));
  }
  return cacheImg.get(src);
}

function cargarDataUrl(src) {
  return new Promise((ok, mal) => { const i = new Image(); i.onload = () => ok(i); i.onerror = mal; i.src = src; });
}

function escapar(t) {
  return String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const dinero = (n) => `${n.toFixed(2).replace(".", ",")} $`;
const dinero3 = (n) => `${n.toFixed(3).replace(".", ",")} $`;

function textoError(datos, status) {
  const d = datos && datos.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join("; ");
  return d || `Error ${status}`;
}

async function api(ruta, cuerpo) {
  const op = { method: cuerpo === undefined ? "GET" : "POST", headers: {} };
  if (cuerpo instanceof FormData) op.body = cuerpo;
  else if (cuerpo !== undefined) {
    op.headers["Content-Type"] = "application/json";
    op.body = JSON.stringify(cuerpo);
  }
  const r = await fetch(ruta, op);
  let datos = null;
  try { datos = await r.json(); } catch { /* respuesta sin JSON */ }
  if (!r.ok) throw new Error(textoError(datos, r.status));
  return datos;
}

let temporizadorAviso = null;
function avisar(html, error = false, ms = 5000) {
  const a = $("#aviso");
  a.innerHTML = html;
  a.className = "aviso" + (error ? " error" : "");
  a.hidden = false;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => { a.hidden = true; }, error ? Math.max(ms, 9000) : ms);
}

async function conCarga(texto, fn) {
  $("#cargando-texto").textContent = texto;
  $("#cargando").hidden = false;
  try {
    return await fn();
  } catch (e) {
    avisar(escapar(e.message), true);
  } finally {
    $("#cargando").hidden = true;
  }
}

function opciones(sel, valores, elegido) {
  sel.innerHTML = valores.map(([v, t]) => `<option value="${escapar(v)}">${escapar(t)}</option>`).join("");
  if (elegido != null) sel.value = elegido;
}

function personaActual() {
  return E.datos?.personas.find((p) => p.id === E.persona) || null;
}

function cajaRecorte([x0, y0, x1, y1], contexto, ancho, alto) {
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  let lado = Math.round(Math.max(x1 - x0, y1 - y0) * contexto);
  lado = Math.max(64, Math.min(lado, ancho, alto));
  const x = Math.min(Math.max(0, Math.round(cx - lado / 2)), ancho - lado);
  const y = Math.min(Math.max(0, Math.round(cy - lado / 2)), alto - lado);
  return [x, y, lado];
}

// ------------------------------------------------------------------ estado general

async function refrescar() {
  aplicarEstado(await api("/api/estado"));
}

function aplicarEstado(d) {
  E.datos = d;
  if (!E.controlesListos) prepararControles();
  if (E.persona && !personaActual()) E.persona = null;
  pintarCabecera();
  pintarPersonas();
  pintarCapas();
  pintarAvatares();
  pintarEscenasGuardadas();
  actualizarEstimaciones();
  actualizarAyuda();
  dibujar();
}

function pintarCabecera(gastos) {
  const d = E.datos;
  if (gastos) d.gastos = gastos;
  const modo = $("#modo");
  modo.textContent = d.modo === "real" ? "REAL · gasta dinero" : "SIMULADO · no gasta";
  modo.className = "modo " + d.modo;
  const g = d.gastos;
  const alto = g.real > d.presupuesto * 0.8 ? "alto" : "";
  let html = `Gastado <b class="${alto}">${dinero(g.real)}</b> de ${dinero(d.presupuesto)}`;
  if (g.llamadas_simuladas) {
    html += ` · simulado: ${dinero(g.simulado)} en ${g.llamadas_simuladas} llamadas (lo que habría costado)`;
  }
  $("#gasto").innerHTML = html;
}

function prepararControles() {
  const d = E.datos, a = d.ajustes;
  const modelos = Object.entries(d.precios).map(([id, p]) => [id, p.nombre]);
  const tamanos = d.tamanos.map((t) => [t, t]);
  opciones($("#cara-modelo"), modelos, a.modelo_iterar);
  opciones($("#cara-tamano"), tamanos.slice(0, 2), a.tamano_cara);
  opciones($("#av-modelo"), modelos, a.modelo_iterar);
  opciones($("#av-tamano"), tamanos.slice(0, 2), a.tamano_avatar);
  opciones($("#es-modelo"), modelos, a.modelo_final);
  opciones($("#es-tamano"), tamanos, a.tamano_escena);
  opciones($("#es-aspecto"), d.aspectos.map((x) => [x, x]), a.aspecto_escena);
  $("#contexto").value = a.contexto;
  $("#escala").value = a.escala_mascara;
  $("#difuminado").value = a.difuminado;
  $("#estilo").value = a.estilo;
  $("#descripcion").value = a.descripcion_escena;
  actualizarSalidas();
  E.controlesListos = true;
}

function actualizarSalidas() {
  $("#contexto-val").textContent = (+$("#contexto").value).toFixed(1) + "×";
  $("#escala-val").textContent = (+$("#escala").value).toFixed(2);
  $("#difuminado-val").textContent = (+$("#difuminado").value).toFixed(2);
}

function estimar(modelo, tamano, nImagenes) {
  const p = E.datos.precios[modelo], e = E.datos.estimacion;
  const salida = (p.tokens_imagen[tamano] * p.imagen_salida) / 1e6;
  const entrada = ((nImagenes * e.tokens_imagen_entrada + e.tokens_prompt) * p.entrada) / 1e6;
  return salida + entrada + (e.tokens_pensamiento * p.texto_salida) / 1e6;
}

function textoEstimacion(porLlamada, n) {
  const sim = E.datos.modo === "simulado" ? " · en simulado no se cobra" : "";
  return `≈ ${dinero3(porLlamada * n)} (${n} × ${dinero3(porLlamada)})${sim}`;
}

function actualizarEstimaciones() {
  if (!E.datos) return;
  const p = personaActual();
  if (p) {
    const n = 1 + (p.avatar ? 1 : 0) + Math.min(E.datos.estimacion.fotos_por_cara, p.n_fotos);
    $("#cara-estimacion").textContent = textoEstimacion(
      estimar($("#cara-modelo").value, $("#cara-tamano").value, n), +$("#cara-n").value);
  } else {
    $("#cara-estimacion").textContent = "";
  }
  $("#es-estimacion").textContent = textoEstimacion(
    estimar($("#es-modelo").value, $("#es-tamano").value, 0), +$("#es-n").value);
  $("#btn-generar").disabled = !(p && E.caja && E.datos.escena);
}

function actualizarAyuda() {
  const ayuda = $("#ayuda-lienzo");
  const p = personaActual();
  if (!E.datos?.escena) ayuda.textContent = "";
  else if (!p) ayuda.textContent = "Elige a alguien en la lista de la derecha";
  else if (!E.caja) ayuda.textContent = `Arrastra un recuadro sobre la cabeza donde irá ${p.nombre}`;
  else if (!E.trabajo) ayuda.textContent = "Pulsa «Generar» (o vuelve a arrastrar para corregir el recuadro)";
  else ayuda.textContent = "Elige un candidato, ajusta y acepta · Esc para cancelar";
}

// ------------------------------------------------------------------ lienzo

const lienzo = $("#lienzo");
const ctx = lienzo.getContext("2d");

async function dibujar() {
  const d = E.datos;
  const yo = ++E.dibujoN;
  if (!d || !d.escena) {
    lienzo.hidden = true;
    $("#sin-escena").hidden = !d;
    return;
  }
  lienzo.hidden = false;
  $("#sin-escena").hidden = true;
  const capas = d.capas.filter((c) => c.visible && !(E.previa && E.previa.persona === c.persona));
  let fondo, imgs;
  try {
    [fondo, ...imgs] = await Promise.all([cargarImagen(d.escena.url), ...capas.map((c) => cargarImagen(c.url))]);
  } catch (e) {
    avisar(escapar(e.message), true);
    return;
  }
  if (yo !== E.dibujoN) return; // ya hay un dibujo más reciente en marcha

  const { ancho, alto } = d.escena;
  const zona = $("#zona-lienzo");
  const esc = Math.min((zona.clientWidth - 24) / ancho, (zona.clientHeight - 24) / alto);
  E.escala = esc;
  const dpr = window.devicePixelRatio || 1;
  const w = Math.round(ancho * esc), h = Math.round(alto * esc);
  if (lienzo.width !== Math.round(w * dpr) || lienzo.height !== Math.round(h * dpr)) {
    lienzo.width = Math.round(w * dpr);
    lienzo.height = Math.round(h * dpr);
    lienzo.style.width = w + "px";
    lienzo.style.height = h + "px";
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, lienzo.width, lienzo.height);
  ctx.setTransform(esc * dpr, 0, 0, esc * dpr, 0, 0); // a partir de aquí, coordenadas de escena
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(fondo, 0, 0, ancho, alto);
  capas.forEach((c, k) => ctx.drawImage(imgs[k], c.x, c.y, c.lado, c.lado));
  if (E.previa) ctx.drawImage(E.previa.img, E.previa.x, E.previa.y, E.previa.lado, E.previa.lado);

  if (E.caja) {
    const [x0, y0, x1, y1] = E.caja;
    const [cx, cy, lado] = E.trabajo?.caja_recorte || cajaRecorte(E.caja, +$("#contexto").value, ancho, alto);
    ctx.lineWidth = 2 / esc;
    ctx.setLineDash([8 / esc, 6 / esc]);
    ctx.strokeStyle = "rgba(255,255,255,.85)";
    ctx.strokeRect(cx, cy, lado, lado);
    ctx.setLineDash([]);
    if (!E.previa) {
      ctx.strokeStyle = "#f2c14e";
      ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
    }
    const p = personaActual();
    if (p) {
      const tam = 13 / esc;
      ctx.font = `600 ${tam}px -apple-system, sans-serif`;
      const ancho_txt = ctx.measureText(p.nombre).width;
      ctx.fillStyle = "rgba(20,23,28,.85)";
      ctx.fillRect(cx, cy - tam * 1.6, ancho_txt + tam, tam * 1.6);
      ctx.fillStyle = "#f2c14e";
      ctx.fillText(p.nombre, cx + tam / 2, cy - tam * 0.45);
    }
  }
}

function aEscena(ev) {
  const r = lienzo.getBoundingClientRect();
  const { ancho, alto } = E.datos.escena;
  return [
    Math.min(ancho, Math.max(0, (ev.clientX - r.left) / E.escala)),
    Math.min(alto, Math.max(0, (ev.clientY - r.top) / E.escala)),
  ];
}

lienzo.addEventListener("pointerdown", (ev) => {
  if (!E.datos?.escena) return;
  if (!E.persona) {
    avisar("Primero elige a quién vas a meter (lista de la derecha).");
    return;
  }
  lienzo.setPointerCapture(ev.pointerId);
  E.arrastre = aEscena(ev);
  E.caja = [...E.arrastre, ...E.arrastre];
  limpiarTrabajo();
  dibujar();
});

lienzo.addEventListener("pointermove", (ev) => {
  if (!E.arrastre) return;
  const [x, y] = aEscena(ev), [ax, ay] = E.arrastre;
  E.caja = [Math.min(ax, x), Math.min(ay, y), Math.max(ax, x), Math.max(ay, y)].map(Math.round);
  dibujar();
});

lienzo.addEventListener("pointerup", () => {
  if (!E.arrastre) return;
  E.arrastre = null;
  const [x0, y0, x1, y1] = E.caja;
  if (x1 - x0 < 8 || y1 - y0 < 8) E.caja = null;
  actualizarEstimaciones();
  actualizarAyuda();
  dibujar();
});

new ResizeObserver(() => dibujar()).observe($("#zona-lienzo"));

// ------------------------------------------------------------------ pestaña Caras

function pintarPersonas() {
  const lista = E.datos.personas;
  if (!lista.length) {
    $("#personas").innerHTML = `<p class="nota">No hay nadie todavía: crea una carpeta por persona dentro de <code>personas/</code> con sus fotos.</p>`;
    return;
  }
  $("#personas").innerHTML = lista.map((p) => {
    const img = p.avatar_mini || p.fotos[0];
    return `<button class="persona${p.id === E.persona ? " elegida" : ""}" data-id="${escapar(p.id)}" title="${escapar(p.ficha || p.nombre)}">
      ${img ? `<img src="${img}" alt="">` : `<div class="sin-avatar" style="aspect-ratio:1">sin fotos</div>`}
      <span>${escapar(p.nombre)}</span>${p.tiene_capa ? '<i class="hecho">✓</i>' : ""}</button>`;
  }).join("");
}

$("#personas").addEventListener("click", (ev) => {
  const b = ev.target.closest(".persona");
  if (b) elegirPersona(b.dataset.id);
});

function elegirPersona(id) {
  E.persona = id;
  const capa = E.datos.capas.find((c) => c.persona === id);
  E.caja = capa ? capa.caja_cabeza.slice() : null;
  if (capa) {
    $("#contexto").value = capa.contexto;
    $("#rotacion").value = String(capa.rotacion ?? 0);
    $("#escala").value = capa.escala_mascara;
    $("#difuminado").value = capa.difuminado;
    $("#alinear").checked = capa.alinear;
    $("#color").checked = capa.color;
    $("#auto").checked = capa.auto ?? true;
    actualizarSalidas();
  }
  limpiarTrabajo();
  cambiarPestana("caras");
  pintarPersonas();
  actualizarEstimaciones();
  actualizarAyuda();
  dibujar();
}

function limpiarTrabajo() {
  E.trabajo = null;
  E.candidato = null;
  E.previa = null;
  $("#cara-candidatos").innerHTML = "";
  $("#cara-mas").hidden = true;
  $("#btn-aceptar").disabled = true;
  $("#info-proceso").textContent = "";
}

function etiquetaModelo(c) {
  const p = E.datos.precios[c.modelo];
  return `${p ? p.nombre : c.modelo} · ${c.tamano || ""}${c.cache ? " · de caché, gratis" : c.coste ? " · " + dinero3(c.coste) : ""}`;
}

function htmlCandidato(c, elegido) {
  if (!c.url) return `<button class="cand error" data-i="${c.i}" title="${escapar(c.error || "error")}">⚠</button>`;
  const etiqueta = c.cache ? "caché" : "#" + (c.i + 1);
  return `<button class="cand${c.i === elegido ? " elegido" : ""}" data-i="${c.i}" title="${escapar(etiquetaModelo(c))}">
    <img src="${c.url}" alt=""><span class="etiqueta">${etiqueta}</span></button>`;
}

function pintarCandidatosCara() {
  const t = E.trabajo;
  if (!t) {
    $("#cara-candidatos").innerHTML = "";
    return;
  }
  const original = `<button class="cand${E.candidato == null ? " elegido" : ""}" data-i="-1" title="Recorte original, sin cambios">
    <img src="${t.recorte}" alt=""><span class="etiqueta">original</span></button>`;
  $("#cara-candidatos").innerHTML = original + t.candidatos.map((c) => htmlCandidato(c, E.candidato)).join("");
}

$("#cara-candidatos").addEventListener("click", (ev) => {
  const b = ev.target.closest(".cand");
  if (!b) return;
  if (b.classList.contains("error")) return avisar(escapar(b.title), true);
  const i = +b.dataset.i;
  if (i < 0) {
    E.candidato = null;
    E.previa = null;
    $("#btn-aceptar").disabled = true;
    $("#info-proceso").textContent = "";
    pintarCandidatosCara();
    dibujar();
    return;
  }
  elegirCandidato(i);
});

function recibirTrabajo(r) {
  E.trabajo = r;
  pintarCabecera(r.gastos);
  pintarCandidatosCara();
  $("#cara-mas").hidden = false;
  const errores = r.candidatos.filter((c) => c.error);
  if (errores.length) avisar("Algún candidato falló: " + escapar(errores[errores.length - 1].error), true);
  actualizarAyuda();
  const primero = E.candidato == null ? r.candidatos.find((c) => c.url) : null;
  if (primero) elegirCandidato(primero.i);
  else dibujar();
}

async function generarCara() {
  const p = personaActual();
  if (!p || !E.caja) return;
  await conCarga(`Generando ${$("#cara-n").value} candidatos para ${p.nombre}…`, async () => {
    const r = await api("/api/cara/generar", {
      persona: p.id,
      caja_cabeza: E.caja,
      contexto: +$("#contexto").value,
      rotacion: +$("#rotacion").value,
      modelo: $("#cara-modelo").value,
      tamano: $("#cara-tamano").value,
      n: +$("#cara-n").value,
    });
    limpiarTrabajo();
    recibirTrabajo(r);
  });
}

async function mas(modelo) {
  if (!E.trabajo) return;
  await conCarga("Generando 2 candidatos más…", async () => {
    recibirTrabajo(await api("/api/mas", { trabajo: E.trabajo.trabajo, n: 2, modelo }));
  });
}

function parametrosCapa() {
  return {
    trabajo: E.trabajo.trabajo,
    candidato: E.candidato,
    escala_mascara: +$("#escala").value,
    difuminado: +$("#difuminado").value,
    alinear: $("#alinear").checked,
    color: $("#color").checked,
    auto: $("#auto").checked,
  };
}

function elegirCandidato(i) {
  E.candidato = i;
  pintarCandidatosCara();
  procesar();
}

async function procesar() {
  if (!E.trabajo || E.candidato == null) return;
  const yo = ++E.procesoN;
  try {
    const r = await api("/api/cara/procesar", parametrosCapa());
    if (yo !== E.procesoN) return;
    const img = await cargarDataUrl(r.previa);
    if (yo !== E.procesoN) return;
    E.previa = { persona: E.trabajo.persona, img, x: r.x, y: r.y, lado: r.lado };
    const al = r.info.alineado;
    $("#info-proceso").textContent = al == null ? ""
      : al.ok ? `Alineado: corregido ${al.dx} / ${al.dy} px, escala ${al.escala}`
      : `Alineado: ${al.motivo}`;
    $("#btn-aceptar").disabled = false;
    dibujar();
  } catch (e) {
    avisar(escapar(e.message), true);
  }
}

let temporizadorProceso = null;
function procesarPronto() {
  actualizarSalidas();
  clearTimeout(temporizadorProceso);
  temporizadorProceso = setTimeout(procesar, 200);
}

async function aceptar() {
  if (!E.trabajo || E.candidato == null) return;
  const nombre = personaActual()?.nombre || "";
  await conCarga("Guardando la capa…", async () => {
    const d = await api("/api/capas/aceptar", parametrosCapa());
    E.previa = null;
    aplicarEstado(d);
    avisar(`Cara de ${escapar(nombre)} colocada ✓`);
  });
}

function pintarCapas() {
  // Se listan de delante (arriba) a detrás (abajo).
  $("#capas").innerHTML = E.datos.capas.slice().reverse().map((c) => `<li data-p="${escapar(c.persona)}">
      <input type="checkbox" data-acc="visible" ${c.visible ? "checked" : ""} title="Mostrar u ocultar">
      <span class="nombre" data-acc="elegir" title="Rehacer">${escapar(c.nombre)}</span>
      <button data-acc="delante" title="Traer delante">↑</button>
      <button data-acc="detras" title="Llevar detrás">↓</button>
      <button data-acc="quitar" title="Quitar esta cara">✕</button></li>`).join("");
}

$("#capas").addEventListener("click", async (ev) => {
  const el = ev.target.closest("[data-acc]");
  if (!el) return;
  const persona = el.closest("li").dataset.p, acc = el.dataset.acc;
  try {
    if (acc === "elegir") return elegirPersona(persona);
    if (acc === "visible") return aplicarEstado(await api("/api/capas/visible", { persona, visible: el.checked }));
    if (acc === "quitar") {
      if (!confirm("¿Quitar esta cara de la postal?")) return;
      return aplicarEstado(await api("/api/capas/quitar", { persona }));
    }
    const orden = E.datos.capas.map((c) => c.persona); // de detrás a delante
    const i = orden.indexOf(persona);
    const j = acc === "delante" ? i + 1 : i - 1;
    if (j < 0 || j >= orden.length) return;
    [orden[i], orden[j]] = [orden[j], orden[i]];
    aplicarEstado(await api("/api/capas/orden", { personas: orden }));
  } catch (e) {
    avisar(escapar(e.message), true);
  }
});

// ------------------------------------------------------------------ pestaña Avatares

function pintarAvatares() {
  const lista = E.datos.personas;
  const conAvatar = lista.filter((p) => p.avatar);
  const ref = $("#av-ref"), previo = ref.value;
  opciones(ref, [["", "— nadie —"], ...conAvatar.map((p) => [p.id, p.nombre])],
    conAvatar.some((p) => p.id === previo) ? previo : "");
  $("#avatares").innerHTML = lista.map((p) => {
    const t = E.av[p.id];
    const tira = t ? `<div class="tira">${t.candidatos.map((c) => htmlCandidato(c, t.elegido)).join("")}</div>
      <div class="fila"><button data-acc="mas">2 más</button>
      <button data-acc="usar" class="primario" ${t.elegido == null ? "disabled" : ""}>Usar este</button></div>` : "";
    return `<div class="avatar-fila" data-p="${escapar(p.id)}">
      <div class="avatar-cabecera">
        <div class="fotos">${p.fotos.slice(0, 3).map((f) => `<img src="${f}" alt="">`).join("")}</div>
        <span class="flecha">→</span>
        ${p.avatar_mini ? `<img class="actual" src="${p.avatar_mini}" alt="">` : `<div class="actual sin-avatar">sin avatar</div>`}
        <div class="datos"><b>${escapar(p.nombre)}</b><small>${escapar(p.ficha || "sin ficha.txt")}</small></div>
        <button data-acc="generar" ${p.n_fotos ? "" : "disabled"}>${p.avatar ? "Rehacer" : "Generar"}</button>
      </div>${tira}</div>`;
  }).join("");
}

$("#avatares").addEventListener("click", async (ev) => {
  const fila = ev.target.closest(".avatar-fila");
  if (!fila) return;
  const pid = fila.dataset.p;
  const cand = ev.target.closest(".cand");
  if (cand) {
    if (cand.classList.contains("error")) return avisar(escapar(cand.title), true);
    E.av[pid].elegido = +cand.dataset.i;
    return pintarAvatares();
  }
  const acc = ev.target.closest("[data-acc]")?.dataset.acc;
  if (acc === "generar") await generarAvatar(pid);
  else if (acc === "mas") await conCarga("Generando 2 más…", async () => {
    const r = await api("/api/mas", { trabajo: E.av[pid].trabajo, n: 2 });
    E.av[pid].candidatos = r.candidatos;
    pintarCabecera(r.gastos);
    pintarAvatares();
  });
  else if (acc === "usar") await usarAvatar(pid);
});

async function generarAvatar(pid, dentroDeOtraCarga = false) {
  const p = E.datos.personas.find((x) => x.id === pid);
  const hacer = async () => {
    const r = await api("/api/avatar/generar", {
      persona: pid,
      modelo: $("#av-modelo").value,
      tamano: $("#av-tamano").value,
      n: +$("#av-n").value,
      ref_estilo: $("#av-ref").value || null,
    });
    E.av[pid] = { trabajo: r.trabajo, candidatos: r.candidatos, elegido: r.candidatos.find((c) => c.url)?.i ?? null };
    pintarCabecera(r.gastos);
    pintarAvatares();
    const err = r.candidatos.find((c) => c.error);
    if (err) avisar(escapar(err.error), true);
  };
  return dentroDeOtraCarga ? hacer() : conCarga(`Generando avatares de ${p.nombre}…`, hacer);
}

async function usarAvatar(pid) {
  const t = E.av[pid];
  if (t?.elegido == null) return;
  await conCarga("Guardando avatar…", async () => {
    const d = await api("/api/avatar/aceptar", { trabajo: t.trabajo, candidato: t.elegido });
    delete E.av[pid];
    aplicarEstado(d);
    avisar("Avatar guardado ✓");
  });
}

$("#btn-av-faltan").addEventListener("click", async () => {
  const faltan = E.datos.personas.filter((p) => !p.avatar && p.n_fotos);
  if (!faltan.length) return avisar("Todo el mundo tiene avatar.");
  const n = +$("#av-n").value, conRef = $("#av-ref").value ? 1 : 0;
  const total = faltan.reduce((s, p) => s + n * estimar($("#av-modelo").value, $("#av-tamano").value,
    Math.min(E.datos.estimacion.fotos_por_avatar, p.n_fotos) + conRef), 0);
  const sim = E.datos.modo === "simulado" ? " (simulado, no se cobra)" : "";
  if (!confirm(`Generar ${n} avatares para ${faltan.length} personas: ≈ ${dinero(total)}${sim}. ¿Seguimos?`)) return;
  await conCarga("Generando avatares…", async () => {
    for (const [k, p] of faltan.entries()) {
      $("#cargando-texto").textContent = `Generando avatares (${k + 1}/${faltan.length}): ${p.nombre}…`;
      await generarAvatar(p.id, true);
    }
  });
});

// ------------------------------------------------------------------ pestaña Escena

function pintarCandidatosEscena() {
  const t = E.es;
  $("#es-candidatos").innerHTML = t ? t.candidatos.map((c) => htmlCandidato(c, t.elegido)).join("") : "";
  $("#btn-usar-escena").disabled = !(t && t.elegido != null);
}

function pintarEscenasGuardadas() {
  const actual = E.datos.escena?.ruta;
  $("#escenas-guardadas").innerHTML = E.datos.escenas_guardadas.map((e) =>
    `<button class="cand${e.ruta === actual ? " elegido" : ""}" data-ruta="${escapar(e.ruta)}" title="${escapar(e.ruta)}"><img src="${e.mini}" alt=""></button>`).join("");
}

function confirmarCambioEscena() {
  return true; // cada escena guarda sus propias caras: cambiar no borra nada
}

function trasCambiarEscena(d, mensaje) {
  E.caja = null;
  limpiarTrabajo();
  aplicarEstado(d);
  cambiarPestana("caras");
  avisar(mensaje);
}

$("#btn-guardar-textos").addEventListener("click", () => conCarga("Guardando…", async () => {
  await api("/api/ajustes", { estilo: $("#estilo").value, descripcion_escena: $("#descripcion").value });
  E.datos.ajustes.estilo = $("#estilo").value;
  E.datos.ajustes.descripcion_escena = $("#descripcion").value;
  avisar("Textos guardados en ajustes.json ✓");
}));

$("#btn-escena").addEventListener("click", () => conCarga("Generando escenas…", async () => {
  await api("/api/ajustes", { estilo: $("#estilo").value });
  const r = await api("/api/escena/generar", {
    descripcion: $("#descripcion").value,
    modelo: $("#es-modelo").value,
    tamano: $("#es-tamano").value,
    aspecto: $("#es-aspecto").value,
    n: +$("#es-n").value,
  });
  E.es = { trabajo: r.trabajo, candidatos: r.candidatos, elegido: r.candidatos.find((c) => c.url)?.i ?? null };
  pintarCabecera(r.gastos);
  pintarCandidatosEscena();
  const err = r.candidatos.find((c) => c.error);
  if (err) avisar(escapar(err.error), true);
}));

$("#es-candidatos").addEventListener("click", (ev) => {
  const b = ev.target.closest(".cand");
  if (!b) return;
  if (b.classList.contains("error")) return avisar(escapar(b.title), true);
  E.es.elegido = +b.dataset.i;
  pintarCandidatosEscena();
});

$("#btn-usar-escena").addEventListener("click", () => {
  if (!confirmarCambioEscena()) return;
  conCarga("Cambiando la escena…", async () => {
    const d = await api("/api/escena/aceptar", { trabajo: E.es.trabajo, candidato: E.es.elegido });
    trasCambiarEscena(d, "Escena base lista ✓ Ahora mete las caras.");
  });
});

$("#subir-escena").addEventListener("change", (ev) => {
  const archivo = ev.target.files[0];
  if (!archivo) return;
  if (!confirmarCambioEscena()) {
    ev.target.value = "";
    return;
  }
  const fd = new FormData();
  fd.append("archivo", archivo);
  conCarga("Subiendo la escena…", async () => {
    const d = await api("/api/escena/subir", fd);
    ev.target.value = "";
    trasCambiarEscena(d, "Escena subida ✓");
  });
});

$("#escenas-guardadas").addEventListener("click", (ev) => {
  const b = ev.target.closest(".cand");
  if (!b || b.dataset.ruta === E.datos.escena?.ruta || !confirmarCambioEscena()) return;
  conCarga("Cambiando la escena…", async () => {
    trasCambiarEscena(await api("/api/escena/usar", { ruta: b.dataset.ruta }), "Escena cambiada ✓");
  });
});

// ------------------------------------------------------------------ general

function cambiarPestana(nombre) {
  const yaEstaba = $(`.pestanas button[data-pestana="${nombre}"]`).classList.contains("activa");
  if (!yaEstaba) $("aside").scrollTop = 0;
  $$(".pestanas button").forEach((b) => b.classList.toggle("activa", b.dataset.pestana === nombre));
  $$(".pestana").forEach((p) => { p.hidden = p.id !== "pestana-" + nombre; });
}

$$(".pestanas button").forEach((b) => b.addEventListener("click", () => cambiarPestana(b.dataset.pestana)));
$("#btn-generar").addEventListener("click", generarCara);
$("#btn-mas").addEventListener("click", () => mas(null));
$("#btn-mas-pro").addEventListener("click", () => mas(E.datos.ajustes.modelo_final));
$("#btn-aceptar").addEventListener("click", aceptar);
["#escala", "#difuminado"].forEach((s) => $(s).addEventListener("input", procesarPronto));
["#alinear", "#color", "#auto"].forEach((s) => $(s).addEventListener("change", procesar));
$("#contexto").addEventListener("input", () => { actualizarSalidas(); dibujar(); });
["#cara-modelo", "#cara-tamano", "#cara-n", "#es-modelo", "#es-tamano", "#es-n"].forEach((s) =>
  $(s).addEventListener("input", actualizarEstimaciones));

$("#btn-exportar").addEventListener("click", () => conCarga("Componiendo a resolución completa…", async () => {
  const r = await api("/api/exportar", {});
  avisar(`Postal guardada en <b>${escapar(r.ruta)}</b> (y como versión en ${escapar(r.version)}) · <a href="${r.png}" target="_blank">abrir PNG</a> · <a href="${r.jpg}" target="_blank">abrir JPG</a>`, false, 12000);
}));

document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape" || !$("#cargando").hidden || ev.target.matches("textarea, input")) return;
  E.caja = null;
  limpiarTrabajo();
  actualizarEstimaciones();
  actualizarAyuda();
  dibujar();
});

refrescar().catch((e) => avisar(escapar(e.message), true));
