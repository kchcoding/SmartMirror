/*
 * Smart Mirror - 아두이노 센서 노드
 *   DHT11(온습도) + PIR HC-SR501(사람 감지) + 수동 버저 + LED
 *
 * 시리얼(USB, 9600bps)로 JSON 한 줄씩 전송
 *   2초마다:  {"t":23.0,"h":45.0,"pir":1}   온도, 습도, 지난 2초 동안 PIR 움직임 여부
 * 수신 명령
 *   "ALERT\n"  우산 알림: 수동 버저 두 음 번갈아 + LED 깜빡임 (3초)
 *
 * 배선 (Uno 기준)
 *   DHT11    VCC->5V, GND->GND, DATA->D2   (3핀 모듈)
 *   PIR      VCC->5V, GND->GND, OUT->D3    (점퍼 H=반복 트리거, 지연 시간 가변저항은 최소 쪽으로)
 *   수동버저 (+)/S->D8, (-)->GND            (3핀 모듈이면 VCC->5V)
 *   LED      애노드(긴 다리)->220Ω->D9, 캐소드->GND
 *
 * 라이브러리: "DHT sensor library"(Adafruit), "Adafruit Unified Sensor"
 * 설계 포인트
 *   - delay() 없이 millis() 로 시간을 재는 논블로킹 구조 (센서 읽기와 알림이 서로를 막지 않음)
 *   - tone() 은 Timer2 를 쓰므로 D3, D11 의 PWM(analogWrite)은 사용하지 말 것
 */
#include <DHT.h>

#define DHT_PIN     2
#define DHT_TYPE    DHT11
#define PIR_PIN     3
#define BUZZER_PIN  8
#define LED_PIN     9

// ── 타이밍 설정 ──
const unsigned long SEND_INTERVAL_MS  = 2000;
const unsigned long PIR_WARMUP_MS     = 30000;  // HC-SR501 은 전원 후 30~60초 동안 오작동 → 그동안 무시
const unsigned long ALERT_DURATION_MS = 3000;
const unsigned long BLINK_PERIOD_MS   = 250;

DHT dht(DHT_PIN, DHT_TYPE);

unsigned long lastSend = 0;
unsigned long alertStart = 0;
bool alerting = false;
int alertNote = -1;          // 현재 울리는 음 (같은 음으로 tone() 을 매 루프 다시 부르지 않기 위해)
bool motionSeen = false;
String rx = "";

void setup() {
  Serial.begin(9600);
  pinMode(PIR_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  dht.begin();
}

void loop() {
  // PIR: 전송 주기 사이의 짧은 펄스도 놓치지 않도록 매 루프 확인
  if (millis() > PIR_WARMUP_MS && digitalRead(PIR_PIN) == HIGH) motionSeen = true;

  readCommands();
  updateAlert();

  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    sendSensors();
  }
}

// ── 센서 전송 ──
void sendSensors() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();

  Serial.print("{");
  if (!isnan(t)) { Serial.print("\"t\":"); Serial.print(t, 1); Serial.print(","); }
  if (!isnan(h)) { Serial.print("\"h\":"); Serial.print(h, 1); Serial.print(","); }
  Serial.print("\"pir\":");
  Serial.print(motionSeen ? 1 : 0);
  Serial.println("}");
  motionSeen = false;
}

// ── 시리얼 명령 수신 ──
void readCommands() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      rx.trim();
      if (rx == "ALERT") { alerting = true; alertStart = millis(); alertNote = -1; }
      rx = "";
    } else if (c != '\r' && rx.length() < 20) {
      rx += c;
    }
  }
}

// ── 우산 알림: 수동 버저 두 음 번갈아 + LED 깜빡임 ──
void updateAlert() {
  if (!alerting) return;
  unsigned long elapsed = millis() - alertStart;
  if (elapsed >= ALERT_DURATION_MS) {
    alerting = false;
    digitalWrite(LED_PIN, LOW);
    noTone(BUZZER_PIN);
    return;
  }
  bool high = (elapsed / BLINK_PERIOD_MS) % 2 == 0;
  digitalWrite(LED_PIN, high);
  int note = high ? 1175 : 880;              // 수동 버저는 주파수를 줘야 소리가 남
  if (note != alertNote) { alertNote = note; tone(BUZZER_PIN, note); }
}
