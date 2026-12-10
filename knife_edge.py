import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog
import csv
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# Use CTkToplevel instead of standard tk.Toplevel
class KnifeEdgeWindow(ctk.CTkToplevel):
    def __init__(self, parent, sys, scanner):
        super().__init__(parent)
        self.sys = sys
        self.scanner = scanner
        self.title("Knife-Edge Spot Size Measurement")
        self.geometry("700x750")  # Slightly larger to fit new buttons comfortably

        # Data Storage
        self.scan_data = []
        self.is_scanning = False

        self._create_ui()

        # Bring to front hack (standard for CTk)
        self.lift()
        self.attributes('-topmost', True)
        self.after(10, lambda: self.attributes('-topmost', False))
        self.focus_force()

    def show_help(self):
        help_text = (
            "🔪 SPOT-SIZE MEASUREMENT: First-Time User Guide\n\n"
            "The Knife-Edge technique measures the diameter of your laser beam. By slowly scanning a sharp, opaque edge (like a metal blade or patterned gold pad) across the beam, the detector records the drop in light intensity.\n\n"
            "1. SETTING THE SCAN RANGE\n"
            "• Axis: Choose which direction to scan (X or Y) to measure the beam's width in that dimension.\n"
            "• Start / End: The physical range to scan (in µm). Ensure the sharp edge is positioned somewhere in the middle of this range.\n"
            "• Step Size: A smaller step (e.g., 0.1 or 0.2 µm) gives a smoother curve and a much more accurate calculation.\n\n"
            "2. THE MEASUREMENT\n"
            "• When you click 'START SCAN', the stage will step across the specified range.\n"
            "• The plot will show an 'S-curve' dropping from high intensity (full laser) to low intensity (blocked laser).\n\n"
            "3. THE CALCULATION\n"
            "• The system automatically finds the exact coordinates where intensity drops from 90% down to 10%.\n"
            "• It then applies a standard optical multiplier (1.561) to calculate the Gaussian Beam Diameter (1/e²), which is the standard definition of laser spot size.\n\n"
            "4. EXPORTING\n"
            "• Once the scan completes, click 'Export CSV' to save the raw Position and Voltage data for your own analysis or graphing in Excel/Origin."
        )
        messagebox.showinfo("Spot-Size Measurement Help", help_text, parent=self)

    def _create_ui(self):
        # 1. Controls Frame
        ctrl_frame = ctk.CTkFrame(self)
        ctrl_frame.pack(fill="x", padx=15, pady=15)

        # Help Button - Top Left
        help_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        help_frame.grid(row=0, column=0, columnspan=6, sticky="w", padx=10, pady=(10, 0))
        ctk.CTkButton(help_frame, text="Help / Instructions", command=self.show_help,
                      fg_color="#7F8C8D", hover_color="#95A5A6", height=28).pack(anchor="nw")

        ctk.CTkLabel(ctrl_frame, text="Measurement Parameters", font=("Roboto Medium", 16)).grid(
            row=1, column=0, columnspan=6, sticky="w", padx=10, pady=(5, 10))

        # Axis Selection
        ctk.CTkLabel(ctrl_frame, text="Scanning Axis:").grid(row=2, column=0, sticky="w", padx=10)
        self.axis_var = tk.StringVar(value="X")
        ctk.CTkComboBox(ctrl_frame, variable=self.axis_var, values=["X", "Y"], width=70).grid(
            row=2, column=1, sticky="w", padx=5)

        # Range Inputs
        ctk.CTkLabel(ctrl_frame, text="Start (um):").grid(row=3, column=0, sticky="w", padx=10, pady=5)
        self.start_ent = ctk.CTkEntry(ctrl_frame, width=80)
        self.start_ent.insert(0, "0.0")
        self.start_ent.grid(row=3, column=1, padx=5)

        ctk.CTkLabel(ctrl_frame, text="End (um):").grid(row=3, column=2, sticky="w", padx=10)
        self.end_ent = ctk.CTkEntry(ctrl_frame, width=80)
        self.end_ent.insert(0, "10.0")
        self.end_ent.grid(row=3, column=3, padx=5)

        ctk.CTkLabel(ctrl_frame, text="Step (um):").grid(row=3, column=4, sticky="w", padx=10)
        self.step_ent = ctk.CTkEntry(ctrl_frame, width=80)
        self.step_ent.insert(0, "0.5")
        self.step_ent.grid(row=3, column=5, padx=5)

        # Result Label (prominently displayed in the center)
        self.lbl_result = ctk.CTkLabel(ctrl_frame, text="Spot Size: -- um", text_color="#3498DB",
                                       font=("Roboto", 18, "bold"))
        self.lbl_result.grid(row=4, column=0, columnspan=6, pady=(15, 5))

        # Action Buttons - Expanded and spaced evenly for comfort
        btn_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        btn_frame.grid(row=5, column=0, columnspan=6, sticky="ew", padx=10, pady=(5, 15))
        
        self.btn_run = ctk.CTkButton(btn_frame, text="START SCAN", command=self.run_measurement,
                                     fg_color="#27AE60", height=40)
        self.btn_run.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.btn_stop = ctk.CTkButton(btn_frame, text="STOP", command=self.stop_measurement, 
                                      fg_color="#C0392B", height=40)
        self.btn_stop.pack(side="left", fill="x", expand=True, padx=(5, 5))

        self.btn_export = ctk.CTkButton(btn_frame, text="EXPORT CSV", command=self.export_csv,
                                        fg_color="#2980B9", height=40)
        self.btn_export.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # 2. Plot Area
        plot_frame = ctk.CTkFrame(self)
        plot_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        # Updated plot style to match dark theme
        plt.style.use("dark_background")
        self.fig, self.ax = plt.subplots(figsize=(5, 4), dpi=100)
        self.ax.set_xlabel("Position (um)")
        self.ax.set_ylabel("Intensity (V)")
        self.ax.set_title("Knife-Edge Profile")
        self.ax.grid(True, alpha=0.3)  # Subtle grid

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

    def run_measurement(self):
        try:
            start = float(self.start_ent.get())
            end = float(self.end_ent.get())
            step = float(self.step_ent.get())
            axis = self.axis_var.get()
        except ValueError:
            messagebox.showerror("Error", "Invalid inputs")
            return

        # Clear previous data
        self.scan_data = []
        self.ax.clear()
        self.ax.set_xlabel(f"{axis} Position (um)")
        self.ax.set_ylabel("Intensity (V)")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()
        self.lbl_result.configure(text="Spot Size: Measuring...") 

        # Setup Scanner Callback specifically for this window
        self.scanner.register_callback(self._on_data_point)

        # Prepare scan arguments
        curr_pos = self.sys.get_stage_position()  # (x, y, z)

        if axis == "X":
            # Scan X, keep Y fixed at current
            # Note: Ensure your scanner class has run_scan_by_bounds or run_2d_scan compatible signature
            self.scanner.run_scan_by_bounds(start, end, step, curr_pos[1], curr_pos[1], 1.0, "raster", 0.05)
        else:
            # Scan Y, keep X fixed at current
            self.scanner.run_scan_by_bounds(curr_pos[0], curr_pos[0], 1.0, start, end, step, "raster", 0.05)

    def stop_measurement(self):
        self.scanner.stop_scan()

    def export_csv(self):
        if not self.scan_data:
            messagebox.showwarning("No Data", "There is no scan data to export.", parent=self)
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
            title="Save Scan Data",
            parent=self
        )

        if not filepath:
            return

        try:
            # Sort data by position to ensure it's ordered correctly in the CSV
            sorted_data = sorted(self.scan_data, key=lambda p: p[0])
            
            with open(filepath, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([f"{self.axis_var.get()} Position (um)", "Intensity (V)"])
                writer.writerows(sorted_data)
                
            messagebox.showinfo("Success", f"Data saved successfully to:\n{filepath}", parent=self)
        except Exception as e:
            messagebox.showerror("Export Error", f"An error occurred while saving:\n{e}", parent=self)

    def _on_data_point(self, x, y, z, sm_v, sm_i, pd1, pd2, progress=0, time_left=0):
        """Callback received from the background scanner thread."""
        axis = self.axis_var.get()
        pos = x if axis == "X" else y

        # Use PD2 (Reflection) or PD1 depending on your setup. Assuming PD2 here.
        val = pd2

        # Store Data
        self.scan_data.append((pos, val))

        # Update Plot Live (Scheduled on Main Thread)
        self.after(0, self._update_plot)

    def _update_plot(self):
        if not self.scan_data: return

        # Unzip data
        # Sort by position to ensure clean line plot even if data arrives slightly out of order
        sorted_data = sorted(self.scan_data, key=lambda p: p[0])
        positions, voltages = zip(*sorted_data)

        self.ax.clear()
        self.ax.plot(positions, voltages, 'b.-', color='#3498DB')
        self.ax.set_xlabel(f"{self.axis_var.get()} Position (um)")
        self.ax.set_ylabel("Intensity (V)")
        self.ax.grid(True, alpha=0.3)
        self.canvas.draw()

        self._calculate_spot_size(positions, voltages)

    def _calculate_spot_size(self, pos, volts):
            """
            Simple 10% - 90% rise distance calculation.
            """
            if len(volts) < 5: return

            v_min = min(volts)
            v_max = max(volts)
            v_range = v_max - v_min

            # Ignore noise: Only calculate if there's a real drop in signal
            if v_range < 0.05: 
                return  

            # Find 10% and 90% thresholds
            th_10 = v_min + 0.1 * v_range
            th_90 = v_min + 0.9 * v_range

            # --- BUG FIX ---
            # np.interp requires the 'x' array (volts) to be strictly increasing.
            # Since voltage drops as the knife blocks the beam, we must sort the 
            # pairs by voltage (lowest to highest) before calculating.
            sorted_pairs = sorted(zip(volts, pos), key=lambda x: x[0])
            sorted_volts, sorted_pos = zip(*sorted_pairs)

            # Interpolate positions based on the sorted data
            p_10 = np.interp(th_10, sorted_volts, sorted_pos)
            p_90 = np.interp(th_90, sorted_volts, sorted_pos)

            width_10_90 = abs(p_90 - p_10)

            # Approximation for Gaussian Beam Diameter (1/e^2)
            diameter = width_10_90 * 1.561

            self.lbl_result.configure(text=f"Spot Size (1/e²): {diameter:.2f} um")