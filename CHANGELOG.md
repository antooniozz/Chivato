# Cambios

Qué cambia en cada versión de Chivato. Los números siguen [SemVer](https://semver.org/lang/es/): el primero cambia si algo deja de ser compatible,
el segundo si hay novedades y el tercero si solo hay arreglos.

## [Sin publicar]

## [0.4.0] - 2027-01-02

### Nuevo

- **El freno también mira al subir:** para el `git push` si alguno de los guardados que van a salir lleva una clave, aunque ya la hayas quitado del
  archivo. Si ya tenías el freno, pulsa **Completar** en «Protección automática».
- **Windows sin actualizaciones:** avisa si Microsoft ya no arregla los fallos de tu versión de Windows y te lleva a donde se actualiza.

## [0.3.1] - 2026-12-30

### Mejor

- **Menos ruido si programas o usas asistentes de IA:** ya no avisa de las claves inventadas de tus pruebas en las copias que guarda Claude, de las notas
  de Claude que solo hablan de contraseñas en el título, de las bases de datos de Docker con la clave «prueba» ni de más textos de relleno.

### Por dentro

- Una prueba fallaba a veces en GitHub porque Git seguía usando su carpeta temporal.

## [0.3.0] - 2026-12-30

### Nuevo

- **Lo que sé de ella:** cada aviso dice de qué servicio es la clave, qué podría hacer quien la tenga, si caduca y si ya está subida a internet.
- **Buscar:** si hay muchos avisos, una casilla los filtra según escribes, por archivo, carpeta o tipo.
- **Actualizar desde Chivato:** pulsa «¿Hay una versión nueva?» en la pantalla inicial. Si dices que sí, la descarga, comprueba que es la original y la
  instala. Sin pulsarlo no se conecta.
- **Bases de datos:** busca también dentro de los archivos SQLite (`.db`, `.sqlite`), sin modificarlos.
- **Tarjetas de banco:** avisa si hay un número de tarjeta escrito en un archivo. Si va con su código de seguridad, sale como urgente.
- **Cuentas de banco:** avisa de los números de cuenta (IBAN) y comprueba que sean de verdad.
- **Correo con su contraseña:** la encuentra pegada, como `ana@ejemplo.com:Trebol92`, o hasta tres líneas más abajo en una nota, aunque no ponga la
  palabra «contraseña».
- **OpenCode:** encuentra las claves que hayas pegado en sus conversaciones.

### Mejor

- **Menos falsas alarmas en PC que no son de programadores:** ya no avisa de las webs guardadas con el navegador, de los planos `.bak` de AutoCAD,
  de libros como «10 claves para invertir», de los archivos de prueba que trae Python ni del perfil de invitado de Chrome.

### Arreglado

- **Borrar archivo:** ya no falla si lo pulsas justo cuando Chivato todavía lo está leyendo.

### Por dentro

- Las pruebas de GitHub se reparten entre más máquinas, para tardar menos.

## [0.2.0] - 2026-12-30

### Nuevo

- **Ver la línea:** enseña el trozo del archivo donde está la clave, con la línea marcada y las claves tapadas. Desde ahí se abre en VS Code o
  Notepad++, en esa misma línea, o en el Bloc de notas.
- **Descartar parecidos:** silencia un tipo de aviso en una carpeta o en un proyecto entero.
- Los archivos `.env` que Git deja fuera salen como «en su sitio». Si no los deja fuera, el aviso lo dice.

### Mejor

- Muchas menos falsas alarmas: ya no avisa de claves de relleno, imposibles o públicas, ni de referencias, traducciones y huellas de archivos.
- Una clave privada en una carpeta de pruebas sale como «por revisar», no como urgente.
- En lo que se envía a Claude se tapa todo lo que tiene forma de clave, aunque no sea un aviso.

### Por dentro

- GitHub comprueba cada cambio antes de que llegue a `main`, y también que al actualizar no se pierda nada.
- Todas las pruebas se pasan a la vez con `python -m tests`.

## [0.1.0] - 2026-12-30

Primera versión publicada, con un instalador que no necesita Python ni permisos de administrador.

[Sin publicar]: https://github.com/antooniozz/Chivato/compare/v0.4.0...develop
[0.4.0]: https://github.com/antooniozz/Chivato/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/antooniozz/Chivato/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/antooniozz/Chivato/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/antooniozz/Chivato/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/antooniozz/Chivato/releases/tag/v0.1.0
