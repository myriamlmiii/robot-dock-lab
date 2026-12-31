"""ROS 2 sensor subscribers and a read-only MQTT status publisher."""
import os
import time
from collections import deque

from .core import Monitor, range_reading
from .vision import DockCamera

CONTACT = "docklab/contact"
STATUS = "docklab/status"


def main():
    import paho.mqtt.client as mqtt
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, Range

    camera = DockCamera()
    monitor = Monitor()
    # Deliver just the latest heartbeat to the ROS executor thread.
    inbox = deque(maxlen=1)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(os.environ["MQTT_USER"], os.environ["MQTT_PASSWORD"])

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(CONTACT, qos=0)

    def on_message(client, userdata, message):
        inbox.append((message.payload, message.retain, time.monotonic()))

    def on_disconnect(client, userdata, flags, reason_code, properties):
        inbox.append((b"", False, time.monotonic()))

    client.on_disconnect = on_disconnect
    client.on_connect = on_connect
    client.on_message = on_message
    rclpy.init()
    node = rclpy.create_node("dock_observer")

    def publish():
        try:
            monitor.heartbeat(*inbox.pop())
        except IndexError:
            pass
        now = node.get_clock().now().nanoseconds
        status = monitor.status(now, time.monotonic())
        if client.is_connected():
            client.publish(STATUS, status, qos=0, retain=False)

    node.create_subscription(Range, "dock/range", lambda m: monitor.update("distance", range_reading(m)),
                             qos_profile_sensor_data)
    node.create_subscription(Image, "dock/image", lambda m: monitor.update("marker", camera.read(m)),
                             qos_profile_sensor_data)
    node.create_timer(0.25, publish)
    try:
        client.connect(os.environ.get("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883")), 30)
        client.loop_start()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()
        client.loop_stop()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
