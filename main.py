from flask import Flask, Response
from threading import Thread, Condition
import cv2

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

def capture_frames():
    while True:
        ret, frame = camera.read()

        if not ret:
            print("Camera read error")
            break

        ret, jpeg = cv2.imencode(".jpg", frame)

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


@app.route("/")
def video():
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


if __name__ == "__main__":
    Thread(target=capture_frames, daemon=True).start()

    try:
        app.run(host="0.0.0.0",
                port=5000,
                threaded=True)
    finally:
        camera.release()
