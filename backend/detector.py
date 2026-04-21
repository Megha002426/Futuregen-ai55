import cv2
import numpy as np
import base64
import os
import time
from PIL import Image
import io

KNOWN_FACES_DIR = os.path.join(os.path.dirname(__file__), "known_faces")

# Haar cascade for face detection (built into OpenCV)
CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"


class SecurityDetector:
    def __init__(self):
        self.face_cascade = cv2.CascadeClassifier(CASCADE_PATH)
        self.recognizer   = cv2.face.LBPHFaceRecognizer_create()
        self.known_names  = []          # index → name
        self.trained      = False
        self.cap          = None
        self.prev_frame   = None
        self.face_timers  = {}          # face_id → first_seen time
        self.frame_count  = 0
        os.makedirs(KNOWN_FACES_DIR, exist_ok=True)
        self._train()

    # ── Training ──────────────────────────────────────────────
    def _train(self):
        """(Re)train LBPH recognizer from known_faces/ images."""
        faces, labels = [], []
        self.known_names = []

        for fname in sorted(os.listdir(KNOWN_FACES_DIR)):
            if not fname.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            path = os.path.join(KNOWN_FACES_DIR, fname)
            img  = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            detected = self.face_cascade.detectMultiScale(img, 1.1, 5, minSize=(60, 60))
            if len(detected) == 0:
                # Use whole image if no face found (user may have cropped)
                face_img = cv2.resize(img, (100, 100))
            else:
                x, y, w, h = detected[0]
                face_img = cv2.resize(img[y:y+h, x:x+w], (100, 100))

            label = len(self.known_names)
            name  = os.path.splitext(fname)[0].replace("_", " ").title()
            self.known_names.append(name)
            faces.append(face_img)
            labels.append(label)

        if faces:
            self.recognizer.train(faces, np.array(labels))
            self.trained = True
            print(f"[INFO] Trained on {len(faces)} face(s): {self.known_names}")
        else:
            self.trained = False
            print("[INFO] No known faces — running in intruder-detection-only mode")

    # ── Camera ────────────────────────────────────────────────
    def start_camera(self, source=0):
        if self.cap is None or not self.cap.isOpened():
            self.cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.cap.set(cv2.CAP_PROP_FPS, 30)

    def stop_camera(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()
            self.cap = None

    # ── Motion detection ──────────────────────────────────────
    def _detect_motion(self, gray):
        if self.prev_frame is None:
            self.prev_frame = gray
            return 0
        diff  = cv2.absdiff(self.prev_frame, gray)
        self.prev_frame = gray
        _, th = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
        score = int((np.sum(th) / th.size) * 100 * 10)   # scale up
        return min(score, 100)

    # ── Main process frame ────────────────────────────────────
    def process_frame(self):
        if self.cap is None or not self.cap.isOpened():
            return None

        ret, frame = self.cap.read()
        if not ret:
            return None

        self.frame_count += 1
        events = []

        # Motion
        gray_blur = cv2.GaussianBlur(
            cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (21, 21), 0)
        motion_score = self._detect_motion(gray_blur)

        if motion_score > 15:
            events.append({
                "type":     "MOTION_DETECTED",
                "severity": "LOW" if motion_score < 40 else "MEDIUM",
                "message":  f"Motion detected (intensity {motion_score}%)",
                "score":    motion_score,
            })

        # Face detection every 3rd frame
        face_data = []
        if self.frame_count % 3 == 0:
            gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5,
                minSize=(80, 80), flags=cv2.CASCADE_SCALE_IMAGE)

            now      = time.time()
            seen_ids = set()

            for (x, y, w, h) in faces:
                face_id      = f"{x//40}_{y//40}"   # coarse grid ID
                face_roi     = cv2.resize(gray[y:y+h, x:x+w], (100, 100))
                seen_ids.add(face_id)

                name          = "Unknown"
                is_authorized = False
                confidence    = 999

                if self.trained:
                    label, confidence = self.recognizer.predict(face_roi)
                    # Lower confidence = better match; <70 = recognized
                    if confidence < 70 and label < len(self.known_names):
                        name          = self.known_names[label]
                        is_authorized = True

                if not is_authorized:
                    if face_id not in self.face_timers:
                        self.face_timers[face_id] = now
                    duration = now - self.face_timers[face_id]

                    if duration > 10:
                        events.append({
                            "type":     "LOITERING",
                            "severity": "HIGH",
                            "message":  f"Unknown person loitering for {int(duration)}s",
                            "duration": int(duration),
                        })
                    else:
                        events.append({
                            "type":     "INTRUDER_DETECTED",
                            "severity": "CRITICAL",
                            "message":  "Unauthorized person detected!",
                            "duration": int(duration),
                        })

                    color = (0, 0, 255)
                    label_text = f"UNKNOWN ({int(duration)}s)"
                else:
                    if face_id in self.face_timers:
                        del self.face_timers[face_id]
                    color      = (0, 220, 100)
                    label_text = f"AUTH: {name} ({int(confidence)})"

                # Draw bounding box
                cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
                cv2.rectangle(frame, (x, y+h-28), (x+w, y+h), color, cv2.FILLED)
                cv2.putText(frame, label_text, (x+4, y+h-8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1)

                face_data.append({
                    "name":       name,
                    "authorized": is_authorized,
                    "bbox":       [x, y, w, h],
                })

            # Prune timers for gone faces
            for fid in list(self.face_timers):
                if fid not in seen_ids:
                    del self.face_timers[fid]

        # Draw HUD
        ts = time.strftime("%Y-%m-%d  %H:%M:%S")
        cv2.putText(frame, f"GuardianAI | {ts}", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 212, 255), 1)
        cv2.putText(frame, f"Motion: {motion_score}%", (8, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 180), 1)

        # Encode frame → base64
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 78])
        frame_b64 = base64.b64encode(buf).decode("utf-8")

        return {
            "frame_b64":    frame_b64,
            "faces":        face_data,
            "motion_score": motion_score,
            "events":       events,
        }

    # ── Register new face ──────────────────────────────────────
    def add_known_face(self, name: str, image_bytes: bytes) -> bool:
        try:
            img   = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            arr   = np.array(img)
            gray  = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            faces = self.face_cascade.detectMultiScale(
                gray, 1.1, 5, minSize=(60, 60))

            if len(faces) == 0:
                # Accept whole image if no face detected (selfie close-up)
                face_img = cv2.resize(gray, (100, 100))
            else:
                x, y, w, h = faces[0]
                face_img   = cv2.resize(gray[y:y+h, x:x+w], (100, 100))

            # Save
            safe = name.strip().replace(" ", "_").lower()
            cv2.imwrite(os.path.join(KNOWN_FACES_DIR, f"{safe}.jpg"), face_img)

            # Re-train
            self._train()
            return True
        except Exception as e:
            print(f"[ERROR] add_known_face: {e}")
            return False
