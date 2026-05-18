import logging
import json
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

# Import Tools dan State dari file sebelumnya
from src.state import StockAnalysisState
from src.tools import get_financial_metrics, calculate_intrinsic_value

logger = logging.getLogger(__name__)

def fetch_data_node(state: StockAnalysisState) -> Dict[str, Any]:
    """
    Node 1: Mengekstrak ticker dari state, memanggil tool get_financial_metrics,
    dan menyimpan hasilnya ke dalam dictionary financial_data di state.
    """
    ticker = state.get("ticker")
    logger.info(f"[Node: fetch_data_node] Memproses ticker: {ticker}")
    
    if not ticker:
        return {"financial_data": {"error": "Ticker tidak ditemukan dalam state."}}
        
    # Eksekusi tool secara langsung
    raw_metrics = get_financial_metrics.invoke({"ticker": ticker})
    
    # Jika terjadi error pada tool (misal ticker tidak valid)
    if "error" in raw_metrics:
        logger.error(f"Error fetching data: {raw_metrics['error']}")
        return {
            "financial_data": {"error": raw_metrics["error"]}
        }

    # Menyimpan hasil ke dalam dictionary financial_data di state
    financial_data = {
        "current_price": raw_metrics.get("current_price"),
        "eps": raw_metrics.get("eps"),
        "pe_ratio": raw_metrics.get("pe_ratio"),
        "pbv": raw_metrics.get("pbv"),
        "debt_to_equity": raw_metrics.get("debt_to_equity"),
        "dividend_yield": raw_metrics.get("dividend_yield")
    }

    return {"financial_data": financial_data}

