"use strict";

const VENTANA_GRAFICAS_MS = 120_000;
const muestrasGraficas = [];
const ordenesGraficas = [];
const formatoGrafica = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 3 });
const seriesDinamicas = [
  { codigo: "P0001", nombre: "Referencia", color: "#503ba8" },
  { codigo: "P0005", nombre: "Frecuencia", color: "#185db1" },
  { codigo: "P0003", nombre: "Corriente", color: "#a94314" },
  { codigo: "P0009", nombre: "Par motor", color: "#087968" },
];
const graficasXY = [
  { id: "tension", x: "P0005", y: "P0007", color: "#185db1" },
  { id: "corriente", x: "P0009", y: "P0003", color: "#a94314" },
  { id: "factor", x: "P0009", y: "P0011", color: "#087968" },
].map(grafica => ({
  ...grafica,
  canvas: document.getElementById("grafica-" + grafica.id),
  lectura: document.getElementById("muestra-" + grafica.id),
}));
const canvasDinamica = document.getElementById("grafica-dinamica");
let inicioGraficas;
let marchaGrafica = null;

function marcarOrdenGrafica(marcha, tiempo = performance.now()) {
  if (marcha !== null && marchaGrafica !== null && marcha !== marchaGrafica) {
    ordenesGraficas.push({ marcha, tiempo });
  }
  marchaGrafica = marcha;
}

function interrumpirGraficas() {
  if (muestrasGraficas.length) {
    marcarOrdenGrafica(null);
    muestrasGraficas.push({ tiempo: performance.now(), datos: new Map() });
  }
}

function guardarMuestraGraficas(datos, marcha) {
  const tiempo = performance.now();
  inicioGraficas ??= tiempo;
  marcarOrdenGrafica(marcha, tiempo);
  muestrasGraficas.push({ tiempo, datos });
  for (const historial of [muestrasGraficas, ordenesGraficas]) {
    while (historial.length && historial[0].tiempo < tiempo - VENTANA_GRAFICAS_MS) historial.shift();
  }
  dibujarGraficas();
}

function prepararGrafica(canvas) {
  const ancho = canvas.clientWidth;
  const alto = canvas.clientHeight;
  if (!ancho || !alto) return null;
  const escala = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(ancho * escala)) canvas.width = Math.round(ancho * escala);
  if (canvas.height !== Math.round(alto * escala)) canvas.height = Math.round(alto * escala);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(escala, 0, 0, escala, 0, 0);
  ctx.clearRect(0, 0, ancho, alto);
  ctx.font = "12px system-ui, sans-serif";
  ctx.textBaseline = "middle";
  return { ctx, ancho, alto };
}

