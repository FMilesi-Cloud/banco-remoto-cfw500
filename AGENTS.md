# Cómo se cambia este repositorio

Vale para todos (personas, Claude, Codex). La PC del banco se actualiza con un doble clic en `ACTUALIZAR.cmd`, que
instala la **última release publicada**. Quien mantiene el banco no tiene que hacer nada más: por eso cada release
tiene que andar sola y cada cambio tiene que quedar contado en el `CHANGELOG.md`.

## Cada cambio: rama → PR → merge → release

1. **Rama** desde `main` actualizado: `fix/...`, `feat/...` o `docs/...`. Nunca se sube directo a `main`.
2. **Cambio + tests**: `python -m pytest -q -W error` en verde. Si el cambio toca el variador real, decir en el PR
   si se probó con el CFW500 o solo con el simulado.
3. **CHANGELOG.md**: en la misma rama, una línea por cosa que cambia en `## [Sin publicar]`, escrita para quien usa
   el banco (qué nota distinto), no para quien programa. Si hace falta tocar el `.env` de la PC, decirlo ahí.
4. **PR** contra `main`. Se mergea cuando Actions (tests) está en ✓.
5. **Release** apenas se mergea:
   - Versión: **siempre la última + 0.0.1** (v1.1.0 → v1.1.1 → v1.1.2...), sea arreglo o algo nuevo. Nunca se
     reutiliza un número ni se saca uno menor que el último: `ACTUALIZAR.cmd` instala el más alto.
   - En un PR corto (o en el mismo, antes del merge): `## [Sin publicar]` pasa a `## [vX.Y.Z] - AAAA-MM-DD` y se
     deja un `## [Sin publicar]` vacío arriba.
   - Con `main` en ✓: `gh release create vX.Y.Z --target main --title "vX.Y.Z · resumen" --notes "<la sección del
     CHANGELOG>"` (o en GitHub: Releases → Draft a new release, mismo texto).

## Lo que no se rompe

- `ACTUALIZAR.cmd` / `actualizar.ps1` tienen que poder actualizar **desde cualquier release vieja**: no renombrar ni
  borrar archivos que una versión anterior necesite para llegar a la nueva, y no cambiar `$Repo`.
- `.env`, `grabaciones/` y lo que lista `.gitignore` no se suben nunca. Una opción nueva de `.env` va también en
  `.env.example` con un valor por defecto que funcione.
- Una release no se borra ni se mueve su tag: si salió mal, se saca otra con el arreglo (o se vuelve con
  `ACTUALIZAR.cmd vX.Y.Z`).
