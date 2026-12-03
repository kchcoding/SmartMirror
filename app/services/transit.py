"""부산 버스 도착 정보 (부산광역시_부산버스정보시스템 BIMS, 공공데이터포털).

흐름:  정류소 이름/ARS번호 → busStopList → bstopid → stopArrByBstopid → 노선별 도착 예정 분/남은 정류장
같은 이름의 정류소가 양방향으로 2개 있으므로, '하단역 방면'은 ARS 번호(BUS_STOP_ARSNO)로 한 번 지정해야 한다.
  1) http://localhost:8000/api/transit/stops 로 후보(ARS번호, 좌표) 확인
  2) 하단역 쪽으로 가는 정류소 번호를 .env 의 BUS_STOP_ARSNO 에 입력
※ 응답 XML 의 태그 이름은 공식 가이드 기준으로 해석한다. 실제 값이 이상하면 /api/transit/raw 로 원본을 확인할 것.
"""
import datetime as dt
import xml.etree.ElementTree as ET
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from ..config import settings
from ..utils import http, ttl_cache

BASE = "https://apis.data.go.kr/6260000/BusanBIMS"


def _parse_items(text: str) -> list[dict]:
    """XML 응답을 [{태그: 값}] 로 바꾼다. 게이트웨이/서비스 오류는 예외로 올린다."""
    root = ET.fromstring(text)
    auth_msg = root.findtext(".//returnAuthMsg")
    if auth_msg:  # 인증키 오류 등 (공공데이터포털 게이트웨이 형식)
        raise RuntimeError(f"공공데이터포털 오류: {auth_msg}")
    code = root.findtext(".//resultCode")
    if code and code not in ("00", "0"):
        raise RuntimeError(f"BIMS 오류 {code}: {root.findtext('.//resultMsg')}")
    return [{c.tag.lower(): (c.text or "").strip() for c in item} for item in root.iter("item")]


def _call(op: str, **params) -> list[dict]:
    resp = http.get(
        f"{BASE}/{op}",
        params={"serviceKey": unquote(settings.data_go_kr_key), "pageNo": 1, "numOfRows": 100, **params},
    )
    resp.raise_for_status()
    return _parse_items(resp.text)


def find_stops(name: str = "", arsno: str = "") -> list[dict]:
    params = {"arsno": arsno} if arsno else {"bstopnm": name or settings.bus_stop_name}
    return _call("busStopList", **params)


_stop_cache: dict = {}


def _resolve_stop() -> dict | list[dict]:
    """확정된 정류소 1개(dict)를 돌려주거나, 후보가 여러 개면 후보 리스트를 돌려준다."""
    if "stop" in _stop_cache:
        return _stop_cache["stop"]
    stops = find_stops(arsno=settings.bus_stop_arsno) if settings.bus_stop_arsno else find_stops()
    if not stops:
        raise LookupError("정류소를 찾지 못했어요")
    if settings.bus_stop_arsno or len(stops) == 1:
        _stop_cache["stop"] = stops[0]
        return stops[0]
    return stops  # 양방향 후보 → 사용자가 ARS 번호로 지정해야 함


def _to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None  # '운행대기' 같은 값은 0분으로 처리하면 안 되므로 None


def normalize_arrivals(rows: list[dict]) -> list[dict]:
    wanted = {x.strip() for x in settings.bus_route_filter.split(",") if x.strip()}
    out = []
    for r in rows:
        line = r.get("lineno") or r.get("lineid") or "?"
        if wanted and line not in wanted:
            continue
        out.append(
            {
                "line": line,
                "min1": _to_int(r.get("min1")), "station1": _to_int(r.get("station1")),
                "min2": _to_int(r.get("min2")), "station2": _to_int(r.get("station2")),
                "low_floor": r.get("lowplate1") == "1",
            }
        )
    out.sort(key=lambda a: (a["min1"] is None, a["min1"] or 0))   # 곧 오는 버스 먼저, 정보 없는 건 뒤로
    return out


@ttl_cache(30)  # 30초 캐시 (개발계정 하루 10,000회 제한 고려)
def get_arrivals() -> dict:
    if not settings.data_go_kr_key:
        return {"error": "공공데이터포털 키(DATA_GO_KR_KEY)를 설정하면 버스 도착 정보가 표시돼요"}
    stop = _resolve_stop()
    if isinstance(stop, list):
        return {"error": "정류소가 2개 이상이에요. /api/transit/stops 에서 하단역 방면 번호를 찾아 BUS_STOP_ARSNO 에 입력하세요"}
    rows = _call("stopArrByBstopid", bstopid=stop["bstopid"])
    return {
        "stop": {"name": stop["bstopnm"], "arsno": stop.get("arsno"), "direction": settings.bus_direction_label},
        "arrivals": normalize_arrivals(rows)[:5],
        "updated": dt.datetime.now(ZoneInfo(settings.timezone)).strftime("%H:%M:%S"),
    }


def raw_arrivals() -> dict:
    """디버그용: API 가 실제로 내려준 원본 필드를 그대로 보여준다."""
    stop = _resolve_stop()
    if isinstance(stop, list):
        return {"candidates": stop}
    return {"stop": stop, "rows": _call("stopArrByBstopid", bstopid=stop["bstopid"])}
