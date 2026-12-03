"""미러 화면이 한 번에 받는 '현재 상황' 한 덩어리를 조립한다."""
import logging
from concurrent.futures import ThreadPoolExecutor

from ..utils import safe
from .alerts import build_alerts
from .calendar_service import today_events
from .outfit import recommend
from .sensors import sensor_hub
from .transit import get_arrivals
from .weather import get_air_quality, get_weather

log = logging.getLogger("mirror")

# 외부 API 4개를 동시에 부른다. (캐시가 비어 있는 첫 로딩 때 4×최대10초 → 최대 10초)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ctx")


def _bus() -> dict:
    """버스 실패는 '왜 안 되는지'를 화면에 보여준다. (키 없음, 정류소 미지정 등은 get_arrivals 가 안내 문구를 직접 돌려줌)"""
    try:
        return get_arrivals()
    except Exception as e:  # noqa: BLE001
        log.warning("버스 정보 실패: %s", e)
        return {"error": f"버스 정보를 불러오지 못했어요 ({type(e).__name__})"}


def build_context() -> dict:
    """각 파트는 독립적으로 실패할 수 있다. (예: 와이파이 불량 → weather=None 이어도 시계/센서는 표시)"""
    f_weather = _pool.submit(safe, get_weather)
    f_air = _pool.submit(safe, get_air_quality)
    f_cal = _pool.submit(safe, today_events)
    f_bus = _pool.submit(_bus)

    weather, air = f_weather.result(), f_air.result()
    indoor = sensor_hub.snapshot()
    calendar = f_cal.result() or {"source": "error", "events": []}
    return {
        "weather": weather,
        "air": air,
        "indoor": indoor,
        "events": calendar["events"],
        "events_source": calendar["source"],
        "outfit": safe(lambda: recommend(weather)) if weather else None,
        "alerts": build_alerts(weather, air, indoor),
        "transit": f_bus.result(),
    }
