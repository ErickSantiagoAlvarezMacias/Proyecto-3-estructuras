import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import serial
import serial.tools.list_ports
import threading
import queue
import time
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter, medfilt
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

class ScottRussellApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Banco Experimental Scott Russell (a = 6 in = 152.4 mm) - ESP32-S3")
        self.root.geometry("1440x900")

        # Estado de conexión serial y lectura continua
        self.ser = None
        self.is_connected = False
        self.is_capturing = False
        self.reader_running = False
        self.raw_buffer = []
        self.diag_queue = queue.Queue()
        self.processed_df = None

        # Valores crudos en tiempo real
        self.live_raw_as5600 = 0
        self.live_laser_mm = 0
        self.live_status_reg = 0
        self.live_as_ok = False
        self.live_vl_ok = False

        # Parámetros geométricos reales de la maqueta (6 pulgadas = 152.4 mm)
        self.port_var = tk.StringVar(value="COM14")
        self.a_mm_var = tk.DoubleVar(value=152.4)        # OB = AB = BC = 6 in = 152.4 mm (AC = 304.8 mm)
        self.theta0_deg_var = tk.DoubleVar(value=20.15)  # Ángulo retraído (y_A = 105 mm -> 20.15°)
        self.raw0_var = tk.IntVar(value=0)
        self.doffset_mm_var = tk.DoubleVar(value=317.1)  # 286.14 mm + 31 mm = 317.14 mm
        self.invert_dir_var = tk.BooleanVar(value=False)
        self.auto_laser_off_var = tk.BooleanVar(value=True)

        # Control del actuador y filtros
        self.pwm_var = tk.IntVar(value=220)
        self.ramp_mode_var = tk.BooleanVar(value=False)
        self.trim_dead_var = tk.BooleanVar(value=True)   # Recorta zonas muertas y bordes de Savgol (4% a 96%)
        self.savgol_win_var = tk.IntVar(value=41)        # Ventana más suave para eliminar rizado por ML=1
        self.xaxis_mode_var = tk.StringVar(value="time")

        # Textos del Monitor en Tiempo Real
        self.live_angle_str = tk.StringVar(value="--.-- °")
        self.live_raw_str   = tk.StringVar(value="Cuenta: ---- / 4095")
        self.live_mag_str   = tk.StringVar(value="⚪ Esperando conexión...")
        self.live_laser_str = tk.StringVar(value="--- mm")
        self.live_xc_str    = tk.StringVar(value="Posición carro x_C: ---.- mm")
        self.live_vl_str    = tk.StringVar(value="⚪ Esperando conexión...")

        self.status_text = tk.StringVar(value="Desconectado. Verifica el puerto COM y presiona Conectar.")
        self.metrics_text = tk.StringVar(value="Métricas de Error: Esperando captura...")

        self._build_ui()
        self._refresh_ports()
        self._schedule_ui_refresh()

    def _build_ui(self):
        # ================= FILA 1: PANELES DE CONTROL =================
        top_frame = ttk.Frame(self.root, padding=5)
        top_frame.pack(side=tk.TOP, fill=tk.X)

        # 1. Conexión
        conn_box = ttk.LabelFrame(top_frame, text="1. Conexión ESP32-S3", padding=5)
        conn_box.pack(side=tk.LEFT, fill=tk.Y, padx=3)

        ttk.Label(conn_box, text="Puerto:").grid(row=0, column=0, sticky=tk.W)
        self.port_combo = ttk.Combobox(conn_box, textvariable=self.port_var, width=9)
        self.port_combo.grid(row=0, column=1, padx=2)
        ttk.Button(conn_box, text="↻", width=3, command=self._refresh_ports).grid(row=0, column=2)

        self.btn_connect = ttk.Button(conn_box, text="Conectar", command=self.toggle_connection)
        self.btn_connect.grid(row=1, column=0, columnspan=3, sticky=tk.EW, pady=3)

        ttk.Button(conn_box, text="🔍 Pruebas T1–T7 (Informe)", command=self.run_report_tests).grid(
            row=2, column=0, columnspan=3, sticky=tk.EW
        )

        # 2. Geometría (6 in = 152.4 mm) y Calibración Rápida
        geom_box = ttk.LabelFrame(top_frame, text="2. Geometría (6'' = 152.4 mm) y Calibración", padding=5)
        geom_box.pack(side=tk.LEFT, fill=tk.Y, padx=3)

        ttk.Label(geom_box, text="a=OB=AB=BC (mm):").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(geom_box, textvariable=self.a_mm_var, width=7).grid(row=0, column=1, padx=2)

        ttk.Label(geom_box, text="Ángulo θ₀ (°):").grid(row=1, column=0, sticky=tk.W)
        ttk.Entry(geom_box, textvariable=self.theta0_deg_var, width=7).grid(row=1, column=1, padx=2)

        ttk.Label(geom_box, text="Offset Láser D_off (mm):").grid(row=0, column=2, sticky=tk.W, padx=(6, 0))
        ttk.Entry(geom_box, textvariable=self.doffset_mm_var, width=7).grid(row=0, column=3, padx=2)

        ttk.Checkbutton(geom_box, text="Invertir giro AS5600", variable=self.invert_dir_var).grid(
            row=1, column=2, columnspan=2, sticky=tk.W, padx=(6, 0)
        )

        cal_frame = ttk.Frame(geom_box)
        cal_frame.grid(row=2, column=0, columnspan=4, sticky=tk.EW, pady=3)

        ttk.Button(
            cal_frame, text="🎯 Calibrar Retraído (20.15°)",
            command=lambda: self.calibrate_preset(20.15)
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))

        ttk.Button(
            cal_frame, text="🎯 Calibrar Extendido (30.57°)",
            command=lambda: self.calibrate_preset(30.57)
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        # 3. Control del Actuador L298N
        ctrl_box = ttk.LabelFrame(top_frame, text="3. Control Actuador L298N y Captura (200 Hz)", padding=5)
        ctrl_box.pack(side=tk.LEFT, fill=tk.Y, padx=3)

        ttk.Label(ctrl_box, text="PWM (0-255):").grid(row=0, column=0, sticky=tk.W)
        ttk.Spinbox(ctrl_box, from_=0, to=255, textvariable=self.pwm_var, width=5, command=self.send_pwm).grid(
            row=0, column=1, padx=2
        )
        ttk.Button(ctrl_box, text="Fijar PWM", command=self.send_pwm).grid(row=0, column=2, padx=2)

        ttk.Checkbutton(
            ctrl_box, text="Modo Rampa Suave (Ensayo E3)", variable=self.ramp_mode_var, command=self.send_ramp_mode
        ).grid(row=1, column=0, columnspan=3, sticky=tk.W)

        btn_frame = ttk.Frame(ctrl_box)
        btn_frame.grid(row=2, column=0, columnspan=3, sticky=tk.EW, pady=3)

        tk.Button(
            btn_frame, text="⬆ EXTENDER (e)", bg="#2e7d32", fg="white", font=("Segoe UI", 9, "bold"),
            command=lambda: self.start_motion('e')
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        tk.Button(
            btn_frame, text="⬇ RETRAER (r)", bg="#1565c0", fg="white", font=("Segoe UI", 9, "bold"),
            command=lambda: self.start_motion('r')
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        tk.Button(
            btn_frame, text="⏹ DETENER Y GRAFICAR (s)", bg="#c62828", fg="white", font=("Segoe UI", 9, "bold"),
            command=self.stop_and_process
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # 4. Filtros y Exportación
        proc_box = ttk.LabelFrame(top_frame, text="4. Filtros, Ejes y Exportación", padding=5)
        proc_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=3)

        ttk.Label(proc_box, text="Ventana Savgol:").grid(row=0, column=0, sticky=tk.W)
        ttk.Spinbox(proc_box, from_=11, to=151, increment=2, textvariable=self.savgol_win_var, width=5).grid(
            row=0, column=1, sticky=tk.W, padx=2
        )

        ttk.Label(proc_box, text="Eje Horizontal:").grid(row=1, column=0, sticky=tk.W)
        xaxis_combo = ttk.Combobox(
            proc_box, textvariable=self.xaxis_mode_var, values=["time", "theta"], state="readonly", width=8
        )
        xaxis_combo.grid(row=1, column=1, sticky=tk.W, padx=2)
        xaxis_combo.bind("<<ComboboxSelected>>", lambda e: self.recalculate_and_plot())

        ttk.Checkbutton(
            proc_box, text="Recortar topes y bordes (4%-96%)", variable=self.trim_dead_var,
            command=self.recalculate_and_plot
        ).grid(row=2, column=0, columnspan=2, sticky=tk.W)

        ttk.Button(proc_box, text="🔄 Recalcular", command=self.recalculate_and_plot).grid(
            row=0, column=2, padx=4, sticky=tk.EW
        )
        ttk.Button(proc_box, text="💾 Exportar CSV", command=self.export_csv).grid(
            row=1, column=2, padx=4, sticky=tk.EW
        )
        ttk.Button(proc_box, text="🖼 Guardar PNG", command=self.export_png).grid(
            row=2, column=2, padx=4, sticky=tk.EW
        )

        # ================= FILA 2: MONITOR GIGANTE EN TIEMPO REAL =================
        live_frame = tk.Frame(self.root, bg="#1e272e", padx=12, pady=6)
        live_frame.pack(side=tk.TOP, fill=tk.X, padx=6, pady=2)

        # Izquierda: AS5600
        as_panel = tk.Frame(live_frame, bg="#1e272e")
        as_panel.pack(side=tk.LEFT, expand=True, fill=tk.X)

        tk.Label(
            as_panel, text="🧭 ENCODER MAGNÉTICO AS5600 EN PIVOTE O (TIEMPO REAL)",
            bg="#1e272e", fg="#00d2d3", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")

        as_row = tk.Frame(as_panel, bg="#1e272e")
        as_row.pack(anchor="w")
        tk.Label(
            as_row, textvariable=self.live_angle_str,
            bg="#1e272e", fg="#ffffff", font=("Consolas", 22, "bold")
        ).pack(side=tk.LEFT, padx=(0, 14))

        as_sub = tk.Frame(as_row, bg="#1e272e")
        as_sub.pack(side=tk.LEFT)
        tk.Label(as_sub, textvariable=self.live_raw_str, bg="#1e272e", fg="#c8d6e5", font=("Consolas", 10)).pack(anchor="w")
        self.lbl_mag_status = tk.Label(
            as_sub, textvariable=self.live_mag_str, bg="#1e272e", fg="#feca57", font=("Segoe UI", 9, "bold")
        )
        self.lbl_mag_status.pack(anchor="w")

        tk.Frame(live_frame, bg="#576574", width=2, height=48).pack(side=tk.LEFT, padx=18)

        # Derecha: VL53L0X
        vl_panel = tk.Frame(live_frame, bg="#1e272e")
        vl_panel.pack(side=tk.LEFT, expand=True, fill=tk.X)

        tk.Label(
            vl_panel, text="📏 SENSOR LÁSER VL53L0X APUNTANDO A CARRO C (TIEMPO REAL)",
            bg="#1e272e", fg="#ff9f43", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")

        vl_row = tk.Frame(vl_panel, bg="#1e272e")
        vl_row.pack(anchor="w")
        tk.Label(
            vl_row, textvariable=self.live_laser_str,
            bg="#1e272e", fg="#ffffff", font=("Consolas", 22, "bold")
        ).pack(side=tk.LEFT, padx=(0, 14))

        vl_sub = tk.Frame(vl_row, bg="#1e272e")
        vl_sub.pack(side=tk.LEFT)
        tk.Label(
            vl_sub, textvariable=self.live_xc_str, bg="#1e272e", fg="#54a0ff", font=("Consolas", 11, "bold")
        ).pack(anchor="w")
        self.lbl_vl_status = tk.Label(
            vl_sub, textvariable=self.live_vl_str, bg="#1e272e", fg="#feca57", font=("Segoe UI", 9, "bold")
        )
        self.lbl_vl_status.pack(anchor="w")

        # ================= FILA 3: BARRA DE ESTADO Y MÉTRICAS =================
        info_frame = ttk.Frame(self.root, padding=(8, 2))
        info_frame.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(info_frame, textvariable=self.status_text, font=("Segoe UI", 9, "bold"), foreground="#1565c0").pack(
            side=tk.LEFT
        )
        ttk.Label(info_frame, textvariable=self.metrics_text, font=("Consolas", 9), foreground="#2e7d32").pack(
            side=tk.RIGHT
        )

        # ================= FILA 4: GRÁFICAS =================
        self.fig, self.axes = plt.subplots(2, 2, figsize=(13, 6.2), dpi=100)
        self.fig.subplots_adjust(hspace=0.36, wspace=0.22, top=0.93, bottom=0.09, left=0.07, right=0.97)

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        toolbar = NavigationToolbar2Tk(self.canvas, self.root)
        toolbar.update()

        self._init_empty_plots()

    def _init_empty_plots(self):
        titles = [
            "Posición del Deslizador C ($x_C$)",
            "Velocidad Lineal del Deslizador C ($v_C$)",
            "Aceleración Lineal del Deslizador C ($a_C$)",
            "Aceleración Angular del Eslabón AC ($\\alpha_{AC}$)"
        ]
        ylabels = ["Posición $x_C$ [mm]", "Velocidad $v_C$ [mm/s]", "Aceleración $a_C$ [mm/s²]", "$\\alpha_{AC}$ [rad/s²]"]
        xl = "Posición Angular $\\theta$ [°]" if self.xaxis_mode_var.get() == "theta" else "Tiempo $t$ [s]"
        for ax, title, yl in zip(self.axes.flat, titles, ylabels):
            ax.clear()
            ax.set_title(title, fontsize=10, fontweight="bold")
            ax.set_xlabel(xl)
            ax.set_ylabel(yl)
            ax.grid(True, linestyle="--", alpha=0.6)
        self.canvas.draw()

    def _refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        if "COM14" not in ports and "COM13" not in ports:
            ports.insert(0, "COM14")
        self.port_combo["values"] = ports

    def toggle_connection(self):
        if not self.is_connected:
            try:
                port = self.port_var.get().strip()
                self.ser = serial.Serial(port, baudrate=115200, timeout=0.05)
                self.ser.dtr = True
                self.ser.rts = True
                time.sleep(0.3)
                self.ser.reset_input_buffer()
                self.is_connected = True
                self.reader_running = True
                self.btn_connect.config(text="Desconectar")
                self.status_text.set(f"Conectado a {port}. Recibiendo telemetría en tiempo real...")
                threading.Thread(target=self._serial_reader_loop, daemon=True).start()
                self.send_pwm()
                self.send_ramp_mode()
            except Exception as e:
                messagebox.showerror("Error de Conexión", f"No se pudo abrir {self.port_var.get()}:\n{e}")
        else:
            self.is_capturing = False
            self.reader_running = False
            if self.ser and self.ser.is_open:
                try:
                    self.ser.write(b"s\n")
                    time.sleep(0.05)
                    self.ser.close()
                except Exception:
                    pass
            self.is_connected = False
            self.btn_connect.config(text="Conectar")
            self.status_text.set("Desconectado.")

    def _serial_reader_loop(self):
        while self.reader_running and self.is_connected and self.ser and self.ser.is_open:
            try:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    continue

                if line.startswith("LIVE:"):
                    parts = line[5:].split(",")
                    if len(parts) == 5:
                        self.live_raw_as5600 = int(parts[0])
                        self.live_laser_mm   = int(parts[1])
                        self.live_status_reg = int(parts[2])
                        self.live_as_ok      = (int(parts[3]) == 1)
                        self.live_vl_ok      = (int(parts[4]) == 1)

                elif line.startswith("DIAG:"):
                    self.diag_queue.put(line[5:])

                elif not line.startswith("SNAP:"):
                    parts = line.split(",")
                    if len(parts) == 4:
                        t_us = int(parts[0])
                        raw_as = int(parts[1])
                        laser_mm = float(parts[2])
                        pwm_sig = int(parts[3])

                        self.live_raw_as5600 = raw_as
                        self.live_laser_mm = int(laser_mm)

                        if self.is_capturing:
                            self.raw_buffer.append((t_us, raw_as, laser_mm, pwm_sig))
            except Exception:
                pass

    def _schedule_ui_refresh(self):
        if self.is_connected:
            try:
                theta0 = float(self.theta0_deg_var.get())
                raw0 = int(self.raw0_var.get())
                sign_dir = -1.0 if self.invert_dir_var.get() else 1.0

                delta_raw = self.live_raw_as5600 - raw0
                if delta_raw > 2048:
                    delta_raw -= 4096
                elif delta_raw < -2048:
                    delta_raw += 4096

                current_deg = theta0 + sign_dir * delta_raw * (360.0 / 4096.0)
                self.live_angle_str.set(f"{current_deg:6.2f} °")
                self.live_raw_str.set(f"Cuenta cruda: {self.live_raw_as5600:4d} / 4095")

                if not self.live_as_ok:
                    self.live_mag_str.set("🔴 ERROR I2C AS5600 (Pines 8 y 9)")
                    self.lbl_mag_status.config(fg="#ff6b6b")
                else:
                    md = (self.live_status_reg >> 5) & 1
                    ml = (self.live_status_reg >> 4) & 1
                    mh = (self.live_status_reg >> 3) & 1
                    if md == 1 and ml == 0 and mh == 0:
                        self.live_mag_str.set("🟢 IMÁN DETECTADO OK (MD=1)")
                        self.lbl_mag_status.config(fg="#1dd1a1")
                    elif ml == 1:
                        self.live_mag_str.set("⚠️ IMÁN DÉBIL / LEJOS (ML=1) - Leyendo")
                        self.lbl_mag_status.config(fg="#feca57")
                    elif mh == 1:
                        self.live_mag_str.set("⚠️ IMÁN MUY CERCA (MH=1)")
                        self.lbl_mag_status.config(fg="#feca57")
                    else:
                        self.live_mag_str.set("🔴 SIN IMÁN DETECTADO (MD=0)")
                        self.lbl_mag_status.config(fg="#ff6b6b")

                doff = float(self.doffset_mm_var.get())
                xc_live = doff - float(self.live_laser_mm)
                self.live_laser_str.set(f"{self.live_laser_mm:4d} mm")
                self.live_xc_str.set(f"Posición carro x_C: {xc_live:6.1f} mm")

                if self.live_vl_ok and self.live_laser_mm > 0:
                    self.live_vl_str.set("🟢 LÁSER VL53L0X ACTIVO OK")
                    self.lbl_vl_status.config(fg="#1dd1a1")
                elif self.live_vl_ok and self.live_laser_mm == 0:
                    self.live_vl_str.set("⚠️ LÁSER CONECTADO (Fuera de rango)")
                    self.lbl_vl_status.config(fg="#feca57")
                else:
                    self.live_vl_str.set("🔴 ERROR I2C LÁSER (Pines 17 y 18)")
                    self.lbl_vl_status.config(fg="#ff6b6b")

            except Exception:
                pass

        self.root.after(80, self._schedule_ui_refresh)

    def _send_cmd(self, cmd_str):
        if self.is_connected and self.ser and self.ser.is_open:
            self.ser.write((cmd_str.strip() + "\n").encode("utf-8"))

    def send_pwm(self):
        self._send_cmd(f"p{int(self.pwm_var.get())}")

    def send_ramp_mode(self):
        self._send_cmd(f"m{1 if self.ramp_mode_var.get() else 0}")

    def calibrate_preset(self, angle_deg):
        """Fija el ángulo de referencia (20.15° retraído o 30.57° extendido) y calibra encoder + láser."""
        if not self.is_connected:
            messagebox.showwarning("Aviso", "Conecta primero la ESP32-S3.")
            return

        self.theta0_deg_var.set(angle_deg)
        raw_val = self.live_raw_as5600
        laser_val = float(self.live_laser_mm)
        self.raw0_var.set(raw_val)

        a_mm = float(self.a_mm_var.get())
        theta0_rad = np.radians(angle_deg)
        xc0_mm = 2.0 * a_mm * np.cos(theta0_rad)
        doff = xc0_mm + laser_val
        self.doffset_mm_var.set(round(doff, 2))

        self.status_text.set(
            f"Calibrado en θ₀ = {angle_deg:.2f}° (Cuenta={raw_val}) | "
            f"x_C0 = {xc0_mm:.1f} mm | Láser = {laser_val:.0f} mm -> D_off = {doff:.1f} mm"
        )

    def start_motion(self, direction_char):
        if not self.is_connected:
            messagebox.showwarning("Aviso", "Conecta primero la ESP32-S3.")
            return
        if self.raw0_var.get() == 0 and self.live_raw_as5600 != 0:
            # Si extiende, asume que arranca abajo (20.15°); si retrae, arriba (30.57°)
            default_ang = 20.15 if direction_char == 'e' else 30.57
            self.calibrate_preset(default_ang)

        self.send_pwm()
        self.send_ramp_mode()
        self.raw_buffer.clear()
        self.is_capturing = True
        self._send_cmd(direction_char)
        accion = "EXTENDIENDO (20.15° -> 30.57°)" if direction_char == 'e' else "RETRAYENDO (30.57° -> 20.15°)"
        self.status_text.set(f"Capturando a 200 Hz — {accion}... Presiona DETENER cuando llegue al tope.")

    def stop_and_process(self):
        if self.is_connected:
            self._send_cmd("s")
            if self.ramp_mode_var.get():
                time.sleep(0.45)
            else:
                time.sleep(0.08)
        self.is_capturing = False
        n_samples = len(self.raw_buffer)
        if n_samples < 25:
            self.status_text.set(f"Detenido ({n_samples} muestras). Muy pocos datos para procesar.")
            return
        self.status_text.set(f"Captura finalizada ({n_samples} muestras). Procesando cinemática...")
        self.recalculate_and_plot()

    def recalculate_and_plot(self):
        if len(self.raw_buffer) < 25:
            return

        data = np.array(self.raw_buffer, dtype=float)
        t_us = data[:, 0]
        raw_as = data[:, 1]
        laser_mm = data[:, 2]
        pwm_sig = data[:, 3]

        t_s = (t_us - t_us[0]) * 1e-6
        dt_mean = np.mean(np.diff(t_s))
        if dt_mean <= 0:
            dt_mean = 0.005

        # Parámetros geométricos: a = 152.4 mm -> L_AC = 2*a = 304.8 mm
        a_mm = float(self.a_mm_var.get())
        L_ac = 2.0 * a_mm
        theta0_rad = np.radians(float(self.theta0_deg_var.get()))
        raw0 = int(self.raw0_var.get()) if self.raw0_var.get() != 0 else int(raw_as[0])
        sign_dir = -1.0 if self.invert_dir_var.get() else 1.0

        # Desenvolver ángulo del AS5600 y aplicar filtro de mediana (5 muestras) para limpiar saltos LSB
        raw_unwrapped = np.unwrap(raw_as * (2.0 * np.pi / 4096.0)) * (4096.0 / (2.0 * np.pi))
        raw_clean = medfilt(raw_unwrapped, kernel_size=5)
        delta_counts = raw_clean - raw0
        theta_exp_rad = theta0_rad + sign_dir * delta_counts * (2.0 * np.pi / 4096.0)

        # Auto-detección de sentido: al EXTENDER (pwm > 0) el ángulo theta DEBE aumentar
        # Si el usuario no marcó "Invertir giro" y al extender el ángulo disminuyó, lo corrige solo
        mean_pwm = np.mean(pwm_sig)
        total_delta_theta = theta_exp_rad[-1] - theta_exp_rad[0]
        if abs(total_delta_theta) > np.radians(2.0):
            if (mean_pwm > 0 and total_delta_theta < 0) or (mean_pwm < 0 and total_delta_theta > 0):
                theta_exp_rad = theta0_rad - sign_dir * delta_counts * (2.0 * np.pi / 4096.0)

        # Ventana Savitzky-Golay sobre toda la señal antes de recortar bordes (evita el pico en t=0 y t=final)
        win = int(self.savgol_win_var.get())
        if win % 2 == 0:
            win += 1
        if win >= len(t_s):
            win = len(t_s) - 1 if (len(t_s) - 1) % 2 == 1 else len(t_s) - 2
        win = max(11, win)

        theta_smooth = savgol_filter(theta_exp_rad, window_length=win, polyorder=3, deriv=0)
        omega_exp    = savgol_filter(theta_exp_rad, window_length=win, polyorder=3, deriv=1, delta=dt_mean)
        alpha_ob_exp = savgol_filter(theta_exp_rad, window_length=win, polyorder=3, deriv=2, delta=dt_mean)

        # Recorte inteligente por porcentaje de excursión (4% a 96% del recorrido angular)
        # Elimina el tiempo muerto antes de arrancar, el tope final en t=4.4s y los artefactos de borde de Savgol
        if self.trim_dead_var.get() and len(t_s) > 50:
            th_start = np.median(theta_smooth[:10])
            th_end   = np.median(theta_smooth[-10:])
            excursion = abs(th_end - th_start)

            if excursion > np.radians(1.5):
                # Normalizar progreso del movimiento de 0.0 (inicio) a 1.0 (tope final)
                progress = (theta_smooth - th_start) / (th_end - th_start)
                low_cut  = 0.02 if self.ramp_mode_var.get() else 0.04
                high_cut = 0.98 if self.ramp_mode_var.get() else 0.96

                valid_indices = np.where((progress >= low_cut) & (progress <= high_cut))[0]
                if len(valid_indices) > 30:
                    i0 = valid_indices[0]
                    i1 = valid_indices[-1] + 1
                    t_us = t_us[i0:i1]
                    t_s  = t_s[i0:i1] - t_s[i0]
                    raw_as = raw_as[i0:i1]
                    laser_mm = laser_mm[i0:i1]
                    pwm_sig = pwm_sig[i0:i1]
                    theta_smooth = theta_smooth[i0:i1]
                    omega_exp    = omega_exp[i0:i1]
                    alpha_ob_exp = alpha_ob_exp[i0:i1]

        # 1. Cinemática Experimental Indirecta (AS5600 en O)
        xc_exp_as5600 = L_ac * np.cos(theta_smooth)
        vc_exp_as5600 = -L_ac * omega_exp * np.sin(theta_smooth)
        ac_exp_as5600 = -L_ac * (alpha_ob_exp * np.sin(theta_smooth) + (omega_exp ** 2) * np.cos(theta_smooth))
        alpha_ac_exp  = -alpha_ob_exp

        # 2. Modelo Analítico (en función de la velocidad de entrada del actuador v_A)
        ya_exp = L_ac * np.sin(theta_smooth)

        if not self.ramp_mode_var.get():
            coeffs = np.polyfit(t_s, ya_exp, 1)
            va_teo = np.full_like(t_s, coeffs[0])
            aa_teo = np.zeros_like(t_s)
            ya_teo = np.polyval(coeffs, t_s)
        else:
            win_ramp = min(len(t_s) - (1 if len(t_s) % 2 == 0 else 0), max(31, win))
            ya_teo = savgol_filter(ya_exp, window_length=win_ramp, polyorder=3, deriv=0)
            va_teo = savgol_filter(ya_exp, window_length=win_ramp, polyorder=3, deriv=1, delta=dt_mean)
            aa_teo = savgol_filter(ya_exp, window_length=win_ramp, polyorder=3, deriv=2, delta=dt_mean)

        ratio = np.clip(ya_teo / L_ac, -0.98, 0.98)
        theta_teo_rad = np.arcsin(ratio)
        cos_t = np.cos(theta_teo_rad)
        sin_t = np.sin(theta_teo_rad)
        tan_t = np.tan(theta_teo_rad)

        xc_teo       = L_ac * cos_t
        vc_teo       = -va_teo * tan_t
        ac_teo       = -aa_teo * tan_t - (va_teo ** 2) / (L_ac * (cos_t ** 3))
        alpha_ac_teo = -aa_teo / (L_ac * cos_t) - ((va_teo ** 2) * sin_t) / ((L_ac ** 2) * (cos_t ** 3))

        # 3. Cinemática Experimental Directa (Láser VL53L0X con centrado de D_offset)
        if self.auto_laser_off_var.get() and np.any(laser_mm > 5):
            valid_l = laser_mm > 5
            doff = float(np.median(xc_teo[valid_l] + laser_mm[valid_l]))
            self.doffset_mm_var.set(round(doff, 2))
        else:
            doff = float(self.doffset_mm_var.get())

        xc_exp_laser = doff - laser_mm

        # Métricas RMSE
        rmse_x = np.sqrt(np.mean((xc_exp_as5600 - xc_teo) ** 2))
        rmse_x_laser = np.sqrt(np.mean((xc_exp_laser - xc_teo) ** 2))
        rmse_v = np.sqrt(np.mean((vc_exp_as5600 - vc_teo) ** 2))
        rmse_a = np.sqrt(np.mean((ac_exp_as5600 - ac_teo) ** 2))
        rmse_alpha = np.sqrt(np.mean((alpha_ac_exp - alpha_ac_teo) ** 2))

        delta_theta_deg = np.degrees(np.max(theta_smooth) - np.min(theta_smooth))
        va_mean = np.mean(va_teo)
        self.metrics_text.set(
            f"Δθ = {delta_theta_deg:.2f}° | v_A = {va_mean:.2f} mm/s | RMSE -> x_C(AS): {rmse_x:.2f} mm | "
            f"x_C(Láser): {rmse_x_laser:.2f} mm | v_C: {rmse_v:.2f} mm/s | a_C: {rmse_a:.2f} mm/s²"
        )

        self.processed_df = pd.DataFrame({
            "t_us": t_us,
            "t_s": t_s,
            "cuenta_cruda_AS5600": raw_as,
            "distancia_mm_VL53L0X": laser_mm,
            "pwm_con_signo": pwm_sig,
            "theta_exp_deg": np.degrees(theta_smooth),
            "theta_teo_deg": np.degrees(theta_teo_rad),
            "xC_teo_mm": xc_teo,
            "xC_exp_AS5600_mm": xc_exp_as5600,
            "xC_exp_VL53L0X_mm": xc_exp_laser,
            "vC_teo_mms": vc_teo,
            "vC_exp_AS5600_mms": vc_exp_as5600,
            "aC_teo_mms2": ac_teo,
            "aC_exp_AS5600_mms2": ac_exp_as5600,
            "alpha_AC_teo_rads2": alpha_ac_teo,
            "alpha_AC_exp_rads2": alpha_ac_exp
        })

        use_theta_axis = (self.xaxis_mode_var.get() == "theta")
        if use_theta_axis and delta_theta_deg < 0.5:
            use_theta_axis = False

        if use_theta_axis:
            x_axis = np.degrees(theta_smooth)
            x_label = "Posición Angular del Mecanismo $\\theta$ [°]"
        else:
            x_axis = t_s
            x_label = "Tiempo $t$ [s]"

        ax1, ax2, ax3, ax4 = self.axes.flat
        for ax in self.axes.flat:
            ax.clear()
            ax.grid(True, linestyle="--", alpha=0.6)
            ax.set_xlabel(x_label)

        # Gráfica 1: Posición x_C
        ax1.plot(x_axis, xc_teo, 'k-', lw=2.2, label="Analítica ($2a\\cos\\theta$)")
        ax1.plot(x_axis, xc_exp_as5600, 'r--', lw=1.8, label="Exp. Indirecta (AS5600)")
        ax1.plot(x_axis, xc_exp_laser, 'b.', markersize=4, alpha=0.65, label="Exp. Directa (VL53L0X)")
        ax1.set_title(
            f"Posición del Punto C ($x_C$) — RMSE(AS): {rmse_x:.2f} mm | RMSE(Láser): {rmse_x_laser:.2f} mm",
            fontsize=9.5, fontweight="bold"
        )
        ax1.set_ylabel("Posición $x_C$ [mm]")
        ax1.legend(loc="best", fontsize=8)

        # Gráfica 2: Velocidad v_C
        ax2.plot(x_axis, vc_teo, 'k-', lw=2.2, label="Analítica ($-v_A\\tan\\theta$)")
        ax2.plot(x_axis, vc_exp_as5600, 'r--', lw=1.6, label="Experimental (AS5600 + Savgol)")
        ax2.set_title(f"Velocidad del Punto C ($v_C$) — RMSE: {rmse_v:.2f} mm/s", fontsize=9.5, fontweight="bold")
        ax2.set_ylabel("Velocidad $v_C$ [mm/s]")
        ax2.legend(loc="best", fontsize=8)

        # Gráfica 3: Aceleración a_C
        ax3.plot(x_axis, ac_teo, 'k-', lw=2.2, label="Analítica")
        ax3.plot(x_axis, ac_exp_as5600, 'g--', lw=1.6, label="Experimental (AS5600 + Savgol)")
        ax3.set_title(f"Aceleración del Punto C ($a_C$) — RMSE: {rmse_a:.2f} mm/s²", fontsize=9.5, fontweight="bold")
        ax3.set_ylabel("Aceleración $a_C$ [mm/s²]")
        ax3.legend(loc="best", fontsize=8)

        # Gráfica 4: Aceleración Angular alpha_AC
        ax4.plot(x_axis, alpha_ac_teo, 'k-', lw=2.2, label="Analítica ($\\alpha_{AC}$)")
        ax4.plot(x_axis, alpha_ac_exp, 'm--', lw=1.6, label="Experimental ($-\\ddot{\\theta}_{OB}$)")
        ax4.set_title(
            f"Aceleración Angular Eslabón AC ($\\alpha_{{AC}}$) — RMSE: {rmse_alpha:.4f} rad/s²",
            fontsize=9.5, fontweight="bold"
        )
        ax4.set_ylabel("$\\alpha_{AC}$ [rad/s²]")
        ax4.legend(loc="best", fontsize=8)

        self.canvas.draw()

    def run_report_tests(self):
        if not self.is_connected:
            messagebox.showwarning("Aviso", "Conecta primero la ESP32-S3.")
            return

        self.status_text.set("Ejecutando pruebas T1, T2, T3 y T7 (~5 segundos)...")
        self.root.update()

        while not self.diag_queue.empty():
            self.diag_queue.get()

        self._send_cmd("d")
        diag_line = "No recibido"
        try:
            diag_line = self.diag_queue.get(timeout=1.5)
        except queue.Empty:
            pass

        self.raw_buffer.clear()
        self.is_capturing = True
        self._send_cmd("t")

        t0 = time.time()
        while len(self.raw_buffer) < 1000 and (time.time() - t0) < 6.5:
            time.sleep(0.05)
            self.root.update()

        self._send_cmd("s")
        self.is_capturing = False

        if len(self.raw_buffer) < 100:
            messagebox.showerror("Error", "No se recibieron suficientes muestras para T3/T7.")
            return

        arr = np.array(self.raw_buffer[:1000], dtype=float)
        t_us = arr[:, 0]
        raw_counts = arr[:, 1]
        laser_mm = arr[:, 2]

        std_counts = np.std(raw_counts)
        std_deg = std_counts * (360.0 / 4096.0)
        std_laser = np.std(laser_mm)

        dt_us = np.diff(t_us)
        mean_dt_us = np.mean(dt_us)
        std_dt_us = np.std(dt_us)
        freq_hz = 1e6 / mean_dt_us if mean_dt_us > 0 else 0.0

        report_str = (
            "=========================================================\n"
            "  RESULTADOS EXPERIMENTALES PRUEBAS T1, T2, T3 y T7\n"
            "=========================================================\n\n"
            f"[T1 y T2 - Buses I2C y Registro STATUS 0x0B del AS5600]\n"
            f"  {diag_line}\n\n"
            f"[T3 - Ruido Estático en Reposo ({len(arr)} muestras)]\n"
            f"  - Desviación estándar AS5600 (σ_raw) : {std_counts:.3f} cuentas LSB\n"
            f"  - Desviación estándar AS5600 (σ_θ)   : {std_deg:.4f}°\n"
            f"  - Desviación estándar VL53L0X (σ_d)  : {std_laser:.3f} mm\n\n"
            f"[T7 - Estabilidad Temporal de Muestreo Dual-Core]\n"
            f"  - Periodo medio Δt                   : {mean_dt_us:.2f} µs (Objetivo: 5000 µs)\n"
            f"  - Jitter (Desviación estándar σ_Δt)  : {std_dt_us:.2f} µs\n"
            f"  - Frecuencia efectiva real           : {freq_hz:.2f} Hz (Objetivo: 200.0 Hz)\n"
        )

        self.status_text.set("Pruebas T1–T7 completadas.")
        win = tk.Toplevel(self.root)
        win.title("Resultados Pruebas T1–T7 (Sección 7.3 del Informe)")
        win.geometry("640x420")
        txt = tk.Text(win, font=("Consolas", 10), padx=10, pady=10)
        txt.pack(fill=tk.BOTH, expand=True)
        txt.insert(tk.END, report_str)

    def export_csv(self):
        if self.processed_df is None:
            messagebox.showwarning("Sin datos", "Primero realiza un ensayo.")
            return
        filepath = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if filepath:
            self.processed_df.to_csv(filepath, index=False, float_format="%.6f")
            messagebox.showinfo("Exportado", f"Guardado en:\n{filepath}")

    def export_png(self):
        if self.processed_df is None:
            messagebox.showwarning("Sin gráficas", "Primero realiza un ensayo.")
            return
        filepath = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png"), ("PDF", "*.pdf")])
        if filepath:
            self.fig.savefig(filepath, dpi=300)
            messagebox.showinfo("Guardado", f"Gráfica guardada en:\n{filepath}")

if __name__ == "__main__":
    root = tk.Tk()
    app = ScottRussellApp(root)
    root.mainloop()
