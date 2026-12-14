"use strict";

const INTERVALO_TELEMETRIA_MS = 100;
const panelVivo = document.getElementById("telemetria");
const maneta = document.getElementById("mando-marcha");
const estadoMando = document.getElementById("mando-estado");
const errorVivo = document.getElementById("telemetria-error");
const titulosVivos = {
  P0001: "Referencia de velocidad", P0002: "Velocidad del motor", P0003: "Corriente",
  P0004: "Bus CC", P0005: "Frecuencia", P0007: "Tensión de salida", P0009: "Par motor",
  P0010: "Potencia de salida", P0011: "Factor de potencia", P0030: "Temperatura del módulo",
};
const valoresVivos = {};
let estadoVivo = null;
let ocupadoVivo = false;
let errorMando = "";
let consultaViva;
let temporizadorVivo;

for (const [codigo, titulo] of Object.entries(titulosVivos)) {
  const tarjeta = document.createElement("div");
  const nombre = document.createElement("dt");
  const dato = document.createElement("dd");
  nombre.textContent = `${codigo} · ${titulo}`;
  dato.textContent = "—";
  tarjeta.append(nombre, dato);
  document.getElementById("lecturas-vivas").append(tarjeta);
  valoresVivos[codigo] = dato;
}

function avisoVivo(mensaje) {
  errorVivo.textContent = mensaje;
  errorVivo.hidden = !mensaje;
}

function actualizarManeta() {
  maneta.setAttribute("aria-checked", String(Boolean(estadoVivo?.marcha)));
  maneta.disabled = ocupadoVivo || !estadoVivo || (!estadoVivo.habilitada && !estadoVivo.marcha)
    || (!estadoVivo.marcha && !estadoVivo.pendiente && !estadoVivo.lecturas.some(dato => dato.valor !== null));
  if (!estadoVivo) estadoMando.textContent = "Estado sin confirmar";
  else if (estadoVivo.pendiente) estadoMando.textContent = "Parada pendiente de confirmar";
  else if (estadoVivo.marcha && estadoVivo.girando === null) estadoMando.textContent = "Marcha · Movimiento sin confirmar";
  else if (estadoVivo.marcha) estadoMando.textContent = estadoVivo.girando ? "Marcha · Motor girando" : "Marcha · Motor detenido";
  else estadoMando.textContent = estadoVivo.habilitada ? "Sin orden de marcha" : "Mando físico deshabilitado";
}

const indicadorCadencia = document.getElementById("cadencia-telemetria");
const canalesGraficados = ["P0001", "P0002", "P0003", "P0005", "P0007", "P0009", "P0011"];
const historialCadencia = [];

function registrarCadencia(lecturas, tiempo) {
  const completa = canalesGraficados.every(codigo => Number.isFinite(lecturas.get(codigo)?.valor));
  historialCadencia.push({ tiempo, completa });
  while (historialCadencia.length > 2 && historialCadencia[1].tiempo <= tiempo - 2000) {
    historialCadencia.shift();
  }
  const duracion = tiempo - historialCadencia[0].tiempo;
  if (duracion < 1000) return;
  const cantidad = historialCadencia.slice(1).filter(muestra => muestra.completa).length;
  const hz = cantidad * 1000 / duracion;
  indicadorCadencia.textContent = `Muestreo efectivo: ${hz.toLocaleString("es-AR", { maximumFractionDigits: 1 })} Hz · objetivo: 10 Hz`;
}

async function leerVivo() {
  if ((panelVivo.hidden && !registrandoGraficas()) || consultaViva || ocupadoVivo) return;
  const inicioConsulta = performance.now();
  const consulta = new AbortController();
  consultaViva = consulta;
  try {
    const respuesta = await fetch("api/telemetria", {
      signal: consulta.signal,
      cache: "no-store",
    });
    const datos = await respuesta.json();
    if (consulta.signal.aborted) return;
    if (!respuesta.ok) throw new Error(datos.detail || "Sin comunicación con el variador.");
    estadoVivo = datos;
    const lecturas = new Map(datos.lecturas.map(dato => [dato.codigo, dato]));
    for (const [codigo, elemento] of Object.entries(valoresVivos)) {
      const dato = lecturas.get(codigo);
      elemento.textContent = dato?.valor == null
        ? "—" : [dato.valor.toLocaleString("es-AR", { maximumFractionDigits: 3 }), dato.unidad].filter(Boolean).join(" ");
    }
    const tiempo = performance.now();
    guardarMuestraGraficas(lecturas, tiempo);
    registrarCadencia(lecturas, tiempo);
    avisoVivo(errorMando || datos.error_mando || datos.error || "");
    actualizarManeta();
  } catch (e) {
    if (consulta.signal.aborted) return;
    if (estadoVivo) estadoVivo = { ...estadoVivo, girando: null, lecturas: [] };
    const tiempo = performance.now();
    const vacias = new Map();
    guardarMuestraGraficas(vacias, tiempo);
    registrarCadencia(vacias, tiempo);
    for (const dato of Object.values(valoresVivos)) dato.textContent = "—";
    avisoVivo(e.message);
    actualizarManeta();
  } finally {
    if (consultaViva === consulta) {
      consultaViva = null;
      const espera = Math.max(0, INTERVALO_TELEMETRIA_MS - (performance.now() - inicioConsulta));
      temporizadorVivo = setTimeout(leerVivo, Math.ceil(espera));
    }
  }
}

