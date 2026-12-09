"use strict";
// Variables del variador en vivo por WebSocket y uPlot.
// Todo texto que viene del servidor se inserta con textContent, nunca con innerHTML.

const $ = (id) => document.getElementById(id);
const MAX_HISTORIA_S = 300;
const ULTIMA_LECTURA_MS = 350;
const COLORES = ["#3c4196", "#c62828", "#1a7f37", "#b26b00", "#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];
const VISIBLES_AL_INICIO = ["velocidad", "corriente", "frecuencia"];
const num = (v, dec = 2) => v.toLocaleString("es-AR", { minimumFractionDigits: dec, maximumFractionDigits: dec });

const st = {
  campos: [], xs: [], ys: [], graficos: [], tiles: [], ultimos: new Map(),
  pausado: false, sucio: false, ventana: 30, wsAbierto: false, ultimoEstado: null,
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
    const aviso = document.createElement("span");
    aviso.className = "aviso-lectura";
    aviso.textContent = "Última lectura";
    aviso.hidden = true;
    tile.append(nombre, valor, aviso);
    tile.onclick = () => {
      cont.hidden = !cont.hidden;
      tile.setAttribute("aria-pressed", String(!cont.hidden));
      ajustarGraficos();
      st.sucio = true;
    };
    $("valores").append(tile);
    st.tiles.push({ numero: n, aviso });
    const ultimo = st.ultimos.get(c.p);
    if (ultimo) n.textContent = num(ultimo.valor, c.dec);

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
  marcarLecturas();
}

function ajustarGraficos() {
  st.graficos.forEach((g) => {
    const w = g.root.parentElement.clientWidth - 16;
    if (w > 0) g.setSize({ width: w, height: 150 });
  });
}
new ResizeObserver(ajustarGraficos).observe($("graficos"));

function actualizarValor(i, valor, ts, enVivo) {
  const campo = st.campos[i];
  const anterior = st.ultimos.get(campo.p);
  if (valor == null) {
    if (enVivo && anterior) anterior.recibido = -Infinity;
  } else if (enVivo || !anterior || ts > anterior.ts) {
    st.ultimos.set(campo.p, { ts, recibido: enVivo ? performance.now() : -Infinity, valor });
    st.tiles[i].numero.textContent = num(valor, campo.dec);
  }
}

function agregar(m, enVivo = true) {
  if (m.v.length !== st.campos.length) return;
  st.xs.push(m.ts);
  m.v.forEach((v, i) => {
    st.ys[i].push(v);
    // Las consultas separadas ya actualizaron cada tarjeta al recibir su respuesta.
    if (!enVivo || !m.valores_emitidos || v == null) actualizarValor(i, v, m.ts, enVivo);
  });
  marcarLecturas();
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
    st.sucio = false;
  }
  requestAnimationFrame(dibujar);
}
requestAnimationFrame(dibujar);

function marcarLecturas() {
  const ahora = performance.now();
  st.campos.forEach((campo, i) => {
    const ultimo = st.ultimos.get(campo.p);
    st.tiles[i].aviso.hidden = !ultimo || (st.wsAbierto && ahora - ultimo.recibido <= ULTIMA_LECTURA_MS);
  });
}
setInterval(marcarLecturas, 150);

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
  const detalle = $("detalle-enlace");
  detalle.textContent = st.wsAbierto && !e.recibiendo_datos ? e.error || "" : "";
  detalle.hidden = !detalle.textContent;
  const tasa = $("tasa");
  tasa.hidden = !st.wsAbierto || e.hz == null;
  if (!tasa.hidden) {
    const modo = e.modo_lectura ? ` · ${e.modo_lectura}` : "";
    tasa.textContent = `${num(e.hz, 1)} Hz · muestras completas${modo}`;
  }
  const ev = $("estado-variador");
  ev.hidden = !(st.wsAbierto && e.recibiendo_datos && e.estado_variador);
  ev.textContent = e.estado_variador || "";
  ev.className = `pill ${e.estado_variador === "Falla" ? "pill-off" : e.estado_variador === "En marcha" ? "pill-ok" : ""}`;
}

let espera = 1000;
function conectar() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}${location.pathname.replace(/[^/]*$/, "")}ws`);
  ws.onopen = () => { st.wsAbierto = true; espera = 1000; };
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.tipo === "muestra") agregar(m);
    else if (m.tipo === "lectura") {
      st.campos.forEach((campo, i) => {
        if (Object.hasOwn(m.valores, campo.p)) actualizarValor(i, m.valores[campo.p], m.ts, true);
      });
      marcarLecturas();
    }
    else if (m.tipo === "historial") m.muestras.forEach((muestra) => agregar(muestra, false));
    else if (m.tipo === "encabezado") construir(m.campos);
    else if (m.tipo === "estado") mostrarEstado(m);
  };
  ws.onclose = () => {
    st.wsAbierto = false;
    mostrarEstado(st.ultimoEstado || {});
    marcarLecturas();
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

function sinLogo() { $("logo").hidden = true; $("logo-texto").hidden = false; }
$("logo").addEventListener("error", sinLogo);
if ($("logo").complete && !$("logo").naturalWidth) sinLogo();

conectar();
