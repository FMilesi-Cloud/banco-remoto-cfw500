"use strict";

const pestanasBanco = [...document.querySelectorAll('[role="tab"]')];
const lectorDocumentos = document.getElementById("lector-documentos");

function activarPestana(pestana) {
  for (const boton of pestanasBanco) {
    const activa = boton === pestana;
    boton.setAttribute("aria-selected", String(activa));
    boton.tabIndex = activa ? 0 : -1;
    document.getElementById(boton.getAttribute("aria-controls")).hidden = !activa;
  }
  const panel = document.getElementById(pestana.getAttribute("aria-controls"));
  document.dispatchEvent(new Event("pestana-banco"));
  if (panel.dataset.documentos && !panel.dataset.iniciado) cargarBiblioteca(panel);
}

for (const pestana of pestanasBanco) {
  pestana.addEventListener("click", () => activarPestana(pestana));
  pestana.addEventListener("keydown", (evento) => {
    const posicion = pestanasBanco.indexOf(pestana);
    const total = pestanasBanco.length;
    const destinos = { ArrowLeft: (posicion - 1 + total) % total, ArrowRight: (posicion + 1) % total, Home: 0, End: total - 1 };
    if (!Object.hasOwn(destinos, evento.key)) return;
    evento.preventDefault();
    const siguiente = pestanasBanco[destinos[evento.key]];
    siguiente.focus();
    activarPestana(siguiente);
  });
}

async function obtenerJson(url) {
  const respuesta = await fetch(url);
  if (!respuesta.ok) throw new Error("Documento no disponible");
  return respuesta.json();
}

async function cargarBiblioteca(panel) {
  panel.dataset.iniciado = "true";
  const seccion = panel.dataset.documentos;
  panel.append(lectorDocumentos.content.cloneNode(true));
  const selector = panel.querySelector("select");
  const estado = panel.querySelector(".estado-pdf");
  const controles = panel.querySelector(".controles-pdf");
  const imagen = panel.querySelector(".pagina-pdf");
  const entrada = controles.querySelector("input");
  const anterior = controles.querySelector("[data-pdf-anterior]");
  const siguiente = controles.querySelector("[data-pdf-siguiente]");
  const origen = `api/documentos/${seccion}`;
  let actual = null;
  let paginas = 0;
  const descarga = seccion === "banco" ? null : document.createElement("a");
  if (descarga) {
    descarga.textContent = "Descargar PDF";
    controles.append(descarga);
  }

  function mostrarPagina(numero) {
    if (!paginas) return;
    const pagina = Math.max(1, Math.min(paginas, Math.trunc(numero) || 1));
    entrada.value = String(pagina);
    anterior.disabled = pagina === 1;
    siguiente.disabled = pagina === paginas;
    imagen.hidden = true;
    imagen.alt = `Página ${pagina} de ${actual.titulo}`;
    estado.textContent = "Cargando página…";
    imagen.src = `${origen}/${encodeURIComponent(actual.nombre)}/pagina/${pagina}`;
  }

  imagen.addEventListener("load", () => {
    if (!paginas) return;
    imagen.hidden = false;
    estado.textContent = "";
  });
  imagen.addEventListener("error", () => {
    if (paginas) estado.textContent = "No se pudo mostrar esta página.";
  });
  entrada.addEventListener("change", () => mostrarPagina(entrada.valueAsNumber));
  anterior.addEventListener("click", () => mostrarPagina(entrada.valueAsNumber - 1));
  siguiente.addEventListener("click", () => mostrarPagina(entrada.valueAsNumber + 1));

  estado.textContent = "Cargando documentos…";
  try {
    const documentos = await obtenerJson(origen);
    if (!documentos.length) {
      estado.textContent = {
        guias: "Todavía no hay guías publicadas.",
        manual: "El manual no está disponible.",
        banco: "Todavía no hay documentación del banco publicada.",
      }[seccion];
      return;
    }
    for (const doc of documentos) selector.add(new Option(doc.titulo, doc.nombre));
    selector.parentElement.hidden = documentos.length === 1 && seccion === "manual";

    async function elegirDocumento() {
      const doc = documentos.find((item) => item.nombre === selector.value);
      if (!doc) return;
      actual = doc;
      paginas = 0;
      controles.hidden = imagen.hidden = true;
      imagen.removeAttribute("src");
      estado.textContent = "Abriendo documento…";
      const ruta = `${origen}/${encodeURIComponent(doc.nombre)}`;
      try {
        const datos = await obtenerJson(ruta);
        if (doc !== actual) return;
        paginas = datos.paginas;
        if (!paginas) throw new Error("PDF vacío");
        entrada.max = String(paginas);
        controles.querySelector("[data-pdf-total]").textContent = `de ${paginas}`;
        if (descarga) descarga.href = `${ruta}/descargar`;
        controles.hidden = false;
        mostrarPagina(1);
      } catch {
        if (doc === actual) estado.textContent = "No se pudo abrir este PDF.";
      }
    }

    selector.addEventListener("change", elegirDocumento);
    await elegirDocumento();
  } catch {
    estado.textContent = "No se pudo cargar la lista de documentos.";
  }
}
