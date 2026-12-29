# Chivato

[![Pruebas](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml/badge.svg)](https://github.com/antooniozz/Chivato/actions/workflows/pruebas.yml)
![Python 3.12 o superior](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Windows 10 y 11](https://img.shields.io/badge/Windows-10%20y%2011-0078D4)
![Sin dependencias](https://img.shields.io/badge/dependencias-0-1a6b45)

*A Windows desktop app that finds leaked passwords and API keys on your PC, explains them in plain Spanish and helps you fix them. Pure Python, no
dependencies.*

Delata las contraseñas y claves que se han quedado olvidadas en tu PC, te explica qué son y te ayuda a arreglarlo,
aunque no sepas nada de seguridad.

```powershell
chivato
```

Se abre una ventana pequeña: eliges dónde mirar, pulsas **Comenzar** y ves los avisos por importancia y tipo, sin
esperar a que termine la búsqueda. Recuerda la última vez y te dice qué es nuevo y qué has resuelto.

<p align="center"><img src="docs/img/inicio.png" width="360" alt="Pantalla inicial con el pájaro, el resumen de la última búsqueda y el botón Comenzar"></p>

| Mientras busca | Los avisos | Qué hacer |
| --- | --- | --- |
| ![Búsqueda en marcha con los últimos avisos encontrados](docs/img/buscando.png) | ![Avisos separados por gravedad y agrupados por tipo en acordeones](docs/img/resultados.png) | ![Un aviso con el principio de la clave, la explicación y los botones para arreglarlo](docs/img/detalle.png) |

| Tu nota | Mis filtraciones | Guía para hackeos |
| --- | --- | --- |
| ![Nota de 84 sobre 100, con la evolución de las últimas búsquedas y lo que quita puntos](docs/img/nota.png) | ![Formulario para buscar el correo y comprobar contraseñas](docs/img/filtraciones.png) | ![Plan ordenado con casillas para marcar lo que se va haciendo](docs/img/robo.png) |

*Capturas con avisos y rutas inventados.*

## Por qué

Los buscadores de claves suelen estar hechos para expertos: se usan por comandos y devuelven una lista técnica. Chivato
junta en una sola pasada lo que normalmente piden varias herramientas (archivos, historial de Git, terminal, navegador,
asistentes de IA y ajustes del sistema) y lo cuenta en español claro, con pasos y botones.

## Instalar

Funciona en Windows 10 y 11. Necesita Python 3.12 o superior y no usa ninguna librería externa. Para leer el historial
de los proyectos hace falta tener Git; sin él, el resto funciona igual y Chivato te avisa.

```powershell
git clone https://github.com/antooniozz/Chivato.git
cd Chivato
.\instalar.ps1
```

El instalador solo añade la carpeta `bin` a tu PATH; `.\instalar.ps1 -Quitar` lo deshace y quita la protección automática.

## Qué analiza

| Dónde | Qué busca |
| --- | --- |
| **Tus archivos** | Claves de más de 40 servicios, contraseñas en configuración y código, direcciones con la contraseña dentro, claves privadas y SSH sin contraseña, certificados, listas de contraseñas y copias de bases de datos |
| **Historial de Git** | Todas las versiones antiguas de cada proyecto y sus submódulos, lo guardado en `stash` y los commits deshechos que Git aún conserva |
| **Papelera** | Lo mismo que en tus archivos, con el nombre y la ruta que tenían antes de borrarlos |
| **Comprimidos y documentos** | Dentro de ZIP, TAR, GZ, Word, Excel, PowerPoint y OpenDocument |
| **Terminal** | Historial y transcripciones de PowerShell, historial de Bash, Zsh, Python, Node, MySQL y PostgreSQL, y variables de entorno del usuario |
| **Asistentes de IA** | Conversaciones y copias de Claude Code, Codex y Gemini, y configuración de Claude, Cursor, VS Code, Windsurf, Copilot y Zed, incluidos sus servidores MCP |
| **Navegadores** | Chrome, Edge, Brave, Vivaldi, Opera y Firefox: sesiones abiertas y perfiles olvidados. En los basados en Chromium, también extensiones con acceso a todo o instaladas a mano y modo de depuración activo |
| **Sesiones exportadas** | Grabaciones de tráfico (`.har`), cookies, sesiones de Playwright y contraseñas exportadas de navegadores y gestores |
| **Otros programas** | Contraseñas mal protegidas en DBeaver, FileZilla, WinSCP, Escritorio remoto, mRemoteNG y rclone; claves de GitHub CLI, Google Cloud, NuGet, pip y Composer; sesiones abiertas en Discord, Telegram, Slack, Signal y Steam |
| **Carteras y cuentas** | Frases de recuperación y archivos de carteras de criptomonedas, códigos de recuperación de cuentas y redes wifi exportadas |
| **Windows** | Disco sin cifrar, escritorio remoto activado, protecciones apagadas (control de cuentas, SMB 1), portapapeles en la nube, inicio de sesión automático, contraseñas de instalación, carpetas compartidas y servicios abiertos a la red |
| **Paquetes y extensiones** | Paquetes de npm y Python (los que pide cada proyecto y los instalados) y extensiones de VS Code, Cursor, Windsurf o Antigravity denunciados como maliciosos. Necesita descargar antes la lista |
| **Arranques automáticos** | Proyectos que ejecutan un comando solo con abrirlos en VS Code, Claude Code o Gemini, un truco de los gusanos de npm de 2026 |
| **Ajustes peligrosos** | Git, SSH, npm o curl configurados para no comprobar el servidor o guardar claves sin cifrar |
| **Ubuntu (WSL)** | Las carpetas personales de cada distribución, con sus proyectos |

<details>
<summary>Servicios que reconoce por el formato de la clave</summary>

AWS, Google Cloud y OAuth, Azure Storage, DigitalOcean, Databricks, Heroku, Netlify, Supabase, PlanetScale, Terraform,
Pulumi, HashiCorp Vault, Doppler, Tailscale, GitHub, GitLab, Slack, Discord, Telegram, Stripe, Square, Shopify, OpenAI,
Anthropic, OpenRouter, Groq, xAI, Perplexity, Replicate, Hugging Face, npm, PyPI, RubyGems, Docker, Atlassian, Notion,
Linear, Figma, Postman, Airtable, Grafana, New Relic, Sentry, SendGrid, Brevo, 1Password, age y JWT.

Las claves de otros servicios también aparecen si están junto a un nombre como `password`, `token`, `secret` o `api_key`.

</details>

Cada aviso cae en uno de estos grupos:

- **Urgente:** una clave real en un sitio donde no debería estar.
- **Por revisar:** parece una clave, pero conviene que lo confirmes tú.
- **En su sitio:** está donde el programa la guarda. No hay que hacer nada, solo saberlo.

## Qué puede arreglar

Siempre aviso por aviso y después de confirmarlo:

| Botón | Qué hace |
| --- | --- |
| **Borrar archivo** | Lo borra para siempre, junto con las copias de ese archivo que haya en la papelera |
| **Borrar registros** | Borra solo los registros de un programa que tienen claves |
| **Tapar la clave** | Cambia la clave por asteriscos en el historial de la terminal o en una conversación con una IA, sin tocar lo demás |
| **Cerrar mis sesiones** | Borra las cookies del navegador, sin perder marcadores ni contraseñas |
| **Borrar perfil** | Manda a la papelera un perfil de navegador olvidado |
| **Anular en…** | Abre la página del servicio donde se anula la clave |
| **Ver la denuncia** | Abre la ficha pública del paquete malicioso |
| **¿Sigue activa?** | Pregunta a GitHub, GitLab, Slack, OpenAI, Anthropic, Groq, Hugging Face, Stripe, SendGrid, npm o DigitalOcean si la clave aún funciona |

Antes de tocar un archivo, Chivato lo lee otra vez: si la clave ya no está, no hace nada. No ofrece borrar código ni las
claves que están en su sitio.

**Borrar no anula.** Si una clave ha estado a la vista, lo único seguro es anularla en su servicio y crear otra.

## Claves repetidas

Si la misma clave está en varios archivos, sale un solo aviso con los demás sitios enlazados. Se arreglan de uno en uno, pero la clave
se anula una sola vez. Para saber que dos claves son iguales, cada búsqueda las marca con un sello al azar que se tira al terminar: en
la memoria solo queda qué avisos van juntos.

## Tu nota

De 0 a 100, según los avisos que tengas. Los urgentes quitan hasta 70 puntos y los que hay que revisar, hasta 30. Los primeros pesan
más que los siguientes, así que la nota se mueve aunque haya muchos. Guarda las últimas 60 búsquedas para enseñarte la evolución, y sube en
cuanto arreglas algo. Descartar un aviso también la sube, porque dices que está bien.

Es un resumen de lo que ve Chivato, no una garantía. Tras una mejora de sus filtros no compara con la vez anterior.

## Revisar mis filtraciones

Dice si tus datos están en filtraciones conocidas. Solo se conecta cuando pulsas el botón:

| Qué buscas | Quién responde | Qué sale de tu PC |
| --- | --- | --- |
| Tu correo | [XposedOrNot](https://xposedornot.com) | El correo |
| Una contraseña que escribes | [Have I Been Pwned](https://haveibeenpwned.com/Passwords) | 5 caracteres de su huella, que comparten miles de contraseñas |
| Las contraseñas de tus avisos, hasta 100 a la vez | Have I Been Pwned | Lo mismo, por cada una |
| Las claves de programas de tus avisos, hasta 100 a la vez | [GitGuardian](https://www.gitguardian.com/hasmysecretleaked), que vigila lo que se publica en GitHub | Su huella |

- Ni lo que escribes ni los resultados se guardan.
- A GitGuardian solo van claves largas y al azar, de cuya huella no se puede sacar la clave. Si una se parece a una contraseña pensada por una
  persona, no se envía. Tampoco las frases de carteras. Si la clave está publicada, se enlaza el sitio cuando GitGuardian lo dice.
- GitGuardian pone un límite de consultas al día. **¿Sigue activa?** te dice además si la clave aún funciona.
- Si no aparece nada, no es una garantía: hay filtraciones que nadie ha publicado.
- XposedOrNot es gratis para uso personal y permite 25 búsquedas por hora.

**Guía para hackeos.** Un plan ordenado para cuando los nervios no dejan pensar: desconectar, proteger el correo, llamar al banco, anular claves, cerrar
sesiones, limpiar el PC y denunciar. Añade un paso por cada servicio del que haya encontrado claves, con su enlace, y recuerda por
dónde vas. Los teléfonos y organismos son los de España.

## Revisar con IA

<img src="docs/img/ia.png" width="300" alt="Opinión de Claude: por dónde empezar y qué hacer con cada aviso">

Claude da una segunda opinión: qué avisos hay que arreglar, cuáles parecen falsa alarma, cuáles están bien donde están y por dónde empezar.
Usa el programa Claude Code y la sesión que ya tengas en el PC. Si falta alguno de los dos, la pantalla explica cómo ponerlo.

**Claude no ve ninguna clave:**

- Recibe una ficha por aviso: tipo, ruta, nombre de la variable y cómo es la clave por fuera («larga, parece hecha al azar»). No va ninguna
  línea de tus archivos, y antes de enviarla se tapa cualquier clave conocida que se hubiera colado, por ejemplo en el nombre de un archivo.
- Se abre sin herramientas, en una carpeta vacía: no puede leer tu PC ni ejecutar nada.
- Lleva la orden de no pedir las claves ni intentar adivinarlas.
- **Ver lo que se envía** enseña el texto completo antes de mandarlo.

Las rutas y los nombres de tus archivos sí llegan a Anthropic, con tu nombre de usuario tapado. Gasta un poco de tu límite de uso y mira
hasta 40 avisos cada vez. Es una opinión y puede fallar: Chivato no cambia ni descarta nada por ella.

## Protección automática

Está apagada hasta que la actives en **Protección automática**, y se quita desde el mismo sitio.

**Revisión semanal.** Los lunes a las 12:00, o cuando vuelvas a encender el PC, busca en los mismos sitios que la última vez.
Solo avisa si hay algo nuevo, sin quitarte el teclado y sin salir encima de un juego o una presentación.

![Aviso pequeño en la esquina con dos botones: ver los avisos o ahora no](docs/img/aviso.png)

**Freno en Git.** Antes de cada guardado (`git commit`) mira lo que va a entrar. Si hay una clave nueva, lo para y dice el archivo
y la línea, sin enseñarla:

```text
Chivato ha parado este guardado: parece que lleva claves.

  src/config.py, línea 12: Token de acceso
```

- Si la clave es inventada, escribe `chivato: permitir` en un comentario de esa línea. Para saltártelo una vez: `git commit --no-verify`.
- Funciona a la vez que los controles propios de cada proyecto y no cambia nada dentro de ellos.
- Si Chivato falla o ya no está, el guardado sigue adelante.
- Añade unas dos o tres décimas de segundo a un guardado normal.

**Clave cebo.** Una clave falsa de Amazon en un archivo que parece olvidado. Si alguien la copia y la usa, te llega un correo.

<img src="docs/img/cebo.png" width="300" alt="Tres pasos para preparar una clave falsa">

- La creas tú en [Canarytokens](https://docs.canarytokens.org/guide/aws-keys-token), un servicio gratuito de otra empresa, que es quien
  vigila y te escribe. Chivato no se conecta ni ve tu correo.
- Chivato la coloca sin tocar ningún archivo tuyo, no la cuenta como aviso y te dice si el archivo ha cambiado o ya no está.
- Solo avisa si usan la clave: si alguien copia el archivo y no la prueba, no te enteras.

## Qué no hace

- **No lee** PDF, imágenes, RAR, 7z, comprimidos con contraseña, bases de datos (SQLite incluida) ni documentos antiguos de Office (`.doc`, `.xls`).
- **No entra** en `AppData`, `Program Files`, `Windows` ni en carpetas de dependencias como `node_modules`, salvo los sitios
  concretos de la tabla de arriba.
- **Se salta** los archivos de más de 5 MB, los comprimidos de más de 60 MB y, en Git, las versiones de más de 2 MB. También
  los que solo están en la nube, para no descargarlos.
- **No avisa** de contraseñas genéricas dentro del código de pruebas, porque casi siempre son inventadas. Las claves con el
  formato de un servicio sí salen.
- **No abre** las contraseñas ni las cookies de tu navegador. Mira si existen, cuándo se usaron y qué extensiones hay.
- **No limpia el historial de Git.** Reescribirlo afecta a todo el equipo, así que te explica cómo hacerlo.
- **No quita extensiones, puertos ni ajustes** por su cuenta: te dice dónde se cambian y, en algunos, abre esa página de Windows.
- **No revisa** los mensajes de los commits, los repositorios que no están en tu PC ni los servicios en la nube.
- **No es un antivirus:** no analiza lo que hacen los programas ni sabe si alguien ha copiado ya una clave. De los paquetes y
  extensiones solo compara nombre y versión con las denuncias públicas, así que no ve los maliciosos que nadie ha denunciado.
- **El freno no cubre** el Git de Ubuntu, los archivos de más de 2 MB ni las claves que ya estaban guardadas. Necesita una versión
  reciente de Git.
- **La revisión semanal** no empieza si el portátil va con batería ni enciende Ubuntu si está apagado.
- **No desinstala** paquetes ni extensiones, ni busca los que tienen fallos de seguridad sin ser maliciosos.
- **Archivos dañados:** los salta y los cuenta como «sin mirar».
- **Puede equivocarse.** Que no encuentre nada no garantiza que no haya nada, y algún aviso puede ser un ejemplo.

## Privacidad

- **No usa internet para buscar.** Solo se conecta si pulsas uno de estos botones:
  - **¿Sigue activa?** envía esa clave únicamente a la web oficial de su servicio.
  - **Descargar la lista** baja las denuncias públicas (unos 250 MB, que se quedan en unos 25). La comparación se hace en tu PC:
    nadie se entera de qué tienes instalado.
  - **Buscar** y **Comprobar**, en «Revisar mis filtraciones», como se explica en su apartado.
  - **Analizar**, en «Revisar con IA», envía a Claude la ficha de los avisos, sin claves.
- **Anular en…** abre tu navegador sin enviar la clave.
- **Nunca guarda una clave** ni la incluye en el informe o el JSON. Al abrir un aviso enseña solo unos pocos caracteres para
  que la reconozcas, y únicamente en pantalla.
- **Qué recuerda:** en `%USERPROFILE%\.chivato` quedan rutas, líneas, nombres de variables, tipos de aviso y huellas de los
  archivos ya revisados. También tus notas anteriores, lo que opinó Claude, los pasos del plan y dónde está el cebo, sin la clave.
  No compartas esa carpeta, el informe ni el JSON: dicen dónde están tus claves.
- **No se fía de los proyectos que lee.** Un repositorio ajeno puede traer trampas en su configuración, así que Chivato no
  usa órdenes de Git que ejecuten programas externos.

## Copiar y exportar

Todo el texto se puede seleccionar con el ratón. El informe se abre en tu navegador, y el JSON incluye la gravedad, el
motivo y la guía de cada aviso.

## Velocidad

- Busca en procesos aparte (de 1 a 4, según el PC) con la prioridad más baja, para no frenar la ventana ni tus programas.
- Busca textos fijos antes de usar expresiones regulares, que son mucho más lentas.
- La siguiente vez no vuelve a leer los archivos ni las versiones de Git que estaban limpios y no han cambiado.
- En Ubuntu usa el Git de Ubuntu: leer el historial de un proyecto de 766 versiones pasó de 28 a 3 segundos.

| En un PC de desarrollo | Primera versión | Ahora |
| --- | --- | --- |
| 2.294 archivos de código | 10 s | 1,5 s |
| 46 MB en 12 archivos grandes | 17 s | 3,9 s |

Medido a la vez, con el PC ocupado en otras cosas y los archivos ya en la memoria del sistema. La primera búsqueda de un PC
entero tarda más, sobre todo si hay muchos proyectos con historial.

## De dónde sale la lista

[OSV](https://osv.dev) reúne las denuncias de paquetes de [OpenSSF](https://github.com/ossf/malicious-packages); las extensiones
salen de las listas de Microsoft y [Open VSX](https://github.com/open-vsx/publish-extensions). A veces se equivocan y retiran una
denuncia, por eso estos avisos salen como «Por revisar». Conviene actualizar la lista una vez al mes.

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

Las decisiones de diseño y de qué se protege están en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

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
| `gui.py`, `lista.py`, `theme.py`, `report.py`, `store.py` | Ventana, acordeones, aspecto, informe y memoria |

## Pruebas

```powershell
python -m unittest discover tests
```

Son 148 y se pasan solas en GitHub, en Windows, con cada cambio. Usan archivos, claves y listas inventados en carpetas temporales. No usan internet ni tocan tu papelera o tus archivos.

## Licencia

[MIT](LICENSE): puedes usarlo, modificarlo y compartirlo, también en el trabajo, si mantienes el aviso de autoría.
