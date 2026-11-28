from app.adapters.mock_data_adapter import InvalidSymbolError, MockDataAdapter, UnknownSymbolError


class StockService:
    def __init__(self, adapter: MockDataAdapter | None = None) -> None:
        self.adapter = adapter or MockDataAdapter()

    def search(self, query: str):
        return {"items": self.adapter.search(query)}

    def quote(self, symbol: str):
        return self.adapter.quote(symbol)

    def history(self, symbol: str, range_name: str):
        return self.adapter.history(symbol, range_name)


__all__ = ["StockService", "InvalidSymbolError", "UnknownSymbolError"]
