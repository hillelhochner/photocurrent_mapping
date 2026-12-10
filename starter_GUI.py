import customtkinter as ctk
import threading
from tkinter import ttk, font, messagebox
# --- Import Sub-Windows ---
from manual_scan import PiezoControlApp
from automation import ScanManager, ScanWindow
from knife_edge import KnifeEdgeWindow
from auto_focus import AutoFocusWindow
from iv_check import IVCheckWindow  

# --- Global Design Settings ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")
ctk.set_widget_scaling(1.3)  # 1.0 is default. 1.3 makes everything 30% bigger.
ctk.set_window_scaling(1.3)

# ---------------------------------------------------------
# CLASS: MockSystem
# Description: A dummy system used when hardware connection fails.
#              Prevents the GUI from crashing in offline mode.
# ---------------------------------------------------------
class MockSystem:
    # Function: is_stage_ready
    # Description: Checks if the piezo stage is connected.
    def is_stage_ready(self): return False

    # Function: is_sm_ready
    # Description: Checks if the SourceMeter is connected.
    def is_sm_ready(self): return False

    # Function: is_detector_ready
    # Description: Checks if detectors are connected.
    def is_detector_ready(self): return False
    
    def is_lockin_ready(self): return False
    def read_lockin(self): return {}

    # Dummy methods to prevent AttributeErrors
    def move_stage_relative(self, x, y, z): pass
    def move_stage_absolute(self, x, y, z): pass
    def zero_stage(self): pass
    def get_stage_position(self): return [0, 0, 0]
    def get_stage_voltages(self): return [0, 0, 0]
    def read_sourcemeter(self): return 0, 0
    def read_detector(self): return [0, 0]

    # --- ADDED: Dummy methods for the SourceMeter so offline testing won't crash the IV Check
    class MockSMU:
        def setup_iv_measurement(self): pass
        def set_voltage(self, v): pass
        def set_output(self, state): pass
        def measure_current_voltage(self):
            import random
            return random.uniform(-0.001, 0.001), random.uniform(-1, 1)

    def __init__(self):
        self.sm = self.MockSMU()

