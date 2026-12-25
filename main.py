from flask import Flask, Response, render_template, request, jsonify
from threading import Thread, Condition
from datetime import datetime
from radar import Radar
from camera import CameraSettings
import cv2
import time


app = Flask(__name__)


# ==========================================
# Streaming output
# ==========================================

class StreamingOutput:
    def __init__(self):
        self.frame = None
        self.condition = Condition()

    def write(self, frame):
        with self.condition:
            self.frame = frame
            self.condition.notify_all()


# ==========================================
# Camera configuration
# ==========================================

camera = cv2.VideoCapture("/dev/video0", cv2.CAP_V4L2)

if not camera.isOpened():
    raise RuntimeError("Cannot open camera")

camera.set(
    cv2.CAP_PROP_FOURCC,
    cv2.VideoWriter_fourcc(*"MJPG")
)

camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
camera.set(cv2.CAP_PROP_FPS, 30)


# ==========================================
# Device initialization
# ==========================================

output = StreamingOutput()
radar = Radar("/dev/serial0")
camera_settings = CameraSettings("/dev/video0")


# ==========================================
# CPU temperature
# ==========================================

def get_cpu_temp():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        return int(f.read()) / 1000


# ==========================================
# Camera and radar overlay
# ==========================================

def draw_overlay(frame, fps, cpu_temp):
    data = radar.get_data()

    WHITE = (255, 255, 255)
    GREEN = (0, 255, 0)
    RED = (0, 0, 255)
    YELLOW = (0, 255, 255)

    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # CPU temperature color
    if cpu_temp < 70:
        cpu_color = GREEN
    elif cpu_temp < 80:
        cpu_color = YELLOW
    else:
        cpu_color = RED

    # Camera information
    lines = [
        (timestamp, WHITE),
        ("Kamera 01 - Salon", WHITE),
        (f"FPS: {fps:.1f}", GREEN),
        (f"CPU: {cpu_temp:.1f} C", cpu_color)
    ]

    # Radar information
    if data is None:
        lines.extend([
            ("Presence: UNKNOWN", RED),
            ("Static Dist: --", WHITE),
            ("Motion Dist: --", WHITE)
        ])

    else:
        presence = data["presence"]

        lines.extend([
            (
                f"Presence: {'YES' if presence else 'NO'}",
                GREEN if presence else WHITE
            ),
            (
                f"Static Dist: {data['static_distance']:.2f} m",
                WHITE
            ),
            (
                f"Motion Dist: {data['motion_distance']:.2f} m",
                WHITE
            )
        ])

    # Overlay configuration
    x = 10
    y = 10

    padding = 10
    line_height = 40
    section_gap = 20

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 1
    thickness = 2

    width = 450

    height = (
        len(lines) * line_height
        + section_gap
        + 2 * padding
    )

    # Transparent background
    roi = frame[y:y+height, x:x+width]

    cv2.convertScaleAbs(
        roi,
        dst=roi,
        alpha=0.5,
        beta=0
    )

    # Draw text
    for i, (text, color) in enumerate(lines):

        text_y = y + padding + 25 + i * line_height

        if i >= 4:
            text_y += section_gap

        cv2.putText(
            frame,
            text,
            (x + padding, text_y),
            font,
            font_scale,
            color,
            thickness
        )

    # Separator between camera and radar
    separator_y = y + padding + 4 * line_height

    cv2.line(
        frame,
        (x + padding, separator_y),
        (x + width - padding, separator_y),
        (150, 150, 150),
        1
    )


# ==========================================
# Camera capture thread
# ==========================================

def capture_frames():
    previous_time = time.monotonic()
    fps = 0

    cpu_temp = get_cpu_temp()
    last_temp_update = time.monotonic()

    while True:
        ret, frame = camera.read()

        if not ret:
            print("Camera read error")
            break

        current_time = time.monotonic()

        # Update CPU temperature every second
        if current_time - last_temp_update >= 1:
            cpu_temp = get_cpu_temp()
            last_temp_update = current_time

        # Calculate FPS
        dt = current_time - previous_time
        previous_time = current_time

        if dt > 0:
            fps = 0.9 * fps + 0.1 * (1 / dt)

        # Draw camera and radar information
        draw_overlay(frame, fps, cpu_temp)

        # Encode frame as JPEG
        ret, jpeg = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, 75]
        )

        if ret:
            output.write(jpeg.tobytes())


# ==========================================
# MJPEG streaming
# ==========================================

def generate_frames():
    last_frame = None

    while True:
        with output.condition:
            output.condition.wait_for(
                lambda: (
                    output.frame is not None
                    and output.frame is not last_frame
                )
            )

            frame = output.frame
            last_frame = frame

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n'
            + frame + b'\r\n'
        )


# ==========================================
# Flask routes
# ==========================================

@app.route("/video")
def video():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/")
def index():
    return render_template("index.html")


# ==========================================
# Camera settings API
# ==========================================

@app.route("/api/camera/settings", methods=["GET"])
def get_camera_settings():

    try:
        return jsonify(camera_settings.get_settings())

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/camera/settings", methods=["POST"])
def set_camera_settings():

    try:
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return jsonify({"error": "Invalid JSON"}), 400

        camera_settings.set_control(
            data["name"],
            data["value"]
        )

        return jsonify(camera_settings.get_settings())

    except (ValueError, KeyError, TypeError) as e:
        return jsonify({"error": str(e)}), 400

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/camera/reset", methods=["POST"])
def reset_camera_settings():

    try:
        return jsonify(camera_settings.reset())

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/camera/save", methods=["POST"])
def save_camera_settings():

    try:
        return jsonify(camera_settings.save())

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==========================================
# Main
# ==========================================

if __name__ == "__main__":

    # Load saved camera settings
    try:
        camera_settings.load()

    except Exception as e:
        print(f"Camera settings error: {e}")

    # Start radar
    radar.start()

    # Start camera capture
    Thread(
        target=capture_frames,
        daemon=True
    ).start()

    # Start Flask server
    try:
        app.run(
            host="0.0.0.0",
            port=5000,
            threaded=True
        )

    finally:
        camera.release()