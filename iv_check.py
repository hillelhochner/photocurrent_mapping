import customtkinter as ctk
import threading
import time
import numpy as np
import pandas as pd
from tkinter import filedialog
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

class IVCheckWindow(ctk.CTkToplevel):
    def __init__(self, parent, system):
        super().__init__(parent)
        self.title("I-V Characterization")
        self.geometry("900x650") # Slightly taller to fit new buttons
        self.sys = system  
        self.is_sweeping = False
        
        # Instance variables to hold data for exporting
        self.measured_v = []
        self.measured_i = []
        
        self.sm = getattr(self.sys, 'sm', None) 

        self._build_ui()
        
        self.lift()
        self.attributes('-topmost', True)
        self.after(10, lambda: self.attributes('-topmost', False))
        self.focus_force()

    def _build_ui(self):
        # Left Panel: Controls
        control_frame = ctk.CTkFrame(self, width=300)
        control_frame.pack(side="left", fill="y", padx=20, pady=20)

        ctk.CTkLabel(control_frame, text="I-V Sweep Settings", font=("Roboto Medium", 18)).pack(pady=(10, 20))

        # Steady Base Bias
        self.entry_base_v = self._create_input(control_frame, "Steady Base Bias (V):", "0.0")
        
        ctk.CTkLabel(control_frame, text="Sweep offset applied over Base:", text_color="gray").pack(pady=(10, 0))
        
        # Sweep Parameters
        self.entry_start_v = self._create_input(control_frame, "Sweep Start (V):", "-1.0")
        self.entry_stop_v = self._create_input(control_frame, "Sweep Stop (V):", "1.0")
        self.entry_points = self._create_input(control_frame, "Number of Points:", "21")
        self.entry_delay = self._create_input(control_frame, "Delay per step (s):", "0.1")

        # Control Buttons
        self.btn_apply_bias = ctk.CTkButton(control_frame, text="Apply Steady Bias Only", command=self.apply_steady_bias)
        self.btn_apply_bias.pack(fill="x", padx=20, pady=(20, 5))

        self.btn_start = ctk.CTkButton(control_frame, text="Start I-V Sweep", fg_color="#2b719e", command=self.start_sweep)
        self.btn_start.pack(fill="x", padx=20, pady=5)

        self.btn_stop = ctk.CTkButton(control_frame, text="Stop / Turn Off Output", fg_color="#C0392B", hover_color="#E74C3C", command=self.stop_sweep)
        self.btn_stop.pack(fill="x", padx=20, pady=5)

        # --- NEW: Export Buttons ---
        ctk.CTkLabel(control_frame, text="Data Management", text_color="gray").pack(pady=(10, 0))
        
        self.btn_export_excel = ctk.CTkButton(control_frame, text="Export to Excel", command=self.export_excel, state="disabled")
        self.btn_export_excel.pack(fill="x", padx=20, pady=5)

        self.btn_save_graph = ctk.CTkButton(control_frame, text="Save Graph Image", command=self.save_graph, state="disabled")
        self.btn_save_graph.pack(fill="x", padx=20, pady=5)
        # ---------------------------

        self.lbl_status = ctk.CTkLabel(control_frame, text="Status: Idle", text_color="orange")
        self.lbl_status.pack(pady=10)

        # Right Panel: Plot
        plot_frame = ctk.CTkFrame(self)
        plot_frame.pack(side="right", fill="both", expand=True, padx=(0, 20), pady=20)

        self.fig = Figure(figsize=(5, 4), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("I-V Curve")
        self.ax.set_xlabel("Applied Voltage (V)")
        self.ax.set_ylabel("Measured Current (A)")
        self.ax.grid(True)

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.line, = self.ax.plot([], [], 'o-', color='#2CC985')

    def _create_input(self, parent, label, default_val):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(frame, text=label).pack(side="left")
        entry = ctk.CTkEntry(frame, width=70)
        entry.insert(0, default_val)
        entry.pack(side="right")
        return entry

    def apply_steady_bias(self):
        if not self.sm:
            self.lbl_status.configure(text="Error: SourceMeter not connected", text_color="red")
            return
        
        try:
            base_v = float(self.entry_base_v.get())
            self.sm.setup_iv_measurement()
            self.sm.set_voltage(base_v)
            self.sm.set_output(True)
            self.lbl_status.configure(text=f"Status: Output ON ({base_v}V)", text_color="#2CC985")
        except Exception as e:
            self.lbl_status.configure(text="Error: Invalid input", text_color="red")

    def stop_sweep(self):
        self.is_sweeping = False
        if self.sm:
            self.sm.set_output(False)
        self.lbl_status.configure(text="Status: Output OFF", text_color="orange")

    def start_sweep(self):
        if self.is_sweeping: return
        if not self.sm:
            self.lbl_status.configure(text="Error: SMU not found", text_color="red")
            return
        
        self.is_sweeping = True
        self.btn_start.configure(state="disabled")
        self.btn_export_excel.configure(state="disabled") # Disable during sweep
        self.btn_save_graph.configure(state="disabled")   # Disable during sweep
        self.lbl_status.configure(text="Status: Sweeping...", text_color="#2b719e")
        
        # Clear previous data and plot
        self.measured_v.clear()
        self.measured_i.clear()
        self.line.set_data([], [])
        self.canvas.draw()

        threading.Thread(target=self._sweep_thread, daemon=True).start()

    def _sweep_thread(self):
        try:
            base_v = float(self.entry_base_v.get())
            start_v = float(self.entry_start_v.get())
            stop_v = float(self.entry_stop_v.get())
            points = int(self.entry_points.get())
            delay = float(self.entry_delay.get())

            sweep_offsets = np.linspace(start_v, stop_v, points)
            voltages_to_apply = sweep_offsets

            self.sm.setup_iv_measurement()
            self.sm.set_output(True)

            for v in voltages_to_apply:
                if not self.is_sweeping: break  

                self.sm.set_voltage(v)
                time.sleep(delay)
                
                curr, actual_v = self.sm.measure_current_voltage()
                
                # Append to instance variables
                self.measured_v.append(actual_v)
                self.measured_i.append(curr)

                # Safely update plot
                self.after(0, self._update_plot, list(self.measured_v), list(self.measured_i))

        except Exception as e:
            print(f"Sweep error: {e}")
        finally:
            self.is_sweeping = False
            if self.sm:
                self.sm.set_output(False)
            self.after(0, self._sweep_finished)

    def _update_plot(self, v_data, i_data):
        self.line.set_data(v_data, i_data)
        self.ax.relim()
        self.ax.autoscale_view()
        self.canvas.draw()

    def _sweep_finished(self):
        self.btn_start.configure(state="normal")
        
        # Enable export buttons if we actually collected data
        if self.measured_v:
            self.btn_export_excel.configure(state="normal")
            self.btn_save_graph.configure(state="normal")
            
        if not self.is_sweeping: 
            self.lbl_status.configure(text="Status: Sweep Complete (Output OFF)", text_color="#2CC985")

    # --- NEW: Export Methods ---
    def export_excel(self):
        if not self.measured_v:
            return
            
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")],
            title="Save Data as Excel"
        )
        
        if filepath:
            try:
                df = pd.DataFrame({
                    "Voltage (V)": self.measured_v,
                    "Current (A)": self.measured_i
                })
                df.to_excel(filepath, index=False)
                self.lbl_status.configure(text=f"Saved: {filepath.split('/')[-1]}", text_color="#2CC985")
            except Exception as e:
                self.lbl_status.configure(text="Error saving Excel file", text_color="red")
                print(f"Excel Export Error: {e}")

    def save_graph(self):
        if not self.measured_v:
            return
            
        filepath = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png"), ("PDF File", "*.pdf"), ("All Files", "*.*")],
            title="Save Graph Image"
        )
        
        if filepath:
            try:
                self.fig.savefig(filepath, dpi=300, bbox_inches='tight')
                self.lbl_status.configure(text=f"Graph Saved: {filepath.split('/')[-1]}", text_color="#2CC985")
            except Exception as e:
                self.lbl_status.configure(text="Error saving graph", text_color="red")
                print(f"Graph Save Error: {e}")
                