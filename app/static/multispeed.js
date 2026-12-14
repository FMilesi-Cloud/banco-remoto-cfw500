"use strict";
(() => {
  const panel = document.getElementById("multispeed");
  const grid = document.getElementById("ms-velocidades");
  const apply = document.getElementById("ms-aplicar");
  const read = document.getElementById("ms-leer");
  const feedback = document.getElementById("ms-resultado");
  const chosen = document.getElementById("ms-seleccion");
  let selected = 0, busy = false, enabled = false, state = null;
  const defaults = [5, 10, 15, 20, 25, 30, 40, 50];
  const inputs = [], buttons = [];

  function render() {
    buttons.forEach((b, i) => {
      b.setAttribute("aria-pressed", String(i === selected));
      b.disabled = busy;
    });
    inputs.forEach(i => { i.disabled = busy; });
    const value = inputs[selected].valueAsNumber;
    chosen.textContent = "V" + (selected + 1) + " · " + (Number.isFinite(value) ? value.toFixed(1) + " Hz" : "—");
    apply.disabled = busy || !enabled || !state || state.girando || state.motor_habilitado || state.falla || !inputs[selected].checkValidity();
    read.disabled = busy;
  }

  function message(text, error = false) {
    feedback.textContent = text;
    feedback.className = "resultado " + (error ? "error" : "ok");
    feedback.hidden = false;
  }

  for (const [i, hz] of defaults.entries()) {
    const item = document.createElement("div");
    item.className = "campo ms-tarjeta";
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = "Velocidad " + (i + 1);
    b.addEventListener("click", () => { selected = i; render(); });
    const input = document.createElement("input");
    input.type = "number"; input.min = "5"; input.max = "50"; input.step = "0.1";
    input.required = true; input.value = String(hz);
    input.setAttribute("aria-label", "Frecuencia V" + (i + 1) + " en Hz");
    input.addEventListener("input", render);
    const label = document.createElement("span");
    label.className = "sutil"; label.textContent = "Frecuencia [Hz]";
    item.append(b, label, input); grid.append(item);
    buttons.push(b); inputs.push(input);
  }

  async function api(path, data) {
    const response = await fetch("api/multispeed/" + path, data === undefined ? {cache:"no-store"} : {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Solicitud rechazada.");
    return result;
  }

  function show(s) {
    state = s; enabled = s.habilitado;
    document.getElementById("ms-fuente").textContent = s.fuente === "simulador" ? "SIMULADOR" : "VARIADOR REAL";
    document.getElementById("ms-ref").textContent = s.referencia_hz.toFixed(2) + " Hz";
    document.getElementById("ms-salida").textContent = s.salida_hz.toFixed(1) + " Hz";
    document.getElementById("ms-crudo").textContent = String(s.crudo);
    document.getElementById("ms-estado").textContent = s.falla ? "Falla" : s.girando ? "Girando" : s.motor_habilitado ? "Habilitado" : "Detenido / no habilitado";
  }

  async function run(action) {
    if (busy) return;
    busy = true; render();
    try { await action(); }
    catch (e) {
      state = null; enabled = false;
      for (const id of ["ms-ref","ms-salida","ms-crudo","ms-estado"]) document.getElementById(id).textContent = "Sin verificar";
      message(e.message + " Volvé a leer el estado antes de otro intento.", true);
    }
    finally { busy = false; render(); }
  }

  function refresh() {
    return run(async () => {
      const s = await api("estado"); show(s);
      message(s.habilitado ? "Lectura completada. Elegí una referencia y aplicala explícitamente." : "Lectura completada. Escrituras reales deshabilitadas.");
    });
  }
  read.addEventListener("click", refresh);
  apply.addEventListener("click", () => {
    if (!inputs[selected].checkValidity() || !enabled || !state) return;
    const hz = inputs[selected].valueAsNumber;
    run(async () => {
      const s = await api("referencia", {hz}); show(s);
      message("P0683 confirmado por lectura: " + s.crudo + " (" + s.referencia_hz.toFixed(2) + " Hz). No se envió marcha.");
    });
  });
  document.addEventListener("pestana-banco", () => {
    if (!panel.hidden) refresh();
  });
  render();
})();
