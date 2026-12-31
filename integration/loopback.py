"""Drive the actual ROS 2 bridge against a disposable local Mosquitto process."""
from array import array
from contextlib import contextmanager
import os
from queue import Empty, Queue
import signal
import subprocess
import sys
import time

import cv2
import numpy as np
import paho.mqtt.client as mqtt
import rclpy
from sensor_msgs.msg import Image, Range

# Isolate the test from default ROS and MQTT endpoints.
PORT = 18884
os.environ.update(ROS_DOMAIN_ID="87", ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST")


@contextmanager
def process(*args, **kwargs):
    child = subprocess.Popen(args, **kwargs)
    try:
        yield child
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def exercise(bridge, client, observed):
    node = rclpy.create_node("synthetic_dock")
    ranges = node.create_publisher(Range, "dock/range", 1)
    images = node.create_publisher(Image, "dock/image", 1)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    marker = cv2.aruco.generateImageMarker(dictionary, 7, 120)
    pixels = np.pad(marker, 20, constant_values=255)
    image = Image(height=160, width=160, step=160, encoding="mono8")
    image.data = array("B", pixels.tobytes())
    distance = Range(min_range=0.03, max_range=1.5, radiation_type=Range.INFRARED)

    def expect(state, metres, contact):
        deadline = time.monotonic() + 15
        last = None
        while time.monotonic() < deadline:
            if bridge.poll() is not None:
                raise RuntimeError(f"Bridge exited with code {bridge.returncode}")
            distance.range = metres
            image.header.stamp = distance.header.stamp = node.get_clock().now().to_msg()
            ranges.publish(distance)
            images.publish(image)
            if contact is not None:
                client.publish("docklab/contact", contact, retain=False)
            rclpy.spin_once(node, timeout_sec=0.03)
            try:
                last = observed.get(timeout=0.05)
            except Empty:
                continue
            if last == state:
                print(f"Observed {state}", flush=True)
                return
        raise AssertionError(f"Expected {state}, last status was {last}")

    try:
        expect("undocked", 0.64, "OFF")
        expect("nearby", 0.12, "OFF")
        expect("docked", 0.08, "ON")
        expect("conflict", 0.38, "ON")
        # Keep ROS data fresh while dropping only the contact heartbeat.
        expect("unknown", 0.08, None)
        expect("docked", 0.08, "ON")
    finally:
        node.destroy_node()


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    observed = Queue()
    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe("docklab/status")

    client.on_connect = on_connect
    client.on_message = lambda client, userdata, msg: observed.put(msg.payload.decode())
    with process("mosquitto", "-p", str(PORT)) as broker:
        for _ in range(50):
            time.sleep(0.05)
            if broker.poll() is not None:
                raise RuntimeError("Test broker failed to start")
            try:
                client.connect("127.0.0.1", PORT)
                break
            except ConnectionRefusedError:
                continue
        else:
            raise RuntimeError("Test broker unavailable")
        client.loop_start()
        rclpy.init()
        try:
            env = dict(os.environ, MQTT_HOST="127.0.0.1", MQTT_PORT=str(PORT),
                       MQTT_USER="test", MQTT_PASSWORD="example-only")
            with process(sys.executable, "-m", "docklab.bridge", env=env) as bridge:
                exercise(bridge, client, observed)
        finally:
            rclpy.try_shutdown()
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    main()
