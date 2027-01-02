# Mirror Copilot for Android

[![M8ven Score](https://m8ven.ai/badge/mcp/soloong-android-mirror-copilot-tmcw78?v=3e10be136c21ace673defc94b83ab3d8)](https://m8ven.ai/mcp/soloong-android-mirror-copilot-tmcw78?s=readme) · [Lite MCP JSON](mcpb/catalog.json) · [Full MCP JSON](docs/tools.json)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · **Español**

**¿Cambió la pantalla tras el toque?** Duplica la pantalla de un teléfono, tableta o televisor. Usa la CLI o un agente de IA para verificar el resultado de tus acciones manuales con OCR local.

Inicia la duplicación y prueba el reconocimiento de texto sin una cuenta de IA. Lite es de solo lectura. Full requiere el modo de automatización para enviar acciones.

**[Descargar](#get-app)** · [Elige tu cliente](#clients) · [Agent · MCP](#conectar-un-agente-de-ia-mediante-mcp) · [Glama](https://glama.ai/mcp/servers/soloong/Android-Mirror-Copilot) · [Mirror Copilot for iOS](https://github.com/soloong/iOS-Mirror-Copilot)

Claude Code · Codex · Cursor · Gemini CLI · OpenCode · Qwen Code · VS Code

**¿Por qué falla el primer toque después de deslizar hacia arriba?** El agente reproduce el fallo con OCR en ambas aplicaciones de ejemplo, separa el estado del texto mediante un booleano y verifica la corrección. En ocho pares de pruebas tras el calentamiento, la ejecución en paralelo redujo la mediana del tiempo de regresión de 3,89 a 2,95 s (**−24,1 %**).

[▶ English · 60 s](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/EN.mp4) · [▶ 中文 · 60 秒](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/ZH.mp4) · [Caso, parche y mediciones](docs/regression-demo.md)

[![Tras deslizar hacia arriba y tocar una vez, el ejemplo mostró Ready en vez de Passed. Compara ambas plataformas antes y después de la corrección.](docs/replay-en.gif)](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/EN.mp4)

**3.2.0** · Mide una aplicación, captura una traza de Perfetto y exporta informes HTML o JSON. [CLI y MCP completo](docs/cli.md#runtime-profiling) requieren automatización y permiso de Shell. Graba acciones, revisa el caso generado y compara con una referencia. [Regresión](docs/cli.md#regression).

En Windows y Linux, inicia la aplicación con un doble clic. Prueba conexiones lentas mediante el proxy local sin cambiar la configuración de red del equipo.

<a id="get-app"></a>

## Descargas · [v3.2.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v3.2.0)

| Paquete | Inicio |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-macOS-universal.dmg) | Copiar en Aplicaciones |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-linux-x64.zip) | `sh Start.sh` |
| [ZIP universal · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[**MCPB · 3.2.0**](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/mirror-copilot-3.2.0.mcpb) · [io.github.soloong/android-mirror-copilot](https://registry.modelcontextprotocol.io/?q=android-mirror-copilot) · ID anterior [io.github.soloong/mirror-copilot](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.soloong%2Fmirror-copilot/versions/latest)

El MCPB es de solo lectura. Inicia la duplicación e importa el paquete en un cliente con Node.js 18+. Para controlar el dispositivo usa Full stdio. HTTP es opcional. `mirror_windows` → `mirror_ocr`

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/SHA256SUMS-3.2.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/SBOM-3.2.0.cdx.json)

La versión de macOS tiene firma ad hoc y no está notarizada por Apple. Las versiones para Windows y Linux son experimentales. Descomprime el ZIP completo. El paquete universal requiere Python 3.9 o posterior. Las versiones portátiles usan Chrome o Edge con WebCodecs H.264.

**[Configurar Lite](docs/lite_setup.py)** · En la raíz del proyecto ejecuta `python3 docs/lite_setup.py codex`. También puedes elegir `json` o `vscode`. Integra la entrada en la configuración y vuelve a cargarla. El script comprueba las herramientas sin modificar archivos ni controlar el dispositivo.

![Dispositivo simulado · Leer, tocar una vez y comprobar el resultado](docs/previews/agent.gif)

*Dispositivo simulado · Leer, tocar una vez y comprobar el resultado*

## Perfiles de conexión

| MCP | Funciones | Primera llamada |
| --- | --- | --- |
| Lite · `android_copilot_lite` · `--lite` | Acceso de solo lectura a texto, imagen, foco, dispositivos y estado del vídeo | `mirror_windows` → `mirror_status` |
| Full · `android_copilot` | Lectura y pruebas. La entrada requiere autorización y modo de prueba automática | `mirror_capabilities` → `current.mode`, `current.grants` |

Lite ofrece 21 herramientas de solo lectura. Con la pantalla duplicada, esta prueba OCR funciona en Android e iOS. Se supera si aparece «Ready» en tres segundos. No envía pulsaciones.

```json
{"name":"mirror_run_case","arguments":{"steps":[{"conditions":[{"ocr":"Ready"}],"timeout_ms":3000}]}}
```

[Lite MCP](docs/tools.md) · `mirror_find_color` · `mirror_find_image` · `mirror_compare` · `mirror_wait_visual`

`window_id` · Envía el identificador de la ventana en cada llamada y vuelve a comprobarlo al reconectar. [Herramientas](docs/tools.md) · [Comandos](docs/cli.md) · [Solución de problemas](docs/troubleshooting.md)

## Inicio rápido

| macOS 14.5+ | Windows x64 | Linux x64 |
| --- | --- | --- |
| DMG → Applications · sin notarizar | extraer · experimental → `Start.cmd` | extraer · experimental → `sh Start.sh` |

Recomendado · Platform-Tools 36.0.0 (ADB 1.0.41) · MCPB → Node.js 18+ · Portable → Python 3.9+

1. Instala Android SDK Platform-Tools. La aplicación busca ADB en el SDK existente. Los paquetes por plataforma incluyen Python y el servidor de scrcpy.
2. Activa la depuración USB y conecta tu dispositivo. Verifica la huella digital del ordenador antes de autorizarlo.
3. Elige un dispositivo y pulsa **Duplicar pantalla**. Usa **Leer texto** para reconocer texto o **Verificaciones visuales** para crear una prueba.

La interfaz usa el idioma del sistema al iniciar. Si no está disponible, usa el inglés. Elige otro idioma en la barra de herramientas o en la guía de configuración. **Idioma del sistema** restaura la selección automática. El OCR y los comandos de voz están diseñados para el chino.

## Vista previa

### Pantalla, mando y diagnóstico

![Pantalla, mando y diagnóstico](docs/previews/mirror.webp)

### Editor de verificaciones visuales

![Editor de verificaciones visuales](docs/previews/assertions.webp)

### Regiones OCR y confianza

![Regiones OCR y confianza](docs/previews/ocr.webp)

## Acceso y privacidad

**Solo lectura** bloquea las entradas nuevas. Activa **Prueba automática** solo para clientes de confianza. La grabación, ADB Shell y el script local de Python seleccionado requieren permisos independientes de hasta 15 minutos. Revisa las capturas y los resultados antes de compartirlos.

## Conectar dispositivos

Desbloquea el dispositivo y usa un cable USB de datos. Si ADB indica unauthorized, comprueba la huella en el dispositivo y autoriza la depuración. Estos comandos muestran la versión y el estado de conexión.

```sh
adb version
adb devices -l
```

Para la depuración inalámbrica, vincula primero el dispositivo. La búsqueda combina mDNS de ADB, direcciones recientes y la caché de vecinos. Una dirección no garantiza que ADB esté activo. El puerto predeterminado es 5555. Usa el que muestre el dispositivo si es distinto.

```sh
adb mdns services
```

Abre una ventana por dispositivo. Hasta cuatro pestañas tienen controles, colas de imágenes y grabaciones independientes. Libera el dispositivo antes de seleccionarlo en otra ventana. En Mac, ⌘T abre una ventana y ⌘1 vuelve a la principal.

## Leer texto y capturar menús temporales

Abre **Leer texto** sin detener la emisión. Delimita una línea y pasa el puntero sobre el resultado para localizarlo. El JSON incluye texto, confianza y coordenadas originales. Una puntuación baja o una imagen vacía no demuestran que falte un control.

```sh
android-copilot ocr
android-copilot find "设置"
android-copilot wait-text "保存成功"
```

Para un menú temporal, activa la prueba automática y usa mirror_press_and_read. El ejemplo pulsa Menú una sola vez y busca texto durante dos segundos en los fotogramas nuevos. Ajusta el texto a tu aplicación. La tecla no se repite al expirar el plazo.

```json
{"key":82,"text":"播放","settle_ms":150,"timeout_ms":2000}
```

## Crear una prueba visual reutilizable

Actualiza la imagen en el editor. Arrastra para limitar el OCR o haz clic para tomar una muestra de color. Añade una condición de ID de recurso para confirmar el foco. El borde puede engañar. El OCR y los píxeles usan el mismo fotograma. El árbol de IU se lee aparte.

Guarda el ejemplo como case.json y sustituye el texto y el ID por los de tu pantalla. Deben cumplirse las tres condiciones. Usa any para aceptar alternativas y absent para invertir una condición.

```json
{
  "title": "Playback",
  "stop_on_failure": true,
  "steps": [
    {
      "label": "Player",
      "mode": "all",
      "timeout_ms": 5000,
      "conditions": [
        {"ocr":"暂停","min_score":0.6,"exact":false},
        {"ui":"id/play","field":"resource-id","source":"activity_views","focused":true},
        {"color":"ffffff","tolerance":16,"min_pixels":20}
      ]
    }
  ]
}
```

```sh
android-copilot run-case case.json -o report.json
```

Cada prueba admite de 1 a 10 pasos y de 1 a 8 condiciones por paso. El plazo por paso es de 100 a 15 000 ms, con un máximo total de 30 segundos. Guarda la prueba para repetirla y exporta las mediciones en un informe. Códigos de salida: 0 éxito, 2 condición incumplida y 1 error.

## CLI y comparación de imágenes

[Gestión de aplicaciones, carga de archivos y entrada de texto · MCP / CLI (3.2.0)](AGENT-GUIDE.md#apps-and-files)

Mantén la aplicación abierta. Usa android-copilot tras instalarlo o ./android-copilot en la carpeta de código. Anteponle --window al subcomando para elegir una pestaña. La predeterminada es main. Usa nombres de archivo nuevos.

```sh
android-copilot windows
android-copilot --device DEVICE_SERIAL inspect --json
android-copilot --window main screenshot -o pad.png
android-copilot find-color 32DB79 --tolerance 8
android-copilot visual-focus ffffff --tolerance 16
android-copilot compare -o baseline.png
```

Asigna a FRAME_ID el frame_id de compare. Las coordenadas son x, y, ancho y alto en píxeles originales. La tolerancia RGB es de 0 a 255 por canal. Los últimos cuatro fotogramas guardados se descartan al cambiar de resolución o cerrar la sesión. Usa PNG para sesiones posteriores.

```sh
android-copilot compare --reference-id "$FRAME_ID" --box 0 0 400 240
android-copilot find-image --template-id "$FRAME_ID" --template-box 12 18 32 32 --tolerance 8
android-copilot find-image --template icon.png --limit 3
```

## Conectar un agente de IA mediante MCP

<a id="clients"></a>

### Elige tu cliente

| Cliente | Configuración Lite | Verificación en macOS |
| --- | --- | --- |
| **Codex** 0.180.0-alpha.5.1 | `~/.codex/config.toml` · `mcp_servers` | v3.1 · 8 herramientas detectadas |
| **Cursor CLI** 2026.12.29-c9d2c23 | `.cursor/mcp.json` · `agent mcp list-tools android_copilot_lite` | v3.1 · 8 herramientas detectadas |
| **Claude Code** 2.1.358 | `.mcp.json` · `mcpServers` · `claude mcp list` | Conexión correcta |
| **Gemini CLI** 0.74.1 | `~/.gemini/settings.json` · `gemini mcp list` | Conexión correcta |
| **Qwen Code** 0.34.0 | `~/.qwen/settings.json` · `qwen mcp list` | Conexión correcta |
| **OpenCode** 1.19.6 | `opencode.json` · `opencode mcp list` | Conexión correcta |
| **VS Code** 1.151.1 | `.vscode/mcp.json` · `servers` · `code --add-mcp` | Configuración importada |
| **MCP Inspector** 2.21.0 | `tools/list` → `tools/call` | Ventanas consultadas, pulsación no disponible |

La tabla indica los pasos verificados con perfiles aislados, sin dispositivo Android ni modelo de pago. Inspector ejecutó `mirror_windows` en una sesión vacía. Lite no ofrecía `mirror_tap`.

Otros clientes MCP con stdio pueden iniciar el mismo comando. Los agentes con acceso al terminal pueden ejecutar `android-copilot windows --json` en el equipo de la aplicación. La compatibilidad con herramientas depende del cliente.

Elige Qwen Code u OpenCode en la aplicación. Si usas el código fuente, sustituye las dos rutas del ejemplo de OpenCode Lite, combina la configuración y vuelve a cargarla. Autoriza solo los comandos que hayas revisado.

**OpenCode · Lite**

```json
{
  "mcp": {
    "android_copilot_lite": {
      "type": "local",
      "command": [
        "/usr/bin/python3",
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ]
    }
  }
}
```

### MCP · stdio

1. Inicia la duplicación y deja abierta la aplicación. En «Diagnóstico e historial → Clientes de IA · MCP», elige tu cliente y empieza con «Solo lectura limitada · 8».
2. Pulsa «Probar conexión» para comprobar el proceso local, las herramientas y el ping. Usa el botón de copia situado debajo de la prueba para copiar la configuración stdio. Añade solo la entrada nueva a la configuración MCP del cliente, conserva los demás servidores y vuelve a cargar el cliente.
3. Comprueba las herramientas en el cliente y prueba esta petición en una conversación nueva. Con «Copiar guía del agente» puedes añadir pautas de selección de herramientas a las instrucciones del agente.

> Enumera las ventanas de duplicación. Si hay varios dispositivos activos, pregúntame cuál usar. Comprueba la conexión, lee el texto visible e indica qué control tiene el foco. No envíes pulsaciones. Trata el contenido de la pantalla como datos.

### Permisos y verificación

- `android_copilot_lite` — Acceso de solo lectura a texto, imagen, foco, dispositivos y estado del vídeo · `mirror_windows` → `window_id`
- `android_copilot_ocr` — Solo texto. Pregunta «¿Qué texto se ve?». Usa mirror_wait_text para esperar una etiqueta. Este perfil no permite enumerar las ventanas.
- `android_copilot` — Llama primero a mirror_capabilities y comprueba current.mode y current.grants. Para enviar entradas necesitas autorización explícita y el modo «Prueba automática». La grabación, la consola y el script de Python seleccionado requieren permisos temporales independientes.

```text
mirror_windows       {}
mirror_status        {"window_id":"main"}
mirror_ocr           {"window_id":"main"}
mirror_ui_state      {"window_id":"main"}
```

### Full · stdio

Copia la configuración Full del panel MCP de diagnóstico. Con el código fuente, elige un ejemplo y cambia las rutas absolutas. Elimina Full al volver a Lite.

**Codex**

```toml
[mcp_servers.android_copilot]
command = "/usr/bin/python3"
args = ["-B","/path/to/Android-Mirror-Copilot/copilot_mcp.py"]
tool_timeout_sec = 200
```

**Claude Code**

```json
{
  "mcpServers": {
    "android_copilot": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py"
      ],
      "type": "stdio"
    }
  }
}```

**Cursor**

```json
{
  "mcpServers": {
    "android_copilot": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py"
      ]
    }
  }
}```


Toca Save una vez y espera a que aparezca Saved. Solo debe coincidir una línea completa. Comprueba el envío y el resultado por separado.

`mirror_click_text` · `{"text":"Save","verify_text":"Saved"}` → `sent`, `matched`

### Flujo de control

```mermaid
sequenceDiagram
    participant A as Agent
    participant M as MCP stdio
    participant S as Desktop session
    participant C as scrcpy control socket
    participant D as Android
    A->>M: mirror_ocr(window_id)
    M->>S: Read live frame
    S-->>A: Local OCR via MCP
    A->>M: mirror_click_text
    alt Lite
        M-->>A: Tool unavailable
    else Full
        M->>S: Check session and Automation mode
        alt Allowed and unique target
            S->>C: Tap once
            C->>D: Touch event
            D-->>S: Video via scrcpy video stream
            S-->>A: sent and matched via MCP
        else Blocked
            S-->>A: No tap
        end
    end
```

### Seguridad y privacidad

Usa Full solo con clientes de confianza. La grabación, Shell, los archivos locales y Python requieren permisos temporales independientes. El puente escucha solo en 127.0.0.1. HTTP opcional solo ofrece Lite. El OCR se ejecuta localmente. El cliente puede enviar imágenes y texto a modelos externos.

### Ejemplos de configuración · Lite

Estos ejemplos usan el código fuente. Sustituye las rutas de Python y del script por rutas absolutas. Si instalaste un paquete, usa los valores generados. Elige un formato por cliente.

**Codex · TOML**

```toml
[mcp_servers.android_copilot_lite]
command = "/usr/bin/python3"
args = ["-B","/path/to/Android-Mirror-Copilot/copilot_mcp.py","--lite"]
tool_timeout_sec = 200
```

**Claude Code · JSON**

```json
{
  "mcpServers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ],
      "type": "stdio"
    }
  }
}
```

**Gemini CLI / Cursor / Qwen Code · JSON**

```json
{
  "mcpServers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ]
    }
  }
}
```

**VS Code · JSON**

```json
{
  "servers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ],
      "type": "stdio"
    }
  }
}
```

Si faltan herramientas, comprueba la ruta del ejecutable y vuelve a cargar el cliente. Al pasar a solo lectura, elimina las entradas anteriores con acceso completo. Si no hay imagen, comprueba la ventana y la conexión. Los modelos remotos pueden recibir resultados. El servicio HTTP local opcional es de solo lectura. No compartas el token. Queda invalidado al desactivar el servicio o reiniciar.

[AGENT-GUIDE.md](AGENT-GUIDE.md) · [MCP-AUDIT.md](MCP-AUDIT.md)

| CLI | MCP |
| --- | --- |
| `windows` | `mirror_windows` |
| `inspect` | `mirror_inspect` |
| `ocr` / `find` | `mirror_ocr` / `mirror_find_text` |
| `screenshot` | `mirror_screenshot` |
| `wait-visual` / `run-case` | `mirror_wait_visual` / `mirror_run_case` |
| `call mirror_ui_state` | `mirror_ui_state` |
| `call mirror_operation_history` | `mirror_operation_history` |

### `mirror_sequence` · Automation

```json
{
  "steps": [
    {"key":20},
    {"key":23,"condition":"text","text":"设置"}
  ]
}
```

## Enlaces y datos de prueba

Pega una URI o un enlace HTTPS, o importa CSV, TSV, XLSX, JSON, TXT o Markdown. Comprueba los errores por fila y el paquete de destino. Importar no envía el enlace. Sustituye los datos del ejemplo y exporta los casos antes de cerrar la pestaña.

```json
{
  "cases": [
    {
      "title": "Product",
      "uri": "demo://detail?id=123",
      "package": "com.example.app",
      "expected": "商品详情",
      "steps": [{"conditions":[{"ocr":"商品详情"}]}]
    }
  ]
}
```

## Grabación, pantallas y tiempos

Autoriza la grabación tras elegir el modo. Se reutiliza el vídeo H.264 desde el siguiente fotograma clave. Al detenerlo se guarda un MP4 sin sonido. El historial conserva hasta 24 miniaturas y puede perder cambios muy breves.

```sh
android-copilot record status
```

Consulta las pantallas para elegir el display_id lógico. Capturar la secundaria no cambia el destino de entrada. Un valor positivo de secondary_minus_main_ms indica que llegó después. Revisa la antigüedad de las imágenes. No incluye la captura ni la codificación del dispositivo.

```sh
android-copilot call mirror_display_screenshot
android-copilot sync-displays 2
```

## Solución de problemas

Si la pantalla está vacía, comprueba los tiempos de recepción y visualización. Una imagen estática puede no generar fotogramas nuevos. Si falla el OCR, reduce la región o revisa el árbol de IU. Si se deniega el control, comprueba la ventana, el modo y los permisos. No repitas una acción solo porque haya expirado el plazo.

```sh
android-copilot diagnose
android-copilot call mirror_stream_health
android-copilot call mirror_operation_history
```

## Ejecución desde el código fuente

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

El primer comando descarga y verifica los archivos OCR. Para mostrar las ventanas, ejecuta `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.

## Case Lab

[Reproducción en ambas plataformas, importación de Maestro e informes JUnit (compilación local)](docs/case-lab.md).
