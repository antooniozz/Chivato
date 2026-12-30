# Cómo está hecho Chivato

Está hecho con Python y Tkinter, sin librerías externas, para que se pueda revisar entero.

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
| Las claves no se guardan, ni cifradas | Un archivo con todas las claves del PC sería justo lo que busca un ladrón |
| Las claves repetidas se comparan con un sello al azar, distinto en cada búsqueda | Permite agruparlas sin guardar nada que sirva para averiguarlas |
| Solo `arreglar.py` borra o cambia archivos de la persona, y solo `comprobar.py` envía una clave entera | Lo delicado cabe en dos archivos cortos, fáciles de revisar |
| Antes de borrar se vuelve a leer el archivo | Puede haber cambiado desde la búsqueda |
| Los filtros se miden con casos inventados | Quitar una falsa alarma puede esconder una clave real. Así se ve en el momento |
| Lo que se envía a Claude se tapa sin filtros | Aunque Chivato no avise de una clave porque parece de relleno, tampoco la enseña |
| Los procesos son aparte y se pueden cortar | Solo leen, así que cancelar es inmediato y seguro |
| Si falla el freno de Git, el guardado sigue | Una herramienta de ayuda no puede impedir trabajar |

## De qué se protege

Chivato lee archivos que pueden venir de cualquiera, así que no se fía de ninguno.

- Un repositorio puede traer trampas en su configuración. Por eso no usa órdenes de Git que ejecuten programas externos.
- Windows busca los programas primero en la carpeta actual, y ahí podría haber un `git.exe` falso. `externos.py` da siempre la ruta completa.
- Hay ZIP de pocos KB que ocupan gigas al abrirlos. Tienen topes por archivo y en total, y no se descomprime nada en el disco.
- Si un archivo está dañado, se apunta como «sin mirar» y la búsqueda sigue.
- El nombre de un archivo puede llevar órdenes para la IA. Claude se abre sin herramientas y en una carpeta vacía, y su respuesta solo se enseña.
- Al comprobar una clave no se siguen redirecciones, para que no acabe en otro servidor.
- En el informe HTML todo el texto va escapado, y la página no puede cargar nada de internet.

De lo que no protege es de un programa malicioso que ya esté funcionando con tu usuario, porque podría leer lo mismo que Chivato.

## Añadir un tipo de clave

Escribe la regla en `rules.py`, con las palabras fijas que se buscan antes de usar la expresión regular, y su explicación en `GUIDES`. Luego añade a
`tests/casos.py` un caso que deba detectar y otro que no. Las claves de las pruebas son inventadas y se escriben por trozos, para que Chivato no
se delate a sí mismo.
