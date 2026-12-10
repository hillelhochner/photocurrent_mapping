import time
import threading
import numpy as np
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv
from datetime import datetime
import matplotlib.pyplot as plt

# Import the logic class
from auto_focus import FocusLogic, AutoFocusWindow

# --- CONFIGURATION ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


# ---------------------------------------------------------
# CLASS: ScanManager
# ---------------------------------------------------------
class ScanManager:
    def __init__(self, system):
        self.sys = system
        self.is_running = False
        self.is_paused = False
        self.stop_event = threading.Event()
        self.thread = None
        self.data_callback = None
        self.finished_callback = None

        self.focus_logic = FocusLogic(system)

    def register_callback(self, func):
        self.data_callback = func

    def register_finished_callback(self, func):
        self.finished_callback = func

    def stop_scan(self):
        """Aborts the scan completely."""
        self.is_running = False
        self.stop_event.set()
        self.focus_logic.stop()

    def set_pause(self, paused):
        """Toggles the pause state."""
        self.is_paused = paused

    def move_to_zero_xy(self, callback=None):
        """Moves X and Y to 0, but maintains current Z position."""

        def _move():
            if hasattr(self.sys, 'get_stage_position') and hasattr(self.sys, 'move_stage_absolute'):
                try:
                    current_pos = self.sys.get_stage_position()
                    current_z = current_pos[2]
                    self.sys.move_stage_absolute(0, 0, current_z)
                except Exception as e:
                    print(f"Error moving to zero XY: {e}")

            if callback:
                callback()

        threading.Thread(target=_move, daemon=True).start()

    # --- Scanning Methods ---
    def run_scan_device(self, w, h, step, dwell, mode, fast_axis, data_source="Keithley 2450", af_config=None):
        """
        Main entry point for scanning.
        mode: 'Snake' or 'Raster'
        fast_axis: 'X' or 'Y'
        data_source: 'Keithley 2450' or 'Lock-in Amplifier'
        """
        self._start_thread(0, w, step, 0, h, step, mode, fast_axis, dwell, data_source, af_config)

    def run_scan_by_bounds(self, xs, xe, xst, ys, ye, yst, mode, dwell, data_source="Keithley 2450"):
            """
            Entry point for scans with specific absolute coordinate boundaries.
            Used primarily by the Knife-Edge measurement tool.
            """
            # Automatically determine the fast axis based on which axis is moving
            fast_axis = "X" if xs != xe else "Y"
            mode = mode.capitalize() # Ensures "raster" correctly becomes "Raster"
            
            self._start_thread(xs, xe, xst, ys, ye, yst, mode, fast_axis, dwell, data_source, None)

    def _start_thread(self, xs, xe, xst, ys, ye, yst, mode, fast_axis, dwell, data_source, af_config):
        if self.is_running: return
        self.is_running = True
        self.is_paused = False
        self.stop_event.clear()
        self.thread = threading.Thread(
            target=self._scan_thread_entry,
            args=(xs, xe, xst, ys, ye, yst, mode, fast_axis, dwell, data_source, af_config),
            daemon=True
        )
        self.thread.start()

    def _scan_thread_entry(self, xs, xe, xst, ys, ye, yst, mode, fast_axis, dwell_time, data_source, af_config):
        print(f"--- Starting {mode.upper()} Scan ({fast_axis}-Fast) [Source: {data_source}] ---")

        # Generator now handles both modes and axes
        points = list(self._generate_points(xs, xe, xst, ys, ye, yst, mode, fast_axis))
        total_points = len(points)

        if total_points == 0:
            self.is_running = False
            return

        # Get initial Z
        z_curr = 0.0
        if hasattr(self.sys, 'get_stage_position'):
            try:
                z_curr = self.sys.get_stage_position()[2]
            except:
                pass

        # --- AF Configuration ---
        use_af = False
        af_interval = 2
        af_range = 5.0
        af_step = 0.5

        if af_config and af_config.get('enabled', False):
            use_af = True
            af_interval = int(af_config.get('interval', 2))

        start_time = time.time()
        pause_duration_total = 0.0

        # Time Calculation Variables
        cumulative_af_time = 0.0
        af_events_count = 0
        avg_af_duration = 3.0

        current_line_idx = 0

        # Determine "Line" change based on fast axis
        if len(points) > 0:
            # If X is fast, Y changes denote a new line.
            # If Y is fast, X changes denote a new line.
            prev_slow_val = points[0][1] if fast_axis == 'X' else points[0][0]

        # Count total lines for AF calculation
        unique_slow_vals = set()
        for p in points:
            val = p[1] if fast_axis == 'X' else p[0]
            unique_slow_vals.add(val)
        total_lines = len(unique_slow_vals)

        for i, (x, y) in enumerate(points):
            # --- Stop Check ---
            if self.stop_event.is_set(): break

            # --- Pause Logic ---
            if self.is_paused:
                pause_start = time.time()
                while self.is_paused:
                    if self.stop_event.is_set(): break
                    time.sleep(0.1)
                pause_duration_total += (time.time() - pause_start)

            if self.stop_event.is_set(): break

            # --- Row/Line Change Detection & Auto-Focus Logic ---
            curr_slow_val = y if fast_axis == 'X' else x
            if curr_slow_val != prev_slow_val:
                current_line_idx += 1
                prev_slow_val = curr_slow_val

                if use_af and (current_line_idx % af_interval == 0):
                    print(f"[Auto-Focus] Triggered at Line {current_line_idx}")
                    af_start_t = time.time()
                    z_start = z_curr - (af_range / 2.0)
                    z_end = z_curr + (af_range / 2.0)

                    best_z, _, msg, success = self.focus_logic.run_scan(
                        z_start, z_end, af_step, callback=None)

                    af_duration = time.time() - af_start_t
                    cumulative_af_time += af_duration
                    af_events_count += 1
                    avg_af_duration = cumulative_af_time / af_events_count

                    if success:
                        z_curr = best_z
                        print(f"[Auto-Focus] Success. New Z: {z_curr:.3f}")
                    else:
                        print(f"[Auto-Focus] Warning: {msg}. Keeping Z: {z_curr:.3f}")

            # --- Move to Scan Point ---
            if hasattr(self.sys, 'move_stage_absolute'):
                try:
                    self.sys.move_stage_absolute(x, y, z_curr)
                except:
                    pass

            time.sleep(dwell_time)

            # --- Measure Data ---
            curr, sm_volt = 0.0, 0.0
            pd1, pd2 = 0.0, 0.0
            
            # Switch between instruments based on GUI selection
            if data_source == "Keithley 2450":
                if hasattr(self.sys, 'read_sourcemeter'):
                    try:
                        curr, sm_volt = self.sys.read_sourcemeter()
                    except:
                        pass
            elif data_source == "Lock-in Amplifier":
                if hasattr(self.sys, 'read_lockin'):
                    try:
                        lockin_data = self.sys.read_lockin()
                        
                        # Check if data was actually returned and contains channel keys
                        if lockin_data and 'ch1' in lockin_data:
                            ch1_array = lockin_data['ch1']
                            ch2_array = lockin_data.get('ch2', [0.0]) # fallback to 0 if ch2 is off
                            
                            # Moku returns arrays. Take the average to get a single point.
                            # We map ch1 (usually Magnitude/R or X) to 'curr' so the heatmap plots it
                            if len(ch1_array) > 0:
                                curr = sum(ch1_array) / len(ch1_array)
                            if len(ch2_array) > 0:
                                sm_volt = sum(ch2_array) / len(ch2_array)
                    except Exception as e:
                        print(f"Lock-in read error: {e}")
                        
            if hasattr(self.sys, 'read_detector'):
                try:
                    pd_vals = self.sys.read_detector()
                    if isinstance(pd_vals, (list, tuple)):
                        pd1 = pd_vals[0] if len(pd_vals) > 0 else 0.0
                        pd2 = pd_vals[1] if len(pd_vals) > 1 else 0.0
                    else:
                        pd1 = float(pd_vals)
                except:
                    pass

            # --- Report Data ---
            elapsed_total = time.time() - start_time - pause_duration_total
            points_done = i + 1
            elapsed_scanning = elapsed_total - cumulative_af_time

            if points_done > 0:
                avg_time_per_point = elapsed_scanning / points_done
            else:
                avg_time_per_point = 0

            points_left = total_points - points_done
            est_scan_time_left = points_left * avg_time_per_point

            if use_af:
                lines_left = total_lines - current_line_idx
                af_events_left = lines_left / af_interval
                est_af_time_left = af_events_left * avg_af_duration
            else:
                est_af_time_left = 0

            time_left = est_scan_time_left + est_af_time_left
            progress_pct = points_done / total_points

            if self.data_callback:
                self.data_callback(x, y, z_curr, sm_volt, curr, pd1, pd2,
                                   progress_pct, time_left)

        self.is_running = False
        print("--- Scan Thread Finished ---")
        if not self.stop_event.is_set() and self.finished_callback:
            self.finished_callback()

    def _generate_points(self, xs, xe, xst, ys, ye, yst, mode, fast_axis):
        """
        Generates (x,y) points based on mode (Snake/Raster) and fast axis (X/Y).
        """
        xst = abs(xst)
        yst = abs(yst)

        # Create base arrays
        x_vals = np.arange(xs, xe + xst / 1000.0, xst)
        y_vals = np.arange(ys, ye + yst / 1000.0, yst)

        if fast_axis == 'X':
            # OUTER LOOP: Y (Slow)
            # INNER LOOP: X (Fast)
            for i, y in enumerate(y_vals):
                row_x = x_vals
                # SNAKE LOGIC: Reverse X on odd rows
                if mode == "Snake" and i % 2 == 1:
                    row_x = row_x[::-1]

                for x in row_x:
                    yield x, y

        else:  # fast_axis == 'Y'
            # OUTER LOOP: X (Slow)
            # INNER LOOP: Y (Fast)
            for i, x in enumerate(x_vals):
                col_y = y_vals
                # SNAKE LOGIC: Reverse Y on odd columns
                if mode == "Snake" and i % 2 == 1:
                    col_y = col_y[::-1]

                for y in col_y:
                    yield x, y


