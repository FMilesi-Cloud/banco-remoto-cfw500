# Parámetros habilitados

| Parámetro | Rango del manual WEG V2.2X | Permitido por la app |
| --- | --- | --- |
| P0100 · Rampa de aceleración | 0,1 a 999,0 s | 2,0 a 30,0 s, hasta un decimal |
| P0101 · Rampa de desaceleración | 0,1 a 999,0 s | 2,0 a 30,0 s, hasta un decimal |
| P0133 · Referencia mínima de velocidad | 0,0 a 500,0 Hz | Escritura suspendida |
| P0134 · Referencia máxima de velocidad | 0,0 a 500,0 Hz | Escritura suspendida |

Fuente disponible: [manual de programación WEG 10002296099 / 07, V2.2X, sección 13](https://static.weg.net/medias/downloadcenter/h69/h0f/WEG-CFW500-programming-manual-10002296099-en.pdf#page=147) para las rampas y [sección 7.2.1](https://static.weg.net/medias/downloadcenter/h69/h0f/WEG-CFW500-programming-manual-10002296099-en.pdf#page=73) para los límites de referencia.

Queda pendiente consultar la documentación del firmware **3.82**. Los límites de referencia se mantienen sin escritura hasta validar su unidad y escala Modbus, porque la versión anterior de la app los mostraba en rpm y el manual disponible los documenta en Hz. Las rampas conservan el rango operativo del banco. Si un valor excede ese rango o su precisión, el formulario impide aplicarlo y el servidor también lo rechaza antes de comunicarse con el equipo.

El manejo del motor y sus protecciones quedan a cargo del equipo y de la instalación del laboratorio.

El servidor escucha en `127.0.0.1` de forma predeterminada. Si el formulario se habilita en la red, limitá el acceso a operadores autorizados mediante la red del laboratorio o el proxy que lo publique.
