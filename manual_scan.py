import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import threading
import subprocess
import os

# --- CONFIGURATION ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


# ---------------------------------------------------------
# CLASS: PiezoControlApp
# Description: Main GUI for Manual Control (Jogging/Moving the stage).
# ---------------------------------------------------------
class PiezoControlApp(ctk.CTkToplevel):
    def __init__(self, parent, controller, scanner):
        super().__init__(parent)
        self.sys = controller
        self.scanner = scanner
        # Register callback to receive live data updates (for display only)
        self.scanner.register_callback(self.on_scan_data_received)

        self.title("Manual Control Interface")
        self.geometry("950x750")

        self.header_font = ("Roboto Medium", 16)
        self.label_font = ("Roboto", 12)
        self.val_font = ("Roboto Mono", 13)

        # --- SCROLLABLE WRAPPER ---
        self.main_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.main_scroll.pack(fill="both", expand=True)

        self.create_widgets()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.update_status_display()

        # --- Bring Window to Front ---
        self.lift()
        self.attributes('-topmost', True)
        self.after(10, lambda: self.attributes('-topmost', False))
        self.focus_force()

    def show_help(self):
        help_text = (
            "🕹️ MANUAL CONTROL: First-Time User Guide\n\n"
            "This window acts as your digital joystick. You will use this to navigate your sample under the microscope objective before running any automated scans.\n\n"
            "1. UNDERSTANDING THE STAGE POSITION\n"
            "• The X, Y, and Z values are in micrometers (µm). For context, a human hair is about 100 µm thick. The stage moves via piezoelectric crystals, which are controlled by the displayed Voltages. \n\n"
            "2. JOGGING THE STAGE (Moving safely)\n"
            "• Step Size: Always start with a small step (e.g., 1.0 µm or 5.0 µm). Only use 50.0 µm if you know you are far from your target.\n"
            "• Z-Axis Warning: Be extremely careful moving Z+. Moving too far up will crash your sample into the fragile glass objective lens! Always watch the physical setup or camera when moving Z.\n\n"
            "3. ZEROING THE STAGE (Setting Home)\n"
            "• Clicking 'ZERO STAGE' does NOT physically move the stage to the center of its travel. Instead, it resets the software coordinates to (0.0, 0.0, 0.0) right where it currently sits. Do this once you have found the exact spot on your sample you want to scan.\n\n"
            "4. SOURCE METER BIAS\n"
            "• Before running a 2-hour scan, ensure your sample actually works. Enter a safe Voltage (e.g., 0.1V), click 'Set Bias', and toggle the Output to 'ON'. Check the Hardware Monitor on the right: if the current reads in the PicoAmps (e-12) or lower, your electrical probes might be disconnected or scratched.\n\n"
            "5. CAMERA VIEWER\n"
            "• Click this to open the live video feed. Use the camera to roughly position your sample under the laser spot before relying on the high-precision piezo numbers."
        )
        messagebox.showinfo("Manual Control Help", help_text, parent=self)

    def create_widgets(self):
        # Attach columns to self.main_scroll instead of self
        self.main_scroll.grid_columnconfigure(0, weight=3)
        self.main_scroll.grid_columnconfigure(1, weight=1)
        self.main_scroll.grid_rowconfigure(0, weight=1)

        left_col = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)

        right_col = ctk.CTkFrame(self.main_scroll, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(0, 20), pady=20)

        help_frame = ctk.CTkFrame(left_col, fg_color="transparent")
        help_frame.pack(fill="x", pady=(0, 5))
        ctk.CTkButton(help_frame, text="Help / Instructions", 
                      command=self.show_help, fg_color="#7F8C8D", 
                      hover_color="#95A5A6", height=28).pack(anchor="nw", padx=10)

        # Position Display
        pos_frame = ctk.CTkFrame(left_col)
        pos_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(pos_frame, text="Stage Position (Real-time)",
                     font=self.header_font).pack(pady=10, padx=10, anchor="w")
        pos_grid = ctk.CTkFrame(pos_frame, fg_color="transparent")
        pos_grid.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(pos_grid, text="Axis", font=("Roboto", 12, "bold"),
                     text_color="gray").grid(row=0, column=0, padx=10,
                                             sticky="w")
        ctk.CTkLabel(pos_grid, text="Position (µm)",
                     font=("Roboto", 12, "bold"), text_color="gray").grid(
            row=0, column=1, padx=10)
        ctk.CTkLabel(pos_grid, text="Voltage (V)", font=("Roboto", 12, "bold"),
                     text_color="gray").grid(row=0, column=2, padx=10)
        self.pos_vars = {}
        self.volt_vars = {}
        for i, axis in enumerate(['X', 'Y', 'Z']):
            ctk.CTkLabel(pos_grid, text=f"{axis}:",
                         font=("Roboto", 16, "bold")).grid(row=i + 1, column=0,
                                                           padx=10, pady=5,
                                                           sticky="w")
            self.pos_vars[axis] = tk.StringVar(value="0.000")
            self.volt_vars[axis] = tk.StringVar(value="0.000")
            ctk.CTkLabel(pos_grid, textvariable=self.pos_vars[axis],
                         font=self.val_font, text_color="#3498DB").grid(
                row=i + 1, column=1, padx=10, sticky="e")
            ctk.CTkLabel(pos_grid, textvariable=self.volt_vars[axis],
                         font=self.val_font, text_color="gray").grid(row=i + 1,
                                                                     column=2,
                                                                     padx=10,
                                                                     sticky="e")

        # Jog Control
        jog_frame = ctk.CTkFrame(left_col)
        jog_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(jog_frame, text="Jog Control",
                     font=self.header_font).pack(pady=10, padx=10, anchor="w")
        step_row = ctk.CTkFrame(jog_frame, fg_color="transparent")
        step_row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(step_row, text="Step Size (µm):").pack(side="left",
                                                            padx=5)
        self.step_size_var = ctk.StringVar(value="1.0")
        ctk.CTkComboBox(step_row,
                        values=["0.1", "0.5", "1.0", "5.0", "10.0", "50.0"],
                        variable=self.step_size_var, width=80).pack(
            side="left", padx=5)

        arrow_grid = ctk.CTkFrame(jog_frame, fg_color="transparent")
        arrow_grid.pack(pady=10)
        btn_opts = {"width": 60, "height": 50, "font": ("Arial", 14, "bold"),
                    "fg_color": "#2C3E50"}
        ctk.CTkButton(arrow_grid, text="Y+",
                      command=lambda: self.do_jog(0, 1, 0), **btn_opts).grid(
            row=0, column=1, pady=2)
        ctk.CTkButton(arrow_grid, text="Y-",
                      command=lambda: self.do_jog(0, -1, 0), **btn_opts).grid(
            row=2, column=1, pady=2)
        ctk.CTkButton(arrow_grid, text="X-",
                      command=lambda: self.do_jog(-1, 0, 0), **btn_opts).grid(
            row=1, column=0, padx=2)
        ctk.CTkButton(arrow_grid, text="X+",
                      command=lambda: self.do_jog(1, 0, 0), **btn_opts).grid(
            row=1, column=2, padx=2)
        ctk.CTkLabel(arrow_grid, text="Z-Axis", font=("Roboto", 10)).grid(
            row=0, column=4, padx=(20, 0))
        ctk.CTkButton(arrow_grid, text="Z+",
                      command=lambda: self.do_jog(0, 0, 1), **btn_opts).grid(
            row=1, column=4, padx=(20, 0))
        ctk.CTkButton(arrow_grid, text="Z-",
                      command=lambda: self.do_jog(0, 0, -1), **btn_opts).grid(
            row=2, column=4, padx=(20, 0))

        # Absolute Move
        move_frame = ctk.CTkFrame(left_col)
        move_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(move_frame, text="Absolute Move",
                     font=self.header_font).pack(pady=10, padx=10, anchor="w")
        inputs_row = ctk.CTkFrame(move_frame, fg_color="transparent")
        inputs_row.pack(fill="x", padx=10, pady=5)
        self.abs_entries = {}
        for axis in ['X', 'Y', 'Z']:
            f = ctk.CTkFrame(inputs_row, fg_color="transparent")
            f.pack(side="left", fill="x", expand=True, padx=5)
            ctk.CTkLabel(f, text=axis).pack(anchor="w")
            ent = ctk.CTkEntry(f, placeholder_text="0.0")
            ent.pack(fill="x")
            self.abs_entries[axis] = ent
        ctk.CTkButton(move_frame, text="Go to Position",
                      command=self.on_move_to, fg_color="#2980B9").pack(
            fill="x", padx=15, pady=15)
        ctk.CTkButton(left_col, text="ZERO STAGE (Set Home)",
                      command=self.on_zero, fg_color="#C0392B",
                      hover_color="#E74C3C", height=40).pack(fill="x")