# ---------------------------------------------------------
# CLASS: ScanWindow
# ---------------------------------------------------------
class ScanWindow(ctk.CTkToplevel):
    def __init__(self, parent, scanner):
        super().__init__(parent)
        self.scanner = scanner
        self.title("Automated Scan Control")
        self.geometry("1100x850") 

        self.main_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.main_scroll.pack(fill="both", expand=True)

        self._configure_treeview_style()
        self.create_widgets()

        self.lift()
        self.attributes('-topmost', True)
        self.after(10, lambda: self.attributes('-topmost', False))
        self.focus_force()

    def show_help(self):
        help_text = (
            "🗺️ AUTOMATION SCAN: First-Time User Guide\n\n"
            "This window programs the automated mapping routine. The stage will move in a grid, taking electrical and optical readings at every single pixel to build an image.\n\n"
            "1. CONFIGURING THE GRID\n"
            "• Scan Area (Width/Height): The total physical size of your map in micrometers.\n"
            "• Step Size: The distance between pixels. A 0.5 µm step on a 10x10 area means 20x20 pixels (400 total data points). Smaller steps give higher resolution but take exponentially longer.\n"
            "• Dwell Time: How long the stage physically stops and waits at each pixel before taking a reading. If your signal is noisy or uses a Lock-in amplifier, increase this to 0.5s or 1.0s to let the signal stabilize.\n\n"
            "2. SCAN MODE & HARDWARE\n"
            "• Data Source: Choose 'Keithley' for standard DC current mapping, or 'Lock-in' if you are using an optical chopper to measure weak AC signals.\n"
            "• Raster vs. Snake: \n"
            "  - Raster always scans left-to-right (like reading a book). It is slower but prevents 'ghosting' or hysteresis artifacts in the image.\n"
            "  - Snake zig-zags back and forth. It is much faster but requires the stage hardware to be perfectly calibrated.\n\n"
            "3. DYNAMIC FOCUS\n"
            "• Samples are rarely perfectly flat. If you scan a large area (e.g., 50x50 µm), the sample might tilt out of the laser's focal plane. Enable this to let the system periodically run a Z-sweep to re-focus itself during the scan.\n\n"
            "4. RUNNING & PLOTTING\n"
            "• You must check the 'Confirm Origin' box to unlock the Start button—this forces you to verify the stage is currently at the center of the area you want to scan.\n"
            "• Once finished, always 'Plot Heatmap' to immediately verify your data visually before moving the stage."
        )   
        messagebox.showinfo("Automation Scan Help", help_text, parent=self)

    def create_widgets(self):
        self.main_scroll.grid_columnconfigure(0, weight=1)
        self.main_scroll.grid_columnconfigure(1, weight=2)
        self.main_scroll.grid_rowconfigure(0, weight=1)

        # Left Panel
        left_panel = ctk.CTkFrame(self.main_scroll, corner_radius=15)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=15, pady=15)

        ctk.CTkLabel(left_panel, text="Scan Configuration",
                     font=("Roboto Medium", 16)).pack(pady=10)

        ctk.CTkButton(left_panel, text="Help / Instructions", 
                      command=self.show_help, fg_color="#7F8C8D", 
                      hover_color="#95A5A6", height=28).pack(fill="x", padx=10, pady=(0, 10))

        # 1. Scan Mode & Axis
        param_frame = ctk.CTkFrame(left_panel)
        param_frame.pack(fill="x", padx=10, pady=5)
        
        # New Data Source Option
        ctk.CTkLabel(param_frame, text="Data Source:", font=("Roboto", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
        self.cmb_data_source = ctk.CTkComboBox(param_frame, values=["Keithley 2450", "Lock-in Amplifier"])
        self.cmb_data_source.set("Keithley 2450")
        self.cmb_data_source.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(param_frame, text="Scan Mode:", font=("Roboto", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
        self.cmb_mode = ctk.CTkComboBox(param_frame, values=["Snake", "Raster"])
        self.cmb_mode.set("Raster")
        self.cmb_mode.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(param_frame, text="Fast Axis:", font=("Roboto", 12, "bold")).pack(anchor="w", padx=10)
        self.cmb_axis = ctk.CTkComboBox(param_frame, values=["X-Axis", "Y-Axis"])
        self.cmb_axis.set("X-Axis")
        self.cmb_axis.pack(fill="x", padx=10, pady=(5, 10))

        # 2. Dimensions
        dims_frame = ctk.CTkFrame(left_panel)
        dims_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(dims_frame, text="Scan Area (µm)",
                     font=("Roboto", 12, "bold")).pack(pady=2)
        ctk.CTkLabel(dims_frame, text="Width (X):").pack(anchor="w", padx=10)
        self.ent_width = ctk.CTkEntry(dims_frame, placeholder_text="20.0")
        self.ent_width.insert(0, "20.0")
        self.ent_width.pack(fill="x", padx=10)
        ctk.CTkLabel(dims_frame, text="Height (Y):").pack(anchor="w", padx=10)
        self.ent_height = ctk.CTkEntry(dims_frame, placeholder_text="10.0")
        self.ent_height.insert(0, "10.0")
        self.ent_height.pack(fill="x", padx=10, pady=(0, 5))

        # 3. Precision
        prec_frame = ctk.CTkFrame(left_panel)
        prec_frame.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(prec_frame, text="Step & Timing",
                     font=("Roboto", 12, "bold")).pack(pady=2)
        ctk.CTkLabel(prec_frame, text="Step Size (µm):").pack(anchor="w", padx=10)
        self.ent_step = ctk.CTkEntry(prec_frame)
        self.ent_step.insert(0, "0.5")
        self.ent_step.pack(fill="x", padx=10)
        ctk.CTkLabel(prec_frame, text="Dwell Time (s):").pack(anchor="w", padx=10)
        self.ent_dwell = ctk.CTkEntry(prec_frame)
        self.ent_dwell.insert(0, "2.0")
        self.ent_dwell.pack(fill="x", padx=10, pady=(0, 5))

        # 4. Auto Focus Options
        af_frame = ctk.CTkFrame(left_panel, border_color="#3498DB",
                                border_width=1)
        af_frame.pack(fill="x", padx=10, pady=10)
        ctk.CTkLabel(af_frame, text="Dynamic Focus", text_color="#3498DB",
                     font=("Roboto", 12, "bold")).pack(pady=2)

        self.use_af = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(af_frame, text="Enable Auto-Focus",
                        variable=self.use_af).pack(anchor="w", padx=10)

        af_grid = ctk.CTkFrame(af_frame, fg_color="transparent")
        af_grid.pack(fill="x", padx=5, pady=5)

        ctk.CTkLabel(af_grid, text="Every:").grid(row=0, column=0)
        self.ent_af_interval = ctk.CTkEntry(af_grid, width=40)
        self.ent_af_interval.insert(0, "2")
        self.ent_af_interval.grid(row=0, column=1, padx=5)
        ctk.CTkLabel(af_grid, text="Lines").grid(row=0, column=2, padx=5)

        ctk.CTkButton(af_frame, text="Check Focus Now",
                      command=self.open_focus_tool, height=25,
                      fg_color="#555").pack(fill="x", padx=10, pady=5)

        # 5. Start Controls
        ctrl_frame = ctk.CTkFrame(left_panel, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=10, pady=10)
        self.var_verified = tk.BooleanVar(value=False)
        self.chk_verify = ctk.CTkCheckBox(ctrl_frame,
                                          text="Confirm Origin (0,0)",
                                          variable=self.var_verified,
                                          command=self.toggle_start_button)
        self.chk_verify.pack(pady=5)

        self.btn_start = ctk.CTkButton(ctrl_frame, text="START SCAN",
                                       command=self.on_start, state="disabled",
                                       fg_color="#27AE60", height=40)
        self.btn_start.pack(fill="x", pady=5)

        # Stop / Return Row
        stop_row = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        stop_row.pack(fill="x", pady=5)

        self.btn_stop = ctk.CTkButton(stop_row, text="STOP SCAN", command=self.on_stop,
                                      fg_color="#C0392B", width=120)
        self.btn_stop.pack(side="left", padx=(0, 5), expand=True, fill="x")

        ctk.CTkButton(stop_row, text="Return to (0,0)",
                      command=self.on_return_zero, fg_color="#E67E22",
                      hover_color="#D35400", width=120).pack(side="right",
                                                             padx=(5, 0),
                                                             expand=True,
                                                             fill="x")

        # Right Panel
        right_panel = ctk.CTkFrame(self.main_scroll, corner_radius=15)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(0, 15), pady=15)

        status_frame = ctk.CTkFrame(right_panel, fg_color="transparent")
        status_frame.pack(fill="x", padx=15, pady=15)
        self.lbl_status = ctk.CTkLabel(status_frame, text="Status: Ready",
                                       font=("Roboto", 16, "bold"))
        self.lbl_status.pack(side="left")
        self.lbl_timer = ctk.CTkLabel(status_frame, text="Time Left: --:--",
                                      text_color="#3498DB")
        self.lbl_timer.pack(side="right")
        self.progress_bar = ctk.CTkProgressBar(right_panel)
        self.progress_bar.pack(fill="x", padx=20)
        self.progress_bar.set(0)

        # Table Container
        table_container = ctk.CTkFrame(right_panel)
        table_container.pack(fill="both", expand=True, padx=15, pady=5)
        cols = ("x", "y", "current", "pd1", "pd2")
        headers = ["X (µm)", "Y (µm)", "Current (A)", "PD1 (V)", "PD2 (V)"]
        self.tree = ttk.Treeview(table_container, columns=cols,
                                 show="headings", selectmode="browse")
        for col, title in zip(cols, headers):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=90, anchor="center")
        scrollbar = ttk.Scrollbar(table_container, orient="vertical",
                                  command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Plot/Export Buttons
        btn_panel = ctk.CTkFrame(right_panel, fg_color="transparent")
        btn_panel.pack(fill="x", padx=20, pady=15)
        self.btn_export = ctk.CTkButton(btn_panel, text="Export CSV",
                                        command=self.export_to_csv,
                                        state="disabled", fg_color="gray")
        self.btn_export.pack(side="left", fill="x", expand=True, padx=5)
        self.btn_plot = ctk.CTkButton(btn_panel, text="Plot Heatmap",
                                      command=self.plot_current_data,
                                      state="disabled", fg_color="gray")
        self.btn_plot.pack(side="right", fill="x", expand=True, padx=5)

    def _configure_treeview_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#2b2b2b", foreground="white",
                        fieldbackground="#2b2b2b", borderwidth=0,
                        font=('Roboto', 18), rowheight=40)
        style.configure("Treeview.Heading", background="#3a3a3a",
                        foreground="white", relief="flat",
                        font=('Roboto', 20, 'bold'))
        style.map("Treeview", background=[('selected', '#1f538d')])

    def toggle_start_button(self):
        if self.var_verified.get():
            self.btn_start.configure(state="normal")
            self.lbl_status.configure(text="Status: Ready",
                                      text_color="#3498DB")
        else:
            self.btn_start.configure(state="disabled")
            self.lbl_status.configure(text="Status: Verify Origin",
                                      text_color="orange")

    def open_focus_tool(self):
        AutoFocusWindow(self, self.scanner.sys)

    def on_return_zero(self):
        if messagebox.askyesno("Confirm Move", "Move stage to X=0, Y=0 (Keeping Z)?",
                               parent=self):

            self.lbl_status.configure(text="Status: Moving XY...",
                                      text_color="#E67E22")

            def on_movement_done():
                if self.var_verified.get():
                    self.lbl_status.configure(text="Status: Ready",
                                              text_color="#3498DB")
                else:
                    self.lbl_status.configure(text="Status: Verify Origin",
                                              text_color="orange")

                messagebox.showinfo("Done", "Stage returned to X=0, Y=0.",
                                    parent=self)

            self.scanner.move_to_zero_xy(
                callback=lambda: self.after(0, on_movement_done))

    def on_start(self):
        try:
            w = float(self.ent_width.get())
            h = float(self.ent_height.get())
            step = float(self.ent_step.get())
            dwell = float(self.ent_dwell.get())

            # --- NEW PARAMS ---
            mode = self.cmb_mode.get()  # "Snake" or "Raster"
            axis_str = self.cmb_axis.get()  # "X-Axis" or "Y-Axis"
            fast_axis = "X" if "X" in axis_str else "Y"
            data_source = self.cmb_data_source.get() # Read the combobox option

            af_enabled = self.use_af.get()
            af_interval = float(self.ent_af_interval.get())

            af_config = {'enabled': af_enabled, 'interval': af_interval}

        except ValueError:
            messagebox.showerror("Error", "Invalid numeric inputs.", parent=self)
            return

        for item in self.tree.get_children(): self.tree.delete(item)

        self.lbl_status.configure(text=f"Running: {mode.upper()}", text_color="#2ECC71")
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(text="STOP (Pause)", fg_color="#C0392B")
        self.chk_verify.configure(state="disabled")
        self.btn_export.configure(state="disabled", fg_color="gray")
        self.btn_plot.configure(state="disabled", fg_color="gray")
        self.progress_bar.set(0)

        def local_callback(x, y, z, sm_v, sm_i, pd1, pd2, progress, time_left):
            self.after(0,
                       lambda: self._update_gui(x, y, sm_i, pd1, pd2, progress,
                                                time_left))

        def finished_callback():
            self.after(0, self.on_scan_finished)

        self.scanner.register_callback(local_callback)
        self.scanner.register_finished_callback(finished_callback)

        # Call with new parameters including data_source
        self.scanner.run_scan_device(w, h, step, dwell, mode, fast_axis, data_source, af_config)

    def _update_gui(self, x, y, curr, pd1, pd2, progress, time_left):
        self.tree.insert("", 0, values=(
            f"{x:.3f}",
            f"{y:.3f}",
            f"{curr:.3e}",
            f"{pd1:.4f}",
            f"{pd2:.4f}"
        ))

        self.progress_bar.set(progress)
        mins, secs = divmod(int(time_left), 60)
        self.lbl_timer.configure(text=f"Time Left: {mins:02d}:{secs:02d}")

    def on_scan_finished(self):
        self.lbl_status.configure(text="Status: COMPLETED",
                                  text_color="#2ECC71")
        self.lbl_timer.configure(text="Time Left: 00:00")
        self.progress_bar.set(1.0)
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(text="STOP SCAN", fg_color="#C0392B")
        self.chk_verify.configure(state="normal")
        self.var_verified.set(False)
        self.toggle_start_button()
        self.btn_export.configure(state="normal", fg_color="#27AE60")
        self.btn_plot.configure(state="normal", fg_color="#2980B9")

        messagebox.showinfo("Scan Complete", "The automated scan has finished.", parent=self)

    def on_stop(self):
        if not self.scanner.is_running:
            return

        if self.scanner.is_paused:
            self.scanner.set_pause(False)
            self.lbl_status.configure(text="Status: RUNNING", text_color="#2ECC71")
            self.btn_stop.configure(text="STOP (Pause)", fg_color="#C0392B")
        else:
            self.scanner.set_pause(True)
            self.lbl_status.configure(text="Status: PAUSED", text_color="#F39C12")
            self.btn_stop.configure(text="RESUME SCAN", fg_color="#E67E22")

    def export_to_csv(self):
        children = self.tree.get_children()
        if not children: return
        file_path = filedialog.asksaveasfilename(defaultextension=".csv",
                                                 filetypes=[("CSV", "*.csv")],
                                                 title="Save Scan Data",
                                                 parent=self)
        if not file_path: return
        try:
            with open(file_path, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(
                    ["X (um)", "Y (um)", "Current (A)", "PD1 (V)", "PD2 (V)"])
                for item_id in reversed(children): writer.writerow(
                    self.tree.item(item_id)['values'])
            messagebox.showinfo("Success", f"Saved to:\n{file_path}", parent=self)
        except Exception as e:
            messagebox.showerror("Error", f"Failed:\n{e}", parent=self)

    def plot_current_data(self):
        children = self.tree.get_children()
        if not children: messagebox.showwarning("Plot", "No data.", parent=self); return
        raw_data = []
        for item_id in reversed(children): raw_data.append(
            self.tree.item(item_id)['values'])
        try:
            X = np.array([float(row[0]) for row in raw_data])
            Y = np.array([float(row[1]) for row in raw_data])
            Current = np.array([float(row[2]) for row in raw_data])
            PD2_raw = [row[4].replace('%', '') for row in raw_data]
            PD2 = np.array([float(v) for v in PD2_raw])
        except ValueError:
            return

        try:
            p_w = self.ent_width.get()
            p_h = self.ent_height.get()
            p_s = self.ent_step.get()
            p_t = self.ent_dwell.get()
            # New params for title
            p_mode = self.cmb_mode.get()
            p_axis = self.cmb_axis.get()
            p_source = self.cmb_data_source.get()

            title_extra = f"\n({p_mode} | Fast: {p_axis} | Src: {p_source} | Size: {p_w}x{p_h}µm | Step: {p_s}µm | Dwell: {p_t}s)"
        except:
            title_extra = ""

        unique_x = np.unique(X.round(decimals=3))
        num_cols = len(unique_x)
        if num_cols == 0: return
        num_rows = int(np.ceil(len(Current) / num_cols))

        target_length = num_rows * num_cols
        padding_size = target_length - len(Current)
        if padding_size > 0:
            Current = np.pad(Current, (0, padding_size), mode='constant', constant_values=0)
            PD2 = np.pad(PD2, (0, padding_size), mode='constant', constant_values=0)

        img_current = Current.reshape((num_rows, num_cols))
        img_pd2 = PD2.reshape((num_rows, num_cols))

        is_snake = ("Snake" in p_mode) if 'p_mode' in locals() else False
        is_x_fast = ("X" in p_axis) if 'p_axis' in locals() else True

        if is_snake:
            if is_x_fast:
                for i in range(num_rows):
                    if i % 2 == 1:
                        img_current[i, :] = img_current[i, ::-1]
                        img_pd2[i, :] = img_pd2[i, ::-1]
            else:  # Y-Fast Snake
                for j in range(num_cols):
                    if j % 2 == 1:
                        img_current[:, j] = img_current[::-1, j]
                        img_pd2[:, j] = img_pd2[::-1, j]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 5))
        extent = [X.min(), X.max(), Y.min(), Y.max()] if len(Y) > 0 else None

        if not is_x_fast:
            img_current = img_current.T
            img_pd2 = img_pd2.T

        pd2_max = np.max(img_pd2)
        if pd2_max > 0:
            img_pd2_percent = (img_pd2 / pd2_max) * 100
        else:
            img_pd2_percent = img_pd2

        im1 = ax1.imshow(img_current, cmap='jet', origin='lower',
                         extent=extent, aspect='auto', interpolation='gaussian')
        plt.colorbar(im1, ax=ax1, label='Current/Signal')
        ax1.set_title(f"Device Signal{title_extra}")

        im2 = ax2.imshow(img_pd2_percent, cmap='afmhot', origin='lower', extent=extent,
                         aspect='auto', interpolation='gaussian',  vmin=0, vmax=120)
        plt.colorbar(im2, ax=ax2, label='Reflection (%)')
        ax2.set_title(f"Reflection (PD2){title_extra}")

        ax1.invert_xaxis()
        ax2.invert_xaxis()

        plt.tight_layout()
        plt.show()

