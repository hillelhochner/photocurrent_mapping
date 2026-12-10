import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import threading
import time
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np

# --- CONFIGURATION ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")
plt.style.use("dark_background")


# ---------------------------------------------------------
# CLASS: FocusLogic
# Description: Pure logic class for finding optimal Z.
#              Decoupled from GUI to allow use in Automation.
# ---------------------------------------------------------
class FocusLogic:
    def __init__(self, system):
        self.sys = system
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()

    def run_scan(self, start, end, step, callback=None):
        """
        Runs the Z-scan logic.
        :param callback: Optional function(z, v) to report live data (for plotting).
        :return: (best_z, max_v, status_message, is_success)
        """
        self.stop_event.clear()
        best_z = start
        max_v = -1.0

        # Determine points
        if start > end:
            step = -abs(step)
        else:
            step = abs(step)

        scan_points = np.arange(start, end + (step / 1000.0), step)
        z_vals = []
        v_vals = []

        for z in scan_points:
            if self.stop_event.is_set(): break

            # Move
            if hasattr(self.sys, 'move_stage_absolute'):
                self.sys.move_stage_absolute(None, None, z)
            time.sleep(0.1)

            # Measure
            pd_val = 0.0
            if hasattr(self.sys, 'read_detector'):
                try:
                    pd_raw = self.sys.read_detector()
                    if isinstance(pd_raw, (list, tuple)) and len(pd_raw) > 0:
                        pd_val = float(pd_raw[1])
                    else:
                        pd_val = float(pd_raw)
                except:
                    pd_val = 0.0

            # Record
            z_vals.append(z)
            v_vals.append(pd_val)

            if pd_val > max_v:
                max_v = pd_val
                best_z = z

            # Report live data (only if requested, e.g. by GUI window)
            if callback:
                callback(z_vals, v_vals)

        # Analyze
        if self.stop_event.is_set():
            return best_z, max_v, "Aborted", False

        # Peak Analysis
        try:
            max_idx = z_vals.index(best_z)
            # Check edge cases
            if 0 < max_idx < len(z_vals) - 1:
                if max_v > v_vals[0] and max_v > v_vals[-1]:
                    return best_z, max_v, f"Peak found at {best_z:.3f} µm", True
                else:
                    return best_z, max_v, f"Max at {best_z:.3f} µm (No descent)", False
            else:
                return best_z, max_v, f"Max at {best_z:.3f} µm (Edge of range)", False
        except:
            return best_z, max_v, "Error in analysis", False