# --- Bias Control (Add to left_col) ---
        bias_frame = ctk.CTkFrame(left_col)
        bias_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(bias_frame, text="Source Meter Bias",
                     font=self.header_font).pack(pady=10, padx=10, anchor="w")

        bias_input_row = ctk.CTkFrame(bias_frame, fg_color="transparent")
        bias_input_row.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(bias_input_row, text="Voltage (V):").pack(side="left", padx=5)
        self.bias_entry = ctk.CTkEntry(bias_input_row, placeholder_text="0.0", width=80)
        self.bias_entry.pack(side="left", padx=5)

        ctk.CTkButton(bias_input_row, text="Set Bias",
                      command=self.on_set_bias, fg_color="#2980B9", width=80).pack(side="left", padx=5)

        self.output_state_var = ctk.StringVar(value="OFF")
        self.output_btn = ctk.CTkButton(bias_input_row, text="Output: OFF",
                                        command=self.on_toggle_output, fg_color="#C0392B", 
                                        hover_color="#E74C3C", width=100)
        self.output_btn.pack(side="right", padx=5)


        # Right Column (Tools & Status)
        tools_frame = ctk.CTkFrame(right_col)
        tools_frame.pack(fill="x", pady=(0, 15))
        ctk.CTkLabel(tools_frame, text="Tools",
                     font=("Roboto", 14, "bold")).pack(pady=5)

        # --- REMOVED DATA TABLE BUTTON ---

        ctk.CTkButton(tools_frame, text="Camera Viewer",
                      command=self.open_external_viewer,
                      fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90")).pack(fill="x", padx=10,
                                                            pady=5)

        self.stat_piezo = self._create_status_block(right_col, "Piezo Stage",
                                                    "Active:")
        self.stat_sm = self._create_status_block(right_col, "SourceMeter",
                                                 "Voltage:")
        self.stat_sm_current = ctk.CTkLabel(self.stat_sm['frame'], text="-- A",
                                            font=self.val_font,
                                            text_color="#F39C12")
        self.stat_sm_current.pack(pady=(0, 5))
        self.stat_det1 = self._create_status_block(right_col,
                                                   "Photodetector 1",
                                                   "Voltage:")
        self.stat_det2 = self._create_status_block(right_col,
                                                   "Photodetector 2",
                                                   "Voltage:")

    def _create_status_block(self, parent, title, label_txt="Value:"):
        frame = ctk.CTkFrame(parent)
        frame.pack(fill="x", pady=5)
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(5, 0))
        ctk.CTkLabel(header, text=title, font=("Roboto", 11, "bold")).pack(
            side="left")
        lbl_state = ctk.CTkLabel(header, text="--",
                                 font=("Roboto", 10, "bold"),
                                 text_color="gray")
        lbl_state.pack(side="right")
        ctk.CTkLabel(frame, text=label_txt, font=("Roboto", 10),
                     text_color="gray").pack(pady=(5, 0))
        lbl_data = ctk.CTkLabel(frame, text="--", font=("Roboto Mono", 16),
                                text_color="#2ECC71")
        lbl_data.pack(pady=(0, 10))
        return {'state': lbl_state, 'data': lbl_data, 'frame': frame}

    def open_external_viewer(self):
        possible_paths = [
            r"C:\Program Files (x86)\Thorlabs\DCx Cameras\Tools_32\uc480Viewer.exe"]
        for path in possible_paths:
            if os.path.exists(path):
                try:
                    subprocess.Popen(path)
                    return
                except:
                    pass
        messagebox.showerror("Error", "Camera software not found.", parent=self)

    def on_scan_data_received(self, x, y, z, v, i, pd1, pd2):
        # We simply pass here. The data is available if you want to add
        # a real-time graph later, but the logging table is removed.
        pass

    def do_jog(self, dx, dy, dz):
        if not self.sys.is_stage_ready(): return
        try:
            step = float(self.step_size_var.get())
            threading.Thread(
                target=lambda: self.sys.move_stage_relative(dx * step,
                                                            dy * step,
                                                            dz * step),
                daemon=True).start()
        except ValueError:
            messagebox.showerror("Error", "Invalid Step Size", parent=self)

    def on_move_to(self):
        if not self.sys.is_stage_ready(): return
        try:
            x = float(self.abs_entries['X'].get()) if self.abs_entries[
                'X'].get() else None
            y = float(self.abs_entries['Y'].get()) if self.abs_entries[
                'Y'].get() else None
            z = float(self.abs_entries['Z'].get()) if self.abs_entries[
                'Z'].get() else None
            if x is None and y is None and z is None: return
            threading.Thread(
                target=lambda: self.sys.move_stage_absolute(x, y, z),
                daemon=True).start()
        except ValueError:
            messagebox.showerror("Error", "Invalid Position", parent=self)

    def on_zero(self):
        if not self.sys.is_stage_ready(): return
        threading.Thread(target=self.sys.zero_stage, daemon=True).start()

    def on_set_bias(self):
        if hasattr(self.sys, 'is_sm_ready') and not self.sys.is_sm_ready():
            messagebox.showerror("Error", "Source Meter not ready.", parent=self)
            return
            
        try:
            volts = float(self.bias_entry.get())
            # Run the hardware communication on a separate thread
            threading.Thread(
                target=lambda: self.sys.set_sourcemeter_bias(volts), 
                daemon=True).start()
        except ValueError:
            messagebox.showerror("Error", "Please enter a valid number for voltage.", parent=self)

    def on_toggle_output(self):
        if hasattr(self.sys, 'is_sm_ready') and not self.sys.is_sm_ready():
            messagebox.showerror("Error", "Source Meter not ready.", parent=self)
            return

        current_state = self.output_state_var.get()
        if current_state == "OFF":
            new_state = True
            self.output_state_var.set("ON")
            self.output_btn.configure(text="Output: ON", fg_color="#27AE60", hover_color="#2ECC71") # Green
        else:
            new_state = False
            self.output_state_var.set("OFF")
            self.output_btn.configure(text="Output: OFF", fg_color="#C0392B", hover_color="#E74C3C") # Red

        # Run the hardware communication on a separate thread
        threading.Thread(
            target=lambda: self.sys.set_sourcemeter_output(new_state), 
            daemon=True).start()

    def update_status_display(self):
        if not self.winfo_exists(): return
        COLOR_OK = "#2ECC71";
        COLOR_ERR = "#E74C3C";
        COLOR_OFF = "gray"

        # Piezo Update
        if hasattr(self.sys, 'is_stage_ready') and self.sys.is_stage_ready():
            try:
                pos = self.sys.get_stage_position()
                volts = self.sys.get_stage_voltages()
                self.pos_vars['X'].set(f"{pos[0]:.3f}");
                self.pos_vars['Y'].set(f"{pos[1]:.3f}");
                self.pos_vars['Z'].set(f"{pos[2]:.3f}")
                self.volt_vars['X'].set(f"{volts[0]:.3f}");
                self.volt_vars['Y'].set(f"{volts[1]:.3f}");
                self.volt_vars['Z'].set(f"{volts[2]:.3f}")
                self.stat_piezo['state'].configure(text="ONLINE",
                                                   text_color=COLOR_OK)
            except:
                self.stat_piezo['state'].configure(text="ERROR",
                                                   text_color=COLOR_ERR)
        else:
            self.stat_piezo['state'].configure(text="DISCONNECTED",
                                               text_color=COLOR_OFF)

        # SourceMeter Update
        if hasattr(self.sys, 'is_sm_ready') and self.sys.is_sm_ready():
            try:
                curr, volt = self.sys.read_sourcemeter()
                self.stat_sm['state'].configure(text="MEASURING",
                                                text_color=COLOR_OK)
                self.stat_sm['data'].configure(text=f"{volt:.4f} V")
                self.stat_sm_current.configure(text=f"{curr:.2e} A")
            except:
                self.stat_sm['state'].configure(text="ERROR",
                                                text_color=COLOR_ERR)
        else:
            self.stat_sm['state'].configure(text="DISCONNECTED",
                                            text_color=COLOR_OFF)

        # Detectors Update
        if hasattr(self.sys,
                   'is_detector_ready') and self.sys.is_detector_ready():
            try:
                pd_vals = self.sys.read_detector()
                self.stat_det1['state'].configure(text="ACTIVE",
                                                  text_color=COLOR_OK);
                self.stat_det1['data'].configure(text=f"{pd_vals[0]:.4f} V")
                self.stat_det2['state'].configure(text="ACTIVE",
                                                  text_color=COLOR_OK);
                self.stat_det2['data'].configure(text=f"{pd_vals[1]:.4f} V")
            except:
                self.stat_det1['state'].configure(text="ERROR",
                                                  text_color=COLOR_ERR);
                self.stat_det2['state'].configure(text="ERROR",
                                                  text_color=COLOR_ERR)
        else:
            self.stat_det1['state'].configure(text="DISCONNECTED",
                                              text_color=COLOR_OFF);
            self.stat_det2['state'].configure(text="DISCONNECTED",
                                              text_color=COLOR_OFF)

        self.after(200, self.update_status_display)

    def on_closing(self):
        self.destroy()


if __name__ == "__main__":
    print("WARNING: This file is a module.")