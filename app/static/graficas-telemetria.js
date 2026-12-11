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
const graficasIndividuales = [
  { id: "tension", x: "P0005", y: "P0007", color: "#185db1" },
  { id: "corriente", y: "P0003", color: "#a94314" },
  { id: "factor", y: "P0011", color: "#087968" },
].map(grafica => ({
  ...grafica,
  canvas: document.getElementById("grafica-" + grafica.id),
  lectura: document.getElementById("muestra-" + grafica.id),
}));
const canvasDinamica = document.getElementById("grafica-dinamica");
const estadoRegistro = document.getElementById("estado-registro");
const puntosGraficas = new Map();
let inicioGraficas;
let finGraficas;
let paradaGraficas;
let ceroDesde;
let limiteRegistro;

function registrandoGraficas() {
  return inicioGraficas !== undefined && finGraficas === undefined;
}

function terminarRegistro(tiempo, mensaje) {
  finGraficas = tiempo;
  clearTimeout(limiteRegistro);
  estadoRegistro.textContent = mensaje;
  dibujarGraficas();
}

function marcarOrdenGrafica(marcha, tiempo) {
  if (marcha) {
    muestrasGraficas.length = 0;
    ordenesGraficas.length = 0;
    inicioGraficas = tiempo;
    finGraficas = paradaGraficas = ceroDesde = undefined;
    clearTimeout(limiteRegistro);
    limiteRegistro = setTimeout(() => {
      terminarRegistro(tiempo + VENTANA_GRAFICAS_MS, "Registro finalizado al alcanzar los 120 segundos.");
    }, Math.max(0, tiempo + VENTANA_GRAFICAS_MS - performance.now()));
    estadoRegistro.textContent = "Registrando marcha…";
  } else {
    if (!registrandoGraficas() || paradaGraficas !== undefined) return;
    paradaGraficas = tiempo;
    estadoRegistro.textContent = "Registrando la parada hasta un segundo después de que P0002 vuelva a cero…";
  }
  ordenesGraficas.push({ marcha, tiempo });
  dibujarGraficas();
}

function guardarMuestraGraficas(datos, tiempo = performance.now()) {
  if (!registrandoGraficas()) return;
  const limite = inicioGraficas + VENTANA_GRAFICAS_MS;
  if (tiempo >= limite) {
    terminarRegistro(limite, "Registro finalizado al alcanzar los 120 segundos.");
    return;
  }
  if (paradaGraficas !== undefined && tiempo >= paradaGraficas) {
    if (datos.get("P0002")?.valor === 0) {
      ceroDesde ??= tiempo;
      const finParada = ceroDesde + 1000;
      if (tiempo >= finParada) {
        if (tiempo === finParada) muestrasGraficas.push({ tiempo, datos });
        terminarRegistro(finParada, "Registro finalizado un segundo después de que P0002 llegó a cero.");
        return;
      }
    } else {
      ceroDesde = undefined;
    }
  }
  muestrasGraficas.push({ tiempo, datos });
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

function segundosRegistro(tiempo) {
  return (tiempo - (inicioGraficas ?? tiempo)) / 1000;
}

function ejeTiempo(ancho) {
  const transcurrido = segundosRegistro(finGraficas ?? muestrasGraficas.at(-1)?.tiempo ?? inicioGraficas ?? 0);
  const divisiones = Math.max(2, Math.floor(ancho / 48));
  const paso = [0.25, 0.5, 1, 2, 5, 10, 15, 20, 30, 60].find(valor => valor * divisiones >= Math.max(2, transcurrido));
  const fin = finGraficas === undefined
    ? Math.min(VENTANA_GRAFICAS_MS / 1000, Math.max(2, Math.ceil(transcurrido / paso) * paso))
    : Math.max(transcurrido, 0.25);
  return { fin, paso };
}

function datoTiempo(tiempo) {
  return { codigo: "Tiempo", valor: segundosRegistro(tiempo), unidad: "s" };
}

function dibujarGraficaIndividual({ canvas, lectura, x, y, color }) {
  const superficie = prepararGrafica(canvas);
  if (!superficie) return;
  const { ctx, ancho, alto } = superficie;
  const pares = muestrasGraficas.map(({ datos, tiempo }) => ({
    tiempo,
    dx: x ? datos.get(x) : datoTiempo(tiempo),
    dy: datos.get(y),
  }));
  const validos = pares.filter(({ dx, dy }) => Number.isFinite(dx?.valor) && Number.isFinite(dy?.valor));
  const izquierda = 54, derecha = ancho - 18, arriba = 13, abajo = alto - 25;
  const limitesY = limitesGrafica(validos.map(({ dy }) => dy.valor), 1);
  const temporal = x ? null : ejeTiempo(derecha - izquierda);
  const limitesX = temporal ? [0, temporal.fin] : limitesGrafica(validos.map(({ dx }) => dx.valor), 1);
  const aX = escalaGrafica(limitesX, izquierda, derecha);
  const aY = escalaGrafica(limitesY, abajo, arriba);
  const divisionesX = temporal ? Math.floor(temporal.fin / temporal.paso) : 4;
  for (let i = 0; i <= divisionesX; i++) {
    const valorX = temporal ? i * temporal.paso : limitesX[0] + (limitesX[1] - limitesX[0]) * i / 4;
    lineaGrafica(ctx, aX(valorX), arriba, aX(valorX), abajo, "#dbe2ee");
    textoGrafica(ctx, formatoGrafica.format(valorX), aX(valorX), abajo + 14, "center");
  }
  for (let i = 0; i <= 4; i++) {
    const valorY = limitesY[0] + (limitesY[1] - limitesY[0]) * i / 4;
    lineaGrafica(ctx, izquierda, aY(valorY), derecha, aY(valorY), "#dbe2ee");
    textoGrafica(ctx, formatoGrafica.format(valorY), izquierda - 7, aY(valorY), "right");
  }
  const puntos = [];
  let anterior;
  for (const { dx, dy, tiempo } of pares) {
    if (!Number.isFinite(dx?.valor) || !Number.isFinite(dy?.valor)) {
      anterior = null;
      continue;
    }
    const punto = { x: aX(dx.valor), y: aY(dy.valor), dx, dy };
    dibujarPunto(ctx, punto, anterior, tiempo, color);
    puntos.push(punto);
    anterior = { x: punto.x, y: punto.y, dx: punto.dx, dy: punto.dy, tiempo };
  }
  puntosGraficas.set(canvas, puntos);
  const actual = pares.at(-1);
  const etiqueta = actual && validos.at(-1) === actual
    ? [actual.dx, actual.dy].map(textoDato).join(" · ")
    : validos.length ? "Última lectura incompleta" : "Sin muestras";
  if (lectura.textContent !== etiqueta) lectura.textContent = etiqueta;
}

function dibujarDinamica() {
  const superficie = prepararGrafica(canvasDinamica);
  if (!superficie) return;
  const { ctx, ancho, alto } = superficie;
  const izquierda = 62, derecha = ancho - 18;
  const { fin, paso } = ejeTiempo(derecha - izquierda);
  const aX = escalaGrafica([0, fin], izquierda, derecha);
  const puntosCursor = [];
  for (let segundos = 0; segundos <= fin; segundos += paso) {
    const x = aX(segundos);
    lineaGrafica(ctx, x, 53, x, alto - 31, "#e8edf5");
    textoGrafica(ctx, formatoGrafica.format(segundos), x, alto - 21, "center");
  }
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
      const dx = datoTiempo(tiempo);
      const punto = { x: aX(dx.valor), y: aY(dato.valor), dx, dy: dato };
      dibujarPunto(ctx, punto, anterior, tiempo, color);
      puntosCursor.push(punto);
      anterior = { x: punto.x, y: punto.y, dx: punto.dx, dy: punto.dy, tiempo };
    }
  });

  puntosGraficas.set(canvasDinamica, puntosCursor);
  ordenesGraficas.forEach(({ marcha, tiempo }) => {
    const x = aX(segundosRegistro(tiempo)), color = marcha ? "#087968" : "#a94314";
    ctx.setLineDash([4, 4]);
    lineaGrafica(ctx, x, 32, x, alto - 31, color);
    ctx.setLineDash([]);
    const etiqueta = marcha ? "Marcha" : "Parada";
    textoGrafica(ctx, etiqueta, x, marcha ? 11 : 24, x + 48 > derecha ? "right" : "left", color);
  });
  textoGrafica(ctx, "Tiempo transcurrido (s)", (izquierda + derecha) / 2, alto - 6, "center");
}

