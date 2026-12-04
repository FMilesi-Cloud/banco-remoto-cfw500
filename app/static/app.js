"use strict";
// Página del banco: variables en vivo (WebSocket + uPlot), grabaciones CSV, parámetros, cámara y tablero.
// Todo texto que viene del servidor se inserta con textContent, nunca con innerHTML.

const $ = (id) => document.getElementById(id);
const MAX_HISTORIA_S = 300;
const COLORES = ["#3c4196", "#c62828", "#1a7f37", "#b26b00", "#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];
const VISIBLES_AL_INICIO = ["velocidad", "corriente", "frecuencia"];
const num = (v, dec = 2) => v.toLocaleString("es-AR", { minimumFractionDigits: dec, maximumFractionDigits: dec });

const st = {
  campos: [], xs: [], ys: [], graficos: [], tiles: [],
  pausado: false, sucio: false, ventana: 30, wsAbierto: false, ultimoEstado: null, grabando: false,
};

// ---------- Variables en vivo ----------

function construir(campos) {
  st.campos = campos;
  st.xs = [];
  st.ys = campos.map(() => []);
  st.graficos.forEach((g) => g.destroy());
  st.graficos = [];
  st.tiles = [];
  $("valores").replaceChildren();
  $("graficos").replaceChildren();
  const css = getComputedStyle(document.documentElement);
  const eje = { stroke: css.getPropertyValue("--sutil").trim(),
                grid: { stroke: css.getPropertyValue("--borde").trim(), width: 1 },
                ticks: { stroke: css.getPropertyValue("--borde").trim() } };

  campos.forEach((c, i) => {
    const cont = document.createElement("div");
    cont.className = "grafico";
    cont.hidden = !VISIBLES_AL_INICIO.includes(c.nombre);
    $("graficos").append(cont);

    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "tile";
    tile.setAttribute("aria-pressed", String(!cont.hidden));
    tile.title = `${c.p} · ${c.titulo}`;
    const nombre = document.createElement("span");
    nombre.className = "nombre";
    nombre.textContent = `${c.p} · ${c.titulo}`;
    const valor = document.createElement("span");
    valor.className = "valor";
    const n = document.createElement("span");
    n.textContent = "—";
    const u = document.createElement("span");
    u.className = "unidad";
    u.textContent = c.unidad;
    valor.append(n, u);
    tile.append(nombre, valor);
    tile.onclick = () => {
      cont.hidden = !cont.hidden;
      tile.setAttribute("aria-pressed", String(!cont.hidden));
      ajustarGraficos();
      st.sucio = true;
    };
    $("valores").append(tile);
    st.tiles.push(n);

    st.graficos.push(new uPlot({
      width: Math.max(cont.clientWidth - 16, 200), height: 150,
      // Eje vertical desde 0: si no, uPlot ajusta al rango de los datos y unas pocas rpm de ruido parecen un serrucho.
      scales: { x: { time: true }, y: { range: (u, min, max) => [Math.min(0, min ?? 0), max > 0 ? max * 1.1 : 1] } },
      series: [{ label: "Hora" },
               { label: c.unidad ? `${c.titulo} [${c.unidad}]` : c.titulo, stroke: COLORES[i % COLORES.length], width: 1.5 }],
      axes: [eje, { ...eje, size: 60 }],
      cursor: { sync: { key: "banco" }, drag: { x: true, y: false } },
    }, [[], []], cont));
  });
  ajustarGraficos();
}

function ajustarGraficos() {
  st.graficos.forEach((g) => {
    const w = g.root.parentElement.clientWidth - 16;
    if (w > 0) g.setSize({ width: w, height: 150 });
  });
}
new ResizeObserver(ajustarGraficos).observe($("graficos"));

function agregar(m) {
  if (m.v.length !== st.campos.length) return;
  st.xs.push(m.ts);
  m.v.forEach((v, i) => st.ys[i].push(v));
  let cortar = 0;
  while (cortar < st.xs.length && st.xs[cortar] < m.ts - MAX_HISTORIA_S) cortar++;
  if (cortar) { st.xs.splice(0, cortar); st.ys.forEach((y) => y.splice(0, cortar)); }
  st.sucio = true;
}

function dibujar() {  // como máximo una vez por cuadro, aunque lleguen muchas muestras
  if (st.sucio && !st.pausado && st.xs.length) {
    const ultimo = st.xs[st.xs.length - 1];
    st.graficos.forEach((g, i) => {
      if (g.root.parentElement.hidden) return;
      g.setData([st.xs, st.ys[i]], false);
      g.setScale("x", { min: ultimo - st.ventana, max: ultimo });
    });
    st.ys.forEach((y, i) => {
      const v = y[y.length - 1];
      st.tiles[i].textContent = v == null ? "—" : num(v, st.campos[i].dec);
    });
    st.sucio = false;
  }
  requestAnimationFrame(dibujar);
}
requestAnimationFrame(dibujar);

function mostrarEstado(e) {
  st.ultimoEstado = e;
  const sim = e.fuente === "simulador" ? " (SIMULADOR)" : "";
  let texto, clase;
  if (!st.wsAbierto) [texto, clase] = ["Sin conexión con el servidor", "pill-off"];
  else if (e.recibiendo_datos) [texto, clase] = [`Variador conectado${sim}`, "pill-ok"];
  else [texto, clase] = ["Sin comunicación con el variador", "pill-off"];
  $("enlace").textContent = texto;
  $("enlace").className = `pill ${clase}`;
  $("enlace").title = e.error || "";
  const ev = $("estado-variador");
  ev.hidden = !(st.wsAbierto && e.recibiendo_datos && e.estado_variador);
  ev.textContent = e.estado_variador || "";
  ev.className = `pill ${e.estado_variador === "Falla" ? "pill-off" : e.estado_variador === "En marcha" ? "pill-ok" : ""}`;
  const vivo = st.wsAbierto && e.recibiendo_datos;
  Tablero.datos({ vivo, salidas: e.salidas });
  $("param-enlace").textContent = vivo ? "✓ Telemetría en vivo" : "✗ Sin telemetría en vivo";
  $("param-enlace").title = e.error || "";
  $("param-enlace").classList.toggle("caida", !vivo);
  // Tablero: con el simulador maneja el motor simulado; con Modbus, avisa si el variador rechaza el mando.
  const modo = $("tablero-modo");
  modo.hidden = e.fuente !== "simulador" && !e.error_mando;
  modo.textContent = e.fuente === "simulador" ? "Simulado" : "Sin mando";
  modo.title = e.fuente === "simulador" ? "Maneja el motor del simulador, no el banco real"
    : `El variador no acepta el mando por serie (P0682/P0683): ${e.error_mando}`;

  const g = e.grabacion;
  $("btn-grabar").classList.toggle("activa", g.activa);
  $("btn-grabar").textContent = g.activa ? "■ Detener" : "● Grabar CSV";
  if (g.activa) $("info-grabacion").textContent = `Grabando ${g.nombre} · ${Math.floor(g.segundos)} s · ${g.filas} filas`;
  else if (st.grabando && g.ultimo_motivo_fin) $("info-grabacion").textContent = `Grabación terminada: ${g.ultimo_motivo_fin}`;
  if (st.grabando !== g.activa) cargarGrabaciones();
  st.grabando = g.activa;
}

let espera = 1000;
function conectar() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}${location.pathname.replace(/[^/]*$/, "")}ws`);
  ws.onopen = () => { st.wsAbierto = true; espera = 1000; };
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.tipo === "muestra") { agregar(m); Tablero.datos({ valores: m.v }); }
    else if (m.tipo === "historial") m.muestras.forEach(agregar);
    else if (m.tipo === "encabezado") { construir(m.campos); Tablero.datos({ campos: m.campos }); }
    else if (m.tipo === "estado") mostrarEstado(m);
  };
  ws.onclose = () => {
    st.wsAbierto = false;
    if (st.ultimoEstado) mostrarEstado(st.ultimoEstado);
    setTimeout(conectar, espera);
    espera = Math.min(espera * 2, 10000);
  };
}

$("btn-pausa").onclick = () => {
  st.pausado = !st.pausado;
  $("btn-pausa").textContent = st.pausado ? "Reanudar" : "Pausar";
  st.sucio = true;
};
$("ventana").onchange = (e) => { st.ventana = Number(e.target.value); st.sucio = true; };

// ---------- Grabaciones CSV ----------

$("btn-grabar").onclick = async () => {
  const btn = $("btn-grabar");
  btn.disabled = true;
  const accion = st.grabando ? "detener" : "iniciar";
  try {
    const r = await fetch(`api/grabacion/${accion}`, { method: "POST" });
    if (!r.ok) $("info-grabacion").textContent = `No se pudo ${accion}: ${(await r.json().catch(() => ({}))).detail || r.status}`;
  } finally {
    btn.disabled = false;
  }
};

async function cargarGrabaciones() {
  const r = await fetch("api/grabaciones");
  if (!r.ok) return;
  const lista = await r.json();
  const ul = $("lista-grabaciones");
  ul.replaceChildren();
  if (!lista.length) {
    const li = document.createElement("li");
    li.className = "sutil";
    li.textContent = "Sin grabaciones todavía.";
    ul.append(li);
  }
  for (const g of lista) {
    const li = document.createElement("li");
    if (g.en_curso) li.textContent = `${g.nombre} (grabando…)`;
    else {
      const a = document.createElement("a");
      a.href = `api/grabaciones/${encodeURIComponent(g.nombre)}`;
      a.download = g.nombre;
      a.textContent = `⬇ ${g.nombre}`;
      const kb = document.createElement("span");
      kb.className = "sutil";
      kb.textContent = ` · ${(g.bytes / 1024).toFixed(1)} KB`;
      li.append(a, kb);
    }
    ul.append(li);
  }
}
$("btn-refrescar").onclick = cargarGrabaciones;

// ---------- Parámetros ----------

function mensaje(texto, error = false) {
  $("msg-param").textContent = texto;
  $("msg-param").className = error ? "error" : "sutil";
}

function textoValor(par) {
  if (par.error) return `— (${par.error})`;
  if (par.valor == null) return "—";
  const v = par.dec ? num(par.valor, par.dec) : String(par.valor);
  return [v, par.unidad, par.texto ? `· ${par.texto}` : ""].filter(Boolean).join(" ");
}

function celdas(tr, par) {
  const codigo = document.createElement("td");
  codigo.className = "codigo";
  codigo.textContent = par.codigo;
  const desc = document.createElement("td");
  desc.textContent = par.unidad ? `${par.nombre} [${par.unidad}]` : par.nombre;
  if (par.opciones && Object.keys(par.opciones).length) {
    const op = document.createElement("div");
    op.className = "sutil";
    op.textContent = Object.entries(par.opciones).map(([k, t]) => `${k} = ${t}`).join(" · ");
    desc.append(op);
  }
  tr.append(codigo, desc);
}

// Fila editable: el campo muestra lo que tiene el variador; si se cambia queda marcado hasta "Aplicar".
function filaEscribible(par) {
  const tr = document.createElement("tr");
  celdas(tr, par);
  const td = document.createElement("td");
  const input = document.createElement("input");
  input.type = "number";
  input.className = "valor";
  input.min = par.min;
  input.max = par.max;
  input.step = par.dec ? 10 ** -par.dec : 1;
  input.dataset.p = par.p;
  input.dataset.codigo = par.codigo;
  input.dataset.original = par.valor ?? "";
  input.value = par.valor ?? "";
  input.title = par.error || `Entre ${par.min} y ${par.max}`;
  input.setAttribute("aria-label", `${par.codigo} ${par.nombre}`);
  if (par.error) input.classList.add("con-error");
  input.oninput = () => {
    input.classList.remove("con-error", "aplicado");
    input.classList.toggle("cambiado", input.value !== input.dataset.original);
  };
  td.append(input);
  tr.append(td);
  return tr;
}

function filaLectura(par) {
  const tr = document.createElement("tr");
  celdas(tr, par);
  const td = document.createElement("td");
  td.className = par.error ? "num error" : "num";
  td.textContent = textoValor(par);
  tr.append(td);
  return tr;
}

async function leerTodo() {
  $("btn-leer").disabled = true;
  mensaje("Leyendo parámetros del variador…");
  try {
    const r = await fetch("api/parametros");
    const datos = await r.json();
    if (!r.ok) { mensaje(`No se pudo leer: ${datos.detail || r.status}`, true); return; }
    const escribibles = datos.filter((p) => p.escribir);
    $("tabla-param").replaceChildren(...escribibles.map((p) => p.error ? filaLectura(p) : filaEscribible(p)));
    $("tabla-lecturas").replaceChildren(...datos.filter((p) => !p.escribir).map(filaLectura));
    $("btn-aplicar").hidden = !escribibles.some((p) => !p.error);
    const leidos = datos.filter((p) => !p.error).length;
    if (leidos < datos.length) {
      mensaje(`Se leyeron ${leidos} de ${datos.length} parámetros. El detalle de cada error figura en su fila.`, true);
    } else {
      mensaje(`Valores leídos del variador a las ${new Date().toLocaleTimeString("es-AR")}.`);
    }
  } catch {
    mensaje("Sin conexión con el servidor.", true);
  } finally {
    $("btn-leer").disabled = false;
  }
}

// "Aplicar parámetros": escribe solo los que cambiaron, de a uno, y muestra lo que el variador devolvió.
$("form-param").onsubmit = async (e) => {
  e.preventDefault();
  const cambiados = [...document.querySelectorAll("#tabla-param input.cambiado")];
  if (!cambiados.length) { mensaje("No hay valores cambiados para aplicar."); return; }
  const fuera = cambiados.filter((i) => i.value === "" || !i.checkValidity());
  if (fuera.length) {
    fuera.forEach((i) => i.classList.add("con-error"));
    mensaje(`Fuera de rango: ${fuera.map((i) => `${i.dataset.codigo} (${i.min} a ${i.max})`).join(", ")}. No se aplicó nada.`, true);
    return;
  }
  $("btn-aplicar").disabled = true;
  const errores = [];
  let ok = 0;
  for (const input of cambiados) {
    try {
      const r = await fetch(`api/parametros/${input.dataset.p}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ valor: Number(input.value) }) });
      const datos = await r.json();
      if (!r.ok) throw new Error(datos.detail || r.status);
      input.value = input.dataset.original = datos.valor;  // lo que quedó en el variador, leído de vuelta
      input.classList.remove("cambiado");
      input.classList.add("aplicado");
      ok++;
    } catch (err) {
      input.classList.add("con-error");
      input.title = err.message;
      errores.push(`${input.dataset.codigo}: ${err.message}`);
    }
  }
  $("btn-aplicar").disabled = false;
  if (errores.length) mensaje(`Aplicados ${ok} de ${cambiados.length}. ${errores.join(" · ")}`, true);
  else mensaje(`Aplicados ${ok} parámetro${ok === 1 ? "" : "s"} (leídos de vuelta del variador).`);
};

