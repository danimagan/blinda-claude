# 🔒 Política de seguridad

**Español** · [English](SECURITY.en.md)

blinda-claude es una herramienta de seguridad, así que un fallo en ella importa. Gracias por avisar en privado.

> ℹ️ **Nota**
>
> Este documento es la **política**: cómo avisar, qué versiones tienen soporte, qué entra en el alcance y el
> historial de revisiones. El **modelo de seguridad** (amenazas, capas de defensa, qué garantiza el modo blindado,
> riesgos que quedan, buenas prácticas y cómo comprobar la instalación) está en la
> [guía de seguridad](docs/SEGURIDAD.md).

## 📮 Avisar de una vulnerabilidad

Usa el **aviso privado de vulnerabilidades** de GitHub:
[avisar de una vulnerabilidad](https://github.com/danimagan/blinda-claude/security/advisories/new) (o la pestaña
**Security** del repositorio y, después, **Report a vulnerability**).

> 🛑 **Cuidado**
>
> No abras una issue ni una pull request públicas para una vulnerabilidad: una forma de esquivar la protección que
> se hace pública ayuda a los atacantes antes de que se corrija.

Incluye, por favor:

- la versión de blinda-claude y tu sistema (Windows, Linux, WSL o macOS);
- el modo: básico (solo el plugin) o blindado (managed settings);
- la orden, la llamada a la herramienta o el contenido exactos que muestran el problema;
- qué pasó y qué esperabas.

Es un proyecto pequeño que se mantiene como buenamente se puede. Recibirás respuesta lo antes posible y
acordaremos contigo cuándo publicar los detalles. Si quieres, aparecerás en el aviso de seguridad.

## ✅ Versiones con soporte

| Versión | Soporte |
|---|---|
| 0.1.x (la última) | ✅ |
| Anteriores | ❌ |

## 🎯 Alcance

| | Dentro del alcance |
|---|---|
| ✅ | Una forma de que Claude, un proyecto o un plugin desactive, cambie o esquive la **instalación blindada** (managed settings, hooks en la carpeta del sistema, registro en el que solo se puede añadir) sin que lo haga el usuario. |
| ✅ | Errores del instalador: archivos o carpetas que el usuario puede modificar, un registro en el que se puede algo más que añadir, permisos más amplios de lo documentado. |
| ✅ | Una orden sencilla y realista que lee una **credencial de la lista** o saca datos de una **sesión contaminada** sin que se deniegue ni se pregunte. |
| ✅ | Una entrada que hace que un hook ejecute código, escriba fuera de sus carpetas de estado y de registro, o rompa la sesión. |
| ✅ | Texto invisible que llega a Claude sin eliminarse, o texto visible que se elimina por error. |

