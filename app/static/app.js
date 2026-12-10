"use strict";

const $ = (id) => document.getElementById(id);
const parametros = new Map();
const selector = $("parametro");
const valor = $("valor");
const boton = $("aplicar");
let fuente;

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

function rango(par) {
  return `De ${par.minimo.toLocaleString("es-AR")} a ${par.maximo.toLocaleString("es-AR")} ${par.unidad}`;
}

function validarValor(mostrarVacio = false) {
  const par = parametros.get(Number(selector.value));
  const texto = valor.value.trim().replace(",", ".");
  let error = "";
  if (par && (texto || mostrarVacio)) {
    if (!/^-?\d+(\.\d+)?$/.test(texto)) {
      error = "Ingresá un valor numérico.";
    } else if (Number(texto) < par.minimo || Number(texto) > par.maximo) {
      error = `Valor fuera de rango. ${rango(par)}.`;
    } else if ((texto.split(".")[1] || "").replace(/0+$/, "").length > par.dec) {
      error = par.dec ? `${par.codigo} admite hasta ${par.dec} decimal.` : `${par.codigo} requiere un valor entero.`;
    }
  }
  $("error-valor").textContent = error;
  $("error-valor").hidden = !error;
  valor.setAttribute("aria-invalid", String(Boolean(error)));
  return Boolean(par && texto && !error);
}

function actualizarFormulario() {
  const par = parametros.get(Number(selector.value));
  $("ayuda-valor").textContent = par
    ? `${rango(par)} (${par.dec ? "hasta un decimal" : "entero"}).`
    : "Seleccioná un parámetro para ver su rango permitido.";
  valor.disabled = !par;
  boton.disabled = !validarValor();
}

selector.addEventListener("change", () => {
  actualizarFormulario();
  mostrarResultado("");
});
valor.addEventListener("input", () => {
  boton.disabled = !validarValor();
  mostrarResultado("");
});

$("form-parametro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (selector.disabled || !validarValor(true)) return;

  const p = Number(selector.value);
  const nuevo = valor.value.trim().replace(",", ".");
  boton.disabled = selector.disabled = valor.disabled = true;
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
    selector.disabled = false;
    actualizarFormulario();
  }
});

function sinLogo() { $("logo").hidden = true; $("logo-texto").hidden = false; }
$("logo").addEventListener("error", sinLogo);
if ($("logo").complete && !$("logo").naturalWidth) sinLogo();

fetch("api/info")
  .then((respuesta) => {
    if (!respuesta.ok) throw new Error("No se pudo cargar el catálogo.");
    return respuesta.json();
  })
  .then((info) => {
    fuente = info.fuente;
    if (fuente === "simulador" && !boton.disabled && $("enlace").textContent === "En espera") mostrarEstado("Simulador");
    for (const par of info.parametros) {
      parametros.set(par.p, par);
      const opcion = document.createElement("option");
      opcion.value = String(par.p);
      opcion.textContent = `${par.codigo} · ${par.nombre}`;
      selector.append(opcion);
    }
    selector.disabled = false;
    actualizarFormulario();
  })
  .catch(() => mostrarResultado("No se pudo cargar la lista de parámetros. Recargá la página.", "error"));
