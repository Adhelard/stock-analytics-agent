# AI Stock Analytics Agent 📈🤖

An agentic financial fundamental analysis system built with **LangGraph**, **LangChain (GPT-4o)**, and **yfinance**. It is designed for professional financial analysts to run automated quantitative stock valuation, perform dynamic scenario analysis based on customized growth rates, and screen multiple stocks in parallel.

---

## 🌟 Key Features

*   **Custom Analyst Assumptions (`analyst_assumptions`)**: Run dynamic financial projections by inputting custom expected growth rates, discount rates (required returns), and Margins of Safety (MoS) with a robust conservative fallback.
*   **Asynchronous Parallel Stock Screening**: Screen multiple stocks concurrently using `asyncio` and `graph.ainvoke()` for high-throughput I/O bound processing.
*   **Rate-Limiting Protection (Anti-Block)**: Integrated `asyncio.Semaphore` and staggered delay scheduling to avoid yfinance IP blocklists and OpenAI rate-limiting.
*   **Structured Pydantic Outputs**: Enforces strict JSON output schema from the Chief Investment Officer node via LangChain's `with_structured_output` interface.
*   **Automated Excel & Markdown Reporting**: Automatically exports filtered undervalued opportunities to a multi-sheet Excel spreadsheet (`screener_report.xlsx`) alongside neat Markdown tables rendered on the CLI terminal.

---

## 🏗️ Node Workflow Architecture

The application defines a sequential state graph workflow using `StateGraph`:

```mermaid
graph TD
    A[Start: Ticker + Assumptions] --> B[fetch_data_node]
    B -->|Fetch yfinance Metrics| C[quantitative_node]
    C -->|Run Modified Graham Calculation & senior LLM Critique| D[lead_analyst_node]
    D -->|Format Structured JSON Valuation Output| E[END]
```

1.  **`fetch_data_node`**: Fetches key real-time financial metrics (EPS, P/E, PBV, Dividend Yield, Current Price) using yfinance.
2.  **`quantitative_node`**: Uses a senior quantitative analyst LLM agent to review variables, calculate intrinsic values dynamically, and verify if the analyst's custom growth rate is realistic compared to actual profit profiles.
3.  **`lead_analyst_node`**: Enforces a strict Pydantic JSON structure to deliver a clear final valuation status (`Undervalued` / `Overvalued` / `Fair`) and exactly 3 major key drivers of the valuation.

---

## 🛠️ Installation & Setup

### 1. Clone & Prepare Folder
```bash
git clone <your-repository-url>
cd stockanalytics-agent
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your OpenAI API Key:
```bash
cp .env.example .env
```
Inside `.env`:
```env
OPENAI_API_KEY=your-actual-api-key-here
```

### 3. Install Dependencies
Run python pip directly to install all requirements (highly robust for Windows environment):
```bash
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## 🚀 Usage

### 📊 Mode 1: Single Stock CLI Analysis
Run a deep-dive analysis on a single stock ticker (e.g., `BBCA.JK` or `AAPL`). You will be prompted to enter customized assumptions or select default conservative values:
```bash
.venv\Scripts\python.exe main.py BBCA.JK
```

### ⚡ Mode 2: Async Parallel Batch Screening & Reporting
Screen multiple stocks concurrently (e.g., `BBCA.JK, BMRI.JK, ASII.JK, TLKM.JK, ICBP.JK`) and export a professional Excel sheet:
```bash
.venv\Scripts\python.exe batch_processor.py
```
*   Presents a beautifully formatted summary table inside your terminal.
*   Creates a dynamic multi-sheet Excel spreadsheet: **`screener_report.xlsx`** inside your project directory.

---

## 📄 License
This project is licensed under the MIT License - see the LICENSE file for details.