| | Fuera del alcance |
|---|---|
| ❌ | Órdenes muy ofuscadas que se cuelan entre los patrones: es un límite conocido (ver [riesgos que quedan](docs/SEGURIDAD.md#-riesgos-que-quedan-y-límites)). Los casos con un arreglo sencillo se agradecen igualmente como issues normales. |
| ❌ | Desactivar el modo básico en `/plugin`: el modo básico no está pensado para resistir al usuario. |
| ❌ | Ataques que ya necesitan permisos de administrador o de root, también `wsl.exe -u root` contra una instalación blindada hecha solo dentro de WSL. |
| ❌ | Inyecciones de instrucciones que un modelo sigue sin necesitar nada que blinda-claude debiera haber bloqueado o preguntado. |
| ❌ | Vulnerabilidades del propio [Claude Code](https://github.com/anthropics/claude-code): avísalas a Anthropic como explica su [política de seguridad](https://github.com/anthropics/claude-code/security/policy). |

## 🚧 Límites

blinda-claude es una capa de protección, no una garantía: los patrones se pueden esquivar, no hay sandbox, si un
hook falla deja pasar la acción y nada resiste a un administrador o root. La lista completa, con lo que garantiza el
modo blindado y lo que no, está en la [guía de seguridad](docs/SEGURIDAD.md#-riesgos-que-quedan-y-límites).

## 🧪 Revisiones de seguridad y pruebas

### Pruebas automáticas

`tests/test_hooks.py` tiene 45 pruebas (muchas con varios casos) que se ejecutan en cada push en GitHub Actions, en
Linux, Windows y macOS, con [Python](https://github.com/python/cpython) 3.10 y 3.14. Comprueban, entre otras cosas:

| Área | Qué se prueba |
|---|---|
| Credenciales | Cada entrada de la lista de credenciales se deniega en las órdenes de la terminal y en las herramientas de archivos; lo que solo se le parece (`.env.example`, `key.rs`, mensajes de commit que nombran `.env` o `sudo`) no. |
| Trampa | Un archivo o una carpeta trampa configurados se deniegan con alarma, también cuando una orden solo lista la carpeta; las reglas `deny` del modo blindado cubren lo que hay dentro de una carpeta (`ruta/**`); sin trampa no pasa nada. |
| Root y administrador | Se deniegan `sudo`, `su`, `wsl -u root`, `pkexec`, `doas`, `gsudo` y los contenedores con privilegios. |
| Autoprotección | Se deniega escribir en los managed settings, la carpeta blindada, el registro, el estado de la sesión o los archivos del plugin; cambiar el archivo de configuración pregunta. |
| Pregunta siempre | Descargar y ejecutar, mostrar el entorno, persistencia, acciones sin vuelta atrás de git, GitHub y discos, y borrado recursivo fuera del proyecto. La orden se sigue en orden: las variables valen lo que valían antes del borrado, una asignación delante de `rm` no cuenta, `cd` cambia la carpeta, y las variables o carpetas desconocidas preguntan. |
| Remotos de git | Los propietarios que no son de confianza preguntan; los configurados y las rutas locales, no. |
| Sesión contaminada | La secuencia completa: contenido de fuera, después datos privados y después un envío por la red que pregunta; el aviso llega al resumen del final de la respuesta. |
| Inyección | Frases en inglés y en castellano, etiquetas de sistema falsas, órdenes peligrosas y texto Unicode invisible (se elimina de la salida y se conserva su forma); no se marcan las banderas emoji, las secuencias ZWJ ni el base64 de imágenes y PDF. |
| Managed settings | El archivo generado para Windows, Linux y macOS: reglas `deny`, modo bypass desactivado, rutas de los hooks y `wslInheritsWindowsSettings` solo en Windows. Todos los comandos de hook, también los del plugin, usan `python -I -B`. Los del modo blindado usan un intérprete con ruta absoluta (nunca uno del PATH), salen con el código 2 si falta, y se rechazan las rutas relativas o con caracteres peligrosos. |
| Robustez | Una configuración mal escrita o que falta da los valores por defecto; una entrada mal formada hace que los hooks no hagan nada. |

El plugin también se probó en una sesión real de [Claude Code](https://github.com/anthropics/claude-code)
(`claude --plugin-dir .`): las normas llegaron al empezar la sesión y `crontab -e` se detuvo con el motivo esperado.

### Hallazgos en uso del 2026-12-17 (corregidos en la versión 0.1.2)

| # | Gravedad | Hallazgo | Riesgo | Corrección |
|---|---|---|---|---|
| 1 | 🟠 Media | **Carpeta `__pycache__` escribible.** Al instalar el modo blindado en Windows apareció una carpeta `__pycache__` junto a los hooks instalados. La creó [Python](https://github.com/python/cpython) al ejecutar los hooks desde un [Claude Code](https://github.com/anthropics/claude-code) abierto como administrador y, por la regla `CREATOR OWNER` que se hereda de `Program Files`, el usuario tenía control total sobre ella también sin elevar. | Un programa que se ejecute como el usuario, sin ser administrador, podía dejar ahí código que [Python](https://github.com/python/cpython) cargaría en lugar de los `.py` y cambiar lo que hacen los hooks. Claude no podía hacerlo: las reglas le niegan escribir en esa carpeta. | ✅ Hooks con `python -B`; el instalador fija como propietario al grupo Administradores y permisos explícitos sin `CREATOR OWNER`, y borra lo que no sea suyo sin seguir enlaces; `scripts/status.py` avisa. [Explicación completa](docs/SEGURIDAD.md#-hallazgo-1-de-la-012-la-carpeta-__pycache__). |
| 2 | 🟠 Media | **Intérprete buscado en el PATH.** Los hooks del modo blindado se lanzaban con `python3` o `python`, el primero que encontrara el PATH. | Un `python3` falso en una carpeta que el usuario puede escribir, como `~/.local/bin`, que en muchos sistemas va antes que `/usr/bin`, apagaba en silencio los hooks blindados. Las reglas `deny`/`ask` y las del modo automático seguían valiendo. | ✅ Los hooks se lanzan con la ruta absoluta del intérprete, fijada al instalar (en WSL, `/usr/bin/python3`); si falta, la acción se bloquea; los instaladores se niegan a instalar si alguien que no sea administrador o root puede cambiar el intérprete o sus carpetas; `scripts/status.py` muestra el intérprete y avisa si se busca en el PATH. [Explicación completa](docs/SEGURIDAD.md#-hallazgo-2-de-la-012-el-intérprete-del-path). |

### Revisión del 2026-12-17 (versión 0.1.0)

**Alcance:** la skill de configuración (`skills/setup/SKILL.md`) y los scripts que ejecuta o que dice al usuario que
ejecute: `scripts/status.py`, `scripts/build_managed.py`, `scripts/install-unix.sh` y `scripts/install-windows.ps1`.

**Método:** una revisión del código centrada en esos archivos, con la skill
[security-audit](https://github.com/cloudflare/security-audit-skill) en su modo de guía (un solo revisor, no una
auditoría completa). La pregunta era si un proceso que se ejecuta como el usuario (por ejemplo, Claude después de
una inyección de instrucciones) podía usar la skill o los instaladores, que se ejecutan como root o administrador,
para cruzar una frontera.

| # | Gravedad | Hallazgo | Estado |
|---|---|---|---|
| 1 | 🟠 Media | Los instaladores copiaban la configuración del usuario y los hooks con permisos de root o de administrador y seguían los enlaces simbólicos. Un enlace colocado en la carpeta de configuración (por ejemplo, hacia un archivo protegido del sistema) se habría copiado a un sitio que cualquiera puede leer. | ✅ Corregido: los archivos se abren sin seguir enlaces, tienen que ser archivos normales con un solo enlace y de menos de 1 MB, y estar dentro de la carpeta esperada; la configuración se lee y se vuelve a escribir como JSON. En Windows se rechazan los puntos de reanálisis (*reparse points*) en el archivo y en sus carpetas. |
| 2 | 🟡 Baja | `install-unix.sh` encontraba la carpeta personal del usuario con `eval`. | ✅ Corregido: la lee de la base de datos de usuarios del sistema. |
| 3 | 🟡 Baja | Los instaladores ejecutan código de una carpeta que el usuario puede modificar (la del plugin), como cualquier instalador que se lanza desde una carpeta del usuario. Algo que hubiera cambiado esos archivos antes de instalar se ejecutaría como root o administrador. En Windows, un [Python](https://github.com/python/cpython) instalado solo para el usuario está en la misma situación. | 📝 Documentado: el README y la skill de configuración dicen que se instale desde una copia de confianza, antes de que Claude trabaje con contenido de fuera, y el instalador de Windows avisa de un [Python](https://github.com/python/cpython) instalado solo para el usuario. |
| 4 | ⚪ Info | Cuando existe una copia blindada, los hooks del plugin se callan para no ejecutarse dos veces. Si [Claude Code](https://github.com/anthropics/claude-code) no carga el archivo de managed settings (por ejemplo, una versión antigua en WSL que no reconoce `wslInheritsWindowsSettings`), no se ejecuta ningún hook. | 📝 Aceptado: `scripts/status.py` y `/status` muestran si el archivo de managed settings está cargado. |
| 5 | ✅ Ninguna | `SKILL.md` no tiene caracteres ocultos ni invisibles; `allowed-tools` se limita a `Read` y al script de estado; nunca le dice a Claude que ejecute los instaladores ni ninguna orden con permisos elevados. | — |

Estas revisiones bajan el riesgo; no demuestran que no haya fallos. Los avisos son bienvenidos (ver arriba).
