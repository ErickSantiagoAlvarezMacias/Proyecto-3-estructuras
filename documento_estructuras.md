# Documento Explicativo: Estructuras de Datos Lineales en el Proyecto

## 1. Propósito del documento
Este documento explica el porqué y el cómo se utilizan las estructuras de datos lineales dentro del software (`ARCHIVOS/interfaz_mecanismo.py`) y el firmware (`ARCHIVOS/sketch_nov12b.ino`) del **Banco Experimental Scott Russell** con **ESP32-S3**[cite: 1, 2].

---

## 2. Estructuras de datos lineales utilizadas

### 2.1. Arreglo dinámico (`list` en Python) — `self.raw_buffer`
- **Ubicación:** `ARCHIVOS/interfaz_mecanismo.py` (`__init__`, `_serial_reader_loop`, `start_motion`, `stop_and_process`, `recalculate_and_plot`, `run_report_tests`)[cite: 1].
- **¿Por qué se usó?** Durante una captura a **200 Hz** (período nominal de $5000\ \mu\text{s}$), la duración exacta de cada ensayo de extensión, retracción o prueba estática varía según el momento en que el usuario presiona **Detener** o se completa la ventana de muestras[cite: 1, 2]. Un arreglo dinámico permite agregar muestras secuenciales sin fijar un tamaño máximo rígido de antemano y conserva el orden temporal exacto de adquisición[cite: 1].
- **¿Cómo se usó?** Cada muestra recibida por el puerto serial se anexa como una tupla `(t_us, raw_as, laser_mm, pwm_sig)` mediante `.append(...)` mientras `self.is_capturing` está activo[cite: 1]. Al detener la captura, se limpia con `.clear()` para iniciar nuevas corridas y se convierte en arreglo numérico (`np.array`) para el desenvolvimiento angular, filtrado Savitzky-Golay (`savgol_filter`), cálculo cinemático y métricas `RMSE`[cite: 1].
- **Complejidad temporal y espacial:** Inserción amortizada al final en $O(1)$, acceso indexado en $O(1)$ y espacio lineal $O(n)$ respecto al número $n$ de muestras capturadas.

### 2.2. Cola FIFO (`queue.Queue` en Python) — `self.diag_queue`
- **Ubicación:** `ARCHIVOS/interfaz_mecanismo.py` (`__init__`, `_serial_reader_loop`, `run_report_tests`)[cite: 1].
- **¿Por qué se usó?** La lectura del puerto serial ocurre en un hilo secundario (`_serial_reader_loop`) de forma asíncrona respecto al hilo principal de la interfaz gráfica (`Tkinter`)[cite: 1]. Una cola **FIFO** (*First-In, First-Out*) sincroniza de manera segura entre hilos la entrega de mensajes de autodiagnóstico (`DIAG:`) emitidos por el ESP32-S3, respetando su orden de llegada[cite: 1, 2].
- **¿Cómo se usó?** Cuando el hilo serial detecta una línea iniciada con `DIAG:`, la inserta en `self.diag_queue.put(...)`[cite: 1]. Posteriormente, `run_report_tests()` vacía mensajes previos y extrae el diagnóstico con `self.diag_queue.get(timeout=1.5)` para mostrar los resultados de las pruebas T1 y T2[cite: 1].
- **Complejidad temporal y espacial:** Operaciones de encolado y desencolado en $O(1)$ amortizado (con sincronización interna segura entre hilos) y memoria $O(m)$ para $m$ mensajes pendientes.

### 2.3. Estructuras lineales en el flujo de adquisición y ejecución (`ESP32-S3` y `Matplotlib`)
- **Ubicación:** `ARCHIVOS/sketch_nov12b.ino` (`setup`, `loop`, `TaskLaser`) y `ARCHIVOS/interfaz_mecanismo.py` (`NavigationToolbar2Tk`)[cite: 1, 2].
- **¿Por qué se usaron?** En un sistema de adquisición en tiempo real a 200 Hz con comunicación serial USB CDC a `115200` baudios, lectura en dos buses I2C (`Wire` para AS5600 y `Wire1` para VL53L0X) y tarea paralela `TaskLaser` en el Núcleo 0, los datos y comandos fluyen de forma secuencial y ordenada, mientras que la barra de navegación de Matplotlib mantiene el historial de vistas/zoom del usuario[cite: 1, 2].
- **¿Cómo se usaron?** El firmware gestiona tramas de telemetría y comandos seriales de forma secuencial en `loop()` mientras `TaskLaser` actualiza de forma continua la medición láser[cite: 2]; en la interfaz, `NavigationToolbar2Tk` administra la navegación de las cuatro gráficas cinemáticas ($x_C$, $v_C$, $a_C$ y $\alpha_{AC}$)[cite: 1].
- **Complejidad temporal y espacial:** Procesamiento por muestra o comando en $O(1)$ y memoria acotada por las definiciones del firmware y el historial de vistas de la figura.

---

## 3. Declaración de uso de Inteligencia Artificial
- **Porcentaje estimado generado/asistido por IA:** `[Indicar porcentaje, por ejemplo: 50% - 60%]`
- **Descripción del aporte:** Se emplearon herramientas de IA como apoyo en la estructuración de la interfaz en Tkinter, asistencia en rutinas de procesamiento/gráficas y redacción de documentación. El diseño físico del banco Scott Russell, la integración electrónica, la calibración experimental, las pruebas T1–T7 y la validación física del modelo cinemático fueron desarrollados por el equipo.
