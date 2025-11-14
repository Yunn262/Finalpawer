# app.py
import os
import time
import streamlit as st
import ccxt
import pandas as pd
import numpy as np
import requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

BINANCE_KEY = os.getenv("BINANCE_KEY")
BINANCE_SECRET = os.getenv("BINANCE_SECRET")
ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY")  # opcional para forex

st.set_page_config(layout="wide", page_title="Bot Radar")

# ------- helpers ----------
def fetch_binance_ohlcv(symbol, timeframe='5m', limit=200):
    exchange = ccxt.binance({
        'apiKey': BINANCE_KEY,
        'secret': BINANCE_SECRET,
        'enableRateLimit': True,
    })
    bars = exchange.fetch_ohlcv(symbol.replace('/', ''), timeframe=timeframe, limit=limit)
    df = pd.DataFrame(bars, columns=['ts','open','high','low','close','volume'])
    df['ts'] = pd.to_datetime(df['ts'], unit='ms')
    df.set_index('ts', inplace=True)
    return df

def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def rsi(series, period=14):
    delta = series.diff()
    up = delta.clip(lower=0)
    down = -1 * delta.clip(upper=0)
    ma_up = up.rolling(window=period).mean()
    ma_down = down.rolling(window=period).mean()
    rs = ma_up / (ma_down + 1e-9)
    return 100 - (100 / (1 + rs))

def score_signal(df):
    # simple scoring
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    score = 0
    details = []
    # EMA crossover
    if latest['ema9'] > latest['ema21']:
        score += 50
        details.append("EMA9>EMA21")
    else:
        details.append("EMA9<EMA21")
    # RSI
    if 30 < latest['rsi'] < 65:
        score += 30
        details.append(f"RSI_ok:{latest['rsi']:.1f}")
    else:
        details.append(f"RSI_out:{latest['rsi']:.1f}")
    # volume
    if latest['volume'] > df['volume'].rolling(20).mean().iloc[-1] * 1.2:
        score += 20
        details.append("Volume_up")
    else:
        details.append("Vol_normal")
    # derive label
    label = "ESPERE"
    if score >= 75:
        label = "SUBIR" if latest['ema9'] > latest['ema21'] else "DESCER"
    elif score >= 45:
        label = "POTENCIAL"
    return label, int(score), details

# ------- UI ----------
st.title("Radar Bot - Sinais (Teste)")
col1, col2 = st.columns([1,2])

with col1:
    asset = st.selectbox("Ativo", ["BTC/USDT", "ETH/USDT", "BNB/USDT"])
    timeframe = st.selectbox("Timeframe", ["1m","3m","5m","15m"], index=2)
    conf_min = st.slider("Nível mínimo de confiança (%)", 50, 100, 75)
    auto_refresh = st.checkbox("Atualizar automaticamente", value=True)
    interval = st.number_input("Intervalo (s)", value=60, min_value=10)

with col2:
    st.write("Gráfico e sinal")
    placeholder = st.empty()

# ------- main loop (single run or auto) ----------
def run_once():
    try:
        df = fetch_binance_ohlcv(asset, timeframe=timeframe, limit=200)
    except Exception as e:
        st.error(f"Erro ao buscar dados: {e}")
        return
    df['ema9'] = ema(df['close'], 9)
    df['ema21'] = ema(df['close'], 21)
    df['rsi'] = rsi(df['close'], 14)

    label, conf, details = score_signal(df)

    with placeholder.container():
        st.write(f"Última candle: {df.index[-1]}  |  Sinal: **{label}**  |  Confiança: **{conf}%**")
        st.write("Regras ativas: EMA9/EMA21 + RSI + Volume")
        st.write("Detalhes:", ", ".join(details))
        st.line_chart(df[['close','ema9','ema21']])

    # se confiança >= conf_min, mostrar alerta
    if conf >= conf_min:
        st.success(f"ALERTA: {label} — Confiança {conf}%")

# loop
if auto_refresh:
    while True:
        run_once()
        time.sleep(interval)
        # avoid infinite spinning in Streamlit local dev - Streamlit will handle
else:
    run_once()
