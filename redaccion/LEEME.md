# Mesa de redacción (rama de trabajo)

Esta rama guarda el trabajo intermedio de la redacción con IA. Netlify publica solo la rama `main`.

Por cada día hay una carpeta `redaccion/AAAA-MM-DD/` con:

- `candidatos-espana.json`, `candidatos-alemania.json`: lo que recolectó el junior.
- `seleccion.json`: lo que aprobó y rechazó el supervisor, con motivos y temas.
- `notas.json`: las notas del redactor, listas para publicar.

La tarea "Actualizar Política Resumida" lee `notas.json` del día y publica en `main`.
