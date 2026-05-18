import os
import sys
from dotenv import load_dotenv
from src.database import DatabaseManager
from src.graph import compile_graph

# Load variabel dari file .env
load_dotenv()

# Ambil URL Database
DB_URL = os.getenv("DATABASE_URL")

def main():
    print("=" * 60)
    print(" Memulai Inisialisasi Sistem MVP Analisis Saham... ")
    print("=" * 60)
    
    # 1. Setup Database dengan Graceful Fallback
    try:
        if DB_URL:
            db_manager = DatabaseManager(db_url=DB_URL)
            db_manager.init_db()
            print("[INFO] Database PostgreSQL berhasil terhubung.")
        else:
            print("[WARN] DATABASE_URL tidak diset di .env. Menyimpan metrik ke DB dinonaktifkan.")
    except Exception as e:
        print(f"[WARN] Database tidak dapat diakses (Sistem tetap berjalan tanpa DB): {e}")

    # 2. Ambil input ticker saham
    # Prioritaskan argumen command-line, jika tidak ada minta input interaktif
    if len(sys.argv) > 1:
        ticker = sys.argv[1].upper()
    else:
        ticker = input("Masukkan Ticker Saham (contoh: 'BBCA.JK' atau 'AAPL'): ").strip().upper()

    if not ticker:
        print("[ERROR] Ticker saham tidak boleh kosong.")
        return

    # 3. Tanyakan apakah user ingin memasukkan asumsi analisis kustom
    print("\n" + "=" * 60)
    print(" PARAMETER ASUMSI ANALIS (CUSTOM ASSUMPTIONS) ")
    print("=" * 60)
    use_custom = input("Apakah Anda ingin memasukkan asumsi kustom sendiri? (y/N): ").strip().lower()
    
    analyst_assumptions = {}
    if use_custom == 'y':
        try:
            growth_rate_input = input("1. Expected Growth Rate (default 5.0%): ").strip()
            growth_rate = float(growth_rate_input) if growth_rate_input else 5.0
            
            discount_rate_input = input("2. Discount Rate (default 10.0%): ").strip()
            discount_rate = float(discount_rate_input) if discount_rate_input else 10.0
            
            mos_input = input("3. Margin of Safety (default 20% / 0.20): ").strip()
            if mos_input:
                # Jika input berupa persentase seperti '20' atau '20%', ubah ke desimal 0.20
                clean_mos = mos_input.replace('%', '')
                mos_val = float(clean_mos)
                margin_of_safety = mos_val / 100.0 if mos_val > 1.0 else mos_val
            else:
                margin_of_safety = 0.20
                
            analyst_assumptions = {
                "expected_growth_rate": growth_rate,
                "discount_rate": discount_rate,
                "margin_of_safety": margin_of_safety
            }
            print("[INFO] Menggunakan Asumsi Kustom Anda.")
        except ValueError:
            print("[WARN] Input tidak valid. Menggunakan Asumsi Default Konservatif.")
            analyst_assumptions = {}
    else:
        print("[INFO] Menggunakan Asumsi Default Konservatif (Growth 5%, Discount 10%, MoS 20%).")

    print(f"\n[INFO] Memulai analisis untuk ticker: {ticker}...\n")

    # 4. Inisialisasi Graph LangGraph
    try:
        app = compile_graph()
    except Exception as e:
        print(f"[ERROR] Gagal mengompilasi graf LangGraph: {e}")
        return

    # 5. Eksekusi Agen dengan input awal
    initial_state = {
        "ticker": ticker,
        "analyst_assumptions": analyst_assumptions
    }
    
    try:
        result = app.invoke(initial_state)
    except Exception as e:
        print(f"[ERROR] Terjadi kesalahan saat mengeksekusi agen: {e}")
        print("\nPastikan OPENAI_API_KEY Anda sudah diset di environment atau file .env")
        return

    # 6. Ekstrak data hasil dari state untuk pelaporan
    financial_data = result.get("financial_data", {})
    fundamental_ratios = result.get("fundamental_ratios", {})
    final_recommendation = result.get("final_recommendation", "N/A")
    assumptions_used = fundamental_ratios.get("assumptions_used", {})

    # Tentukan simbol mata uang berdasarkan ticker
    currency = "Rp" if ticker.endswith(".JK") else "$"

    # Cek jika ada error data di tingkat pertama
    if "error" in financial_data:
        print(f"\n[ERROR] Gagal menganalisis {ticker}: {financial_data['error']}\n")
        return

    # Hitung MoS persentase untuk laporan
    mos_used = assumptions_used.get('margin_of_safety', 0)
    mos_percentage = mos_used * 100 if isinstance(mos_used, (int, float)) else 0

    # 7. Cetak laporan Markdown yang indah ke Terminal
    markdown_report = f"""
# LAPORAN HASIL ANALISIS SAHAM: {ticker}
{"="*60}

### 1. Metrik Keuangan Mentah (Raw Metrics)
*   **Earnings Per Share (EPS):** {financial_data.get('eps', 'N/A')}
*   **Price to Earnings (P/E) Ratio:** {financial_data.get('pe_ratio', 'N/A')}
*   **Price to Book Value (PBV):** {financial_data.get('pbv', 'N/A')}
*   **Debt to Equity Ratio (DER):** {financial_data.get('debt_to_equity', 'N/A')}%
*   **Dividend Yield:** {financial_data.get('dividend_yield', 'N/A')}%

### 2. Analisis Kuantitatif (Senior Analyst)
{fundamental_ratios.get('narrative_analysis', 'N/A')}

### 3. Kalkulasi Valuasi (Graham Formula Modifikasi)
*   **Estimasi Nilai Intrinsik Akhir (Setelah MoS):** {currency} {fundamental_ratios.get('intrinsic_value', 'N/A')}
*   **Nilai Graham Sebelum MoS:** {currency} {fundamental_ratios.get('graham_value_pre_mos', 'N/A')}
*   **Multiplier Konservatif yang Diterapkan:** {fundamental_ratios.get('applied_multiplier', 'N/A')}
*   **Parameter Asumsi yang Digunakan:**
    *   Expected Growth Rate: {assumptions_used.get('expected_growth_rate', 'N/A')}%
    *   Discount Rate: {assumptions_used.get('discount_rate', 'N/A')}%
    *   Margin of Safety (MoS): {mos_percentage}% (Asumsi Kustom: {assumptions_used.get('is_custom_applied', False)})
{"*   *Valuation Error:* " + fundamental_ratios.get('valuation_error') if fundamental_ratios.get('valuation_error') else ""}

### 4. Vonis Akhir & Rekomendasi (Lead Analyst)
{final_recommendation}

{"="*60}
Laporan selesai dianalisis secara objektif oleh AI Stock Agent.
"""
    print(markdown_report)

if __name__ == "__main__":
    main()