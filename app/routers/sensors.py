"""센서 값 폴링용 가벼운 API. (외부 API 를 부르지 않아서 2초마다 호출해도 안전)"""
from fastapi import APIRouter

from ..services.alerts import latest_alerts, maybe_notify_arduino
from ..services.sensors import sensor_hub

router = APIRouter(prefix="/api", tags=["sensors"])


@router.get("/sensors")
def get_sensors():
    snap = sensor_hub.snapshot()
    # 비 예보가 있는 상태에서 사람이 '막 도착'했을 때 바로 울리도록 여기서도 확인한다
    maybe_notify_arduino(latest_alerts(), snap["presence"], sensor_hub)
    return snap
