import serial

radar = serial.Serial(
    port="/dev/serial0",
    baudrate=115200,
    timeout=1
)

while True:
    data = radar.read(256)

    if data:
        print(data.hex(" ").upper())