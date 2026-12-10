import pyvisa
import time

class SourceMeter:
    """
    Control for Keithley 2450.
    """

    def __init__(self, resource_name=None):
        self.rm = pyvisa.ResourceManager()
        self.inst = None
        self.resource_name = resource_name
        if resource_name:
            try:
                self.connect(resource_name)
            except Exception as e:
                print(f"Warning: Could not connect to SourceMeter: {e}")

    def connect(self, resource_name):
        """Connect to the SourceMeter and perform basic reset."""
        self.inst = self.rm.open_resource(resource_name)
        self.inst.timeout = 5000
        self.inst.write("SYST:REM")  # remote control
        time.sleep(0.2)

    def measure_current(self):
        if self.inst is None: return 0.0
        try:
            val = self.inst.query("MEAS:CURR?")
            return float(val)
        except:
            return 0.0

    def measure_voltage(self):
        if self.inst is None: return 0.0
        try:
            val = self.inst.query("MEAS:VOLT?")
            return float(val)
        except:
            return 0.0

    def measure_current_voltage(self):
        if self.inst is None: return 0.0, 0.0
        curr = self.measure_current()
        volt = self.measure_voltage()
        return curr, volt

    # --- NEW FUNCTIONS ADDED FOR I-V CHECK ---

    def set_output(self, state: bool):
        """Turns the SourceMeter output ON (True) or OFF (False)."""
        if self.inst is None: return
        command = "ON" if state else "OFF"
        self.inst.write(f"OUTP {command}")

    def set_voltage(self, voltage: float):
        """Sets the source voltage value immediately."""
        if self.inst is None: return
        self.inst.write("SOUR:FUNC VOLT")
        self.inst.write(f"SOUR:VOLT {voltage}")

    def setup_iv_measurement(self, current_compliance=0.01):
        """
        Configures the SMU to source voltage and measure current.
        current_compliance protects the sample (default 10mA).
        """
        if self.inst is None: return
        self.inst.write("SOUR:FUNC VOLT")
        self.inst.write("SENS:FUNC 'CURR'")
        self.inst.write(f"SENS:CURR:PROT {current_compliance}")

    def close(self):
        """Close the VISA connection."""
        if self.inst:
            try:
                self.set_output(False) # Ensure output is off before closing
                self.inst.close()
            except:
                pass
        self.inst = None

if __name__ == "__main__":
    rm = pyvisa.ResourceManager()
    print("Available resources:", rm.list_resources())
    test_resource = 'USB0::0x05E6::0x2450::04644451::INSTR'
    try:
        sm = SourceMeter(test_resource)
        sm.setup_iv_measurement()
        sm.set_output(True)
        sm.set_voltage(1.0)
        c, v = sm.measure_current_voltage()
        print(f"Measured at 1V: Current={c:.6e} A, Voltage={v:.6f} V")
        sm.set_output(False)
        sm.close()
    except Exception as e:
        print(f"Test failed: {e}")
        