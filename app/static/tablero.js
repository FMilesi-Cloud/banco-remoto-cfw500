// Gemelo digital del tablero: mismas posiciones que el físico (docs/img/foto-tablero.jpg).
// 4 llaves, 3 testigos (luces: solo muestran, no se tocan), potenciómetro (en la perforación junto a los
// testigos) y el CFW500 al centro. Llaves y potenciómetro viven en el servidor (/api/tablero): todos ven lo
// mismo. El servidor los manda al variador por Modbus (P0682/P0683): llave 1 gira/para, llave 2 sentido, llave 4
// reset de falla, potenciómetro = referencia de velocidad.
// Los testigos muestran las salidas digitales del variador (P0013: testigo 1 = DO1...).
// La pantalla del CFW500 muestra las variables de funcionamiento que manda el servidor (app.js las pasa con
// Tablero.datos) y se navega con el dial (solo lectura, cada uno la suya).
"use strict";

window.Tablero = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const LLAVES = [[170, 165], [310, 165], [172, 305], [315, 305]];
  const FUNCION = ["Gira / Para", "Sentido (cerrada = antihorario)", "Sin función", "Reset de falla"];
  const TESTIGOS = [[585, 155], [720, 152], [595, 290]];
  const POT = [730, 285];
  let campos = [], ultimos = [], verParametro = 0, conDatos = false, salidas = null;
  let estado = null, svg = null, contenedor = null, alError = () => {}, arrastrando = false;

  function el(tag, attrs = {}, padre = svg) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (padre) padre.append(e);
    return e;
  }

  function texto(x, y, t, attrs = {}, padre = svg) {
    const e = el("text", { x, y, "text-anchor": "middle", "font-family": "system-ui, sans-serif", ...attrs }, padre);
    e.textContent = t;
    return e;
  }

  function control(tipo, i, etiqueta) {
    const g = el("g", { "data-control": tipo, "data-i": i, tabindex: 0, role: tipo === "potenciometro" ? "slider" : "switch",
                        "aria-label": etiqueta });
    el("title", {}, g).textContent = etiqueta;
    return g;
  }

  function dibujar() {
    svg = el("svg", { viewBox: "0 0 1005 1000", preserveAspectRatio: "xMidYMid meet", role: "group",
                      "aria-label": "Tablero del banco de motores" }, null);
    const defs = el("defs");
    const brillo = el("radialGradient", { id: "luz-on" }, defs);
    el("stop", { offset: "0%", "stop-color": "#ffd2d2" }, brillo);
    el("stop", { offset: "45%", "stop-color": "#ff2a2a" }, brillo);
    el("stop", { offset: "100%", "stop-color": "#b00000" }, brillo);
    const halo = el("filter", { id: "halo", x: "-80%", y: "-80%", width: "260%", height: "260%" }, defs);
    el("feGaussianBlur", { stdDeviation: 14 }, halo);
    const aro = el("linearGradient", { id: "aro", x1: 0, y1: 0, x2: 1, y2: 1 }, defs);
    el("stop", { offset: "0%", "stop-color": "#f4f4f4" }, aro);
    el("stop", { offset: "100%", "stop-color": "#8a8a8a" }, aro);

    // Chapa negra
    el("rect", { x: 0, y: 0, width: 1005, height: 1000, rx: 10, fill: "#151515" });

    LLAVES.forEach(([x, y], i) => {
      const g = control("llaves", i, `Llave ${i + 1}: ${FUNCION[i]}`);
      el("circle", { cx: x, cy: y + 4, r: 34, fill: "#000", opacity: .5 }, g);
      el("circle", { class: "foco", cx: x, cy: y, r: 33, fill: "url(#aro)", stroke: "transparent" }, g);
      el("circle", { cx: x, cy: y, r: 25, fill: "#1d1d1d" }, g);
      const palanca = el("g", { class: "palanca", "data-x": x, "data-y": y }, g);
      el("rect", { x: x - 9, y: y - 34, width: 18, height: 68, rx: 6, fill: "#2b2b2b", stroke: "#444" }, palanca);
      el("circle", { cx: x, cy: y - 26, r: 3, fill: "#ddd" }, palanca);  // marca de posición
      texto(x, y + 56, String(i + 1), { fill: "#9a9a9a", "font-size": 18 }, g);
    });

    TESTIGOS.forEach(([x, y], i) => {
      const g = el("g", { class: "testigo", role: "img", "aria-label": `Testigo ${i + 1}` });
      el("title", {}, g).textContent = `Testigo ${i + 1}`;
      el("circle", { class: "halo", cx: x, cy: y, r: 38, fill: "#ff2020", filter: "url(#halo)", opacity: 0 }, g);
      el("circle", { cx: x, cy: y + 3, r: 30, fill: "#000", opacity: .5 }, g);
      el("circle", { class: "foco", cx: x, cy: y, r: 29, fill: "#5a0505", stroke: "#2a0000", "stroke-width": 3 }, g);
      el("circle", { class: "lente", cx: x, cy: y, r: 23, fill: "#7a0a0a" }, g);
      el("ellipse", { cx: x - 8, cy: y - 9, rx: 8, ry: 5, fill: "#fff", opacity: .35 }, g);
    });

    // CFW500
    const v = el("g", { "aria-label": "Variador WEG CFW500" });
    el("rect", { x: 398, y: 430, width: 244, height: 450, rx: 14, fill: "#a9b8d6", stroke: "#7d8db0", "stroke-width": 3 }, v);
    el("rect", { x: 412, y: 438, width: 216, height: 225, rx: 26, fill: "#c7d1e4" }, v);
    el("rect", { x: 430, y: 450, width: 180, height: 92, rx: 8, fill: "#2e3a2e" }, v);
    el("rect", { x: 436, y: 456, width: 168, height: 80, rx: 4, fill: "#b8c9a4" }, v);
    const lcd = { "font-family": "ui-monospace, Consolas, monospace", fill: "#1d261a" };
    const lcdParam = texto(444, 474, "", { ...lcd, "font-size": 14, "text-anchor": "start" }, v);
    const lcdNombre = texto(596, 474, "", { ...lcd, "font-size": 13, "text-anchor": "end" }, v);
    const lcdValor = texto(560, 515, "----", { ...lcd, "font-size": 34, "text-anchor": "end" }, v);
    const lcdUnidad = texto(566, 515, "", { ...lcd, "font-size": 15, "text-anchor": "start" }, v);
    texto(520, 532, "REM", { fill: "#3b4a33", "font-size": 11 }, v);
    // Dial de navegación: mitad de arriba = parámetro anterior, mitad de abajo = siguiente.
    el("ellipse", { cx: 520, cy: 575, rx: 34, ry: 18, fill: "#9fb0cf", stroke: "#7d8db0" }, v);
    [[-1, 557, "▲", "Parámetro anterior"], [1, 575, "▼", "Parámetro siguiente"]].forEach(([paso, y, flecha, etiqueta]) => {
      const zona = el("g", { "data-hmi": paso, tabindex: 0, role: "button", "aria-label": etiqueta, cursor: "pointer" }, v);
      el("title", {}, zona).textContent = etiqueta;
      el("rect", { class: "foco", x: 486, y, width: 68, height: 18, rx: 8, fill: "transparent", stroke: "transparent" }, zona);
      texto(520, y + 13, flecha, { fill: "#2b3550", "font-size": 11 }, zona);
    });
    // resto del teclado (decorativo: no se tocan parámetros del variador)
    [[452, 560, "BACK"], [588, 560, "ENTER"]].forEach(([x, y, t]) => {
      el("rect", { x: x - 24, y: y - 13, width: 48, height: 26, rx: 8, fill: "#9fb0cf", stroke: "#7d8db0" }, v);
      texto(x, y + 4, t, { fill: "#2b3550", "font-size": 10, "font-weight": 600 }, v);
    });
    [[446, 610, "#2b3550"], [488, 625, "#2b3550"], [520, 640, "#1d1d1d"], [552, 625, "#c62828"], [594, 610, "#1a7f37"]]
      .forEach(([x, y, c]) => el("circle", { cx: x, cy: y, r: 15, fill: c, stroke: "#e8edf6", "stroke-width": 2 }, v));
    el("rect", { x: 405, y: 690, width: 230, height: 40, fill: "#b9c6df" }, v);
    texto(470, 718, "WEG", { fill: "#1f3a7a", "font-size": 22, "font-weight": 800 }, v);
    texto(565, 718, "CFW500", { fill: "#2b3550", "font-size": 22, "font-weight": 700 }, v);
    for (let k = 0; k < 7; k++) el("rect", { x: 440, y: 745 + k * 13, width: 150, height: 5, fill: "#8f9dbb" }, v);

    // Potenciómetro
    const p = control("potenciometro", 0, "Potenciómetro");
    el("circle", { cx: POT[0], cy: POT[1] + 3, r: 31, fill: "#000", opacity: .5 }, p);
    el("circle", { class: "foco", cx: POT[0], cy: POT[1], r: 30, fill: "url(#aro)", stroke: "transparent" }, p);
    el("circle", { cx: POT[0], cy: POT[1], r: 21, fill: "#2a2a2a" }, p);
    const aguja = el("line", { class: "palanca", x1: POT[0], y1: POT[1], x2: POT[0], y2: POT[1] - 20, stroke: "#eee",
                               "stroke-width": 5, "stroke-linecap": "round" }, p);
    const potTexto = texto(POT[0], POT[1] + 52, "0 %", { fill: "#bdbdbd", "font-size": 18 }, p);

    contenedor.append(svg);
    return { lcdParam, lcdNombre, lcdValor, lcdUnidad, aguja, potTexto };
  }

  function pintarHmi() {
    const c = campos[verParametro];
    if (!partes || !c) return;
    const valor = ultimos[verParametro];
    partes.lcdParam.textContent = c.p;
    partes.lcdNombre.textContent = c.nombre.replace("_", " ");
    partes.lcdValor.textContent = !conDatos || valor == null ? "----" : Number(valor).toFixed(c.dec);
    partes.lcdUnidad.textContent = c.unidad;
  }

  function moverHmi(paso) {
    if (!campos.length) return;
    verParametro = (verParametro + paso + campos.length) % campos.length;
    pintarHmi();
  }

  // Lo llama app.js con lo que llega por el WebSocket.
  function datos({ campos: nuevos, valores, vivo, salidas: nuevas }) {
    if (nuevos) {
      campos = nuevos;
      ultimos = [];
      verParametro = Math.max(0, campos.findIndex((c) => c.p === "P0002"));  // arranca mostrando la velocidad
    }
    if (valores) ultimos = valores;
    if (vivo !== undefined) conDatos = vivo;
    if (nuevas !== undefined) salidas = nuevas;
    pintarHmi();
    pintarTestigos();
  }

  // Testigo i encendido = salida digital DOi del variador activa (bit i-1 de P0013). Sin datos, apagados.
  function pintarTestigos() {
    if (!svg) return;
    svg.querySelectorAll(".testigo").forEach((g, i) => {
      const on = conDatos && salidas != null && Boolean(salidas & (1 << i));
      g.querySelector(".lente").setAttribute("fill", on ? "url(#luz-on)" : "#7a0a0a");
      g.querySelector(".halo").setAttribute("opacity", on ? .55 : 0);
      g.querySelector("title").textContent = `Testigo ${i + 1} (DO${i + 1}): ${on ? "encendido" : "apagado"}`;
    });
  }

  let partes = null;

  function pintar() {
    if (!estado) return;
    svg.querySelectorAll('[data-control="llaves"]').forEach((g, i) => {
      const on = estado.llaves[i];
      const pal = g.querySelector(".palanca");
      pal.setAttribute("transform", `rotate(${on ? 45 : -45} ${pal.dataset.x} ${pal.dataset.y})`);
      g.setAttribute("aria-checked", on);
      g.querySelector("title").textContent = `Llave ${i + 1} · ${FUNCION[i]}: ${on ? "cerrada" : "abierta"}`;
    });
    const pot = estado.potenciometro;
    partes.aguja.setAttribute("transform", `rotate(${-135 + pot * 2.7} ${POT[0]} ${POT[1]})`);
    partes.potTexto.textContent = `${pot} %`;
    const gp = svg.querySelector('[data-control="potenciometro"]');
    gp.setAttribute("aria-valuemin", 0); gp.setAttribute("aria-valuemax", 100); gp.setAttribute("aria-valuenow", pot);
  }

  async function enviar(cambio) {
    try {
      const r = await fetch("api/tablero", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cambio) });
      const datos = await r.json();
      if (!r.ok) throw new Error(datos.detail || "No se pudo cambiar el tablero");
      if (arrastrando) return;  // durante el arrastre manda lo local: una respuesta vieja haría saltar la perilla
      estado = datos;
    } catch (e) {
      alError(e.message);
      await actualizar();  // vuelve al estado real
    }
    pintar();
  }

  function cambiar(tipo, i, valor) {
    if (!estado) return;
    if (tipo === "potenciometro") estado.potenciometro = valor; else estado[tipo][i] = valor;
    pintar();  // respuesta inmediata; el servidor confirma
    enviar({ elemento: tipo, indice: i, valor });
  }

  function conectarControles() {
    svg.addEventListener("click", (e) => {
      const hmi = e.target.closest("[data-hmi]");
      if (hmi) { moverHmi(Number(hmi.dataset.hmi)); return; }  // solo mirar: cualquiera puede
      const g = e.target.closest("[data-control]");
      if (!g || g.dataset.control === "potenciometro") return;
      const i = Number(g.dataset.i);
      cambiar(g.dataset.control, i, !estado[g.dataset.control][i]);
    });
    svg.addEventListener("keydown", (e) => {
      const hmi = e.target.closest("[data-hmi]");
      if (hmi && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); moverHmi(Number(hmi.dataset.hmi)); return; }
      const g = e.target.closest("[data-control]");
      if (!g) return;
      if (g.dataset.control === "potenciometro") {
        const paso = { ArrowUp: 5, ArrowRight: 5, ArrowDown: -5, ArrowLeft: -5 }[e.key];
        if (paso) { e.preventDefault(); cambiar("potenciometro", 0, Math.max(0, Math.min(100, estado.potenciometro + paso))); }
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        g.dispatchEvent(new MouseEvent("click", { bubbles: true }));
      }
    });
    // Potenciómetro: arrastrar hacia arriba/abajo (o rueda del mouse). Mientras se arrastra manda el valor
    // en vivo (máx. 10 por segundo) para que el motor responda sin esperar a soltar el clic.
    const pot = svg.querySelector('[data-control="potenciometro"]');
    let y0 = 0, v0 = 0, ultimoEnvio = 0, pendiente = null, enviado = null;
    const enVivo = () => {
      const espera = 100 - (performance.now() - ultimoEnvio);
      if (espera > 0) { pendiente ??= setTimeout(() => { pendiente = null; enVivo(); }, espera); return; }
      if (estado.potenciometro === enviado) return;
      ultimoEnvio = performance.now();
      enviado = estado.potenciometro;
      enviar({ elemento: "potenciometro", indice: 0, valor: enviado });
    };
    pot.addEventListener("pointerdown", (e) => {
      if (!estado) return;
      arrastrando = true; y0 = e.clientY; v0 = estado.potenciometro; enviado = v0; pot.setPointerCapture(e.pointerId);
    });
    pot.addEventListener("pointermove", (e) => {
      if (!arrastrando) return;
      estado.potenciometro = Math.max(0, Math.min(100, Math.round(v0 + (y0 - e.clientY) / 2)));
      pintar();
      enVivo();
    });
    const soltar = () => {
      if (!arrastrando) return;
      arrastrando = false;
      clearTimeout(pendiente);
      pendiente = null;
      cambiar("potenciometro", 0, estado.potenciometro);  // valor final, confirmado por el servidor
    };
    pot.addEventListener("pointerup", soltar);
    pot.addEventListener("pointercancel", soltar);
    pot.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (estado) cambiar("potenciometro", 0, Math.max(0, Math.min(100, estado.potenciometro + (e.deltaY < 0 ? 2 : -2))));
    }, { passive: false });
  }

  async function actualizar() {
    if (arrastrando || !svg) return;
    try {
      const r = await fetch("api/tablero");
      if (r.ok) { estado = await r.json(); pintar(); }
    } catch { /* sin conexión: se reintenta en el próximo ciclo */ }
  }

  function iniciar(div, onError) {
    contenedor = div;
    alError = onError;
    partes = dibujar();
    conectarControles();
    actualizar();
    setInterval(actualizar, 2000);
    pintarHmi();
    pintarTestigos();
  }

  return { iniciar, actualizar, datos };
})();
