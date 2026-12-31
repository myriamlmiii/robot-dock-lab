# Connect a test dock

Keep the robot stationary during setup. This example assumes an isolated lab broker on port 1883. Its MQTT traffic is unencrypted. Use an isolated test network with unique demo credentials, and keep the broker off the public internet.

## 1. Contact switch

[ESPHome](https://esphome.io/components/binary_sensor/gpio/) reads an isolated, normally open dry contact on GPIO27 with an internal pull-up. Only use a dry contact to ground, separate from the charging circuit. Check the pin assignment for your board.

Place `secrets.yaml` next to [dock.yaml](../esphome/dock.yaml). Set `wifi_ssid`, `wifi_password`, `mqtt_host`, `mqtt_user` and `mqtt_password` locally. Run `esphome config esphome/dock.yaml` before provisioning a compatible ESP32. The node publishes `ON` or `OFF` on `docklab/contact` every 500 ms with retain disabled.

## 2. Robot observations

Use a sourced ROS 2 environment with `rclpy` and `sensor_msgs`. Install `paho-mqtt>=2,<3`, NumPy and OpenCV 4.8 or newer with the [ArUco module](https://docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html) into a compatible Python environment. Use one OpenCV distribution per environment.

Place a DICT_4X4_50 marker with ID 7 and a white margin on the dock. For a test print, run the following script in that environment.

```python
import cv2
import numpy as np

dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
marker = cv2.aruco.generateImageMarker(dictionary, 7, 600)
cv2.imwrite("dock-7.png", np.pad(marker, 100, constant_values=255))
```

The robot supplies two topics using a shared ROS clock.

| Topic | Message | Expected data |
| --- | --- | --- |
| `dock/range` | `sensor_msgs/msg/Range` | Finite variable-range measurements in metres within the reported limits |
| `dock/image` | `sensor_msgs/msg/Image` | Raw mono8, rgb8 or bgr8 frames, including padded rows |

Set `MQTT_HOST`, `MQTT_USER` and `MQTT_PASSWORD` in the bridge environment using local credentials. The bridge needs read access to `docklab/contact` and write access to `docklab/status`. Start the bridge at the repository root. Adjust remappings to your topics.

```sh
python3 -m docklab.bridge --ros-args -r dock/range:=/front/range -r dock/image:=/camera/image_raw
```

The bridge sends a non-retained status every 250 ms. Contact expires after 1.5 seconds of local monotonic time. ROS readings expire after 500 ms, and their stamps must agree within 150 ms. Future readings, malformed values and stale inputs yield `unknown`. Restart the bridge after rewinding a simulated ROS clock. Receipt time cannot detect time spent in transit.

## 3. Home Assistant

Configure the MQTT integration for the same broker. Add [the package](../home_assistant/dock.yaml) under your enabled Home Assistant packages directory, or merge its two sections with your existing configuration. Avoid duplicate top-level YAML keys. Copy the contents of [custom_sentences](../home_assistant/custom_sentences) into the matching language directories under your configuration's `custom_sentences` folder. Check the configuration and restart Home Assistant.

Confirm the entity ID is `sensor.robot_dock_status`. Adjust the three templates if Home Assistant assigned a different ID. Test an example question as text in Assist with the corresponding language. Use Arabic for Darija. A three-second pause in status messages makes the MQTT sensor unavailable, and each template has a fallback response.

## 4. Check failure cases

With the bridge stopped, publish a non-retained test value such as `conflict` to `docklab/status` through the MQTT integration. Ask immediately, then repeat after three seconds to check the unavailable response. On the live setup, cover the marker while contact is closed to check `conflict`, then disconnect the contact node and check `unknown`. These tests only exercise reporting.
