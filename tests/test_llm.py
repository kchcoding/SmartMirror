from app.services import llm as llm_module
from app.services.llm import LLMService, rule_based_briefing

VIEW = {
    "weather": {"summary": "맑음", "temp_min": 8, "temp_max": 15},
    "recommended_outfits": [{"top": "회색 맨투맨", "bottom": "청바지", "outer": None}],
    "events": [], "alerts": ["우산 챙기세요"],
}


def _service(monkeypatch, key="test-key", call=None):
    monkeypatch.setattr(llm_module.settings, "llm_api_key", key)
    svc = LLMService()
    if call:
        svc._call = call
    return svc


def test_rule_based_briefing_mentions_outfit_and_alert():
    text = rule_based_briefing(VIEW)
    assert "회색 맨투맨" in text and "우산" in text


def test_no_key_falls_back_to_rule(monkeypatch):
    res = _service(monkeypatch, key="").briefing(VIEW)
    assert res["source"] == "rule"


def test_llm_success_is_cached(monkeypatch):
    calls = []
    svc = _service(monkeypatch, call=lambda *a, **k: calls.append(1) or "안녕하세요")
    assert svc.briefing(VIEW) == {"text": "안녕하세요", "source": "llm"}
    svc.briefing(VIEW)
    assert len(calls) == 1                      # 두 번째는 캐시


def test_llm_error_falls_back_and_retries_soon(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("빈 응답")

    svc = _service(monkeypatch, call=boom)
    assert svc.briefing(VIEW)["source"] == "rule"
    assert svc._cache["ttl"] == llm_module.BRIEFING_FAIL_TTL     # 실패는 짧게만 캐시


def test_view_is_built_lazily(monkeypatch):
    built = []
    svc = _service(monkeypatch, call=lambda *a, **k: "ok")

    def make_view():
        built.append(1)
        return VIEW

    svc.briefing(make_view); svc.briefing(make_view)
    assert len(built) == 1                       # 캐시가 살아 있으면 뷰를 다시 만들지 않는다


def test_chat_without_key_explains_how(monkeypatch):
    assert "LLM_API_KEY" in _service(monkeypatch, key="").chat("hi", [], VIEW)
