# Seguridad

## Qué parámetros se pueden escribir

La lista está en [`app/parametros.py`](../app/parametros.py). **Criterio: nada que pueda dañar el variador o el
motor.** La página solo escribe los que tienen `escribir=True` y dentro de su rango; el servidor rechaza el resto
aunque alguien arme el pedido a mano. El variador además valida su propio rango y rechaza cambios que solo se
permiten con el motor parado.

| Parámetros | Se pueden escribir | Por qué |
|---|---|---|
| P0100, P0101 rampas de aceleración y desaceleración | Sí, de 1 a 60 s | Más cortas dan picos de corriente y, al frenar, sobretensión en el bus (no hay resistencia de frenado). |
| P0121, P0133, P0134 velocidades | Sí, hasta 1500 rpm | Es la velocidad sincrónica del motor de 4 polos a 50 Hz: sin sobrevelocidad (`VEL_MAX`). |
| P0220-P0227 origen de comandos y referencia | Sí | Cambian quién manda (HMI, entradas, potenciómetro), no le exigen nada al equipo. |
| P0263-P0266 funciones de DI1-DI4 | Sí | Ídem. |
| P0000 contraseña | Sí | Habilita cambios desde la HMI; la página igual solo escribe los de esta lista. |
| P0400-P0403 datos del motor, P0202 tipo de control | **No, solo lectura** | La protección por sobrecarga del motor se calcula con ellos; mal cargados, el motor se puede recalentar sin que el variador lo detecte. |
| Corriente máxima (P0135), protecciones (P0156-P0159), carga de fábrica (P0204), tensión de red (P0296), frecuencia de conmutación (P0297) | **No están en la lista** | Pueden dañar el equipo o dejarlo desprotegido. |

**Antes de usarlo con alumnos,** revisar números, decimales y rangos contra el manual de programación del CFW500 del
laboratorio (salieron del manual general y pueden variar con la versión de firmware). Para dejar todo en solo
lectura, poner `escribir=False` en todos.

Cada escritura queda en el log del programa con el parámetro, el valor y la IP de quien la hizo.

## Sin login

La página no pide usuario: el acceso lo da la plataforma de turnos (CONFEDI/UBA). Eso significa que **cualquiera que
tenga la dirección puede escribir parámetros y mover el motor.**

- En la red del laboratorio, la dirección no debería circular fuera de quienes hacen la práctica.
- **Antes de publicarlo con IP pública** hay que decidir cómo se limita el acceso. Opciones que no vuelven a un
  login propio:
  - que la plataforma de turnos entregue un link con una clave que cambie en cada turno;
  - poner Cloudflare Access delante (el alumno entra con su mail), con Cloudflare Tunnel, que además da HTTPS y no
    necesita abrir puertos en el router.

Otras protecciones que sí tiene:

- Chequeo de origen en todo lo que cambia algo (otra página abierta en el navegador del alumno no puede escribir
  parámetros por él).
- Las grabaciones solo se descargan por nombre validado (no se puede pedir otro archivo de la PC).
- Cabeceras de seguridad (CSP sin recursos externos, sin incrustar la página en otros sitios).
- El alumno no tiene ningún acceso a la computadora: no hay escritorio remoto ni carpetas compartidas.

El tablero digital **no mueve nada físico** (llaves y potenciómetro son simulados).
