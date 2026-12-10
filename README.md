# Proyecto-3-estructuras
Control, adquisición a 200 Hz y análisis cinemático de mecanismo Scott Russell (ESP32-S3, AS5600, VL53L0X) con estructuras de datos lineales.


# Banco Experimental Scott Russell — Control, Adquisición y Análisis Cinemático

Proyecto de software y firmware para la adquisición de datos en tiempo real (200 Hz), control de actuador y análisis cinemático de un mecanismo Scott Russell ($a = 6\text{ in} = 152.4\text{ mm}$), adaptado para el curso de Estructuras de Datos a partir de un banco experimental instrumentado con **ESP32-S3**, encoder magnético **AS5600**, sensor láser **VL53L0X** y puente H **L298N**.

## Presentación en video (máx. 5 minutos)
- **Enlace al video:** `[Pegar aquí el enlace de YouTube o Drive]`

## Contenido del repositorio
- `ARCHIVOS/interfaz_mecanismo.py`: Interfaz gráfica de escritorio en Python (`Tkinter` + `Matplotlib`) para conexión serial, monitoreo en vivo, control de movimiento/PWM, filtrado Savitzky-Golay, cálculo de métricas RMSE y exportación de datos (`CSV` y `PNG`/`PDF`).
- `ARCHIVOS/sketch_nov12b.ino`: Firmware en C++/Arduino para ESP32-S3 con ejecución dual-core (`FreeRTOS`), lectura de sensores en dos buses I2C (`Wire` y `Wire1`), rampa de velocidad y comunicación USB CDC a `115200` baudios.
- `requirements.txt`: Dependencias externas de Python necesarias para ejecutar la interfaz.
- `.gitignore`: Reglas para excluir archivos temporales, entornos virtuales y compilados.
- `docs/documento_estructuras.md`: Explicación del porqué y cómo se utilizan las estructuras de datos lineales en el proyecto.
- `docs/manual_usuario.md`: Guía paso a paso para instalar, conectar, calibrar y operar el sistema.

## Estructuras de datos lineales empleadas
El sistema integra estructuras lineales en su flujo de adquisición y procesamiento de señales (con detalle ampliado en `docs/documento_estructuras.md`):
1. **Arreglo dinámico (`list` en Python):** Almacenamiento de muestras capturadas a 200 Hz (`raw_buffer`) y transformación/recorte de series temporales.
2. **Cola FIFO (`queue.Queue` en Python):** Recepción desacoplada de mensajes de diagnóstico (`DIAG:`) desde el hilo de lectura serial hacia la interfaz.
3. **Estructuras lineales asociadas a los buses y tareas del sistema:** Buffers/colas de comunicación serial y tareas de adquisición continua en el firmware ESP32-S3.

## Instalación y ejecución

### 1. Entorno de Python (interfaz gráfica)
Se recomienda Python 3.10 o superior:

## Evidencias del proyecto

### Esquema del mecanismo
![Esquema del mecanismo Scott Russell](img/Mecanismo.jpeg)

### Prototipo físico
![Prototipo del mecanismo Scott Russell](img/proto.jpeg)

### Resultados experimentales
![Gráficas de cinemática y métricas RMSE](img/imagen_2.jpg)
```bash
git clone [https://github.com/](https://github.com/)[tu-usuario]/Proyecto-3-estructuras.git
cd Proyecto-3-estructuras
pip install -r requirements.txt
python ARCHIVOS/interfaz_mecanismo.py




