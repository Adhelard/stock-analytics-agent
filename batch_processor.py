import os
import sys
import asyncio
import json
import logging
from typing import List, Dict, Any
from dotenv import load_dotenv
import pandas as pd

# Import compiler graf LangGraph
from src.graph import compile_graph

# Setup logging
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

# Load environment
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
load_dotenv(env_path)

# Pastikan API key tersedia
if not os.getenv("OPENAI_API_KEY"):
    print("[ERROR] OPENAI_API_KEY tidak ditemukan di environment atau file .env.")
    sys.exit(1)

def parse_recommendation(final_rec: str) -> Dict[str, Any]:
    """
    Melakukan parsing teks final_recommendation dari lead_analyst_node yang berformat JSON
    ke dalam objek Dictionary Python.
    """
    try:
        clean_json = final_rec.strip()
        # Bersihkan pembungkus markdown ```json ... ``` jika ada
        if clean_json.startswith("```json"):
            clean_json = clean_json[7:]
        if clean_json.endswith("```"):
            clean_json = clean_json[:-3]
        clean_json = clean_json.strip()
        return json.loads(clean_json)
    except Exception as e:
        return {
            "error": f"Gagal memparsing output JSON: {str(e)}",
            "raw_output": final_rec
        }

async def analyze_single_stock(
    app: Any, 
    ticker: str, 
    assumptions: Dict[str, Any], 
    semaphore: asyncio.Semaphore,
    delay_seconds: float = 1.5
) -> Dict[str, Any]:
    """
    Memproses analisis untuk satu ticker saham secara asinkron dengan kontrol rate limiting.
    """
    async with semaphore:
        # Terapkan delay kecil sebelum request untuk meredam beban API yfinance & OpenAI
        if delay_seconds > 0:
            await asyncio.sleep(delay_seconds)
            
        print(f"[BATCH] Memulai pemrosesan asinkron untuk ticker: {ticker}...")
        
        initial_state = {
            "ticker": ticker,
            "analyst_assumptions": assumptions
        }
        
        try:
            # Eksekusi graf secara asinkron (.ainvoke) yang sangat optimal untuk task I/O bound
            result = await app.ainvoke(initial_state)
            
            # Cek jika ada error di tingkat pengambilan data fundamental
            financial_data = result.get("financial_data", {})
            if "error" in financial_data:
                return {
                    "ticker": ticker,
                    "error": financial_data["error"]
                }
                
            final_rec = result.get("final_recommendation", "")
            parsed_rec = parse_recommendation(final_rec)
            
            # Tambahkan info detail tambahan ke hasil output
            if "ticker" not in parsed_rec:
                parsed_rec["ticker"] = ticker
            
            print(f"[BATCH] Selesai menganalisis: {ticker}")
            return parsed_rec
            
        except Exception as e:
            logger.error(f"Error memproses {ticker}: {e}")
            return {
                "ticker": ticker,
                "error": f"Error internal sistem: {str(e)}"
            }

