# Chivato

[![Pruebas](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml/badge.svg)](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml)
![Python 3.12 o superior](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Windows 10 y 11](https://img.shields.io/badge/Windows-10%20y%2011-0078D4)
![Sin dependencias](https://img.shields.io/badge/dependencias-0-1a6b45)

*A Windows desktop app that finds leaked passwords and API keys on your PC, explains them in plain Spanish and helps you fix them. Pure Python, no
dependencies.*

Casi todos tenemos alguna contraseña olvidada en el PC: en el `.env` de un proyecto viejo, en el historial de la terminal o en una versión antigua
guardada en Git. Chivato las busca, te cuenta qué ha encontrado y te ayuda a arreglarlo. No hace falta saber de seguridad para usarlo.

<p align="center"><img src="docs/img/inicio.png" width="360" alt="Pantalla inicial con el pájaro, el resumen de la última búsqueda y el botón Comenzar"></p>

| Mientras busca | Los avisos | Qué hacer |
| --- | --- | --- |
| ![Búsqueda en marcha con los últimos avisos encontrados](docs/img/buscando.png) | ![Avisos separados por gravedad y agrupados por tipo en acordeones](docs/img/resultados.png) | ![Un aviso con el principio de la clave, la explicación y los botones para arreglarlo](docs/img/detalle.png) |

| Tu nota | Mis filtraciones | Guía para hackeos |
| --- | --- | --- |
| ![Nota de 84 sobre 100, con la evolución de las últimas búsquedas y lo que quita puntos](docs/img/nota.png) | ![Formulario para buscar el correo y comprobar contraseñas](docs/img/filtraciones.png) | ![Plan ordenado con casillas para marcar lo que se va haciendo](docs/img/robo.png) |

*Los avisos y las rutas de las capturas son inventados.*

## Instalar

Descarga [Chivato-instalador.exe](https://github.com/antooniozz/Chivato/releases/latest/download/Chivato-instalador.exe) y ábrelo. Funciona en Windows
10 y 11 de 64 bits, no pide permisos de administrador y no hace falta tener Python.

> Windows avisará de que no conoce el programa, porque el instalador no está firmado. Para seguir, pulsa **Más información** y **Ejecutar de todas
> formas**. Si prefieres comprobar antes que el archivo es el que crea GitHub con este código, compara su huella con la de `SHA256SUMS` o ejecuta
> `gh attestation verify Chivato-instalador.exe --repo antooniozz/Chivato`.

Para actualizar, pulsa **¿Hay una versión nueva?** en la pantalla inicial. Si la hay, Chivato la descarga de aquí, comprueba que es
la original, la instala y se vuelve a abrir. Se conservan tus avisos. Desde la 0.2.0 o una anterior, descarga el instalador y ábrelo tú.

Para quitarlo, ve a **Configuración > Aplicaciones**. Eso también desactiva la protección automática. Lo que Chivato recuerda se queda en
`%USERPROFILE%\.chivato`, por si quieres borrarlo también.

<details>
<summary>Usarlo con tu propio Python</summary>

Necesitas [Python 3.12 o superior](https://www.python.org/downloads/), con la opción **Add python.exe to PATH** marcada al instalarlo.

```powershell
git clone https://github.com/antooniozz/Chivato.git
cd Chivato
.\instalar.cmd
```

Crea el acceso directo del menú Inicio y el comando `chivato`. Con `.\instalar.cmd -Quitar` se deshace. Para probarlo sin instalar nada, ejecuta
`python -m chivato`.

</details>

## Empezar

1. En **Dónde miro** eliges las carpetas y programas. Al principio está todo marcado menos Ubuntu, que tarda más.
2. Pulsa **Comenzar** y sigue con lo tuyo. Los avisos van saliendo según los encuentra.
3. Mira primero los urgentes. Al abrir uno verás qué es, qué riesgo tiene y los pasos para arreglarlo.

Hay tres tipos de aviso:

| Grupo | Qué significa |
| --- | --- |
| **Urgente** | Una clave real en un sitio donde no debería estar |
| **Por revisar** | Parece una clave, pero conviene que lo confirmes tú |
| **En su sitio** | Está donde el programa la guarda. No hay que hacer nada |

Una cosa importante: borrar el archivo no anula la clave. Si ha estado a la vista, hay que anularla en su servicio y crear otra. Chivato te abre la
página donde se hace.

## Qué hace

Busca en tus archivos y en los sitios donde nadie mira: el historial de Git, la papelera, los ZIP, los documentos de Office, las bases de datos, la terminal, los
navegadores, las conversaciones con asistentes de IA y los ajustes de Windows. También entra en Ubuntu (WSL) si se lo pides. Reconoce las claves de más
de 40 servicios.

Cuando encuentra algo puede borrar el archivo, tapar la clave o cerrar tus sesiones del navegador, pero siempre te pregunta antes, aviso por aviso.

Además puedes:

- Mirar si tu correo, tus contraseñas o tus claves salen en filtraciones conocidas, y si una clave sigue activa.
- Saber si tienes instalado algún paquete de npm o Python, o alguna extensión del editor, denunciado como malicioso.
- Activar una revisión semanal y un freno que para el `git commit` o el `git push` si llevan una clave.
- Dejar una clave falsa como cebo. Si alguien la roba y la usa, te llega un correo.
- Pedirle a Claude una segunda opinión sobre los avisos. No ve ninguna clave.

Todo esto está explicado con más calma en la [guía](docs/GUIA.md).

## Privacidad

Para buscar no usa internet. Solo se conecta cuando pulsas uno de estos botones:

| Botón | Qué sale de tu PC |
| --- | --- |
| **¿Sigue activa?** | Esa clave, y solo hacia la web oficial de su servicio |
| **Buscar** y **Comprobar**, en «Revisar mis filtraciones» | Tu correo o la huella de las claves. Está detallado en la [guía](docs/GUIA.md#revisar-mis-filtraciones) |
| **Analizar**, en «Revisar con IA» | Una ficha de cada aviso para Claude, sin las claves |
| **¿Hay una versión nueva?** | Nada tuyo. Pregunta a GitHub cuál es la última versión de Chivato y, si le dices que sí, la descarga |
| **Paquetes maliciosos** | Nada. Descarga una lista pública (unos 250 MB, que se quedan en unos 25) y la compara en tu PC |

**Anular en…** abre la página del servicio en tu navegador, sin enviarle la clave.

Las claves que encuentra no se guardan en ningún sitio, tampoco en el informe ni en el JSON. Al abrir un aviso verás en pantalla unos pocos caracteres,
lo justo para reconocerla.

Sí recuerda dónde estaban. En `%USERPROFILE%\.chivato` guarda rutas, líneas, nombres de variables, tipos de aviso y huellas de los archivos ya
revisados, además de tus notas anteriores, lo que opinó Claude, los pasos de la guía que has hecho y dónde está el cebo. No compartas esa carpeta, ni el
informe, ni el JSON: son un mapa de tus claves.

## Límites

Chivato no es un antivirus. Tampoco lee PDF, imágenes, RAR, 7z ni comprimidos con contraseña, así que si no encuentra nada no
significa que no haya nada.

También se equivoca: a veces avisa de una clave que era un ejemplo. En ese caso pulsa **Está bien, no avisar** y no volverá a salir.
Si te pasa con una carpeta entera, como la de las pruebas de un proyecto, usa **Descartar parecidos**.

La lista completa está en [Qué no hace](docs/GUIA.md#qué-no-hace).

## Si algo falla

| Qué pasa | Qué hacer |
| --- | --- |
| «Windows protegió su PC» | Pulsa **Más información** y **Ejecutar de todas formas** |
| Usas tu propio Python y no lo encuentra | Vuelve a abrir el instalador de Python, marca **Add python.exe to PATH** y repite |
| Usas tu propio Python y has movido la carpeta | Haz doble clic otra vez en `instalar.cmd` |
| No mira el historial de Git | Instala [Git](https://git-scm.com/download/win). Lo demás funciona sin él |

Si es otra cosa, [abre una incidencia](https://github.com/antooniozz/Chivato/issues) y cuéntame qué ha pasado. No pegues nunca una clave ni el
informe.

## Cómo está hecho

Está escrito en Python y no usa ninguna librería externa. Un programa que lee tus claves ya pide bastante confianza como para tener que fiarte
también de otros veinte.

La búsqueda se reparte en hasta 4 procesos con la prioridad más baja, para que puedas seguir trabajando, y se puede cancelar en cualquier momento. Como
lee archivos que pueden venir de cualquiera, está preparado para encontrarse ZIP gigantes, archivos dañados o repositorios manipulados.

| Parte | Herramientas |
| --- | --- |
| Programa | Python, Tkinter, multiproceso |
| Sistema | Windows, PowerShell, Git |
| Datos | Listas públicas de paquetes peligrosos de OSV y OpenSSF |
| Pruebas | unittest, Ruff, GitHub Actions |

Lo que cambia en cada versión está en [CHANGELOG.md](CHANGELOG.md).
En [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) cuento las decisiones de diseño y de qué se protege. El código está comentado en español.

<details>
<summary>Para qué sirve cada archivo</summary>

| Archivo | Para qué |
| --- | --- |
| `scanner.py` | Reparte el trabajo entre procesos y analiza el texto |
| `personales.py` | Tarjetas, cuentas de banco y correos con su contraseña |
| `rules.py` | Qué se busca, cómo se descartan los falsos avisos y cómo se explica |
| `historial.py`, `papelera.py`, `contenido.py`, `bases.py` | Git, papelera, comprimidos, documentos y bases de datos |
| `huecos.py` | Navegadores, programas, puertos y ajustes |
| `ficha.py`, `pista.py` | Qué se sabe de una clave: su principio, su servicio, cuándo caduca y si está subida |
| `abrir.py` | Ver la línea de una clave y abrir el archivo en el editor |
| `arreglar.py` | Lo único que borra o cambia tus archivos |
| `freno.py`, `vigilar.py` | Freno en Git y revisión semanal |
| `paquetes.py` | Paquetes y extensiones, y la descarga de la lista |
| `repetidas.py`, `nota.py` | Claves en varios sitios y nota de 0 a 100 |
| `filtraciones.py`, `emergencia.py` | Correo, contraseñas y claves filtrados, y guía para hackeos |
| `ia.py` | Segunda opinión de Claude, sin enseñarle las claves |
| `actualizar.py` | Mira si hay una versión nueva y la instala, si se lo pides |
| `cebo.py` | Clave cebo |
| `comprobar.py` | Lo único que envía una clave entera por internet, si se lo pides |
| `externos.py` | Dónde están Git y los programas de Windows que se abren |
| `gui.py`, `piezas.py`, `lista.py`, `theme.py`, `report.py`, `store.py` | Ventana y sus piezas, lista de avisos, aspecto, informe y memoria |

</details>

## Pruebas

```powershell
python -m tests
```

Son más de 150, tardan unos 15 segundos y GitHub las pasa en Windows con cada cambio. Trabajan con archivos y claves inventados en carpetas temporales, así que puedes ejecutarlas
sin miedo: no usan internet ni tocan tu papelera, tus archivos o tu configuración.

Para no afinar los filtros a ojo hay una lista de claves inventadas que tienen que salir y de textos que no son una clave. Se mide con
`python -m tests.casos`.

## Licencia

[MIT](LICENSE): puedes usarlo, modificarlo y compartirlo, también en el trabajo, si mantienes el aviso de autoría.
