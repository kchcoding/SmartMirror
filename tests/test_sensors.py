import time

from app.services.sensors import SensorHub


def _stale(hub):
    hub._last_motion = time.time() - 9999   # '오래전에 마지막 감지' 상태로 만들기


def test_parses_dht_and_pir():
    hub = SensorHub()
    hub._handle_line('{"t":23.0,"h":45.0,"pir":0}')
    snap = hub.snapshot()
    assert snap["temp"] == 23.0 and snap["humidity"] == 45.0


def test_pir_motion_means_presence():
    hub = SensorHub(); _stale(hub)
    assert hub.snapshot()["presence"] is False
    hub._handle_line('{"t":23.0,"h":45.0,"pir":1}')
    assert hub.snapshot()["presence"] is True


def test_no_motion_keeps_absent():
    hub = SensorHub(); _stale(hub)
    hub._handle_line('{"t":23.0,"h":45.0,"pir":0}')
    assert hub.snapshot()["presence"] is False


def test_garbage_lines_are_ignored():
    hub = SensorHub(); _stale(hub)
    hub._handle_line("booting...")
    hub._handle_line("[1, 2]")            # JSON 이지만 객체가 아님
    hub._handle_line('{"t":"abc","h":null}')
    snap = hub.snapshot()
    assert snap["temp"] is None and snap["presence"] is False
