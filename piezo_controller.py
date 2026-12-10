import time
import numpy as np
from mcculw import ul
from mcculw.enums import ULRange

class PiezoStageController3D:
    def __init__(self, board_num=0, channel_x=0, channel_y=1, channel_z=2,
                 v_min=0, v_max=7, volts_per_micron=1/2.025, ramp_step_ms=10):
        """
        Initialize 3-axis piezo stage controller.
        board_num: Board number as configured in InstaCal
        channel_x/y/z: AO channels for X, Y, and Z axes
        v_min, v_max: Voltage range (hardware-dependent)
        volts_per_micron: Conversion ratio from microns to volts
        ramp_step_ms: Time step for each ramp increment (in milliseconds)
        """

        self.board_num = board_num
        self.channel_x = channel_x
        self.channel_y = channel_y
        self.channel_z = channel_z

        self.v_min = v_min
        self.v_max = v_max
        self.volts_per_micron = volts_per_micron
        self.ramp_step_ms = ramp_step_ms / 1000.0  # convert to seconds

        # --- FIX ---
        # We must determine the ULRange from v_min and v_max for the
        # mcculw library calls to work correctly.
        # This is a common source of errors.
        if v_min == 0 and v_max == 10:
            self.ul_range = ULRange.UNI10VOLTS
        elif v_min == 0 and v_max == 5:
            self.ul_range = ULRange.UNI5VOLTS
        elif v_min == -10 and v_max == 10:
            self.ul_range = ULRange.BIP10VOLTS
        elif v_min == -5 and v_max == 5:
            self.ul_range = ULRange.BIP5VOLTS
        else:
            # Add other ranges as needed, or default
            print(f"Warning: Custom voltage range ({v_min}-{v_max}). "
                  f"Defaulting to UNI10VOLTS. This may be incorrect.")
            self.ul_range = ULRange.UNI10VOLTS

        # Track current voltage per axis
        self.current_voltage_x = 0.0
        self.current_voltage_y = 0.0
        self.current_voltage_z = 0.0

        # Try to zero on init, but don't crash if hardware isn't found
        try:
            self._safe_write_voltage(0.0, self.channel_x)
            self._safe_write_voltage(0.0, self.channel_y)
            self._safe_write_voltage(0.0, self.channel_z)
        except Exception:
            pass

            # --- FIX 1 ---

    # Renamed to _safe_write_voltage (with underscore) to match
    # the call in _ramp_to_voltage.
    def _safe_write_voltage(self, voltage, channel):
        """Safely write voltage to a specific AO channel"""
        if voltage < self.v_min or voltage > self.v_max:
            # Clamp instead of erroring on tiny floating point differences
            #voltage = np.clip(voltage, self.v_min, self.v_max)
            raise ValueError(f"Voltage {voltage:.3f} V out of range ({self.v_min}-{self.v_max})")

        # --- FIX 2 ---
        # Correctly added self.ul_range to the library calls.
        # This was a hidden bug that would have caused the next error.
        data_value = ul.from_eng_units(self.board_num, self.ul_range, voltage)
        ul.a_out(self.board_num, channel, self.ul_range, data_value)

        # Update current voltage tracking
        if channel == self.channel_x:
            self.current_voltage_x = voltage
        elif channel == self.channel_y:
            self.current_voltage_y = voltage
        elif channel == self.channel_z:
            self.current_voltage_z = voltage

    def _ramp_to_voltage(self, target_v, channel):
        """Gradually ramp from current voltage to target voltage for a single axis"""
        if channel == self.channel_x:
            start_v = self.current_voltage_x
        elif channel == self.channel_y:
            start_v = self.current_voltage_y
        elif channel == self.channel_z:
            start_v = self.current_voltage_z
        else:
            raise ValueError("Invalid channel")

        vmax = 0.1
        delta_v = abs(target_v - start_v)

        # --- FIX 3 ---
        # This is the fix for the 'float' object error.
        # We must calculate an *integer* number of steps.
        if delta_v < 1e-6:  # Effectively zero
            num_steps = 0
        else:
            # Use ceiling to ensure we always take at least one step
            # and that the result is an integer.
            num_steps = int(np.ceil(delta_v / vmax))

        # np.linspace needs the number of *points* (steps + 1)
        num_points = num_steps + 1

        # Use num_points, which is now a guaranteed integer
        for v in np.linspace(start_v, target_v, num_points):
            self._safe_write_voltage(v, channel)
            time.sleep(self.ramp_step_ms)

    def move_to(self, x=None, y=None, z=None):
        """
        Move the stage along each axis sequentially (axis-by-axis).
        x, y, z: Absolute target positions in microns
        """
        # X-axis movement
        if x is not None:
            v_x = x * self.volts_per_micron
            self._ramp_to_voltage(v_x, self.channel_x)

        # Y-axis movement
        if y is not None:
            v_y = y * self.volts_per_micron
            self._ramp_to_voltage(v_y, self.channel_y)

        # Z-axis movement
        if z is not None:
            v_z = z * self.volts_per_micron
            self._ramp_to_voltage(v_z, self.channel_z)

    def move_steps(self, dx=0, dy=0, dz=0):
        """
        Move the stage by relative step values (in microns).
        dx/dy/dz: Relative movement per axis in microns
        """

        if dx != 0:
            new_x = (self.current_voltage_x / self.volts_per_micron) + dx
            self.move_to(x=new_x)
        if dy != 0:
            new_y = (self.current_voltage_y / self.volts_per_micron) + dy
            self.move_to(y=new_y)
        if dz != 0:
            new_z = (self.current_voltage_z / self.volts_per_micron) + dz
            self.move_to(z=new_z)

    def zero(self):
        """Return all axes to 0 position (voltage = 0)"""
        self.move_to(x=0, y=0, z=0)

    def get_current_position(self):
        """Return current position (in microns) for all axes"""
        x = self.current_voltage_x / self.volts_per_micron
        y = self.current_voltage_y / self.volts_per_micron
        z = self.current_voltage_z / self.volts_per_micron
        return x, y, z