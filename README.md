# Chivato

Delata las contraseñas y claves que se han quedado olvidadas en tu PC, y te explica qué hacer con ellas aunque no
sepas de seguridad.

```powershell
chivato
```

Se abre una ventana pequeña: eliges dónde mirar, pulsas **Comenzar** y ves los avisos ordenados por importancia,
sin esperar a que termine la búsqueda. Recuerda la última vez y te dice qué es nuevo y qué has resuelto.

Todo el texto se puede seleccionar con el ratón y copiar. También puedes abrir un informe o guardar los avisos en JSON,
con la gravedad, el motivo y la guía de cada uno, y nunca la clave.

| Mientras busca | Los avisos | Qué hacer |
| --- | --- | --- |
| ![Búsqueda en marcha con los últimos avisos encontrados](docs/img/buscando.png) | ![Lista de avisos separada en urgentes, por revisar y en su sitio](docs/img/resultados.png) | ![Explicación de un aviso con los pasos para arreglarlo](docs/img/detalle.png) |

*Capturas con avisos y rutas inventados.*

## Instalar

Necesita Python 3.12 o superior. No usa ninguna librería externa. El instalador solo añade la carpeta
`bin` a tu PATH; `.\instalar.ps1 -Quitar` lo deshace.

```powershell
cd C:\ruta\a\Chivato
.\instalar.ps1
```

## Qué busca

- Claves de servicios: AWS, Google, Azure Storage, GitHub, GitLab, Slack, Stripe, OpenAI, Anthropic, npm y otros.
- Claves privadas, certificados (`.pfx`, `.p12`, `.jks`, `.ppk`) y direcciones con la contraseña dentro.
- Contraseñas en archivos de configuración, código, historiales de terminal y variables de entorno del usuario.
- Sesiones abiertas en Chrome, Edge, Brave y Firefox, perfiles olvidados y extensiones con acceso a todo.
- Navegadores abiertos en modo depuración, por donde otro programa puede copiar tus sesiones.
- Grabaciones de tráfico (`.har`), cookies y contraseñas exportadas desde el navegador.
- Contraseñas en conversaciones guardadas de asistentes de IA y en la configuración de DBeaver, FileZilla o WinSCP.
- Claves SSH sin contraseña, inicio de sesión automático de Windows, carpetas compartidas y bases de datos abiertas a la red.
- Documentos que por su nombre parecen listas de contraseñas y copias de bases de datos en Descargas o el Escritorio.

## Privacidad

- Solo lee. No borra ni modifica tus archivos.
- No abre las contraseñas ni las cookies del navegador: solo mira si existen y cuándo se usaron.
- No se conecta a internet.
- Nunca guarda una clave ni la incluye en el informe o el JSON. Al abrir un aviso enseña solo unos pocos
  caracteres para que la reconozcas, y únicamente en pantalla. En `%USERPROFILE%\.chivato` quedan solo rutas, líneas,
  nombres de variables, tipos de aviso y huellas de los archivos ya revisados.

## Velocidad

- Busca textos fijos antes de usar expresiones regulares, que son mucho más lentas.
- Busca en procesos aparte (de 1 a 4, según el PC) con la prioridad más baja, para no frenar la ventana ni tus programas.
- La siguiente vez no vuelve a leer los archivos que estaban limpios y no han cambiado.
- No abre lo que no puede contener claves legibles, como imágenes, vídeos o programas.

| En un PC de desarrollo | Primera versión | Ahora |
| --- | --- | --- |
| 3.585 archivos de código | 5,5 s | 0,7 s |
| 3.521 archivos en Ubuntu (WSL) | 29,6 s | 4,9 s |

Con 46 MB en archivos grandes, el peor parón de la ventana bajó de 119 a 19 ms. Son medidas con los archivos ya en la
memoria del sistema: la primera búsqueda tarda más.

## Lo que no hace todavía

- No mira dentro de PDF, Word, Excel, ZIP ni bases de datos.
- No revisa los commits antiguos de Git.
- No comprueba si una clave sigue activa.
- Se salta los archivos de más de 5 MB (salvo historiales), casi todo `AppData` y las carpetas de dependencias.
- Puede equivocarse: que no encuentre nada no garantiza que no haya nada.

## Pruebas

```powershell
python -m unittest discover tests
```
