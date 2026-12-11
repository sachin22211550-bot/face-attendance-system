"""
Face detection, encoding and matching (OpenCV + face_recognition / dlib).

`face_recognition` is imported lazily so the rest of the site (login, reports,
management commands) still works if dlib is not installed yet; any face
feature then fails with a clear, actionable message.
"""
import base64
import threading
import time

import cv2
import numpy as np
from django.conf import settings

from .db import students


def _fr():
    try:
        import face_recognition
    except ImportError as exc:
        raise ImportError(
            "The 'face_recognition' library (dlib) is not installed. "
            "See README.md -> 'Windows dlib installation tips'."
        ) from exc
    return face_recognition


# --------------------------------------------------------------------------
# Image decoding helpers
# --------------------------------------------------------------------------
def decode_image_bytes(raw: bytes) -> np.ndarray:
    """Raw JPEG/PNG bytes -> OpenCV BGR image."""
    bgr = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Could not read the image. Please use a JPG or PNG photo.")
    return bgr


def decode_data_url(data_url: str) -> np.ndarray:
    """'data:image/jpeg;base64,....' (from canvas.toDataURL) -> OpenCV BGR image."""
    if not data_url:
        raise ValueError("No image received.")
    b64 = data_url.split(",", 1)[1] if data_url.startswith("data:") else data_url
    try:
        raw = base64.b64decode(b64)
    except Exception:
        raise ValueError("Invalid image data.")
    return decode_image_bytes(raw)


def shrink(bgr: np.ndarray, max_side: int = 800) -> np.ndarray:
    """Downscale big photos (phones take 12 MP images) so dlib stays fast."""
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest <= max_side:
        return bgr
    scale = max_side / longest
    return cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def _to_rgb(bgr: np.ndarray) -> np.ndarray:
    # OpenCV uses BGR, face_recognition expects RGB.
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


# --------------------------------------------------------------------------
# Registration: one face -> one 128-d encoding
# --------------------------------------------------------------------------
def encode_single_face(bgr: np.ndarray) -> list:
    """Return the 128-d encoding of the only face in the image, or raise ValueError."""
    fr = _fr()
    rgb = _to_rgb(bgr)
    locations = fr.face_locations(rgb, number_of_times_to_upsample=1,
                                  model=settings.FACE_DETECTION_MODEL)
    if not locations:
        raise ValueError("No face detected. Face the camera, make sure the room is well lit, and retry.")
    if len(locations) > 1:
        raise ValueError("More than one face detected. Only the student should be in the frame.")
    # num_jitters=2: re-sample the face twice for a more stable encoding (slower, but only done once).
    return fr.face_encodings(rgb, known_face_locations=locations, num_jitters=2)[0].tolist()


# --------------------------------------------------------------------------
# Known-face cache (avoids hitting MongoDB for every video frame)
# --------------------------------------------------------------------------
_cache = {"loaded_at": 0.0, "encodings": np.empty((0, 128)), "meta": []}
_cache_lock = threading.Lock()


def invalidate_cache():
    """Call after a student is added/removed so the next frame reloads from MongoDB."""
    with _cache_lock:
        _cache["loaded_at"] = 0.0


def get_known_faces(class_name: str = ""):
    """Return (encodings[N,128], meta[N]) optionally restricted to one class."""
    with _cache_lock:
        if time.time() - _cache["loaded_at"] > settings.FACE_CACHE_SECONDS:
            docs = list(students().find(
                {}, {"roll_no": 1, "name": 1, "class_name": 1, "face_encoding": 1}))
            _cache["meta"] = [
                {"roll_no": d["roll_no"], "name": d["name"], "class_name": d["class_name"]}
                for d in docs
            ]
            _cache["encodings"] = (np.array([d["face_encoding"] for d in docs], dtype=np.float64)
                                   if docs else np.empty((0, 128)))
            _cache["loaded_at"] = time.time()
        encodings, meta = _cache["encodings"], _cache["meta"]

    if class_name:
        idx = np.array([i for i, m in enumerate(meta) if m["class_name"] == class_name], dtype=int)
        return encodings[idx], [meta[i] for i in idx]
    return encodings, meta


def find_match(encoding, known_encodings, known_meta, tolerance=None):
    """
    Compare one face encoding with all known ones.
    Returns (student_meta | None, distance | None). Smaller distance = more similar.
    """
    if len(known_meta) == 0:
        return None, None
    tolerance = settings.FACE_TOLERANCE if tolerance is None else tolerance
    distances = _fr().face_distance(known_encodings, np.asarray(encoding))
    best = int(np.argmin(distances))
    if distances[best] <= tolerance:
        return known_meta[best], float(distances[best])
    return None, float(distances[best])


# --------------------------------------------------------------------------
# Live recognition: frame -> list of faces with boxes and identities
# --------------------------------------------------------------------------
def recognize_faces(bgr: np.ndarray, class_name: str = ""):
    """
    Detect every face in a frame and identify it.

    Returns a list of dicts:
        {"box": [top, right, bottom, left], "student": meta | None, "distance": float | None}
    Box coordinates are in the pixel space of the frame that was passed in.
    """
    fr = _fr()
    bgr = shrink(bgr, 640)
    rgb = _to_rgb(bgr)
    locations = fr.face_locations(rgb, model=settings.FACE_DETECTION_MODEL)
    if not locations:
        return [], bgr.shape[1], bgr.shape[0]
    encodings = fr.face_encodings(rgb, known_face_locations=locations)  # num_jitters=1 for speed
    known_enc, known_meta = get_known_faces(class_name)

    results = []
    for box, enc in zip(locations, encodings):
        student, distance = find_match(enc, known_enc, known_meta)
        results.append({"box": list(box), "student": student, "distance": distance})
    return results, bgr.shape[1], bgr.shape[0]
