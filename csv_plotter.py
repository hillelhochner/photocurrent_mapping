import numpy as np
import matplotlib.pyplot as plt
import csv


class CSVPlotter:
    def __init__(self, file_path):
        self.file_path = file_path
        self.raw_data = []

    def load_csv(self):
        """Load CSV data from file."""
        with open(self.file_path, newline='', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)  # skip header
            for row in reader:
                self.raw_data.append(row)

    def process_data(self):
        """Convert CSV rows into numpy arrays."""
        try:
            X = np.array([float(row[0]) for row in self.raw_data])
            Y = np.array([float(row[1]) for row in self.raw_data])
            Current = np.array([float(row[2]) for row in self.raw_data])

            # Handle PD2 (strip % if exists)
            PD2_raw = [row[4].replace('%', '') for row in self.raw_data]
            PD2 = np.array([float(v) for v in PD2_raw])

            return X, Y, Current, PD2

        except Exception as e:
            raise ValueError(f"Error processing CSV data: {e}")

    def reshape_data(self, X, Y, Current, PD2):
        """Rebuild 2D grid like in automation module."""
        unique_x = np.unique(X.round(decimals=3))
        num_cols = len(unique_x)

        if num_cols == 0:
            raise ValueError("No valid X data found.")

        num_rows = int(np.ceil(len(Current) / num_cols))

        target_length = num_rows * num_cols
        padding_size = target_length - len(Current)

        if padding_size > 0:
            Current = np.pad(Current, (0, padding_size), constant_values=0)
            PD2 = np.pad(PD2, (0, padding_size), constant_values=0)

        img_current = Current.reshape((num_rows, num_cols))
        img_pd2 = PD2.reshape((num_rows, num_cols))

        return img_current, img_pd2

    def plot(self, snake=False, fast_axis='X'):
        """Main plotting function."""

        self.load_csv()
        X, Y, Current, PD2 = self.process_data()
        img_current, img_pd2 = self.reshape_data(X, Y, Current, PD2)

        num_rows, num_cols = img_current.shape

        # --- Handle snake pattern ---
        if snake:
            if fast_axis == 'X':
                for i in range(num_rows):
                    if i % 2 == 1:
                        img_current[i, :] = img_current[i, ::-1]
                        img_pd2[i, :] = img_pd2[i, ::-1]
            else:
                for j in range(num_cols):
                    if j % 2 == 1:
                        img_current[:, j] = img_current[::-1, j]
                        img_pd2[:, j] = img_pd2[::-1, j]

        # --- Handle axis orientation ---
        if fast_axis == 'Y':
            img_current = img_current.T
            img_pd2 = img_pd2.T

        # Normalize PD2 to %
        pd2_max = np.max(img_pd2)
        if pd2_max > 0:
            img_pd2 = (img_pd2 / pd2_max) * 100

        extent = [X.min(), X.max(), Y.min(), Y.max()]

        # --- Plot ---
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 5))

        im1 = ax1.imshow(img_current, cmap='jet', origin='lower',
                         extent=extent, aspect='auto', interpolation='nearest')
        plt.colorbar(im1, ax=ax1, label='Current / Signal')
        ax1.set_title("Device Signal")

        im2 = ax2.imshow(img_pd2, cmap='afmhot', origin='lower',
                         extent=extent, aspect='auto',
                         interpolation='nearest', vmin=0, vmax=120)
        plt.colorbar(im2, ax=ax2, label='Reflection (%)')
        ax2.set_title("Reflection (PD2)")

        ax1.invert_xaxis()
        ax2.invert_xaxis()

        plt.tight_layout()
        plt.show()


#from csv_plotter import CSVPlotter

plotter = CSVPlotter(r"C:\Users\Owner\Documents\PC measurments\germenium diode mes3csv.csv")
#plotter = CSVPlotter("Users\Owner\Documents\PC measurments\ge.gr 30.4 mapping.csv")


# Match your scan settings:
plotter.plot(
    snake=False,        # or False
    fast_axis='X'      # 'X' or 'Y'
)