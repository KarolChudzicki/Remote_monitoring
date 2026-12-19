from flask import Flask, Response, render_template
from threading import Thread, Condition
import cv2
from datetime import datetime
import time
from radar import Radar

app = Flask(__name__)


class StreamingOutput:
    def __init__(self):
        self.frame = None
        self.condition = Condition()

    def write(self, frame):
        with self.condition:
            self.frame = frame
            self.condition.notify_all()


camera = cv2.VideoCapture("/dev/video0", cv2.CAP_V4L2)

if not camera.isOpened():
    raise RuntimeError("Cannot open camera")

camera.set(cv2.CAP_PROP_FOURCC,
           cv2.VideoWriter_fourcc(*"MJPG"))

camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
camera.set(cv2.CAP_PROP_FPS, 30)


output = StreamingOutput()
radar = Radar("/dev/serial0")

def get_cpu_temp():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        return int(f.read()) / 1000
    
    
def draw_radar_overlay(frame):
    data = radar.get_data()

    x = frame.shape[1] - 540
    y = 10

    roi = frame[y:y+290, x:x+530]

    cv2.convertScaleAbs(
        roi, dst=roi, alpha=0.5, beta=0
    )

    lines = [
        ("Radar 01 - Salon", (255, 255, 255))
    ]

    if data is None:
        lines.append(
            ("Radar: OFFLINE", (0, 0, 255))
        )

    else:
        presence = data["presence"]

        presence_color = (
            (0, 255, 0) if presence
            else (255, 255, 255)
        )

        lines.extend([
            (
                f"Presence: {'YES' if presence else 'NO'}",
                presence_color
            ),
            (
                f"Static Dist: {data['static_distance']:.2f} m",
                (255, 255, 255)
            ),
            (
                f"Motion Dist: {data['motion_distance']:.2f} m",
                (255, 255, 255)
            ),
            (
                f"Speed: {data['speed']:.2f} m/s",
                (255, 255, 255)
            ),
            (
                f"Direction: {data['direction']}",
                (255, 255, 255)
            )
        ])

    for i, (text, color) in enumerate(lines):
        cv2.putText(
            frame,
            text,
            (x + 10, y + 35 + i * 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            color,
            2
        )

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
        if current_time - last_temp_update >= 1:
            cpu_temp = get_cpu_temp()
            last_temp_update = current_time
        dt = current_time - previous_time
        previous_time = current_time

        if dt > 0:
            fps = 0.9 * fps + 0.1 * (1 / dt)

        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        
        roi = frame[10:190, 10:450]

        cv2.convertScaleAbs(
            roi, dst=roi, alpha=0.5, beta=0
        )
        
        cv2.putText(
            frame, f"CPU: {cpu_temp:.1f} C", (20, 160),
            cv2.FONT_HERSHEY_SIMPLEX,
            1, (255, 255, 255), 2
        )

        cv2.putText(
            frame, timestamp, (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1, (255, 255, 255), 2
        )

        cv2.putText(
            frame, f"FPS: {fps:.1f}", (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            1, (0, 255, 0), 2
        )

        cv2.putText(
            frame, "Kamera 01 - Salon", (20, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            1, (255, 255, 255), 2
        )
        
        draw_radar_overlay(frame)

        ret, jpeg = cv2.imencode(
            ".jpg", frame,
            [cv2.IMWRITE_JPEG_QUALITY, 75]
        )

        ret, jpeg = cv2.imencode(
            ".jpg", frame,
            [cv2.IMWRITE_JPEG_QUALITY, 75]
        )

        if ret:
            output.write(jpeg.tobytes())


def generate_frames():
    while True:
        with output.condition:
            output.condition.wait_for(
                lambda: output.frame is not None
            )

            frame = output.frame
            output.condition.wait_for(
                lambda: output.frame is not frame
            )

            frame = output.frame

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n'
               + frame + b'\r\n')


@app.route("/video")
def video():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/")
def index():
    return render_template("index.html")


if __name__ == "__main__":
    radar.start()

    Thread(
        target=capture_frames,
        daemon=True
    ).start()

    try:
        app.run(
            host="0.0.0.0",
            port=5000,
            threaded=True
        )
    finally:
        camera.release()
