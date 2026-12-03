# 🪞 Smart Mirror — 임베디드 시스템 프로젝트

아침에 거울 앞에 서면 **날씨 · 일정 · 코디 추천 · 우산 알림 · 버스 도착 정보**를 한 화면에서 보여주는 스마트미러.
Raspberry Pi(메인 서버/화면) + Arduino(센서 노드) 구조입니다.

## 기능

| 기능                                                          | 구현 위치                                          |
| ------------------------------------------------------------- | -------------------------------------------------- |
| 외부 날씨(Open-Meteo) + 실내 온습도(DHT11) 기반 **코디 추천** | `services/weather.py`, `services/outfit.py`        |
| 카메라 **가상 시착** (MediaPipe + OpenCV)                     | `services/tryon.py`, `services/wardrobe.py`        |
| 캘린더(.ics) + 할 일                                          | `services/calendar_service.py`, `routers/todos.py` |
| **우산 알림** (화면 배너 + 수동 버저/LED)                     | `services/alerts.py`, `.ino`                       |
| **버스 도착 정보** (부산 BIMS)                                | `services/transit.py`                              |
| 대기질 (Open-Meteo)                                           | `services/weather.py`                              |
| LLM 비서 (Gemini API: 아침 브리핑 + 폰에서 대화)              | `services/llm.py`                                  |
| PIR 사람 감지 → 없으면 화면 꺼짐(거울 모드)                   | `services/sensors.py`, `mirror.js`                 |

## 구조

```
smart-mirror/
├── app/                      # 백엔드 (FastAPI)
│   ├── main.py  config.py  database.py  utils.py
│   ├── routers/              #   URL 정의 (얇게 유지)
│   └── services/             #   실제 로직 (기능별 1파일)
├── frontend/                 # 미러 화면(index.html) + 폰 관리 페이지(admin.html)
├── arduino/                  # 센서 스케치
├── tests/                    # pytest (코디/알림/센서/버스/LLM)
├── scripts/  deploy/         # 실행/키오스크/systemd
└── data/                     # 옷 사진, DB (git 제외)
```

```
 DHT11 ───┐                         ┌─ Open-Meteo (날씨·대기질)
 PIR ─────┼─ Arduino ══USB══ Raspberry Pi ─┼─ 부산 BIMS (버스)
 버저/LED ┘  (JSON 한 줄)    FastAPI ─┼─ 구글 캘린더(.ics) / Gemini API
                              │       └─ 카메라 → MediaPipe → 옷 합성
                     Chromium 전체화면(미러) / 폰 브라우저(관리)
```

## 하드웨어 배선

부품: Arduino Uno, DHT11, PIR(HC-SR501), **수동 버저**, LED + 220Ω, 브레드보드

| 부품         | 부품 핀           | Arduino        | 비고                                                                     |
| ------------ | ----------------- | -------------- | ------------------------------------------------------------------------ |
| DHT11        | VCC / GND         | 5V / GND       |                                                                          |
|              | DATA              | D2             | 3핀 모듈은 내장                                                          |
| PIR HC-SR501 | VCC / GND         | 5V / GND       |                                                                          |
|              | OUT               | D3             | 점퍼 **H(반복 트리거)**, 지연 가변저항은 최소 쪽. 전원 후 30~60초 워밍업 |
| 수동 버저    | (+)/S · (−)       | D8 · GND       | 3핀 모듈이면 VCC→5V. `tone()` 사용 (D3, D11 의 PWM 사용 금지)            |
| LED          | 애노드(긴 다리)   | D9 (220Ω 직렬) |                                                                          |
|              | 캐소드(짧은 다리) | GND            |                                                                          |

## 시작하기

