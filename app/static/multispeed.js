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
  const inputs = [], buttons = [], rows = [];
  const switches = document.getElementById("ms-interruptores");
  const binary = document.getElementById("ms-binario");

  function render() {
    buttons.forEach((b, i) => {
      b.setAttribute("aria-pressed", String(Boolean(selected & (1 << (2 - i)))));
      b.querySelector(".ms-pos").textContent = selected & (1 << (2 - i)) ? "1 · I" : "0 · O";
      b.disabled = busy;
    });
    inputs.forEach(i => { i.disabled = busy; });
    rows.forEach((row, i) => { row.classList.toggle("ms-activa", i === selected); if (i === selected) row.setAttribute("aria-current", "true"); else row.removeAttribute("aria-current"); });
    binary.textContent = selected.toString(2).padStart(3, "0");
    const value = inputs[selected].valueAsNumber;
    chosen.textContent = "P" + String(124 + selected).padStart(4, "0") + " · " + (Number.isFinite(value) ? value.toFixed(1) + " Hz" : "—");
    apply.disabled = busy || !enabled || !state || state.girando || state.motor_habilitado || state.falla || !inputs[selected].checkValidity();
    read.disabled = busy;
  }

  function message(text, error = false) {
    feedback.textContent = text;
    feedback.className = "resultado " + (error ? "error" : "ok");
    feedback.hidden = false;
  }

  for (const [i, name] of ["DI2", "DI3", "DI4"].entries()) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "ms-switch";
    b.setAttribute("aria-label", name + " virtual, bit " + (2-i));
    b.innerHTML = '<strong>' + name + '</strong><span class="ms-bit">BIT ' + (2-i) + ' · peso ' + (1 << (2-i)) + '</span><span class="ms-led" aria-hidden="true"></span>' +
      '<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="53" r="37" fill="#c3c7ca" stroke="#868d93" stroke-width="2"/><circle cx="50" cy="53" r="28" fill="#454c54" stroke="#22282e" stroke-width="3"/><circle cx="50" cy="53" r="19" fill="#242a30" stroke="#111" stroke-width="2"/><text x="13" y="20" font-size="12" fill="#242a31">O</text><text x="83" y="20" font-size="12" fill="#242a31">I</text><g class="ms-lever"><rect x="43" y="17" width="14" height="42" rx="6" fill="#a8afb5" stroke="#424a52" stroke-width="2"/><rect x="40" y="10" width="20" height="22" rx="5" fill="#30373e" stroke="#111820" stroke-width="2"/><path d="M46 15 V26" stroke="#77818a" stroke-width="2" stroke-linecap="round"/></g></svg>' +
      '<strong class="ms-pos">0 · O</strong>';
    b.addEventListener("click", () => { selected ^= 1 << (2-i); render(); });
    switches.append(b); buttons.push(b);
  }

  for (const [i, hz] of defaults.entries()) {
    const row = document.createElement("tr");
    const bits = document.createElement("td");
    bits.className = "ms-binary"; bits.textContent = i.toString(2).padStart(3, "0").split("").join(" ");
    const param = document.createElement("th");
    param.scope = "row"; param.className = "ms-param"; param.textContent = "P" + String(124+i).padStart(4, "0");
    const cell = document.createElement("td");
    const input = document.createElement("input");
    input.type = "number"; input.min = "5"; input.max = "50"; input.step = "0.1";
    input.required = true; input.value = String(hz);
    input.setAttribute("aria-label", "Referencia virtual " + param.textContent + " en Hz");
    input.addEventListener("input", render);
    cell.append(input); row.append(bits, param, cell); grid.append(row);
    rows.push(row); inputs.push(input);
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
