"use strict";

const ventanasCamara = [...document.querySelectorAll("[data-camara]")];
const grupoCamaras = document.querySelector(".camaras");
const lugarEdicion = document.getElementById("camaras-edicion");
const lugarTelemetria = document.getElementById("camaras-telemetria");
let camaraAmpliada = null;
let consultaCamaras;
let siguienteConsulta;

function limitarCamaras() {
  if (grupoCamaras.closest('[role="tabpanel"]').hidden || document.fullscreenElement || camaraAmpliada) return;
  const compacto = matchMedia("(max-width: 800px)").matches;
  const encabezados = ventanasCamara.map(ventana => ventana.querySelector(".camara-cabecera").offsetHeight + 2);
  const inicio = grupoCamaras.getBoundingClientRect().top + window.scrollY;
  const intervalo = parseFloat(getComputedStyle(grupoCamaras).rowGap);
  const alto = compacto
    ? Math.max(80, (window.innerHeight - Math.max(...encabezados)) / 2)
    : Math.max(64, (window.innerHeight - inicio - encabezados.reduce((a, b) => a + b, 0) - intervalo - 16) / 2);
  for (const ventana of ventanasCamara) {
    const [ancho, altoReal] = (ventana.dataset.resolucion || "480,270").split(",").map(Number);
    ventana.style.setProperty("--ancho-video", `${Math.min(ancho, Math.floor(alto * ancho / altoReal))}px`);
  }
}

function actualizarBotonesCamara() {
  for (const ventana of ventanasCamara) {
    const amplia = ventana === document.fullscreenElement || ventana === camaraAmpliada;
    const boton = ventana.querySelector(".maximizar");
    const titulo = ventana.querySelector("h2").textContent;
    boton.textContent = amplia ? "Restaurar" : "Maximizar";
    boton.setAttribute("aria-label", `${boton.textContent} ${titulo}`);
  }
  limitarCamaras();
}

function restaurarCamara() {
  camaraAmpliada.classList.remove("ampliada");
  document.documentElement.classList.remove("camara-ampliada");
  for (const elemento of document.querySelectorAll(".franja, .encabezado, .pestanas, .pie, .panel-parametro, .camara")) {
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
        for (const elemento of document.querySelectorAll(".franja, .encabezado, .pestanas, .pie, .panel-parametro, .camara")) {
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
  if (grupoCamaras.closest('[role="tabpanel"]').hidden || consultaCamaras) return;
  const consulta = new AbortController();
  consultaCamaras = consulta;
  try {
    const respuesta = await fetch("api/camaras", { cache: "no-store", signal: consulta.signal });
    if (!respuesta.ok) throw new Error("estado de cámaras no disponible");
    const estados = await respuesta.json();
    if (consulta.signal.aborted) return;
    for (const ventana of ventanasCamara) {
      const nombre = ventana.dataset.camara;
      const { configurada, con_senal: senal, resolucion } = estados[nombre];
      if (resolucion) {
        const [ancho, alto] = resolucion;
        ventana.dataset.resolucion = resolucion;
        ventana.style.setProperty("--proporcion-video", `${ancho} / ${alto}`);
      }
      const imagen = ventana.querySelector("img");
      const estado = ventana.querySelector(".camara-estado");
      if (configurada && !imagen.hasAttribute("src")) imagen.src = `camara/${nombre}`;
      if (!configurada) imagen.removeAttribute("src");
      imagen.hidden = !senal;
      const texto = configurada ? "Sin señal de la cámara" : "Cámara sin configurar";
      if (estado.textContent !== texto) estado.textContent = texto;
      estado.hidden = senal;
    }
    limitarCamaras();
  } catch {
    if (consulta.signal.aborted) return;
    for (const ventana of ventanasCamara) {
      const estado = ventana.querySelector(".camara-estado");
      ventana.querySelector("img").hidden = true;
      if (estado.textContent !== "Sin conexión con el servidor") estado.textContent = "Sin conexión con el servidor";
      estado.hidden = false;
    }
  } finally {
    if (consulta === consultaCamaras) {
      consultaCamaras = null;
      siguienteConsulta = setTimeout(actualizarCamaras, 1500);
    }
  }
}

document.addEventListener("pestana-banco", () => {
  clearTimeout(siguienteConsulta);
  const lugar = !lugarTelemetria.closest('[role="tabpanel"]').hidden ? lugarTelemetria : lugarEdicion;
  if (grupoCamaras.parentElement !== lugar) lugar.append(grupoCamaras);
  if (lugar.closest('[role="tabpanel"]').hidden) {
    consultaCamaras?.abort();
    consultaCamaras = null;
    for (const ventana of ventanasCamara) {
      const imagen = ventana.querySelector("img");
      imagen.removeAttribute("src");
      imagen.hidden = true;
    }
  } else {
    limitarCamaras();
    actualizarCamaras();
  }
});
window.addEventListener("resize", limitarCamaras);
limitarCamaras();
actualizarCamaras();
