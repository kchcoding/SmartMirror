"""가상 시착 (카메라 + MediaPipe Pose + 옷 PNG 합성).

원리:
  1) 카메라 프레임을 좌우 반전(거울처럼)
  2) MediaPipe Pose 로 어깨/골반/발목 좌표를 찾는다
  3) 그 좌표에 맞춰 옷 누끼 PNG 를 크기 조절해서 알파 블렌딩
  4) JPEG 로 인코딩해서 MJPEG 스트림(/api/tryon/stream)으로 송출

한계: 옷을 '늘려 붙이는' 2D 합성이라 팔 움직임/주름/
입체감은 표현하지 못한다. 진짜 가상 피팅(diffusion 기반)은 라즈베리파이에서 불가능.
"""
import sys
import threading
import time

from ..config import settings
from ..database import WARDROBE_DIR, get_clothing
from ..utils import log

# MediaPipe Pose 랜드마크 번호
L_SHOULDER, R_SHOULDER = 11, 12
L_HIP, R_HIP = 23, 24
L_ANKLE, R_ANKLE = 27, 28


class TryOnEngine:
    def __init__(self) -> None:
        self.available = False
        self.error: str | None = None
        self.selection: dict[str, int] = {}
        self._jpeg: bytes | None = None
        self._frame_no = 0          # 새 프레임이 만들어질 때마다 1씩 증가
        self._last_request = 0.0
        self._garments: dict[tuple, object] = {}   # (종류, 옷 id) → 누끼 이미지

    # ── 외부 인터페이스 ──
    def start(self) -> None:
        if not settings.tryon_enabled:
            self.error = "시착 기능이 꺼져 있어요 (.env 의 TRYON_ENABLED=true)"
            return
        threading.Thread(target=self._loop, daemon=True, name="tryon").start()

    def set_selection(self, selection: dict) -> None:
        self.selection = {k: v for k, v in selection.items() if v}

    def status(self) -> dict:
        return {"enabled": settings.tryon_enabled, "available": self.available,
                "error": self.error, "selection": self.selection}

    def mjpeg(self):
        """브라우저 <img> 태그가 읽을 수 있는 multipart 스트림 생성기."""
        sent = -1
        while True:
            self._last_request = time.time()  # '누가 보고 있다' 표시 → 아무도 안 보면 처리 중단
            if self._jpeg and self._frame_no != sent:   # 같은 프레임을 또 보내 대역폭을 낭비하지 않는다
                sent = self._frame_no
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + self._jpeg + b"\r\n"
            time.sleep(0.04)

    # ── 내부 루프 ──
    def _open_camera(self, cv2):
        """카메라를 연다. 리눅스(라즈베리파이)에서는 V4L2 를 명시하고, 실패하면 기본 백엔드로 한 번 더."""
        backends = [cv2.CAP_V4L2, cv2.CAP_ANY] if sys.platform.startswith("linux") else [cv2.CAP_ANY]
        for backend in backends:
            cap = cv2.VideoCapture(settings.camera_index, backend)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # USB 웹캠은 MJPG 가 더 빠르고 안정적
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)   # 라즈베리파이 성능을 위해 640x480
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                return cap
            cap.release()
        return None

    def _loop(self) -> None:
        try:
            import cv2
            import mediapipe as mp

            pose = mp.solutions.pose.Pose(model_complexity=0, min_detection_confidence=0.5, min_tracking_confidence=0.5)
        except Exception as e:  # noqa: BLE001  (미설치뿐 아니라 mediapipe 버전 불일치 등 어떤 에러든 화면에 보이게)
            hint = ("mediapipe 버전이 맞지 않아요. Python 3.11 가상환경에서 pip install mediapipe==0.10.14"
                    if isinstance(e, AttributeError) else "pip install -r requirements-vision.txt")
            self.error = f"비전 라이브러리 오류 → {hint} ({type(e).__name__}: {e})"
            log.exception(self.error)
            return

        while True:                       # 카메라가 빠졌다 꽂혀도 서버 재시작 없이 복구되도록 계속 재시도
            cap = self._open_camera(cv2)
            if cap is None:
                self.available = False
                self.error = (f"카메라를 열 수 없어요 (CAMERA_INDEX={settings.camera_index}). "
                              "라즈베리파이 카메라 모듈(CSI)은 지원하지 않고 USB 웹캠만 됩니다. "
                              "python scripts/check_camera.py 로 확인하세요")
                log.warning(self.error)
                time.sleep(5)
                continue
            self.available, self.error = True, None
            log.info("시착 엔진 준비 완료 (카메라 %s)", settings.camera_index)
            self._run_frames(cv2, cap, pose)
            cap.release()

    def _run_frames(self, cv2, cap, pose) -> None:
        failures = 0
        while True:
            if time.time() - self._last_request > 5:  # 보는 사람이 없으면 쉰다 (CPU 절약)
                time.sleep(0.2)
                continue
            ok, frame = cap.read()
            if not ok:
                failures += 1
                if failures > 30:         # 연속 실패 → 카메라가 끊긴 것으로 보고 다시 열기
                    self.available, self.error = False, "카메라 프레임을 읽지 못해 다시 연결 중이에요"
                    log.warning(self.error)
                    return
                time.sleep(0.1)
                continue
            failures = 0
            frame = cv2.flip(frame, 1)
            result = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if result.pose_landmarks:
                self._draw_outfit(frame, result.pose_landmarks.landmark)
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                self._jpeg = buf.tobytes()
                self._frame_no += 1

    # ── 합성 ──
    def _garment(self, category: str):
        import cv2

        clothing_id = self.selection.get(category)
        if not clothing_id:
            return None
        key = (category, clothing_id)
        if key not in self._garments:     # 프레임마다 DB/디스크를 읽지 않도록 옷당 한 번만 불러온다
            item = get_clothing(clothing_id)
            img = None
            if item and item["cutout"]:
                img = cv2.imread(str(WARDROBE_DIR / item["cutout"]), cv2.IMREAD_UNCHANGED)
                if img is not None and img.ndim == 3 and img.shape[2] == 3:
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
            self._garments[key] = img
        return self._garments[key]

    def _draw_outfit(self, frame, lm) -> None:
        h, w = frame.shape[:2]

        def pt(i):
            p = lm[i]
            return p.x * w, p.y * h, p.visibility

        ls, rs, lh, rh = pt(L_SHOULDER), pt(R_SHOULDER), pt(L_HIP), pt(R_HIP)
        if min(ls[2], rs[2], lh[2], rh[2]) < 0.5:
            return  # 몸통이 잘 안 보이면 합성하지 않음

        sx, sy = (ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2   # 어깨 중앙
        hx, hy = (lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2   # 골반 중앙
        shoulder_w, hip_w, torso = abs(ls[0] - rs[0]), abs(lh[0] - rh[0]), hy - sy
        if torso <= 0 or shoulder_w <= 0:
            return

        # 그리는 순서: 하의 → 상의 → 아우터 (위에 덮이도록)
        bottom = self._garment("bottom")
        if bottom is not None:
            la, ra = pt(L_ANKLE), pt(R_ANKLE)
            ankle_y = max(la[1], ra[1]) if min(la[2], ra[2]) > 0.3 else min(h, hy + torso * 1.9)
            bw = max(hip_w * 1.8, shoulder_w * 1.2)
            y0 = hy - torso * 0.05
            _overlay(frame, bottom, hx - bw / 2, y0, bw, ankle_y - y0)

        top = self._garment("top")
        if top is not None:
            tw = shoulder_w * 1.9                      # 소매 폭까지 고려해서 어깨보다 넓게
            y0 = sy - torso * 0.15
            _overlay(frame, top, sx - tw / 2, y0, tw, (hy + torso * 0.12) - y0)

        outer = self._garment("outer")
        if outer is not None:
            ow = shoulder_w * 2.15
            y0 = sy - torso * 0.18
            _overlay(frame, outer, sx - ow / 2, y0, ow, (hy + torso * 0.35) - y0)


def _overlay(frame, garment, x, y, w, h) -> None:
    """frame 위에 투명 PNG(garment)를 (x, y, w, h) 영역으로 알파 블렌딩."""
    import cv2
    import numpy as np

    x, y, w, h = int(x), int(y), int(w), int(h)
    if w < 10 or h < 10:
        return
    g = cv2.resize(garment, (w, h), interpolation=cv2.INTER_AREA)

    # 화면 밖으로 나간 부분 잘라내기
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, frame.shape[1]), min(y + h, frame.shape[0])
    if x0 >= x1 or y0 >= y1:
        return
    g = g[y0 - y: y1 - y, x0 - x: x1 - x]

    alpha = g[:, :, 3:4].astype(np.float32) / 255.0
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (alpha * g[:, :, :3] + (1 - alpha) * roi).astype(np.uint8)


tryon_engine = TryOnEngine()