$("btn-leer").onclick = leerTodo;

$("btn-restablecer").onclick = async () => {
  if (!confirm("¿Volver a escribir los valores de base del banco en el variador (rampas y velocidades)?")) return;
  $("btn-restablecer").disabled = true;
  mensaje("Restableciendo valores de base…");
  try {
    const r = await fetch("api/parametros/restablecer", { method: "POST" });
    const datos = await r.json();
    if (!r.ok) { mensaje(`No se pudo restablecer: ${datos.detail || r.status}`, true); return; }
    await leerTodo();
    const errores = datos.filter((p) => p.error);
    if (errores.length) mensaje(`Restablecidos ${datos.length - errores.length} de ${datos.length}. ${errores.map((p) => `${p.codigo}: ${p.error}`).join(" · ")}`, true);
    else mensaje(`Restablecidos los valores de base: ${datos.map((p) => `${p.codigo} = ${textoValor(p)}`).join(" · ")}.`);
  } catch {
    mensaje("Sin conexión con el servidor.", true);
  } finally {
    $("btn-restablecer").disabled = false;
  }
};
$("form-otro").onsubmit = async (e) => {
  e.preventDefault();
  const n = Number($("otro").value);
  const codigo = `P${String(n).padStart(4, "0")}`;
  try {
    const r = await fetch(`api/parametros/${n}`);
    const datos = await r.json();
    if (!r.ok) { mensaje(`No se pudo leer ${codigo}: ${datos.detail || r.status}`, true); return; }
    mensaje(`${codigo}${datos.nombre ? ` (${datos.nombre})` : ""} = ${textoValor(datos)}`);
  } catch {
    mensaje("Sin conexión con el servidor.", true);
  }
};

// ---------- Inicio ----------

// Si falta el archivo del logo (img/logo-utn-frra.png), se muestra la marca en texto.
function sinLogo() { $("logo").hidden = true; $("logo-texto").hidden = false; }
$("logo").addEventListener("error", sinLogo);
if ($("logo").complete && !$("logo").naturalWidth) sinLogo();

(async () => {
  const info = await fetch("api/info").then((r) => r.json()).catch(() => ({}));
  $("param-modo").textContent = info.fuente === "modbus" ? `Modbus RTU · ID ${info.direccion}` : "Simulador";
  for (const nombre of info.camaras || []) {
    $(`camara-${nombre}`).src = `camara/${nombre}`;
    $(`camara-${nombre}`).hidden = false;
    $(`sin-camara-${nombre}`).hidden = true;
  }
  Tablero.iniciar($("tablero"), (texto) => mensaje(texto, true));
  conectar();
  cargarGrabaciones();
  if (info.fuente === "simulador") leerTodo();
})();
