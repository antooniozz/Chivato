# Cómo está hecho Chivato

Python y Tkinter, sin ninguna librería externa. Un programa que lee tus claves no debería pedirte que te fíes también de otros veinte.

## Recorrido de una búsqueda

```mermaid
flowchart LR
  V[gui.py<br>ventana] --> S[scanner.py<br>reparte el trabajo]
  S --> T1[proceso de búsqueda]
  S --> T2[proceso de búsqueda]
  T1 & T2 --> R[rules.py<br>qué es una clave]
  T1 & T2 --> H[historial.py · papelera.py<br>contenido.py · huecos.py · paquetes.py]
  S --> M[store.py<br>memoria, sin claves]
  M --> V
```

1. `Scanner` reparte carpetas entre 1 y 4 procesos con la prioridad más baja de Windows.
2. Cada proceso lee, analiza y devuelve **avisos**: ruta, línea y tipo. La clave no viaja con el aviso.
3. `Store` compara con la vez anterior para decir qué es nuevo y qué se ha resuelto.
4. Si abres un aviso, `fuentes.py` vuelve a leer ese archivo. La clave solo está en memoria mientras se usa.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| Las claves no se guardan, ni cifradas | Un archivo con todas las claves del PC sería el mejor premio para un ladrón |
| Las claves repetidas se comparan con un sello al azar, distinto en cada búsqueda | Permite agruparlas sin guardar nada que sirva para averiguarlas |
| Solo `arreglar.py` borra o cambia archivos de la persona, y solo `comprobar.py` envía una clave entera | Lo delicado cabe en dos archivos cortos, fáciles de revisar |
| Antes de borrar se vuelve a leer el archivo | Puede haber cambiado desde la búsqueda |
| Los procesos son aparte y se pueden cortar | Solo leen, así que cancelar es inmediato y seguro |
| Si falla el freno de Git, el guardado sigue | Una herramienta de ayuda no puede impedir trabajar |

## De qué se protege

Chivato lee archivos que pueden venir de cualquiera, así que los trata como hostiles:

- **Repositorios con trampa.** No usa órdenes de Git que ejecuten programas externos.
- **Programas falsos.** Windows busca antes en la carpeta actual, y ahí podría haber un `git.exe` con trampa. `externos.py` da siempre la ruta completa.
- **ZIP que ocupan gigas al abrirlos.** Hay topes por archivo y en total, y no se descomprime nada en el disco.
- **Archivos dañados.** Se apuntan como «sin mirar» y la búsqueda sigue.
- **Nombres de archivo que dan órdenes a la IA.** Claude se abre sin herramientas y en una carpeta vacía, y su respuesta solo se enseña.
- **Redirecciones.** Al comprobar una clave no se siguen, para que no acabe en otro servidor.
- **Informe HTML.** Todo el texto va escapado y el informe no puede cargar nada de internet.

**No protege** de un programa malicioso que ya esté funcionando con tu usuario: podría leer lo mismo que Chivato.

## Añadir un tipo de clave

Se añade una regla en `rules.py`, con las palabras fijas que se buscan antes de usar la expresión regular, y su explicación en `GUIDES`. Después, un caso
que deba detectar y otro que no, en `tests/test_chivato.py`. Las claves de las pruebas son inventadas y se escriben por trozos.
