"use strict";

const $ = (id) => document.getElementById(id);
const parametros = new Map();
const numero = $("parametro");
const valor = $("valor");
const boton = $("aplicar");
let fuente;

function codigoSeleccionado() {
  const texto = numero.value.trim();
  return /^p?\d{1,4}$/i.test(texto) ? Number(texto.replace(/^p/i, "")) : null;
}

function mostrarEstado(texto, clase = "") {
  const enlace = $("enlace");
  enlace.textContent = texto;
  enlace.className = clase ? `pill ${clase}` : "pill";
}

function mostrarResultado(texto, clase = "") {
  const resultado = $("resultado");
  resultado.textContent = texto;
  resultado.className = clase ? `resultado ${clase}` : "resultado";
  resultado.hidden = !texto;
}

function actualizarAyuda() {
  const par = parametros.get(codigoSeleccionado());
  $("ayuda-valor").textContent = par
    ? `${par.nombre}. De ${par.minimo} a ${par.maximo} ${par.unidad} (${par.dec ? "hasta un decimal" : "entero"}).`
    : "Ingresá el valor en la unidad del parámetro.";
}

$("form-parametro").addEventListener("input", () => {
  actualizarAyuda();
  mostrarResultado("");
});

$("form-parametro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (boton.disabled) return;

  const p = codigoSeleccionado();
  const nuevo = valor.value.trim().replace(",", ".");
  if (p == null || !/^\d+(\.\d)?$/.test(nuevo)) {
    mostrarResultado("Ingresá un número de parámetro y un valor con hasta un decimal.", "error");
    return;
  }

  boton.disabled = numero.disabled = valor.disabled = true;
  mostrarEstado(fuente === "simulador" ? "Acceso simulado" : "Verificando…");
  mostrarResultado("Leyendo el parámetro, aplicando y verificando el valor…");
  try {
    const respuesta = await fetch(`api/parametros/${p}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ valor: nuevo }),
    });
    const datos = await respuesta.json();
    if (!respuesta.ok) {
      mostrarResultado(typeof datos.detail === "string" ? datos.detail : "El número o el valor no es válido.", "error");
      mostrarEstado(respuesta.status === 503 ? "Problema de comunicación" : "Cambio no confirmado", "pill-off");
      return;
    }
    const formato = (n) => `${n.toLocaleString("es-AR")} ${datos.unidad}`;
    const simulado = datos.fuente === "simulador";
    mostrarEstado(simulado ? "Simulador" : "Variador conectado", "pill-ok");
    const destino = simulado ? " en el simulador" : " en el variador";
    if (datos.estado === "confirmado") {
      mostrarResultado(`${datos.codigo} cambiado y confirmado${destino} de ${formato(datos.anterior)} a ${formato(datos.leido)}.`, "ok");
    } else if (datos.estado === "sin_cambio") {
      mostrarResultado(`${datos.codigo} ya tenía ${formato(datos.leido)}${destino}.`, "ok");
    } else {
      mostrarResultado(`${datos.codigo} no coincide${destino}. Se pidió ${formato(datos.solicitado)} y se leyó ${formato(datos.leido)}.`, "error");
    }
  } catch {
    mostrarEstado("Sin respuesta del servidor", "pill-off");
    mostrarResultado("No se pudo verificar el resultado. Si el pedido llegó al servidor, el valor pudo haber cambiado.", "error");
  } finally {
    boton.disabled = numero.disabled = valor.disabled = false;
  }
});

function sinLogo() { $("logo").hidden = true; $("logo-texto").hidden = false; }
$("logo").addEventListener("error", sinLogo);
if ($("logo").complete && !$("logo").naturalWidth) sinLogo();

fetch("api/info")
  .then((respuesta) => respuesta.json())
  .then((info) => {
    fuente = info.fuente;
    if (fuente === "simulador" && !boton.disabled && $("enlace").textContent === "En espera") mostrarEstado("Simulador");
    for (const par of info.parametros) {
      parametros.set(par.p, par);
      const opcion = document.createElement("option");
      opcion.value = String(par.p).padStart(4, "0");
      opcion.label = par.nombre;
      $("parametros").append(opcion);
    }
    actualizarAyuda();
  })
  .catch(() => {}); // El formulario sigue disponible y el servidor valida los parámetros.
