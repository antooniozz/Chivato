# Chivato

Delata las contraseñas y claves que se han quedado olvidadas en tu PC, y te explica qué hacer con ellas aunque no
sepas de seguridad.

```powershell
chivato
```

Se abre una ventana pequeña: eliges dónde mirar, pulsas **Comenzar** y ves los avisos ordenados por importancia,
sin esperar a que termine la búsqueda. Recuerda la última vez y te dice qué es nuevo y qué has resuelto.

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
- Documentos que por su nombre parecen listas de contraseñas y copias de bases de datos en Descargas o el Escritorio.

## Privacidad

- Solo lee. No borra ni modifica tus archivos.
- No se conecta a internet.
- Nunca guarda ni muestra una clave, ni siquiera una parte. En `%USERPROFILE%\.chivato` quedan solo rutas, líneas,
  nombres de variables y tipos de aviso.

## Velocidad

- Busca textos fijos antes de usar expresiones regulares, que son mucho más lentas.
- Lee varias carpetas a la vez: 8 en Windows y 16 en Ubuntu (WSL), donde abrir cada archivo cuesta más.
- No abre lo que no puede contener claves legibles, como imágenes, vídeos o programas.

En un PC de desarrollo, 3.585 archivos de código pasaron de 5,5 s a 1,4 s, y 3.521 de Ubuntu de 29,6 s a 5,2 s (con uno
y con 16 hilos). Son medidas con los archivos ya en la memoria del sistema: la primera búsqueda tarda más.

## Lo que no hace todavía

- No mira dentro de PDF, Word, Excel, ZIP ni bases de datos.
- No revisa los commits antiguos de Git.
- No comprueba si una clave sigue activa.
- Se salta los archivos de más de 5 MB (salvo historiales), `AppData` y carpetas de dependencias.
- Puede equivocarse: que no encuentre nada no garantiza que no haya nada.

## Pruebas

```powershell
python -m unittest discover tests
```
