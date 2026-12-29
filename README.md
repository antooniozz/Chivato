# Chivato

[![Pruebas](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml/badge.svg)](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml)
![Python 3.12 o superior](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Windows 10 y 11](https://img.shields.io/badge/Windows-10%20y%2011-0078D4)
![Sin dependencias](https://img.shields.io/badge/dependencias-0-1a6b45)

*A Windows desktop app that finds leaked passwords and API keys on your PC, explains them in plain Spanish and helps you fix them. Pure Python, no
dependencies.*

Encuentra las contraseñas y claves que se han quedado olvidadas en tu PC, te explica qué son y te ayuda a arreglarlo, aunque no sepas nada
de seguridad.

<p align="center"><img src="docs/img/inicio.png" width="360" alt="Pantalla inicial con el pájaro, el resumen de la última búsqueda y el botón Comenzar"></p>

| Mientras busca | Los avisos | Qué hacer |
| --- | --- | --- |
| ![Búsqueda en marcha con los últimos avisos encontrados](docs/img/buscando.png) | ![Avisos separados por gravedad y agrupados por tipo en acordeones](docs/img/resultados.png) | ![Un aviso con el principio de la clave, la explicación y los botones para arreglarlo](docs/img/detalle.png) |

| Tu nota | Mis filtraciones | Guía para hackeos |
| --- | --- | --- |
| ![Nota de 84 sobre 100, con la evolución de las últimas búsquedas y lo que quita puntos](docs/img/nota.png) | ![Formulario para buscar el correo y comprobar contraseñas](docs/img/filtraciones.png) | ![Plan ordenado con casillas para marcar lo que se va haciendo](docs/img/robo.png) |

*Capturas con avisos y rutas inventados.*

## Instalar

Hace falta Windows 10 u 11. No pide permisos de administrador.

1. Instala [Python 3.12 o superior](https://www.python.org/downloads/) y marca **Add python.exe to PATH**. Si ya lo tienes, sáltate este paso.
2. [Descarga Chivato](https://github.com/antooniozz/Chivato/archive/refs/heads/main.zip) y descomprime el ZIP en una carpeta que no vayas a borrar.
3. Haz doble clic en **`instalar.cmd`**.

Ya puedes abrir **Chivato** desde el menú Inicio, o escribir `chivato` en una terminal nueva.

> Windows puede avisar de que `instalar.cmd` viene de internet. Es un archivo de texto: ábrelo con el Bloc de notas para ver lo que hace, igual que
> `instalar.ps1`. Solo crea el acceso directo y añade la carpeta `bin` a tu PATH.

<details>
<summary>Con Git, o sin instalar nada</summary>

```powershell
git clone https://github.com/antooniozz/Chivato.git
cd Chivato
.\instalar.cmd
```

Para probarlo sin instalarlo, desde la misma carpeta: `python -m chivato`.

</details>

**Actualizar:** `git pull` o, si usaste el ZIP, descarga el nuevo y descomprímelo encima.
**Quitar:** `.\instalar.cmd -Quitar` y borra la carpeta. Quita también la protección automática. Lo que recuerda está en `%USERPROFILE%\.chivato`.

## Empezar

1. Elige **Dónde miro**. Al principio está todo marcado menos Ubuntu, que tarda más.
2. Pulsa **Comenzar**. Puedes seguir usando el PC, y los avisos van saliendo sin esperar al final.
3. Empieza por los **urgentes**. Cada aviso dice qué es, qué puede pasar y qué hacer.

| Grupo | Qué significa |
| --- | --- |
| **Urgente** | Una clave real en un sitio donde no debería estar |
| **Por revisar** | Parece una clave, pero conviene que lo confirmes tú |
| **En su sitio** | Está donde el programa la guarda. No hay que hacer nada |

**Borrar no anula.** Si una clave ha estado a la vista, lo único seguro es anularla en su servicio y crear otra. Chivato te lleva a la página.

## Qué hace

- **Busca** en archivos, historial de Git, papelera, comprimidos, documentos de Office, terminal, conversaciones con asistentes de IA, navegadores,
  ajustes de Windows y Ubuntu (WSL). Reconoce claves de más de 40 servicios.
- **Arregla** contigo: borra el archivo, tapa la clave o cierra tus sesiones. Siempre aviso por aviso y después de preguntarte.
- **Comprueba** si tu correo, tus contraseñas o tus claves aparecen en filtraciones conocidas, y si una clave sigue activa.
- **Avisa** de paquetes de npm y Python y de extensiones de editores denunciados como maliciosos.
- **Protege**, si lo activas: una revisión semanal, un freno que impide guardar claves en Git y una clave cebo que delata a los ladrones.
- **Pide una segunda opinión** a Claude, sin enseñarle ninguna clave.

El detalle de cada cosa, con sus límites, está en la **[guía](docs/GUIA.md)**.

## Privacidad

- **No usa internet para buscar.** Solo se conecta si pulsas uno de estos botones:
  - **¿Sigue activa?** envía esa clave únicamente a la web oficial de su servicio.
  - **Descargar la lista** baja las denuncias públicas (unos 250 MB, que se quedan en unos 25). La comparación se hace en tu PC:
    nadie se entera de qué tienes instalado.
  - **Buscar** y **Comprobar**, en «Revisar mis filtraciones», como se explica en la [guía](docs/GUIA.md#revisar-mis-filtraciones).
  - **Analizar**, en «Revisar con IA», envía a Claude la ficha de los avisos, sin claves.
- **Anular en…** abre tu navegador sin enviar la clave.
- **Nunca guarda una clave** ni la incluye en el informe o el JSON. Al abrir un aviso enseña solo unos pocos caracteres para
  que la reconozcas, y únicamente en pantalla.
- **Qué recuerda:** en `%USERPROFILE%\.chivato` quedan rutas, líneas, nombres de variables, tipos de aviso y huellas de los
  archivos ya revisados. También tus notas anteriores, lo que opinó Claude, los pasos del plan y dónde está el cebo, sin la clave.
  No compartas esa carpeta, el informe ni el JSON: dicen dónde están tus claves.
- **No se fía de los proyectos que lee.** Un repositorio ajeno puede traer trampas en su configuración, así que Chivato no
  usa órdenes de Git que ejecuten programas externos.

## Límites

- **No es un antivirus**, y que no encuentre nada no garantiza que no haya nada.
- **No lee** PDF, imágenes, RAR, 7z, comprimidos con contraseña ni bases de datos.
- **Puede equivocarse:** algún aviso puede ser un ejemplo inventado. Se descarta con **Está bien, no avisar**.

La lista completa, en [Qué no hace](docs/GUIA.md#qué-no-hace).

## Si algo falla

| Qué pasa | Qué hacer |
| --- | --- |
| «Falta Python» al instalar | Vuelve a abrir el instalador de Python, marca **Add python.exe to PATH** y repite |
| `chivato` no se reconoce | Cierra la terminal y abre otra |
| Has movido la carpeta y ya no se abre | Haz doble clic otra vez en `instalar.cmd` |
| No mira el historial de Git | Instala [Git](https://git-scm.com/download/win). Lo demás funciona sin él |

Para otra cosa, [abre una incidencia](https://github.com/antooniozz/Chivato/issues). **No pegues nunca una clave ni el informe:** dicen dónde están tus
secretos.

## Cómo está hecho

- **Sin librerías externas:** un programa que lee tus claves no debería pedirte que te fíes de otros veinte.
- **Las claves no se guardan,** ni cifradas. Se vuelven a leer del archivo solo cuando hacen falta.
- **Rápido sin molestar:** reparte la búsqueda en hasta 4 procesos de baja prioridad que se pueden cancelar al momento.
- **Preparado para archivos con trampa:** ZIP gigantes, archivos dañados o repositorios manipulados no detienen la búsqueda.

| Parte | Herramientas |
| --- | --- |
| Programa | Python, Tkinter, multiproceso |
| Sistema | Windows, PowerShell, Git |
| Datos | Listas públicas de paquetes peligrosos de OSV y OpenSSF |
| Pruebas | unittest, Ruff, GitHub Actions |

Las decisiones de diseño y de qué se protege están en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). Todo el código está comentado en español.

<details>
<summary>Para qué sirve cada archivo</summary>

| Archivo | Para qué |
| --- | --- |
| `scanner.py` | Reparte el trabajo entre procesos y analiza el texto |
| `rules.py` | Qué se busca, cómo se descartan los falsos avisos y cómo se explica |
| `historial.py`, `papelera.py`, `contenido.py` | Git, papelera, comprimidos y documentos |
| `huecos.py` | Navegadores, programas, puertos y ajustes |
| `arreglar.py` | Lo único que borra o cambia tus archivos |
| `freno.py`, `vigilar.py` | Freno en Git y revisión semanal |
| `paquetes.py` | Paquetes y extensiones, y la descarga de la lista |
| `repetidas.py`, `nota.py` | Claves en varios sitios y nota de 0 a 100 |
| `filtraciones.py`, `emergencia.py` | Correo, contraseñas y claves filtrados, y guía para hackeos |
| `ia.py` | Segunda opinión de Claude, sin enseñarle las claves |
| `cebo.py` | Clave cebo |
| `comprobar.py` | Lo único que envía una clave entera por internet, si se lo pides |
| `externos.py` | Dónde están Git y los programas de Windows que se abren |
| `gui.py`, `piezas.py`, `lista.py`, `theme.py`, `report.py`, `store.py` | Ventana y sus piezas, lista de avisos, aspecto, informe y memoria |

</details>

## Pruebas

```powershell
python -m unittest discover tests
```

Son 152 y se pasan solas en GitHub, en Windows, con cada cambio. Usan archivos, claves y listas inventados en carpetas temporales: no usan internet ni
tocan tu papelera, tus archivos o tu configuración.

## Licencia

[MIT](LICENSE): puedes usarlo, modificarlo y compartirlo, también en el trabajo, si mantienes el aviso de autoría.
