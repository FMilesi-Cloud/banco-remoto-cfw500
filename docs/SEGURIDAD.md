# Parámetros habilitados

| Parámetro | Valores admitidos |
| --- | --- |
| P0100 · Rampa de aceleración | 2 a 30 s, hasta un decimal |
| P0101 · Rampa de desaceleración | 2 a 30 s, hasta un decimal |
| P0133 · Velocidad mínima | 0 a 600 rpm, valores enteros |
| P0134 · Velocidad máxima | 600 a 1500 rpm, valores enteros |

Para cambiar un límite de velocidad, la app consulta el otro límite y verifica que la mínima quede por debajo de la máxima. El manejo del motor y sus protecciones quedan a cargo del equipo y de la instalación del laboratorio.

El servidor escucha en `127.0.0.1` de forma predeterminada. Si el formulario se habilita en la red, limitá el acceso a operadores autorizados mediante la red del laboratorio o el proxy que lo publique.
