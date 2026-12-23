# Chivato

Delata las contraseñas y claves que se han quedado olvidadas en tu PC, y te explica qué hacer con ellas aunque no
sepas de seguridad.

```powershell
chivato
```

Se abre una ventana pequeña: eliges dónde mirar, pulsas **Comenzar** y ves los avisos ordenados por importancia.
Recuerda el último escaneo y te dice qué es nuevo y qué has resuelto.

![Ventana de Chivato con dos avisos urgentes, tres por revisar y la explicación de uno de ellos](docs/img/resultados.png)

*Captura con avisos y rutas inventados.*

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
