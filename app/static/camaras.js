"use strict";

const ventanasCamara = [...document.querySelectorAll("[data-camara]")];
let camaraAmpliada = null;

function actualizarBotonesCamara() {
  for (const ventana of ventanasCamara) {
    const amplia = ventana === document.fullscreenElement || ventana === camaraAmpliada;
    const boton = ventana.querySelector(".maximizar");
    const titulo = ventana.querySelector("h2").textContent;
    boton.textContent = amplia ? "Restaurar" : "Maximizar";
    boton.setAttribute("aria-label", `${boton.textContent} ${titulo}`);
  }
}

function restaurarCamara() {
  camaraAmpliada.classList.remove("ampliada");
  document.documentElement.classList.remove("camara-ampliada");
  for (const elemento of document.querySelectorAll(".franja, .encabezado, .pie, .panel-parametro, .camara")) {
    elemento.inert = false;
  }
  camaraAmpliada.querySelector(".maximizar").focus();
  camaraAmpliada = null;
  actualizarBotonesCamara();
}

for (const ventana of ventanasCamara) {
  const boton = ventana.querySelector(".maximizar");
  const imagen = ventana.querySelector("img");
  imagen.addEventListener("error", () => {
    imagen.hidden = true;
    imagen.removeAttribute("src"); // la próxima consulta de estado vuelve a abrir la transmisión
    const estado = ventana.querySelector(".camara-estado");
    estado.textContent = "No se pudo abrir el video. Reintentando…";
    estado.hidden = false;
  });
  boton.addEventListener("click", async () => {
    if (document.fullscreenElement === ventana) {
      await document.exitFullscreen();
    } else if (camaraAmpliada === ventana) {
      restaurarCamara();
    } else {
      try {
        await ventana.requestFullscreen();
      } catch {
        camaraAmpliada = ventana;
        ventana.classList.add("ampliada");
        document.documentElement.classList.add("camara-ampliada");
        for (const elemento of document.querySelectorAll(".franja, .encabezado, .pie, .panel-parametro, .camara")) {
          if (elemento !== ventana) elemento.inert = true;
        }
      }
    }
    actualizarBotonesCamara();
  });
}

document.addEventListener("fullscreenchange", actualizarBotonesCamara);
document.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape" && camaraAmpliada) restaurarCamara();
});

async function actualizarCamaras() {
  try {
    const respuesta = await fetch("api/camaras", { cache: "no-store" });
    if (!respuesta.ok) throw new Error("estado de cámaras no disponible");
    const estados = await respuesta.json();
    for (const ventana of ventanasCamara) {
      const nombre = ventana.dataset.camara;
      const { configurada, con_senal: senal } = estados[nombre];
      const imagen = ventana.querySelector("img");
      const estado = ventana.querySelector(".camara-estado");
      if (configurada && !imagen.hasAttribute("src")) imagen.src = `camara/${nombre}`;
      if (!configurada) imagen.removeAttribute("src");
      imagen.hidden = !senal;
      const texto = configurada ? "Sin señal de la cámara" : "Cámara sin configurar";
      if (estado.textContent !== texto) estado.textContent = texto;
      estado.hidden = senal;
    }
  } catch {
    for (const ventana of ventanasCamara) {
      const estado = ventana.querySelector(".camara-estado");
      ventana.querySelector("img").hidden = true;
      if (estado.textContent !== "Sin conexión con el servidor") estado.textContent = "Sin conexión con el servidor";
      estado.hidden = false;
    }
  } finally {
    setTimeout(actualizarCamaras, 1500);
  }
}

actualizarCamaras();
