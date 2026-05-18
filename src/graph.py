from langgraph.graph import StateGraph, START, END
from src.state import StockAnalysisState
from src.nodes import fetch_data_node, quantitative_node, lead_analyst_node

def compile_graph():
    """
    Merangkai node-node menjadi workflow StateGraph yang dapat dieksekusi.
    """
    # 1. Inisialisasi graph dengan definisi TypedDict State kita
    workflow = StateGraph(StockAnalysisState)

    # 2. Daftarkan node-node yang ada
    workflow.add_node("fetch_data", fetch_data_node)
    workflow.add_node("quantitative", quantitative_node)
    workflow.add_node("lead_analyst", lead_analyst_node)

    # 3. Definisikan alur / edge
    # Dimulai dari node fetch_data
    workflow.add_edge(START, "fetch_data")
    
    # Dari fetch_data lanjut ke quantitative
    workflow.add_edge("fetch_data", "quantitative")
    
    # Dari quantitative lanjut ke lead_analyst
    workflow.add_edge("quantitative", "lead_analyst")
    
    # Dari lead_analyst selesai, graph berakhir
    workflow.add_edge("lead_analyst", END)

    # 4. Compile graph agar siap digunakan
    app = workflow.compile()
    
    return app