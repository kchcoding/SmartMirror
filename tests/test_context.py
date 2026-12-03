from app.services import context


def _patch(monkeypatch, weather=None, bus=None):
    def boom(msg):
        def f():
            raise RuntimeError(msg)
        return f

    monkeypatch.setattr(context, "get_weather", (lambda: weather) if weather else boom("weather"))
    monkeypatch.setattr(context, "get_air_quality", boom("air"))
    monkeypatch.setattr(context, "today_events", lambda: {"source": "demo", "events": []})
    monkeypatch.setattr(context, "get_arrivals", (lambda: bus) if bus else boom("bus"))


def test_each_part_fails_independently(monkeypatch):
    _patch(monkeypatch)                      # 날씨·대기질·버스 모두 실패
    ctx = context.build_context()
    assert ctx["weather"] is None and ctx["air"] is None and ctx["outfit"] is None
    assert "버스 정보를 불러오지 못했어요" in ctx["transit"]["error"]   # 이유가 화면에 보이게
    assert ctx["events_source"] == "demo"    # 일정은 정상
    assert "temp" in ctx["indoor"]           # 센서도 정상


def test_bus_result_is_passed_through(monkeypatch):
    bus = {"stop": {"name": "동아대입구"}, "arrivals": [], "updated": "12:00:00"}
    _patch(monkeypatch, bus=bus)
    assert context.build_context()["transit"] == bus
