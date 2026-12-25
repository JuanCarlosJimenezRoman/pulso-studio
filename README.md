# Pulso Studio

Editor local de videos musicales verticales. Carga tu canción, selecciona o importa una ilustración y crea una animación que reacciona a su audio real. No requiere una cuenta, servicios de nube ni API de pago.

## Funciones de la versión 0.2.0

- Cuatro fondos originales incluidos: anime nostálgico, ciudad neón, cine nocturno y minimal cálido.
- Importación de imágenes JPG, PNG o WebP y canciones MP3, M4A, WAV, FLAC, OGG y otros formatos legibles por FFmpeg.
- Recorte de canción por inicio y duración; vista previa y reproducción del fragmento.
- Análisis de frecuencias en 32 bandas, energía RMS, forma de onda, graves y cambios espectrales (onset/ataque). Las barras, el círculo, la onda, el zoom y las partículas utilizan datos de ese audio; no se inventan ritmos.
- Personalización de título, artista, acento, sensibilidad, movimiento de cámara, partículas, tratamiento de color, portada y barra de progreso.
- Exportación MP4 vertical, H.264 + AAC, 720 × 1280 o 1080 × 1920, 24 o 30 fps.
- Descarga y cancelación de la exportación; lotes de hasta 12 fragmentos consecutivos con ZIP de los videos terminados.
- Proyectos portátiles `.pulso`: audio, fondo, portada separada, intervalo, letras y configuración en un solo archivo.
- Letras temporizadas mediante LRC, importación de archivos o marcas manuales durante la reproducción.
- Estimación de BPM por autocorrelación de transitorios, con confianza y detección de señales insuficientes.
- Codificación H.264 mediante NVIDIA NVENC cuando un ensayo real del codificador funciona, con fallback automático a CPU.
- Generación opcional de fondos originales mediante ComfyUI local y checkpoints compatibles. No requiere un proveedor de IA de pago ni descarga automática de modelos.
- Procesamiento local: las imágenes y canciones se almacenan temporalmente en el equipo durante la sesión del servidor. No se descargan canciones de Internet ni se incluyen canciones comerciales en el proyecto.

## Instalación en Windows 11

Requisitos: Python 3.10 o superior (recomendado 3.12), FFmpeg y un navegador moderno (Chrome/Edge/Firefox reciente).

1. Extrae el ZIP o clona el repositorio.
2. Instala Python y FFmpeg si aún no los tienes. FFmpeg debe quedar disponible en el PATH; puedes instalarlo con Winget:

   ```powershell
   winget install -e --id Gyan.FFmpeg
   ```

   Abre una terminal nueva y verifica:

   ```powershell
   python --version
   ffmpeg -version
   ```

3. Ejecuta `start-windows.bat` o, desde PowerShell:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe run.py
   ```

4. Abre **http://127.0.0.1:8765**.

En Linux/macOS se puede usar `python3 -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements.txt` y `python run.py`. Instala FFmpeg con el gestor de paquetes de tu sistema.

## Uso

1. Selecciona una canción desde tu equipo.
2. Elige uno de los cuatro estilos visuales o importa tu imagen. Con una imagen propia la selección de estilo modifica acento, color y tipo de partículas; no transforma la ilustración mediante IA.
3. Elige el visualizador y ajusta sensibilidad, movimiento, título y otros efectos.
4. Establece inicio y duración del fragmento; pulsa reproducir para revisar su sincronía.
5. Elige resolución, FPS y codificador. Pulsa **Exportar MP4**, espera y descarga el resultado.

### Guardar y abrir proyectos

Con una canción cargada, pulsa **Guardar** en el panel Proyecto. El archivo `.pulso` descargado incluye los medios cargados, la portada, las letras temporizadas, los ajustes visuales y el fragmento; no depende de la memoria temporal de la sesión. Puedes transferirlo a otro equipo con Pulso Studio 0.2 y abrirlo desde **Abrir proyecto**. Los fondos integrados se restauran según el estilo. Guarda el archivo antes de cerrar el servidor. No publiques proyectos que contengan material privado.

### Portada y letras

Sube la portada por separado en **Información de canción**, o conserva la miniatura del fondo. En **Letras sincronizadas**, importa un archivo LRC con texto aportado por ti (o pega líneas sin tiempos, reproduce y pulsa **Marcar línea** una vez por cada línea en el momento deseado). Los tiempos se refieren a la posición absoluta de la canción, no al inicio del clip. Un timestamp con texto vacío limpia la línea anterior. Ejemplo ficticio:

```text
[00:03.00] Primer texto de prueba
[00:06.50] Segundo texto
[00:10.00]
```

### Lotes

Selecciona inicio y duración como siempre. En Configuración de salida elige la cantidad de clips consecutivos (máximo 12); cada clip reutiliza los efectos y tiene su propio intervalo de audio. El último se acorta si queda al menos un segundo. Se ejecutan en orden para no saturar la memoria. Puedes cancelar el trabajo, descargar cada MP4 completado o el ZIP del lote. El título se mantiene en todos los clips, pero los nombres dentro del ZIP están numerados.

### Generación local de fondos (opcional)

1. Instala [ComfyUI](https://docs.comfy.org/) y un checkpoint SD 1.5 compatible con los nodos estándar `CheckpointLoaderSimple`, `CLIPTextEncode`, `KSampler`, `VAEDecode` y `SaveImage`. Utiliza modelos obtenidos de una fuente autorizada y revisa sus licencias.
2. Inicia ComfyUI en el mismo equipo en `http://127.0.0.1:8188` (puerto configurable con la variable de entorno `PULSO_COMFY_PORT` antes de iniciar Pulso).
3. En Pulso, selecciona el estilo, abre **Generar con IA local**, pulsa **Detectar modelos**, selecciona el checkpoint y escribe la descripción.
4. Pulsa **Generar imagen**. Pulso envía un workflow de 512 × 896 con 20 pasos y el prompt del estilo al servidor local; el resultado se importa automáticamente como fondo. No instala ComfyUI ni modelos ni envía prompts a Internet.

