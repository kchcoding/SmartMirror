from app.config import settings
from app.services.transit import _parse_items, normalize_arrivals

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<response>
  <header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header>
  <body><items>
    <item><lineno>58</lineno><min1>7</min1><station1>5</station1><min2>15</min2><station2>9</station2></item>
    <item><lineno>1001</lineno><min1>2</min1><station1>1</station1><lowplate1>1</lowplate1></item>
    <item><lineno>134</lineno><min1></min1></item>
  </items></body>
</response>"""


def test_parse_and_sort_by_arrival():
    arr = normalize_arrivals(_parse_items(SAMPLE))
    assert [a["line"] for a in arr] == ["1001", "58", "134"]     # 곧 오는 순, 정보 없음은 맨 뒤
    assert arr[0]["min1"] == 2 and arr[0]["low_floor"] is True
    assert arr[2]["min1"] is None                                 # '정보 없음'을 0분으로 만들지 않기


def test_route_filter():
    old = settings.bus_route_filter
    settings.bus_route_filter = "58"
    try:
        assert [a["line"] for a in normalize_arrivals(_parse_items(SAMPLE))] == ["58"]
    finally:
        settings.bus_route_filter = old


def test_gateway_error_raises():
    bad = "<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>"
    try:
        _parse_items(bad)
    except RuntimeError as e:
        assert "SERVICE_KEY_IS_NOT_REGISTERED_ERROR" in str(e)
    else:
        raise AssertionError("오류가 예외로 올라와야 함")
