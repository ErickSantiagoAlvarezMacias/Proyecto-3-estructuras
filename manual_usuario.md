# Manual de Usuario — Banco Experimental Scott Russell (ESP32-S3)

## 1. Introducción
Este manual describe cómo preparar, conectar, calibrar y operar el sistema de control y adquisición cinemática para el **Banco Experimental Scott Russell** ($a = 6\text{ in} = 152.4\text{ mm}$), compuesto por el firmware en **ESP32-S3** (`ARCHIVOS/sketch_nov12b.ino`) y la interfaz gráfica en Python (`ARCHIVOS/interfaz_mecanismo.py`).

---

## 2. Requisitos previos

### Hardware
- Microcontrolador **ESP32-S3** conectado vía USB.
- Encoder magnético **AS5600** en bus I2C principal (`SDA = GPIO 8`, `SCL = GPIO 9`, dirección `0x36`).
- Sensor láser **VL53L0X** en bus I2C secundario (`SDA = GPIO 17`, `SCL = GPIO 18`, dirección `0x29`).
- Puente H **L298N** para el actuador (`IN1 = GPIO 7`, `IN2 = GPIO 5`, `ENA = GPIO 6`).

### Software
- **Python 3.10+** con las dependencias de `requirements.txt` (`pyserial`, `numpy`, `pandas`, `scipy`, `matplotlib`).
- **Arduino IDE** (si necesitas cargar o modificar el firmware en el ESP32-S3).

---

## 3. Carga del firmware y puesta en marcha

1. Conecta el ESP32-S3 al computador por USB.
2. En **Arduino IDE**, abre `ARCHIVOS/sketch_nov12b.ino`, instala la librería `Adafruit_VL53L0X` y configura en **Tools**:
   - **Board:** `ESP32S3 Dev Module`
   - **USB CDC On Boot:** `Enabled`
   - **Flash Size:** `16MB (128Mb)`
   - **PSRAM:** `OPI PSRAM`
3. Compila y sube el código a la placa.
4. Ejecuta la interfaz gráfica desde una terminal en la raíz del repositorio:
   ```bash
   python ARCHIVOS/interfaz_mecanismo.py