Para una RTX 2060 de 6 GB, empieza con un modelo SD 1.5 y un workflow ligero; la memoria disponible y el tiempo dependerán del modelo y los ajustes de ComfyUI. Evita generar imágenes y exportar videos por GPU simultáneamente si tienes poca VRAM. Si no tienes ComfyUI, los cuatro fondos originales y la importación siguen funcionando.

Documentación del [servidor y sus rutas](https://docs.comfy.org/development/comfyui-server/comms_routes) y del [formato API](https://docs.comfy.org/development/api-development/workflow-api-format).

### Codificación NVIDIA

En modo Automática, Pulso prueba el encoder `h264_nvenc` mediante una pequeña prueba de video. Si no está disponible o falla en el render, repite con `libx264` y lo indica en el progreso. La GPU acelera únicamente la codificación H.264; Pillow todavía compone los fotogramas en CPU. La disponibilidad depende del FFmpeg instalado y del controlador NVIDIA. No se modifican controladores ni se instala software automáticamente.

Usa música e imágenes para las que tengas autorización de publicación.

## Arquitectura

```text
pulso-studio/
├── app/
│   ├── analysis.py      # decodificación, FFT/RMS por tiempo y BPM estimado
│   ├── comfy.py         # integración opcional de ComfyUI local
│   ├── encoder.py       # detección efectiva de NVENC y fallback
│   ├── lyrics.py        # letras normalizadas por tiempo absoluto
│   ├── projects.py      # empaquetado y restauración de proyectos
│   ├── main.py          # API local, subida, recorte y trabajos de exportación
│   ├── presets.py       # estilos, paletas y partículas
│   └── render.py        # fotogramas deterministas + FFmpeg
├── web/
│   ├── index.html       # interfaz
│   ├── styles.css
│   ├── app.js           # estado, playback, timeline y exportación
│   ├── renderer.js      # previsualización basada en Canvas
│   ├── lyrics.js        # parser LRC y sincronización de letras
│   ├── particles.js
│   └── assets/          # cuatro fondos y fuente Inter
├── tests/
├── requirements.txt
├── requirements-dev.txt
├── run.py
└── start-windows.bat
```

FFmpeg decodifica el audio en muestras mono a 22 050 Hz para análisis. NumPy calcula características a 30 muestras de características por segundo; la vista previa consulta esas características con el tiempo de reproducción y el exportador con el tiempo del fotograma más el inicio del recorte. La pista entregada al MP4 se toma del archivo original cargado, no de las muestras de análisis.

El motor de video usa Pillow, y FFmpeg codifica H.264/AAC. La vista previa en Canvas replica su composición y temporización; pueden existir pequeñas diferencias entre los renderizadores (tipografía, degradado, antialiasing). El servidor escucha exclusivamente en loopback. No lo expongas públicamente: es un editor local, no un servidor multiusuario autenticado.

## Verificación

Instala las dependencias de desarrollo y ejecuta:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las 12 pruebas de Python cubren silencio, alineación temporal de transitorios, cambio visual reactivo, estimación de tempo, letras, portada independiente, formato H.264/AAC, importación de medios, proyecto portátil, rechazo de rutas inseguras, fallback de codificador, exportación por API y lote ZIP. La prueba de ComfyUI utiliza una simulación del intercambio HTTP y no requiere un modelo instalado. Las pruebas de render usan silencio como pista de prueba y no incluyen una canción. Con Node.js también puedes ejecutar `node tests/test_lyrics.mjs` para comprobar el parser LRC de frontend.

## Límites actuales y siguientes pasos

- Audio máximo 150 MB y 15 min, fragmentos de 1 a 300 segundos, imágenes de hasta 24 MB y proyectos de hasta 200 MB.
- Los tiempos de letra los aporta el usuario. No se descargan letras ni se realiza transcripción automática.
- El BPM es una estimación de tempo; puede detectar mitad/doble tempo y no constituye una rejilla de beats. Los efectos se sincronizan con las características temporales reales.
- El proyecto se guarda como archivo descargado; no hay almacenamiento automático ni base de datos de proyectos. Los medios de trabajo temporales desaparecen al cerrar el servidor normalmente.
- ComfyUI y el encoder NVIDIA requieren instalación y hardware compatibles; la comunicación ComfyUI se ha probado con una respuesta simulada, y el fallback CPU con pruebas automatizadas. Falta probar ComfyUI y NVENC en un equipo físico con GPU, así como el flujo visual de navegador y una canción real.
- Una cola de máximo 12 clips pendientes mantiene la seguridad de memoria. No hay exportación de múltiples proyectos independientes simultáneamente.
- Próximas fases: editor de posición/tamaño de elementos, plantillas personalizadas, puntos de sincronización y transición entre fondos, revisión visual de la interfaz y detector de mejor fragmento.

## Subir el proyecto a GitHub

Si ya existe un repositorio vacío, ejecuta en la carpeta extraída:

```bash
git init -b main
git add .
git commit -m "feat: primera versión de Pulso Studio"
git remote add origin https://github.com/TU_USUARIO/pulso-studio.git
git push -u origin main
```

O, con GitHub CLI autenticada, después del commit:

```bash
gh repo create pulso-studio --private --source=. --remote=origin --push
```

No subas archivos con música o datos de otros usuarios. La política de licenciamiento del código queda a decisión del propietario. La fuente Inter incluida se distribuye con su licencia en `web/assets/OFL-Inter.txt`.

