import logging
# pyrefly: ignore [missing-import]
import yfinance as yf
from langchain_core.tools import tool
from typing import Dict, Any, Union

logger = logging.getLogger(__name__)

@tool
def get_financial_metrics(ticker: str) -> Dict[str, Any]:
    """
    Mengambil data metrik keuangan (fundamental) kunci untuk suatu ticker saham dari Yahoo Finance.
    Gunakan tool ini HANYA ketika Anda perlu mengetahui data kuantitatif real-time/terbaru 
    seperti P/E ratio, PBV, Debt to Equity, EPS, dan Dividend Yield dari sebuah perusahaan.
    
    Pastikan ticker valid. Untuk saham Indonesia, tambahkan '.JK' di belakang (contoh: 'BBCA.JK').

    Args:
        ticker (str): Simbol saham perusahaan (contoh: 'AAPL', 'BBCA.JK', 'MSFT').

    Returns:
        Dict: Berisi metrik fundamental kunci. Jika gagal, akan mengembalikan kunci 'error'.
    """
    logger.info(f"Mengambil metrik keuangan untuk: {ticker}")
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        
        # yfinance sering kali mengembalikan dict kosong jika ticker tidak valid
        if not info or 'symbol' not in info:
            return {"error": f"Ticker '{ticker}' tidak ditemukan atau data tidak tersedia di Yahoo Finance."}

        # Mengambil metrik dengan .get() agar aman jika data spesifik tidak ada (None)
        metrics = {
            "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "pe_ratio": info.get("trailingPE"),
            "pbv": info.get("priceToBook"),
            "debt_to_equity": info.get("debtToEquity"),
            "eps": info.get("trailingEps"),
            "dividend_yield": info.get("dividendYield")
        }
        
        # Konversi dividend_yield ke persentase yang lebih mudah dibaca LLM (jika ada)
        if metrics["dividend_yield"] is not None:
            metrics["dividend_yield"] = round(metrics["dividend_yield"] * 100, 2)

        return metrics

    except Exception as e:
        logger.error(f"Error saat mengambil data untuk {ticker}: {e}")
        return {"error": f"Gagal mengambil data untuk {ticker}. Detail teknis: {str(e)}"}


@tool
def calculate_intrinsic_value(
    eps: float, 
    pe_ratio: float, 
    analyst_assumptions: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Menghitung estimasi nilai intrinsik (intrinsic value) saham berdasarkan asumsi analis kustom
    atau fallback nilai konservatif default (Graham Modifikasi + MoS).

    Args:
        eps (float): Earning Per Share (Laba per saham) dalam 12 bulan terakhir (TTM).
        pe_ratio (float): Price to Earnings ratio saat ini sebagai referensi.
        analyst_assumptions (Dict): Parameter kustom dari user (expected_growth_rate, discount_rate, margin_of_safety).

    Returns:
        Dict: Mengembalikan estimasi nilai intrinsik dan parameter asumsi yang digunakan.
    """
    logger.info("Menjalankan kalkulasi nilai intrinsik saham berbasis asumsi analis.")
    try:
        # Validasi input numerik dasar
        eps = float(eps)
        pe_ratio = float(pe_ratio)

        # 1. Definisikan Fallback Nilai Konservatif Default
        growth_rate = 5.0          # 5% Expected Growth Rate
        discount_rate = 10.0        # 10% Discount Rate (Required Return)
        margin_of_safety = 0.20     # 20% Margin of Safety (0.2)

        # 2. Ekstrak Nilai dari analyst_assumptions jika tersedia
        is_custom_applied = False
        if analyst_assumptions and isinstance(analyst_assumptions, dict):
            # Menggunakan .get() dengan default fallback untuk memastikan kekokohan sistem
            growth_rate = float(analyst_assumptions.get("expected_growth_rate", growth_rate))
            discount_rate = float(analyst_assumptions.get("discount_rate", discount_rate))
            margin_of_safety = float(analyst_assumptions.get("margin_of_safety", margin_of_safety))
            is_custom_applied = True

        # 3. Hitung Menggunakan Formula Graham Modifikasi dengan Required Return (Discount Rate)
        # Formula: Graham Value = EPS * (8.5 + 2 * Growth Rate) * 4.4 / Discount Rate
        graham_multiplier = (8.5 + (2.0 * growth_rate)) * (4.4 / discount_rate)
        
        # Untuk kepatuhan konservatif, kita bandingkan graham_multiplier dengan P/E pasar
        # (mengurangi potensi overvaluasi fantastis di pasar yang sangat bubble)
        conservative_multiplier = min(pe_ratio, graham_multiplier)
        graham_value = eps * conservative_multiplier
        
        # 4. Terapkan Margin of Safety (MoS)
        intrinsic_value = graham_value * (1.0 - margin_of_safety)

        return {
            "intrinsic_value": round(intrinsic_value, 2),
            "graham_value_pre_mos": round(graham_value, 2),
            "applied_multiplier": round(conservative_multiplier, 2),
            "assumptions_used": {
                "expected_growth_rate": growth_rate,
                "discount_rate": discount_rate,
                "margin_of_safety": margin_of_safety,
                "is_custom_applied": is_custom_applied
            }
        }
        
    except ValueError:
        return {"error": "Input EPS, P/E Ratio, atau parameter asumsi harus berupa angka numerik."}
    except Exception as e:
        return {"error": f"Terjadi kesalahan saat menghitung: {str(e)}"}