# ---------------------------------------------------------
# CLASS: StarterApp
# Description: The main entry point of the application.
#              Handles hardware initialization and navigation.
# ---------------------------------------------------------
class StarterApp(ctk.CTk):
    def __init__(self, init_callback):
        """
        Input: init_callback (function) - The function to call for hardware connection.
        """
        super().__init__()

        self.init_callback = init_callback
        self.sys = None
        self.scanner = None

        self.title("System Control")
        self.geometry("500x800") # Slightly increased height to fit the new button

        # Fonts
        self.header_font = ("Roboto Medium", 20)
        self.sub_header_font = ("Roboto Medium", 14)
        self.status_font = ("Roboto", 12)
        self._build_ui()

        # Trigger auto-connect after 500ms
        self.after(500, self.on_initialize)

    def show_help(self):
        help_text = (
            "🔬 STARTER MODULE: First-Time User Guide\n\n"
            "Welcome to the Opto-Electronic Mapping System. This main window is your control hub. Before opening any tools, you must establish communication between the software and the physical lab equipment.\n\n"
            "1. INITIALIZATION & HARDWARE MONITOR\n"
            "• Connect Button: Click this first. It tells the computer to handshake with the physical instruments on the optical table:\n"
            "  - Piezo Stage: The microscopic XYZ translation stage that moves your sample.\n"
            "  - SourceMeter: The Keithley 2450 that applies voltage and reads electrical current.\n"
            "  - Detectors/Lock-in: The optical sensors reading the laser reflection/transmission.\n"
            "• Status Indicators: Wait for all indicators to turn GREEN ('Ready'). If something says 'Disconnected', check the physical USB/BNC cables and ensure the power is on for that specific device.\n\n"
            "2. CORE OPERATING MODES\n"
            "• Manual Control: Start here! You will use this window to physically align your sample under the laser beam using the camera, and to test if your electrical probes are making good contact.\n"
            "• Auto Control: Once your sample is aligned and focused, use this window to set up a grid, let the computer automatically scan the sample pixel-by-pixel, and build a 2D image of the photocurrent.\n\n"
            "3. ADVANCED MEASUREMENTS\n"
            "• I-V Tool: Sweeps voltage and measures current to check the electrical quality (diode behavior, resistance) of your device.\n"
            "• Spot-Size: Runs a line-scan across a sharp metal edge to calculate the exact micrometer width of your laser beam.\n"
            "• Auto-Focus: Sweeps the stage up and down (Z-axis) to find the sharpest focal point based on the maximum light reflection."
        )
        messagebox.showinfo("Starter Module Help", help_text, parent=self)
    # Function: _build_ui
    # Description: Constructs the visual layout of the window.
    def _build_ui(self):
        # Main Frame
        main_frame = ctk.CTkFrame(self, corner_radius=15)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        # --- ADDED: Help Button ---
        ctk.CTkButton(main_frame, text="?", width=30, height=30, 
                      command=self.show_help, fg_color="#7F8C8D", 
                      hover_color="#95A5A6").pack(anchor="ne", padx=10, pady=(10, 0))
        # Header
        ctk.CTkLabel(main_frame, text="Opto-Electronic Photocurrent Mapping System",
                     font=self.header_font).pack(pady=(20, 5))

        # Status Area
        status_container = ctk.CTkFrame(main_frame, fg_color="transparent")
        status_container.pack(pady=(0, 20))

        self.lbl_status = ctk.CTkLabel(status_container,
                                       text="System Status: Starting...",
                                       text_color="orange",
                                       font=("Roboto", 14, "bold"))
        self.lbl_status.pack(side="left", padx=10)

        self.btn_reconnect = ctk.CTkButton(status_container, text="⟳ Connect",
                                           width=100, height=28,
                                           fg_color="#E67E22",
                                           hover_color="#D35400",
                                           command=self.on_reconnect_click)

        # Hardware Monitor
        status_frame = ctk.CTkFrame(main_frame, fg_color=("gray90", "gray20"),
                                    corner_radius=10)
        status_frame.pack(fill="x", padx=15, pady=10)
        ctk.CTkLabel(status_frame, text="Hardware Monitor",
                     font=("Roboto", 11, "bold")).pack(pady=5)

        self.lbl_piezo = self._create_status_row(status_frame, "Piezo Stage:")
        self.lbl_sm = self._create_status_row(status_frame, "SourceMeter:")
        self.lbl_det = self._create_status_row(status_frame, "Detectors:")
        self.lbl_lockin = self._create_status_row(status_frame, "Lock-in Amp:")

        ctk.CTkProgressBar(main_frame, height=2, progress_color="gray50").pack(
            fill="x", padx=30, pady=20)

        # Controls
        ctk.CTkLabel(main_frame, text="Scanning options",
                     font=self.sub_header_font, anchor="w").pack(fill="x", padx=20)

        self.btn_manual = ctk.CTkButton(main_frame, text="Open Manual Control",
                                        state="disabled",
                                        command=self.open_manual_gui,
                                        height=40)
        self.btn_manual.pack(fill="x", padx=20, pady=5)

        self.btn_scan = ctk.CTkButton(main_frame,
                                      text="Open auto Control",
                                      state="disabled",
                                      command=self.open_scan_gui, height=40,
                                      fg_color="#2b719e")
        self.btn_scan.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(main_frame, text="Advanced Measurements",
                     font=self.sub_header_font, anchor="w").pack(fill="x", padx=20, pady=(15, 0))

        # --- ADDED: I-V Check Button ---
        self.btn_iv = ctk.CTkButton(main_frame, text="I-V Characterization Tool",
                                       state="disabled",
                                       command=self.open_iv_gui, height=35,
                                       fg_color="transparent", border_width=2,
                                       text_color=("gray10", "#DCE4EE"))
        self.btn_iv.pack(fill="x", padx=20, pady=5)

        self.btn_knife = ctk.CTkButton(main_frame,
                                       text="Spot-Size Measurement",
                                       state="disabled",
                                       command=self.open_knife_gui, height=35,
                                       fg_color="transparent", border_width=2,
                                       text_color=("gray10", "#DCE4EE"))
        self.btn_knife.pack(fill="x", padx=20, pady=5)

        self.btn_focus = ctk.CTkButton(main_frame, text="Auto-Focus Tool",
                                       state="disabled",
                                       command=self.open_focus_gui, height=35,
                                       fg_color="transparent", border_width=2,
                                       text_color=("gray10", "#DCE4EE"))
        self.btn_focus.pack(fill="x", padx=20, pady=5)

        ctk.CTkButton(main_frame, text="Exit", command=self.destroy,
                      fg_color="#C0392B", hover_color="#E74C3C").pack(pady=(5, 20))

    # Function: _create_status_row
    def _create_status_row(self, parent, label_text):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2, padx=10)
        ctk.CTkLabel(row, text=label_text, width=120, anchor="w",
                     font=self.status_font).pack(side="left")
        lbl = ctk.CTkLabel(row, text="Offline", text_color="gray",
                           font=("Roboto", 12, "bold"))
        lbl.pack(side="right")
        return lbl

    # Function: on_initialize
    def on_initialize(self):
        self.lbl_status.configure(text="System Status: Connecting...",
                                  text_color="orange")
        self.btn_reconnect.pack_forget()
        self.update()
        threading.Thread(target=self._run_init_thread, daemon=True).start()

    # Function: on_reconnect_click
    def on_reconnect_click(self):
        self.on_initialize()

    # Function: _run_init_thread
    def _run_init_thread(self):
        try:
            system = self.init_callback()
            self.after(0, lambda: self._init_success(system))
        except Exception as e:
            self.after(0, lambda: self._init_fail(e))

    # Function: _init_success
    def _init_success(self, system):
        self.sys = system
        self._finalize_setup()

    # Function: _init_fail
    def _init_fail(self, error):
        print(f"Critical Init Failure: {error}")
        self.sys = MockSystem()
        self._finalize_setup()

    # Function: _finalize_setup
    def _finalize_setup(self):
        self.scanner = ScanManager(self.sys)
        self.btn_manual.configure(state="normal")
        self.btn_scan.configure(state="normal")
        self.btn_knife.configure(state="normal")
        self.btn_focus.configure(state="normal")
        self.btn_iv.configure(state="normal")  # <-- ADDED: Enable the new button
        self.update_component_status()

    # Function: update_component_status
    def update_component_status(self):
        if not self.sys: return

        COLOR_OK = "#2CC985"
        COLOR_WARN = "#F1C40F"
        COLOR_ERR = "#FF4B55"

        piezo_ok = hasattr(self.sys, 'is_stage_ready') and self.sys.is_stage_ready()
        sm_ok = hasattr(self.sys, 'is_sm_ready') and self.sys.is_sm_ready()
        det_ok = hasattr(self.sys, 'is_detector_ready') and self.sys.is_detector_ready()
        lockin_ok = hasattr(self.sys, 'is_lockin_ready') and self.sys.is_lockin_ready()

        def update_row(lbl, is_ready):
            if is_ready:
                lbl.configure(text="Ready", text_color=COLOR_OK)
            else:
                lbl.configure(text="Disconnected", text_color=COLOR_ERR)

        update_row(self.lbl_piezo, piezo_ok)
        update_row(self.lbl_sm, sm_ok)
        update_row(self.lbl_det, det_ok)
        update_row(self.lbl_lockin, lockin_ok)

        if piezo_ok and sm_ok and det_ok and lockin_ok:
            self.lbl_status.configure(text="System Status: ONLINE", text_color=COLOR_OK)
            self.btn_reconnect.pack_forget()
        elif not piezo_ok and not sm_ok and not det_ok and not lockin_ok:
            self.lbl_status.configure(text="System Status: OFFLINE", text_color=COLOR_ERR)
            self.btn_reconnect.pack(side="left", padx=10)
        else:
            self.lbl_status.configure(text="System Status: PARTIAL", text_color=COLOR_WARN)
            self.btn_reconnect.pack(side="left", padx=10)

        self.after(1000, self.update_component_status)

    # --- Window Openers ---
    def open_manual_gui(self):
        if not self.sys: return
        PiezoControlApp(self, self.sys, self.scanner)

    def open_scan_gui(self):
        if not self.scanner: return
        ScanWindow(self, self.scanner)

    def open_knife_gui(self):
        if not self.scanner: return
        KnifeEdgeWindow(self, self.sys, self.scanner)

    def open_focus_gui(self):
        if not self.sys: return
        AutoFocusWindow(self, self.sys)

    # --- ADDED: Method to open the IV Check window ---
    def open_iv_gui(self):
        if not self.sys: return
        IVCheckWindow(self, self.sys)
