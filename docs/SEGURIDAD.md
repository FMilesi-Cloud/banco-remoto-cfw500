# Seguridad

## Qué parámetros se pueden escribir

La lista está en [`app/parametros.py`](../app/parametros.py). **Criterio: solo lo que no puede romper el motor, el
variador ni la instalación, y en rangos que tampoco.** La página solo escribe los que tienen `escribir=True` y dentro de su rango; el servidor rechaza el resto
aunque alguien arme el pedido a mano. El variador además valida su propio rango y rechaza cambios que solo se
permiten con el motor parado.

| Parámetros | Se pueden escribir | Por qué |
|---|---|---|
| P0100, P0101 rampas de aceleración y desaceleración | Sí, de 2 a 30 s | Más cortas dan picos de corriente, golpes en el acople y, al frenar, sobretensión en el bus (no hay resistencia de frenado). |
| P0133 velocidad mínima | Sí, de 0 a 600 rpm | No puede quedar por encima de la máxima. |
| P0134 velocidad máxima | Sí, de 600 a 1500 rpm | 1500 rpm es la sincrónica del motor de 4 polos a 50 Hz: sin sobrevelocidad (`VEL_MAX`). |
| P0000 contraseña | Sí | Solo desbloquea cambios; la página igual escribe nada más que los de esta lista. |
| P0400-P0404 datos del motor (tensión, corriente, velocidad, frecuencia y potencia nominales), P0202 tipo de control | **No** | La protección por sobrecarga del motor se calcula con ellos; mal cargados, el motor se recalienta sin que el variador lo detecte. |
| P0220-P0227 origen de comandos y referencia, P0263-P0266 funciones de DI1-DI4 | **No** | Sacan el mando de la página: el motor podría arrancar desde una llave física o la HMI, y dejarían de andar las paradas automáticas (página cerrada, programa apagado, watchdog). |
| Corriente máxima (P0135), protecciones (P0156-P0159), carga de fábrica (P0204), contraseña (P0200), tensión de red (P0296), frecuencia de conmutación (P0297), comunicación serie (P0308-P0316) | **No** | Pueden dañar el equipo, dejarlo desprotegido o cortar la comunicación. |

Cualquier parámetro se puede **leer** de a uno con "Leer otro parámetro" (leer no cambia nada).

**Antes de usarlo con alumnos,** revisar números, decimales y rangos contra el manual de programación del CFW500 del
laboratorio (salieron del manual general y pueden variar con la versión de firmware). Para dejar todo en solo
lectura, poner `escribir=False` en todos.

Cada escritura queda en el log del programa con el parámetro, el valor y la IP de quien la hizo.

**Restablecer valores de base** (botón del panel de parámetros, pide confirmación): vuelve a escribir el valor
`defecto` de cada parámetro escribible que lo tiene: hoy rampas (P0100/P0101 = 5 s) y velocidades (P0133 = 90,
P0134 = 1500 rpm). No toca P0000. No usa la carga de fábrica P0204.

**Aplicar parámetros** aparece recién cuando se leyeron los valores del variador al menos una vez: así nunca se
escribe sobre valores que no se vieron.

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

## Tablero digital: mando del motor

Las llaves y el potenciómetro de la página **arrancan y paran el motor real** por Modbus. Solo el servidor escribe
P0682 (palabra de control) y P0683 (referencia); `/api/parametros` no los acepta.

| Elemento | Qué hace |
|---|---|
| Llave 1 | Gira / para (habilita rampa y general). Al abrirla frena por rampa (P0101). |
| Llave 2 | Sentido de giro (cerrada = antihorario). La inversión pasa por cero con las rampas. |
| Llave 3 | Sin función. |
| Llave 4 | Reset de falla. |
| Potenciómetro | Referencia 0-100 % de la velocidad nominal; el variador la limita a P0133-P0134 (≤ 1500 rpm). |

Paradas automáticas, de la más cercana a la más lejana:

1. **Nadie con la página abierta** durante `BANCO_PARAR_SIN_CLIENTES_S` (5 s por defecto): llave 1 abierta y
   potenciómetro a 0. Cubre al alumno que cierra la pestaña o pierde internet.
2. **Se apaga el programa:** escribe P0682 = 0 (para) antes de cerrar.
3. **Se cae la PC, el programa o el cable:** el servidor deja de refrescar P0682 y para el **watchdog serie del
   variador** (P0313/P0314). Hay que configurarlo a mano (ver [`INSTALACION.md`](INSTALACION.md)); sin él, este
   caso deja el motor girando.
4. **Parada de emergencia física** del tablero: sigue siendo la que manda. Las paradas de software no la reemplazan.

Cada cambio del tablero queda en el log con la IP. Todos los que tienen la página abierta comparten el mismo tablero.
Invertir el sentido con el motor rápido y rampas cortas puede dar falla por sobretensión en el bus (no hay resistencia
de frenado): el variador se protege solo y se resetea con la llave 4.
