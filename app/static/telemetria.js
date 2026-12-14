"use strict";

const INTERVALO_TELEMETRIA_MS = 125;
const panelVivo = document.getElementById("telemetria");
const maneta = document.getElementById("mando-marcha");
const estadoMando = document.getElementById("mando-estado");
const manetasDI = [...document.querySelectorAll("[data-di]")];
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
  const ms = estadoVivo?.multispeed;
  if (!estadoVivo?.marcha && !estadoVivo?.pendiente && ms?.activo && !ms.habilitado) maneta.disabled = true;
  const di = estadoVivo?.entradas_digitales;
  for (const b of manetasDI) {
    const entrada = di?.entradas.find(e => e.entrada === Number(b.dataset.di));
    b.setAttribute("aria-checked", String(Boolean(entrada?.valor)));
    b.disabled = ocupadoVivo || !di?.habilitadas || Boolean(estadoVivo?.pendiente) ||
      !estadoVivo?.lecturas.some(dato => dato.valor !== null);
  }
  const noSimuladas = di?.entradas.filter(e => !e.simulada).map(e => "DI" + e.entrada) || [];
  document.getElementById("di-aviso").textContent = !di ? "Esperando estado de entradas." :
    !di.habilitadas ? "Entradas virtuales disponibles en simulador; actuación física no conectada." :
    noSimuladas.length ? "Funciones aún no simuladas: " + noSimuladas.join(", ") + ". Los contactos cambian de estado." : "";
  document.getElementById("ms-info").hidden = !ms?.activo;
  document.getElementById("ms-estado").textContent = ms?.habilitado ? "Multispeed habilitado · " + ms.modo : "Multispeed no habilitado";
  const ref = document.getElementById("ms-referencia");
  ref.hidden = !ms?.habilitado;
  if (ms?.habilitado) ref.textContent = "DI2 DI3 DI4: " + ms.bits.toString(2).padStart(3,"0") +
    " · P" + String(ms.parametro).padStart(4,"0") + " · " + ms.referencia_hz.toFixed(1) + " Hz";
  document.getElementById("ms-requisitos").textContent = ms?.habilitado ? "Seleccioná la combinación y accioná DI1. Las manetas representan entradas virtuales." :
    (ms?.errores || ["Esperando lectura de la parametrización."]).join(" · ");
  if (!estadoVivo) estadoMando.textContent = "Estado sin confirmar";
  else if (estadoVivo.pendiente) estadoMando.textContent = "Parada pendiente de confirmar";
  else if (estadoVivo.marcha && estadoVivo.girando === null) estadoMando.textContent = "Marcha · Movimiento sin confirmar";
  else if (estadoVivo.marcha) estadoMando.textContent = estadoVivo.girando ? "Marcha · Motor girando" : "Marcha · Motor detenido";
  else estadoMando.textContent = estadoVivo.habilitada ? "Sin orden de marcha" : "Mando físico deshabilitado";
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
    guardarMuestraGraficas(lecturas);
    avisoVivo(errorMando || datos.error_mando || datos.error || "");
    actualizarManeta();
  } catch (e) {
    if (consulta.signal.aborted) return;
    if (estadoVivo) estadoVivo = { ...estadoVivo, girando: null, lecturas: [], multispeed: null, entradas_digitales: null };
    guardarMuestraGraficas(new Map());
    for (const dato of Object.values(valoresVivos)) dato.textContent = "—";
    avisoVivo(e.message);
    actualizarManeta();
  } finally {
    if (consultaViva === consulta) {
      consultaViva = null;
      const espera = Math.max(0, INTERVALO_TELEMETRIA_MS - (performance.now() - inicioConsulta));
      temporizadorVivo = setTimeout(leerVivo, espera);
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

for (const b of manetasDI) {
  b.addEventListener("click", async () => {
    if (ocupadoVivo || b.disabled || !estadoVivo?.entradas_digitales?.habilitadas) return;
    ocupadoVivo = true;
    detenerSondeoVivo();
    actualizarManeta();
    try {
      const entrada = Number(b.dataset.di);
      const valor = !estadoVivo.entradas_digitales.entradas.find(e => e.entrada === entrada).valor;
      const respuesta = await fetch("api/telemetria/di", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({entrada, valor})
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.detail || "Entrada rechazada.");
      estadoVivo = {...estadoVivo, ...datos};
      errorMando = "";
    } catch (e) {
      errorMando = e.message;
      avisoVivo(errorMando);
      estadoVivo = {...estadoVivo, multispeed: null, entradas_digitales: null};
    } finally {
      ocupadoVivo = false;
      actualizarManeta();
      leerVivo();
    }
  });
}

document.addEventListener("pestana-banco", () => {
  if (panelVivo.hidden && !registrandoGraficas()) detenerSondeoVivo();
  else leerVivo();
});
window.addEventListener("pagehide", detenerSondeoVivo);
