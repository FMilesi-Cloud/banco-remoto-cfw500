# Instalación en la PC del laboratorio

Paso a paso para dejar el banco funcionando en la PC (MiniPC) que está conectada al variador y a las cámaras.

## 1. Programa

1. Instalar Python 3.11 o más nuevo (python.org, marcando "Add python.exe to PATH").
2. Clonar el repositorio con Git (es privado: la primera vez pide iniciar sesión en GitHub):
   `git clone https://github.com/LaboratorioRemotoBanco/ExperienciaRemotaBanco.git` y después `ACTUALIZAR.cmd` (deja
   la última release). **Si la PC no tiene Git**, alcanza con
   bajar el ZIP del repositorio, descomprimirlo y hacer doble clic en `ACTUALIZAR.cmd`: instala Git y deja la
   carpeta conectada al repositorio (ver "6. Actualizar").
3. Doble clic en `INICIAR.cmd`. La primera vez crea el entorno e instala lo necesario (unos minutos) y crea `.env`.
4. Abrir http://localhost:8200: tiene que verse la página con "Variador conectado (SIMULADOR)".
5. Cerrar la ventana de `INICIAR.cmd` para apagarlo y seguir con la configuración.

Toda la configuración está en `.env` (las opciones están comentadas en `.env.example`). Después de cambiarla, cerrar
y volver a abrir `INICIAR.cmd`.

## 2. Variador CFW500 por Modbus RTU

1. Enchufar el **conversor USB-RS485** y ver su puerto en el Administrador de dispositivos → Puertos (COM y LPT),
   por ejemplo `COM7`. **SuperDrive G2 y WPS tienen que estar cerrados:** el puerto lo usa un solo programa a la vez.
2. En el variador, dejar la comunicación serie en **Modbus RTU** y anotar dirección (**P0308**), velocidad
   (**P0310**), paridad y bits de parada (**P0311**) y protocolo (**P0312**). Los números de cada opción están en el
   manual de comunicación serie del CFW500.
3. En `.env`:

   ```ini
   BANCO_FUENTE=modbus
   BANCO_PUERTO_SERIE=COM7
   BANCO_BAUDIOS=19200
   BANCO_PARIDAD=E
   BANCO_BITS_PARADA=1
   BANCO_DIRECCION=1
   ```

4. Reiniciar. Arriba de la página tiene que decir **"Variador conectado"** y en el panel de parámetros
   "Modbus RTU · ID 1". Si dice "Sin comunicación con el variador", pasar el mouse por encima: muestra el motivo
   (puerto ocupado, el variador no responde, respuesta corrupta por paridad o velocidad distinta...).
5. **Revisar la lista de parámetros** (`app/parametros.py`) contra el manual de programación del CFW500 del
   laboratorio: números, decimales y rangos (ver [`SEGURIDAD.md`](SEGURIDAD.md)). Si el motor del banco no es de
   4 polos y 50 Hz, ajustar `VEL_MAX`. Cargar en `defecto` los **valores de base** del banco: son los que escribe el
   botón "Restablecer valores de base".
6. **Mando desde el tablero digital** (llaves y potenciómetro de la página). El servidor escribe la palabra de
   control **P0682** y la referencia **P0683** unas 4 veces por segundo. Para que el variador les haga caso, en el
   CFW500 (desde la HMI o desde la página):
   - **P0220** = siempre REM (o "Serie/USB"), **P0222**, **P0226** y **P0227** = "Serie/USB" (los números de cada
     opción, en el manual de programación).
   - **Watchdog serie: P0314** = 1 a 2 s y **P0313** = parar por rampa (ver número en el manual). Así, si la PC, el
     programa o el cable se caen, el variador para solo. **Sin esto, un corte deja el motor girando.**
   - Verificar en el manual de comunicación serie los bits de P0682 (bit 0 habilita rampa, 1 habilita general,
     2 sentido horario, 4 REM, 7 reset de fallas) y que P0683 = 8192 es la velocidad nominal (`REF_100` en
     `app/parametros.py`).
   - Probar con el motor desacoplado: llave 1 cerrada + potenciómetro al 20 % tiene que girar; cerrar la pestaña del
     navegador tiene que pararlo en unos 5 s (`BANCO_PARAR_SIN_CLIENTES_S`); desenchufar el USB-RS485 tiene que
     pararlo por el watchdog.
   - Si arriba del tablero aparece **"Sin mando"**, el variador rechaza P0682/P0683 (pasar el mouse: dice por qué).
7. Confirmar en el tablero real qué salida digital enciende cada testigo (la página supone testigo 1 = DO1,
   testigo 2 = DO2, testigo 3 = DO3).

Las variables se leen unas 3 a 4 veces por segundo a 19200 baudios (`BANCO_PERIODO_LECTURA_S=0.25`; cada variable
es un pedido Modbus y son 11, más la palabra de control y la referencia). Si el variador no tiene alguna (por
ejemplo P0011 o P0037 en otro firmware), su tile muestra "—" y su columna del CSV queda vacía.