function textoDato(dato) {
  return [formatoGrafica.format(dato.valor), dato.unidad].filter(Boolean).join(" ");
}

function dibujarPunto(ctx, punto, anterior, tiempo, color) {
  const { x, y } = punto;
  if (anterior && tiempo - anterior.tiempo <= 2000) {
    ctx.lineWidth = 2;
    lineaGrafica(ctx, anterior.x, anterior.y, x, y, color);
    ctx.lineWidth = 1;
    punto.anterior = anterior;
  }
  ctx.fillStyle = color;
  ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
}

let cursorGrafica;
const tooltipGrafica = document.getElementById("valores-curva");

function mostrarValoresCurva() {
  tooltipGrafica.hidden = true;
  if (!cursorGrafica) return;
  const { canvas, clientX, clientY } = cursorGrafica;
  const rect = canvas.getBoundingClientRect();
  const x = clientX - rect.left, y = clientY - rect.top;
  if (x < 0 || y < 0 || x > rect.width || y > rect.height) return;
  let mejor;
  let distancia = 10;
  for (const punto of puntosGraficas.get(canvas) ?? []) {
    const anterior = punto.anterior ?? punto;
    const dx = punto.x - anterior.x, dy = punto.y - anterior.y;
    const fraccion = Math.max(0, Math.min(1,
      ((x - anterior.x) * dx + (y - anterior.y) * dy) / (dx * dx + dy * dy || 1)));
    const d = Math.hypot(x - anterior.x - fraccion * dx, y - anterior.y - fraccion * dy);
    if (d <= distancia) {
      distancia = d;
      mejor = fraccion < 0.5 ? anterior : punto;
    }
  }
  if (!mejor) return;
  tooltipGrafica.textContent = `X (${mejor.dx.codigo}) ${textoDato(mejor.dx)} · Y (${mejor.dy.codigo}) ${textoDato(mejor.dy)}`;
  tooltipGrafica.hidden = false;
  tooltipGrafica.style.left = `${Math.min(clientX + 12, window.innerWidth - tooltipGrafica.offsetWidth - 8)}px`;
  tooltipGrafica.style.top = `${Math.max(8, clientY - tooltipGrafica.offsetHeight - 8)}px`;
}

function dibujarGraficas() {
  graficasIndividuales.forEach(dibujarGraficaIndividual);
  dibujarDinamica();
  mostrarValoresCurva();
}

const observarGraficas = new ResizeObserver(dibujarGraficas);
for (const canvas of [...graficasIndividuales.map(grafica => grafica.canvas), canvasDinamica]) {
  observarGraficas.observe(canvas);
  canvas.addEventListener("pointermove", ({ clientX, clientY }) => {
    cursorGrafica = { canvas, clientX, clientY };
    mostrarValoresCurva();
  });
  canvas.addEventListener("pointerleave", () => {
    cursorGrafica = undefined;
    mostrarValoresCurva();
  });
}
