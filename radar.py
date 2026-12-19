from c4002 import C4002Sensor
from threading import Thread, Lock
import time


class Radar:
    def __init__(self, port="/dev/serial0"):
        self.port = port
        self.lock = Lock()
        self.data = None
        self.last_update = 0

    def start(self):
        Thread(
            target=self.read_loop,
            daemon=True
        ).start()

    def read_loop(self):
        while True:
            sensor = None

            try:
                sensor = C4002Sensor(
                    port=self.port,
                    baudrate=115200
                )

                sensor.connect()

                while True:
                    data = sensor.read_packet()

                    if data is None:
                        continue

                    if getattr(data, "is_calibrating", False):
                        continue

                    with self.lock:
                        self.data = {
                            "presence": data.presence_detected,
                            "static_distance": data.presence_distance_m,
                            "motion_distance": data.motion_distance_m,
                            "speed": data.motion_speed_m_s,
                            "direction": data.motion_direction_name
                        }

                        self.last_update = time.monotonic()

            except Exception as e:
                print(f"Radar error: {e}")

            finally:
                if sensor is not None:
                    try:
                        sensor.close()
                    except Exception:
                        pass

            time.sleep(2)

    def get_data(self):
        with self.lock:
            if self.data is None:
                return None

            if time.monotonic() - self.last_update > 3:
                return None

            return self.data.copy()