# Catálogo y condiciones de escritura

La app usa la referencia rápida del manual WEG CFW500 V3.8X, documento **10006739425 / 08**, de octubre de 2022.
El firmware 3.82 pertenece a esta serie. Se extrajeron 482 números de parámetro y una segunda descripción para los
50 registros P1010–P1059 cuando corresponden a RApp. La página abre cada rango y muestra la referencia al capítulo
del manual y la página del PDF.

Los rangos y opciones del catálogo se validan antes de emitir una escritura. Los códigos reservados se excluyen.
Los parámetros marcados `cfg` se pueden escribir solo con el motor parado. Para los que requieren un modo de control,
la app compara ese requisito con P0202. Para los registros que comparte SoftPLC con RApp, comprueba el perfil activo
en P1003. La disponibilidad puede depender del módulo o de otros ajustes que valida el propio variador.

| Parámetro | Rango del manual | Rango operativo del banco |
| --- | --- | --- |
| P0100 · Rampa de aceleración | 0,1 a 999,0 s | 2,0 a 30,0 s |
| P0101 · Rampa de desaceleración | 0,1 a 999,0 s | 2,0 a 30,0 s |
| P0133 · Límite inferior de referencia | 0,0 a 500,0 Hz | 0,0 a 20,0 Hz |
| P0134 · Límite superior de referencia | 0,0 a 500,0 Hz | 20,0 a 50,0 Hz |

Los cuatro usan una cifra decimal. La app comprueba que P0133 quede por debajo de P0134 leyendo el otro límite antes
de cambiar uno de ellos. Los límites del banco equivalen a los del motor de cuatro polos y 50 Hz.

La edición está disponible para 411 entradas con valores verificables. Las demás permanecen consultables: las marcadas
como solo lectura, las del módulo de seguridad en modo programación, las máscaras P0343 y P0397, las operaciones como
carga de configuración o autoajuste y los ajustes serie que cortarían el enlace de verificación. La lista explica
el motivo en cada caso. Algunos registros requieren su módulo instalado para poder responder a una lectura.

El servidor escucha en `127.0.0.1` de forma predeterminada. Si el formulario se habilita en la red, limitá el acceso a
operadores autorizados mediante la red del laboratorio o el proxy que lo publique.
