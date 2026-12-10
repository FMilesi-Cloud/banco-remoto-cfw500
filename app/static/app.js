"use strict";

const $ = (id) => document.getElementById(id);
const parametros = new Map();
const selector = $("parametro");
const valor = $("valor");
const opciones = $("opcion-valor");
const aplicar = $("aplicar");
const leer = $("leer");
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

function formato(n, par) {
  if (par.hex) return `0x${n.toString(16).toUpperCase().padStart(4, "0")}`;
  const numero = n.toLocaleString("es-AR", { maximumFractionDigits: par.dec });
  return par.unidad ? `${numero} ${par.unidad}` : numero;
}

function rango(par) {
  const [min, max] = par.limites.map((n) => formato(n, par));
  return `de ${min} a ${max}`;
}

function validarValor(par, mostrarVacio = false) {
  const entrada = opciones.hidden ? valor : opciones;
  const texto = entrada.value.trim().replace(",", ".");
  let error = "";
  let convertido = null;
  if (par && !par.bloqueo && (texto || mostrarVacio)) {
    if (!opciones.hidden) {
      if (Object.hasOwn(par.opciones, texto)) convertido = texto;
      else error = "Seleccioná una opción válida.";
    } else if (par.hex ? !/^(?:0x)?[0-9a-f]{1,4}$/i.test(texto) : !/^-?\d+(\.\d+)?$/.test(texto)) {
      error = par.hex ? "Ingresá un valor hexadecimal de hasta cuatro dígitos." : "Ingresá un valor numérico.";
    } else {
      const n = par.hex ? Number.parseInt(texto, 16) : Number(texto);
      const [minimo, maximo] = par.limites;
      if (n < minimo || n > maximo) {
        error = `Valor fuera de rango. El parámetro admite ${rango(par)}.`;
      } else if (!par.hex && (texto.split(".")[1] || "").replace(/0+$/, "").length > par.dec) {
        error = par.dec ? `${par.codigo} admite hasta ${par.dec} decimales.` : `${par.codigo} requiere un valor entero.`;
      } else {
        convertido = par.hex ? String(n) : texto;
      }
    }
  }
  $("error-valor").textContent = error;
  $("error-valor").hidden = !error;
  entrada.setAttribute("aria-invalid", String(Boolean(error)));
  return convertido;
}

function agregarOpcion(select, clave, texto) {
  const opcion = document.createElement("option");
  opcion.value = clave;
  opcion.textContent = texto;
  select.append(opcion);
}

function configurarEntrada() {
  const par = parametros.get(selector.value);
  const enumerado = par && Object.keys(par.opciones).length > 0;
  valor.value = "";
  valor.hidden = Boolean(enumerado);
  opciones.hidden = !enumerado;
  $("etiqueta-valor").htmlFor = enumerado ? "opcion-valor" : "valor";
  opciones.replaceChildren();
  if (enumerado) {
    agregarOpcion(opciones, "", "Seleccioná un valor");
    for (const [n, texto] of Object.entries(par.opciones)) agregarOpcion(opciones, n, `${n} · ${texto}`);
  }
  $("referencia").hidden = !par;
  $("referencia").open = Boolean(par?.bloqueo);
  $("rango-manual").textContent = par?.rango || "";
  $("pagina").textContent = par ? `WEG V3.8X · pág. ${par.pagina} (PDF ${par.pagina_pdf})${par.propiedades ? " · " + par.propiedades : ""}` : "";
  $("ayuda-valor").textContent = !par ? "Seleccioná un parámetro para ver su rango permitido."
    : par.bloqueo || [
      par.limites ? `Admite ${rango(par)}.` : "",
      par.limites_banco ? "Límite del banco." : "",
      par.requiere_parada ? "Requiere el motor parado." : "",
    ].filter(Boolean).join(" ");
  actualizarBotones();
}

function actualizarBotones(ocupado = false) {
  const par = parametros.get(selector.value);
  const editable = Boolean(par && !par.bloqueo);
  selector.disabled = ocupado;
  valor.disabled = ocupado || !editable || valor.hidden;
  opciones.disabled = ocupado || !editable || opciones.hidden;
  leer.disabled = ocupado || !par;
  aplicar.disabled = ocupado || validarValor(par) == null;
}

