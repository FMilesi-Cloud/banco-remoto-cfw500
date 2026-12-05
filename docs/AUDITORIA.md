# Auditoría del banco remoto · 04/12/2026

Estado al commit `115ee63` (release v1.1.0) más el PR #6 (parámetros). Nada de esto se probó todavía con el CFW500
real andando bien: en el laboratorio el banco alterna entre "conectado" y "sin comunicación" en COM7.

## 1. Qué se hizo hasta ahora

| Fecha / versión | Qué | Estado |
|---|---|---|
| hasta v1.0.0 | Página sin login: variables en vivo, gráficos, CSV, parámetros (leer, aplicar, restablecer), tablero digital que manda el motor por Modbus (P0682/P0683), dos cámaras, `ACTUALIZAR.cmd` / `INICIAR.cmd` | Probado con el simulador |
| v1.0.1 | Reintentos Modbus (3 por pedido), como pymodbus | Instalado en el laboratorio: siguió fallando |
| v1.0.2 | Vuelta al repositorio FMilesi-Cloud (se había movido a una organización y se volvió) | — |
| v1.0.3 | PR #1 (Diego): apaga la telemetría de FastAPI | No era la causa: el error es de comunicación serie |
| v1.0.4 | PR #2: "Leer del variador" muestra lo que leyó aunque algún registro falle | — |
| v1.1.0 | PR #3: silencio mínimo entre tramas; pausa ajustable `BANCO_PAUSA_S` (20 ms) y `probar_enlace.py`; PR #4: abrir la página no lee solo; PR #5: proceso rama → PR → release con `CHANGELOG.md` | Sin probar en el laboratorio |
| PR #6 | Menos parámetros; solo se escriben rampas y velocidades mín./máx., con rangos seguros | Sin publicar |

**Problemas de proceso que ya costaron trabajo (y cómo evitarlos):**