# ---------------------------------------------------------
# CLASS: AutoFocusWindow
# Description: GUI wrapper for FocusLogic.
# ---------------------------------------------------------
class AutoFocusWindow(ctk.CTkToplevel):
    def __init__(self, parent, sys):
        super().__init__(parent)
        self.sys = sys
        self.logic = FocusLogic(sys)  # Use the logic class

        self.title("Z-Axis Auto-Focus (PD Based)")
        self.geometry("700x750")
        self.is_running = False

        self._create_ui()

        # Lift window
        self.lift()
        self.attributes('-topmost', True)
        self.after(10, lambda: self.attributes('-topmost', False))
        self.focus_force()

    def show_help(self):
        help_text = (
            "🎯 AUTO-FOCUS TOOL: First-Time User Guide\n\n"
            "This tool automatically finds the sharpest focal plane for your laser by scanning the stage vertically (Z-axis) and looking for the highest optical reflection.\n\n"
            "1. SETTING THE SCAN RANGE\n"
            "• Z Start & Z End: The physical heights (in µm) where the sweep will begin and end. Ensure this range covers your expected focal point. Always double-check your numbers to prevent crashing the sample into the objective lens!\n"
            "• Step Size: The vertical distance between measurements. A smaller step (e.g., 0.2 µm) gives higher precision but takes longer to complete.\n\n"
            "2. THE FOCUSING PROCESS\n"
            "• When you click 'START FOCUS', the stage moves to 'Z Start' and steps incrementally toward 'Z End'.\n"
            "• At each step, it records the light reflection from the Photodetector (PD). The live plot will update as it scans.\n"
            "• You are looking for a clear 'peak' (a distinct hill shape) in the graph, representing the point of tightest optical focus.\n\n"
            "3. UNDERSTANDING THE RESULTS\n"
            "• Success: If a valid peak is found, the system will automatically return the stage to that exact optimal Z-height.\n"
            "• Warning/Error: If the highest value is at the absolute edge of your scan range, or if the graph is a flat line, focus failed. You may need to widen your Z Start/End values or manually rough-focus using the camera first."
        )
        messagebox.showinfo("Auto-Focus Help", help_text, parent=self)

    def _create_ui(self):
        # Controls
        ctrl_frame = ctk.CTkFrame(self, corner_radius=10)
        ctrl_frame.pack(fill="x", padx=15, pady=15)

        # Help Button - Top Left of control frame
        help_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        help_frame.pack(fill="x", pady=(10, 0), padx=10)
        ctk.CTkButton(help_frame, text="Help / Instructions", 
                      command=self.show_help, fg_color="#7F8C8D", 
                      hover_color="#95A5A6", height=28).pack(anchor="nw")

        ctk.CTkLabel(ctrl_frame, text="Focus Parameters",
                     font=("Roboto Medium", 16)).pack(pady=(0, 10))

        input_grid = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        input_grid.pack(pady=5)

        ctk.CTkLabel(input_grid, text="Z Start:").grid(row=0, column=0, padx=5)
        self.z_start = ctk.CTkEntry(input_grid, width=70)
        self.z_start.insert(0, "0.0")
        self.z_start.grid(row=0, column=1, padx=5)

        ctk.CTkLabel(input_grid, text="Z End:").grid(row=0, column=2, padx=5)
        self.z_end = ctk.CTkEntry(input_grid, width=70)
        self.z_end.insert(0, "10.0")
        self.z_end.grid(row=0, column=3, padx=5)

        ctk.CTkLabel(input_grid, text="Step:").grid(row=0, column=4, padx=5)
        self.z_step = ctk.CTkEntry(input_grid, width=70)
        self.z_step.insert(0, "0.5")
        self.z_step.grid(row=0, column=5, padx=5)

        # Action Buttons - Reoriented to be wider and more comfortable
        btn_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(15, 10), padx=20)
        
        self.btn_focus = ctk.CTkButton(btn_frame, text="START FOCUS",
                                       command=self.run_focus_routine,
                                       fg_color="#27AE60", height=40)
        self.btn_focus.pack(side="left", fill="x", expand=True, padx=(0, 5))
        
        self.btn_stop = ctk.CTkButton(btn_frame, text="STOP",
                                      command=self.stop_routine,
                                      state="disabled", fg_color="#C0392B",
                                      height=40)
        self.btn_stop.pack(side="right", fill="x", expand=True, padx=(5, 0))

        # Status & Plot
        self.lbl_status = ctk.CTkLabel(self, text="Status: Ready",
                                       font=("Roboto", 14), text_color="gray")
        self.lbl_status.pack(fill="x", padx=15, pady=5)

        plot_frame = ctk.CTkFrame(self, corner_radius=10)
        plot_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        self.fig, self.ax = plt.subplots(figsize=(6, 5), dpi=100)
        self.ax.set_title("Focus Signal")
        self.ax.grid(True, alpha=0.3)
        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5,
                                         pady=5)

    def stop_routine(self):
        self.logic.stop()
        self.lbl_status.configure(text="Status: Stopping...",
                                  text_color="#E74C3C")

    def run_focus_routine(self):
        if self.is_running: return
        try:
            zs, ze, zstep = float(self.z_start.get()), float(
                self.z_end.get()), float(self.z_step.get())
        except:
            messagebox.showerror("Error", "Invalid inputs")
            return

        self.is_running = True
        self.btn_focus.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.ax.clear()
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()

        threading.Thread(target=self._thread_target, args=(zs, ze, zstep),
                         daemon=True).start()

    def _thread_target(self, zs, ze, zstep):
        self.after(0, lambda: self.lbl_status.configure(text="Scanning...",
                                                        text_color="#3498DB"))

        # Callback to update plot live
        def plot_cb(z_vals, v_vals):
            self.after(0, lambda: self._update_plot(z_vals, v_vals))

        # Run Logic
        best_z, max_v, msg, success = self.logic.run_scan(zs, ze, zstep,
                                                          callback=plot_cb)

        # Move to best Z
        if hasattr(self.sys, 'move_stage_absolute'):
            self.sys.move_stage_absolute(None, None, best_z)

        # Update UI
        color = "#2ECC71" if success else "#F1C40F"
        if "Aborted" in msg: color = "#E74C3C"

        self.after(0, lambda: self.lbl_status.configure(
            text=f"Status: {msg} ({max_v:.4f} V)", text_color=color))
        if not "Aborted" in msg:
            self.after(0, lambda: messagebox.showinfo("Result",
                                                      f"{msg}\nMoved to Z={best_z:.3f}"))

        self.is_running = False
        self.after(0, lambda: [self.btn_focus.configure(state="normal"),
                               self.btn_stop.configure(state="disabled")])

    def _update_plot(self, z, v):
        self.ax.clear()
        self.ax.plot(z, v, color='#3498DB', marker='.')
        self.ax.set_title("Focus Signal")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()
        