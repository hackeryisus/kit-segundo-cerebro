---
name: verificar-datos
metadata:
  version: "1.0.0"
description: 'Úsala antes de entregar o usar cifras, un Excel o datos que moviste: "revisa que cuadre", "¿está bien este Excel?", "verifica los datos". Comprueba que nada se perdió. Solo en Mi Asistente.'
allowed-tools:
  - Read
  - Bash
---

# Verificar datos

**Idioma:** responde y escribe en español (o en el idioma de `PERFIL.md`), aunque
los archivos o herramientas estén en inglés.

Antes de actuar, identifica la raíz del kit seleccionada. Lee su `AGENTS.md`
solo si aún no se leyó en esta conversación. Si no hay kit accesible, pide la
carpeta; no apliques estas reglas a otros trabajos. En ChatGPT, lee esta skill como
instrucciones y usa las herramientas equivalentes para leer archivos y correr Python.

Esta habilidad no dice cómo trabajar los datos: eso lo decides tú. Solo comprueba,
antes de entregar, que lo que leíste estaba completo, que lo que moviste llegó
entero y que cada cifra es verdad. Corre las comprobaciones que apliquen.

## 1 · ¿Leíste todo?

- Cuenta filas, hojas o páginas de la fuente y compáralo con lo que leíste. Si la
  app cortó la lectura o no puedes contar, dilo y no concluyas sobre lo no leído.
- Excel: `python3 revisar_excel.py "<archivo.xlsx>"` (junto a este archivo) da filas
  por hoja, fórmulas y errores. Solo lee; no instala nada. Sin consola, abre cada
  hoja y anota cuántas filas tiene.

## 2 · ¿Llegó todo, igual?

Si copiaste, moviste, filtraste, juntaste o transformaste datos, compara la fuente
con el resultado:
- Mismo número de registros, o la diferencia explicada: cuántos y por qué.
- Un total de control: la suma de una columna de montos y la cuenta de una clave
  (cliente, folio) coinciden con la parte de la fuente que debía llegar (si
  filtraste por mes, compáralo con ese mes de la fuente, no con todo).
- Tres registros al azar, revisados campo por campo contra la fuente.
- En un cruce: cuántos no encontraron pareja y cuántos aparecieron dos veces.

## 3 · ¿Cada cifra es verdad?

- Cada cifra que entregas dice de dónde sale (archivo, hoja y columna, o nota y
  fecha). Si es una suma, qué incluye.
- Un dato inferido nunca reemplaza a uno confirmado. Si dos fuentes chocan, muestra
  las dos con su origen y pregunta cuál vale.
- En algo para terceros (cotización, publicación, mensaje), coteja cada precio,
  fecha y condición contra su fuente. Dos datos no se juntan en uno nuevo: «abre en
  sábado» y «tiene técnico» no dan «técnico el sábado». Nada de otro cliente entra.

## 4 · Hojas de cálculo que se seguirán usando

En una hoja que el dueño mantendrá (Excel o Google Sheets), comprueba:
- Los datos que llegaron siguen intactos en su hoja: mismas filas y mismo total de
  control que la fuente.
- Cada cifra que sale de otras es una fórmula, no un valor pegado. Para listar los
  números escritos a mano: `--resultados "Resumen,Totales"` con las hojas de resultados.
- Cero errores (#REF!, #NAME?, #DIV/0!, #N/A, #VALUE!). El script lee los valores
  guardados: si reporta fórmulas sin valor o cálculo manual, recalcula antes de
  juzgar. Aun sin errores, comprueba dos resultados contra los datos.
- Si aparecen funciones nuevas (XLOOKUP, FILTER, UNIQUE…), pregunta qué Excel usa
  el dueño: en 2019 o anterior no abren.
- En una copia de trabajo, nunca en el original, agrega una fila de prueba a los
  datos y confirma que los totales cambian. Si no puedes copiarlo, di que no se probó.
- Si el archivo ya tenía fórmulas suyas, siguen iguales: revísalas antes y después.

## 5 · Cómo lo reportas

Una línea por comprobación: **✓** pasó (con el número), **✗** falló (qué y dónde)
o **no se pudo** (por qué). Si algo falló, no lo entregues como terminado: di qué
falta. Sin errores no quiere decir que esté bien: di también qué revisaste a mano.
