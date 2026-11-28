from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.schemas import ErrorResponse, HistoryResponse, QuoteResponse, StockSearchResponse
from app.services.stock_service import StockService

router = APIRouter(
    prefix="/api/v1/stocks", tags=["stocks"],
    responses={422: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
_service = StockService()


def get_stock_service() -> StockService:
    return _service


@router.get("/search", response_model=StockSearchResponse)
def search_stocks(q: str = Query(default="", max_length=40), service: StockService = Depends(get_stock_service)) -> StockSearchResponse:
    return service.search(q)


@router.get("/{symbol}/quote", response_model=QuoteResponse)
def get_quote(symbol: str, service: StockService = Depends(get_stock_service)) -> QuoteResponse:
    return service.quote(symbol)


@router.get("/{symbol}/history", response_model=HistoryResponse)
def get_history(
    symbol: str,
    range_name: Literal["1D", "5D", "1M", "1Y"] = Query(default="1D", alias="range"),
    service: StockService = Depends(get_stock_service),
) -> HistoryResponse:
    return service.history(symbol, range_name)