selector.addEventListener("change", () => {
  configurarEntrada();
  mostrarResultado("");
});
for (const entrada of [valor, opciones]) {
  entrada.addEventListener("input", () => {
    actualizarBotones();
    mostrarResultado("");
  });
}

async function consultar(par, nuevo = null) {
  const escritura = nuevo !== null;
  actualizarBotones(true);
  mostrarEstado(fuente === "simulador" ? "Acceso simulado" : escritura ? "Verificando…" : "Leyendo…");
  mostrarResultado(escritura ? "Leyendo el parámetro, aplicando y verificando el valor…" : "Consultando el parámetro…");
  try {
    const respuesta = escritura
      ? await fetch(`api/parametros/${par.p}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ valor: nuevo, perfil: par.perfil }),
      })
      : await fetch(`api/parametros/${par.p}?perfil=${encodeURIComponent(par.perfil)}`);
    const datos = await respuesta.json();
    if (!respuesta.ok) {
      mostrarResultado(typeof datos.detail === "string" ? datos.detail : "El parámetro o el valor no es válido.", "error");
      mostrarEstado(respuesta.status === 503 ? "Problema de comunicación" : "Operación no confirmada", "pill-off");
      return;
    }
    const simulado = datos.fuente === "simulador";
    mostrarEstado(simulado ? "Simulador" : "Variador conectado", "pill-ok");
    const destino = simulado ? " en el simulador" : " en el variador";
    if (!escritura) {
      const opcion = datos.opcion ? ` · ${datos.opcion}` : "";
      mostrarResultado(`${datos.codigo} leído${destino}: ${formato(datos.valor, par)}${opcion} (registro Modbus ${datos.crudo}).`, "ok");
    } else if (datos.estado === "confirmado") {
      mostrarResultado(`${datos.codigo} cambiado y confirmado${destino} de ${formato(datos.anterior, par)} a ${formato(datos.leido, par)}.`, "ok");
    } else if (datos.estado === "sin_cambio") {
      mostrarResultado(`${datos.codigo} ya tenía ${formato(datos.leido, par)}${destino}.`, "ok");
    } else {
      mostrarResultado(`${datos.codigo} no coincide${destino}. Se pidió ${formato(datos.solicitado, par)} y se leyó ${formato(datos.leido, par)}.`, "error");
    }
  } catch {
    mostrarEstado("Sin respuesta del servidor", "pill-off");
    mostrarResultado(escritura ? "No se pudo verificar el resultado. Si el pedido llegó al servidor, el valor pudo haber cambiado."
      : "No se pudo completar la lectura.", "error");
  } finally {
    actualizarBotones();
  }
}

$("form-parametro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (selector.disabled) return;
  const par = parametros.get(selector.value);
  const nuevo = validarValor(par, true);
  if (nuevo !== null) await consultar(par, nuevo);
});
leer.addEventListener("click", async () => {
  const par = parametros.get(selector.value);
  if (par && !selector.disabled) await consultar(par);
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
    if (fuente === "simulador") mostrarEstado("Simulador");
    const grupos = { general: "CFW500 V3.8X", softplc: "SoftPLC · Aplicación de usuario", rapp: "RApp · Aplicación residente" };
    for (const [perfil, etiqueta] of Object.entries(grupos)) {
      const grupo = document.createElement("optgroup");
      grupo.label = etiqueta;
      for (const par of info.parametros.filter((p) => p.perfil === perfil)) {
        const clave = `${par.p}:${par.perfil}`;
        parametros.set(clave, par);
        agregarOpcion(grupo, clave, `${par.codigo} · ${par.nombre}${par.bloqueo ? " · Consulta" : ""}`);
      }
      selector.append(grupo);
    }
    configurarEntrada();
  })
  .catch(() => mostrarResultado("No se pudo cargar la lista de parámetros. Recargá la página.", "error"));
