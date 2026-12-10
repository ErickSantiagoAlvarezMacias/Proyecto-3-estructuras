# Proyecto-3-estructuras: Banco Experimental Scott Russell

Control, adquisición de datos a **200 Hz**, control de actuador y análisis cinemático de un mecanismo **Scott Russell** ($a = 6\text{ in} = 152.4\text{ mm}$) con **ESP32-S3**, encoder magnético **AS5600**, sensor láser **VL53L0X** y puente H **L298N**, adaptado para el curso de Estructuras de Datos.

## Presentación en video (máx. 5 minutos)
- **Enlace al video:** `[Pegar aquí el enlace de YouTube o Drive]`

## Contenido del repositorio
- `ARCHIVOS/interfaz_mecanismo.py`: Interfaz gráfica de escritorio en Python (`Tkinter` + `Matplotlib`) para conexión serial, monitoreo en vivo, control de movimiento/PWM, filtrado Savitzky-Golay, cálculo de métricas RMSE y exportación (`CSV` y `PNG`/`PDF`).
- `ARCHIVOS/sketch_nov12b.ino`: Firmware en C++/Arduino para ESP32-S3 con ejecución dual-core (`FreeRTOS`), lectura de sensores en dos buses I2C (`Wire` y `Wire1`), modo rampa y comunicación USB CDC a `115200` baudios.
- `requirements.txt`: Dependencias externas de Python para ejecutar la interfaz.
- `.gitignore`: Archivos y carpetas ignorados por Git.
- `documento_estructuras.md`: Documento explicativo sobre el porqué y el cómo de las estructuras de datos lineales en el proyecto.
- `manual_usuario.md`: Manual de usuario para instalación, conexión, calibración y operación.
- `img/`: Imágenes de referencia del mecanismo, el prototipo y los resultados experimentales.

## Estructuras de datos lineales empleadas
El sistema integra estructuras lineales en su flujo de adquisición y procesamiento (con detalle ampliado en `documento_estructuras.md`):
1. **Arreglo dinámico (`list` en Python):** Almacenamiento de muestras capturadas a 200 Hz (`raw_buffer`) y transformación/recorte de series temporales.
2. **Cola FIFO (`queue.Queue` en Python):** Recepción desacoplada de mensajes de diagnóstico (`DIAG:`) desde el hilo de lectura serial hacia la interfaz.
3. **Estructuras lineales asociadas a los buses y tareas del sistema:** Buffers/colas de comunicación serial y tareas de adquisición continua en el firmware ESP32-S3.

## Instalación y ejecución

### 1. Entorno de Python (interfaz gráfica)
Se recomienda Python 3.10 o superior:

git clone https://github.com/ErickSantiagoAlvarezMacias/Proyecto-3-estructuras.git
cd Proyecto-3-estructuras
pip install -r requirements.txt
python ARCHIVOS/interfaz_mecanismo.py

### 2. Firmware en ESP32-S3 (Arduino IDE)
1. Abrir `ARCHIVOS/sketch_nov12b.ino` en Arduino IDE.
2. Instalar la librería `Adafruit_VL53L0X`.
3. Configurar en **Tools**:
   - **Board:** `ESP32S3 Dev Module`
   - **USB CDC On Boot:** `Enabled`
   - **Flash Size:** `16MB (128Mb)`
   - **PSRAM:** `OPI PSRAM`
4. Compilar y cargar a la placa.

## Evidencias del proyecto

### Esquema del mecanismo
![Esquema del mecanismo Scott Russell](img/Mecanismo.jpeg)

### Prototipo físico
![Prototipo del mecanismo Scott Russell](img/proto.jpeg)

### Resultados experimentales
![Gráficas de cinemática y métricas RMSE](img/imagen_2.jpg)

## Uso de herramientas de Inteligencia Artificial
- **Porcentaje estimado generado/asistido por IA:** 70%
- **Alcance del uso de IA:** Apoyo en la estructuración de la interfaz en Tkinter, asistencia en rutinas de procesamiento/gráficas y redacción de documentación. El diseño físico del banco Scott Russell, la calibración experimental, las pruebas T1–T7 y la validación cinemática fueron desarrollados por el equipo.

## Autor
- **Erick Santiago Álvarez Macías** — Ingeniería Mecatrónica, Universidad Nacional de Colombia