**¿Hace falta la placa Arduino (`lab-telemetria`)?** Esa placa lee velocidad y corriente de las salidas analógicas
del CFW500, que son los mismos valores que el banco lee por Modbus (P0002, P0003), y además el banco tiene potencia,
cos φ, temperatura y sobrecarga. Para decidir: con el banco real, grabar un CSV en cada app a la vez y comparar
velocidad y corriente. Si coinciden (y la lectura de 3-4 por segundo alcanza), la placa sobra. Solo hace falta si
se quiere algo que el variador no mide: un sensor propio (tacómetro, pinza, temperatura del motor, torquímetro) o
muestras más rápidas.

## 3. Cámaras

Dos webcams USB (por ejemplo Logitech C922): una apuntando al motor y otra al tablero.

1. Enchufar las dos y comprobar en el Administrador de dispositivos → Cámaras que aparecen con estado correcto.
2. En `.env`, el índice de cada una (0 = la primera cámara de la PC; en una notebook la 0 suele ser la integrada):

   ```ini
   BANCO_CAMARA_MOTOR_USB=0
   BANCO_CAMARA_TABLERO_USB=1
   ```

   Para saber cuál es cuál, probar con una sola enchufada. Si se cambian de puerto USB, el índice puede cambiar.
3. En Configuración de Windows → Privacidad → Cámara, permitir el acceso a la cámara a las aplicaciones de escritorio.

Cada cámara se prende solo mientras alguien la mira (~3,5 Mbit/s por espectador a 864x480 y 10 cuadros por segundo;
se cambia con `BANCO_CAMARA_ANCHO/ALTO/FPS`).

## 4. Abrirlo a la red

- **Red del laboratorio:** `BANCO_HOST=0.0.0.0` en `.env` y abrir el puerto 8200 en el firewall de Windows (solo
  para redes privadas). Se entra con `http://<IP de la PC>:8200`.
- **IP pública:** además, en el router del laboratorio redirigir un puerto de la IP pública al 8200 de la PC.
  **Antes, leer [`SEGURIDAD.md`](SEGURIDAD.md):** sin login, cualquiera que tenga la dirección puede escribir
  parámetros y mover el motor.

## 5. Grabaciones

Los CSV quedan en `grabaciones/` (`BANCO_CARPETA_GRABACIONES`) y se descargan desde la página. Cada grabación se
corta sola a las 2 horas (`BANCO_MAX_GRABACION_S`). Formato `excel_ar` (`;` y coma decimal) o `internacional`
(`BANCO_FORMATO_CSV`).

## 6. Actualizar

Doble clic en **`ACTUALIZAR.cmd`**: instala la **última release** del repositorio, instala las dependencias
nuevas y avisa si hay opciones nuevas en `.env.example`. No toca `.env` ni las grabaciones. Si el banco estaba
andando, lo apaga y vuelve a abrir `INICIAR.cmd`. Si hay archivos del programa modificados en la PC, no actualiza
(para no pisarlos).

- **Sin Git en la PC:** lo instala con `winget` (Windows puede pedir permiso de administrador). Si la PC no tiene
  winget, avisa y hay que instalar Git a mano desde https://git-scm.com/download/win.
- **Carpeta copiada o bajada en ZIP** (sin `.git`): la primera vez la conecta al repositorio. GitHub puede abrir el
  navegador para iniciar sesión con una cuenta que vea el repositorio privado. Los archivos del programa que
  difieren de GitHub se copian antes a `respaldo-AAAAMMDD-HHMM\` y se reemplazan; `.env` y las grabaciones no se
  tocan.

### Versiones: `main` y releases

- **`main`**: donde se sube todo lo que se desarrolla (Diego, Codex, quien sea).
- **Releases** (`v1.0.0`, `v1.1.0`...): las versiones probadas. La PC del banco instala **solo la última release**,
  porque ese código mueve el motor.
- En cada subida, GitHub corre los tests solo (pestaña **Actions** del repositorio: ✓ verde o ✗ roja).

Para sacar una versión nueva: en GitHub, **Releases → Draft a new release**, en *Choose a tag* escribir la versión
nueva (`v1.1.0`) con target `main`, revisar que el último ✓ de Actions esté en verde, contar qué cambió y
**Publish release**. Después, en la PC del laboratorio, `ACTUALIZAR.cmd`.

- Volver a una versión anterior: `ACTUALIZAR.cmd v1.0.0`.
- Probar lo último de `main` sin release: `ACTUALIZAR.cmd main` (y después `ACTUALIZAR.cmd` para volver a la release).

## Pendiente

- Dejarlo como servicio que arranque solo con Windows (hoy se arranca con `INICIAR.cmd`).
