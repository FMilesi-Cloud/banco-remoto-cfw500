# Cambios

Lo que cambia en cada versión que instala `ACTUALIZAR.cmd`. Cómo se agrega: [`AGENTS.md`](AGENTS.md).

## [Sin publicar]

## [v1.1.0] - 2026-12-04

- Modbus: pausa ajustable entre pedidos (`BANCO_PAUSA_S`, 20 ms por defecto), porque el CFW500 deja de contestar
  pedidos que llegan pegados. `probar_enlace.py` ayuda a elegir el valor para el `.env`.
- Modbus: se respeta el intervalo mínimo entre tramas RTU (~2 ms a 19200 baud), también en los reintentos y en la
  lectura de parámetros (PR #3).
- Abrir la página ya no bloquea el botón «Leer del variador»: la lectura empieza al tocarlo, se corta después de tres
  errores seguidos y deja lo que leyó. El indicador rojo se refiere a la telemetría en vivo (PR #4).
- `ACTUALIZAR.cmd` instala la última **release publicada** (antes, el último tag) y ya no dice que el repositorio es
  privado.

Sin probar todavía con el CFW500 físico en COM7.

## [v1.0.4] - 2026-12-04

- «Leer del variador» muestra los valores recibidos aunque algún registro no responda, con el error en su fila (PR #2).

## [v1.0.3] - 2026-12-04

- Se apaga la telemetría integrada de FastAPI, que chocaba con OpenTelemetry y podía trabar la lectura de
  parámetros (PR #1).

## [v1.0.2] - 2026-12-04

- `ACTUALIZAR.cmd` vuelve al repositorio FMilesi-Cloud/banco-remoto-cfw500 (las PCs que apuntaban a
  LaboratorioRemotoBanco pasan solas).

## [v1.0.1] - 2026-12-04

- Modbus: cada pedido sin respuesta o con respuesta corrupta se reintenta hasta 3 veces y queda anotado en la ventana
  de `INICIAR.cmd`. Sugerido en el `.env`: `BANCO_TIMEOUT_S=1`.

## [v1.0.0] - 2026-12-04

- Primera versión publicada.
