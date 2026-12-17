# 📝 Registro de cambios

**Español** · [English](CHANGELOG.en.md)

Aquí están todos los cambios importantes de blinda-claude. Los más recientes, primero.

## 🩹 0.1.2 - 2026-12-17

### 🔒 Seguridad

- **Carpeta de los hooks en Windows**: si [Claude Code](https://github.com/anthropics/claude-code) se ejecutaba
  alguna vez como administrador, [Python](https://github.com/python/cpython) creaba una carpeta `__pycache__` junto a
  los hooks. Por la regla `CREATOR OWNER` de `Program Files`, esa carpeta quedaba escribible para el usuario, que
  podía dejar ahí código que [Python](https://github.com/python/cpython) cargaría en lugar de los `.py` protegidos. Ahora:
  - los hooks se ejecutan con `python -B` y no escriben `__pycache__`;
  - el instalador de Windows pone como propietario de las carpetas y los archivos instalados al grupo
    Administradores (el propietario siempre puede cambiar los permisos) y les da permisos explícitos sin
    `CREATOR OWNER`: control total para Administradores y SYSTEM, lectura para los usuarios;
  - los dos instaladores borran lo que no sea suyo en la carpeta de los hooks, sin seguir enlaces;
  - `scripts/status.py` avisa si queda algo así.
- **Intérprete de los hooks blindados**: se buscaba como `python3` o `python` en el PATH. Un `python3` falso en una
  carpeta que el usuario puede escribir, como `~/.local/bin` (que en muchos sistemas va antes que `/usr/bin`), apagaba
  en silencio los hooks blindados; las reglas `deny`/`ask` y las del modo automático seguían valiendo. Ahora:
  - los hooks del modo blindado se lanzan con la **ruta absoluta** del intérprete, fijada al instalar; en WSL, con la
    instalación de Windows, siempre `/usr/bin/python3`;
  - si ese intérprete falta, el hook que va antes de cada herramienta sale con el código 2 y
    [Claude Code](https://github.com/anthropics/claude-code) bloquea la acción en vez de dejarla sin protección; los
    demás hooks salen con el 1 (un error visible que no bloquea), porque el 2 en el hook `Stop` no dejaría a Claude
    terminar nunca su respuesta;
  - los instaladores se niegan a instalar si alguien que no sea administrador o root puede cambiar el intérprete o
    las carpetas en las que está. Opciones nuevas para seguir de todas formas, con un aviso: `-AllowUserWritablePython`
    (Windows) y `--allow-user-writable-python` (Linux, WSL y macOS). `install-unix.sh --wsl-log` comprueba también
    `/usr/bin/python3`;
  - en el modo blindado, escribir con las herramientas de archivos en `~/.local/bin` o `~/bin` (carpetas que suelen
    ir primero en el PATH) pide confirmación;
  - `scripts/build_managed.py` admite `--python` y `--wsl-python`;
  - `scripts/status.py` muestra el intérprete de los hooks y avisa si los hooks lo buscan en el PATH (instalación de
    una versión anterior).

  En el modo básico, los hooks del plugin siguen usando el `python3` o `python` del PATH.
- **Registro en Windows**: el instalador se para si no puede fijar los permisos del registro de acciones, en lugar de
  seguir sin avisar.

  Si ya tenías el modo blindado, vuelve a ejecutar el instalador: `scripts/status.py` te avisa si hace falta.

### 📝 Documentación

- **Documentos nuevos**: la [documentación técnica](docs/TECNICO.md) (archivos, eventos de hook, cómo se detecta cada
  cosa, configuración, managed settings, Windows y WSL, instaladores paso a paso, registro, `scripts/status.py`,
  pruebas y desarrollo) y la [guía de seguridad](docs/SEGURIDAD.md) (modelo de amenazas, capas de defensa, qué
  garantiza el modo blindado, riesgos que quedan, buenas prácticas, cómo comprobar la instalación tú mismo y este
  hallazgo explicado paso a paso). Las dos, también en inglés.
- **README reorganizado** para encontrar enseguida cómo instalar, configurar, comprobar, actualizar y desinstalar,
  con una sección nueva, «Actualizar», e insignia de versión. Los detalles técnicos pasan a los documentos nuevos.
- `SECURITY.md` enlaza a la guía de seguridad, y la skill de configuración recuerda que no se debe ejecutar
  [Claude Code](https://github.com/anthropics/claude-code) como administrador o root.

## 🩹 0.1.1 - 2026-12-17

### ✨ Añadido

- **Icono del plugin**: `.claude-plugin/icon.png` (1024 px), con su original en `assets/icon.svg` (un escudo
  turquesa con un candado). También encabeza el README.
- **Descripción del marketplace**, y `plugin.json` declara `network.hosts: []`: el plugin no se conecta a nada.
  `claude plugin validate` ya solo avisa por el nombre.

### 🔧 Cambiado

- **Trampa como carpeta**: la documentación y la skill de configuración proponen ahora añadir toda la carpeta
  `~/.aws` a `decoy_paths`, no solo `~/.aws/credentials`, si no usas AWS. Así salta la alarma con cualquier acceso
  (por ejemplo, `ls ~/.aws`), no solo al leer el archivo.

### 🐛 Corregido

- **Borrado recursivo fuera del proyecto** (corrección de seguridad). Ahora la orden se sigue por partes y en orden:
  - Las variables valen lo que valían **antes** del borrado. Antes se usaba la última asignación de la orden, así
    que `T=/etc; rm -rf "$T"; T=build` no preguntaba.
  - Una asignación delante de la orden (`T=build rm -rf "$T"`) no cuenta, porque el shell expande `$T` antes de que
    se aplique: pregunta.
  - `cd`, `pushd` y `Set-Location` cambian la carpeta desde la que se miran las rutas: `cd / && rm -rf build` ahora
    pregunta, y `$PWD` es esa carpeta.
  - Lo que no se puede saber cuenta como fuera y pregunta: variables desconocidas, `cd` a algo variable o dentro de
    un subshell, y `popd`.
- **Se acabaron los avisos falsos de «bloque base64 largo»** cuando Claude lee imágenes y PDF: la herramienta Read
  los devuelve en base64.
- **Las carpetas de `decoy_paths` y `extra_credentials`** quedan cubiertas del todo en la instalación blindada: las
  reglas `deny` incluyen su contenido (`ruta/**`), no solo la ruta exacta.

## 🎉 0.1.0 - 2026-12-17

Primera versión pública.

### ✨ Añadido

- **Plugin de [Claude Code](https://github.com/anthropics/claude-code)** con su propio marketplace: se instala con
  `/plugin marketplace add danimagan/blinda-claude` y `/plugin install blinda-claude@blinda-claude`.
- **Se deniega siempre:** las credenciales (claves SSH y GPG, archivos de claves, credenciales de
  [Claude Code](https://github.com/anthropics/claude-code), el token de [GitHub CLI](https://github.com/cli/cli),
  credenciales de git, archivos `.env`, credenciales de la nube y de registros de paquetes, perfiles del navegador,
  el almacén de credenciales del sistema), los archivos trampa, hacerse root o administrador y los cambios en el
  propio blinda-claude.
- **Pregunta siempre:** descargar y ejecutar, mostrar el entorno, persistencia (cron, systemd, tareas programadas,
  registro, carpeta Inicio, perfil de [PowerShell](https://github.com/PowerShell/PowerShell), hooks de git,
  servidores MCP y plugins, paquetes globales de npm, launchd), archivos de configuración de
  [Claude Code](https://github.com/anthropics/claude-code), la terminal y git, acciones sin vuelta atrás de git,
  GitHub y discos, borrado recursivo fuera del proyecto, remotos y push de git a propietarios que no son de
  confianza, ejecutar como administrador, y conectores que envían, comparten, publican o borran.
- **Sesiones contaminadas:** cuando una sesión ha leído contenido de fuera y datos privados, los envíos por la red,
  las URL que llevan datos, las búsquedas muy largas y las escrituras con conectores preguntan antes.
- **Avisos después de cada herramienta:** frases de inyección en inglés y en castellano, etiquetas de sistema falsas,
  órdenes peligrosas, bloques base64 largos y texto Unicode invisible, que además se elimina antes de que Claude lo
  lea.
- **Normas de la sesión** que se añaden al empezar cada sesión, y un **resumen de seguridad 🛡️** al final de cada
  respuesta.
- **Registro de acciones** en líneas JSON.
- **Modo blindado:** instaladores para Windows (que cubre también WSL) y para Linux, WSL y macOS. Añaden un archivo
  de managed settings con reglas de permisos, reglas del modo automático y el modo bypass desactivado, copian los
  hooks a una carpeta del sistema y crean un registro en el que solo se puede añadir.
- **Skill `/blinda-claude:setup`** para configurar el plugin, comprobar su estado y guiar la instalación blindada.
- **Mensajes en inglés y en castellano** (opción `language`).
- Pruebas en Ubuntu, Windows y macOS con [Python](https://github.com/python/cpython) 3.10 y 3.14.
