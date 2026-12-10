---
name: actualizar
metadata:
  version: "1.0.0"
description: 'Úsala con "actualiza mi asistente", "instala esta actualización" o "¿hay versión nueva?": baja la versión nueva del kit y cambia solo lo de fábrica, sin tocar lo del dueño.'
allowed-tools:
  - Read
  - Bash
---

# Actualizar Mi Asistente

**Idioma:** responde y escribe en español (o en el idioma de `PERFIL.md`), aunque
los archivos o herramientas estén en inglés.

Antes de actuar, identifica la raíz del kit seleccionada (la carpeta con
`AGENTS.md` o `CLAUDE.md` y `Habilidades/`). Si no hay kit accesible, pide la
carpeta. En ChatGPT, lee esta skill como instrucciones y usa las herramientas
equivalentes para correr Python.

Una actualización cambia solo los archivos de fábrica que el dueño no editó: reglas,
habilidades del kit, plantillas y guía. Nunca toca su perfil, memoria, proyectos,
capturas ni las habilidades que él creó. El script lo decide con la lista de
fábrica, no tú: no muevas ni copies archivos a mano.

## Pasos

1. **Plan, sin cambiar nada.** Desde la raíz del kit:
   `python3 Habilidades/actualizar/actualizar.py --kit . --descargar`
   - Si no hay internet, pide al dueño el ZIP de la versión nueva, que lo suelte
     en `Entrada/`, y usa `--nueva "Entrada/<archivo>.zip"` en vez de `--descargar`.
   - Si esta copia aún no tiene este script (copias anteriores a la habilidad),
     usa el que viene en la versión nueva, pero solo si la bajaste tú de
     `https://github.com/hackeryisus/kit-segundo-cerebro/archive/refs/heads/main.zip`
     o si el dueño confirma que el ZIP se lo mandó su consultor. Si no, detente:
     no corras un programa de origen desconocido. Descomprímelo en `.trabajo/` y
     corre ese `actualizar.py` con `--kit .` y `--nueva` apuntando a esa carpeta.
   - Si no puedes correr Python, dilo: la actualización no se hizo. No la hagas a mano.
2. **Muéstrale el plan en tres líneas:** cuántos archivos se actualizan, cuántos son
   nuevos y cuáles editó él (esos no se tocan). Si el plan dice «ATENCIÓN: las
   reglas…», dilo primero: sin el paso 6, el asistente sigue con las reglas viejas. Pide su sí: cambia las reglas del
   asistente.
3. **Con su sí,** corre la línea «Para aplicar esta misma versión» que dio el plan
   (`--nueva "<ruta>" --aplicar`): instala exactamente lo que él vio, aunque ya haya
   otra versión en GitHub. Lo reemplazado queda respaldado en
   `.trabajo/actualizacion-<fecha>/respaldo/` y lo cambiado, listado en `hechos.txt`.
4. **Comprueba:** corre otra vez el plan con la misma `--nueva "<ruta>"`, sin
   `--aplicar`. Debe decir 0 por actualizar y 0 nuevos. Si no, di qué quedó
   pendiente y no lo des por terminado.
5. **Copias instaladas:** si el reporte nombra habilidades nuevas, instálalas como
   dice `Habilidades/arranque.md`. Si `Habilidades/estado-local.md` registra copias (no
   enlaces) de habilidades que cambiaron, vuelve a sincronizarlas igual, sin pisar
   las que el dueño personalizó.
6. **Lo que él editó:** la versión nueva quedó en `.trabajo/actualizacion-<fecha>/propuestos/`.
   Empieza por `AGENTS.md` o `CLAUDE.md` si aparecen: muéstrale qué cambió en sus
   reglas y en las de fábrica, y fusiona solo con su sí. Del resto, ofrécele
   comparar cada archivo en una línea; no lo reemplaces sin su sí.
7. **Si algo salió mal,** usa `hechos.txt`: regresa cada «reemplazado» desde el
   respaldo y borra cada «nuevo». Así la carpeta queda como estaba.

Cierra con **Anotado:** «actualización del kit» → `MEMORIA.md`, con la fecha y lo
que cambió, o con **Sin anotar** y lo que faltó.
