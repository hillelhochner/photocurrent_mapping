"""
lockin_bridge.py - Zurich Instruments MFLI Version
Maintains the same interface as the Moku version for seamless integration.
"""

import logging
from zhinst.toolkit import Session
import numpy as np


s = Session("169.254.254.194", 8004)
print(s.devices)

# Set up basic logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

class PhotocurrentLockIn:
    def __init__(self, server_host: str, device_id: str = "dev3xxx"):
        """
        Args:
            server_host (str): IP of the PC running LabOne (usually '127.0.0.1').
            device_id (str): The serial number of your MFLI (e.g., 'dev3001').
        """
        self.server_host = server_host
        self.device_id = device_id
        self.session = None
        self.device = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()

    def connect(self):
        try:
            logging.info(f"Connecting to LabOne Data Server at {self.server_host}...")

            self.session = Session(self.server_host)

            # 👇 ADD THIS
            print("DEBUG: Session created")
            print("DEBUG: Visible devices:", self.session.devices)

            logging.info(f"Connecting to MFLI Device {self.device_id}...")
            self.device = self.session.connect_device(self.device_id)

            print("DEBUG: Device object:", self.device)

            logging.info("Successfully connected to Zurich Instruments MFLI.")
            return self

        except Exception as error:
            logging.error(f"Failed to connect to MFLI: {error}")
            raise

    def disconnect(self):
        # zhinst-toolkit sessions close automatically when the object is deleted,
        # but we keep this for interface compatibility.
        self.device = None
        self.session = None
        logging.info("MFLI Connection released.")

    def configure_input_frontend(self, channel: int = 1, use_50_ohm: bool = False, use_ac_coupling: bool = False):
        """
        Configures MFLI physical input. 
        Note: MFLI inputs are indexed starting at 0 in the node tree.
        """
        idx = channel - 1
        logging.info(f"Configuring MFLI Input {channel}")
        
        # 1 = 50 Ohm, 0 = 1 MOhm
        self.device.sigins[idx].imp50(1 if use_50_ohm else 0)
        # 1 = AC, 0 = DC
        self.device.sigins[idx].ac(1 if use_ac_coupling else 0)
        # Ensure input is turned on
        self.device.sigins[idx].on(1)

    def configure_demodulation(self, reference_frequency_hz: float, phase_shift_degrees: float = 0.0):
        """Sets the internal oscillator and demodulator phase."""
        logging.info(f"Setting MFLI Reference: {reference_frequency_hz} Hz")
        # Set oscillator frequency
        self.device.oscs[0].freq(reference_frequency_hz)
        # Set phase for the first demodulator
        self.device.demods[0].phaseshift(phase_shift_degrees)

    def configure_low_pass_filter(self, cutoff_frequency_hz: float, slope_db_per_octave: str = 'Slope12dB'):
        logging.info(f"Setting MFLI Filter: {cutoff_frequency_hz} Hz")

        # Convert bandwidth → time constant
        tau = 1 / (2 * np.pi * cutoff_frequency_hz)

        order = 2 if '12dB' in slope_db_per_octave else 4

        self.device.demods[0].timeconstant(tau)
        self.device.demods[0].order(order)

    def get_measurement(self) -> dict:
        """
        Reads a single sample from the demodulator.
        Returns a dict matching the structure expected by the automation module.
        """
        if not self.device:
            raise RuntimeError("MFLI not connected.")
            
        # Poll the latest sample from the node tree
        sample = self.device.demods[0].sample.read()
        
        # Reformat into the dictionary format expected by automation.py
        # We pack X and Y into lists to mimic the Moku's 'frame' return style
        return {
            'ch1': [sample['x'][0]], # Real component (X)
            'ch2': [sample['y'][0]], # Imaginary component (Y)
            'r': [sample['r'][0]],   # Magnitude
            'phi': [sample['phi'][0]] # Phase
        }