function detenerSondeoVivo() {
  clearTimeout(temporizadorVivo);
  consultaViva?.abort();
  consultaViva = null;
}

async function ordenarVivo(marcha) {
  const respuesta = await fetch("api/telemetria/mando", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ marcha }),
  });
  if (!respuesta.ok) {
    const datos = await respuesta.json();
    throw new Error(datos.detail || "No se pudo confirmar la orden.");
  }
}

maneta.addEventListener("click", async () => {
  if (ocupadoVivo || !estadoVivo) return;
  const marcha = !estadoVivo.marcha && !estadoVivo.pendiente;
  if (marcha && !window.confirm("¿Dar la orden de marcha al variador con la configuración actual?")) return;
  const tiempoOrden = performance.now();
  errorMando = "";
  ocupadoVivo = true;
  detenerSondeoVivo();
  actualizarManeta();
  try {
    await ordenarVivo(marcha);
    marcarOrdenGrafica(marcha, tiempoOrden);
    estadoVivo = { ...estadoVivo, marcha, pendiente: false, girando: null };
  } catch (e) {
    errorMando = e.message;
    avisoVivo(errorMando);
  } finally {
    ocupadoVivo = false;
    actualizarManeta();
    leerVivo();
  }
});

const potenciometro = document.getElementById("potenciometro");
const referenciaHz = document.getElementById("referencia-hz");
const valorReferencia = document.getElementById("valor-referencia");
const aplicarReferencia = document.getElementById("aplicar-referencia");
const estadoReferencia = document.getElementById("estado-referencia");
let consultandoReferencia = false;

function mostrarHz(hz) {
  return hz.toLocaleString("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " Hz";
}

async function consultarReferencia(hz) {
  if (consultandoReferencia) return;
  const aplicar = hz !== undefined;
  consultandoReferencia = referenciaHz.disabled = aplicarReferencia.disabled = true;
  estadoReferencia.textContent = aplicar ? "Verificando referencia…" : "Leyendo referencia…";
  let disponible = false;
  try {
    const respuesta = await fetch("api/telemetria/referencia", aplicar ? {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hz }),
    } : { cache: "no-store" });
    const datos = await respuesta.json();
    if (!respuesta.ok) throw new Error(typeof datos.detail === "string" ? datos.detail : "No se pudo ajustar la referencia.");
    referenciaHz.min = datos.minimo;
    referenciaHz.max = datos.maximo;
    referenciaHz.value = datos.hz;
    valorReferencia.textContent = mostrarHz(referenciaHz.valueAsNumber);
    estadoReferencia.textContent = aplicar
      ? `Referencia confirmada en P0683: ${mostrarHz(datos.hz)}.`
      : `Referencia en P0683: ${mostrarHz(datos.hz)}. Rango: ${mostrarHz(datos.minimo)}–${mostrarHz(datos.maximo)}.`;
    disponible = true;
  } catch (e) {
    estadoReferencia.textContent = e.message;
    disponible = aplicar;
    if (!disponible) valorReferencia.textContent = "—";
  } finally {
    consultandoReferencia = false;
    referenciaHz.disabled = aplicarReferencia.disabled = !disponible;
  }
}

referenciaHz.addEventListener("input", () => {
  valorReferencia.textContent = mostrarHz(referenciaHz.valueAsNumber);
});
potenciometro.addEventListener("submit", evento => {
  evento.preventDefault();
  if (!referenciaHz.disabled) consultarReferencia(referenciaHz.valueAsNumber);
});

document.addEventListener("pestana-banco", () => {
  if (panelVivo.hidden && !registrandoGraficas()) {
    detenerSondeoVivo();
    historialCadencia.length = 0;
    indicadorCadencia.textContent = "Midiendo la frecuencia de muestreo…";
  }
  else leerVivo();
  if (!panelVivo.hidden) consultarReferencia();
});
window.addEventListener("pagehide", detenerSondeoVivo);