def quantitative_node(state: StockAnalysisState) -> Dict[str, Any]:
    """
    Node 2: Membaca financial_data dari state, lalu menggunakan LLM (dengan prompt system
    sebagai Analis Kuantitatif Senior). Agen ini bertugas mengevaluasi kesehatan rasio keuangan
    dan memanggil tool calculate_intrinsic_value dengan input parameter kustom analyst_assumptions.
    Simpan narasi analisis dan hasil perhitungannya ke fundamental_ratios di state.
    """
    logger.info("[Node: quantitative_node] Menganalisis metrik...")
    
    financial_data = state.get("financial_data", {})
    if not financial_data or "error" in financial_data:
        return {
            "fundamental_ratios": {
                "error": "Data finansial tidak valid atau kosong karena error di node sebelumnya."
            }
        }

    ticker = state.get("ticker", "Unknown Ticker")
    eps = financial_data.get("eps")
    pe_ratio = financial_data.get("pe_ratio")
    pbv = financial_data.get("pbv")
    debt_to_equity = financial_data.get("debt_to_equity")
    dividend_yield = financial_data.get("dividend_yield")
    analyst_assumptions = state.get("analyst_assumptions")

    # Eksekusi tool valuasi secara aman dengan meneruskan analyst_assumptions
    valuation_result = {}
    if eps is not None and pe_ratio is not None:
        try:
            valuation_result = calculate_intrinsic_value.invoke({
                "eps": eps,
                "pe_ratio": pe_ratio,
                "analyst_assumptions": analyst_assumptions
            })
        except Exception as e:
            logger.error(f"Error calling calculate_intrinsic_value: {e}")
            valuation_result = {"error": str(e)}
    else:
        valuation_result = {"error": "Data fundamental (EPS atau P/E) tidak lengkap untuk kalkulasi nilai intrinsik."}

    # Ambil nilai parameter asumsi yang dipakai (apakah custom atau fallback)
    assumptions_used = valuation_result.get("assumptions_used", {})
    expected_growth_rate = assumptions_used.get("expected_growth_rate", "N/A")
    discount_rate = assumptions_used.get("discount_rate", "N/A")
    margin_of_safety = assumptions_used.get("margin_of_safety", "N/A")
    is_custom_applied = assumptions_used.get("is_custom_applied", False)

    # Inisialisasi LLM (Pastikan variabel environment OPENAI_API_KEY sudah diset)
    llm = ChatOpenAI(model="gpt-4o", temperature=0)

    # Prompting LLM sebagai Analis Kuantitatif Senior
    system_prompt = (
        "Anda adalah seorang Analis Kuantitatif Senior (Senior Quantitative Analyst) yang sangat berpengalaman, "
        "objektif, rasional, dan berfokus pada data fundamental keuangan perusahaan. Tugas Anda adalah mengevaluasi "
        "kesehatan rasio keuangan suatu perusahaan secara mendalam, kritis, serta menilai apakah asumsi analisis yang digunakan masuk akal."
    )
    
    human_prompt = f"""
    Lakukan evaluasi kesehatan rasio keuangan untuk saham {ticker} berdasarkan data berikut:
    
    Data Finansial Kunci:
    - Earning Per Share (EPS): {eps if eps is not None else 'N/A'}
    - Price to Earnings (P/E) Ratio: {pe_ratio if pe_ratio is not None else 'N/A'}
    - Price to Book Value (PBV): {pbv if pbv is not None else 'N/A'}
    - Debt to Equity Ratio (DER): {debt_to_equity if debt_to_equity is not None else 'N/A'}%
    - Dividend Yield: {dividend_yield if dividend_yield is not None else 'N/A'}%
    
    Asumsi Analisis yang Diterapkan ({"ASUMSI KUSTOM ANALIS" if is_custom_applied else "ASUMSI DEFAULT KONSERVATIF"}):
    - Expected Growth Rate (Pertumbuhan): {expected_growth_rate}%
    - Discount Rate (Suku Bunga Diskonto): {discount_rate}%
    - Margin of Safety (Batas Aman): {margin_of_safety * 100 if isinstance(margin_of_safety, (int, float)) else margin_of_safety}%
    
    Hasil Kalkulasi Nilai Intrinsik (Graham Formula Modifikasi):
    - Estimasi Nilai Intrinsik Akhir (Setelah MoS): {valuation_result.get('intrinsic_value', 'N/A')}
    - Nilai Graham Sebelum MoS: {valuation_result.get('graham_value_pre_mos', 'N/A')}
    - Multiplier Konservatif yang Diterapkan: {valuation_result.get('applied_multiplier', 'N/A')}
    
    Berikan narasi analisis singkat, kritis, dan berbobot yang mengevaluasi:
    1. Likuiditas/Utang (Debt to Equity) dan pembagian dividen.
    2. Profitabilitas dan Valuasi Relatif (P/E & PBV).
    3. Evaluasi Kritis terhadap Asumsi Analisis: Apakah tingkat pertumbuhan ({expected_growth_rate}%) realistis jika dibandingkan dengan kesehatan fundamental saat ini (misal melihat profitabilitas atau tingkat utang DER)? Apakah discount rate dan Margin of Safety yang diterapkan sudah cukup aman/konservatif?
    
    Tulis evaluasi Anda dalam Bahasa Indonesia yang profesional, kritis, dan lugas.
    """

    try:
        response = llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt)
        ])
        narrative_analysis = response.content
    except Exception as e:
        logger.error(f"Error calling LLM in quantitative_node: {e}")
        narrative_analysis = f"Gagal menghasilkan narasi analisis. Detail error: {str(e)}"

    # Simpan narasi analisis dan hasil kalkulasi ke fundamental_ratios
    fundamental_ratios = {
        "narrative_analysis": narrative_analysis,
        "intrinsic_value": valuation_result.get("intrinsic_value"),
        "graham_value_pre_mos": valuation_result.get("graham_value_pre_mos"),
        "applied_multiplier": valuation_result.get("applied_multiplier"),
        "assumptions_used": assumptions_used,
        "valuation_error": valuation_result.get("error") if "error" in valuation_result else None
    }

    return {"fundamental_ratios": fundamental_ratios}

