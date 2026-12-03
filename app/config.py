"""환경설정. .env 파일(또는 환경변수)에서 값을 읽어옵니다.

값을 바꾸고 싶으면 코드를 고치지 말고 .env 만 수정하세요.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    # 위치 (기본값: 동아대 승학캠퍼스 부근)
    latitude: float = 35.1153
    longitude: float = 128.9681
    city_name: str = "사하구"
    timezone: str = "Asia/Seoul"

    # 우산 알림
    rain_prob_threshold: int = 50      # 강수확률 이 값(%) 이상이면 알림
    rain_lookahead_hours: int = 12     # 앞으로 몇 시간까지 볼지

    # 센서 (아두이노)
    sensor_mode: str = "mock"          # mock | serial
    serial_port: str = "/dev/ttyACM0"
    serial_baud: int = 9600
    presence_timeout_sec: int = 120    # PIR 감지가 이 시간 동안 없으면 '자리 비움' (화면 꺼짐)

    # 버스 (부산 BIMS, 공공데이터포털 인증키 'Decoding' 키 사용)
    data_go_kr_key: str = ""
    bus_stop_name: str = "동아대입구"
    bus_stop_arsno: str = ""           # 방면이 정해진 정류소 번호(5자리). 비우면 이름으로 검색
    bus_direction_label: str = "하단역 방면"
    bus_route_filter: str = ""         # 보고 싶은 노선만 (예: "58,1001"). 비우면 전체

    # 캘린더
    ics_url: str = ""

    # LLM: OpenAI 호환 API 면 무엇이든 가능 (기본값: Google Gemini)
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-3.8-flash"
    llm_reasoning_effort: str = "low"  # Gemini 3 는 추론을 끌 수 없어서 low 로 짧게. 에러 나면 비워두기

    # 시착
    tryon_enabled: bool = False
    camera_index: int = 0

    # 데이터 저장 위치 (옷 사진, DB)
    data_dir: Path = BASE_DIR / "data"


settings = Settings()
