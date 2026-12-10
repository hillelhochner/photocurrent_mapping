# Hardware Drivers
from piezo_controller import PiezoStageController3D
from sourcemeter import SourceMeter
from detector import Detector

# GUI
import starter_GUI

# --- HARDWARE CONFIGURATION ---
BOARD_NUM = 0
CHANNEL_X = 0
CHANNEL_Y = 1
CHANNEL_Z = 2
V_MIN = 0.0
V_MAX = 10.0
VOLTS_PER_MICRON = 1/2.025
RAMP_STEP_MS = 10

SOURCEMETER_RESOURCE = 'USB0::0x05E6::0x2450::04644451::INSTR'

# DETECTOR CONFIGURATION
DETECTOR_DEV = "cDAQ1Mod1"
DETECTOR_CHANS = ["ai1", "ai2"]


class LabSystem:
    """
    Central Controller for the Lab System.
    Encapsulates Piezo, SourceMeter, and Detector (Dual Channel).
    """

    def __init__(self):
        self.stage = None
        self.sm = None
        self.detector = None

    def initialize_hardware(self):
        print("\n--- INITIALIZING LAB SYSTEM ---")

        # 1. Initialize Piezo
        try:
            print(">> Connecting to Piezo Stage...")
            self.stage = PiezoStageController3D(
                BOARD_NUM, CHANNEL_X, CHANNEL_Y, CHANNEL_Z,
                V_MIN, V_MAX, VOLTS_PER_MICRON, RAMP_STEP_MS
            )
            self.stage.zero()
            print("   [OK] Piezo Stage Connected & Zeroed")
        except Exception as e:
            print(f"   [!] Piezo Stage Error: {e}")
            self.stage = None

        # 2. Initialize SourceMeter
        try:
            print(">> Connecting to SourceMeter...")
            self.sm = SourceMeter(SOURCEMETER_RESOURCE)
            if self.sm.inst is None: raise Exception("VISA resource open failed")
            print("   [OK] SourceMeter Connected")
        except Exception as e:
            print(f"   [!] SourceMeter Error: {e}")
            self.sm = None

        # 3. Initialize Detector
        try:
            print(f">> Connecting to Detector ({DETECTOR_CHANS})...")
            self.detector = Detector(device_name=DETECTOR_DEV, channels=DETECTOR_CHANS)
            print("   [OK] Detector Connected")
        except Exception as e:
            print(f"   [!] Detector Error: {e}")
            self.detector = None
        print("-------------------------------\n")

    # --- WRAPPERS ---
    def is_stage_ready(self):
        return self.stage is not None

    def is_sm_ready(self):
        return self.sm is not None and self.sm.inst is not None

    def is_detector_ready(self):
        return self.detector is not None

    def get_stage_position(self):
        return self.stage.get_current_position() if self.stage else (0.0, 0.0, 0.0)

    def get_stage_voltages(self):
        return (self.stage.current_voltage_x, self.stage.current_voltage_y,
                self.stage.current_voltage_z) if self.stage else (0.0, 0.0, 0.0)

    def move_stage_absolute(self, x, y, z):
        if self.stage: self.stage.move_to(x, y, z)

    def move_stage_relative(self, dx, dy, dz):
        if self.stage: self.stage.move_steps(dx, dy, dz)

    def zero_stage(self):
        if self.stage: self.stage.zero()

    def read_sourcemeter(self):
        """Returns (current, voltage)"""
        return self.sm.measure_current_voltage() if self.is_sm_ready() else (0.0, 0.0)

    def read_detector(self):
        """Returns a LIST of voltages: [pd1_volts, pd2_volts]"""
        if self.detector:
            return self.detector.read_voltage()
        return [0.0] * len(DETECTOR_CHANS)

    def close_all(self):
        print("Closing System Connections...")
        if self.stage:
            try: self.stage.zero()
            except: pass
        if self.sm:
            try: self.sm.close()
            except: pass
        if self.detector:
            try: self.detector.close()
            except: pass


def initialize_lab_sequence():
    """
    Called by Starter GUI to create hardware.
    Returns: system
    Note: Automation/Scanner logic is now created in Starter GUI, not here.
    """
    sys = LabSystem()
    sys.initialize_hardware()
    return sys


def main():
    app = starter_GUI.StarterApp(init_callback=initialize_lab_sequence)
    try:
        app.mainloop()
    finally:
        if app.sys:
            app.sys.close_all()


if __name__ == "__main__":
    main()