function lineaGrafica(ctx, x1, y1, x2, y2, color) {
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function textoGrafica(ctx, texto, x, y, alineacion = "left", color = "#44516a") {
  ctx.textAlign = alineacion;
  ctx.fillStyle = color;
  ctx.fillText(texto, x, y);
}

function limitesGrafica(valores, amplitud) {
  const min = Math.min(0, ...valores);
  const max = Math.max(0, ...valores);
  return max > min ? [min, max] : [0, amplitud];
}

function escalaGrafica([min, max], origen, fin) {
  return valor => origen + (valor - min) / (max - min) * (fin - origen);
}

function dibujarXY({ canvas, lectura, x, y, color }) {
  const superficie = prepararGrafica(canvas);
  if (!superficie) return;
  const { ctx, ancho, alto } = superficie;
  const pares = muestrasGraficas.map(({ datos }) => [datos.get(x), datos.get(y)])
    .filter(par => par.every(dato => Number.isFinite(dato?.valor)));
  const limitesX = limitesGrafica(pares.map(par => par[0].valor), 1);
  const limitesY = limitesGrafica(pares.map(par => par[1].valor), 1);
  const izquierda = 54, derecha = ancho - 18, arriba = 13, abajo = alto - 25;
  const aX = escalaGrafica(limitesX, izquierda, derecha);
  const aY = escalaGrafica(limitesY, abajo, arriba);
  for (let paso = 0; paso <= 4; paso++) {
    const valorX = limitesX[0] + (limitesX[1] - limitesX[0]) * paso / 4;
    const valorY = limitesY[0] + (limitesY[1] - limitesY[0]) * paso / 4;
    lineaGrafica(ctx, aX(valorX), arriba, aX(valorX), abajo, "#dbe2ee");
    lineaGrafica(ctx, izquierda, aY(valorY), derecha, aY(valorY), "#dbe2ee");
    textoGrafica(ctx, formatoGrafica.format(valorX), aX(valorX), abajo + 14, "center");
    textoGrafica(ctx, formatoGrafica.format(valorY), izquierda - 7, aY(valorY), "right");
  }
  const actual = [muestrasGraficas.at(-1)?.datos.get(x), muestrasGraficas.at(-1)?.datos.get(y)];
  const hayActual = actual.every(dato => Number.isFinite(dato?.valor));
  pares.forEach(([dx, dy], indice) => {
    const ultimo = hayActual && indice === pares.length - 1;
    ctx.fillStyle = color;
    ctx.globalAlpha = ultimo ? 1 : .35;
    ctx.beginPath();
    ctx.arc(aX(dx.valor), aY(dy.valor), ultimo ? 5 : 3, 0, 2 * Math.PI);
    ctx.fill();
  });
  ctx.globalAlpha = 1;
  const etiqueta = hayActual
    ? actual.map(dato => [formatoGrafica.format(dato.valor), dato.unidad].filter(Boolean).join(" ")).join(" · ")
    : "Esperando una lectura válida de ambos parámetros";
  if (lectura.textContent !== etiqueta) lectura.textContent = etiqueta;
}

function dibujarDinamica() {
  const superficie = prepararGrafica(canvasDinamica);
  if (!superficie) return;
  const { ctx, ancho, alto } = superficie;
  const izquierda = 62, derecha = ancho - 18;
  const ahora = muestrasGraficas.at(-1)?.tiempo ?? 0;
  const origen = inicioGraficas ?? ahora;
  const inicio = Math.max(origen, ahora - VENTANA_GRAFICAS_MS);
  const fin = Math.max(ahora, inicio + 10_000);
  const aX = escalaGrafica([inicio, fin], izquierda, derecha);
  const carril = (alto - 66) / seriesDinamicas.length;

  seriesDinamicas.forEach(({ codigo, nombre, color }, indice) => {
    const puntos = muestrasGraficas.map(muestra => ({ tiempo: muestra.tiempo, dato: muestra.datos.get(codigo) }));
    // Un cambio de unidad exige una escala nueva. No se unen lecturas con escalas distintas.
    const unidad = puntos.findLast(punto => Number.isFinite(punto.dato?.valor))?.dato.unidad;
    const validos = puntos.filter(punto => punto.dato?.unidad === unidad && Number.isFinite(punto.dato?.valor));
    const limites = limitesGrafica(validos.map(punto => punto.dato.valor), 1);
    const arriba = 53 + indice * carril, abajo = arriba + carril - 25;
    const aY = escalaGrafica(limites, abajo, arriba);
    const titulo = unidad ? `${codigo} · ${nombre} (${unidad})` : `${codigo} · ${nombre}`;
    textoGrafica(ctx, titulo, izquierda, arriba - 10, "left", color);
    for (const valor of limites) {
      lineaGrafica(ctx, izquierda, aY(valor), derecha, aY(valor), "#dbe2ee");
      textoGrafica(ctx, formatoGrafica.format(valor), izquierda - 7, aY(valor), "right");
    }
    let anterior;
    for (const { tiempo, dato } of puntos) {
      if (dato?.unidad !== unidad || !Number.isFinite(dato?.valor)) {
        anterior = null;
        continue;
      }
      const x = aX(tiempo), y = aY(dato.valor);
      if (anterior && tiempo - anterior.tiempo <= 2000) {
        ctx.lineWidth = 2;
        lineaGrafica(ctx, anterior.x, anterior.y, x, y, color);
        ctx.lineWidth = 1;
      }
      ctx.fillStyle = color;
      ctx.fillRect(x - 1, y - 1, 2, 2);
      anterior = { x, y, tiempo };
    }
  });

  ordenesGraficas.forEach(({ marcha, tiempo }) => {
    const x = aX(tiempo), color = marcha ? "#087968" : "#a94314";
    ctx.setLineDash([4, 4]);
    lineaGrafica(ctx, x, 32, x, alto - 31, color);
    ctx.setLineDash([]);
    const etiqueta = marcha ? "Marcha" : "Parada";
    textoGrafica(ctx, etiqueta, x, marcha ? 11 : 24, x + 48 > derecha ? "right" : "left", color);
  });
  for (let paso = 0; paso <= 4; paso++) {
    const tiempo = inicio + (fin - inicio) * paso / 4;
    textoGrafica(ctx, formatoGrafica.format(Math.round((tiempo - origen) / 100) / 10), aX(tiempo), alto - 21, "center");
  }
  textoGrafica(ctx, "Tiempo transcurrido (s)", (izquierda + derecha) / 2, alto - 6, "center");
}

function dibujarGraficas() {
  graficasXY.forEach(dibujarXY);
  dibujarDinamica();
}

const observarGraficas = new ResizeObserver(dibujarGraficas);
for (const grafica of graficasXY) observarGraficas.observe(grafica.canvas);
observarGraficas.observe(canvasDinamica);
