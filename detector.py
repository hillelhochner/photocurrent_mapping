import nidaqmx
from nidaqmx.system import System
from nidaqmx.constants import AcquisitionType


class Detector:
    """
    Interface for NI-DAQ analog inputs (Supports multiple channels).
    """

    def __init__(self, device_name="Dev1", channels=["ai0"],
                 sample_rate=1000, samples_per_read=10):
        self.device_name = device_name
        self.channels = channels
        self.sample_rate = sample_rate
        self.samples_per_read = samples_per_read

        # Check connection
        if not self.is_device_connected():
            raise RuntimeError(f"Device '{device_name}' NOT detected.")

        self.task = nidaqmx.Task()

        # Add all requested channels
        for ch in self.channels:
            chan_name = f"{device_name}/{ch}"
            self.task.ai_channels.add_ai_voltage_chan(chan_name)

        self.task.timing.cfg_samp_clk_timing(
            rate=self.sample_rate,
            sample_mode=AcquisitionType.FINITE,
            samps_per_chan=self.samples_per_read
        )

    def is_device_connected(self):
        try:
            system = System.local()
            device_names = [device.name for device in system.devices]
            return self.device_name in device_names
        except:
            return False

    def read_voltage(self):
        """
        Returns a LIST of average voltages, one per channel.
        """
        # Read returns:
        # - list of floats (if 1 chan, 1 sample) -> we use averages so it returns list of samples
        # - list of lists (if >1 chan)

        try:
            raw_data = self.task.read(number_of_samples_per_channel=self.samples_per_read)

            # Case 1: Single Channel (list of floats)
            if len(self.channels) == 1:
                avg = sum(raw_data) / len(raw_data)
                return [avg]

            # Case 2: Multiple Channels (list of lists)
            results = []
            for chan_data in raw_data:
                avg = sum(chan_data) / len(chan_data)
                results.append(avg)

            return results
        except Exception as e:
            print(f"Detector Read Error: {e}")
            return [0.0] * len(self.channels)

    def close(self):
        try:
            self.task.stop()
            self.task.close()
        except:
            pass