async def analyze_multiple_stocks(tickers: List[str], assumptions: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Mengompilasi graf sekali dan menjalankan analisis paralel asinkron untuk semua ticker 
    menggunakan asyncio dengan batas konkurensi (Semaphore) untuk menghindari pemblokiran IP.
    """
    # 1. Kompilasi Graf LangGraph hanya sekali (optimal)
    app = compile_graph()
    
    # 2. Batasi konkurensi maksimal (misal: hanya 3 ticker yang berjalan bersamaan)
    # Ini melindungi yfinance scraping dan batas rate limit OpenAI API Anda
    concurrency_limit = 3
    semaphore = asyncio.Semaphore(concurrency_limit)
    
    # 3. Bangun daftar task asinkron
    tasks = []
    for index, ticker in enumerate(tickers):
        # Berikan staggered delay untuk mendistribusikan request secara merata
        staggered_delay = index * 1.2
        tasks.append(
            analyze_single_stock(app, ticker, assumptions, semaphore, delay_seconds=staggered_delay)
        )
        
    # 4. Jalankan secara paralel menggunakan asyncio.gather
    print(f"\n[INFO] Menjalankan analisis paralel untuk {len(tickers)} ticker saham (Konkurensi limit: {concurrency_limit})...\n")
    results = await asyncio.gather(*tasks)
    return results

def print_markdown_table(results: List[Dict[str, Any]]):
    """
    Mencetak rangkuman hasil screening batch ke terminal dalam bentuk tabel Markdown yang indah.
    """
    print("\n" + "=" * 85)
    print("                      TABEL HASIL BATCH SCREENING SAHAM                      ")
    print("=" * 85)
    
    headers = f"| {'Ticker':<12} | {'Harga Pasar':<13} | {'Nilai Intrinsik':<17} | {'Status Valuasi':<16} |"
    divider = f"|{'-'*14}|{'-'*15}|{'-'*19}|{'-'*18}|"
    
    print(headers)
    print(divider)
    
    for r in results:
        ticker = r.get("ticker", "N/A")
        if "error" in r:
            err_msg = r["error"]
            if len(err_msg) > 15:
                err_msg = err_msg[:12] + "..."
            print(f"| {ticker:<12} | {'ERROR':<13} | {'ERROR':<17} | {err_msg:<16} |")
        else:
            price = r.get("current_price")
            price_str = f"{price:,.1f}" if isinstance(price, (int, float)) else "N/A"
            
            intrinsic = r.get("intrinsic_value")
            intrinsic_str = f"{intrinsic:,.1f}" if isinstance(intrinsic, (int, float)) else "N/A"
            
            status = r.get("valuation_status", "N/A")
            
            # Format visual sederhana
            print(f"| {ticker:<12} | {price_str:<13} | {intrinsic_str:<17} | {status:<16} |")
            
    print("=" * 85)
    
    # Cetak detail pendorong utama (Key Drivers) per saham untuk analis pro
    print("\n>>> PENDORONG KUNCI VALUASI (KEY DRIVERS) PER SAHAM:")
    for r in results:
        ticker = r.get("ticker", "N/A")
        if "error" not in r:
            print(f"\n[+] Saham: {ticker} ({r.get('valuation_status', 'N/A')})")
            drivers = r.get("key_drivers", [])
            for driver in drivers:
                print(f"  * {driver}")

def generate_screener_report(results: List[Dict[str, Any]], filename: str = "screener_report") -> pd.DataFrame:
    """
    Konversi list hasil screening menjadi Pandas DataFrame, terapkan filter 'Undervalued',
    lalu simpan ke Excel (.xlsx) dengan fallback ke CSV jika openpyxl tidak terinstal.
    """
    print("\n" + "=" * 85)
    print("               MENJALANKAN PELAPORAN DATA (REPORT GENERATOR)                 ")
    print("=" * 85)
    
    # 1. Konversi list of dict ke Pandas DataFrame
    # Bersihkan dictionary yang ada error terlebih dahulu
    clean_results = [r for r in results if "error" not in r]
    
    if not clean_results:
        print("[WARN] Tidak ada data valid yang bisa dimasukkan ke dalam DataFrame.")
        return pd.DataFrame()
        
    df = pd.DataFrame(clean_results)
    
    # Format agar driver kunci dibaca sebagai string berpoin tunggal di Excel
    if "key_drivers" in df.columns:
        df["key_drivers"] = df["key_drivers"].apply(lambda x: "; ".join(x) if isinstance(x, list) else x)
    
    # Reorder columns agar lebih rapi untuk di-excel
    cols = ["ticker", "current_price", "intrinsic_value", "valuation_status", "key_drivers"]
    df = df[[c for c in cols if c in df.columns]]
    
    # 2. Tampilkan seluruh data screening di terminal (Markdown table)
    print("\n>>> DATA HASIL SCREENING LENGKAP PANDAS (UNFILTERED):")
    print(df.to_markdown(index=False))
    
    # 3. Lakukan filtering data: Analis hanya ingin melihat status 'Undervalued'
    # Pastikan perbandingan case-insensitive
    df_undervalued = df[df["valuation_status"].str.lower() == "undervalued"]
    
    print("\n>>> DATA HASIL FILTERING SAHAM DENGAN VALUASI 'UNDERVALUED':")
    if not df_undervalued.empty:
        print(df_undervalued.to_markdown(index=False))
    else:
        print("*(Tidak ditemukan saham dengan status [Undervalued] dari hasil screening kali ini)*")
        
    # 4. Export ke Excel (.xlsx) dengan Graceful Fallback ke CSV (.csv)
    excel_file = f"{filename}.xlsx"
    csv_file = f"{filename}.csv"
    
    try:
        # Coba simpan ke Excel dengan engine openpyxl
        with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="All Stocks", index=False)
            if not df_undervalued.empty:
                df_undervalued.to_excel(writer, sheet_name="Undervalued Stocks", index=False)
        print(f"\n[SUCCESS] Berhasil mengekspor data lengkap & terfilter ke Excel: {os.path.abspath(excel_file)}")
    except Exception as e:
        print(f"\n[WARN] Gagal mengekspor ke Excel (openpyxl belum terinstal / error): {e}")
        # Fallback ke CSV
        try:
            df.to_csv(csv_file, index=False)
            print(f"[SUCCESS] Sebagai gantinya, berhasil mengekspor data lengkap ke CSV: {os.path.abspath(csv_file)}")
        except Exception as csv_err:
            print(f"[ERROR] Gagal mengekspor ke CSV: {csv_err}")
            
    return df

async def async_main():
    print("=" * 60)
    print(" BATCH STOCK SCREENER & EXCEL REPORT GENERATOR ")
    print("=" * 60)
    
    # Ticker default sesuai request user (5 ticker saham bank & BUMN kunci)
    default_tickers = ["BBCA.JK", "BMRI.JK", "ASII.JK", "TLKM.JK", "ICBP.JK"]
    
    tickers_input = input("Masukkan Ticker Saham (pisahkan dengan koma, default 'BBCA.JK, BMRI.JK, ASII.JK, TLKM.JK, ICBP.JK'): ").strip()
    if tickers_input:
        tickers = [t.strip().upper() for t in tickers_input.split(",")]
    else:
        tickers = default_tickers

    # Input Asumsi Pertumbuhan Analis
    print("\n" + "-" * 60)
    print(" MASUKKAN ASUMSI PERTUMBUHAN KUSTOM ")
    print("-" * 60)
    try:
        growth_rate_input = input("Expected Growth Rate (Pertumbuhan Tahunan %, default 5.0%): ").strip()
        growth_rate = float(growth_rate_input) if growth_rate_input else 5.0
        
        discount_rate_input = input("Discount Rate (Required Return %, default 10.0%): ").strip()
        discount_rate = float(discount_rate_input) if discount_rate_input else 10.0
        
        mos_input = input("Margin of Safety (default 20% / 0.20): ").strip()
        if mos_input:
            clean_mos = mos_input.replace('%', '')
            mos_val = float(clean_mos)
            margin_of_safety = mos_val / 100.0 if mos_val > 1.0 else mos_val
        else:
            margin_of_safety = 0.20
    except ValueError:
        print("[WARN] Input salah. Menggunakan asumsi default konservatif.")
        growth_rate = 5.0
        discount_rate = 10.0
        margin_of_safety = 0.20

    assumptions = {
        "expected_growth_rate": growth_rate,
        "discount_rate": discount_rate,
        "margin_of_safety": margin_of_safety
    }
    
    # Jalankan batch paralel asinkron
    results = await analyze_multiple_stocks(tickers, assumptions)
    
    # Cetak pendorong utama ke terminal
    print_markdown_table(results)
    
    # Hasilkan Laporan DataFrame & File Excel / CSV
    generate_screener_report(results, filename="screener_report")

if __name__ == "__main__":
    # Menjalankan loop event asinkron asyncio
    asyncio.run(async_main())
