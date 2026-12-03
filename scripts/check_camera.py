"""시착 카메라 진단: python scripts/check_camera.py   (프로젝트 루트에서 실행)

어디서 막혔는지 순서대로 알려준다: 설정 → 라이브러리 → 카메라 장치 → 프레임 읽기 → 자세 인식
"""
import glob
import sys

sys.path.insert(0, ".")
from app.config import settings  # noqa: E402

print(f"1) TRYON_ENABLED = {settings.tryon_enabled}  (false 면 .env 를 확인. 프로젝트 루트의 .env 만 읽음)")
print(f"   CAMERA_INDEX  = {settings.camera_index}")

try:
    import cv2
    import mediapipe as mp
    print(f"2) 라이브러리 OK  (opencv {cv2.__version__}, mediapipe {mp.__version__})")
except ImportError as e:
    sys.exit(f"2) 라이브러리 실패: {e}\n   → pip install -r requirements-vision.txt  (파이 OS 64비트 + Python 3.11 권장)")

devs = sorted(glob.glob("/dev/video*"))
print(f"3) 카메라 장치: {devs or '없음'}")
if not devs and sys.platform.startswith("linux"):
    print("   → USB 웹캠이면 다시 꽂아보기. 파이 카메라 모듈(CSI)은 /dev/video0 이 생겨도 이 방식으로는 안 열릴 수 있음")

found = None
for idx in range(4):
    cap = cv2.VideoCapture(idx, cv2.CAP_V4L2 if sys.platform.startswith("linux") else cv2.CAP_ANY)
    ok, frame = cap.read() if cap.isOpened() else (False, None)
    cap.release()
    print(f"   index {idx}: {'프레임 읽기 성공 ' + str(frame.shape) if ok else '실패'}")
    if ok and found is None:
        found = idx
if found is None:
    sys.exit("4) 읽을 수 있는 카메라가 없어요. 권한이면 `sudo usermod -aG video $USER` 후 재로그인")
print(f"4) 사용 가능한 CAMERA_INDEX = {found}" + ("" if found == settings.camera_index else "  ← .env 의 CAMERA_INDEX 를 이 값으로!"))

pose = mp.solutions.pose.Pose(model_complexity=0)
cap = cv2.VideoCapture(found)
ok, frame = cap.read()
cap.release()
res = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)) if ok else None
print("5) 자세 인식:", "사람 인식됨" if res and res.pose_landmarks else "프레임엔 문제없음 (카메라 앞에 상반신 전체가 나오게 서보세요)")
