"""공용 도구들."""
import datetime as dt
import functools
import logging
import threading
import time
from zoneinfo import ZoneInfo

import httpx

from .config import settings

log = logging.getLogger("mirror")

# 모든 외부 API 호출이 함께 쓰는 HTTP 클라이언트.
# 요청마다 새로 연결하지 않고 재사용해서, 라즈베리파이에서 TLS 핸드셰이크 시간을 아낀다.
http = httpx.Client(timeout=10, follow_redirects=True)

RETRY_AFTER_FAIL_SEC = 60


def ttl_cache(seconds: int):
    """인자 없는 함수의 결과를 `seconds`초 동안 캐시한다.

    - 외부 API 호출이 실패해도, 이전에 받아둔 값이 있으면 그걸 대신 돌려준다.
      (와이파이가 잠깐 끊겨도 미러 화면이 비지 않게 하려는 목적)
    - 실패 직후에는 잠시(최대 60초) 재시도를 쉬어서, API 가 죽어 있는 동안
      모든 요청이 타임아웃(10초)을 기다리며 화면이 느려지는 일을 막는다.
    - 락을 걸어서 캐시가 만료된 순간 요청이 동시에 와도 외부 API 는 한 번만 부른다.
    """

    def decorator(fn):
        state = {"ts": 0.0, "val": None}
        lock = threading.Lock()

        @functools.wraps(fn)
        def wrapper():
            with lock:
                if state["val"] is not None and time.time() - state["ts"] < seconds:
                    return state["val"]
                try:
                    state["val"] = fn()
                    state["ts"] = time.time()
                except Exception as e:  # noqa: BLE001
                    if state["val"] is None:
                        raise
                    state["ts"] = time.time() - seconds + min(RETRY_AFTER_FAIL_SEC, seconds)
                    log.warning("%s 갱신 실패, 이전 값 사용: %s", fn.__name__, e)
                return state["val"]

        return wrapper

    return decorator


def safe(fn, default=None):
    """fn() 실행 중 에러가 나도 서버가 죽지 않게 default를 돌려준다."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        log.warning("%s 실패: %s", getattr(fn, "__name__", "call"), e)
        return default


def local_today() -> dt.date:
    """서버 시간대가 UTC 여도 '한국 기준 오늘'을 돌려준다. (날짜별 코디 변화의 기준)"""
    return dt.datetime.now(ZoneInfo(settings.timezone)).date()
