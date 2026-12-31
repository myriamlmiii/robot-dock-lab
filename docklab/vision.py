"""Read ArUco ID 7 from a mono, BGR or RGB ROS image without keeping frames."""
from .core import Reading, stamp_ns

MARKER_ID = 7


class DockCamera:
    def __init__(self):
        import cv2
        self.cv = cv2
        self.dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        self.detector = cv2.aruco.ArucoDetector(self.dictionary)

    def read(self, image):
        import numpy as np
        stamp = stamp_ns(image)
        channels = {"mono8": 1, "rgb8": 3, "bgr8": 3}.get(image.encoding)
        width = image.width
        if (not channels or not width or not image.height or image.step < width * channels
                or len(image.data) != image.height * image.step):
            return Reading(stamp, None)
        rows = np.frombuffer(image.data, np.uint8).reshape(image.height, image.step)
        gray = rows[:, :width * channels]
        if channels == 3:
            code = self.cv.COLOR_BGR2GRAY if image.encoding == "bgr8" else self.cv.COLOR_RGB2GRAY
            gray = self.cv.cvtColor(gray.reshape(image.height, width, 3), code)
        try:
            _, ids, _ = self.detector.detectMarkers(gray)
        except self.cv.error:
            return Reading(stamp, None)
        return Reading(stamp, ids is not None and MARKER_ID in ids)
