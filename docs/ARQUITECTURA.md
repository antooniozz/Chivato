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
| Si falla el freno de Git, el guardado o la subida siguen | Una herramienta de ayuda no puede impedir trabajar |

## De qué se protege

Chivato lee archivos que pueden venir de cualquiera, así que no se fía de ninguno.

- Un repositorio puede traer trampas en su configuración. Por eso no usa órdenes de Git que ejecuten programas externos.
- Windows busca los programas primero en la carpeta actual, y ahí podría haber un `git.exe` falso. `externos.py` da siempre la ruta completa.
- Hay ZIP de pocos KB que ocupan gigas al abrirlos. Tienen topes por archivo y en total, y no se descomprime nada en el disco.
- Una base de datos puede traer vistas y tablas que ejecutan algo al leerlas. Solo se leen las tablas normales, sin permiso para escribir y con tope
  de trabajo.
- Si un archivo está dañado, se apunta como «sin mirar» y la búsqueda sigue.
- El nombre de un archivo puede llevar órdenes para la IA. Claude se abre sin herramientas y en una carpeta vacía, y su respuesta solo se enseña.
- Al comprobar una clave no se siguen redirecciones, para que no acabe en otro servidor.
- Una actualización es un programa que se va a ejecutar. Solo se descarga de GitHub y no se abre si su tamaño o su huella no son los que publica GitHub.
  Eso evita una descarga dañada o cambiada por el camino, no que alguien entre en la cuenta del proyecto.
- En el informe HTML todo el texto va escapado, y la página no puede cargar nada de internet.

De lo que no protege es de un programa malicioso que ya esté funcionando con tu usuario, porque podría leer lo mismo que Chivato.

## Cómo se prueba y se publica

```mermaid
flowchart LR
  C[cambio en una rama] --> E[estilo] & P[pruebas<br>Python 3.12, 3.13 y 3.14] & I[instalador]
  E & P & I --> T{Todo bien}
  T --> D[develop]
  D --> R[release/X.Y.Z] --> M[main]
  M -->|etiqueta vX.Y.Z| B[borrador de la versión]
```

GitHub comprueba cada cambio en su rama, antes de que llegue a `main`, y todo otra vez cada lunes, porque Windows, Python y Git también cambian.

- **Pruebas:** todas, con `python -m tests`. Cada versión de Python las reparte entre dos máquinas, para tardar menos. En GitHub, una prueba saltada cuenta como fallo.
- **Instalador:** se crea y se usa en una máquina limpia. Instala la versión publicada, deja avisos y descartes, instala la nueva encima y comprueba
  que no se ha perdido nada. Después busca, para un guardado con el freno, abre la ventana y desinstala.
- **Todo bien:** solo sale en verde si ha pasado lo anterior. Sin ella no se crea ninguna versión.

### Ramas

El proyecto sigue Git Flow. Las ramas se juntan con `git merge --no-ff`, para que se vea de dónde viene cada cambio, y solo si están en verde.

| Rama | Para qué | Sale de | Vuelve a |
| --- | --- | --- | --- |
| `main` | Lo publicado. Cada versión lleva su etiqueta | | |
| `develop` | Lo que irá en la próxima versión | `main` | |
| `feature/nombre` | Un cambio, pequeño y de un solo tema | `develop` | `develop` |
| `release/X.Y.Z` | Preparar una versión: número, fecha y retoques | `develop` | `main` y `develop` |
| `hotfix/X.Y.Z` | Un arreglo urgente de lo publicado | `main` | `main` y `develop` |

### Publicar una versión

1. Cada cambio que note quien usa Chivato se apunta en `CHANGELOG.md`, en «Sin publicar», dentro de su propia rama.
2. En `release/X.Y.Z`, cambia el número en `chivato/__init__.py` y `pyproject.toml`, y pasa lo apuntado a `## [X.Y.Z] - fecha`.
3. Júntala con `main`, sube la etiqueta `vX.Y.Z` y junta `main` con `develop`.
4. GitHub crea el instalador, lo prueba y deja un borrador con el texto del changelog. Se hace público al pulsar «Publish».

## Añadir un tipo de clave

Escribe la regla en `rules.py`, con las palabras fijas que se buscan antes de usar la expresión regular, y su explicación en `GUIDES`. Luego añade a
`tests/casos.py` un caso que deba detectar y otro que no. Las claves de las pruebas son inventadas y se escriben por trozos, para que Chivato no
se delate a sí mismo.
