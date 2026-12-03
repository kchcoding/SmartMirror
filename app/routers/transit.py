"""버스 설정 확인용 도우미 API. (처음 한 번 정류소 번호를 찾을 때 사용)"""
from fastapi import APIRouter, HTTPException

from ..services import transit

router = APIRouter(prefix="/api", tags=["transit"])


@router.get("/transit/stops")
def stops(name: str = ""):
    """정류소 후보 목록. 같은 이름이 양방향으로 여러 개 나오면 ARS 번호/좌표로 하단역 방면을 고른다."""
    try:
        return transit.find_stops(name=name)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(e)) from e


@router.get("/transit/raw")
def raw():
    """도착정보 API 원본 필드 확인 (필드명이 가이드와 다를 때 디버깅용)"""
    try:
        return transit.raw_arrivals()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(e)) from e
