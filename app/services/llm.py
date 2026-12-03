"""LLM 연동 (Google Gemini).

- briefing(): 미러 하단에 뜨는 '오늘의 브리핑' (30분 캐시)
- chat():     폰 관리 페이지에서 하는 대화 (코디/일정 상담)
API 키가 없거나 호출이 실패하면 규칙 기반 문구로 대체 → 미러가 멈추지 않는다.

OpenAI/Groq/OpenRouter 등으로 바꾸려면 .env 의 LLM_BASE_URL, LLM_MODEL, LLM_API_KEY 만 바꾸면 된다.
"""
import json
import threading
import time
from typing import Callable

from ..config import settings
from ..utils import log

SYSTEM_PROMPT = """너는 '스마트미러'에 탑재된 한국어 개인 비서야.
- 사용자의 날씨, 실내 환경, 일정, 할 일, 옷장, 추천 코디 정보를 JSON으로 받는다.
- 미러 화면에 표시되므로 짧고 친근하게 말해. (브리핑은 3~4문장, 이모지는 최대 2개)
- JSON에 없는 정보는 지어내지 말고, 모르면 모른다고 말해.
- 코디를 말할 땐 반드시 옷장(wardrobe)에 있는 옷 이름만 언급해."""

BRIEFING_PROMPT = "지금 상황을 바탕으로 오늘 아침 브리핑을 해줘. 날씨 → 추천 코디 → 오늘 일정/할 일 → 챙길 것 순서로."

BRIEFING_TTL = 30 * 60        # LLM 브리핑 성공 시 30분 캐시
BRIEFING_FAIL_TTL = 2 * 60    # 실패(키 없음/네트워크 오류)한 규칙 기반 결과는 2분만 캐시 → 금방 다시 시도


class LLMService:
    def __init__(self) -> None:
        self._client = None
        self._lock = threading.Lock()          # 브리핑을 동시에 여러 번 만들지 않게
        self._cache = {"ts": 0.0, "ttl": 0, "value": None}

    @property
    def available(self) -> bool:
        return bool(settings.llm_api_key)

    def _call(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        """LLM 호출 한 번 (OpenAI 호환 Chat Completions). 이 함수만 바꾸면 다른 LLM 으로 교체할 수 있다."""
        if self._client is None:
            from openai import OpenAI  # 키가 없을 때도 서버가 뜨도록 지연 import

            self._client = OpenAI(
                api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=20, max_retries=1
            )
        kwargs = {}
        if settings.llm_reasoning_effort:      # 추론(생각) 토큰도 max_tokens 에 포함되므로 낮게
            kwargs["reasoning_effort"] = settings.llm_reasoning_effort
        resp = self._client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "system", "content": system}, *messages],
            max_tokens=max_tokens,
            **kwargs,
        )
        text = ((resp.choices[0].message.content if resp.choices else "") or "").strip()
        if not text:  # 추론에 토큰을 다 써서 답이 비는 경우가 있다 → 규칙 기반 문구로 대체되게 에러 처리
            raise RuntimeError("LLM 이 빈 응답을 돌려줬어요 (max_tokens 부족 가능)")
        return text

    # ── 아침 브리핑 ──
    def briefing(self, view: dict | Callable[[], dict], force: bool = False) -> dict:
        """view 는 dict 이거나, dict 를 만들어주는 함수. 함수면 캐시가 만료됐을 때만 호출한다."""
        with self._lock:
            c = self._cache
            if not force and c["value"] and time.time() - c["ts"] < c["ttl"]:
                return c["value"]

            view = view() if callable(view) else view
            result, ttl = {"text": rule_based_briefing(view), "source": "rule"}, BRIEFING_FAIL_TTL
            if self.available:
                try:
                    text = self._call(_system_with(view), [{"role": "user", "content": BRIEFING_PROMPT}], 1500)
                    result, ttl = {"text": text, "source": "llm"}, BRIEFING_TTL
                except Exception as e:  # noqa: BLE001
                    log.warning("LLM 브리핑 실패, 규칙 기반 사용: %s", e)
            self._cache.update(ts=time.time(), ttl=ttl, value=result)
            return result

    # ── 대화 ──
    def chat(self, message: str, history: list[dict], view: dict) -> str:
        if not self.available:
            return "LLM API 키가 설정되지 않았어요. .env 의 LLM_API_KEY 를 채워주세요."
        msgs = [
            {"role": m["role"], "content": m["content"]}
            for m in history[-10:]
            if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
        ]
        msgs.append({"role": "user", "content": message})
        try:
            return self._call(_system_with(view), msgs, 2000)
        except Exception as e:  # noqa: BLE001
            log.warning("LLM 대화 실패: %s", e)
            return "지금은 AI 응답을 가져오지 못했어요. 잠시 후 다시 시도해 주세요."


def _system_with(view: dict) -> str:
    return SYSTEM_PROMPT + "\n\n[현재 상황 JSON]\n" + json.dumps(view, ensure_ascii=False)


def rule_based_briefing(view: dict) -> str:
    """LLM 없이 만드는 기본 브리핑."""
    parts = []
    w = view.get("weather")
    if w:
        parts.append(f"오늘은 {w['summary']}, 최저 {w['temp_min']:.0f}° / 최고 {w['temp_max']:.0f}°예요.")
    outfits = view.get("recommended_outfits") or []
    if outfits:
        best = outfits[0]
        names = ", ".join(v for v in (best["top"], best["bottom"], best["outer"]) if v)
        parts.append(f"추천 코디는 {names}.")
    events = view.get("events") or []
    if events:
        parts.append(f"첫 일정은 {events[0]['start']} {events[0]['title']}.")
    parts.extend(view.get("alerts") or [])
    return " ".join(parts) or "좋은 하루 보내세요!"


llm_service = LLMService()