class ValuationOutput(BaseModel):
    ticker: str = Field(description="Simbol ticker saham, contoh: 'BBCA.JK' atau 'AAPL'")
    current_price: Optional[float] = Field(description="Harga saham saat ini dari pasar.")
    intrinsic_value: Optional[float] = Field(description="Nilai intrinsik wajar saham yang dihitung.")
    valuation_status: str = Field(description="Vonis status valuasi saham, harus salah satu dari: Undervalued, Overvalued, Fair")
    key_drivers: List[str] = Field(description="Maksimal 3 bullet points / poin utama alasan di balik kesimpulan valuasi tersebut.")

def lead_analyst_node(state: StockAnalysisState) -> Dict[str, Any]:
    """
    Node 3: Mengambil hasil dari fundamental_ratios, lalu menggunakan LLM dengan structured output
    untuk memberikan vonis akhir yang tegas dan konsisten dalam format JSON.
    """
    logger.info("[Node: lead_analyst_node] Menghasilkan keputusan akhir terstruktur...")
    
    fundamental_ratios = state.get("fundamental_ratios", {})
    financial_data = state.get("financial_data", {})
    if not fundamental_ratios or "error" in fundamental_ratios:
        return {
            "final_recommendation": "ERROR: Analisis kuantitatif sebelumnya mengalami kegagalan atau tidak lengkap."
        }

    ticker = state.get("ticker", "Unknown Ticker")
    narrative_analysis = fundamental_ratios.get("narrative_analysis", "")
    intrinsic_value = fundamental_ratios.get("intrinsic_value")
    current_price = financial_data.get("current_price")

    # Inisialisasi LLM dengan structured output
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    structured_llm = llm.with_structured_output(ValuationOutput)

    # Prompting LLM sebagai Asisten Riset Kuantitatif Senior (Senior Quantitative Research Assistant)
    system_prompt = (
        "Anda adalah seorang Asisten Riset Kuantitatif Senior (Senior Quantitative Research Assistant) "
        "yang sangat ahli, presisi, dan analitis. Tugas Anda adalah menyusun ringkasan valuasi dan kesimpulan akhir "
        "berdasarkan data kuantitatif dan analisis fundamental yang telah disediakan. Kesimpulan Anda "
        "harus objektif, terstruktur, tidak bertele-tele, dan didasarkan secara ketat pada rasio yang telah dihitung."
    )

    human_prompt = f"""
    Susun kesimpulan valuasi terstruktur untuk saham {ticker} berdasarkan data berikut:
    
    Harga Pasar Saat Ini (Current Price): {current_price if current_price is not None else 'N/A'}
    Estimasi Nilai Intrinsik: {intrinsic_value if intrinsic_value is not None else 'N/A'}
    
    Analisis Fundamental Kuantitatif Senior:
    {narrative_analysis}
    
    Tentukan status valuasi akhir (Undervalued / Overvalued / Fair) dan jelaskan maksimal 3 key drivers (poin utama) di balik vonis tersebut dalam Bahasa Indonesia yang formal dan profesional.
    """

    try:
        response = structured_llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt)
        ])
        
        # Serialisasikan objek Pydantic menjadi string JSON yang terformat indah
        final_recommendation_json = response.model_dump_json(indent=2)
        final_recommendation = f"```json\n{final_recommendation_json}\n```"
    except Exception as e:
        logger.error(f"Error calling LLM with structured output in lead_analyst_node: {e}")
        # Fallback jika terjadi kegagalan structured output
        fallback_data = {
            "ticker": ticker,
            "current_price": current_price,
            "intrinsic_value": intrinsic_value,
            "valuation_status": "Fair" if intrinsic_value == current_price else ("Undervalued" if (intrinsic_value and current_price and intrinsic_value > current_price) else "Overvalued"),
            "key_drivers": [
                f"Analisis kuantitatif selesai untuk {ticker}.",
                f"Detail error teknis structured output: {str(e)}"
            ]
        }
        final_recommendation = f"```json\n{json.dumps(fallback_data, indent=2)}\n```"

    return {"final_recommendation": final_recommendation}