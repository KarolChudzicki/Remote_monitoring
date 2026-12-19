from c4002 import C4002Sensor, TargetState
from datetime import datetime

sensor = C4002Sensor(
    port="/dev/serial0",
    baudrate=115200
)

sensor.connect()

try:
    while True:
        data = sensor.read_packet()

        if data is None:
            continue

        if getattr(data, "is_calibrating", False):
            continue

        # Clear terminal
        print("\033[2J\033[H", end="")

        print("=" * 45)
        print("DFRobot C4002 - Radar Monitor")
        print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        print("=" * 45)

        print(f"Target state: {data.target_state_name}")
        print(f"Presence: {data.presence_detected}")
        print(f"Light: {data.ambient_light_lux:.1f} lux")

        print("\n--- Static presence ---")
        print(f"Distance: {data.presence_distance_m:.2f} m")
        print(f"Energy: {data.presence_energy}")
        print(f"Countdown: {data.presence_countdown_s} s")

        print("\n--- Motion ---")
        print(f"Distance: {data.motion_distance_m:.2f} m")
        print(f"Energy: {data.motion_energy}")
        print(f"Speed: {data.motion_speed_m_s:.2f} m/s")
        print(f"Direction: {data.motion_direction_name}")

        print("\n--- Detection gates ---")
        print(f"Bitmask: {data.gate_bitmask:032b}")

        active_gates = [
            i for i in range(32)
            if data.gate_bitmask & (1 << i)
        ]

        print(f"Active gates: {active_gates}")
        print("=" * 45, flush=True)

except KeyboardInterrupt:
    print("\nRadar stopped")

finally:
    sensor.close()