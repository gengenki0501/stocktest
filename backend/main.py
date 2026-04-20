from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import yfinance as yf
import pandas as pd
import ta
import time
import threading
from typing import List, Dict

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Cache
CACHE = {
    "last_updated": 0,
    "data": [],
    "status": "loading" # loading, ready, error
}

MANUAL_TICKERS = [
    # Growth 250 & JPX Mid Small
    "4384.T", "4478.T", "3994.T", "4483.T", "4308.T", 
    "4475.T", "4194.T", "2160.T", "4563.T", "6027.T", 
    "4443.T", "3923.T", "4393.T", "4488.T", "6095.T", 
    "4880.T", "4071.T", "7342.T", "4180.T", "5032.T",
    "3765.T", "2127.T", "2492.T", "3632.T", "3902.T",
    "6035.T", "3962.T", "4432.T", "4449.T", "4477.T"
]

def fetch_all_tickers():
    try:
        # Download listed companies from JPX
        url = 'https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xls'
        df_jpx = pd.read_excel(url)
        growth_df = df_jpx[df_jpx['市場・商品区分'] == 'グロース（内国株式）']
        
        tickers_dict = {}
        for _, row in growth_df.iterrows():
            code = str(row['コード']) + ".T"
            tickers_dict[code] = row['銘柄名']
            
        for t in MANUAL_TICKERS:
            if t not in tickers_dict:
                tickers_dict[t] = t
                
        return tickers_dict
    except Exception as e:
        print(f"Error fetching JPX list: {e}")
        return {t: t for t in MANUAL_TICKERS}

def update_cache():
    CACHE["status"] = "loading"
    try:
        tickers_dict = fetch_all_tickers()
        tickers_list = list(tickers_dict.keys())
        
        print(f"Downloading {len(tickers_list)} tickers...")
        # auto_adjust=False is recommended for yf.download to keep raw Close and Adj Close
        data = yf.download(tickers_list, period="3mo", group_by="ticker", auto_adjust=False, threads=True)
        
        results = []
        
        for ticker in tickers_list:
            try:
                if len(tickers_list) > 1:
                    if ticker not in data.columns.get_level_values(0):
                        continue
                    df = data[ticker].copy()
                else:
                    df = data.copy()
                    
                df = df.dropna(subset=['Close'])
                if df.empty or len(df) < 30:
                    continue
                    
                current_price = df['Close'].iloc[-1]
                
                rsi = ta.momentum.RSIIndicator(close=df['Close'], window=14).rsi().iloc[-1]
                macd = ta.trend.MACD(close=df['Close'])
                macd_line = macd.macd().iloc[-1]
                macd_signal = macd.macd_signal().iloc[-1]
                macd_hist = macd.macd_diff().iloc[-1]
                sma20 = ta.trend.SMAIndicator(close=df['Close'], window=20).sma_indicator().iloc[-1]
                bb = ta.volatility.BollingerBands(close=df['Close'], window=20, window_dev=2)
                bb_lower = bb.bollinger_lband().iloc[-1]
                
                avg_volume_20 = df['Volume'].rolling(window=20).mean().iloc[-1] if 'Volume' in df.columns else 1
                current_volume = df['Volume'].iloc[-1] if 'Volume' in df.columns else 0

                rsi = rsi if pd.notna(rsi) else 50
                macd_line = macd_line if pd.notna(macd_line) else 0
                macd_signal = macd_signal if pd.notna(macd_signal) else 0
                macd_hist = macd_hist if pd.notna(macd_hist) else 0
                sma20 = sma20 if pd.notna(sma20) else current_price
                bb_lower = bb_lower if pd.notna(bb_lower) else 0
                avg_volume_20 = avg_volume_20 if pd.notna(avg_volume_20) else 1
                current_volume = current_volume if pd.notna(current_volume) else 0

                score = 0
                reasons = []
                
                if rsi < 30:
                    score += 3
                    reasons.append(f"RSIが売られすぎ水準 ({rsi:.1f})")
                elif rsi < 40:
                    score += 1
                    reasons.append(f"RSIがやや低い ({rsi:.1f})")
                    
                if macd_line > macd_signal and macd_hist > 0:
                    score += 2
                    reasons.append("MACDがゴールデンクロス/上昇トレンド")
                    
                if current_price > sma20:
                    score += 1
                    reasons.append("株価が20日移動平均線を上回る")
                elif current_price < sma20 and (sma20 - current_price) / sma20 > 0.1:
                    score += 2
                    reasons.append("20日移動平均線からの下方乖離が大きい（反発期待）")
                    
                if current_price < bb_lower:
                    score += 2
                    reasons.append("ボリンジャーバンドの-2σを下回る（強い反発サイン）")
                    
                if current_volume > avg_volume_20 * 1.5:
                    score += 1
                    reasons.append("出来高が平均の1.5倍以上（注目度上昇）")
                    
                if score == 0:
                    reasons = ["現在の相場において特筆すべき強い買いシグナルはありません"]
                    
                results.append({
                    "ticker": ticker,
                    "name": tickers_dict.get(ticker, ticker),
                    "price": round(current_price, 1) if pd.notna(current_price) else 0,
                    "score": score,
                    "reasons": reasons,
                    "rsi": round(rsi, 1) if pd.notna(rsi) else 0
                })
            except Exception as e:
                pass
                
        results.sort(key=lambda x: x["score"], reverse=True)
        # Top 20 for UI
        CACHE["data"] = results[:20]
        CACHE["last_updated"] = time.time()
        CACHE["status"] = "ready"
        print("Cache updated successfully.")
        
    except Exception as e:
        print(f"Error updating cache: {e}")
        CACHE["status"] = "error"

@app.on_event("startup")
def startup_event():
    threading.Thread(target=update_cache).start()

@app.get("/api/recommendations")
def get_recommendations(background_tasks: BackgroundTasks):
    if time.time() - CACHE["last_updated"] > 3600 and CACHE["status"] != "loading":
        background_tasks.add_task(update_cache)
        
    if CACHE["status"] == "loading" and not CACHE["data"]:
        return {"status": "loading", "message": "全銘柄のデータを取得・分析中です。数十秒かかります..."}
        
    return {"status": "success", "data": CACHE["data"]}

# Mount static files at root
app.mount("/", StaticFiles(directory="static", html=True), name="static")
