# Guía de Chivato

Aquí está el detalle de cada cosa. Si aún no lo has instalado, empieza por el [README](../README.md).

- [Qué analiza](#qué-analiza)
- [Cómo evita las falsas alarmas](#cómo-evita-las-falsas-alarmas)
- [Lo que sabe de cada clave](#lo-que-sabe-de-cada-clave)
- [Qué puede arreglar](#qué-puede-arreglar)
- [Claves repetidas](#claves-repetidas)
- [Tu nota](#tu-nota)
- [Revisar mis filtraciones](#revisar-mis-filtraciones)
- [Revisar con IA](#revisar-con-ia)
- [Protección automática](#protección-automática)
- [Copiar y exportar](#copiar-y-exportar)
- [Velocidad](#velocidad)
- [De dónde sale la lista](#de-dónde-sale-la-lista)
- [Qué no hace](#qué-no-hace)

## Qué analiza

| Dónde | Qué busca |
| --- | --- |
| **Tus archivos** | Claves de más de 40 servicios, contraseñas en configuración y código, direcciones con la contraseña dentro, claves privadas y SSH sin contraseña, certificados, listas de contraseñas y copias de bases de datos |
| **Tarjetas y cuentas** | Tarjetas (Visa, Mastercard, American Express y Discover), cuentas de banco (IBAN) y correos con su contraseña al lado o, en una nota, hasta tres líneas más abajo |
| **Historial de Git** | Todas las versiones antiguas de cada proyecto y sus submódulos, lo guardado en `stash` y los commits deshechos que Git aún conserva |
| **Papelera** | Lo mismo que en tus archivos, con el nombre y la ruta que tenían antes de borrarlos |
| **Comprimidos y documentos** | Dentro de ZIP, TAR, GZ, Word, Excel, PowerPoint y OpenDocument |
| **Bases de datos** | Las tablas de los archivos SQLite (`.db`, `.sqlite`), que usan muchos programas y proyectos. Las contraseñas que ya están cifradas no cuentan |
| **Terminal** | Historial y transcripciones de PowerShell, historial de Bash, Zsh, Python, Node, MySQL y PostgreSQL, y variables de entorno del usuario |
| **Asistentes de IA** | Conversaciones y copias de Claude Code, Codex, Gemini y OpenCode, y configuración de Claude, Cursor, VS Code, Windsurf, Copilot y Zed, incluidos sus servidores MCP |
| **Navegadores** | Chrome, Edge, Brave, Vivaldi, Opera y Firefox: sesiones abiertas y perfiles olvidados. En los basados en Chromium, también extensiones con acceso a todo o instaladas a mano y modo de depuración activo |
| **Sesiones exportadas** | Grabaciones de tráfico (`.har`), cookies, sesiones de Playwright y contraseñas exportadas de navegadores y gestores |
| **Otros programas** | Contraseñas mal protegidas en DBeaver, FileZilla, WinSCP, Escritorio remoto, mRemoteNG y rclone; claves de GitHub CLI, Google Cloud, NuGet, pip y Composer; sesiones abiertas en Discord, Telegram, Slack, Signal y Steam |
| **Carteras y cuentas** | Frases de recuperación y archivos de carteras de criptomonedas, códigos de recuperación de cuentas y redes wifi exportadas |
| **Windows** | Versión sin actualizaciones de seguridad (en las ediciones Home y Pro), disco sin cifrar, escritorio remoto activado, protecciones apagadas (control de cuentas, SMB 1), portapapeles en la nube, inicio de sesión automático, contraseñas de instalación, carpetas compartidas y servicios abiertos a la red |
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
- **En su sitio:** está donde el programa la guarda, o en un `.env` que Git deja fuera. No hay que hacer nada, solo saberlo.

## Cómo evita las falsas alarmas

Que algo parezca una clave no basta. Antes de avisar, Chivato descarta:

- **Las de relleno**, como `1234567890...` o `abc123abc123`.
- **Las imposibles.** Muchas claves de GitHub acaban en un número de control: si no cuadra, GitHub nunca la ha creado.
- **Las que son públicas**, como las de los manuales, las de los simuladores de Azure y Supabase o las que un servicio hace para ir a la vista.
- **Las referencias** a un gestor de claves, a una variable o a un archivo.
- **Los textos de una web**, como «Recuperar contraseña», y las huellas de archivos.
- **Los números que no son de una tarjeta.** Tiene que cuadrar el número de control y hablarse de tarjetas cerca, o estar escrito en grupos de cuatro
  en un documento. Las tarjetas de prueba de los bancos no cuentan.
- **Lo que va detrás de un correo y no parece una contraseña**, como un teléfono, una dirección o un archivo.
- **Las páginas web guardadas.** Sus claves de Google y sus variables ya las ve cualquiera que entre en esa web. Si llevan una clave de otro
  servicio, sí avisa.
- **Los `.bak` que no son una base de datos**, como la copia de un plano de AutoCAD, y los libros del tipo «10 claves para invertir».
- **Las contraseñas de fábrica de Docker**, como `postgres` en un `docker-compose.yml`.

Dentro de una carpeta de pruebas, una clave privada sale como «por revisar» y no como urgente.

Si aun así se equivoca, abre el aviso y elige:

| Botón | Qué hace |
| --- | --- |
| **Está bien, no avisar** | Descarta ese aviso. Si en el mismo archivo aparecen más claves, vuelve a salir |
| **Descartar parecidos** | Descarta los de ese tipo, o todo lo que no sea urgente, en la carpeta del archivo o en su proyecto |

Con **Descartar parecidos** tampoco verás los avisos nuevos de ese tipo en esa carpeta, aunque la clave sea de verdad. Sí te avisa
si sale algo más grave, si la clave está en el historial de Git o si un proyecto puede ejecutar algo en tu PC.
No se puede usar con el disco entero, tu carpeta personal, Descargas, el Escritorio ni la nube. **Ver descartados** lo recupera todo.

De una tarjeta o una cuenta solo enseña los cuatro últimos números, como en los recibos, y nunca las consulta en internet. Una tarjeta sale como
urgente si lleva cerca su código de seguridad o su PIN. Si un correo y su contraseña están a más de tres líneas, o la contraseña son solo letras y no
pone al lado qué es, puede que no los relacione.

## Lo que sabe de cada clave

Al abrir un aviso, debajo del principio de la clave sale lo que Chivato ha podido averiguar sin conectarse a internet:

- **De qué servicio es** y qué podría hacer quien la tenga.
- **Si caduca.** Algunos tokens llevan la fecha escrita dentro.
- **Cuándo se cambió el archivo** por última vez. Una clave de hace tres años seguramente ya no la usas.
- **Si está subida.** En un proyecto de Git mira si la clave está en la copia de internet, por ejemplo en GitHub, tal como estaba la última vez que
  subiste o descargaste algo. Si está subida, hay que anularla: borrarla ya no basta.

## Qué puede arreglar

Los arreglos van de uno en uno y siempre te pregunta antes:

| Botón | Qué hace |
| --- | --- |
| **Borrar archivo** | Lo borra para siempre, junto con las copias de ese archivo que haya en la papelera |
| **Borrar registros** | Borra solo los registros de un programa que tienen claves |
| **Tapar la clave** | Cambia la clave por asteriscos en el historial de la terminal o en una conversación con una IA, sin tocar lo demás |
| **Cerrar mis sesiones** | Borra las cookies del navegador, sin perder marcadores ni contraseñas |
| **Borrar perfil** | Manda a la papelera un perfil de navegador olvidado |
| **Ver la línea** | Enseña el trozo del archivo con la línea marcada y las claves tapadas. Desde ahí se abre en VS Code o Notepad++, justo en esa línea, o en el Bloc de notas |
| **Anular en…** | Abre la página del servicio donde se anula la clave |
| **Ver la denuncia** | Abre la ficha pública del paquete malicioso |
| **¿Sigue activa?** | Pregunta a GitHub, GitLab, Slack, OpenAI, Anthropic, Groq, Hugging Face, Stripe, SendGrid, npm o DigitalOcean si la clave aún funciona |

Al abrir un archivo en tu editor la clave se ve entera. Si tiene extensiones de IA, puede que también lo lean ellas.

Justo antes de tocar un archivo lo vuelve a leer, por si ha cambiado desde la búsqueda. Si la clave ya no está, lo deja como estaba. Para el código y
las claves que están en su sitio no ofrece la opción de borrar.

Y recuerda que borrar no anula la clave. Si ha estado a la vista, anúlala en su servicio y crea otra.

## Claves repetidas

Es habitual tener la misma clave copiada en varios archivos. En ese caso sale un solo aviso con los demás sitios enlazados: los archivos se
arreglan de uno en uno, pero la clave solo hay que anularla una vez.

Para saber que dos claves son iguales sin guardarlas, cada búsqueda les pone un sello al azar que se tira al terminar. En la memoria queda qué avisos
van juntos y nada más.

## Tu nota

Va de 0 a 100. Los avisos urgentes quitan hasta 70 puntos y los que hay que revisar, hasta 30. Los primeros pesan más que los siguientes, para que
la nota se mueva aunque tengas muchos.

Sube en cuanto arreglas algo, y también si descartas un aviso, porque le estás diciendo que está bien. Guarda las últimas 60 búsquedas para que veas la
evolución. Cuando mejoran los filtros no compara con la vez anterior, porque no sería justo.

Tómala como un resumen de lo que Chivato ha visto. Un 100 no garantiza que estés a salvo.

## Revisar mis filtraciones

Sirve para saber si tus datos han salido en alguna filtración conocida. Solo se conecta cuando pulsas el botón:

| Qué buscas | Quién responde | Qué sale de tu PC |
| --- | --- | --- |
| Tu correo | [XposedOrNot](https://xposedornot.com) | El correo |
| Una contraseña que escribes | [Have I Been Pwned](https://haveibeenpwned.com/Passwords) | 5 caracteres de su huella, que comparten miles de contraseñas |
| Las contraseñas de tus avisos, hasta 100 a la vez | Have I Been Pwned | Lo mismo, por cada una |
| Las claves de programas de tus avisos, hasta 100 a la vez | [GitGuardian](https://www.gitguardian.com/hasmysecretleaked), que vigila lo que se publica en GitHub | Su huella |

No se guarda lo que escribes ni lo que contestan.

A GitGuardian solo se envían claves largas y al azar, porque de su huella no se puede sacar la clave. Si una parece pensada por una persona, no va, y
las frases de carteras tampoco. Cuando la clave está publicada y GitGuardian dice dónde, sale el enlace.

Los dos servicios tienen límites: XposedOrNot permite 25 búsquedas por hora y es gratis para uso personal, y GitGuardian pone un tope diario. Si no
aparece nada es buena señal, pero hay filtraciones que nadie ha publicado.

En la misma pantalla está la **guía para hackeos**, para cuando ya ha pasado algo y cuesta pensar con calma. Es una lista en orden: desconectar el PC,
proteger el correo, llamar al banco y así hasta poner la denuncia. Añade un paso por cada servicio del que haya encontrado claves y recuerda por dónde
vas. Los teléfonos y organismos son los de España.

## Revisar con IA

<img src="img/ia.png" width="300" alt="Opinión de Claude: por dónde empezar y qué hacer con cada aviso">

Claude repasa los avisos y te dice cuáles hay que arreglar, cuáles parecen falsa alarma y por dónde empezar. Usa el programa Claude Code y la sesión
que ya tengas abierta en el PC. Si te falta algo, la pantalla te explica cómo ponerlo.

Lo que recibe es una ficha de cada aviso con el tipo, la ruta, el nombre de la variable y cómo es la clave por fuera, por ejemplo «larga, parece hecha
al azar». La clave no va, ni tampoco ninguna línea de tus archivos. Antes de enviar la ficha se tapa cualquier clave conocida que se hubiera colado, por
ejemplo en el nombre de un archivo.

Además se abre en una carpeta vacía y sin herramientas, así que no puede leer tu PC ni ejecutar nada, y lleva la orden de no pedir las claves ni intentar
adivinarlas. Con **Ver lo que se envía** puedes leer el texto completo antes de mandarlo.

Ten en cuenta que las rutas y los nombres de tus archivos sí llegan a Anthropic, con tu nombre de usuario tapado. Mira hasta 40 avisos cada vez y gasta un
poco de tu límite de uso. Puede equivocarse, por eso Chivato no cambia ni descarta nada por su cuenta.

## Protección automática

Viene apagada. Se activa y se quita desde la pantalla del mismo nombre, y tiene tres partes.

### Revisión semanal

Los lunes a las 12:00, o cuando vuelvas a encender el PC, busca en los mismos sitios que la última vez. Si no hay nada nuevo ni te enteras. Si lo hay,
sale un aviso pequeño que no te quita el teclado y que espera si estás con un juego o una presentación.

![Aviso pequeño en la esquina con dos botones: ver los avisos o ahora no](img/aviso.png)

### Freno en Git

Cada vez que haces `git commit` mira lo que va a entrar. Si hay una clave nueva para el guardado y te dice en qué archivo y línea está, sin enseñarla:

```text
Chivato ha parado este guardado: parece que lleva claves.

  src/config.py, línea 12: Token de acceso
```

Si la clave es inventada, escribe `chivato: permitir` en un comentario de esa línea. Para saltártelo una sola vez, usa `git commit --no-verify`.

Convive con los controles que ya tenga cada proyecto y no cambia nada dentro de ellos. Tarda unas dos o tres décimas de segundo. Si Chivato falla o lo
has borrado, el guardado sigue adelante: es una ayuda, y no puede impedirte trabajar.

También mira lo que vas a subir con `git push`, que es la última oportunidad antes de que una clave salga de tu PC. Revisa todos los guardados que aún no
están en internet, porque una clave que ya quitaste del archivo sigue en los anteriores y se sube con ellos:

```text
Chivato ha parado esta subida: parece que lleva claves. No se ha subido nada.

  src/config.py, línea 12: Token de acceso, en el guardado 3f2a1bc del 12/01/2027 (ya la quitaste, pero sigue en el historial)
```

Las claves que ya estaban en internet no la paran: para esas está la búsqueda. Para saltártelo una sola vez, usa `git push --no-verify`. Si un proyecto es
tan grande que no le da tiempo a mirarlo entero en minuto y medio, lo deja subir y te avisa.

Si activaste el freno con la 0.3.1 o una anterior, solo mira al guardar. En la pantalla verás el botón **Completar**.

### Clave cebo

Es una clave falsa de Amazon metida en un archivo que parece olvidado. Si alguien la copia y la usa, te llega un correo.

<img src="img/cebo.png" width="300" alt="Tres pasos para preparar una clave falsa">

La creas tú en [Canarytokens](https://docs.canarytokens.org/guide/aws-keys-token), un servicio gratuito de otra empresa, que es quien vigila y te
escribe. Chivato no se conecta ni ve tu correo. Lo que hace es dejar la clave en un archivo nuevo, no contarla como aviso y decirte si alguien ha cambiado
ese archivo o lo ha quitado.

Solo salta si usan la clave. Si alguien copia el archivo y no la prueba, no te enterarás.

## Copiar y exportar

Si tienes muchos avisos, encima de la lista sale **Buscar**: escribe parte de un archivo, una carpeta, un servicio o un tipo de aviso.

Puedes seleccionar con el ratón cualquier texto de la ventana. También hay un informe que se abre en el navegador y un JSON con la gravedad, el motivo
y la guía de cada aviso.

## Velocidad

La búsqueda va en procesos aparte, de 1 a 4 según el PC, con la prioridad más baja. Así no frena la ventana ni lo que estés haciendo.

Lo que más ha acelerado es buscar textos fijos antes de usar expresiones regulares, que son mucho más lentas. También ayuda que la segunda vez se salte los
archivos y las versiones de Git que estaban limpios y no han cambiado. En Ubuntu usa el Git de Ubuntu: con eso, leer el historial de un proyecto de 766
versiones pasó de 28 a 3 segundos.

| En un PC de desarrollo | Primera versión | Ahora |
| --- | --- | --- |
| 2.294 archivos de código | 10 s | 1,5 s |
| 46 MB en 12 archivos grandes | 17 s | 3,9 s |

Las dos versiones se midieron a la vez, con el PC ocupado en otras cosas y los archivos ya en la memoria del sistema. La primera búsqueda de un PC
entero tarda más, sobre todo si tienes muchos proyectos con historial.

## De dónde sale la lista

Los paquetes salen de [OSV](https://osv.dev), que reúne las denuncias de [OpenSSF](https://github.com/ossf/malicious-packages). Las extensiones, de las
listas de Microsoft y [Open VSX](https://github.com/open-vsx/publish-extensions). A veces se equivocan y retiran una denuncia, por eso estos avisos salen
como «Por revisar». Conviene actualizar la lista una vez al mes.

## Qué no hace

No es un antivirus. No mira lo que hacen los programas ni sabe si alguien ha copiado ya una clave. De los paquetes y extensiones compara el nombre y la
versión con las denuncias públicas, así que se le escapan los maliciosos que nadie ha denunciado. Tampoco los desinstala, ni busca los que tienen fallos
de seguridad sin ser maliciosos.

Hay archivos que no abre:

- PDF, imágenes, RAR, 7z, comprimidos con contraseña, bases de datos que no sean SQLite y documentos antiguos de Office (`.doc`, `.xls`).
- Archivos de más de 5 MB, comprimidos de más de 60 MB, bases de datos de más de 200 MB y, en Git, versiones de más de 2 MB.
- Los que solo están en la nube, para no descargarlos.
- Los dañados. Los cuenta como «sin mirar» y sigue.

De una base de datos en uso puede no ver lo último que se ha guardado, porque para eso tendría que escribir al lado. Tampoco ofrece borrarla:
perderías todo lo demás.

En `AppData`, `Program Files`, `Windows` y las carpetas de dependencias como `node_modules` solo mira los sitios concretos de la primera tabla. Las
contraseñas y las cookies de tu navegador no las abre: comprueba si existen, cuándo se usaron y qué extensiones hay.

En el código de pruebas no avisa de contraseñas genéricas, porque casi siempre son inventadas. Si tienen el formato de un servicio, sí.

De Git no revisa los mensajes de los commits ni los repositorios que no estén en tu PC, y los servicios en la nube quedan fuera. Tampoco limpia el
historial: reescribirlo afecta a todo el equipo, así que te explica cómo se hace. Con las extensiones, los puertos y los ajustes pasa algo parecido. Te
dice dónde se cambian y a veces te abre esa página de Windows, pero no los toca.

El freno necesita una versión reciente de Git. No cubre el Git de Ubuntu, los archivos de más de 2 MB, las claves que ya estaban en internet ni lo que se
sube desde la web de GitHub. La revisión semanal no empieza si el portátil va con batería, y si Ubuntu está apagado no lo enciende.
