"use strict";

const panelVivo = document.getElementById("telemetria");
const maneta = document.getElementById("mando-marcha");
const estadoMando = document.getElementById("mando-estado");
const errorVivo = document.getElementById("telemetria-error");
const sesionViva = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, "0")).join("");
const titulosVivos = {
  P0001: "Referencia de velocidad", P0002: "Velocidad del motor", P0003: "Corriente",
  P0004: "Bus CC", P0005: "Frecuencia", P0007: "Tensión de salida", P0009: "Par motor",
  P0010: "Potencia de salida", P0011: "Factor de potencia", P0030: "Temperatura del módulo",
};
const valoresVivos = {};
let estadoVivo = null;
let ocupadoVivo = false;
let debeParar = false;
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
  else if (estadoVivo.marcha) estadoMando.textContent = "Orden de marcha confirmada";
  else estadoMando.textContent = estadoVivo.habilitada ? "Sin orden de marcha" : "Mando físico deshabilitado";
}

async function leerVivo() {
  if (panelVivo.hidden || consultaViva || ocupadoVivo) return;
  const consulta = new AbortController();
  consultaViva = consulta;
  try {
    const respuesta = await fetch("api/telemetria", {
      signal: consulta.signal,
      headers: { "X-Sesion-Telemetria": sesionViva },
    });
    const datos = await respuesta.json();
    if (consulta.signal.aborted) return;
    if (!respuesta.ok) throw new Error(datos.detail || "Sin comunicación con el variador.");
    estadoVivo = datos;
    debeParar = datos.propia;
    for (const dato of datos.lecturas) {
      valoresVivos[dato.codigo].textContent = dato.valor === null
        ? "—" : [dato.valor.toLocaleString("es-AR", { maximumFractionDigits: 3 }), dato.unidad].filter(Boolean).join(" ");
    }
    avisoVivo(errorMando || datos.error || "");
    actualizarManeta();
  } catch (e) {
    if (consulta.signal.aborted) return;
    estadoVivo = null;
    for (const dato of Object.values(valoresVivos)) dato.textContent = "—";
    avisoVivo(e.message);
    actualizarManeta();
  } finally {
    if (consultaViva === consulta) {
      consultaViva = null;
      temporizadorVivo = setTimeout(leerVivo, 250);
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
    method: "POST", keepalive: !marcha,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ marcha, sesion: sesionViva }),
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
  errorMando = "";
  ocupadoVivo = true;
  detenerSondeoVivo();
  actualizarManeta();
  try {
    await ordenarVivo(marcha);
    debeParar = marcha;
    maneta.setAttribute("aria-checked", String(marcha));
    if (marcha && panelVivo.hidden) {
      await ordenarVivo(false);
      debeParar = false;
    }
  } catch (e) {
    errorMando = e.message;
    avisoVivo(errorMando);
  } finally {
    ocupadoVivo = false;
    temporizadorVivo = setTimeout(leerVivo, 1000);
  }
});

function salirVivo() {
  errorMando = "";
  detenerSondeoVivo();
  if (debeParar) ordenarVivo(false).catch(() => {});
}

document.addEventListener("pestana-banco", () => {
  if (panelVivo.hidden) salirVivo();
  else leerVivo();
});
window.addEventListener("pagehide", salirVivo);