### A. 노트북에서 (센서/카메라 없이)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
./scripts/run_dev.sh
```

- 미러 화면: http://localhost:8000/ · 관리(옷 등록, 할 일, AI 대화): http://localhost:8000/admin.html
- API 문서(여기서 바로 호출해볼 수 있음): http://localhost:8000/docs

### B. 공공데이터포털 키 설정 (버스)

1. [data.go.kr](https://www.data.go.kr) 가입 → `부산광역시_부산버스정보시스템` **활용신청** (자동승인)
2. 마이페이지에서 **일반 인증키(Decoding)** 를 `.env` 의 `DATA_GO_KR_KEY` 에 입력 (활용신청 직후엔 반영에 시간이 걸릴 수 있음)
3. **버스 정류소**: 서버 실행 후 `http://localhost:8000/api/transit/stops` 열기 → `동아대입구`가 방향별로 여러 개 나오면, 좌표/정류장 표지판의 ARS 번호로 **하단역 방면** 것을 골라 `.env` 의 `BUS_STOP_ARSNO` 에 입력
4. 값이 이상하면 `http://localhost:8000/api/transit/raw` 로 API 원본 응답을 확인

### C. 옷 누끼 / 가상 시착

```bash
pip install -r requirements-vision.txt
# .env → TRYON_ENABLED=true  (카메라 필요)
```

### D. 라즈베리파이 + 아두이노

1. `arduino/smart_mirror_sensor/smart_mirror_sensor.ino` 업로드 (라이브러리: _DHT sensor library_, _Adafruit Unified Sensor_)
2. 시리얼 모니터(9600)에서 `{"t":..,"h":..,"pir":..}` 가 2초마다 찍히는지, PIR 앞에서 움직이면 `pir` 이 1이 되는지 확인 (전원 후 30초는 워밍업)
3. 아두이노를 파이에 USB로 연결 → `ls /dev/ttyACM*` → `.env` 의 `SENSOR_MODE=serial`, `SERIAL_PORT=...`
4. `sudo usermod -aG dialout $USER` 후 재로그인 / 한글 폰트 `sudo apt install fonts-noto-cjk`
5. 자동 실행: `deploy/smart-mirror.service` 설치 + `scripts/start_kiosk.sh` 를 자동시작에 등록

### E. LLM 연결 (Google Gemini)

1. [aistudio.google.com/apikey](https://aistudio.google.com/apikey) 에서 구글 계정으로 API 키 생성 (카드 등록 불필요)
2. `.env` 에 `LLM_API_KEY=발급받은키` 입력
3. 서버 재시작 → 미러 하단 브리핑이 LLM 문구로 바뀌고, 관리 페이지 'AI 비서'에서 대화 가능. 키가 없거나 호출이 실패하면 규칙 기반 문구로 자동 대체
4. 다른 서비스(OpenAI, Groq 등)로 바꾸려면 `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` 만 교체

### 구글 캘린더 연결

캘린더 설정 → **비공개 주소(iCal 형식)** 복사 → `.env` 의 `ICS_URL`. (비밀번호와 같으니 절대 커밋 금지)

## 테스트

```bash
pytest
```

## 한계

- **시착은 2D 합성**: 몸 좌표에 옷 이미지를 늘려 붙이는 방식. 주름/팔 동작은 표현 못 함.
- **대기질은 Open-Meteo 모델 추정값**이라 실제 측정소 값과 차이가 있을 수 있음.
- **버스 도착 시간은 예측값**이라 오차가 있음. `정보 없음/운행 대기`는 0분으로 표시하지 않음.
- **코디 후보는 20초마다 자동으로 넘어감** (확정/기록 기능 없음).
- 관리 페이지에는 로그인이 없음. **같은 와이파이 안에서만** 사용할 것.

## 팀 협업 규칙

- `main` 직접 push 금지. `feature/<작업>` 브랜치 → PR → 팀장 확인 후 merge
- 커밋 메시지: `feat:`, `fix:`, `docs:`, `test:`
- `.env`, `data/` 는 절대 커밋하지 않기 (`.gitignore` 에 이미 포함)
