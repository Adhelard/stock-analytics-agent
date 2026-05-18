from typing import TypedDict, Dict, Any

class StockAnalysisState(TypedDict):
    """
    State yang akan mengalir melalui node-node di LangGraph untuk analisis saham.
    """
    ticker: str
    financial_data: Dict[str, Any]
    fundamental_ratios: Dict[str, Any]
    final_recommendation: str
    analyst_assumptions: Dict[str, Any]