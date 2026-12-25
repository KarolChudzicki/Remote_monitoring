import subprocess
import json

from pathlib import Path
from threading import RLock


class CameraSettings:

    CONTROLS = {
        "brightness": (-64, 64, 0),
        "contrast": (0, 64, 30),
        "saturation": (0, 128, 35),
        "hue": (-40, 40, 0),
        "sharpness": (0, 6, 3),
        "gamma": (72, 500, 100),
        "gain": (0, 100, 0),
        "backlight_compensation": (0, 2, 1),

        "white_balance_automatic": (0, 1, 1),
        "white_balance_temperature": (2800, 6500, 4600),

        "auto_exposure": (1, 3, 3),
        "exposure_time_absolute": (1, 5000, 156),
        "exposure_dynamic_framerate": (0, 1, 0),

        "power_line_frequency": (0, 2, 2)
    }

    def __init__(self, device="/dev/video0"):
        self.device = device
        self.lock = RLock()

        self.config_path = (
            Path(__file__).resolve().parent
            / "camera_settings.json"
        )

    # ==========================================
    # V4L2 command
    # ==========================================

    def run_command(self, *args):
        result = subprocess.run(
            ["v4l2-ctl", "-d", self.device, *args],
            capture_output=True,
            text=True,
            timeout=5
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())

        return result.stdout.strip()

    # ==========================================
    # Read camera settings
    # ==========================================

    def get_settings(self):
        with self.lock:
            names = ",".join(self.CONTROLS)

            output = self.run_command(
                f"--get-ctrl={names}"
            )

            settings = {}

            for line in output.splitlines():
                if ":" not in line:
                    continue

                name, value = line.split(":", 1)
                name = name.strip()

                if name in self.CONTROLS:
                    settings[name] = int(
                        value.strip().split()[0]
                    )

            return settings

    # ==========================================
    # Change single parameter
    # ==========================================

    def set_control(self, name, value):
        with self.lock:

            if name not in self.CONTROLS:
                raise ValueError("Unknown camera control")

            if type(value) is not int:
                raise ValueError("Expected integer value")

            minimum, maximum, _ = self.CONTROLS[name]

            if not minimum <= value <= maximum:
                raise ValueError("Value outside allowed range")

            if name == "auto_exposure" and value not in (1, 3):
                raise ValueError("Invalid exposure mode")

            self.run_command(
                f"--set-ctrl={name}={value}"
            )

    # ==========================================
    # Apply multiple settings
    # ==========================================

    def apply_settings(self, settings):
        with self.lock:

            # Temporarily enable manual modes
            self.set_control("white_balance_automatic", 0)
            self.set_control("auto_exposure", 1)

            try:
                for name, value in settings.items():

                    if name in (
                        "white_balance_automatic",
                        "auto_exposure"
                    ):
                        continue

                    if name in self.CONTROLS:
                        self.set_control(name, value)

            finally:
                # Restore requested automatic modes
                self.set_control(
                    "white_balance_automatic",
                    settings.get("white_balance_automatic", 1)
                )

                self.set_control(
                    "auto_exposure",
                    settings.get("auto_exposure", 3)
                )

    # ==========================================
    # Restore factory defaults
    # ==========================================

    def reset(self):
        defaults = {
            name: limits[2]
            for name, limits in self.CONTROLS.items()
        }

        self.apply_settings(defaults)

        return self.get_settings()

    # ==========================================
    # Save settings
    # ==========================================

    def save(self):
        with self.lock:
            settings = self.get_settings()

            temporary_path = self.config_path.with_suffix(
                ".tmp"
            )

            with open(temporary_path, "w") as file:
                json.dump(settings, file, indent=4)

            temporary_path.replace(self.config_path)

            return settings

    # ==========================================
    # Load saved settings
    # ==========================================

    def load(self):
        with self.lock:

            if not self.config_path.exists():
                return

            with open(self.config_path, "r") as file:
                settings = json.load(file)

            self.apply_settings(settings)

            print("Camera settings loaded")