- **Tres copias del código:** `experiencia remota laboratorio\banco\`, el clon `banco-remoto-cfw500` y GitHub. Se
  copiaban a mano y una vez se perdió un commit (los reintentos, restaurados en `5d5b78e`). Hoy `banco\` está
  atrasada respecto de `main` (le faltan `probar_enlace.py`, `AGENTS.md`, `CHANGELOG.md` y cambios en 6 archivos).
  → Trabajar solo en el clon (o en ramas de GitHub) y borrar `banco\` del otro repo, o dejar ahí solo un link.
- **Varias sesiones de Claude en la misma carpeta** se pisaron cambios sin commitear. → Cada sesión en su rama o
  worktree, como pide `AGENTS.md`.
- **Seis releases en una tarde sin probarlas con el variador.** La PC del laboratorio instala la última sola. →
  Antes de cada release que toque `variador.py` o `parametros.py`, hacer la prueba corta del punto 5 con el equipo
  (o probar con `ACTUALIZAR.cmd main` y sacar la release recién cuando ande).
- **El repositorio cambió dos veces** (organización y vuelta). `ACTUALIZAR.cmd` lo corrige solo, pero no conviene
  repetirlo.

## 2. Cómo funciona la lectura y en qué difiere de los scripts

Diagrama: `docs/diagrams/lectura-modbus-del-banco.html` del repo `experiencia remota laboratorio`.

**Los scripts** (`prueba1.py`, `prueba 2.py`, con pymodbus): abren COM7, mandan **un** pedido (leer P0023 o escribir
P0100 = 45), esperan la respuesta y cierran el puerto. El bus RS485 está libre todo el resto del tiempo.

**El banco** abre COM7 una vez y lo deja abierto. Dos cosas lo usan a la vez, de a un pedido (un candado):

1. **El hilo de sondeo**, sin parar, cada `BANCO_PERIODO_LECTURA_S` (0,25 s): escribe P0683 (referencia del
   potenciómetro) y P0682 (palabra de control de las llaves), lee las 6 variables en vivo (11 antes del PR #6), y
   lee P0006 (estado) y P0013 (testigos). Son **10 pedidos por vuelta** (15 antes). Si cualquiera falla tres veces,
   la vuelta entera se descarta, la página pasa a "sin comunicación" y espera 1, 2, 4... hasta 10 s antes de volver a
   probar.
2. **Los botones de la página:** "Leer del variador" (12 pedidos con el PR #6, 38 antes), "Aplicar" (escribe y vuelve
   a leer cada parámetro), "Leer otro" (1 pedido).

Cada pedido: espera la pausa (`BANCO_PAUSA_S`), vacía lo que haya llegado, manda la trama, lee 5 bytes (si es una
excepción, ya está completa) y después el resto, con `BANCO_TIMEOUT_S` de espera máxima. Sin respuesta o con CRC
malo, reintenta hasta 3 veces y lo anota en la ventana ("Reintento N ... (registro X)").

| | Scripts (pymodbus) | Banco |
|---|---|---|
| Tramas | Funciones 03 y 06 | **Idénticas byte por byte** (lo comprueba un test) |
| Puerto | Abre, 1 pedido, cierra | Abierto todo el tiempo |
| Carga del bus | 1 pedido suelto | ~10 pedidos cada 0,25 s, sin parar, más los de la página: el bus casi nunca está en silencio |
| Escribe P0682/P0683 | No | Sí, en cada vuelta |
| Espera de respuesta | La de pymodbus (segundos) | `BANCO_TIMEOUT_S` (0,3 s; en el laboratorio está en 1) |
| Reintentos | 3 (pymodbus) | 3 (desde v1.0.1) |
| Pausa entre pedidos | Natural (uno solo) | Silencio RTU (~2 ms) o `BANCO_PAUSA_S` (20 ms) desde v1.1.0 |
| Qué ve el usuario si se pierde 1 respuesta | Nada (reintenta) | Nada; si se pierden 3 seguidas del mismo pedido, "sin comunicación" |

**Conclusión:** el código manda lo mismo que los scripts. Lo que cambia es la cantidad y la frecuencia de los
pedidos, y que hay dos "clientes" (sondeo y página) turnándose. Un enlace que con un pedido suelto anda casi
siempre, con cientos por minuto muestra todas sus fallas.

## 3. Posibles causas del "no responde" de a ratos

Lo que se vio en el laboratorio (v1.0.3, COM7, `.env` correcto): reintentos en registros de todo tipo (5, 7, 13, 220,
221, 222, 683), **siempre "no responde", nunca "respuesta corrupta"**, y la página alterna entre conectado y sin
comunicación. Ordenadas de más a menos probable:

1. **Pedidos demasiado pegados.** El CFW500 descarta un pedido que empieza antes de que el bus quede en silencio el
   tiempo que él necesita (o que el conversor USB-RS485 termine de pasar a recepción). Encaja con "nunca corrupta".
   *Prueba:* `probar_enlace.py` (falla con 0 ms y no con 20-100 ms). *Arreglo:* `BANCO_PAUSA_S` (ya en v1.1.0).
2. **Otro maestro en el mismo canal serie.** SuperDrive G2 o WPS conectados al variador (por el mismo conversor en
   otro momento, o por el USB del propio CFW500, que según la versión puede compartir el canal serie con el RS485:
   verificar en el manual de comunicación). Dos maestros pisan sus pedidos: se pierden sin dar respuestas corruptas.
   *Prueba:* cerrar SuperDrive G2, WPS y cualquier script, y desenchufar el cable USB del variador si lo hay.
3. **Enlace RS485 flojo:** sin resistencia de terminación de 120 Ω en los extremos, sin polarización, A/B dudosos,
   sin masa común, o el cable de comunicación junto a los cables del motor (el PWM mete ruido). Suele empeorar con el
   motor girando. *Prueba:* `probar_enlace.py` con el motor parado y girando; si falla parecido con cualquier pausa,
   es esto.
4. **Esperas que agrandan el problema:** con `BANCO_TIMEOUT_S=1` cada pedido perdido frena la vuelta 1 s; con dos
   perdidas la página ya dice "sin datos" (`BANCO_SIN_DATOS_TRAS_S` = 2 s). No causa la pérdida, pero la hace
   visible. *Arreglo:* volver a 0,3.
5. **El conversor USB-RS485:** controla solo la dirección (no hay RTS) y algunos tardan en soltar el bus; otros
   devuelven el eco de lo que se manda (eso daría "respuesta corrupta", que no se vio). Probar otro conversor si los
   puntos 1-3 no lo explican.
6. **Ahorro de energía del USB de Windows** (suspensión selectiva) o un hub sin alimentación: el puerto desaparece y
   aparece "no se pudo abrir COM7", no "no responde". No coincide con lo visto, pero vale descartarlo si aparece.
7. **Configuración serie del variador:** P0308 (dirección), P0310 (velocidad), P0311 (paridad), P0312 (protocolo).
   Si estuvieran mal, no andaría nunca, tampoco con los scripts. Descartada.
8. **Diagnóstico desde el propio variador:** el CFW500 tiene un parámetro de estado de la interfaz serie (P0316, verificar en el manual) y,
   según el firmware, contadores de errores. Mirarlos en la HMI mientras corre el banco: si cuentan errores de
   recepción, el ruido es la causa.

**Orden para encararlo en el laboratorio:** cerrar todo lo que pueda usar el variador (2) → `probar_enlace.py` con el
motor parado (1 o 3) → ajustar `BANCO_PAUSA_S` y `BANCO_TIMEOUT_S=0.3` → si sigue, revisar terminación y cableado (3).

## 4. Errores que todavía no aparecen porque no se probó con el variador

**Seguridad (revisar antes de dejar a un alumno):**

1. **Cerrar la ventana de `INICIAR.cmd` no para el motor.** El programa escribe P0682 = 0 solo si se apaga "bien"
   (Ctrl+C). Cerrar la ventana, `ACTUALIZAR.cmd` (que mata el proceso) o un corte de luz lo matan de golpe: el motor
   sigue con la última orden. Lo único que lo para es el **watchdog serie** del variador (P0313/P0314), que hay que
   configurar a mano y hoy nadie verificó. → Configurarlo y probarlo (desenchufar el USB-RS485 con el motor
   girando).
2. **Parada de emergencia física:** tiene que existir y cortar aunque el software diga otra cosa.
3. **Bits de P0682 y escala de P0683** salieron del manual general (bit 0 rampa, 1 general, 2 horario, 4 REM, 7 reset;
   8192 = velocidad nominal). Si el firmware los tiene distintos, una llave puede hacer otra cosa. → Probar con el
   motor desacoplado, potenciómetro al 20 %.
4. **P0220-P0227 tienen que estar en "Serie/USB"** para que el tablero mande. Si alguien los cambia desde la HMI, el
   motor responde a otra fuente y las paradas de la página dejan de servir. (Desde la página ya no se pueden cambiar
   con el PR #6.)
5. **Sin login:** cualquiera con la dirección mueve el motor. Conocido; pendiente antes de la IP pública.

**Funcionamiento:**

6. **Decimales y unidades** de P0003 (corriente), P0005 (frecuencia), P0009 (torque) y P0007 sacados del manual
   general. Si el firmware usa otros, la página muestra valores 10 veces más grandes o más chicos (P0100 sí está
   confirmado: 4,5 s viaja como 45, igual que en el script). → Comparar con la HMI.
7. **Velocidades mínima y máxima:** si el variador ya tiene P0133 por encima de 600 o P0134 por debajo de 600 rpm, la
   página muestra el valor pero no deja aplicarlo hasta llevarlo al rango. "Restablecer valores de base" los deja en
   90 y 1500.
8. **P0000:** si el variador tiene contraseña activa (P0200), sin escribir P0000 primero el variador rechaza los
   cambios (excepción 3, "falta la contraseña"). El mensaje ya lo dice.
9. **Cambios con el motor girando:** algunos parámetros el CFW500 solo los acepta parado (excepción 3). Rampas y
   velocidades deberían aceptarse girando; verificar.
10. **Falla por sobretensión al frenar** (no hay resistencia de frenado): con rampas de 2 s y el motor a 1500 rpm
    puede saltar F0022. No rompe nada; se resetea con la llave 4. Si pasa seguido, subir el mínimo de P0101.
11. **Testigos:** la página supone testigo 1 = DO1, 2 = DO2, 3 = DO3. Verificar con el tablero real.
12. **Tiempo de cada vuelta:** con 10 pedidos y 20 ms de pausa, la vuelta tarda ~0,3-0,4 s: los gráficos se
    actualizan unas 2-3 veces por segundo, no 4. Con más pausa, menos.
13. **EEPROM:** cada "Aplicar" graba en la memoria del variador. Con uso normal no importa; no conviene automatizar
    escrituras repetidas de parámetros (P0682/P0683 no se graban).
14. **El simulador acepta todo:** los tests pasan contra un variador ideal. Lo único que prueba el hardware de verdad
    es el laboratorio.

## 5. Prueba corta con el equipo (antes de cada release que toque el variador)

1. `ACTUALIZAR.cmd main`, cerrar SuperDrive G2, WPS y los scripts.
2. `.venv\Scripts\python probar_enlace.py` con el motor parado: 0 fallas con la pausa elegida.
3. `INICIAR.cmd`: "Variador conectado" estable 2 minutos, sin líneas "Reintento" seguidas.
4. "Leer del variador": todos los valores, sin errores en las filas; comparar 2 o 3 con la HMI.
5. Motor desacoplado: llave 1 + potenciómetro 20 % gira; cerrar la pestaña lo para en ~5 s; desenchufar el
   USB-RS485 lo para por el watchdog.
6. Aplicar P0100 = 3 s y ver que la HMI muestra 3,0.
