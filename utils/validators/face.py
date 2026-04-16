from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np


class FaceValidationError(Exception):
    pass


def validate_face(image_bytes: bytes) -> Tuple[bool, str | None]:
    if not image_bytes:
        return False, "Пустое изображение"

    np_img = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(np_img, cv2.IMREAD_COLOR)
    if img is None:
        return False, "Некорректное изображение"

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Используем встроенный Haar-cascade, требуется наличие файла в cv2.data.haarcascades
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))

    if len(faces) == 0:
        return False, "Лицо не обнаружено"
    if len(faces) > 1:
        return False, "Обнаружено несколько лиц"

    return True, None
