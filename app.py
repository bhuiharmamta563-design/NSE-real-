"""
Veer Zone Pro: Indices + Stocks (single file: app.py)

Install : pip install -r requirements.txt   (streamlit pandas numpy requests python-dotenv)
          upstox_feed.py isi folder mein app.py ke saath rakhein (FeedClient, change_pct)
Run     : streamlit run app.py

Secrets / .env keys:
  UPSTOX_ACCESS_TOKEN = "..."   (required, roz naya token)
  GEMINI_API_KEY      = "..."   (optional, FREE AI - aistudio.google.com)
  ANTHROPIC_API_KEY   = "..."   (optional, paid AI)
  GEMINI_MODEL        = "..."   (optional, default gemini-flash-latest)
  TELEGRAM_BOT_TOKEN  = "..."   (alert ke liye, @BotFather se)
  TELEGRAM_CHAT_ID    = "..."   (alert ke liye, aapka chat id)
"""
import collections
import hashlib
import json
import logging
import math
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from upstox_feed import FeedClient, change_pct
from dotenv import load_dotenv


def today_ist():
    """Aaj ki date India (IST) mein. date.today() server ke samay (Streamlit Cloud = UTC) par chalta hai,
    isliye raat 12 se subah 5:30 (IST) ke beech ek din peeche ki date aati thi."""
    return pd.Timestamp.now(tz="Asia/Kolkata").date()


# Chhupi galtiyan: pehle 'except: pass' mein gayab ho jati thi. Ab yahan jama hoti hain, sidebar mein dikhti hain.
_VLOG = logging.getLogger("veerzone")
if not hasattr(_VLOG, "veer_buf"):                 # logger poore process mein ek hi hota hai, isliye rerun ke beech bhi bacha rehta hai
    _VLOG.veer_buf = collections.deque(maxlen=40)


def _dbg(where, err):
    """Dabi hui galti note karo (thread se bhi chalta hai, st.session_state nahi chhoota). Wahi galti baar-baar aaye to ginti badhti hai."""
    try:
        t, msg = pd.Timestamp.now(tz="Asia/Kolkata").strftime("%H:%M:%S"), f"{type(err).__name__}: {str(err)[:120]}"
        buf = _VLOG.veer_buf
        if buf and buf[-1][1] == where and buf[-1][2] == msg:
            buf[-1][0], buf[-1][3] = t, buf[-1][3] + 1
        else:
            buf.append([t, where, msg, 1])
    except Exception:                                  # log khud kabhi crash na kare (khud ko dobara bulane se recursion hoga)
        pass


CHART_GAP = 0.10          # zone chart ke upar/niche khali jagah (candle range ka hissa); sidebar slider se badalta hai


st.set_page_config(page_title="Veer Zone Pro", layout="wide")

load_dotenv()
try:
    ACCESS_TOKEN = st.secrets["UPSTOX_ACCESS_TOKEN"]
except Exception:
    ACCESS_TOKEN = os.getenv("UPSTOX_ACCESS_TOKEN")

if not ACCESS_TOKEN:
    st.error("⚠️ Access Token nahi mila! Kripya Streamlit Secrets ya .env file check karein.")
    st.stop()

HEADERS = {
    "Accept": "application/json",
    "Authorization": f"Bearer {ACCESS_TOKEN}",
}

# ---------------- Instrument selection (Index / Stock) ----------------
INDEXES = {
    "Nifty 50": "NSE_INDEX|Nifty 50",
    "Bank Nifty": "NSE_INDEX|Nifty Bank",
    "Fin Nifty": "NSE_INDEX|Nifty Fin Service",
    "Midcap Nifty": "NSE_INDEX|NIFTY MID SELECT",
    "Nifty Next 50": "NSE_INDEX|Nifty Next 50",
    "Sensex": "BSE_INDEX|SENSEX",
    "Bankex": "BSE_INDEX|BANKEX",
}
STOCKS = [
    "RELIANCE", "TATAPOWER", "TATASTEEL", "TMPV", "HDFCBANK", "ICICIBANK", "SBIN", "INFY", "TCS",
    "AXISBANK", "KOTAKBANK", "ITC", "LT", "BHARTIARTL", "MARUTI", "BAJFINANCE", "ADANIENT", "ADANIPORTS",
    "WIPRO", "HINDUNILVR", "SUNPHARMA", "M&M", "ONGC", "COALINDIA", "VEDL", "JSWSTEEL", "HINDALCO",
    "NTPC", "POWERGRID", "BANKBARODA", "PNB", "TITAN", "DLF", "HCLTECH", "TECHM", "INDUSINDBK",
]
OTHER_STOCK = "✍️ Doosra stock (khud likhein)"


def enc(key):
    return quote(key, safe="")


def resolve_stock(symbol):
    """Stock symbol -> Upstox instrument_key (Instrument Search API), session mein yaad rakhta hai."""
    cache = st.session_state.setdefault("stock_keys", {})
    if symbol in cache:
        return cache[symbol]
    try:
        r = requests.get(
            "https://api.upstox.com/v2/instruments/search",
            headers=HEADERS,
            params={"query": symbol, "exchanges": "NSE", "segments": "EQ", "records": 10},
            timeout=20,
        ).json()
        items = [i for i in r.get("data", []) if i.get("instrument_type") == "EQ"]
        exact = [i for i in items if str(i.get("trading_symbol", "")).upper() == symbol.upper()]
        hit = (exact or items or [None])[0]
        if hit:
            cache[symbol] = hit["instrument_key"]
            return cache[symbol]
    except Exception as _hx:
        _dbg("resolve_stock", _hx)
    return None


PAGE_DARK = "<style>.stApp{background:#0e1117;color:#e5e7eb}[data-testid=stSidebar]{background:#161b22}</style>"
PAGE_LIGHT = """<style>
.stApp, [data-testid=stHeader], [data-testid=stAppViewContainer] {background:#ffffff !important;}
.stApp, .stApp p, .stApp span, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp li, .stApp div {color:#111111;}
[data-testid=stSidebar] {background:#f3f4f6 !important;}
[data-testid=stSidebar] *, [data-testid=stSidebar] label, [data-testid=stSidebar] p {color:#111111 !important;}
[data-baseweb=select] > div, [data-baseweb=input], [data-baseweb=input] input, [data-testid=stNumberInput] input {background:#ffffff !important;color:#111111 !important;border-color:#d1d5db !important;}
[data-testid=stSelectbox] div, [data-testid=stSelectbox] span, [data-testid=stSelectbox] input, [data-testid=stSelectbox] [data-baseweb=select] div {background-color:#ffffff !important;color:#111111 !important;}
[data-testid=stTimeInput] input, [data-testid=stTimeInput] [data-baseweb=input], [data-testid=stTimeInput] [data-baseweb=input] div {background:#ffffff !important;color:#111111 !important;}
[data-testid=stTimeInput] *, [data-testid=stTimeInput] input {background-color:#ffffff !important;color:#111111 !important;border-color:#d1d5db !important;}
[data-testid=stSelectbox] svg, [data-testid=stTimeInput] svg {fill:#111111 !important;}
[data-testid=stNumberInput] button, [data-testid=stNumberInput] button div {background:#ffffff !important;color:#111111 !important;border-color:#d1d5db !important;}
[data-testid=stNumberInput] button svg {fill:#111111 !important;color:#111111 !important;}
[data-testid=stTextInput] input, [data-testid=stTextInput] [data-baseweb=base-input], [data-testid=stTextInput] [data-baseweb=base-input] div {background:#ffffff !important;color:#111111 !important;border-color:#d1d5db !important;}
[data-testid=stTextInput] input::placeholder {color:#6b7280 !important;}
[data-testid=stAlert], [data-testid=stAlertContainer] {background:#fffbeb !important;}
[data-testid=stAlert] *, [data-testid=stAlertContainer] * {color:#111111 !important;}
[data-testid=stHeader], [data-testid=stToolbar] {background:#ffffff !important;}
[data-testid=stToolbar] *, [data-testid=stHeader] * {color:#111111 !important;}
[data-testid=stToolbar] svg, [data-testid=stHeader] svg {fill:#111111 !important;stroke:#111111 !important;}
[data-testid=stButton] button, [data-testid=stBaseButton-secondary] {background:#ffffff !important;color:#111111 !important;border:1px solid #d1d5db !important;}
[data-testid=stButton] button:hover {border-color:#2563eb !important;color:#2563eb !important;}
[data-baseweb=popover] ul, [data-baseweb=menu], [data-baseweb=popover] li {background:#ffffff !important;color:#111111 !important;}
[data-testid=stTickBarMin], [data-testid=stTickBarMax], [data-testid=stTickBar] {color:#374151 !important;}
[data-testid=stRadio] label div p, [data-testid=stCheckbox] label p {color:#111111 !important;}
</style>"""
theme_pick = st.sidebar.radio("Theme", ["🌙 Dark", "🌆 Dim", "🌤️ Soft", "☀️ Light"], horizontal=True, index=2)
st.session_state["theme_dark"] = theme_pick.startswith(("🌙", "🌆"))
brightness = st.sidebar.slider("🔆 Roshni kam / zyada (%)", 0, 100, 100, 5)
BRIGHT_CSS = ("<style>.stApp::before {content:''; position:fixed; inset:0; pointer-events:none; z-index:1000001;transform:translateZ(0);will-change:transform;"
              f"background:rgba(0,0,0,{(100 - brightness) * 0.009:.3f});}}</style>")
# Dim = Dark se thoda halka, Soft = Light se kam chamak: poore screen par ek patli rang ki parat (click par asar nahi)
_tint = {"🌆 Dim": ("#121927", "screen"), "🌤️ Soft": ("#d8c9a3", "multiply")}.get(theme_pick)
THEME_TINT = ("<style>.stApp::after {content:''; position:fixed; inset:0; pointer-events:none; z-index:1000000;transform:translateZ(0);will-change:transform;"
              f"background:{_tint[0]}; mix-blend-mode:{_tint[1]};}}</style>") if _tint else ""
SIDEBAR_FIX = """<style>
[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stSidebarHeader"] button, [data-testid="stSidebarHeader"] {
  display: flex !important; visibility: visible !important; opacity: 1 !important; z-index: 999999 !important;
}
[data-testid="stHeader"] {display: flex !important; visibility: visible !important;}
.block-container, [data-testid="stMainBlockContainer"] {padding-left: 0.25rem !important; padding-right: 0.25rem !important; max-width: 100% !important;}
</style>"""
INPUT_CSS_LIGHT = """<style>
html, body, textarea, input {color-scheme: light;}
[data-testid="stTextArea"] textarea, [data-testid="stTextArea"] div[data-baseweb="textarea"],
[data-testid="stTextArea"] div[data-baseweb="base-input"], textarea {background:#ffffff !important;color:#111827 !important;-webkit-text-fill-color:#111827 !important;}
div[data-baseweb="popover"] ul, div[data-baseweb="popover"] div[role="listbox"], ul[role="listbox"],
div[data-baseweb="popover"] li, li[role="option"], div[role="option"] {background:#ffffff !important;color:#111827 !important;}
li[role="option"]:hover, li[role="option"][aria-selected="true"] {background:#f1f5f9 !important;}
</style>"""
INPUT_CSS_DARK = """<style>
html, body, textarea, input {color-scheme: dark;}
[data-testid="stTextArea"] textarea, [data-testid="stTextArea"] div[data-baseweb="textarea"],
[data-testid="stTextArea"] div[data-baseweb="base-input"], textarea {background:#0f172a !important;color:#e5e7eb !important;-webkit-text-fill-color:#e5e7eb !important;}
div[data-baseweb="popover"] ul, div[data-baseweb="popover"] div[role="listbox"], ul[role="listbox"],
div[data-baseweb="popover"] li, li[role="option"], div[role="option"] {background:#0f172a !important;color:#e5e7eb !important;}
li[role="option"]:hover, li[role="option"][aria-selected="true"] {background:#1e293b !important;}
</style>"""
st.markdown((PAGE_DARK if st.session_state["theme_dark"] else PAGE_LIGHT) + SIDEBAR_FIX
            + (INPUT_CSS_DARK if st.session_state["theme_dark"] else INPUT_CSS_LIGHT) + THEME_TINT + BRIGHT_CSS, unsafe_allow_html=True)
st.sidebar.header("Instrument")
kind = st.sidebar.radio("Type", ["Index", "Stock"], horizontal=True)
if kind == "Index":
    inst_name = st.sidebar.selectbox("Index", list(INDEXES))
    inst_key = INDEXES[inst_name]
else:
    pick = st.sidebar.selectbox("Popular stock", STOCKS + [OTHER_STOCK])
    sym = st.sidebar.text_input("Stock symbol (jaise ITC, DLF)").strip().upper() if pick == OTHER_STOCK else pick
    if not sym:
        st.info("Sidebar mein stock ka symbol likhein (jaise ITC, DLF).")
        st.stop()
    inst_key = resolve_stock(sym)
    if not inst_key:
        st.error(f"'{sym}' ka instrument key nahi mila. Symbol sahi likhein ya Access Token check karein.")
        st.stop()
    inst_name = sym

TITLE_THEMES = {   # naam: (disha, gradient, kinara, parat1, parat2, parat3, glow)
    "Sunehra (gold)":          ("180deg", "#fffbd0 0%,#fde047 24%,#f59e0b 48%,#b45309 52%,#f59e0b 72%,#fde68a 100%", "#451a03", "#92400e", "#78350f", "#451a03", "rgba(251,191,36,.55)"),
    "Neela-baingani-gulabi":   ("90deg",  "#2563eb 0%,#7c3aed 50%,#db2777 100%", "#1e1b4b", "#1e1b4b", "#1e1b4b", "#1e1b4b", "rgba(124,58,237,.35)"),
    "Chrome silver (chandi)":  ("180deg", "#ffffff 0%,#e5e7eb 24%,#9ca3af 48%,#4b5563 52%,#9ca3af 72%,#f3f4f6 100%", "#111827", "#374151", "#1f2937", "#111827", "rgba(203,213,225,.55)"),
    "Neon cyan (aasmani)":     ("180deg", "#ecfeff 0%,#67e8f9 24%,#06b6d4 48%,#0e7490 52%,#06b6d4 72%,#a5f3fc 100%", "#082f49", "#155e75", "#164e63", "#083344", "rgba(34,211,238,.65)"),
    "Fire red (aag jaisa)":    ("180deg", "#fee2e2 0%,#f87171 24%,#ef4444 48%,#991b1b 52%,#ef4444 72%,#fca5a5 100%", "#450a0a", "#991b1b", "#7f1d1d", "#450a0a", "rgba(248,113,113,.6)"),
    "Emerald green (hara)":    ("180deg", "#d1fae5 0%,#6ee7b7 24%,#10b981 48%,#047857 52%,#10b981 72%,#a7f3d0 100%", "#022c22", "#065f46", "#064e3b", "#022c22", "rgba(52,211,153,.6)"),
    "Royal purple (jaamuni)":  ("180deg", "#fae8ff 0%,#e879f9 24%,#a855f7 48%,#6b21a8 52%,#a855f7 72%,#f0abfc 100%", "#3b0764", "#7e22ce", "#581c87", "#3b0764", "rgba(192,132,252,.6)"),
    "Rose gold (gulabi-sunehra)": ("180deg", "#fff1f2 0%,#fecdd3 24%,#fb7185 48%,#9f1239 52%,#fb7185 72%,#fda4af 100%", "#4c0519", "#9f1239", "#881337", "#4c0519", "rgba(251,113,133,.6)"),
    "Electric blue (gehra neela)": ("180deg", "#dbeafe 0%,#60a5fa 24%,#2563eb 48%,#1e3a8a 52%,#2563eb 72%,#93c5fd 100%", "#172554", "#1d4ed8", "#1e3a8a", "#172554", "rgba(59,130,246,.65)"),
    "Sunset (narangi se gulabi)": ("90deg", "#fde047 0%,#fb923c 35%,#f43f5e 70%,#c026d3 100%", "#450a0a", "#9a3412", "#7c2d12", "#431407", "rgba(251,146,60,.55)"),
    "Neon lime (hara-peela)":  ("180deg", "#f7fee7 0%,#bef264 24%,#84cc16 48%,#3f6212 52%,#84cc16 72%,#d9f99d 100%", "#1a2e05", "#4d7c0f", "#365314", "#1a2e05", "rgba(163,230,53,.65)"),
    "Rainbow (saat rang)":     ("90deg",  "#ef4444 0%,#f59e0b 20%,#eab308 35%,#22c55e 52%,#06b6d4 68%,#3b82f6 82%,#a855f7 100%", "#111827", "#374151", "#1f2937", "#111827", "rgba(255,255,255,.35)"),
}
TITLE_FONTS = {    # naam: (CSS font-family, Google Fonts naam, size, weight)
    "Normal (Streamlit)":       (None, None, None, 900),
    "Orbitron (techno)":        ("'Orbitron',sans-serif", "Orbitron:wght@900", "1.9rem", 900),
    "Russo One (mazboot)":      ("'Russo One',sans-serif", "Russo+One", "2.4rem", 400),
    "Bebas Neue (lamba)":       ("'Bebas Neue',sans-serif", "Bebas+Neue", "3.2rem", 400),
    "Cinzel (shahi)":           ("'Cinzel',serif", "Cinzel:wght@900", "2.1rem", 900),
    "Audiowide (modern)":       ("'Audiowide',sans-serif", "Audiowide", "2rem", 400),
}
def title_css(theme_name, font_name):
    d, g, o, e1, e2, e3, gl = TITLE_THEMES[theme_name]
    fam, gf, size, wt = TITLE_FONTS[font_name]
    imp = f"@import url('https://fonts.googleapis.com/css2?family={gf}&display=swap');" if gf else ""
    font = (f"font-family:{fam};font-size:{size};" if fam else "") + f"font-weight:{wt};"
    return (imp + ".stApp h1{width:fit-content;max-width:100%;letter-spacing:1px;" + font
            + f"background-image:linear-gradient({d},{g});-webkit-background-clip:text;background-clip:text;"
              f"-webkit-text-fill-color:transparent;color:transparent;"
              f"filter:drop-shadow(1px 0 0 {o}) drop-shadow(-1px 0 0 {o}) drop-shadow(0 -1px 0 {o}) drop-shadow(0 2px 0 {e1}) "
              f"drop-shadow(0 4px 0 {e2}) drop-shadow(0 6px 0 {e3}) drop-shadow(0 0 12px {gl}) drop-shadow(0 14px 10px rgba(0,0,0,.4));}}")


STATIC_3D_CSS = """
    .stApp h1 *{-webkit-text-fill-color:transparent;}
    .stApp h1,.v3d,div[data-testid="stAlert"]{position:relative;z-index:1;}
    div[data-testid="stAlert"]{border-radius:14px;margin-bottom:10px;
        box-shadow:inset 0 2px 0 rgba(255,255,255,.55),inset 0 -3px 0 rgba(0,0,0,.12),0 5px 0 rgba(0,0,0,.14),0 9px 14px rgba(0,0,0,.20);}
    .v3d{background-image:linear-gradient(180deg,rgba(255,255,255,.7),transparent 45%) !important;border-radius:14px !important;margin-bottom:10px !important;
        box-shadow:inset 0 2px 0 rgba(255,255,255,.8),inset 0 -4px 0 rgba(0,0,0,.12),0 6px 0 #fdba74,0 10px 16px rgba(0,0,0,.25) !important;}
    .v3d table{border-collapse:separate !important;border-spacing:0 4px !important;}
    .v3d td,.v3d th{background:#fff;box-shadow:inset 0 2px 0 rgba(255,255,255,.9),inset 0 -2px 0 rgba(0,0,0,.12),0 2px 3px rgba(0,0,0,.15);}
    .v3d th{background:#ffedd5;}
    .v3d tr>*:first-child{border-radius:8px 0 0 8px;} .v3d tr>*:last-child{border-radius:0 8px 8px 0;}
    [data-testid="stMarkdownContainer"] > div[style*="border-radius"],[data-testid="stMarkdownContainer"] > div > div[style*="border-radius"]{
        box-shadow:inset 0 2px 0 rgba(255,255,255,.55),inset 0 -3px 0 rgba(0,0,0,.12),0 4px 0 rgba(0,0,0,.16),0 9px 14px rgba(0,0,0,.22) !important;}
    [data-testid="stExpander"] details{border-radius:12px;box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 4px 0 rgba(0,0,0,.15),0 8px 12px rgba(0,0,0,.2);}
    [data-testid="stButton"] button,[data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]{
        box-shadow:inset 0 2px 0 rgba(255,255,255,.55),inset 0 -2px 0 rgba(0,0,0,.18),0 3px 0 rgba(0,0,0,.35),0 6px 8px rgba(0,0,0,.22) !important;}
    [data-testid="stButton"] button:active{transform:translateY(2px);}
    [data-testid="stMetric"]{border-radius:12px;padding:6px 10px;box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 4px 0 rgba(0,0,0,.14),0 8px 12px rgba(0,0,0,.2);}
    .stApp h2,.stApp h3{text-shadow:0 1px 0 rgba(255,255,255,.8),0 2px 0 rgba(0,0,0,.22),0 4px 4px rgba(0,0,0,.22);}
    [data-testid="stCaptionContainer"]{text-shadow:0 1px 0 rgba(255,255,255,.7);}
    """

# ---- TITLE ka rang + upar 3D candle: st.title se PEHLE lagta hai, taaki app khulte hi (data aane se pehle) dikhe ----
_k_chain = st.session_state.get("k_chain_3d", True)
if _k_chain:
    st.markdown("<style>" + STATIC_3D_CSS + "</style>", unsafe_allow_html=True)

import html as _html
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@900&display=swap');
.vz-title{display:flex;align-items:center;gap:10px;margin:0 0 6px 0;padding:6px 0 4px 0;}
.vz-cube{flex:none;width:30px;height:36px;border-radius:5px;
  background:linear-gradient(145deg,#fb923c,#ea580c 55%,#9a3412);
  box-shadow:inset 2px 2px 0 rgba(255,255,255,.35),inset -3px -3px 0 rgba(0,0,0,.35),3px 4px 0 #7c2d12,4px 9px 10px rgba(0,0,0,.4);}
.vz-txt{font-family:'Cinzel',Georgia,'Times New Roman',serif;font-variant:small-caps;font-weight:900;
  font-size:clamp(1.5rem,7vw,2.4rem);letter-spacing:1px;line-height:1.1;white-space:nowrap;
  filter:drop-shadow(1px 0 0 #1f1300) drop-shadow(-1px 0 0 #1f1300) drop-shadow(0 -1px 0 #1f1300)
         drop-shadow(0 2px 0 #4a3510) drop-shadow(0 4px 0 #3a2a0c) drop-shadow(0 12px 8px rgba(0,0,0,.4));}
.vz-a,.vz-b{-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;color:transparent;}
.vz-a{background-image:linear-gradient(180deg,#fffbd0 0%,#fde047 24%,#f59e0b 48%,#b45309 52%,#f59e0b 72%,#fde68a 100%);}
.vz-b{background-image:linear-gradient(180deg,#dbeafe 0%,#60a5fa 24%,#2563eb 48%,#1e3a8a 52%,#2563eb 72%,#93c5fd 100%);}
.vz-dot{color:#111;-webkit-text-fill-color:#111;}
</style>
<div class="vz-title"><div class="vz-cube"></div><div class="vz-txt"><span class="vz-a">Veer Zone Pro</span> <span class="vz-dot">·</span> <span class="vz-b">""" + _html.escape(str(inst_name)) + """</span></div></div>""", unsafe_allow_html=True)
st.caption("Live Option Chain & Zone Analytics")
_top_l, _top_r = st.columns([1, 2.2], gap="small")
_banner_slot = _top_l.container()   # Nifty LIVE banner yahin dikhega (fragment niche define hone ke baad bharta hai)
_vix_slot = _top_r.empty()          # India VIX range ka box Nifty LIVE ke side mein


# ---------------- Expiry dates (auto) ----------------
def nifty_fallback_expiries(n=6):
    """API na chale to Nifty ki weekly expiry (har Mangalwar) khud nikalo. Holiday shift ka check nahi."""
    out, d = [], today_ist()
    while len(out) < n:
        if d.weekday() == 1:          # 1 = Tuesday
            out.append(str(d))
        d += timedelta(days=1)
    return out


@st.cache_data(ttl=300, show_spinner=False)
def fetch_expiries(inst_key):
    """Expiry list (5 minute cache). Failure par exception: cache mein nahi jata, agli run mein dobara try hota hai."""
    url = f"https://api.upstox.com/v2/option/contract?instrument_key={enc(inst_key)}"
    last_msg = "koi jawab nahi"
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            try:
                data = resp.json()
            except Exception:
                data = {}
            if data.get("status") == "success":
                exp = sorted({i["expiry"] for i in data.get("data", []) if i.get("expiry")})
                out = [e for e in exp if e >= str(today_ist())]
                if out:
                    return out
                last_msg = "is instrument ki expiry list khali aayi"
                break
            errs = data.get("errors") or []
            msg = data.get("message") or (errs[0].get("message") if errs and isinstance(errs[0], dict) else None)
            last_msg = f"HTTP {resp.status_code}: {msg or 'unknown'}"
            if resp.status_code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:
            last_msg = f"exception: {str(e)[:150]}"
        time.sleep(1.5)
    raise RuntimeError(last_msg)


try:
    expiry_options = fetch_expiries(inst_key)
    st.session_state["expiry_err"] = None
except Exception as _e:
    expiry_options = []
    st.session_state["expiry_err"] = str(_e)[:200]
    if inst_key == "NSE_INDEX|Nifty 50":
        expiry_options = nifty_fallback_expiries()
        st.warning(f"⚠️ Upstox se Nifty ki expiry list nahi aayi ({st.session_state['expiry_err']}). "
                   "Abhi Mangalwar wali weekly expiry khud nikaal kar dikha raha hoon (holiday par date badal sakti hai). "
                   "Pehle Access Token check karein, wo roz naya chahiye.")
if not expiry_options:
    st.error(f"⚠️ {inst_name} ki expiry dates load nahi hui! Access Token check karein, ya is instrument ke F&O options na hon (ya symbol badal gaya ho, jaise Tata Motors ab TMPV/TMCV). Upstox ka jawab: {st.session_state.get('expiry_err') or '—'}")
    st.stop()

st.sidebar.header("Settings")
expiry_date = st.sidebar.selectbox("Select Expiry Date", expiry_options)
n_strikes = st.sidebar.slider("ATM ke upar/niche strikes", 5, 30, 10)
show_summary = st.sidebar.checkbox("Strike ke baad PCR / Zone dikhao", value=False)
def last_trading_days(n=5):
    """Aaj se shuru karke pichhle n weekdays (holidays ka check nahi)."""
    out, d = [], today_ist()
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


chart_day = today_ist()   # historical ab nahi; hamesha aaj ka data
st.session_state.setdefault("past_t", dt_time(11, 0))   # pichhli date ka replay samay (page ke buttons se badalta hai)
zone_pts = {"supply": 0.0, "demand": 0.0}   # zone ki chaudai: auto (spot ka 0.06%)
show_vol_zones = st.sidebar.checkbox("📊 Volume zones chart par dikhao", value=True)
show_oi_zones = st.sidebar.checkbox("📈 OI zones chart par dikhao", value=True)
show_vi = st.sidebar.checkbox("🎯 Volume + IV Level (chart par)", value=True)
vi_mode = st.sidebar.radio("Level ki doori", ["Fixed (20-40 / 60-80)", "IV ke hisaab se"], index=0)
chart_gap_pct = st.sidebar.slider("📐 Chart ke upar/niche khali jagah (%)", 0, 30, 10, step=5,
                                  help="Zone charts (MILA ZONE, COMBO, MEGA, PROB, GEX...) mein candle ke upar-niche kitni khali jagah rahe. Kam = candle bade dikhengi. Badalne par chart ka zoom reset hota hai.")
CHART_GAP = chart_gap_pct / 100.0
fresh_vol_on = st.sidebar.checkbox("⚡ Taaza volume se strike (pichhle 20 minute)", value=False)
pdf_sr_on = st.sidebar.checkbox("📘 Support / Resistance: LTP Calculator tareeka", value=True)
chain_3d_on = st.sidebar.checkbox("🧊 Option chain 3D look", value=True, key="k_chain_3d")
oi3d_on = False                              # 3D khambe hata diye gaye


focus_mode = st.sidebar.checkbox("📺 Focus mode (sirf option chain)", value=False)
chart_focus = st.sidebar.checkbox("📈 Charts Focus mode (sirf charts)", value=False)
auto_refresh = st.sidebar.checkbox("🔄 Auto refresh (smooth, screen wahin rahegi)", value=True)
refresh_secs = 0.8
if auto_refresh:
    refresh_secs = st.sidebar.selectbox("Refresh kitne second mein", [0.8, 1, 2, 3, 4, 5, 10, 15, 30, 60], index=3)
break_step = 3.0                             # break ke baad OI/Volume % itna badhe to bole
zone_cap = 25                                # match zone ki max range (points)


# ---------------- Greeks: Black-Scholes (Upstox ke Greeks na aayen to) ----------------
RISK_FREE = 0.065          # byaaj dar (maanyata); Nifty mein Greeks par asar bahut chhota


def _ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_greeks(spot, k, iv_pct_, T, is_call, r=RISK_FREE):
    """Delta, Gamma, Vega (IV 1% par), Theta (roz). T saalon mein. Na ban sake to None."""
    sg = float(iv_pct_) / 100
    if not (spot > 0 and k > 0 and sg > 0 and T > 0):
        return None
    sq = sg * math.sqrt(T)
    d1 = (math.log(spot / k) + (r + sg * sg / 2) * T) / sq
    d2 = d1 - sq
    pdf = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    disc = k * math.exp(-r * T)
    if is_call:
        delta, th = _ncdf(d1), -spot * pdf * sg / (2 * math.sqrt(T)) - r * disc * _ncdf(d2)
    else:
        delta, th = _ncdf(d1) - 1, -spot * pdf * sg / (2 * math.sqrt(T)) + r * disc * _ncdf(-d2)
    return {"Delta": delta, "Gamma": pdf / (spot * sq), "Vega": spot * pdf * math.sqrt(T) / 100, "Theta": th / 365}


def years_to_expiry(expiry):
    try:
        end = pd.Timestamp(str(expiry)) + pd.Timedelta(hours=15, minutes=30)
        sec = (end - pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)).total_seconds()
    except Exception:
        sec = 86400
    return max(sec, 3600) / (365 * 86400)          # kam se kam 1 ghanta (expiry ke din Gamma phategi nahi)


def fill_greeks(df, spot, expiry):
    """Jis Greek ka Upstox data khaali / 0 / ajeeb ho, use khud nikalo. df.attrs mein likho kaun sa khud nikala
    aur Upstox se kitna fark tha."""
    T = years_to_expiry(expiry)
    own, diff = [], None
    for side, is_call in (("Call", True), ("Put", False)):
        calc = [bs_greeks(float(spot), float(k), iv_pct(iv), T, is_call) for k, iv in zip(df["Strike"], df[f"{side} IV"])]
        for g in ("Delta", "Gamma", "Vega", "Theta"):
            col = f"{side} {g}"
            if col not in df.columns:
                df[col] = 0.0
            ours = pd.Series([c[g] if c else 0.0 for c in calc], index=df.index)
            have = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
            bad = (have != 0).sum() < 3 or (g == "Delta" and (have.abs() > 1).any())
            if bad:
                df[col] = ours
                own.append(col)
            elif g == "Delta":
                near = (df["Strike"].astype(float) - float(spot)).abs().nsmallest(7).index
                d_ = float((have[near] - ours[near]).abs().median())
                diff = d_ if diff is None else max(diff, d_)
    df.attrs["greek_own"], df.attrs["greek_diff"] = own, diff
    return df


def touch_prob(spot, level, iv, td):
    """Expiry tak level chhoone ki lagbhag sambhavna % (zero drift, IV se): 2 x (1 - N(z))."""
    if not (iv and iv > 0 and level > 0 and spot > 0):
        return None
    z = abs(math.log(level / spot)) / (iv / 100 * math.sqrt(td / 252))
    return max(0.0, min(100.0, 200 * (1 - _ncdf(z))))


def add_touch(zones, spot, iv, td):
    for z in zones or []:
        p_ = touch_prob(float(spot), (float(z["full"][0]) + float(z["full"][1])) / 2, iv, td)
        if p_ is not None:
            z["prob"] = p_
    return zones


def gamma_profile(df, spot):
    """(flip, net): flip = jahan Call aur Put ka Gamma x OI barabar; net = kul (Call - Put). Maanyata: dealer ka side."""
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call Gamma", "Put Gamma"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) if c in d.columns else 0.0
    d = d.sort_values("Strike").reset_index(drop=True)
    net = d["Call Gamma"] * d["Call OI"] - d["Put Gamma"] * d["Put OI"]
    if not (net.abs().max() > 0):
        return None, 0.0
    best = None
    for i in range(len(d) - 1):
        a, b = float(net[i]), float(net[i + 1])
        if a * b < 0:
            k = float(d["Strike"][i]) + (float(d["Strike"][i + 1]) - float(d["Strike"][i])) * abs(a) / (abs(a) + abs(b))
            if best is None or abs(k - float(spot)) < abs(best - float(spot)):
                best = k
    return best, float(net.sum())


# ---------------- Option chain data ----------------
@st.cache_data(ttl=0.7, show_spinner=False)
def fetch_option_chain(inst_key, expiry):
    url = (
        "https://api.upstox.com/v2/option/chain"
        f"?instrument_key={enc(inst_key)}&expiry_date={expiry}"
    )
    try:
        data = requests.get(url, headers=HEADERS, timeout=10).json()
        if data.get("status") != "success":
            st.error(f"API Error: {data}")
            return pd.DataFrame(), 0
        rows, spot = [], 0
        for item in data.get("data", []):
            spot = item.get("underlying_spot_price") or spot
            c = item.get("call_options", {}) or {}
            p = item.get("put_options", {}) or {}
            cm, pm = c.get("market_data", {}) or {}, p.get("market_data", {}) or {}
            cg, pg = c.get("option_greeks", {}) or {}, p.get("option_greeks", {}) or {}
            rows.append({
                "Call Vol": (cm.get("volume") or 0),
                "Call OI Chg": (cm.get("oi") or 0) - (cm.get("prev_oi") or 0),
                "Call OI": (cm.get("oi") or 0),
                "Call IV": (cg.get("iv") or 0),
                "Call LTP": (cm.get("ltp") or 0),
                "Call Bid": (cm.get("bid_price") or 0), "Call Ask": (cm.get("ask_price") or 0),
                "Put Bid": (pm.get("bid_price") or 0), "Put Ask": (pm.get("ask_price") or 0),
                "Call BidQty": (cm.get("bid_qty") or 0), "Call AskQty": (cm.get("ask_qty") or 0),
                "Put BidQty": (pm.get("bid_qty") or 0), "Put AskQty": (pm.get("ask_qty") or 0),
                "Call PClose": (cm.get("close_price") or 0), "Put PClose": (pm.get("close_price") or 0),
                "Strike": item.get("strike_price"),
                "Call Key": c.get("instrument_key"),
                "Put Key": p.get("instrument_key"),
                "Put LTP": (pm.get("ltp") or 0),
                "Put IV": (pg.get("iv") or 0),
                "Put OI": (pm.get("oi") or 0),
                "Put OI Chg": (pm.get("oi") or 0) - (pm.get("prev_oi") or 0),
                "Put Vol": (pm.get("volume") or 0),
                "Call Delta": (cg.get("delta") or 0) or 0, "Put Delta": (pg.get("delta") or 0) or 0,
                "Call Gamma": (cg.get("gamma") or 0) or 0, "Put Gamma": (pg.get("gamma") or 0) or 0,
                "Call Vega": (cg.get("vega") or 0) or 0, "Put Vega": (pg.get("vega") or 0) or 0,
                "Call Theta": (cg.get("theta") or 0) or 0, "Put Theta": (pg.get("theta") or 0) or 0,
            })
        return fill_greeks(pd.DataFrame(rows), spot, expiry), spot
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame(), 0


# ---------------- Smart analysis engine (Supply / Demand zones) ----------------
def fs(x):
    """Strike ko saaf dikhao: 25000.0 -> 25000, 392.5 -> 392.5"""
    x = float(x)
    return int(x) if x == int(x) else round(x, 2)


def zone_size_txt(z):
    return f"{fs(z['width'])} points"


def zone_dist_txt(z, side):
    d = z["dist"]
    if d < 0:
        return "spot zone ke andar / paar"
    return f"{fs(round(d, 1))} points " + ("upar" if side == "supply" else "niche")


def strength_label(score):
    return "Strong 💪" if score >= 70 else "Medium 👍" if score >= 45 else "Weak ⚠️"


NEAR_K = 10  # Zone 1 (Support/Resistance) spot ke sabse paas ke itne strikes mein se hi chuna jayega


SHIFT_FRAC = 0.4      # zone pressure se kitna khisak sakta hai (chaudai ka 40%). 0 = band, 0.5 = zyada


def analyze(df, spot, zone_pts=0.0, prev=None, day_hi=None, day_lo=None):
    d = df.sort_values("Strike").reset_index(drop=True).copy()
    diffs = np.diff(d["Strike"].astype(float).values)
    diffs = diffs[diffs > 0]
    step = float(diffs.min()) if len(diffs) else 50.0          # strike gap (Nifty 50, BankNifty 100, stock 2.5...)

    # Zone ki chaudai (points): user ne di ho to wahi, warna auto = spot ka 0.06% (Nifty par ~15 points)
    def _w_of(v):
        w_ = float(v) if v and v > 0 else float(spot) * 0.0006
        w_ = round(w_) if w_ >= 1 else round(w_, 2)
        return max(w_, 0.01)
    if isinstance(zone_pts, dict):
        w_side = {"supply": _w_of(zone_pts.get("supply")), "demand": _w_of(zone_pts.get("demand"))}
    else:
        w_side = {"supply": _w_of(zone_pts), "demand": _w_of(zone_pts)}
    w = w_side["supply"]
    half = w / 2
    colmax = {c: max(float(d[c].max()), 1.0) for c in ("Call OI", "Put OI", "Call Vol", "Put Vol")}
    chgmax = {c: max(float(d[f"{c} OI Chg"].abs().max()), 1.0) for c in ("Call", "Put")}   # sabse bada OI badlav (pressure napne ke liye)

    def make_zone(basis, side, rank, row):
        c = "Call" if side == "supply" else "Put"
        base = "Vol" if basis == "vol" else "OI"
        k = float(row["Strike"])
        pct = float(row[f"{c} {base}"]) / colmax[f"{c} {base}"] * 100      # poori chain ke sabse zyada ka kitna %
        chg = float(row[f"{c} OI Chg"])
        wz = w_side[side]                                            # chaudai hamesha ek jaisi (kam/zyada pressure mein badalti nahi)
        hz = wz / 2
        # Pressure se zone upar-neeche (chaudai wahi): naya OI judne (chg>0) par zone spot ki taraf khisakta hai,
        # OI kam hone (chg<0) par spot se door. Max khisak = SHIFT_FRAC x chaudai (~15 par ~6 points).
        _fr = max(-1.0, min(1.0, chg / chgmax[c]))
        _sh = _fr * wz * SHIFT_FRAC
        ctr = k - _sh if side == "supply" else k + _sh
        z = {
            "basis": basis, "side": side, "rank": rank, "strike": fs(k), "pct": pct,
            "primary": {"strike": fs(k), "score": pct, "oi": float(row[f"{c} OI"]),
                        "vol": float(row[f"{c} Vol"]), "chg": chg, "fresh": chg > 0},
            "low": round(ctr - hz, 2), "high": round(ctr + hz, 2), "width": wz, "shift": round(ctr - k, 2),     # strike ke aas-paas wz points ki patti (pressure se thoda upar/neeche)
        }
        z["dist"] = (z["low"] - spot) if side == "supply" else (spot - z["high"])  # spot se kitne points door
        return z

    # Aaj ke high/low ka niyam (day_hi, day_lo diye hon tabhi):
    #   Resistance (call): spot ke upar ka pehla strike hamesha ginte. Usse upar ka strike tabhi jab aaj ka high use kam se kam 1 point paar kar chuka ho.
    #   Support (put): spot ke neeche ka pehla strike hamesha ginte. Usse neeche ka strike tabhi jab aaj ka low use kam se kam 1 point paar kar chuka ho.
    _gate = None
    try:
        if day_hi is not None and day_lo is not None:
            _h, _l = float(day_hi), float(day_lo)
            if 0.9 * spot <= _l <= _h <= 1.1 * spot:            # kisi doosre instrument ke purane high/low se bachav
                _ks = d["Strike"].astype(float)
                _up, _dn = _ks[_ks >= spot], _ks[_ks <= spot]
                if len(_up) and len(_dn):
                    _gate = {"supply": (float(_up.min()), max(_h, float(spot))),     # live spot candle ke high se aage nikal jaye to use bhi gino
                             "demand": (float(_dn.max()), min(_l, float(spot)))}
    except Exception as _hx:
        _dbg("analyze_gate", _hx)

    zone_sets = {"vol": {"supply": [], "demand": []}, "oi": {"supply": [], "demand": []}}
    second_store = {}
    for basis in ("vol", "oi"):
        for side in ("supply", "demand"):
            col = ("Call " if side == "supply" else "Put ") + ("Vol" if basis == "vol" else "OI")
            pool = d[d["Strike"] >= spot - step] if side == "supply" else d[d["Strike"] <= spot + step]   # ek step ka buffer: spot ke chhote hilne par zone gayab nahi hota
            pool = pool[pool[col] > 0]
            if _gate:                                                # naya niyam: sirf wahi strike jahan tak aaj ka high/low ja chuka hai
                _s0, _ext = _gate[side]
                _kk = pool["Strike"].astype(float)
                if side == "supply":
                    pool = pool[(_kk == _s0) | ((_kk > _s0) & (_kk < _ext))]
                else:
                    pool = pool[(_kk == _s0) | ((_kk < _s0) & (_kk > _ext))]
            if pool.empty:
                continue
            atm_k = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])   # ATM strike (spot ke sabse paas)
            if side == "supply":                                     # resistance: ATM se upar 10 strike tak
                near = pool[(pool["Strike"] >= atm_k) & (pool["Strike"] <= atm_k + NEAR_K * step)]
            else:                                                    # support: ATM se neeche 10 strike tak, aur ATM se ek strike upar bhi
                near = pool[(pool["Strike"] <= atm_k + step) & (pool["Strike"] >= atm_k - NEAR_K * step)]
            if near.empty:
                near = pool
            i1 = near[col].idxmax()                                  # Zone 1: market price ke paas ka sabse zyada
            # Naya rule: ATM ke 3 strike ke andar (us side par) jo strike 75%+ mazboot ho, wahi sabse paas wala zone 1
            _near_rule = False
            if side == "demand":                                     # Support: ATM ke 3 strike ke andar (dono taraf), 75%+ wala sabse paas
                _side_pool = near[(near["Strike"] - atm_k).abs() <= 3 * step]
                _strong = _side_pool[_side_pool[col] >= 0.75 * colmax[col]] if len(_side_pool) else _side_pool
                _near_rule = not _strong.empty
                if _near_rule:
                    i1 = (_strong["Strike"] - atm_k).abs().idxmin()
            _srt = near.sort_values(col, ascending=False)
            _sec = None
            if len(_srt) > 1:
                _r2 = _srt.iloc[1]
                _p2 = float(_r2[col]) / colmax[col] * 100
                if _p2 >= 75:
                    _sec = {"strike": fs(float(_r2["Strike"])), "pct": _p2}
            second_store[(basis, side)] = _sec
            kp = (prev or {}).get(f"{basis}_{side}")                 # HOLD: pichla zone tab tak rahe jab tak naya 15%+ zyada mazboot na ho
            if kp is not None and not _near_rule:
                rp = near[near["Strike"] == kp]
                if not rp.empty and float(rp[col].iloc[0]) >= 0.85 * float(near[col].max()):
                    i1 = rp.index[0]
            out = [make_zone(basis, side, 1, d.loc[i1])]
            k1, lim = float(d.loc[i1, "Strike"]), 10 * step
            if side == "supply":                                     # Zone 2: bahar ki taraf (upar), 10 strikes tak
                cand = pool[(pool["Strike"] > k1) & (pool["Strike"] <= k1 + lim)]
            else:                                                    # Demand: bahar ki taraf (niche)
                cand = pool[(pool["Strike"] < k1) & (pool["Strike"] >= k1 - lim)]
            cand = cand[cand[col] >= 0.6 * colmax[col]]              # 60% ya usse upar: sab zone bante hain
            for rk, ix in enumerate(cand.sort_values(col, ascending=False).index, start=2):
                out.append(make_zone(basis, side, rk, d.loc[ix]))
            zone_sets[basis][side] = out
    zones_flat = [z for b_ in ("oi", "vol") for sd in ("supply", "demand") for z in zone_sets[b_][sd]]
    supply = (zone_sets["oi"]["supply"] or zone_sets["vol"]["supply"] or [None])[0]    # bias ke liye (OI zone 1)
    demand = (zone_sets["oi"]["demand"] or zone_sets["vol"]["demand"] or [None])[0]

    # Liquidity strikes (option chain): 4 cheezein milakar
    #   1) Total OI (Call+Put)   - jama hui positioning        (35%)
    #   2) Total Volume          - aaj ki activity              (25%)
    #   3) Fresh OI (sirf badhta) - aaj naya paisa laga         (25%)
    #   4) Bid-Ask spread tight  - asli tradable liquidity      (15%, data ho tabhi)
    # Sirf ATM ke aas-paas (+-15 strike): door ke strike ka OI trade layak liquidity nahi hota.
    call_oi, put_oi = d["Call OI"].astype(float), d["Put OI"].astype(float)
    tot_oi = call_oi + put_oi
    tot_vol = d["Call Vol"].astype(float) + d["Put Vol"].astype(float)
    fresh = d["Call OI Chg"].astype(float).clip(lower=0) + d["Put OI Chg"].astype(float).clip(lower=0)

    def _nrm(x_):
        return x_ / max(float(x_.max()), 1.0)

    parts = [(0.35, _nrm(tot_oi)), (0.25, _nrm(tot_vol)), (0.25, _nrm(fresh))]
    sp_pct = None
    if all(c_ in d.columns for c_ in ("Call Bid", "Call Ask", "Put Bid", "Put Ask")):
        def _sp(bc, ac):
            b_, a_ = d[bc].astype(float), d[ac].astype(float)
            mid_ = (a_ + b_) / 2
            ok_ = (b_ > 0) & (a_ >= b_) & (mid_ > 0)
            return ((a_ - b_) / mid_).where(ok_)
        sp_ = pd.concat([_sp("Call Bid", "Call Ask"), _sp("Put Bid", "Put Ask")], axis=1).mean(axis=1)
        if int(sp_.notna().sum()) >= 3:             # quote mile hon tabhi spread ko score mein lo
            sp_pct = sp_
            parts.append((0.15, (1 - (sp_ / 0.10).clip(0, 1)).fillna(0)))   # spread 10% se upar = 0 number
    liq_score = sum(w_ * x_ for w_, x_ in parts) / sum(w_ for w_, _ in parts) * 100
    atm_l = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])
    near_l = liq_score[(d["Strike"] - atm_l).abs() <= 15 * step]
    if near_l.empty:
        near_l = liq_score
    liq = []
    for i in near_l.sort_values(ascending=False).index[:3]:
        cs_ = float(call_oi[i] / tot_oi[i]) if tot_oi[i] > 0 else 0.5
        sc_ = float(liq_score[i])
        liq.append({
            "strike": fs(d.loc[i, "Strike"]), "score": sc_,
            "oi": float(tot_oi[i]), "vol": float(tot_vol[i]), "fresh": float(fresh[i]),
            "vol_oi": float(tot_vol[i] / tot_oi[i]) if tot_oi[i] > 0 else 0.0,
            "spread": (float(sp_pct[i]) * 100 if sp_pct is not None and sp_pct[i] == sp_pct[i] else None),
            "side": "Call wall" if cs_ >= 0.6 else "Put wall" if cs_ <= 0.4 else "Call+Put",
            "grade": "Strong" if sc_ >= 70 else "Medium" if sc_ >= 45 else "Thin",
        })

    # Max pain
    k = d["Strike"].values
    c_oi, p_oi = d["Call OI"].values, d["Put OI"].values
    pain = [(np.maximum(s - k, 0) * c_oi).sum() + (np.maximum(k - s, 0) * p_oi).sum() for s in k]
    max_pain = fs(k[int(np.argmin(pain))])

    tot_c, tot_p = float(d["Call OI"].sum()), float(d["Put OI"].sum())
    pcr = tot_p / max(tot_c, 1)
    chg_c, chg_p = float(d["Call OI Chg"].sum()), float(d["Put OI Chg"].sum())

    # Bias scoring
    pts, reasons = 0, []
    if pcr >= 1.2:
        pts += 2; reasons.append(f"PCR {pcr:.2f} (>1.2) – Put writing zyada, bullish 🟢")
    elif pcr >= 1.0:
        pts += 1; reasons.append(f"PCR {pcr:.2f} – halka bullish")
    elif pcr <= 0.7:
        pts -= 2; reasons.append(f"PCR {pcr:.2f} (<0.7) – Call writing zyada, bearish 🔴")
    else:
        pts -= 1; reasons.append(f"PCR {pcr:.2f} – halka bearish")

    if chg_p > chg_c:
        pts += 1; reasons.append("Put OI mein addition, Call se zyada – support ban raha hai 🟢")
    else:
        pts -= 1; reasons.append("Call OI mein addition, Put se zyada – resistance ban raha hai 🔴")

    if spot < max_pain:
        pts += 1; reasons.append(f"Spot Max Pain ({max_pain}) se niche – upar kheench sakta hai 🟢")
    elif spot > max_pain:
        pts -= 1; reasons.append(f"Spot Max Pain ({max_pain}) se upar – niche kheench sakta hai 🔴")

    if supply and supply["primary"]["fresh"]:
        pts -= 1; reasons.append(f"Resistance {supply['primary']['strike']} par naya Call writing – mazboot 🔴")
    elif supply:
        pts += 1; reasons.append(f"Resistance {supply['primary']['strike']} par Call unwinding – kamzor 🟢")

    if demand and demand["primary"]["fresh"]:
        pts += 1; reasons.append(f"Support {demand['primary']['strike']} par naya Put writing – mazboot 🟢")
    elif demand:
        pts -= 1; reasons.append(f"Support {demand['primary']['strike']} par Put unwinding – kamzor 🔴")

    if supply and demand:
        d_sup = spot - demand["primary"]["strike"]
        d_res = supply["primary"]["strike"] - spot
        if d_sup < d_res:
            pts += 1; reasons.append("Spot support ke zyada paas hai 🟢")
        elif d_res < d_sup:
            pts -= 1; reasons.append("Spot resistance ke zyada paas hai 🔴")

    if pts >= 3:
        bias = "BULLISH 🟢"
    elif pts <= -3:
        bias = "BEARISH 🔴"
    else:
        bias = "SIDEWAYS / RANGE-BOUND 🟡"

    return {
        "supply": supply, "demand": demand, "zones": zones_flat, "zone_sets": zone_sets, "zone_width": w, "second": second_store,
        "liq": liq, "step": step,
        "max_pain": max_pain, "pcr": pcr,
        "chg_c": chg_c, "chg_p": chg_p, "points": pts, "bias": bias, "reasons": reasons,
    }


def liquidity_extras(df, spot, ana, book=None, day_hi=None, day_lo=None):
    """Encyclopedia (section 13) ki liquidity baatein, sirf option chain + aaj ki spot range se:
    Untapped vs Tapped, Internal vs External, Rested vs Engineered (aaj ki fresh OI), Thick vs Thin book, spread/slippage.
    ana['liq'] ke har strike mein fields judte hain aur ana['dol'] = spot ke upar / niche sabse paas ka untapped pool."""
    try:
        liq = ana.get("liq") or []
        if not liq:
            return ana
        d = df.sort_values("Strike").reset_index(drop=True)
        step = float(ana.get("step") or 50.0)
        have_rng = day_hi is not None and day_lo is not None and float(day_hi) > float(day_lo)
        qty = {}
        if book:
            tot_ = [float(b_ + a_) for b_, a_ in book.values() if (b_ + a_) > 0]
            med_ = float(np.median(tot_)) if tot_ else 0.0
            for k_, side_ in book:
                b_, a_ = book[(k_, side_)]
                qty[(float(k_), side_)] = (float(b_ + a_), med_)
        for lq in liq:
            k = float(lq["strike"])
            row = d[d["Strike"].astype(float) == k]
            r = row.iloc[0] if not row.empty else None
            # Untapped / Tapped: aaj spot is strike tak pahucha ya nahi
            if have_rng:
                lq["tap"] = "Tapped" if float(day_lo) - 0.0 <= k <= float(day_hi) else "Untapped"
                lq["ie"] = "Internal" if float(day_lo) <= k <= float(day_hi) else "External"
            else:
                lq["tap"], lq["ie"] = None, None
            # Rested (purani jama OI) vs Engineered (aaj ki nayi OI ka hissa zyada)
            lq["kind"] = "Engineered" if lq["oi"] > 0 and lq["fresh"] / lq["oi"] >= 0.25 else "Rested"
            # Thick / Thin book (Buy+Sell pending qty, dikhne wale strikes ke median se)
            c_ = qty.get((k, "Call"), (0.0, 0.0))
            p_ = qty.get((k, "Put"), (0.0, 0.0))
            tq, md = c_[0] + p_[0], (c_[1] + p_[1])
            lq["depth"] = None if md <= 0 else ("Thick" if tq >= 1.3 * md else "Thin" if tq <= 0.6 * md else "Normal")
            lq["slip"] = bool(lq.get("spread") is not None and lq["spread"] >= 5.0)    # spread chauda: slippage ka khatra
        up = [q for q in liq if float(q["strike"]) > float(spot) and q.get("tap") != "Tapped"]
        dn = [q for q in liq if float(q["strike"]) < float(spot) and q.get("tap") != "Tapped"]
        ana["dol"] = {
            "up": min(up, key=lambda q: float(q["strike"])) if up else None,
            "down": max(dn, key=lambda q: float(q["strike"])) if dn else None,
        }
    except Exception as _hx:
        _dbg("liquidity_extras", _hx)
    return ana


# ---------------- Volume + IV Level ----------------
def iv_pct(v):
    """IV ko % mein: Upstox se 0.12 aaye to 12.0; pehle se % ho to wahi. Na ho to 0."""
    try:
        f_ = float(v)
    except Exception:
        return 0.0
    if f_ != f_ or f_ <= 0:
        return 0.0
    return f_ * 100 if f_ <= 3 else f_


def volume_iv_levels(df, spot, use_iv=True):
    """R = sabse zyada Call Volume strike, S = sabse zyada Put Volume strike.
    Fixed: zone 20-40 aur 60-80 points door. IV: 1 din ka andaza move = spot x IV% / 100 / sqrt(252),
    zone us move ka 10-20% aur 30-40% door. Ye anumaan hai, kisi ka official formula nahi."""
    if df.empty or float(df["Call Vol"].max() or 0) <= 0 or float(df["Put Vol"].max() or 0) <= 0:
        return None
    rr = df.loc[df["Call Vol"].astype(float).idxmax()]
    sr = df.loc[df["Put Vol"].astype(float).idxmax()]
    out = {}
    for key, row, side, sign in (("supply", rr, "Call", 1), ("demand", sr, "Put", -1)):
        k = float(row["Strike"])
        iv = iv_pct(row.get(f"{side} IV", 0))
        move = float(spot) * iv / 100 / np.sqrt(252)
        if use_iv and move > 0:
            offs, how = [(0.1 * move, 0.2 * move), (0.3 * move, 0.4 * move)], "IV"
        else:   # Nifty ke 20/40/60/80 ko spot ke anupaat mein (baaki index / stock ke liye)
            u = 20.0 if 20000 <= float(spot) <= 30000 else float(spot) * 0.0008
            offs, how = [(u, 2 * u), (3 * u, 4 * u)], "Fixed"
        zones = [tuple(sorted((k + sign * a, k + sign * b))) for a, b in offs]
        ltp = float(row.get(f"{side} LTP", 0) or 0)
        out[key] = {"strike": k, "iv": iv, "move": move, "how": how, "zones": zones,
                    "be": k + sign * ltp, "ltp": ltp, "vol": float(row[f"{side} Vol"]),
                    "chg": float(row.get(f"{side} OI Chg", 0) or 0)}
    return out


def footprint_ladder(df, spot, n=12, vol_df=None):
    """Footprint button: ATM ke aas-paas n strike, har ek ka [strike, Call Vol, Put Vol, Call tag, Put tag].
    vol_df diya ho (taaza 5 / 15 minute ka volume) to volume wahin se, warna poore din ka. Tag (LB / SB / SC / LU) hamesha kal ke close se."""
    try:
        d = df.sort_values("Strike").reset_index(drop=True)
        ai = int((d["Strike"].astype(float) - float(spot)).abs().idxmin())
        v = d.iloc[max(ai - n, 0): ai + n + 1]
        wv = vol_df.set_index("Strike") if vol_df is not None else None
        out = []
        for _, r in v.iterrows():
            src = wv.loc[r["Strike"]] if wv is not None and r["Strike"] in wv.index else r
            out.append([float(r["Strike"]), float(np.nan_to_num(src["Call Vol"])), float(np.nan_to_num(src["Put Vol"])),
                        buildup_code(r, "Call"), buildup_code(r, "Put")])
        return out
    except Exception:
        return []


def buildup_code(r, side):
    """Strike ka buildup: LB Long Build, SB Short Build, SC Short Cover, LU Long Unwind (premium kal ke close se, OI change se)."""
    try:
        ltp, pc = float(r.get(f"{side} LTP", 0) or 0), float(r.get(f"{side} PClose", 0) or 0)
        oc = float(r.get(f"{side} OI Chg", 0) or 0)
    except Exception:
        return ""
    if not (ltp > 0 and pc > 0) or ltp == pc or oc == 0:
        return ""
    up = ltp > pc
    return ("LB" if up else "SB") if oc > 0 else ("SC" if up else "LU")


def fp_hist_update(hist, df, now):
    """Footprint ke liye har ~30 second par strike-wise volume ka snapshot (pichhle ~21 minute rakhta hai)."""
    cur = df.set_index("Strike")[["Call Vol", "Put Vol"]].astype(float)
    if not hist or now - hist[-1][0] >= 30:
        hist.append((now, cur.copy()))
    hist[:] = [h for h in hist if now - h[0] <= 1260]


def fp_window_vol(df, hist, now, mins):
    """Pichhle `mins` minute ka strike-wise volume. Lautata hai (df, asli minute); itna purana data nahi ya market band ho to (None, 0)."""
    target = now - mins * 60
    base = None
    for t, snap in hist:                                   # target se purana (ya 20 second ke andar) sabse naya snapshot
        if t <= target + 20:
            base = (t, snap)
    if base is None and hist and now - hist[0][0] >= 60:    # poora window nahi bana, jitna hai utna (kam se kam 1 minute)
        base = hist[0]
    if base is None:
        return None, 0
    cols = ["Call Vol", "Put Vol"]
    cur = df.set_index("Strike")[cols].astype(float)
    diff = (cur - base[1].reindex(cur.index)).fillna(0).clip(lower=0)
    if diff["Call Vol"].max() <= 0 and diff["Put Vol"].max() <= 0:      # market band: naya volume nahi
        return None, 0
    out = df.copy()
    for c in cols:
        out[c] = out["Strike"].map(diff[c]).fillna(0)
    return out, max(1, int(round((now - base[0]) / 60)))


def footprint_sets(df, spot, hist, now, past=False):
    """Footprint ke teeno mode ek saath: fp (poora din), fp5, fp15 (taaza volume, jama na ho to None), fpm (asli minute)."""
    out = {"fp": footprint_ladder(df, spot), "fp5": None, "fp15": None, "fpm": {"5": 0, "15": 0}}
    if past:
        return out
    try:
        fp_hist_update(hist, df, now)
        for m in (5, 15):
            wdf, am = fp_window_vol(df, hist, now, m)
            if wdf is not None:
                out[f"fp{m}"] = footprint_ladder(df, spot, vol_df=wdf)
                out["fpm"][str(m)] = am
    except Exception as _hx:
        _dbg("footprint_sets", _hx)
    return out


def fresh_vol_df(df, hist, now):
    """Din ke jode hue volume ki jagah pichhle ~20 minute ka volume. Lautata hai (df, minute); 0 = abhi din wala hi."""
    cols = ["Call Vol", "Put Vol"]
    cur = df.set_index("Strike")[cols].astype(float)
    hist[:] = [h for h in hist if now - h[0] <= 1200]
    if not hist or now - hist[-1][0] >= 30:
        hist.append((now, cur.copy()))
    t0, old = hist[0]
    if now - t0 < 300:
        return df, 0
    diff = (cur - old.reindex(cur.index)).fillna(0).clip(lower=0)
    if diff["Call Vol"].max() <= 0 or diff["Put Vol"].max() <= 0:      # market band: naya volume nahi
        return df, 0
    out = df.copy()
    for c in cols:
        out[c] = out["Strike"].map(diff[c]).fillna(0)
    return out, int((now - t0) // 60)


def sd_levels(df, spot, use_iv=False):
    """Supply/Demand view: bhaav saare Demand zone ke neeche (ya Supply ke upar) nikal jaye to
    toota zone chhodkar bhaav ke us taraf wali sabse zyada volume strike lo."""
    lv = volume_iv_levels(df, spot, use_iv)
    if not lv:
        return lv
    for key, col, broken, ok in (
            ("demand", "Put Vol", float(spot) < min(z[0] for z in lv["demand"]["zones"]), df["Strike"] <= float(spot)),
            ("supply", "Call Vol", float(spot) > max(z[1] for z in lv["supply"]["zones"]), df["Strike"] >= float(spot))):
        if broken:
            new = volume_iv_levels(df.assign(**{col: df[col].where(ok, 0)}), spot, use_iv)
            if new:
                lv = dict(lv, **{key: new[key]})
    return lv


def vi_only(data, lv):
    """📊 Vol button: sirf Volume + IV (VI) zone aur SPOT line, baaki zone / line hata do."""
    zones = vi_chart_zones(lv) if lv else []
    lines = [l for l in data["lines"] if l["lab"].startswith("SPOT")]
    vals = ([v for z in zones for v in (z["lo"], z["hi"])] + [l["val"] for l in lines]
            + [c[1] for c in data["c"]] + [c[2] for c in data["c"]])
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.04 or 5
    near = ([v for z in zones for v in (z["lo"], z["hi"])] + [l["val"] for l in lines]
            + [v for c in data["c"][-90:] for v in (c[1], c[2])])          # default view: aakhri 90 candle + saare VI zone
    npad = (max(near) - min(near)) * 0.06 or 5
    return dict(data, zones=zones, lines=lines, lo=min(near) - npad, hi=max(near) + npad, flo=lo - pad, fhi=hi + pad)


def vi_chart_zones(lv):
    """Supply 1/2, Demand 1/2 zone. Strike apne-aap: sabse zyada Call / Put volume wali (volume_iv_levels se)."""
    out = []
    for key, name, colors in (("supply", "Supply", ("#f59e0b", "#ef4444")), ("demand", "Demand", ("#22c55e", "#15803d"))):
        for i, (lo, hi) in enumerate(lv[key]["zones"], 1):
            out.append({"label": "", "main": f"{name} {i} Zone · {lv[key]['strike']:,.0f}", "sec": "", "seccol": "", "secK": None, "secT": "",
                        "short": f"{name[0]}{i}", "side": key, "lo": float(lo), "hi": float(hi), "color": colors[i - 1],
                        "alpha": 0.18})
    return out


# ---------------- All-in-One chart (VI + POI + OI + Liquidity + PCR) ----------------
def liquidity_areas(c, spot, tol, keep=2, pivot=2):
    """Barabar high / low: kam se kam 2 swing jo tol points ke andar hon aur baad mein paar na hue hon
    (wahan stop-loss jama hone ka andaza). Buy side spot ke upar, sell side niche."""
    h, l = c["high"].astype(float).values, c["low"].astype(float).values
    n = len(c)
    out = []
    for kind, arr, pick in (("buy", h, max), ("sell", l, min)):
        sw = []
        for i in range(pivot, n - pivot):
            v = float(arr[i])
            if v != pick(arr[i - pivot:i + pivot + 1]):
                continue
            after = arr[i + 1:]
            if (after.max() > v + tol) if kind == "buy" else (after.min() < v - tol):
                continue                                          # ye swing pehle hi toot chuka
            sw.append((v, i))
        groups = []
        for v, i in sorted(sw):
            if groups and v - groups[-1][0][0] <= tol:
                groups[-1].append((v, i))
            else:
                groups.append([(v, i)])
        found = []
        for g in groups:
            idx = sorted(i for _, i in g)
            touches = 1 + sum(1 for p, q in zip(idx, idx[1:]) if q - p > pivot)
            lo_, hi_ = g[0][0], g[-1][0]
            if touches >= 2 and (hi_ >= spot if kind == "buy" else lo_ <= spot):
                found.append({"kind": kind, "lo": lo_, "hi": hi_, "n": touches})
        found.sort(key=lambda q: (-q["n"], -q["hi"] if kind == "buy" else q["lo"]))    # barabar ho to bahar wala level
        out += found[:keep]
    return out


def opening_sweeps(c, first=6):
    """Subah ke pehle 30 minute ka high / low: baad mein wick paar gayi, 3 candle ke andar close wapas andar aaya
    aur phir lagatar 2 close bahar nahi hue = sweep."""
    c = c.reset_index(drop=True)
    if len(c) <= first:
        return []
    cl = c["close"].astype(float).values
    out = []
    for word, col, sign in (("low", "low", -1), ("high", "high", 1)):
        arr = c[col].astype(float).values
        lvl = float(arr[:first].min() if sign < 0 else arr[:first].max())
        hit = next((i for i in range(first, len(c)) if sign * (arr[i] - lvl) > 1e-9), None)
        if hit is None:
            continue
        back = next((j for j in range(hit, min(hit + 4, len(c))) if sign * (cl[j] - lvl) < 0), None)
        if back is None:
            continue
        beyond = [sign * (x - lvl) > 0 for x in cl[back:]]
        if any(p and q for p, q in zip(beyond, beyond[1:])):
            continue
        out.append({"word": word, "val": lvl, "time": c["time"].iloc[hit]})
    return out


def day_5m_candles(candles, src):
    """Aaj ke 5 minute candles; chhutti / weekend par pichhle trading din ke."""
    c = candles
    if c is None or c.empty or src != "intraday":
        c = pd.DataFrame()
        for d_ in last_trading_days(6):
            if d_ == today_ist():
                continue
            c, _s, _e = fetch_candles_for_day(inst_key, d_)
            if not c.empty:
                break
    if c.empty:
        return c
    c = c[c["time"].dt.date == c["time"].iloc[-1].date()]
    return resample_candles(c, 5).reset_index(drop=True)


def strength_strikes(df, spot):
    """Spot ± ~500 (Nifty) ke andar score = 0.7 x OI/maxOI + 0.3 x Vol/maxVol. S1/S2 upar, D1/D2 niche."""
    band = 500.0 if 20000 <= spot <= 30000 else spot * 0.02
    d = df[(df["Strike"].astype(float) - spot).abs() <= band]
    out = {}
    for side, up, n1, n2 in (("Call", True, "S1", "S2"), ("Put", False, "D1", "D2")):
        c = d[d["Strike"] >= spot] if up else d[d["Strike"] <= spot]
        if c.empty:
            continue
        moi, mvol = float(c[f"{side} OI"].max()) or 1.0, float(c[f"{side} Vol"].max()) or 1.0
        score = 0.7 * c[f"{side} OI"].astype(float) / moi + 0.3 * c[f"{side} Vol"].astype(float) / mvol
        first = score.idxmax()
        k1 = float(c.loc[first, "Strike"])
        out[n1] = c.loc[first]
        rest = score[c["Strike"] > k1] if up else score[c["Strike"] < k1]
        if not rest.empty:
            out[n2] = c.loc[rest.idxmax()]
    return out


def method1_zones(df, spot, alpha=0.6):
    """Premium breakeven: Supply = K se K + Call LTP, Demand = K se K - Put LTP. tight = alpha x LTP."""
    out = []
    for name, row in strength_strikes(df, spot).items():
        sup = name[0] == "S"
        k = float(row["Strike"])
        ltp = float(row.get("Call LTP" if sup else "Put LTP", 0) or 0)
        if not ltp > 0:
            continue
        sg = 1 if sup else -1
        out.append({"name": f"{'SUPPLY' if sup else 'DEMAND'} {name[1]}", "sup": sup, "k": k,
                    "full": tuple(sorted((k, k + sg * ltp))), "tight": tuple(sorted((k, k + sg * alpha * ltp)))})
    return out


def atm_iv(df, spot):
    r = df.loc[(df["Strike"].astype(float) - spot).abs().idxmin()]
    v = [x for x in (iv_pct(r.get("Call IV", 0)), iv_pct(r.get("Put IV", 0))) if x > 0]
    return sum(v) / len(v) if v else 0.0


def method2_zones(p0, spot, iv):
    """IV + Fibonacci: move = spot x IV/100 x sqrt(1/252); zone 0.5-0.618 aur 0.786-1.0."""
    mv = float(spot) * iv / 100 * np.sqrt(1 / 252)
    if not mv > 0:
        return []
    out = []
    for sg, word in ((1, "SUPPLY"), (-1, "DEMAND")):
        for i, (a, b) in enumerate(((0.5, 0.618), (0.786, 1.0)), 1):
            out.append({"name": f"{word} {i}", "sup": sg > 0, "full": tuple(sorted((p0 + sg * a * mv, p0 + sg * b * mv)))})
    return out


def prev_close_for(day):
    """`day` se pehle wale trading din ka aakhri close."""
    d_ = day
    for _ in range(7):
        d_ -= timedelta(days=1)
        if d_.weekday() < 5:
            c, _s, _e = fetch_candles_for_day(inst_key, d_)
            if not c.empty:
                return float(c["close"].iloc[-1])
    return None


def method_chart_data(base, zones, title, key, adv=None, plans=None):
    """LIQ view wale candle data par Method 1 / 2 ke zone."""
    if not base or not zones:
        return None
    dhi, dlo = base["lq"]["dhi"], base["lq"]["dlo"]
    rng = max(dhi - dlo, dhi * 0.004)
    num = (lambda v: f"{v:.0f}") if dhi >= 1000 else (lambda v: f"{v:.2f}")
    levels = []
    for z in zones:
        col = z.get("color") or ("#be185d" if z["sup"] else "#0f766e")
        a, b = z["full"]
        levels.append({"lo": float(a), "hi": float(b), "color": col, "lab": z.get("lab") or (f"{z['name']}  {num(a)}-{num(b)}" + (f"  ~{z['prob']:.0f}% chhuye" if "prob" in z else "")), "always": 1})
        for k_ in ("alpha", "arrow", "to", "sl", "slot"):
            if k_ in z:
                levels[-1][k_] = z[k_]
        if "move" in z and not z.get("lab"):
            m = z["move"]
            arrow = "▲" if m["diff"] > 0 else "▼"
            size = num(abs(m["diff"]))
            levels[-1]["lab"] += f"  {arrow}{size}"
        if "tight" in z:
            a2, b2 = z["tight"]
            levels.append({"lo": float(a2), "hi": float(b2), "color": col, "lab": f"{z['name']} tight  {num(a2)}-{num(b2)}", "always": 1})
    levels.sort(key=lambda x: -x["hi"])
    # paas wale zone default view mein; door wale upar / niche ki list mein ('Sab' dabane par poore dikhte hain)
    # pehle 0.8*rng door tak ke zone khinch lete the + 0.18 / 0.22 khali padding -> candle chart ke ek kone mein dab jaati thi.
    reach = rng * 0.35                                         # candle range se itna hi door tak ke zone default view mein
    near = [x for x in levels if x["lo"] <= dhi + reach and x["hi"] >= dlo - reach]
    lo = min([dlo] + [max(x["lo"], dlo - reach) for x in near]) - rng * CHART_GAP     # chaude zone ko bhi reach par kaat do
    hi = max([dhi] + [min(x["hi"], dhi + reach) for x in near]) + rng * CHART_GAP
    out = dict(base)
    out.update(sig=f"{base['sig']}|{key}|g{int(round(CHART_GAP * 100))}", lo=lo, hi=hi,   # g.. : gap badalne / naya code aane par purana saved zoom chhod do
               flo=min([lo] + [x["lo"] - rng * 0.2 for x in levels]), fhi=max([hi] + [x["hi"] + rng * 0.2 for x in levels]),
               lq={"title": title, "bands": [], "sweeps": [], "levels": levels, "dhi": dhi, "dlo": dlo})
    if plans is not None:
        out["lq"]["plans"] = plans
    if adv:
        out["lq"]["adv"] = {"v": adv["v"], "conv": adv["conv"], "lab": adv["lab"], "col": adv["col"], "n": adv["n"]}
    return out


def combo_zones(spot, vi, m1, m2, lv, areas, keep=2, extra=None, total=5, min_n=2, word_pre=""):
    """Sab tarikon ko milao: jahan kam se kam 2 alag tarike ek hi jagah aayen wahi COMBO zone.
    Tarike: VI, M1 (tight), M2, OI (POI + OI wall), LIQ."""
    pad = float(spot) * 0.0003
    src = []
    if vi:
        src += [("VI", a, b) for key in ("supply", "demand") for a, b in vi[key]["zones"]]
    src += [("M1", z["tight"][0], z["tight"][1]) for z in m1]
    src += [("M2", z["full"][0], z["full"][1]) for z in m2]
    src += [("OI", k - pad, k + pad) for k in (lv["poi"], lv["top_call"][0], lv["top_put"][0])]
    src += [("LIQ", q["lo"] - pad, q["hi"] + pad) for q in areas]
    src += list(extra or [])
    edges = sorted({float(x) for _, a, b in src for x in (a, b)})
    segs = []
    for a, b in zip(edges, edges[1:]):
        who = frozenset(n for n, lo, hi in src if lo <= a + 1e-9 and hi >= b - 1e-9)
        segs.append((a, b, who))
    clusters, cur = [], []
    for seg in segs + [(0, 0, frozenset())]:
        if len(seg[2]) >= min_n:
            cur.append(seg)
        elif cur:
            clusters.append(cur)
            cur = []
    found = []
    for cl in clusters:
        best = max(len(w) for _, _, w in cl)
        top = [x for x in cl if len(x[2]) == best]
        lo, hi, who = max(top, key=lambda x: x[1] - x[0])          # sabse zyada milan wala hissa
        for a, b, w in sorted(cl):
            if w == who and abs(a - hi) < 1e-9:
                hi = b
        if hi - lo < pad:                                          # bahut patla ho to thoda chauda
            mid = (lo + hi) / 2
            lo, hi = mid - pad / 2, mid + pad / 2
        found.append({"full": (lo, hi), "who": sorted(who), "n": best, "sup": (lo + hi) / 2 > spot})
    out = []
    for sup, word in ((True, "SUPPLY"), (False, "DEMAND")):
        side = sorted((z for z in found if z["sup"] == sup), key=lambda z: (-z["n"], abs(sum(z["full"]) / 2 - spot)))[:keep]
        side.sort(key=lambda z: abs(sum(z["full"]) / 2 - spot))
        for i, z in enumerate(side, 1):
            z["name"] = f"{word_pre}{word} {i}  {z['n']}/{total} {'+'.join(z['who'])}"
            out.append(z)
    return out


def combo_moves(zones, spot, prev, now):
    """Har zone ko pichhle refresh wale paas ke zone se milao; upar / niche khiska ho to purani jagah yaad rakho."""
    near, step = float(spot) * 0.004, float(spot) * 0.0001      # step se chhoti hil-dul ko nahi ginte
    pairs = sorted((abs(sum(z["full"]) / 2 - p["mid"]), i, j) for i, z in enumerate(zones) for j, p in enumerate(prev))
    match, used = {}, set()
    for d, i, j in pairs:
        if d <= near and i not in match and j not in used:
            match[i] = j
            used.add(j)
    state = []
    for i, z in enumerate(zones):
        mid, p = sum(z["full"]) / 2, prev[match[i]] if i in match else None
        ref, mv = (p["mid"], p["mv"]) if p else (mid, None)
        if abs(mid - ref) >= step:
            mv, ref = {"old": ref, "diff": mid - ref, "time": now}, mid
        if mv:
            z["move"] = mv
        state.append({"mid": ref, "mv": mv})
    return state


def build_combo(df, spot, ana, n_strikes, c5, hist=None, extra=None, total=5, min_n=2, word_pre="", hkey="", keep=2):
    """COMBO zone ek jagah banao taaki chart aur option chain dono mein same dikhe."""
    if c5 is None or c5.empty:
        return []
    day = c5["time"].iloc[-1].date()
    p0 = prev_close_for(day) if day == today_ist() else float(spot)   # market band: agle din ke level
    areas = liquidity_areas(c5.reset_index(drop=True), float(spot), max(float(spot) * 0.0006, 0.05), keep=1)
    ana["m2"] = method2_zones(p0, float(spot), atm_iv(df, float(spot))) if p0 else []
    zones = combo_zones(float(spot), ana.get("vi") or volume_iv_levels(df, spot, vi_mode.startswith("IV")),
                        method1_zones(df, float(spot)), ana["m2"],
                        poi_levels(df, spot, ana, n_strikes), areas, keep=keep, extra=extra, total=total, min_n=min_n, word_pre=word_pre)
    if extra:                                         # MEGA: khiskne ka record nahi
        return zones
    if hist is None:                                  # background thread apna hist deta hai (wahan session nahi hota)
        hist = st.session_state.setdefault("combo_hist", {})
    key = f"{inst_name}|{day}"
    hist[key] = combo_moves(zones, float(spot), hist.get(key, []), f"{pd.Timestamp.now(tz='Asia/Kolkata'):%H:%M}")
    return zones


def implied_density(df, spot, T):
    """Option prices se bazaar ki apni sambhavna (Breeden-Litzenberger): f(K) = e^(rT) * d2C/dK2.
    OTM option ka bhav lete hain (K>=spot: Call, K<spot: Put -> put-call parity se Call). Wapas dict ya None."""
    import numpy as np
    d = df.copy()
    for c in ("Strike", "Call LTP", "Put LTP"):
        d[c] = pd.to_numeric(d[c], errors="coerce") if c in d.columns else np.nan
    d = d.dropna(subset=["Strike", "Call LTP", "Put LTP"]).sort_values("Strike")
    d = d[(d["Call LTP"] > 0) & (d["Put LTP"] > 0)].drop_duplicates("Strike")
    if len(d) < 9:
        return None
    K = d["Strike"].to_numpy(float)
    steps = np.diff(K)
    h = float(np.median(steps))
    if h <= 0 or (np.abs(steps - h) < 1e-6).mean() < 0.8:
        return None
    disc = math.exp(-RISK_FREE * T)
    C = np.where(K >= spot, d["Call LTP"].to_numpy(float), d["Put LTP"].to_numpy(float) + spot - K * disc)
    f = np.clip(C[:-2] - 2 * C[1:-1] + C[2:], 0, None) / (h * h) / disc
    f = np.convolve(f, [0.25, 0.5, 0.25], mode="same")
    Km = K[1:-1]
    raw = float(f.sum() * h)
    if raw <= 0:
        return None
    f = f / raw
    cdf = np.maximum.accumulate(np.cumsum(f) * h - 0.5 * f * h)     # cell ke beech par (aadha step ka jhukav nahi)
    cdf = cdf / cdf[-1]
    return {"K": Km, "f": f, "cdf": cdf, "h": h, "cover": raw}


def prob_view(df, spot, ana, n_strikes, extra, c5, iv, td):
    """🎲 PROB: zone ka score alag-alag 'parivaar' se (volatility / positioning / price), sambhavna option prices se.
    Saath mein BUY / SELL ka Entry - SL - Target. Wapas: (zones, title)."""
    import numpy as np
    spot = float(spot)
    fams = {"VOL": {"G-IV", "G-STR", "G-Δ", "WK", "DAY", "M2", "IVx"},
            "POS": {"OI", "OIΔ", "PCR", "PIN", "FLIP", "G-Γ"},
            "PX": {"LIQ", "VI", "M1"}}
    dens = implied_density(df, spot, years_to_expiry(expiry_date))
    raw = build_combo(df, spot, ana, n_strikes, c5, extra=extra, total=16, min_n=2, word_pre="PROB ", keep=8)
    RED, GREEN = "#dc2626", "#16a34a"
    zones, sides = [], {True: [], False: []}
    for sup in (True, False):
        side = [z for z in raw if z["sup"] == sup]
        for z in side:
            z["fam"] = [f for f, names in fams.items() if names & set(z["who"])]
        side.sort(key=lambda z: (-len(z["fam"]), -z["n"], abs(sum(z["full"]) / 2 - spot)))
        sides[sup] = side[:3]
        zones += side[:3]
    if zones:
        add_touch(zones, spot, iv, td)
    f0 = lambda v: f"{v:,.0f}"
    for sup, word in ((True, "रुकावट"), (False, "S")):
        for i, z in enumerate(sorted(sides[sup], key=lambda z: abs(sum(z["full"]) / 2 - spot)), 1):
            st_ = {1: "हल्का", 2: "मज़बूत", 3: "बहुत मज़बूत"}.get(len(z["fam"]), "हल्का")
            z["color"] = RED if sup else GREEN
            z["lab"] = (f"{word} {i} · {f0(z['full'][0])}–{f0(z['full'][1])} · {st_} {'★' * max(len(z['fam']), 1)}"
                        + (f" {z['prob']:.0f}%" if "prob" in z else ""))
    sides[True].sort(key=lambda z: z["full"][0])                     # upar wale: paas se door
    sides[False].sort(key=lambda z: -z["full"][1])                   # neeche wale: paas se door
    title = "PROB"
    p16 = p84 = pu = None
    if dens:
        K, f, cdf, h = dens["K"], dens["f"], dens["cdf"], dens["h"]
        p16, p50, p84 = (float(np.interp(q, cdf, K)) for q in (0.16, 0.5, 0.84))
        pk = float(K[int(np.argmax(f))])
        pu = 100 * float(1 - np.interp(spot, K, cdf, left=0.0, right=1.0))
        zones.append({"name": "68% BAND", "sup": False, "full": (p16, p84), "color": "#60a5fa", "alpha": 0.07,
                      "lab": f"68% दायरा · expiry पर भाव यहीं रहने की संभावना 68% · {f0(p16)}–{f0(p84)}"})
        zones.append({"name": "PEAK", "sup": False, "full": (pk - h / 2, pk + h / 2), "color": "#d97706", "alpha": 0.12,
                      "lab": f"सबसे संभावित भाव · {f0(pk - h / 2)}–{f0(pk + h / 2)}"})
        title = (f"PROB · expiry पर भाव ऊपर {pu:.0f}% / नीचे {100 - pu:.0f}% · 68% दायरा {f0(p16)}–{f0(p84)} · बीच का भाव {f0(p50)}"
                 + ("" if dens["cover"] >= 0.7 else " (chain chhoti, andaza)"))
    # ---- Entry / SL / Target (zone ke levels se; salaah nahi) ----
    buf = max(spot * 0.0005, 8.0)
    plans = {}
    dem = [z for z in sides[False] if z["full"][1] <= spot + buf]      # spot ke neeche / paas ke support
    sup_ = [z for z in sides[True] if z["full"][0] >= spot - buf]

    def _buy_plan(z):
        ent, sl = min(z["full"][1], spot), z["full"][0] - buf
        tg = sorted(x["full"][0] for x in sides[True] if x["full"][0] > ent)
        if not tg and p84:
            tg = [p84]
        if tg and ent > sl:
            return {"ent": ent, "sl": sl, "tg": tg, "rr": (tg[0] - ent) / (ent - sl), "wait": spot - ent}
        return None

    def _sell_plan(z):
        ent, sl = max(z["full"][0], spot), z["full"][1] + buf
        tg = sorted((x["full"][1] for x in sides[False] if x["full"][1] < ent), reverse=True)
        if not tg and p16:
            tg = [p16]
        if tg and sl > ent:
            return {"ent": ent, "sl": sl, "tg": tg, "rr": (ent - tg[0]) / (sl - ent), "wait": ent - spot}
        return None

    def _top2(cands, mk, key):
        # sabse majboot zone pehle, phir agla alag zone (entry kam se kam buf door) -> 2 entry tak
        out = []
        for z in sorted(cands, key=key, reverse=True):
            pl = mk(z)
            if pl and all(abs(pl["ent"] - q["ent"]) >= buf for q in out):
                out.append(pl)
            if len(out) == 2:
                break
        return out

    b2 = _top2(dem, _buy_plan, lambda z: (len(z["fam"]), z["n"], z["full"][1]))
    if b2:
        plans["BUY"] = dict(b2[0], alt=(b2[1] if len(b2) > 1 else None))
    s2 = _top2(sup_, _sell_plan, lambda z: (len(z["fam"]), z["n"], -z["full"][0]))
    if s2:
        plans["SELL"] = dict(s2[0], alt=(s2[1] if len(s2) > 1 else None))
    # kis taraf: jahan jokhim:fayda behtar; expiry ki sambhavna (ऊपर/neeche) ka jhukav saath dekhte hain
    best, why = None, "कोई साफ़ तरफ़ नहीं"
    if plans:
        tilt = None
        if dens:
            tilt = "BUY" if pu >= 55 else ("SELL" if pu <= 45 else None)
        sc = {k: v["rr"] * (1.25 if tilt == k else (0.8 if tilt and tilt != k else 1.0)) for k, v in plans.items()}
        order = sorted(sc, key=lambda k: -sc[k])
        if len(order) == 1 or sc[order[0]] >= sc[order[1]] * 1.1:
            best = order[0]
            why = f"सुझाव: {best} (जोखिम:फ़ायदा 1:{plans[best]['rr']:.1f})" + ("" if plans[best]["rr"] >= 1 else " – फ़ायदा कम, रुकना बेहतर")
        else:
            why = "दोनों तरफ़ बराबर – भाव ज़ोन पर आने का इंतज़ार"
    title = f"{why} · " + title
    return zones, title, plans


def plans_from_zones(zs, spot, lo_t=None, hi_t=None):
    """Kisi bhi tarike ke zones se BUY / SELL (entry, exit=SL, target). zs: [{sup, full:(lo,hi), s:taakat}].
    PROB wale plan jaisa hi rule: neeche ke support se BUY, upar ke resistance se SELL; target samne wale zone par."""
    spot = float(spot)
    buf = max(spot * 0.0005, 8.0)
    sides = {True: [z for z in zs if z["sup"]], False: [z for z in zs if not z["sup"]]}
    dem = [z for z in sides[False] if z["full"][1] <= spot + buf]
    sup_ = [z for z in sides[True] if z["full"][0] >= spot - buf]

    def _buy(z):
        ent, sl = min(z["full"][1], spot), z["full"][0] - buf
        tg = sorted(x["full"][0] for x in sides[True] if x["full"][0] > ent)
        if not tg and hi_t:
            tg = [hi_t]
        if tg and ent > sl:
            return {"ent": ent, "sl": sl, "tg": tg, "rr": (tg[0] - ent) / (ent - sl)}
        return None

    def _sell(z):
        ent, sl = max(z["full"][0], spot), z["full"][1] + buf
        tg = sorted((x["full"][1] for x in sides[False] if x["full"][1] < ent), reverse=True)
        if not tg and lo_t:
            tg = [lo_t]
        if tg and sl > ent:
            return {"ent": ent, "sl": sl, "tg": tg, "rr": (ent - tg[0]) / (sl - ent)}
        return None

    def _top2(cands, mk, key):
        out = []
        for z in sorted(cands, key=key, reverse=True):
            pl = mk(z)
            if pl and all(abs(pl["ent"] - q["ent"]) >= buf for q in out):
                out.append(pl)
            if len(out) == 2:
                break
        return out

    plans = {}
    b2 = _top2(dem, _buy, lambda z: (z.get("s", 1), z["full"][1]))
    if b2:
        plans["BUY"] = dict(b2[0], alt=(b2[1] if len(b2) > 1 else None))
    s2 = _top2(sup_, _sell, lambda z: (z.get("s", 1), -z["full"][0]))
    if s2:
        plans["SELL"] = dict(s2[0], alt=(s2[1] if len(s2) > 1 else None))
    return plans


def confluence_plans(all_plans, spot):
    """Sab tarikon ke plan milao: jahan 2+ alag tarikon ki ENTRY paas-paas ho wahi Confluence (entry/exit/target = beech ka bhaav)."""
    import statistics as _st
    spot = float(spot)
    tol = max(spot * 0.001, 15.0)
    out = {}
    for side in ("BUY", "SELL"):
        items = []
        for m, pl in all_plans.items():
            p = (pl or {}).get(side)
            for q in ([p, p.get("alt")] if p else []):
                if q:
                    items.append((q["ent"], m, q))
        items.sort(key=lambda x: x[0])
        clusters, cur = [], []
        for it in items:
            if cur and it[0] - cur[0][0] > tol:
                clusters.append(cur)
                cur = []
            cur.append(it)
        if cur:
            clusters.append(cur)
        res = []
        for cl in clusters:
            ms = {m for _, m, _ in cl}
            if len(ms) < 2:
                continue
            res.append({"ent": _st.median(q["ent"] for _, _, q in cl), "sl": _st.median(q["sl"] for _, _, q in cl),
                        "tg": [_st.median(q["tg"][0] for _, _, q in cl)], "n": len(ms),
                        "note": f"{len(ms)}/{len(all_plans)} मिले", "alt": None})
        res.sort(key=lambda r: (-r["n"], abs(r["ent"] - spot)))
        if res:
            out[side] = dict(res[0], alt=(res[1] if len(res) > 1 else None))
    return out


PLAN_JS = r"""
<script>
window.__cid = 'plan';
var box = document.getElementById('pl'), lastH = null;
function fitPlan(){
  try {
    var fe = window.frameElement; if (!fe) return;
    var h = Math.max(2, Math.ceil(box.getBoundingClientRect().height) + 2);
    if (Math.abs(fe.offsetHeight - h) <= 1) return;
    fe.style.height = h + 'px'; fe.setAttribute('height', h);
    var c = fe.closest ? fe.closest('[data-testid="stElementContainer"]') : null;
    if (c) { c.style.minHeight = h + 'px'; c.__mh = h; }
  } catch (e) {}
}
function morph(a, b){
  if (a.nodeType !== b.nodeType || a.nodeName !== b.nodeName) { a.parentNode.replaceChild(b, a); return; }
  if (a.nodeType !== 1) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
  var i, at;
  for (i = a.attributes.length - 1; i >= 0; i--) { at = a.attributes[i].name; if (!b.hasAttribute(at)) a.removeAttribute(at); }
  for (i = 0; i < b.attributes.length; i++) { at = b.attributes[i]; if (a.getAttribute(at.name) !== at.value) a.setAttribute(at.name, at.value); }
  morphKids(a, b);
}
function morphKids(a, b){
  var x = Array.prototype.slice.call(a.childNodes), y = Array.prototype.slice.call(b.childNodes), i;
  for (i = 0; i < y.length; i++) { if (i < x.length) morph(x[i], y[i]); else a.appendChild(y[i]); }
  for (i = y.length; i < x.length; i++) a.removeChild(x[i]);
}
window.__update = function(p){
  if (p.html === lastH) return;
  var first = (lastH === null); lastH = p.html;
  if (first) box.innerHTML = p.html;
  else { var nx = document.createElement('div'); nx.innerHTML = p.html; morphKids(box, nx); }
  fitPlan(); setTimeout(fitPlan, 120);
};
</script>"""


def plan_shell_html():
    """BUY / SELL box ka pakka dhancha: kabhi reload nahi hota, sirf andar ke number badalte hain (screen hilti nahi)."""
    return ("<style>html,body{margin:0;background:transparent;overflow:hidden;font-family:Arial,Helvetica,sans-serif}</style>"
            "<div id='pl'></div>" + PLAN_JS)


def plan_box_html(plans):
    """PROB view: Chart ke upar BUY aur SELL plan, bold aur halke rang mein (entry = neela, exit = laal, target = hara)."""
    f0 = lambda v: f"{v:,.0f}"
    dk = _dark()
    chip = ("display:inline-flex;flex-direction:column;align-items:center;justify-content:center;min-width:90px;flex:1 1 90px;"
            "box-sizing:border-box;padding:10px 4px;border-radius:999px;line-height:1.1")
    # (background, border, text): halke tint + patla border + gehra text, taaki rang kam gaadha dikhe
    tone = ({"ent": ("rgba(59,130,246,.20)", "#3b82f6", "#bfdbfe"), "ex": ("rgba(239,68,68,.20)", "#ef4444", "#fecaca"),
             "tg": ("rgba(34,197,94,.20)", "#22c55e", "#bbf7d0")} if dk else
            {"ent": ("#eff6ff", "#93c5fd", "#1d4ed8"), "ex": ("#fef2f2", "#fca5a5", "#b91c1c"),
             "tg": ("#f0fdf4", "#86efac", "#15803d")})

    def one(lbl, val, k):
        # 100% badge (.pb.q100) wala look: gehra fill + peela text + peela border + gol pill + bahar gehra ring
        return (f"<div style='{chip};background:linear-gradient(180deg,#4b5563 0%,#1f2937 45%,#0b1220 100%);border:3px solid #fde047;color:#fde047;"
                f"box-shadow:inset 0 3px 0 rgba(255,255,255,.28),inset 0 -4px 6px rgba(0,0,0,.55),0 6px 0 #a16207,0 10px 14px rgba(0,0,0,.40);"
                f"margin-bottom:6px'>"
                f"<span style='font-size:15px;font-weight:800;letter-spacing:.3px;color:#fef08a !important;-webkit-text-fill-color:#fef08a;text-shadow:none'>{lbl}</span>"
                f"<span style='font-size:36px;font-weight:900;color:#fde047 !important;-webkit-text-fill-color:#fde047;text-shadow:0 2px 0 #000'>{val}</span></div>")

    def row(tag, tcol, row_bg, row_bd, p, num=""):
        sub = (f"<div style='background:linear-gradient(180deg,#fef08a,#facc15);color:#111827;font-size:clamp(16px,2.4vw,20px);font-weight:900;margin-top:6px;padding:2px 10px;"
               f"border-radius:999px;box-shadow:inset 0 2px 0 rgba(255,255,255,.7),0 3px 0 #a16207'>{num}</div>") if num else ""
        pill = (f"<div style='background:linear-gradient(180deg,#4b5563 0%,#1f2937 45%,#0b1220 100%);color:#fde047;border:3px solid #fde047;text-shadow:0 2px 3px rgba(0,0,0,.7);"
                f"box-shadow:inset 0 3px 0 rgba(255,255,255,.28),inset 0 -4px 6px rgba(0,0,0,.55),0 6px 0 #a16207,0 10px 14px rgba(0,0,0,.40);font-weight:900;font-size:clamp(20px,3.2vw,28px);line-height:1.2;padding:10px 12px;border-radius:999px;"
                f"min-width:clamp(92px,14vw,130px);flex:0 0 auto;white-space:nowrap;box-sizing:border-box;text-align:center'>{tag}{sub}</div>")
        if p and not p.get("na"):
            chips = one("एंट्री", f0(p["ent"]), "ent") + one("एग्जिट", f0(p["sl"]), "ex") + one("टारगेट", f0(p["tg"][0]), "tg")
        else:
            chips = f"<div style='font-size:{'15px' if (p and p.get('why')) else '21px'};font-weight:900;color:{'#fff' if dk else tcol}'>{(p or {}).get('why') or '—'}</div>"
        return (f"<div style='display:flex;flex-wrap:wrap;align-items:center;gap:6px;background:linear-gradient(180deg,rgba(255,255,255,.55),transparent 40%),{row_bg};border:2px solid {row_bd};"
                f"box-shadow:inset 0 2px 0 rgba(255,255,255,.6),0 5px 0 {row_bd},0 9px 14px rgba(0,0,0,.25);margin-bottom:8px;"
                f"border-left:8px solid {row_bd};border-radius:999px;padding:6px 10px;margin-top:6px'>{pill}{chips}</div>")

    buy_bg, sell_bg = ("#14532d", "#7f1d1d") if dk else ("#f0fdf4", "#fef2f2")
    def rows(tag, tcol, bg, bd, p):
        alt = p.get("alt") if p else None
        if not alt and not (p and p.get("note")):
            return row(tag, tcol, bg, bd, p)
        return (row(tag, tcol, bg, bd, p, p.get("note") or "#1")
                + (row(tag, tcol, bg, bd, alt, alt.get("note") or "#2") if alt else ""))

    _sc = plans.get("_scn")
    _head = (f"<div style='font-size:16px;font-weight:800;color:{_sc[2] if not dk else '#e5e7eb'};margin:4px 2px 0'>"
             f"{('सिनेरियो ' if isinstance(_sc[0], int) else '')}{_sc[0]} · {_sc[1]}</div>") if _sc else ""
    return (_head + rows("▲ BUY", "#15803d", buy_bg, "#16a34a", plans.get("BUY"))
            + rows("▼ SELL", "#b91c1c", sell_bg, "#dc2626", plans.get("SELL")))


def deep_sources(df, spot, ana, n_strikes, wk=None, day=None):
    """DEEP view ke liye sab tarikon ke level: PIN (max pain), OI badlav, IV max, PCR, Gamma flip, वीकली aur 1 दिन ki range.
    Wapas: (extra, info). extra = [(naam, lo, hi), ...] — combo_zones ke baaki tarikon (VI, M1, M2, OI, LIQ) ke saath milenge."""
    spot = float(spot)
    pad = spot * 0.0006
    pts = lambda nm, k: (nm, float(k) - pad, float(k) + pad)
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call OI Chg", "Put OI Chg"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) if c in d.columns else 0.0
    d = d.sort_values("Strike").reset_index(drop=True)
    extra, info = [], {}
    try:                                                              # PIN = max pain
        mp = float(str(ana.get("max_pain")).replace(",", ""))
        extra.append(pts("PIN", mp)); info["pin"] = mp
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    try:                                                              # OIΔ: sabse zyada naya Call OI (resistance) / Put OI (support)
        if d["Call OI Chg"].max() > 0:
            extra.append(pts("OIΔ", d.loc[d["Call OI Chg"].idxmax(), "Strike"]))
        if d["Put OI Chg"].max() > 0:
            extra.append(pts("OIΔ", d.loc[d["Put OI Chg"].idxmax(), "Strike"]))
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    try:                                                              # IVx: sabse zyada IV wala strike
        iv = iv_max_info(df, spot, n_strikes)
        if iv:
            extra.append(pts("IVx", iv["strike"]))
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    try:                                                              # PCR: strike-wise Put/Call OI (sabse zyada = support, sabse kam = resistance)
        ai = int((d["Strike"] - spot).abs().idxmin())
        v = d.iloc[max(ai - n_strikes, 0): ai + n_strikes + 1]
        v = v[(v["Call OI"] > 0) & (v["Put OI"] > 0)]
        big = max(float(v["Call OI"].max()), float(v["Put OI"].max())) * 0.15 if len(v) else 0
        v = v[(v["Call OI"] + v["Put OI"]) > big]                      # bahut patle OI wale strike ka PCR nahi ginte
        if len(v) >= 3:
            pc = v["Put OI"] / v["Call OI"]
            extra.append(pts("PCR", v.loc[pc.idxmax(), "Strike"]))
            extra.append(pts("PCR", v.loc[pc.idxmin(), "Strike"]))
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    try:                                                              # Gamma flip
        fl = gamma_profile(df, spot)
        if fl[0]:
            extra.append(pts("FLIP", fl[0]))
        info["gnet"] = fl[1]
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    if wk:                                                            # वीकली range
        extra += [pts("WK", wk[0]), pts("WK", wk[1])]
    if day:                                                           # 1 दिन range
        extra += [pts("DAY", day[0]), pts("DAY", day[1])]
    q = None
    try:
        q = atm_straddle(df, spot)
    except Exception as _hx:
        _dbg("deep_sources", _hx)
    info.update(pcr=ana.get("pcr"), theta=(q or {}).get("theta"), vega=(q or {}).get("vega"))
    return extra, info


def deep_title(info, n_src):
    bits = [f"DEEP · {n_src} tarike"]
    try:
        bits.append(f"PCR {float(info['pcr']):.2f}")
    except Exception as _hx:
        _dbg("deep_title", _hx)
    if info.get("pin"):
        bits.append(f"Pin {info['pin']:.0f}")
    if info.get("gnet"):
        bits.append("Γ Call bhaari" if info["gnet"] > 0 else "Γ Put bhaari")
    if info.get("theta"):
        bits.append(f"Θ {-abs(info['theta']):.0f}/din")
    if info.get("vega"):
        bits.append(f"Vega {abs(info['vega']):.0f}")
    return " · ".join(bits)


def atm_straddle(df, spot):
    """ATM strike ka Call LTP + Put LTP: expiry tak ke move ki bazaar wali keemat."""
    r = df.loc[(df["Strike"] - spot).abs().idxmin()]
    ce, pe = float(r["Call LTP"]), float(r["Put LTP"])
    if not (ce > 0 and pe > 0):
        return None
    k = float(r["Strike"])
    g = lambda c: float(r.get(c, 0) or 0)
    return {"k": k, "ce": ce, "pe": pe, "val": ce + pe, "lo": k - ce - pe, "hi": k + ce + pe,
            "theta": g("Call Theta") + g("Put Theta"), "vega": g("Call Vega") + g("Put Vega")}


def atm_window(df, spot, n):
    """ATM ke upar-niche n strikes."""
    d = df.sort_values("Strike").reset_index(drop=True)
    i = int((d["Strike"] - spot).abs().idxmin())
    return d.iloc[max(i - n, 0): i + n + 1].reset_index(drop=True)


def wall_shift(df, prev, now):
    """Sabse badi Call OI / Put OI strike; badle to purani strike aur samay yaad rakho."""
    state = {}
    for side in ("Call", "Put"):
        col = df[f"{side} OI"].astype(float)
        old = prev.get(side)
        if not col.max() > 0:
            if old:
                state[side] = old
            continue
        k = float(df.loc[col.idxmax(), "Strike"])
        w = {"k": k, "from": None, "time": None}
        if old:
            w = dict(old) if old["k"] == k else {"k": k, "from": old["k"], "time": now}
        state[side] = w
    return state


def wall_bar_html(walls):
    """Button wali line ke left mein: sabse badi OI wall (call / put)."""
    out = []
    for side, nm, col in (("Call", "कॉल वॉल", "#b91c1c"), ("Put", "पुट वॉल", "#15803d")):
        w = (walls or {}).get(side)
        if not w:
            continue
        arrow = "" if w["from"] is None else (" ▲" if w["k"] > w["from"] else " ▼")
        out.append(f"<div>🧱 <b style='color:{col}'>{nm} {fs(w['k'])}{arrow}</b></div>")
    return "".join(out)


def straddle_strip_html(q):
    """Charts ke upar: ATM straddle aur expiry tak ki range."""
    dk = _dark()
    bg, fg, bd = ("#1e293b", "#e5e7eb", "#334155") if dk else ("#f1f5f9", "#1e293b", "#cbd5e1")
    return (f"<div style='background:{bg};color:{fg};border:1px solid {bd};border-radius:10px;padding:5px 10px;font-size:12px;line-height:1.5;margin:2px 0'>"
            f"📏 <b>ATM स्ट्रैडल · {fs(q['k'])}</b> : कॉल <b>{q['ce']:.1f}</b> + पुट <b>{q['pe']:.1f}</b> = <b>{q['val']:.1f}</b>"
            f" · एक्सपायरी तक रेंज: <b style='color:#15803d'>{q['lo']:,.0f}</b> से <b style='color:#b91c1c'>{q['hi']:,.0f}</b></div>")


def chain_summary_html(straddle, walls, n=None, notes=()):
    """Option chain ke upar ki patti (Hindi): Straddle, Theta/Vega, Gamma, OI Wall aur chetavani."""
    def row(icon, title, body, color="#1e293b", bg="#ffffff", border="#e2e8f0"):
        return (f"<div style='display:flex;gap:6px;align-items:flex-start;background:{bg};border:1px solid {border};"
                f"border-radius:8px;padding:4px 7px;margin-top:3px'><div style='font-size:14px;line-height:1.3'>{icon}</div>"
                f"<div style='flex:1;min-width:0'><div style='font-size:10px;font-weight:700;color:#64748b'>{title}</div>"
                f"<div style='font-size:12px;line-height:1.35;color:{color}'>{body}</div></div></div>")
    rows = []
    if straddle:
        q = straddle
        rows.append(row("📏", f"ATM स्ट्रैडल · {fs(q['k'])}",
                        f"कॉल <b>{q['ce']:.1f}</b> + पुट <b>{q['pe']:.1f}</b> = <b>{q['val']:.1f}</b><br>"
                        f"एक्सपायरी तक रेंज: <b style='color:#15803d'>{q['lo']:,.0f}</b> से <b style='color:#b91c1c'>{q['hi']:,.0f}</b>"))
        if q.get("theta") or q.get("vega"):
            rows.append(row("⏳", "थीटा और वेगा",
                            f"<b>Θ थीटा:</b> {abs(q['theta']):.1f} पॉइंट/दिन (≈{abs(q['theta']) / 6.25:.1f}/घंटा) घटेगा · "
                            f"<b>वेगा:</b> {q['vega']:.1f} (IV +1% पर बढ़ेगा)"))
    for kind, html in notes:
        if kind == "gamma":
            rows.append(row("🌀", "गामा", html))
        else:
            rows.append(row("⚠️", "ध्यान दें", html, "#92400e", "#fffbeb", "#fcd34d"))
    wall_html = []
    for side, nm, col in (("Call", "कॉल वॉल", "#b91c1c"), ("Put", "पुट वॉल", "#15803d")):
        w = (walls or {}).get(side)
        if not w:
            continue
        txt = f"<b style='color:{col}'>{nm} {fs(w['k'])}</b>"
        if w["from"] is not None:
            txt += f" {'▲' if w['k'] > w['from'] else '▼'} <span style='color:#64748b'>(पहले {fs(w['from'])}, {w['time']})</span>"
        wall_html.append(txt)
    if wall_html:
        rows.append(row("🧱", f"सबसे बड़ी OI वॉल (ATM ±{n} स्ट्राइक)" if n else "सबसे बड़ी OI वॉल", "<br>".join(wall_html)))
    if not rows:
        return ""
    return ("<div style='background:#f1f5f9;border:1px solid #cbd5e1;border-radius:10px;padding:2px 6px 6px 6px;margin:2px 0'>"
            "<div style='font-size:12px;font-weight:800;color:#0f172a;padding:3px 2px 0 2px'>📊 ऑप्शन चेन सारांश</div>" + "".join(rows) + "</div>")


def strike_extra_tags(strikes, ana):
    """Strike ke niche chhote tag: COMBO zone (⭐S / ⭐D) aur khiski hui OI wall."""
    out = {}
    ks = [float(x) for x in strikes]
    seen = set()
    for z in sorted((ana or {}).get("combo") or [], key=lambda q: -q["n"]):
        mid = sum(z["full"]) / 2
        k = min(ks, key=lambda x: abs(x - mid))
        gap = min([b - a for a, b in zip(ks, ks[1:]) if b > a] or [0])
        if abs(k - mid) > gap:                       # zone table ki strikes se bahar
            continue
        cls, word = ("s", "S") if z["sup"] else ("d", "D")
        if (k, cls) in seen:                         # ek strike par ek hi tag (sabse zyada milan wala)
            continue
        seen.add((k, cls))
        out.setdefault(k, []).append(f'<div class="cz {cls}">⭐{word} {z["n"]}/5</div>')
    dol = (ana or {}).get("dol") or {}
    for q in (ana or {}).get("liq") or []:
        k = float(q["strike"])
        if k not in ks:
            continue
        bits = []
        if q.get("tap"):
            bits.append("Untapped" if q["tap"] == "Untapped" else "Tapped")
        if q.get("depth") == "Thin":
            bits.append("Thin")
        if q.get("slip"):
            bits.append("Slip")
        isdol = any(v is not None and float(v["strike"]) == k for v in dol.values())
        out.setdefault(k, []).append(f'<div class="cz l">{"🎯DOL " if isdol else "💧"}{q["score"]:.0f}%{(" · " + " · ".join(bits)) if bits else ""}</div>')
    for side, w in ((ana or {}).get("walls") or {}).items():
        if w["from"] is not None:
            out.setdefault(w["k"], []).append(f'<div class="cz w">{side[0]}-WALL {"▲" if w["k"] > w["from"] else "▼"}</div>')
    return out


def zone_alerts(zones, spot, c5, now, state, near=None):
    """zones: [(source, naam, lo, hi)]. Wapas: (chart ki patti ke item, bolne wale naye alert).
    Sthiti: toota (aakhri band 5 min candle zone ke doosri taraf nikli) > andar > paas."""
    near = near if near is not None else float(spot) * 0.0008          # Nifty par lagbhag 20 point
    done = c5[c5["time"] + pd.Timedelta(minutes=5) <= pd.Timestamp(now)] if c5 is not None and not c5.empty else None
    closes = [float(x) for x in done["close"]] if done is not None else []
    seen = state.setdefault("seen", [])
    items, speak = [], []
    for src, name, lo, hi in zones:
        side = lambda v: 1 if v > hi else (-1 if v < lo else 0)
        kind, way = None, 0
        if len(closes) >= 2 and side(closes[-1]) != 0:
            cur = side(closes[-1])
            before = next((side(v) for v in reversed(closes[:-1]) if side(v) != 0), 0)
            if before == -cur and side(closes[-2]) != cur:
                kind, way = "broke", cur
        if kind is None:
            if lo <= spot <= hi:
                kind = "in"
            elif min(abs(spot - lo), abs(spot - hi)) <= near:
                kind = "near"
        if kind is None:
            continue
        word = " ".join(name.split()[:2])                             # SUPPLY 1 / DEMAND 2
        rng = f"{lo:,.0f}–{hi:,.0f}"
        hsrc = "कॉम्बो" if src == "COMBO" else "एम टू"
        hword = word.replace("SUPPLY", "सप्लाई").replace("DEMAND", "डिमांड")
        if kind == "broke":
            arrow, where = ("⬆", "ऊपर") if way > 0 else ("⬇", "नीचे")
            text = f"🔴 ज़ोन टूटा {arrow} {src} {rng}"
            voice = f"ध्यान दें, {hsrc} ज़ोन {lo:.0f} से {hi:.0f}, 5 मिनट की कैंडल {where} बंद हुई है।"
        elif kind == "in":
            text = f"🟠 ज़ोन के अंदर: {src} {word} {rng}"
            voice = f"ध्यान दें, प्राइस {hsrc} {hword} ज़ोन के अंदर है, {lo:.0f} से {hi:.0f}।"
        else:
            text = f"🟡 पास आ रहा है: {src} {word} {rng}"
            voice = f"ध्यान दें, प्राइस {hsrc} {hword} ज़ोन के पास है, {lo:.0f} से {hi:.0f}।"
        items.append({"kind": kind, "text": text})
        mid = (lo + hi) / 2
        tag = f"{src}|{kind}|{way}"
        if not any(t == tag and abs(m - mid) <= float(spot) * 0.002 for t, m in seen):   # ek hi baat dobara nahi
            seen.append((tag, mid))
            speak.append(voice)
    items.sort(key=lambda x: {"broke": 0, "in": 1, "near": 2}[x["kind"]])
    return items[:4], speak


def run_zone_alerts(ana, spot, c5):
    """Market time mein (ya pichhle din ke replay mein) COMBO aur M2 zone ke alert."""
    ana["zalerts"] = []
    if c5 is None or c5.empty or c5["time"].iloc[-1].date() != chart_day:
        return []
    if chart_day == today_ist():
        now = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
        if not dt_time(9, 15) <= now.time() <= dt_time(15, 35):
            return []
    else:
        now = pd.Timestamp(datetime.combine(chart_day, cur_past_t()))
    zones = [("COMBO", z["name"], float(z["full"][0]), float(z["full"][1])) for z in ana.get("combo") or []]
    state = st.session_state.setdefault("zalert_state", {}).setdefault(f"{inst_name}|{chart_day}", {})
    ana["zalerts"], speak = zone_alerts(zones, float(spot), c5, now, state)
    return speak


@st.cache_resource
def zone_record_store():
    """Zone result record: server ki memory mein (page reload par bana rehta hai, app restart par saaf)."""
    return {}


def record_zone_results(zones, spot, c5, now, st_):
    """Zone chhua to 'test' likho; baad ki band 5 min candle se faisla: Palta ya Toota.
    zones: [(source, naam, lo, hi)]. Sirf wahi zone gine jate hain jo candle shuru hote waqt app mein the (baad mein bane zone nahi)."""
    now = pd.Timestamp(now)
    snaps = st_.setdefault("snaps", {})
    tests = st_.setdefault("tests", [])
    snaps.setdefault(now.floor("5min"), (now, list(zones)))
    if c5 is None or c5.empty:
        return tests
    gap = float(spot) * 0.0008                                        # palatne ke liye zone se itna door band ho
    c = c5.reset_index(drop=True)
    for i in range(1, len(c)):
        t0 = c["time"].iloc[i]
        if now < t0 + pd.Timedelta(minutes=5, seconds=20) or (st_.get("last") is not None and t0 <= st_["last"]):
            continue
        st_["last"] = t0
        prev, hi_, lo_, close = (float(c["close"].iloc[i - 1]), float(c["high"].iloc[i]),
                                 float(c["low"].iloc[i]), float(c["close"].iloc[i]))
        snap = snaps.get(t0)
        if snap and snap[0] <= t0 + pd.Timedelta(seconds=90):
            for src, name, lo, hi in snap[1]:
                frm = 1 if prev > hi else (-1 if prev < lo else 0)    # +1 upar se aaya, -1 niche se
                if not frm or not (lo_ <= hi and hi_ >= lo):
                    continue
                mid = (lo + hi) / 2
                if any(x["Result"] == "Chal raha" and x["Source"] == src and abs((x["Low"] + x["High"]) / 2 - mid) <= float(spot) * 0.002
                       for x in tests):
                    continue
                tests.append({"Time": f"{t0:%H:%M}", "Source": src, "Zone": " ".join(name.split()[:2]), "Low": round(lo, 2),
                              "High": round(hi, 2), "Aaya": "upar se" if frm > 0 else "niche se", "Result": "Chal raha",
                              "Faisla": "", "_from": frm})
        for x in tests:                                               # khule test ka faisla is candle ke close se
            if x["Result"] != "Chal raha":
                continue
            f = x["_from"]
            if (f > 0 and close < x["Low"]) or (f < 0 and close > x["High"]):
                x["Result"] = "Toota"
            elif (f > 0 and close > x["High"] + gap) or (f < 0 and close < x["Low"] - gap):
                x["Result"] = "Palta"
            else:
                continue
            x["Faisla"] = f"{t0 + pd.Timedelta(minutes=5):%H:%M}"
    if now.time() >= dt_time(15, 31):
        for x in tests:
            if x["Result"] == "Chal raha":
                x["Result"] = "Faisla nahi"
    for k in sorted(snaps)[:-6]:
        snaps.pop(k)
    return tests


@st.cache_resource
def background_recorder():
    """Server par ek hi background thread: browser band ho tab bhi har 20 second mein zone record karta hai.
    job har page run par naya diya jata hai (naya token / naya code apne aap lag jata hai)."""
    reg = {"job": None, "status": "shuru ho raha hai", "hist": {}, "lock": threading.Lock()}

    def loop():
        while True:
            try:
                if reg["job"]:
                    reg["status"] = reg["job"](reg)
            except Exception as e:
                reg["status"] = f"🔴 error: {str(e)[:120]}"
            time.sleep(20)

    threading.Thread(target=loop, daemon=True, name="zone-recorder").start()
    return reg


def purge_old_records(store, today):
    """Pichhle dinon ka record apne aap delete: sirf aaj ka rakho."""
    for key in list(store):
        if key.rsplit("|", 1)[1] != str(today):
            store.pop(key, None)


def ist_now():
    return pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)


def background_step(reg):
    """Background ki ek jaanch. Wapas: status ki line."""
    now = ist_now()
    store = zone_record_store()
    with reg["lock"]:
        purge_old_records(store, now.date())
    for key in list(reg["hist"]):
        if not key.endswith(str(now.date())):
            reg["hist"].pop(key, None)
    tag = f"{inst_name} · {now:%H:%M}"
    if now.weekday() >= 5 or not dt_time(9, 15) <= now.time() <= dt_time(15, 35):
        return f"⚪ market band ({tag})"
    c, src, _err = fetch_candles(inst_key)
    if src != "intraday" or c.empty or c["time"].iloc[-1].date() != now.date():
        return f"🟡 aaj ka candle data nahi ({tag}). Chhutti ya token check karein."
    df, spot = fetch_option_chain(inst_key, expiry_date)
    if df.empty or not spot:
        return f"🔴 option chain nahi mila ({tag}). Token / expiry check karein."
    _ct = c[c["time"].dt.date == now.date()]
    ana = analyze(df, spot, zone_pts, None,
                  float(_ct["high"].max()) if not _ct.empty else None, float(_ct["low"].min()) if not _ct.empty else None)
    ana["vi"] = volume_iv_levels(df, spot, vi_mode.startswith("IV"))
    c5 = day_5m_candles(c, src)
    combo = build_combo(df, spot, ana, n_strikes, c5, hist=reg["hist"])
    zones = [(src_, z["name"], float(z["full"][0]), float(z["full"][1]))
             for src_, zs in (("COMBO", combo), ("M2", ana.get("m2") or [])) for z in zs]
    state = reg.setdefault("alerts", {}).setdefault(f"{inst_name}|{expiry_date}|{now.date()}", {})
    for msg in zone_alerts(zones, float(spot), c5, now, state)[1]:
        tg_alert(f"{inst_name} {now:%H:%M}: {msg}")
    with reg["lock"]:
        record_zone_results(zones, float(spot), c5, now, store.setdefault(f"{inst_name}|{now.date()}", {}))
    return f"🟢 chalu ({tag})"


def zone_record_rows(store, inst):
    rows = []
    for key in sorted(store):
        name, day = key.rsplit("|", 1)
        if name == inst:
            rows += [dict({"Date": day}, **{k: v for k, v in x.items() if not k.startswith("_")}) for x in store[key].get("tests", [])]
    return rows


def zone_record_counts(rows):
    out = []
    for src in ("COMBO", "M2"):
        t = [r for r in rows if r["Source"] == src]
        p_ = sum(r["Result"] == "Palta" for r in t)
        b_ = sum(r["Result"] == "Toota" for r in t)
        out.append(f"**{src}:** {len(t)} baar chhua · ✅ {p_} palta · ❌ {b_} toota")
    return "  \n".join(out)


def zone_record_pdf(rows, inst, day):
    """Record ki PDF (A4), bina kisi extra library ke."""
    def esc(v):
        t = str(v).encode("latin-1", "replace").decode("latin-1")
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def text(x, y, v, size=10, bold=False, rgb="0 0 0"):
        return f"BT /{'F2' if bold else 'F1'} {size} Tf {rgb} rg {x} {y} Td ({esc(v)}) Tj ET\n"

    cols = (("Time", 40), ("Source", 85), ("Zone", 145), ("Low", 235), ("High", 300), ("Aaya", 365), ("Result", 430), ("Faisla", 515))
    colour = {"Palta": "0.08 0.5 0.24", "Toota": "0.72 0.11 0.11"}
    per = 36
    chunks = [rows[i:i + per] for i in range(0, len(rows), per)] or [[]]
    pages = []
    for n, chunk in enumerate(chunks, 1):
        out = text(40, 800, f"Veer Zone Pro - Zone Result Record - {inst} - {day}", 14, True)
        y = 778
        if n == 1:
            for src in ("COMBO", "M2"):
                t = [r for r in rows if r["Source"] == src]
                out += text(40, y, f"{src}: {len(t)} baar chhua,  {sum(r['Result'] == 'Palta' for r in t)} palta,  "
                                   f"{sum(r['Result'] == 'Toota' for r in t)} toota", 11)
                y -= 16
        y -= 10
        out += f"0.92 0.93 0.97 rg 36 {y - 5} 523 18 re f\n"
        out += "".join(text(x, y, name, 10, True) for name, x in cols)
        y -= 18
        for r in chunk:
            for name, x in cols:
                v = r.get(name, "")
                v = f"{v:,.0f}" if name in ("Low", "High") else v
                out += text(x, y, v, 9, name == "Result", colour.get(v, "0 0 0") if name == "Result" else "0 0 0")
            out += f"0.85 0.85 0.85 RG 36 {y - 5} m 559 {y - 5} l S\n"
            y -= 17
        out += text(40, 40, "Palta / Toota 5 minute candle close se. Isme entry, stop-loss aur kharcha shamil nahi. Trade advice nahi.", 8)
        out += text(515, 25, f"Page {n}/{len(chunks)}", 8)
        pages.append(out)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for content in pages:
        data = content.encode("latin-1", "replace")
        num = len(objs) + 1
        kids.append(f"{num} 0 R")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                    f"/Contents {num + 1} 0 R >>".encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    pdf, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return pdf + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def render_zone_record():
    st.markdown("**📒 Zone Result Record** (sirf aaj ka)")
    reg = background_recorder()
    st.caption(f"Background: {reg['status']}")
    with reg["lock"]:
        store = zone_record_store()
        purge_old_records(store, ist_now().date())
        rows = zone_record_rows(store, inst_name)
    if rows:
        st.markdown(zone_record_counts(rows))
        last = pd.DataFrame(rows[-8:][::-1])
        last["Zone"] = last["Source"] + " " + last["Zone"]
        last["Result"] = last["Result"].replace({"Palta": "✅ Palta", "Toota": "❌ Toota"})
        st.markdown(html_table(last[["Time", "Zone", "Result"]], _dark()), unsafe_allow_html=True)
    else:
        st.caption("Abhi koi record nahi. Price COMBO / M2 zone ko chhuega tab banega.")
    st.download_button("📄 Aaj ka record download (PDF)", zone_record_pdf(rows, inst_name, f"{ist_now():%d-%m-%Y}") if rows else b"",
                       file_name=f"zone_record_{ist_now():%Y-%m-%d}.pdf", mime="application/pdf", key="dl_zone_pdf", disabled=not rows)
    st.download_button("📥 Aaj ka record download (CSV)", pd.DataFrame(rows).to_csv(index=False).encode("utf-8") if rows else b"",
                       file_name=f"zone_record_{ist_now():%Y-%m-%d}.csv", mime="text/csv", key="dl_zone_record", disabled=not rows)
    st.caption("Record agle din apne aap delete ho jata hai. Usi din download kar lein.")


def trading_days_to(expiry):
    """Aaj (agar weekday) se expiry tak ke trading din, kam se kam 1."""
    try:
        e = pd.Timestamp(str(expiry)).date() + timedelta(days=1)
        return max(1, int(np.busday_count(today_ist(), e)))
    except Exception:
        return 1


def greek_ranges(df, spot, td):
    """Greeks wali rang: IV, Straddle, 16-Delta, Gamma Wall (sab 'expiry tak', td trading din).
    Wapas: (zones, notes). Zone dict: name, sup, full. 3/4 milne par 'PAKKI' band."""
    spot, pad, notes = float(spot), float(spot) * 0.0002, []
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call Delta", "Put Delta", "Call Gamma", "Put Gamma"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) if c in d.columns else 0.0
    up, dn = {}, {}
    iv = atm_iv(d, spot)
    if iv > 0:
        mv = spot * iv / 100 * math.sqrt(td / 252)
        up["IV"], dn["IV"] = spot + mv, spot - mv
    else:
        notes.append("IV")
    q = atm_straddle(d, spot)
    if q:
        up["STR"], dn["STR"] = q["hi"], q["lo"]
    else:
        notes.append("Straddle")
    cu, pu = d[(d["Strike"] > spot) & (d["Call Delta"] > 0)], d[(d["Strike"] < spot) & (d["Put Delta"] < 0)]
    if len(cu) >= 3 and len(pu) >= 3:
        up["D16"] = float(cu.loc[(cu["Call Delta"] - 0.16).abs().idxmin(), "Strike"])
        dn["D16"] = float(pu.loc[(pu["Put Delta"].abs() - 0.16).abs().idxmin(), "Strike"])
    else:
        notes.append("Delta")
    ca, pa = d[d["Strike"] > spot], d[d["Strike"] < spot]
    cg, pg = ca["Call Gamma"] * ca["Call OI"], pa["Put Gamma"] * pa["Put OI"]
    flip = None
    if cg.max() > 0 and pg.max() > 0:
        up["GAM"], dn["GAM"] = float(ca.loc[cg.idxmax(), "Strike"]), float(pa.loc[pg.idxmax(), "Strike"])
        flip = gamma_profile(d, spot)[0]
    else:
        notes.append("Gamma")
    zones = []
    word = {"IV": "IV", "STR": "STR", "D16": "Δ16", "GAM": "Γ Wall"}
    tag = {"IV": "IV", "STR": "STR", "D16": "Δ", "GAM": "Γ"}
    for sup, edges in ((True, up), (False, dn)):
        for k, v in edges.items():
            zones.append({"name": f"{word[k]}", "sup": sup, "full": (v - pad, v + pad)})
        vals = sorted(edges.items(), key=lambda kv: kv[1])
        best = None
        for i in range(len(vals)):
            for j in range(i + 2, len(vals)):          # kam se kam 3 ek saath
                w = vals[j][1] - vals[i][1]
                if w <= spot * 0.01 and (best is None or (j - i, -w) > (best[0], -best[1])):
                    best = (j - i, w, i, j)
        if best:
            _, _, i, j = best
            grp = vals[i:j + 1]
            zones.append({"name": f"PAKKI {len(grp)}/{len(edges)} " + "+".join(tag[k] for k, _ in grp),
                          "sup": sup, "full": (grp[0][1] - pad * 2, grp[-1][1] + pad * 2)})
    if flip:
        zones.append({"name": "Gamma Flip", "sup": flip > spot, "full": (flip - pad, flip + pad)})
    return zones, notes


def liq_chart_data(c5, spot, vi, lv, name):
    """Chart ke '💧 LIQ' button ka data."""
    c5 = c5.reset_index(drop=True)
    if c5.empty:
        return None
    tol = max(float(spot) * 0.0006, 0.05)
    dhi, dlo = float(c5["high"].max()), float(c5["low"].min())
    rng = max(dhi - dlo, float(spot) * 0.004)
    thin = max(float(spot) * 0.0002, 0.02)
    num = (lambda v: f"{v:.0f}") if spot >= 1000 else (lambda v: f"{v:.2f}")
    areas = liquidity_areas(c5, float(spot), tol, keep=1)
    bands = []
    for q in areas:
        buy = q["kind"] == "buy"
        lo_, hi_ = q["lo"] - thin, q["hi"] + thin
        bands.append({"lo": lo_, "hi": hi_, "above": buy, "color": "#6d28d9" if buy else "#c2410c", "fill": "#7c3aed" if buy else "#ea580c",
                      "lab": f"{'BUY' if buy else 'SELL'} SIDE LIQUIDITY {num(q['lo'])}-{num(q['hi'])} (barabar {'high' if buy else 'low'})"})
    for word, v, col, fill in (("HIGH", dhi, "#6d28d9", "#7c3aed"), ("LOW", dlo, "#c2410c", "#ea580c")):
        if not any(b_["lo"] - tol <= v <= b_["hi"] + tol for b_ in bands):
            bands.append({"lo": v - thin, "hi": v + thin, "above": word == "HIGH", "color": col, "fill": fill, "lab": f"DIN KA {word} {num(v)}"})
    sweeps = [{"val": w["val"], "lab": f"Subah ka {w['word']} {num(w['val'])}: {w['time']:%H:%M} baje toota (sweep)"}
              for w in opening_sweeps(c5)]
    levels = []
    if vi:
        for key, nm, col in (("supply", "VI SUPPLY", "#be185d"), ("demand", "VI DEMAND", "#0f766e")):
            for i, (a_, b_) in enumerate(vi[key]["zones"], 1):
                levels.append({"lo": float(a_), "hi": float(b_), "color": col, "lab": f"{nm} {i}  {num(a_)}-{num(b_)}"})
    strikes = {}
    marks = [("RESISTANCE", lv["top_call"][0]), ("SUPPORT", lv["top_put"][0]), ("POI", lv["poi"])]
    if vi:
        marks = [("RESISTANCE", vi["supply"]["strike"]), ("SUPPORT", vi["demand"]["strike"])] + marks
    for nm, k in marks:
        names = strikes.setdefault(float(k), [])
        if nm not in names:
            names.append(nm)
    for k, names in strikes.items():
        col = "#15803d" if names == ["SUPPORT"] else "#b45309"
        levels.append({"lo": k, "hi": k, "color": col, "lab": f"{' + '.join(names)}  {k:g}"})
    levels.sort(key=lambda x: -x["hi"])
    up = any(x["lo"] > dhi for x in levels)
    down = any(x["hi"] < dlo for x in levels)
    lo, hi = dlo - rng * (0.22 if down else 0.14), dhi + rng * (0.2 if up else 0.08)
    flo = min([lo] + [x["lo"] - rng * 0.2 for x in levels])
    fhi = max([hi] + [x["hi"] + rng * 0.2 for x in levels])
    rows = list(c5.itertuples())
    day = c5["time"].iloc[-1]
    return {
        "sig": f"{name}|liq|{day:%Y%m%d}", "n": len(rows),
        "c": [[float(r.open), float(r.high), float(r.low), float(r.close)] for r in rows],
        "labels": [f"{r.time:%H:%M}" for r in rows],
        "tips": [f"{r.time:%d %b %H:%M}  O {r.open:.2f}  H {r.high:.2f}  L {r.low:.2f}  C {r.close:.2f}" for r in rows],
        "zones": [], "lines": [{"lab": f"SPOT {_pfmt(spot)}", "val": float(spot), "color": "#f97316", "dash": "5 4"}],
        "lo": lo, "hi": hi, "flo": flo, "fhi": fhi, "defA": 0, "defB": len(rows) - 0.1,
        "lq": {"title": f"{day:%d %b} · 5 min", "bands": bands, "sweeps": sweeps, "levels": levels, "dhi": dhi, "dlo": dlo},
    }


def pcr_window(df, spot, n):
    d = df.sort_values("Strike").reset_index(drop=True)
    ai = int((d["Strike"] - spot).abs().idxmin())
    v = d.iloc[max(ai - n, 0): ai + n + 1]
    ratio = lambda a, b: float(a) / float(b) if float(b) > 0 else 0.0
    rows = [(float(r["Strike"]), ratio(r["Put OI"], r["Call OI"])) for _, r in v.iterrows()]
    return (ratio(v["Put OI"].sum(), v["Call OI"].sum()), ratio(v["Put Vol"].sum(), v["Call Vol"].sum()), rows)


def all_in_one_svg(c, spot, vi, poi, oi_r, oi_s, liq, pcr, title):
    """c = 5 minute candles. Pure SVG (koi extra library nahi)."""
    W, left, right, top, ph = 1000, 10, 760, 50, 560
    c = c.reset_index(drop=True)
    lo, hi = float(c["low"].min()), float(c["high"].max())
    pad = max(hi - lo, spot * 0.004) * 0.12
    lo, hi = lo - pad, hi + pad
    # paas wale level range mein lao; bahut door wale sirf upar / niche list mein
    near = max((hi - lo) * 0.8, spot * 0.013)
    levels = [("POI", poi, "#d97706"), ("OI R", oi_r, "#dc2626"), ("OI S", oi_s, "#15803d")]
    if vi:
        levels += [("VOL R", vi["supply"]["strike"], "#be185d"), ("VOL S", vi["demand"]["strike"], "#0f766e")]
    for _, v, _c in levels:
        if lo - near < v < hi + near:
            lo, hi = min(lo, v - pad / 2), max(hi, v + pad / 2)
    Y = lambda p: top + (hi - p) / (hi - lo) * ph
    o = []
    def text(x, y, t, col="#111827", size=12, anchor="start", bold=True):
        o.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{col}" font-size="{size}" text-anchor="{anchor}" '
                 f'font-weight="{700 if bold else 400}" font-family="sans-serif">{t}</text>')
    def band(a, b, col, lab, opacity):
        if b < lo or a > hi:
            return
        y1, y2 = Y(min(b, hi)), Y(max(a, lo))
        o.append(f'<rect x="{left}" y="{y1:.1f}" width="{right - left}" height="{max(y2 - y1, 3):.1f}" fill="{col}" fill-opacity="{opacity}"/>')
        text(right + 6, (y1 + y2) / 2 + 4, lab, col, 11)
    off = []
    if vi:
        for key, name, col in (("supply", "VI SUPPLY", "#db2777"), ("demand", "VI DEMAND", "#0d9488")):
            for i, (a, b) in enumerate(vi[key]["zones"], 1):
                if b < lo or a > hi:
                    off.append(f"{name} {i}: {a:,.0f}-{b:,.0f}")
                band(a, b, col, f"{name} {i} {a:,.0f}-{b:,.0f}", 0.25)
    for q in liq:
        col = "#7c3aed" if q["kind"] == "buy" else "#ea580c"
        nm = "BUY LIQ" if q["kind"] == "buy" else "SELL LIQ"
        band(q["lo"] - 2, q["hi"] + 2, col, f"{nm} {q['lo']:,.0f}-{q['hi']:,.0f} (x{q['n']})", 0.35)
    merged = {}
    for name, v, col in levels:
        merged.setdefault(float(v), [[], col])[0].append(name)
    for v, (names, col) in merged.items():
        lab = f"{' + '.join(names)} {v:,.0f}"
        if lo <= v <= hi:
            o.append(f'<line x1="{left}" x2="{right}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{col}" stroke-width="2" stroke-dasharray="8 4"/>')
            text(left + 4, Y(v) - 4, lab, col)
        else:
            off.append(lab)
    n = max(len(c), 75)
    step = (right - left) / n
    for i, r in enumerate(c.itertuples()):
        x = left + step * (i + 0.5)
        col = "#16a34a" if r.close >= r.open else "#dc2626"
        o.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{Y(r.high):.1f}" y2="{Y(r.low):.1f}" stroke="{col}"/>')
        o.append(f'<rect x="{x - step * 0.35:.1f}" y="{Y(max(r.open, r.close)):.1f}" width="{step * 0.7:.1f}" '
                 f'height="{max(abs(Y(r.open) - Y(r.close)), 1):.1f}" fill="{col}"/>')
        if i % 12 == 0:
            text(x, top + ph + 16, f"{r.time:%H:%M}", "#475569", 11, "middle", False)
    o.append(f'<line x1="{left}" x2="{right}" y1="{Y(spot):.1f}" y2="{Y(spot):.1f}" stroke="#f97316" stroke-width="1.5"/>')
    text(right - 4, Y(spot) + 14, f"SPOT {spot:,.2f}", "#f97316", 12, "end")
    for k in range(6):
        p = lo + (hi - lo) * k / 5
        text(W - 6, Y(p) + 4, f"{p:,.0f}", "#475569", 11, "end", False)
    text(left, 20, title, size=16)
    oi_p, vol_p, rows = pcr
    text(left, 40, f"OI PCR {oi_p:.2f}  |  Volume PCR {vol_p:.2f}", "#1d4ed8", 13)
    y = top + ph + 40
    if off:
        text(left, y, "Chart ke bahar:", "#374151", 12)
        for j, t_ in enumerate(off):
            text(left + 10 + 330 * (j % 3), y + 18 * (j // 3 + 1), t_, "#374151", 12)
        y += 18 * ((len(off) + 2) // 3)
    # strike wise PCR (3 par cap)
    base, bh = y + 150, 100
    text(left, y + 28, "Strike wise PCR (hara: 1 se upar = support, laal: 1 se niche = resistance)")
    bw = (W - 20) / max(len(rows), 1)
    for i, (k, v) in enumerate(rows):
        x, h_ = left + bw * i, min(v, 3.0) / 3.0 * bh
        o.append(f'<rect x="{x + 3:.1f}" y="{base - h_:.1f}" width="{bw - 6:.1f}" height="{h_:.1f}" fill="{"#16a34a" if v >= 1 else "#dc2626"}"/>')
        text(x + bw / 2, base - h_ - 4, f"{v:.2f}", size=10, anchor="middle")
        text(x + bw / 2, base + 14, f"{k:g}", "#475569", 9 if len(rows) > 22 else 11, "middle", False)
    o.append(f'<line x1="{left}" x2="{W - 10}" y1="{base - bh / 3:.1f}" y2="{base - bh / 3:.1f}" stroke="#64748b" stroke-dasharray="4 4"/>')
    H = base + 28
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}">'
            f'<rect width="100%" height="100%" fill="#ffffff"/>' + "".join(o) + "</svg>")


# ---------------- Colourful HTML table ----------------
SCROLL_JS = """
<script>
(function(){
  var box = document.querySelector('.wrap') || document.querySelector('.sc');
  function restore(){
    var s = {}; try { s = JSON.parse(window.name || '{}') || {}; } catch(e) { s = {}; }
    if (box) { box.scrollLeft = s.l || 0; box.scrollTop = s.bt || 0; }
    window.scrollTo(0, s.t || 0);
  }
  window.__restoreScroll = restore;
  restore();
  function save(){ try { var o = {}; try { o = JSON.parse(window.name || '{}') || {}; } catch(e) { o = {}; } o.l = box ? box.scrollLeft : 0; o.bt = box ? box.scrollTop : 0; o.t = window.pageYOffset || 0; window.name = JSON.stringify(o); } catch(e){} }
  if (box) box.addEventListener('scroll', save);
  window.addEventListener('scroll', save);
})();
</script>"""


def pct_s(x):
    """100 -> '100%', 75.1 -> '75.1%', 94.0 -> '94%' (poora number bina decimal ke)."""
    v = round(float(x), 1)
    return (str(int(v)) + "%") if v == int(v) else ("%.1f" % v + "%")


def iv_max_info(df, spot, n):
    """Option chain ke view (ATM +- n) mein sabse zyada IV wala strike (Call ya Put IV)."""
    d = df.sort_values("Strike").reset_index(drop=True)
    if "Call IV" not in d.columns or "Put IV" not in d.columns:
        return None
    ai = int((d["Strike"] - spot).abs().idxmin())
    view = d.iloc[max(ai - n, 0): ai + n + 1].copy()
    view["iv"] = view[["Call IV", "Put IV"]].astype(float).max(axis=1)
    if view["iv"].isna().all():
        return None
    r = view.loc[view["iv"].idxmax()]
    return {"strike": float(r["Strike"]), "iv": iv_pct(r["iv"])}




def fmt_vol(v):
    v = v or 0
    if v >= 10000000:
        return f"{v / 10000000:.2f}Cr"
    if v >= 100000:
        return f"{v / 100000:.1f}L"
    if v >= 1000:
        return f"{v / 1000:.1f}K"
    return f"{int(v)}"


HI_COLOR, MID_COLOR, CYAN_COLOR = "#7c3aed", "#c4b5fd", "#a5f3fc"      # 100% / 75% se upar / 60% se upar


def bar_cell(text, pct, bg, color, direction, top_cls):
    if pct >= 99.5:                                  # sabse zyada OI / Volume (badge '100%' ke barabar)
        return (
            f'<td style="background-color:{HI_COLOR};color:#fff">'
            f'<div class="v">{text}</div><div class="pb hi">{pct_s(pct)}</div></td>'
        )
    if pct >= 74.5:                                  # 75% se upar: 60% wala hi rang, sirf % chhota bold
        return (
            f'<td style="background-color:{CYAN_COLOR}">'
            f'<div class="v">{text}</div><div class="pb mid">{pct_s(pct)}</div></td>'
        )
    if pct >= 59.5:                                  # 60% se upar (Zone 2 ke layak)
        return (
            f'<td style="background-color:{CYAN_COLOR}">'
            f'<div class="v">{text}</div><div class="pb cy">{pct_s(pct)}</div></td>'
        )
    cls = "pb"
    grad = f"linear-gradient({direction}, {color} {pct_s(pct)}, transparent {pct_s(pct)})"
    return (
        f'<td style="background-color:{bg};background-image:{grad}">'
        f'<div class="v">{text}</div><div class="{cls}">{pct_s(pct)}</div></td>'
    )


def chg_cell(x, bg):
    color = "#16a34a" if x > 0 else "#dc2626" if x < 0 else "#6b7280"
    return f'<td style="background-color:{bg};color:{color};font-weight:600">{x / 1e5:.1f}</td>'


def plain_cell(text, bg, bold=False):
    w = "font-weight:700;" if bold else ""
    return f'<td style="background-color:{bg};{w}">{text}</td>'


def ltp_cell(ltp, bg, is_call, strike, spot, delta=0.0, gamma=0.0):
    """LTP aur uske neeche 50 point chaal par andaazan naya LTP."""
    # bhav apni disha mein 50 point chale (Call: upar, Put: neeche) to andaazan naya LTP: Delta + aadha Gamma
    d_, g_ = abs(float(delta or 0)), abs(float(gamma or 0))
    gain = min(d_ * 50 + 0.5 * g_ * 50 * 50, 50.0)
    mv_txt = (f'<div class="mv" style="font-size:9px;font-weight:700;color:{"#15803d" if is_call else "#b91c1c"}">'
              f'{"▲" if is_call else "▼"}50: {float(ltp) + gain:.1f} (+{gain:.1f})</div>') if d_ > 0 and float(ltp) > 0 else ""
    return (f'<td style="background-color:{bg};font-weight:700;">{float(ltp):.2f}' + mv_txt + '</td>')




def shift_header_html(sh, side):
    d = (sh or {}).get(side)
    if not d:
        return '<div class="sh">Is side ka data nahi mila</div>'
    cut, lines = sh["cut"], []
    va = d["vol_after_top"]
    if va:
        new = ", ".join(f"<b>{s_}</b> (+{fmt_vol(v)})" for s_, v in va)
        vb = d["vol_before_top"]
        if vb and va[0][0] != vb[0]:
            lines.append(f"🔀 Volume shift: {cut} tak <b>{vb[0]}</b> par tha → ab <b>{va[0][0]}</b> par. Naya volume: {new}")
        else:
            lines.append(f"🔀 Volume wahi hai: {new}")
    else:
        lines.append("🔀 Volume: koi naya volume nahi")
    label = "🛑 Resistance ban raha hai" if side == "Call" else "🟢 Support ban raha hai"
    oa = d["oi_add_top"]
    lines.append(f"{label}: " + (", ".join(f"<b>{s_}</b> (OI +{v / 1e5:.1f}L)" for s_, v in oa) if oa else "koi nahi (OI nahi badha)"))
    if d["oi_cut_top"]:
        s_, v = d["oi_cut_top"]
        lines.append(f"↘️ OI sabse zyada ghata: <b>{s_}</b> ({v / 1e5:.1f}L)")
    return '<div class="sh">' + "<br>".join(lines) + "</div>"


@st.cache_data(ttl=5, show_spinner=False)
def fetch_buy_sell(keys):
    """Har option ki pending Buy / Sell quantity (Upstox full market quote). {instrument_key: (buy, sell)}"""
    try:
        r = requests.get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + enc(",".join(keys)),
                         headers=HEADERS, timeout=10).json()
        out = {}
        for q in (r.get("data") or {}).values():
            b, a = float(q.get("total_buy_quantity") or 0), float(q.get("total_sell_quantity") or 0)
            if b + a > 0:
                out[q.get("instrument_token")] = (b, a)
        return out
    except Exception:
        return {}


def buy_sell_map(view):
    """{(strike, side): (buy%, sell%, MAX tag html)}. MAX = dikh rahe strikes mein us side ki sabse badi quantity."""
    if "Call Key" not in view.columns:
        return {}
    keys = tuple(k for k in list(view["Call Key"]) + list(view["Put Key"]) if isinstance(k, str) and k)
    q = fetch_buy_sell(keys) if keys else {}
    out = {}
    for side in ("Call", "Put"):
        rows = [(r["Strike"], q[r[f"{side} Key"]]) for _, r in view.iterrows() if r[f"{side} Key"] in q]
        if not rows:
            continue
        tb, ts = sum(v[0] for _, v in rows) or 1.0, sum(v[1] for _, v in rows) or 1.0
        mb, ms = max(rows, key=lambda x: x[1][0])[0], max(rows, key=lambda x: x[1][1])[0]
        for k, (b, a) in rows:
            tag = ""
            if k == mb:
                tag += f'<div class="mx mxb">MAX BUY {b / tb * 100:.0f}%</div>'
            if k == ms:
                tag += f'<div class="mx mxs">MAX SELL {a / ts * 100:.0f}%</div>'
            out[(k, side)] = (b / (b + a) * 100, a / (b + a) * 100, tag)
    return out


def buildup_tag(r, side):
    """Premium (kal ke close se) aur OI change se: Long / Short Buildup, Short Covering, Long Unwinding."""
    ltp, pc = float(r.get(f"{side} LTP", 0) or 0), float(r.get(f"{side} PClose", 0) or 0)
    oc = float(r.get(f"{side} OI Chg", 0) or 0)
    if not (ltp > 0 and pc > 0) or ltp == pc or oc == 0:
        return ""
    up = ltp > pc
    txt, cls = (("Long Build", "bg") if up else ("Short Build", "br")) if oc > 0 else (("Short Cover", "bc") if up else ("Long Unwind", "bu"))
    return f'<div class="bt {cls}">{txt}</div>'


def into_cell(cell, extra):
    i = cell.rfind("</td>")
    return cell[:i] + extra + cell[i:] if extra and i >= 0 else cell


def bs_html(x):
    if not x:
        return ""
    return f'<div class="bs"><span class="b">B {x[0]:.0f}%</span> <span class="s">S {x[1]:.0f}%</span></div>{x[2]}'


TABLE_STRIKES = 10   # option chain table mein spot ke HAR TARAF kitne strike (10 neeche + 10 upar)
TABLE_H = 1100       # table iframe ki fix uunchai (har refresh par same)


def table_view(d, spot):
    """Table mein dikhne wale strike: spot ke neeche / upar TABLE_STRIKES (kul 20)."""
    d = d.sort_values("Strike").reset_index(drop=True)
    lo_, hi_ = d[d["Strike"] <= spot], d[d["Strike"] > spot]
    tot = 2 * TABLE_STRIKES
    nb = min(len(lo_), max(TABLE_STRIKES, tot - len(hi_)))
    na = min(len(hi_), tot - nb)
    return pd.concat([lo_.tail(nb), hi_.head(na)]).sort_values("Strike").reset_index(drop=True)


def pdf_cell(text, value, strike, col, side, itm_bg, call):
    """PDF bhag 2.5 ka rang code. col = pdf_sr_side ka {"top", "max", "yellow"}; % search wale max ke mukable."""
    pct = value / col["max"] * 100 if col["max"] > 0 else 0.0
    pb = "pb q100" if pct >= 99.95 else "pb q75" if pct > 75 else "pb"        # 100% aur 75%+ ke alag gol badge
    if col["max"] > 0 and float(strike) == col["top"]:
        bg, fg = {"Vol": ("#1d4ed8", "#ffffff"), "Put OI": ("#15803d", "#ffffff"), "Call OI": ("#f9a8d4", "#111111")}[side]
    elif col["yellow"] is not None and float(strike) == col["yellow"]:
        bg, fg = "#fde047", "#111111"
    else:
        # halki patti: maan jitna bada, patti utni lambi (Call laal, Put hari)
        bar, way = ("rgba(248,113,113,.40)", "to left") if call else ("rgba(74,222,128,.50)", "to right")
        w = max(0.0, min(pct, 100.0))
        return (f'<td style="background:linear-gradient({way}, {bar} {w:.0f}%, transparent {w:.0f}%), {itm_bg}">'
                f'<div class="v">{text}</div><div class="{pb}">{pct_s(pct)}</div></td>')
    return f'<td style="background-color:{bg};color:{fg} !important"><div class="v">{text}</div><div class="{pb}">{pct_s(pct)}</div></td>'


def build_table_body(df, spot, n, ana=None, show_summary=True, inst_label="SPOT", shift=None, marks=None, vm_txt=None, compact=False,
                     pdf=None):
    marks = marks or {}
    if compact:                       # sirf OI / Volume / OI Chg: summary (zone, PCR) bhi band
        show_summary = False
    mx = {k: max(float(df[k].max()), 1.0) for k in ["Call OI", "Put OI", "Call Vol", "Put Vol"]}
    d = df.sort_values("Strike").reset_index(drop=True)
    atm_idx = int((d["Strike"] - spot).abs().idxmin())
    atm_strike = d.loc[atm_idx, "Strike"]
    # Spot ke neeche 10 aur upar 10 strike (kul 20). Rows ki ginti fix => table upar-niche nahi hilti
    view = table_view(d, spot)
    pdf_c = (pdf or {}).get("supply") or {}            # Call side (Resistance)
    pdf_p = (pdf or {}).get("demand") or {}            # Put side (Support)

    bsm = {} if compact else buy_sell_map(view)
    extra = strike_extra_tags(view["Strike"], ana)
    for k_, t_ in pdf_move_tags(pdf).items():          # WTT / WTB sabse upar, usi strike par jahan peela box hai
        extra[k_] = t_ + extra.get(k_, [])

    # zone tags per strike
    tags = {}
    if ana:
        for g in zone_groups(ana):
            short, both, drop = group_tag(g)
            has_oi = any(m["basis"] == "oi" for m in g["members"])
            cls = ("r" if has_oi else "rv") if g["side"] == "supply" else ("s" if has_oi else "sv")
            tags.setdefault(fs(g["level"]), []).append(
                f'<span class="chip {cls}">{"⭐ " if both else ""}{"💧 " if drop else ""}{short}</span>')
        for lq in ana.get("liq") or []:
            _tip = (f"Liquidity {lq['score']:.0f}/100 ({lq['grade']}) | OI {lq['oi']:,.0f} | Vol {lq['vol']:,.0f} | "
                    f"Fresh OI {lq['fresh']:,.0f} | Vol/OI {lq['vol_oi']:.2f}"
                    + (f" | Spread {lq['spread']:.1f}%" if lq.get("spread") is not None else "")
                    + f" | {lq.get('kind', '')}" + (f" | {lq['tap']}" if lq.get("tap") else "") + (f" | {lq['ie']}" if lq.get("ie") else "")
                    + (f" | Book {lq['depth']}" if lq.get("depth") else "") + (" | Slippage risk" if lq.get("slip") else ""))
            tags.setdefault(lq["strike"], []).append(
                f'<span class="chip l" title="{_tip}">💧 LIQ {lq["score"]:.0f}% · {lq["side"]}</span>')
        tags.setdefault(ana["max_pain"], []).append('<span class="chip m">🎯 MAX PAIN</span>')

    ITM, NORM = "#fff7cc", "#ffffff"
    ncols = 7 if compact else (12 if show_summary else 11)
    rows, spot_done = [], False
    pcr_tags = []
    spot_row = (
        f'<tr class="spotrow"><td colspan="{ncols}">▶▶ {inst_label} SPOT {spot:,.2f}' + (f' · {vm_txt}' if vm_txt else '') + ' (market yahan chal raha hai) ◀◀</td></tr>'
    )
    for _, r in view.iterrows():
        s = r["Strike"]
        if not spot_done and s > spot:
            rows.append(spot_row)
            spot_done = True
        cbg = ITM if s < spot else NORM
        pbg = ITM if s > spot else NORM
        if pdf:                                  # Call side gulabi, Put side hara; ITM thoda gehra
            cbg = "#ffe0e3" if s < spot else "#fff5f6"
            pbg = "#d9f8e3" if s > spot else "#f3fdf6"
        is_atm = s == atm_strike
        mk = marks.get(fs(s))
        strike_bg = mk["bg"] if (mk and mk.get("bg")) else "#c7d2fe"          # support/resistance strike ka rang, baaki ek hi color
        if mk and mk.get("dual"):
            bg_css = "background-image:linear-gradient(to bottom,#b91c1c 50%,#15803d 50%)"
        else:
            bg_css = f"background-color:{strike_bg}"

        rv_html = ""

        zone_td = ""
        if show_summary:
            sbg = "#faf5ff"
            zone_td = f'<td style="background-color:{sbg}">{"".join(tags.get(fs(s), [])) or "-"}</td>'

        _p = r["Put OI"] / r["Call OI"] if r["Call OI"] else 0
        pcr_tags.append(f'<div class="sp">PCR {_p:.2f}</div>' + "".join(extra.get(float(s), [])))
        rows.append(
            f'<tr class="{"atm" if is_atm else ""}">'
            # CALLS: IV | LTP | OI Chg | OI | Volume  (Volume strike ke paas)
            + ("" if compact else plain_cell(_iv_txt(r["Call IV"]), cbg))
            + ("" if compact else into_cell(ltp_cell(r["Call LTP"], cbg, True, s, spot, r.get("Call Delta", 0), r.get("Call Gamma", 0)), bs_html(bsm.get((s, "Call")))))
            + into_cell(chg_cell(r["Call OI Chg"], cbg), buildup_tag(r, "Call"))
            + (pdf_cell(f'{r["Call OI"] / 1e5:.1f}', r["Call OI"], s, pdf_c["cols"]["OI"], "Call OI", cbg, True) if pdf_c else
               bar_cell(f'{r["Call OI"] / 1e5:.1f}', r["Call OI"] / mx["Call OI"] * 100, cbg, "rgba(248,113,113,.55)", "to left", "red"))
            + (pdf_cell(fmt_vol(r["Call Vol"]), r["Call Vol"], s, pdf_c["cols"]["Vol"], "Vol", cbg, True) if pdf_c else
               bar_cell(fmt_vol(r["Call Vol"]), r["Call Vol"] / mx["Call Vol"] * 100, cbg, "rgba(251,146,60,.35)", "to left", "red"))
            + into_cell((f'<td style="background:linear-gradient(to bottom,#b91c1c 0 48%,#15803d 52% 100%);font-weight:800;font-size:14px;color:#ffffff">'
               f'<div style="font-size:9px;font-weight:700;color:#fecaca">{mk["top"]}</div>{fs(s)}'
               f'<div style="font-size:9px;font-weight:700;color:#bbf7d0">{mk["bot"]}</div></td>' if (mk and mk.get("both")) else
               (f'<td style="{bg_css};font-weight:800;font-size:14px;color:#ffffff">' + f'<div style="font-size:9px;font-weight:700;color:#ffffff">{mk["dual"][0][0]}</div>{fs(s)}<div style="font-size:9px;font-weight:700;color:#ffffff">{mk["dual"][1][0]}</div></td>' if (mk and mk.get("dual")) else f'<td style="{bg_css};font-weight:800;font-size:14px{(";color:" + mk["numfg"]) if mk else ""}">{fs(s)}' + (f'<div style="font-size:9px;font-weight:700;color:{mk["fg"]}">{mk["txt"]}</div>' if mk else '') + '</td>')), rv_html)
            + "<!--/strike-->"
            # PUTS: Volume | OI | OI Chg | LTP | IV | Zone  (PCR column hata diya)
            + (pdf_cell(fmt_vol(r["Put Vol"]), r["Put Vol"], s, pdf_p["cols"]["Vol"], "Vol", pbg, False) if pdf_p else
               bar_cell(fmt_vol(r["Put Vol"]), r["Put Vol"] / mx["Put Vol"] * 100, pbg, "rgba(96,165,250,.35)", "to right", "green"))
            + (pdf_cell(f'{r["Put OI"] / 1e5:.1f}', r["Put OI"], s, pdf_p["cols"]["OI"], "Put OI", pbg, False) if pdf_p else
               bar_cell(f'{r["Put OI"] / 1e5:.1f}', r["Put OI"] / mx["Put OI"] * 100, pbg, "rgba(74,222,128,.6)", "to right", "green"))
            + into_cell(chg_cell(r["Put OI Chg"], pbg), buildup_tag(r, "Put"))
            + ("" if compact else into_cell(ltp_cell(r["Put LTP"], pbg, False, s, spot, r.get("Put Delta", 0), r.get("Put Gamma", 0)), bs_html(bsm.get((s, "Put")))))
            + ("" if compact else plain_cell(_iv_txt(r["Put IV"]), pbg))
            + zone_td
            + "</tr>"
        )
    if not spot_done:
        rows.append(spot_row)

    for i, h in enumerate(rows):
        if "<!--/strike-->" in h:
            head_, tail_ = h.split("<!--/strike-->")
            k_ = head_.rfind("</td>")
            rows[i] = head_[:k_] + pcr_tags.pop(0) + head_[k_:] + tail_

    put_cols = 6 if show_summary else 5
    call_cols = 3 if compact else 5
    if shift:
        mid = f'<th class="shmid">🔀 {shift["cut"]} → {shift["asof"]}</th>'
        head1 = (
            f'<tr><th colspan="{call_cols}" class="calls">CALLS{shift_header_html(shift, "Call")}</th>{mid}'
            f'<th colspan="{put_cols}" class="puts">PUTS{shift_header_html(shift, "Put")}</th></tr>'
        )
    else:
        head1 = (
            f'<tr><th colspan="{call_cols}" class="calls">CALLS</th><th></th>'
            f'<th colspan="{put_cols}" class="puts">PUTS</th></tr>'
        )
    if compact:
        head2 = "<tr><th>OI Chg (L)</th><th>OI (L)</th><th>Volume</th><th>Strike</th><th>Volume</th><th>OI (L)</th><th>OI Chg (L)</th></tr>"
        minw = 520
    else:
        head2 = "<tr><th>IV</th><th>LTP</th><th>OI Chg (L)</th><th>OI (L)</th><th>Volume</th><th>Strike</th>"
        head2 += "<th>Volume</th><th>OI (L)</th><th>OI Chg (L)</th><th>LTP</th><th>IV</th>"
        if show_summary:
            head2 += "<th>Zone</th>"
        head2 += "</tr>"
        minw = 1080 if show_summary else 950

    return f'<table style="min-width:{minw}px">{head1}{head2}{"".join(rows)}</table>'


# ---------------- Charts with Supply / Demand zones (pure SVG, no extra library) ----------------
def _dark():
    return bool(st.session_state.get("theme_dark", False))


def _wc():
    return "dk" if _dark() else ""


DARK_CSS = """<style>
.dk{--fg:#e5e7eb;}
.dk .top, .dk .bar{background:#0e1117;}
body:has(.dk){background:#0e1117;}
#oc.dk{background:#0e1117;}
.dk td[style*="background-color:#c4b5fd"]{background-color:#4c1d95 !important;color:#ede9fe !important;}
.dk td[style*="background-color:#c4b5fd"] .v{color:#ede9fe;}
.dk td{color:#e5e7eb;border-color:#30363d;}
.dk td[style*="background-color:#ffffff"]{background-color:#161b22 !important;}
.dk td[style*="background-color:#fff7cc"]{background-color:#3d3a1c !important;}
.dk td[style*="background-color:#e5e7eb"]{background-color:#2d333b !important;}
.dk td[style*="background-color:#c7d2fe"]{background-color:#312e81 !important;color:#e0e7ff !important;}
.dk td[style*="background-color:#faf5ff"]{background-color:#1f1a2e !important;}
.dk td[style*="background-color:#a5f3fc"]{background-color:#164e63 !important;}
.dk th{background:#161b22;color:#c9d1d9;border-color:#30363d;}
.dk th.calls{background:#3b1d1d;color:#fca5a5;}
.dk th.puts{background:#14291f;color:#86efac;}
.dk th.sum{background:#2a1f3d;color:#d8b4fe;}
.dk .pb{background:#0d1117;color:#86efac;border-color:#2ea043;}
.dk .pb.cy{background:#0e2a33;color:#67e8f9;border-color:#0891b2;}
.dk .pb.mid{background:#2e1065;color:#ddd6fe;border-color:#7c3aed;}
.dk .pb.hi{background:#0d1117;color:#c4b5fd;border-color:#7c3aed;}
.dk .sh{color:#e5e7eb;}
.dk #info{color:#c9d1d9;}
.dk #wallbar{color:#e5e7eb;}
.dk #wait{color:#8b949e;}
.dk .btns button.g{background:#334155;}
</style>"""

TABLE_CSS = """
    <meta charset="utf-8"><style>
      body{margin:0;font-family:Arial,Helvetica,sans-serif;font-variant-numeric:tabular-nums;overflow-anchor:none;}
      table{font-variant-numeric:tabular-nums;}
      .wrap{overflow-x:auto;touch-action:pan-x pan-y;}
      .zb{background:#2563eb;color:#fff;border:none;border-radius:8px;padding:7px 11px;font-size:13px;font-weight:700;cursor:pointer;margin-right:6px;}
      .bar{display:flex;flex-wrap:wrap;gap:4px 0;align-items:center;justify-content:flex-end;padding:4px 8px 6px 8px;box-sizing:border-box;width:100%;position:sticky;top:0;z-index:20;background:#fff;}
      .sb{background:#059669;}
      .sv{background:#7c3aed;} .sm{background:#475569;}
      .sx{background:#6b7280;padding:7px 9px;}
      #wallbar{margin-right:auto;font-size:11px;line-height:1.4;color:#111;padding-left:2px;text-align:left;font-weight:600;}
      #shtime{font-size:13px;padding:5px 4px;border:1px solid #cbd5e1;border-radius:8px;margin-right:6px;background:#fff;color:#111;}
      #fsbtn{background:#2563eb;color:#fff;border:none;border-radius:8px;padding:7px 14px;font-size:13px;font-weight:700;cursor:pointer;}
      #fsbtn:active{background:#1d4ed8;}
      #oc{background:#fff;}
      #oc:fullscreen{overflow:hidden;padding:6px;box-sizing:border-box;display:flex;flex-direction:column;}
      #oc:fullscreen .bar{flex:none;padding:2px 4px;}
      #oc:fullscreen .wrap{flex:1 1 auto;min-height:0;overflow:auto;}
      #oc:fullscreen table{width:100%;}
      #oc:fullscreen .mv,#oc:fullscreen .bs,#oc:fullscreen .mx,#oc:fullscreen .cz{display:none !important;}   /* full screen saaf: LTP ke neeche wali line aur tags chhupe */
      #oc:fullscreen #wallbar{font-size:10px;line-height:1.3;}
      #oc:fullscreen #wallbar>*{margin-bottom:4px;}
      #oc:fullscreen .zb,#oc:fullscreen #fsbtn{padding:5px 9px;font-size:12px;margin:0 4px 5px 0;}
      #oc:fullscreen #shtime{font-size:12px;padding:3px 4px;margin:0 4px 5px 0;}
      #oc:-webkit-full-screen{overflow:hidden;padding:6px;box-sizing:border-box;display:flex;flex-direction:column;}
      #oc:-webkit-full-screen .bar{flex:none;padding:2px 4px;}
      #oc:-webkit-full-screen .mv,#oc:-webkit-full-screen .bs,#oc:-webkit-full-screen .mx,#oc:-webkit-full-screen .cz{display:none !important;}   /* full screen saaf: LTP ke neeche wali line aur tags chhupe */
      #oc:-webkit-full-screen .wrap{flex:1 1 auto;min-height:0;overflow:auto;}
      #oc:-webkit-full-screen #wallbar{font-size:10px;line-height:1.3;}
      #oc:-webkit-full-screen #wallbar>*{margin-bottom:4px;}
      #oc:-webkit-full-screen .zb,#oc:-webkit-full-screen #fsbtn{padding:5px 9px;font-size:12px;margin:0 4px 5px 0;}
      #oc:-webkit-full-screen #shtime{font-size:12px;padding:3px 4px;margin:0 4px 5px 0;}
      table{width:100%;border-collapse:collapse;font-size:13px;text-align:center;}
      th{position:sticky;top:0;z-index:2;padding:8px 4px;color:#374151;background:#f9fafb;border-bottom:2px solid #e5e7eb;white-space:nowrap;}
      th.calls{background:#fee2e2;color:#b91c1c;letter-spacing:1px;}
      th.puts{background:#dcfce7;color:#15803d;letter-spacing:1px;}
      th.sum{background:#f3e8ff;color:#7e22ce;letter-spacing:1px;}
      td{padding:5px 6px;border-bottom:1px solid #eef0f3;white-space:nowrap;color:#111;}
      .v{font-size:13px;font-weight:600;}
      .pb{display:inline-block;font-size:9px;color:#15803d;border:1px solid #86efac;border-radius:4px;padding:0 3px;margin-top:2px;background:#f0fdf4;}
      .pb.top-red{color:#b91c1c;border-color:#f87171;background:#fef2f2;font-weight:700;}
      .pb.top-green{color:#166534;border-color:#22c55e;background:#dcfce7;font-weight:700;}
      .pb.hi{color:#6d28d9;border-color:#c4b5fd;background:#fff;font-weight:800;}
      .pb.mid{color:#0f172a;border-color:#0e7490;background:#ffffff;font-weight:900;}
      .pb.cy{color:#155e75;border-color:#22d3ee;background:#ecfeff;font-weight:700;}
      .sh{white-space:normal;font-size:11px;font-weight:600;letter-spacing:0;text-align:left;padding:5px 8px 3px 8px;line-height:1.55;color:#111;position:sticky;left:4px;width:min(360px,calc(100vw - 24px));box-sizing:border-box;}
      th.shmid{white-space:normal;font-size:10px;color:#6b7280;font-weight:700;}

      tr.spotrow td{background:linear-gradient(90deg,#f97316,#ef4444,#f97316);color:#fff;font-weight:800;
                    padding:4px;font-size:12px;letter-spacing:1px;border:none;}
      .sp{display:block;width:max-content;margin:2px auto 0;font-size:9px;font-weight:700;background:#fff;color:#1d4ed8;border-radius:4px;padding:0 4px;}
      .bt{display:block;width:max-content;margin:2px auto 0;font-size:9px;font-weight:700;border-radius:4px;padding:0 4px;color:#fff;}
      .bt.bg{background:#15803d;} .bt.br{background:#b91c1c;} .bt.bc{background:#0e7490;} .bt.bu{background:#a16207;}
      .bs{font-size:9px;font-weight:700;margin-top:2px;} .bs .b{color:#15803d;} .bs .s{color:#b91c1c;}
      .mx{display:block;width:max-content;margin:2px auto 0;font-size:9px;font-weight:800;color:#fff;border-radius:4px;padding:0 4px;}
      .mxb{background:#166534;} .mxs{background:#991b1b;}
      .chip{display:inline-block;font-size:10px;font-weight:700;border-radius:10px;padding:1px 7px;margin:1px;}
      .cz{display:block;width:max-content;margin:2px auto 0 auto;font-size:10px;font-weight:800;border-radius:6px;padding:1px 6px;color:#fff;border:1px solid #fff;}
      .cz.s{background:#be185d;} .cz.d{background:#0f766e;} .cz.w{background:#b45309;} .cz.l{background:#0891b2;} .pb.q75{background:#7c3aed !important;color:#fff !important;border:2px solid #fff !important;border-radius:999px !important;font-weight:800;padding:1px 9px !important;box-shadow:0 0 0 2px #7c3aed;} .pb.q100{background:#111827 !important;color:#fde047 !important;border:2px solid #fde047 !important;border-radius:999px !important;font-weight:900;font-size:10px;padding:1px 9px !important;box-shadow:0 0 0 2px #111827;} .cz.rm{background:#b91c1c;} .cz.sm{background:#15803d;} .cz.en{background:#2563eb;} .cz.ex{background:#dc2626;} .cz.tg{background:#16a34a;}
      .chip.r{background:#ef4444;color:#fff;} .chip.s{background:#22c55e;color:#fff;} .chip.m{background:#8b5cf6;color:#fff;} .chip.l{background:#0891b2;color:#fff;} .chip.rv{background:#9f1239;color:#fff;} .chip.sv{background:#4d7c0f;color:#fff;}
    </style>"""

TABLE_UPDATE_JS = """
<script>
window.__cid = 'table';
var lastV = null, wrapEl = document.getElementById('wrap');
var zs = 1, fitMode = false, pinch = null, pts = {};
function natW(t){ t.style.zoom = 1; return t.scrollWidth; }
var colMax = [], rowMax = [], colN = 0, barMax = 0, lockW = 0;
function lockSize(t){                        // har refresh par column / row ki chaudai-uunchai sirf badhe, ghate nahi => table nahi hilti
  t.style.height = '';                       // Full Screen wali khinchi uunchai naap me na aaye
  var w = wrapEl.clientWidth;
  if (w !== lockW) { lockW = w; colMax = []; rowMax = []; barMax = 0; }
  var bar = document.querySelector('.bar');
  if (bar) { bar.style.minHeight = ''; var bh = bar.offsetHeight; if (bh > barMax) barMax = bh; bar.style.minHeight = barMax + 'px'; }
  var rows = t.rows, best = null, bn = 0, i, j;
  for (i = 0; i < rows.length; i++) if (rows[i].cells.length > bn) { bn = rows[i].cells.length; best = rows[i]; }
  if (bn !== colN) { colN = bn; colMax = []; }
  if (best) for (j = 0; j < best.cells.length; j++) {
    var c = best.cells[j]; c.style.minWidth = ''; var cw = c.offsetWidth;
    if (cw > (colMax[j] || 0)) colMax[j] = cw; c.style.minWidth = colMax[j] + 'px';
  }
  for (i = 0; i < rows.length; i++) {
    var r = rows[i]; r.style.height = ''; if (r.cells[0] && r.cells[0].tagName === 'TH') continue; var rh = r.offsetHeight;
    if (rh > (rowMax[i] || 0)) rowMax[i] = rh; r.style.height = rowMax[i] + 'px';
  }
}
function applyZoom(){
  var t = wrapEl.querySelector('table'); if (!t) return;
  t.style.zoom = 1; lockSize(t);
  if (fitMode) { var nw = natW(t), av = wrapEl.clientWidth - 4; zs = nw > av && nw > 0 ? Math.max(0.35, av / nw) : 1; }
  zs = Math.min(3, Math.max(0.35, zs));
  t.style.zoom = zs;
  var fsNow = document.fullscreenElement || document.webkitFullscreenElement;
  if (fsNow) fillRows(t);
  var lab = document.getElementById('tfit'); if (lab) lab.textContent = fitMode ? '⤢ Fit ✓' : '⤢ Fit';
  fitFrame();
}
function fitFrame(){                         // iframe ki fix 1100px uunchai ki jagah table jitni hi jagah lo (khali jagah nahi)
  try {
    if (document.fullscreenElement || document.webkitFullscreenElement) return;
    var fe = window.frameElement, oc = document.getElementById('oc'); if (!fe || !oc) return;
    var h = Math.max(300, Math.ceil(oc.getBoundingClientRect().height) + 8);
    if (Math.abs(fe.offsetHeight - h) <= 2) return;
    fe.style.height = h + 'px'; fe.setAttribute('height', h);
    var c = fe.closest ? fe.closest('[data-testid="stElementContainer"]') : null;
    if (c) { c.style.minHeight = h + 'px'; c.__mh = h; }
  } catch (e) {}
}
function fillRows(t){                        // bachi jagah sirf data rows me bante (header kabhi lamba nahi), har row max 35% badhe
  var rows = Array.prototype.filter.call(t.rows, function(r){ return r.cells[0] && r.cells[0].tagName === 'TD'; });
  var spare = wrapEl.clientHeight / zs - t.offsetHeight;
  if (!rows.length || spare <= 0) return;
  var hs = rows.map(function(r){ return r.offsetHeight; }), add = spare / rows.length;
  rows.forEach(function(r, i){ r.style.height = Math.floor(hs[i] + Math.min(add, hs[i] * 0.35)) + 'px'; });
}
document.getElementById('tzo').addEventListener('click', function(){ fitMode = false; zs = Math.max(0.35, zs - 0.15); applyZoom(); });
document.getElementById('tzi').addEventListener('click', function(){ fitMode = false; zs = Math.min(3, zs + 0.15); applyZoom(); });
document.getElementById('tfit').addEventListener('click', function(){ fitMode = !fitMode; applyZoom(); });
wrapEl.addEventListener('pointerdown', function(e){ pts[e.pointerId] = [e.clientX, e.clientY]; if (Object.keys(pts).length === 2) { var k = Object.keys(pts).map(Number); pinch = {d: dist(k), z: zs}; } });
wrapEl.addEventListener('pointermove', function(e){
  if (!pts[e.pointerId]) return; pts[e.pointerId] = [e.clientX, e.clientY];
  if (pinch && Object.keys(pts).length >= 2) { var k = Object.keys(pts).map(Number), d = dist(k); if (pinch.d > 0) { fitMode = false; zs = Math.min(3, Math.max(0.35, pinch.z * d / pinch.d)); applyZoom(); } }
});
function endPtr(e){ delete pts[e.pointerId]; if (Object.keys(pts).length < 2) pinch = null; }
wrapEl.addEventListener('pointerup', endPtr); wrapEl.addEventListener('pointercancel', endPtr);
function dist(k){ var a = pts[k[0]], b = pts[k[1]]; return Math.hypot(a[0] - b[0], a[1] - b[1]); }
window.addEventListener('resize', function(){ if (fitMode) applyZoom(); });
function onTableFS(){ fitMode = !!(document.fullscreenElement || document.webkitFullscreenElement); setTimeout(applyZoom, 120); }
document.addEventListener('fullscreenchange', onTableFS);
document.addEventListener('webkitfullscreenchange', onTableFS);
function morph(a, b){                       // purane DOM me sirf badla hua text/rang badlo (blink nahi hota)
  if (a.nodeType !== b.nodeType || a.nodeName !== b.nodeName) { a.parentNode.replaceChild(b, a); return; }
  if (a.nodeType !== 1) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
  var i, at;
  for (i = a.attributes.length - 1; i >= 0; i--) { at = a.attributes[i].name; if (!b.hasAttribute(at)) a.removeAttribute(at); }
  for (i = 0; i < b.attributes.length; i++) { at = b.attributes[i]; if (a.getAttribute(at.name) !== at.value) a.setAttribute(at.name, at.value); }
  morphKids(a, b);
}
function morphKids(a, b){
  var x = Array.prototype.slice.call(a.childNodes), y = Array.prototype.slice.call(b.childNodes), i;
  for (i = 0; i < y.length; i++) { if (i < x.length) morph(x[i], y[i]); else a.appendChild(y[i]); }
  for (i = y.length; i < x.length; i++) a.removeChild(x[i]);
}
window.__update = function(p){
  if (p.wall !== undefined) { var wb = document.getElementById('wallbar'); if (wb) wb.innerHTML = p.wall; }
  if (p.v === lastV) return;
  var first = (lastV === null); lastV = p.v;
  if (first) wrapEl.innerHTML = p.html;
  else { var nx = document.createElement('div'); nx.innerHTML = p.html; morphKids(wrapEl, nx); }
  applyZoom();
  if (first && window.__restoreScroll) window.__restoreScroll();
};
</script>"""

ANTI_SHAKE_JS = r"""
<script>
(function(){
  var P = window.parent; try { if (P.__veerAnti) return; P.__veerAnti = 1; } catch(e) { return; }
  var D = P.document, el = null, last = 0, touching = false, mutAt = 0, fixing = false;
  function sc(){ return D.querySelector('[data-testid="stMain"]') || D.querySelector('section.main') || D.scrollingElement || D.documentElement; }
  function cur(){ var e = sc(); return e ? e.scrollTop : 0; }
  D.addEventListener('touchstart', function(){ touching = true; }, {passive: true, capture: true});
  D.addEventListener('touchend', function(){ setTimeout(function(){ touching = false; }, 50); }, {passive: true, capture: true});
  D.addEventListener('touchcancel', function(){ touching = false; }, {passive: true, capture: true});
  D.addEventListener('wheel', function(){ mutAt = 0; last = cur(); }, {passive: true, capture: true});
  function onScroll(){
    if (fixing) return;
    var c = cur();
    /* Bahut bada achanak kood, aur usi pal page ka DOM badla ho, aur ungli na lagi ho => refresh ka jhatka: wapas le jao */
    if (!touching && Date.now() - mutAt < 250 && Math.abs(c - last) > 120) {
      fixing = true; var e = sc(); if (e) e.scrollTop = last;
      setTimeout(function(){ fixing = false; }, 30);
      return;
    }
    last = c;
  }
  function attach(){ var e = sc(); if (e && e !== el) { el = e; e.addEventListener('scroll', onScroll, {passive: true}); last = e.scrollTop; } }
  attach(); setInterval(attach, 1500);
  D.addEventListener('scroll', onScroll, {passive: true, capture: true});
  /* Refresh par koi box pal bhar ke liye chhota / khali hota hai to neeche ka sab upar-neeche kood jata hai.
     Isliye har box ki uunchai sirf badhne do, ghatne nahi (screen ki chaudai badle ya click ho to reset). */
  var lockW = 0, pend = false;
  function boxes(){ return D.querySelectorAll('[data-testid="stMain"] [data-testid="stElementContainer"]'); }
  function resetLock(){ boxes().forEach(function(e){ e.style.minHeight = ''; e.__mh = 0; }); }
  function lockH(){
    pend = false;
    var m = sc(), w = m ? m.clientWidth : 0;
    if (w !== lockW) { lockW = w; resetLock(); }
    boxes().forEach(function(e){
      if (e.querySelector('[data-testid="stExpander"],[data-testid="stVerticalBlock"],details')) return;
      var tt = e.querySelector('[data-testid]'), sg = tt ? tt.getAttribute('data-testid') : '';
      if (e.__sg !== sg) { e.__sg = sg; e.__mh = 0; e.style.minHeight = ''; }   /* slot mein ab alag cheez hai: purani uunchai chhodo */
      var h = e.offsetHeight;
      if (h > (e.__mh || 0)) { e.__mh = h; e.style.minHeight = h + 'px'; }
    });
  }
  function soon(){ if (!pend) { pend = true; P.requestAnimationFrame(lockH); } }
  D.addEventListener('click', function(){ resetLock(); setTimeout(soon, 400); }, {capture: true});
  new P.MutationObserver(function(){ mutAt = Date.now(); soon(); }).observe(D.body, {childList: true, subtree: true});
  setInterval(soon, 700);
})();
</script>"""


BLEED_JS = r"""
<script>
(function(){
  /* Option chain ko screen ke ek kinare se doosre kinare tak (edge-to-edge) failata hai:
     Streamlit ke page padding (safed patti) ke bahar tak iframe ko khinch deta hai. */
  function bleed(){
    try {
      var f = window.frameElement; if (!f) return;
      var pd = f.ownerDocument;
      if (pd.fullscreenElement || pd.webkitFullscreenElement) return;
      var host = f.parentElement; if (!host) return;
      var m = f.closest ? f.closest('[data-testid="stMain"],[data-testid="stAppViewContainer"],section.main') : null;
      var vw = m ? m.clientWidth : pd.documentElement.clientWidth;
      var ml = m ? (m.getBoundingClientRect().left + (m.clientLeft || 0)) : 0;
      try { var iw = pd.defaultView.innerWidth; if (iw && iw < vw) vw = iw; } catch(e) {}
      var left = host.getBoundingClientRect().left - ml;
      if (!vw || vw < 200) return;
      f.style.setProperty('max-width', 'none', 'important');
      f.style.setProperty('width', vw + 'px', 'important');
      f.style.setProperty('margin-left', (-left) + 'px', 'important');
      f.style.setProperty('display', 'block', 'important');
      var a = host, k = 0;
      while (a && a !== pd.body && k < 8) {
        if (a.getAttribute && a.getAttribute('data-testid') === 'stMainBlockContainer') break;
        a.style.setProperty('overflow', 'visible', 'important'); a = a.parentElement; k++;
      }
    } catch(e) {}
  }
  bleed();
  try {
    var f0 = window.frameElement, busy = false;
    if (f0) new MutationObserver(function(){
      if (busy) return; busy = true; bleed(); setTimeout(function(){ busy = false; }, 0);
    }).observe(f0, {attributes: true, attributeFilter: ['style', 'width', 'height']});
  } catch(e) {}
  window.addEventListener('resize', bleed);
  try { window.parent.addEventListener('resize', bleed); window.parent.addEventListener('orientationchange', bleed); } catch(e) {}
  setInterval(bleed, 1000);
})();
</script>"""


OI3D_SHELL = """<div id="o3" style="position:relative;width:100%;height:__H__px;background:#0b1220;border-radius:14px;overflow:hidden;touch-action:none">
<style>body{margin:0}#o3:fullscreen{height:100vh!important;border-radius:0!important}#o3:-webkit-full-screen{height:100vh!important;border-radius:0!important}</style>
<div id="o3bar" style="position:absolute;top:6px;left:6px;right:6px;z-index:5;display:flex;flex-wrap:wrap;gap:6px;font-family:Arial">
<button id="o3oi" style="background:#fde047;color:#111827;border:0;border-radius:999px;padding:5px 12px;font-weight:800;font-size:12px">OI</button>
<button id="o3vol" style="background:#1f2937;color:#fde047;border:1px solid #fde047;border-radius:999px;padding:5px 12px;font-weight:800;font-size:12px">Volume</button>
<button id="o3chg" style="background:#1f2937;color:#fde047;border:1px solid #fde047;border-radius:999px;padding:5px 12px;font-weight:800;font-size:12px">OI Chg</button>
<button id="o3gex" style="background:#1f2937;color:#fde047;border:1px solid #fde047;border-radius:999px;padding:5px 12px;font-weight:800;font-size:12px">GEX</button>
<button id="o3px" style="background:#1f2937;color:#e5e7eb;border:1px solid #475569;border-radius:999px;padding:5px 10px;font-weight:800;font-size:12px">📈 Price</button>
<button id="o3pb" style="background:#1f2937;color:#e5e7eb;border:1px solid #475569;border-radius:999px;padding:5px 10px;font-weight:800;font-size:12px">🎲 PROB</button>
<button id="o3atm" style="background:#1f2937;color:#e5e7eb;border:1px solid #475569;border-radius:999px;padding:5px 10px;font-size:12px">ATM ±5</button>
<button id="o3rst" style="background:#1f2937;color:#e5e7eb;border:1px solid #475569;border-radius:999px;padding:5px 10px;font-size:12px">↺</button>
<button id="o3soft" style="background:#334155;color:#e2e8f0;border:0;border-radius:999px;padding:5px 10px;font-weight:800;font-size:12px">🌙 Soft ✓</button>
<button id="o3fs" style="background:#15803d;color:#fff;border:0;border-radius:999px;padding:5px 10px;font-weight:800;font-size:12px">⛶ Full</button>
<button id="o3war" title="Yodha ka demo" style="background:#7f1d1d;color:#fff;border:1px solid #fde047;border-radius:999px;padding:5px 10px;font-weight:800;font-size:12px">⚔️ Demo</button></div>
<div id="o3info" style="position:absolute;bottom:6px;left:8px;right:8px;z-index:5;color:#cbd5e1;font:11px Arial;pointer-events:none"></div>
<div id="o3zl" style="display:none;position:absolute;top:78px;left:8px;z-index:4;max-width:62%;background:rgba(15,23,42,.78);border-radius:8px;padding:4px 8px;font:11px/1.5 Arial;pointer-events:none"></div>
<div id="o3tip" style="display:none;position:absolute;top:40px;right:8px;z-index:6;background:rgba(15,23,42,.95);color:#f1f5f9;border:1px solid #fde047;border-radius:10px;padding:8px 10px;font:12px/1.55 Arial;min-width:150px"></div>
<div id="o3alert" style="display:none;position:absolute;top:76px;left:8px;right:8px;z-index:7;background:#b45309;color:#fff;border:2px solid #fde047;border-radius:10px;padding:7px 10px;font:bold 13px Arial;text-align:center"></div>
<div id="o3time" style="display:none;position:absolute;bottom:38px;left:8px;right:8px;z-index:6;gap:8px;align-items:center;color:#e2e8f0;font:bold 12px Arial">
<button id="o3play" style="background:#334155;color:#fff;border:0;border-radius:999px;padding:4px 10px">▶</button>
<input id="o3sl" type="range" min="0" max="0" value="0" step="1" style="flex:1;min-width:0">
<span id="o3tm"></span>
<button id="o3live" style="background:#dc2626;color:#fff;border:0;border-radius:999px;padding:4px 10px;font-weight:800">LIVE</button></div>
<canvas id="o3c" style="width:100%;height:100%;display:block"></canvas></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
window.__cid = 'oi3d';
(function(){
  var host = document.getElementById('o3'), cv = document.getElementById('o3c');
  var mode = 'oi', data = null, lastV = null;
  if (!window.THREE) { host.insertAdjacentHTML('beforeend', '<div style="color:#fca5a5;padding:40px 14px;font:13px Arial">3D load nahi hua. Internet check karein.</div>'); window.__update = function(){}; return; }
  var W = host.clientWidth || 380, H = host.clientHeight || 360;
  var renderer = new THREE.WebGLRenderer({canvas: cv, antialias: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); renderer.setSize(W, H, false);
  var scene = new THREE.Scene(); scene.background = new THREE.Color(0x0b1220);
  var cam = new THREE.PerspectiveCamera(45, W / H, 0.1, 500);
  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  var dl = new THREE.DirectionalLight(0xffffff, 0.9); dl.position.set(20, 40, 30); scene.add(dl);
  var rim = new THREE.DirectionalLight(0x8fb4ff, 0.35); rim.position.set(-25, 18, -22); scene.add(rim);   // peeche se halki roshni: khambon ko gehrai
  var grp = new THREE.Group(); scene.add(grp);
  var th = 0.45, ph = 1.08, rad = 60, tgt = {th: 0.45, ph: 1.08, zoom: 1};
  var ext = {x: 24, y: 31, z0: -4, z1: 6}, zoom = 1;
  var probe = new THREE.PerspectiveCamera(45, W / H, 0.1, 500), pv = new THREE.Vector3();
  function orbit(c, r){ c.position.set(r * Math.sin(ph) * Math.sin(th), 11 + r * Math.cos(ph), r * Math.sin(ph) * Math.cos(th)); c.lookAt(0, 11, 0); c.updateMatrixWorld(); }
  var off = {x: 0, y: 0};
  function fitRad(){
    var lo = 15, hi = 300, top = 0.76, bot = hist.length > 1 ? -0.64 : -0.82;
    for (var it = 0; it < 18; it++){
      var mid = (lo + hi) / 2, x0 = 9, x1 = -9, y0 = 9, y1 = -9, bad = false; orbit(probe, mid);
      for (var q = 0; q < 8; q++){
        pv.set(q & 1 ? ext.x : -ext.x, q & 2 ? ext.y : 0, q & 4 ? ext.z1 : ext.z0).project(probe);
        if (pv.z > 1) bad = true;
        x0 = Math.min(x0, pv.x); x1 = Math.max(x1, pv.x); y0 = Math.min(y0, pv.y); y1 = Math.max(y1, pv.y);
      }
      if (!bad && x1 - x0 <= 1.9 && y1 - y0 <= top - bot) { hi = mid; off.x = (x0 + x1) / 2; off.y = (top + bot) / 2 - (y0 + y1) / 2; } else lo = mid;
    }
    return hi;
  }
  function place(){ orbit(cam, rad); cam.setViewOffset(W, H, off.x * W / 2, off.y * H / 2, W, H); }
  function label(txt, col){ var c = document.createElement('canvas'); c.width = 128; c.height = 48; var g = c.getContext('2d');
    g.fillStyle = col || '#e5e7eb'; g.font = 'bold 30px Arial'; g.textAlign = 'center'; g.fillText(txt, 64, 34);
    var t = new THREE.CanvasTexture(c); var sp = new THREE.Sprite(new THREE.SpriteMaterial({map: t, transparent: true})); sp.scale.set(5, 1.9, 1); return sp; }
  var soft = true;
  try { soft = localStorage.getItem('o3soft') !== '0'; } catch(e) {}
  var SOFT = {0xef4444: 0xd98a8a, 0x22c55e: 0x86bc9c, 0xfacc15: 0xd9c580, 0x7f1d1d: 0x8a5f5f, 0x14532d: 0x557d68, 0xfca5a5: 0xe8c4c4, 0xbbf7d0: 0xcbe3d6, 0xfef9c3: 0xece6c9};
  function K(c){ return soft && SOFT[c] !== undefined ? SOFT[c] : c; }
  function softUi(){
    scene.background = new THREE.Color(soft ? 0x1c2333 : 0x0b1220); host.style.background = soft ? '#1c2333' : '#0b1220';
    document.getElementById('o3soft').textContent = soft ? '🌙 Soft ✓' : '🌙 Soft';
  }
  softUi();
  document.getElementById('o3soft').onclick = function(){ soft = !soft; try { localStorage.setItem('o3soft', soft ? '1' : '0'); } catch(e) {} softUi(); build(); };
  function box(x, z, h, col){ var m = new THREE.Mesh(new THREE.BoxGeometry(1.5, Math.max(h, 0.05), 1.5),
      new THREE.MeshPhongMaterial({color: K(col), shininess: soft ? 12 : 70})); m.position.set(x, Math.max(h, 0.05) / 2, z); return m; }
  var hist = [], picks = [], fresh = [], pulse = [], near = null, sel = null;
  var showPx = false, showPb = false;
  try { showPx = localStorage.getItem('o3px') === '1'; showPb = localStorage.getItem('o3pb') === '1'; } catch(e) {}
  function xAt(S, x0, span, k){
    var n = S.length;
    if (k <= S[0]) return x0;
    for (var i = 1; i < n; i++) if (k <= S[i]) return x0 + (i - 1 + (k - S[i-1]) / (S[i] - S[i-1])) * span;
    return x0 + (n - 1) * span;
  }
  function wide(txt, col){ var c = document.createElement('canvas'); c.width = 320; c.height = 48; var g = c.getContext('2d');
    g.fillStyle = col; g.font = 'bold 30px Arial'; g.textAlign = 'center'; g.fillText(txt, 160, 34);
    var sp = new THREE.Sprite(new THREE.SpriteMaterial({map: new THREE.CanvasTexture(c), transparent: true, depthTest: false})); sp.scale.set(12, 1.8, 1); return sp; }
  // khambe ki deewar par seedha (khadi) chhoti likhawat: neeche se upar padhi jaati hai
  function vlabel(txt, col){
    var c = document.createElement('canvas'); c.width = 48; c.height = 160; var g = c.getContext('2d');
    g.translate(24, 80); g.rotate(-Math.PI / 2); g.font = 'bold 34px Arial'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.lineWidth = 6; g.strokeStyle = 'rgba(0,0,0,0.7)'; g.strokeText(txt, 0, 0); g.fillStyle = col; g.fillText(txt, 0, 0);
    return new THREE.Mesh(new THREE.PlaneGeometry(0.95, 3.17), new THREE.MeshBasicMaterial({map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2})); }
  // ⚔️ Yodha: Support aur Resistance par ek-ek pehredar. Price level tod na paaye to yodha bhala maar kar use gira deta hai.
  // ===== Realistic characters: procedural PBR models, environment reflections, IK arms =====
  var HS = 1.75, YV = new THREE.Vector3(0, 1, 0), envTex = null;
  try {
    var pmg = new THREE.PMREMGenerator(renderer), es = new THREE.Scene();
    var gcv = document.createElement('canvas'); gcv.width = 4; gcv.height = 256;
    var gx = gcv.getContext('2d'), gr0 = gx.createLinearGradient(0, 0, 0, 256);
    gr0.addColorStop(0, '#a9bff0'); gr0.addColorStop(0.45, '#46506f'); gr0.addColorStop(1, '#171b2c');
    gx.fillStyle = gr0; gx.fillRect(0, 0, 4, 256);
    es.add(new THREE.Mesh(new THREE.SphereGeometry(40, 16, 12), new THREE.MeshBasicMaterial({map: new THREE.CanvasTexture(gcv), side: THREE.BackSide})));
    [[0xffe9c8, 6, [18, 22, 20], 16, 12], [0x9cc8ff, 3, [-26, 10, -14], 12, 10], [0xffffff, 4, [0, 34, 0], 22, 22], [0xffc27a, 2, [0, 4, 30], 20, 6]].forEach(function(s){
      var m = new THREE.Mesh(new THREE.PlaneGeometry(s[3], s[4]), new THREE.MeshBasicMaterial({color: new THREE.Color(s[0]).multiplyScalar(s[1]), side: THREE.DoubleSide}));
      m.position.set(s[2][0], s[2][1], s[2][2]); m.lookAt(0, 0, 0); es.add(m); });
    envTex = pmg.fromScene(es, 0.03).texture;
  } catch (e) { envTex = null; }
  function SM(c, r, m, o){ var p = {color: c, roughness: r, metalness: m, envMap: envTex, envMapIntensity: 1.15}; if (o) for (var q in o) p[q] = o[q]; return new THREE.MeshStandardMaterial(p); }
  function scaleTex(base, hi, line, rx, ry){
    var c = document.createElement('canvas'); c.width = c.height = 128; var g = c.getContext('2d'); g.fillStyle = base; g.fillRect(0, 0, 128, 128);
    for (var j = -1; j < 9; j++) for (var i = -1; i < 9; i++){
      var x = i * 16 + (j & 1 ? 8 : 0), y = j * 16, gr = g.createRadialGradient(x, y - 3, 1, x, y, 10);
      gr.addColorStop(0, hi); gr.addColorStop(1, base); g.fillStyle = gr; g.strokeStyle = line; g.lineWidth = 1.6;
      g.beginPath(); g.ellipse(x, y, 8.5, 8.5, 0, 0, 6.2832); g.fill(); g.stroke(); }
    var t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx || 3, ry || 2); t.anisotropy = 4; return t; }
  // chhote helpers: stick (tapered), ball, ellipsoid, cone, chain
  function seg(par, mat, a, b, r0, r1, k, n){
    var va = new THREE.Vector3(a[0] * k, a[1] * k, a[2] * k), vb = new THREE.Vector3(b[0] * k, b[1] * k, b[2] * k), d = vb.clone().sub(va), L = d.length();
    var m = new THREE.Mesh(new THREE.CylinderGeometry(r1 * k, r0 * k, L, n || 12, 1), mat);
    m.position.copy(va).addScaledVector(d, 0.5); m.quaternion.setFromUnitVectors(YV, d.multiplyScalar(1 / (L || 1))); par.add(m); return m; }
  function ball(par, mat, p, r, k, sx, sy, sz){ var m = new THREE.Mesh(new THREE.SphereGeometry(r * k, 16, 12), mat); m.position.set(p[0] * k, p[1] * k, p[2] * k); if (sx) m.scale.set(sx, sy, sz); par.add(m); return m; }
  function ell(par, mat, r, p, k, ws){ var m = new THREE.Mesh(new THREE.SphereGeometry(1, ws || 18, ws ? Math.round(ws * 0.75) : 14), mat); m.scale.set(r[0] * k, r[1] * k, r[2] * k); m.position.set(p[0] * k, p[1] * k, p[2] * k); par.add(m); return m; }
  function cone(par, mat, p, rad, h, k, rot){ var m = new THREE.Mesh(new THREE.ConeGeometry(rad * k, h * k, 8), mat); m.position.set(p[0] * k, p[1] * k, p[2] * k); if (rot) m.rotation.set(rot[0], rot[1], rot[2]); par.add(m); return m; }
  function chain(par, mat, pts, rad, k){ for (var i = 0; i < pts.length; i++){ ball(par, mat, pts[i], rad[i], k); if (i) seg(par, mat, pts[i - 1], pts[i], rad[i - 1], rad[i], k, 14); } }
  // do-haddi wala haath (IK): kandha -> kohni -> haath
  var _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3(), _d = new THREE.Vector3(), _e = new THREE.Vector3(), _f = new THREE.Vector3();
  function ik(P0, T, l1, l2, pole, E, H){
    var d = _a.copy(T).sub(P0), L = d.length() || 0.001, mx = l1 + l2 - 0.002;
    if (L > mx) { d.multiplyScalar(mx / L); L = mx; }
    var u = _b.copy(d).multiplyScalar(1 / L), x = (L * L + l1 * l1 - l2 * l2) / (2 * L), h = Math.sqrt(Math.max(l1 * l1 - x * x, 0));
    var n = _c.copy(pole).addScaledVector(u, -pole.dot(u)); if (n.lengthSq() < 1e-6) n.set(0, -1, 0); n.normalize();
    E.copy(P0).addScaledVector(u, x).addScaledVector(n, h); H.copy(P0).add(d); }
  function putSeg(m, a, b){ var d = _d.copy(b).sub(a), L = d.length() || 0.0001; m.position.copy(a).addScaledVector(d, 0.5); m.quaternion.setFromUnitVectors(YV, d.multiplyScalar(1 / L)); m.scale.set(1, L, 1); }
  var POLE_R = new THREE.Vector3(0.5, -1, -0.7), POLE_L = new THREE.Vector3(-0.5, -1, -0.45);

  // Bhala: lakdi ka danda, chamda lipta grip (haath yahin), loha-pheta, patti jaisa phal, laal jhabba. Origin = grip.
  function spear(){
    var g = new THREE.Group(), wood = SM(0x7b4a22, 0.68, 0), wrap = SM(0x3b2414, 0.85, 0), steel = SM(0xdde2ea, 0.22, 1), gold = SM(0xd9a93a, 0.3, 0.95), red = SM(0xb91c1c, 0.8, 0, {side: THREE.DoubleSide});
    function cyl(rb, rt, h, y, mat){ var m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, 12), mat); m.position.y = y; g.add(m); return m; }
    cyl(0.06, 0.045, 3.3, -0.35, wood); cyl(0.078, 0.078, 0.8, 0, wrap); cyl(0.085, 0.085, 0.05, 0.42, gold); cyl(0.085, 0.085, 0.05, -0.42, gold);
    cyl(0.05, 0.075, 0.22, -2.0, steel); cyl(0.075, 0.075, 0.14, 1.28, gold); cyl(0.09, 0.05, 0.3, 1.45, steel);
    var tas = new THREE.Mesh(new THREE.ConeGeometry(0.17, 0.5, 12, 1, true), red); tas.position.y = 1.1; g.add(tas);
    var pr = [[0.0, 0], [0.045, 0.02], [0.14, 0.22], [0.16, 0.38], [0.12, 0.58], [0.05, 0.74], [0, 0.82]].map(function(p){ return new THREE.Vector2(p[0], p[1]); });
    var bl = new THREE.Mesh(new THREE.LatheGeometry(pr, 14), steel); bl.scale.z = 0.22; bl.position.y = 1.55; g.add(bl);
    return g; }
  // Dhaal: gol, ubhri hui, sone ka kinara, rang ki chhalle, beech mein boss
  function makeShield(col, gold, steel){
    var w = new THREE.Group(), sg = new THREE.Group(), R = HS;
    var prof = [[0, 0.07], [0.05, 0.068], [0.07, 0.05], [0.085, 0.022], [0.12, 0.012], [0.24, 0.0], [0.285, -0.01], [0.3, -0.02]].map(function(p){ return new THREE.Vector2(p[0] * R, p[1] * R); });
    sg.add(new THREE.Mesh(new THREE.LatheGeometry(prof, 40), SM(col, 0.45, 0.35, {side: THREE.DoubleSide})));
    [[0.298, 0.012, gold, -0.02], [0.215, 0.008, gold, -0.002], [0.15, 0.006, steel, 0.006]].forEach(function(r){
      var t = new THREE.Mesh(new THREE.TorusGeometry(r[0] * R, r[1] * R, 8, 48), r[2]); t.rotation.x = Math.PI / 2; t.position.y = r[3] * R; sg.add(t); });
    var bs = new THREE.Mesh(new THREE.SphereGeometry(0.055 * R, 16, 10), gold); bs.scale.set(1, 0.55, 1); bs.position.y = 0.068 * R; sg.add(bs);
    var hb = new THREE.Mesh(new THREE.BoxGeometry(0.2 * R, 0.02 * R, 0.03 * R), SM(0x3b2414, 0.85, 0)); hb.position.y = -0.04 * R; sg.add(hb);
    sg.rotation.x = Math.PI / 2; w.add(sg); w.rotation.y = -0.25; return w; }

  function makeMan(col, warrior){
    var g = new THREE.Group(), u = g.userData = {}, k = HS;
    var skin = SM(0xc08a62, 0.6, 0, {emissive: 0x1c0d05}), steel = SM(0xaab3c2, 0.3, 0.92), steelD = SM(0xaab3c2, 0.3, 0.92, {side: THREE.DoubleSide}), gold = SM(0xd9a93a, 0.28, 0.95),
        leather = SM(0x4a2d19, 0.8, 0.05), trou = SM(0x262a35, 0.85, 0), cloth = SM(col, 0.82, 0, {side: THREE.DoubleSide, emissive: col, emissiveIntensity: 0.08}),
        hairM = SM(0x14100d, 0.9, 0), white = SM(0xf2efe6, 0.35, 0), dk = SM(0x0b0b0e, 0.4, 0);
    var up = new THREE.Group(); g.add(up);
    // pair, shin-kavach, jute
    [-1, 1].forEach(function(s){
      var x = s * 0.1;
      seg(g, trou, [x, 0.95, 0], [x * 1.1, 0.5, 0.015], 0.098, 0.068, k, 14); ball(g, trou, [x * 1.1, 0.5, 0.015], 0.068, k);
      seg(g, trou, [x * 1.1, 0.5, 0.015], [x * 1.05, 0.12, 0], 0.064, 0.05, k, 14);
      seg(g, steel, [x * 1.1, 0.47, 0.04], [x * 1.05, 0.15, 0.03], 0.072, 0.056, k, 14); ball(g, steel, [x * 1.1, 0.5, 0.045], 0.062, k, 1, 1, 0.8);
      seg(g, leather, [x * 1.05, 0.2, 0], [x * 1.05, 0.04, 0], 0.062, 0.072, k, 12); ell(g, leather, [0.07, 0.045, 0.13], [x * 1.05, 0.04, 0.06], k, 14);
    });
    ell(g, trou, [0.17, 0.11, 0.115], [0, 0.97, 0], k);
    for (var i = 0; i < 12; i++){ var an = i / 12 * Math.PI * 2, st = new THREE.Mesh(new THREE.BoxGeometry(0.075 * k, 0.27 * k, 0.014 * k), i % 2 ? leather : cloth);
      st.position.set(Math.sin(an) * 0.175 * k, 0.86 * k, Math.cos(an) * 0.125 * k); st.rotation.order = 'YXZ'; st.rotation.set(-0.16, an, 0); g.add(st); }
    // dhad: kurta, chhati ka kavach (cuirass), peti, gala-patti
    var wa = seg(up, cloth, [0, 1.0, 0], [0, 1.16, 0], 0.15, 0.17, k, 20); wa.scale.z = 0.75;
    ell(up, cloth, [0.2, 0.27, 0.125], [0, 1.28, 0], k, 22); ell(up, steel, [0.212, 0.265, 0.136], [0, 1.3, 0.008], k, 24);
    [-1, 1].forEach(function(s){ ell(up, gold, [0.07, 0.05, 0.022], [s * 0.085, 1.37, 0.123], k, 12); });
    ell(up, gold, [0.012, 0.19, 0.02], [0, 1.28, 0.135], k, 8);
    var belt = new THREE.Mesh(new THREE.CylinderGeometry(0.178 * k, 0.178 * k, 0.07 * k, 28), leather); belt.position.set(0, 1.04 * k, 0); belt.scale.z = 0.72; up.add(belt);
    var bk = new THREE.Mesh(new THREE.BoxGeometry(0.07 * k, 0.06 * k, 0.02 * k), gold); bk.position.set(0, 1.04 * k, 0.13 * k); up.add(bk);
    var gor = new THREE.Mesh(new THREE.TorusGeometry(0.09 * k, 0.02 * k, 8, 28), gold); gor.rotation.x = Math.PI / 2; gor.position.set(0, 1.52 * k, 0); up.add(gor);
    seg(up, skin, [0, 1.5, 0], [0, 1.63, 0.01], 0.053, 0.048, k, 12);
    [-1, 1].forEach(function(s){ ell(up, steel, [0.105, 0.07, 0.105], [s * 0.255, 1.5, 0], k, 16); ell(up, gold, [0.11, 0.02, 0.11], [s * 0.255, 1.455, 0], k, 16); });
    // cape (hawa mein lehrata)
    var cg = new THREE.PlaneGeometry(0.5 * k, 0.95 * k, 8, 14); cg.translate(0, -0.475 * k, 0);
    var cape = new THREE.Mesh(cg, cloth); cape.position.set(0, 1.58 * k, -0.15 * k); up.add(cape); u.cape = cape; u.capeBase = cg.attributes.position.array.slice();
    // sir: chehra, moochh-daadhi, topi (helmet), kalgi
    var head = new THREE.Group(); head.position.set(0, 1.69 * k, 0.01 * k); up.add(head); u.head = head;
    ell(head, skin, [0.092, 0.108, 0.1], [0, 0.03, 0], k, 24); ell(head, skin, [0.078, 0.072, 0.088], [0, -0.04, 0.018], k, 20);
    ell(head, skin, [0.019, 0.034, 0.03], [0, 0.0, 0.098], k, 10); ball(head, skin, [0, -0.02, 0.122], 0.017, k, 1.1, 0.8, 0.9);
    [-1, 1].forEach(function(s){
      ell(head, white, [0.017, 0.011, 0.008], [s * 0.037, 0.032, 0.089], k, 10); ball(head, dk, [s * 0.037, 0.032, 0.096], 0.0075, k);
      ell(head, hairM, [0.03, 0.006, 0.01], [s * 0.038, 0.056, 0.089], k, 8).rotation.z = -s * 0.2;
      ell(head, skin, [0.012, 0.03, 0.018], [s * 0.094, 0.01, 0], k, 8); ell(head, steel, [0.011, 0.062, 0.05], [s * 0.098, -0.01, 0.03], k, 10);
      ell(head, hairM, [0.018, 0.02, 0.012], [s * 0.04, -0.04, 0.09], k, 8); });
    ell(head, hairM, [0.052, 0.013, 0.016], [0, -0.028, 0.098], k, 10); ell(head, hairM, [0.07, 0.055, 0.06], [0, -0.085, 0.04], k, 14);
    var dome = new THREE.Mesh(new THREE.SphereGeometry(0.108 * k, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.56), steelD); dome.position.set(0, 0.06 * k, 0); head.add(dome);
    var rim = new THREE.Mesh(new THREE.TorusGeometry(0.108 * k, 0.009 * k, 8, 32), gold); rim.rotation.x = Math.PI / 2; rim.position.set(0, 0.043 * k, 0); head.add(rim);
    var ng = new THREE.Mesh(new THREE.CylinderGeometry(0.11 * k, 0.125 * k, 0.075 * k, 24, 1, true, Math.PI * 0.5, Math.PI), steelD); ng.position.set(0, 0.008 * k, 0); head.add(ng);
    ell(head, gold, [0.012, 0.02, 0.1], [0, 0.167, 0], k, 8);
    var pg = new THREE.BoxGeometry(0.024 * k, 0.1 * k, 0.34 * k, 1, 3, 14), pa = pg.attributes.position.array;
    for (var q = 0; q < pa.length; q += 3){ var zn = pa[q + 2] / (0.17 * k); pa[q + 1] += 0.06 * k * (1 - zn * zn) - 0.05 * k * Math.max(0, zn); }
    pg.attributes.position.needsUpdate = true;
    var plume = new THREE.Mesh(pg, cloth); plume.position.set(0, 0.17 * k, -0.01 * k); head.add(plume); u.plume = plume; u.plumeBase = pa.slice();
    // haath: kandhe se IK
    function mkArm(s){
      var a = {s: s, sh: new THREE.Vector3(s * 0.255 * k, 1.48 * k, 0), L1: 0.30 * k, L2: 0.29 * k, E: new THREE.Vector3(), H: new THREE.Vector3(), T: new THREE.Vector3(), P: new THREE.Vector3()};
      a.ua = new THREE.Mesh(new THREE.CylinderGeometry(0.044 * k, 0.056 * k, 1, 14), skin); a.fa = new THREE.Mesh(new THREE.CylinderGeometry(0.034 * k, 0.045 * k, 1, 14), skin);
      a.br = new THREE.Mesh(new THREE.CylinderGeometry(0.046 * k, 0.05 * k, 1, 14), steel); a.el = new THREE.Mesh(new THREE.SphereGeometry(0.047 * k, 12, 10), skin);
      a.hd = new THREE.Mesh(new THREE.SphereGeometry(0.046 * k, 14, 10), skin);
      [a.ua, a.fa, a.br, a.el, a.hd].forEach(function(m){ g.add(m); }); return a; }
    var arms = [mkArm(1), mkArm(-1)], shield = makeShield(col, gold, steel); g.add(shield);
    var sp = spear(); sp.position.set(0.62, 2.05, 0.28); g.add(sp); u.spear = sp;
    // zameen par chamakta ghera (team ke rang ka)
    var ringM = new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide});
    var ring = new THREE.Mesh(new THREE.RingGeometry(0.75, 1.05, 48), ringM); ring.rotation.x = -Math.PI / 2; ring.position.y = 0.04; g.add(ring);
    var disc = new THREE.Mesh(new THREE.CircleGeometry(0.75, 40), new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: 0.14, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide})); disc.rotation.x = -Math.PI / 2; disc.position.y = 0.035; g.add(disc);
    u.pose = function(bob){
      var i, a, p;
      arms[0].T.copy(sp.position); arms[1].T.set(-0.56, 2.0, 0.2);
      for (i = 0; i < 2; i++){
        a = arms[i]; p = a.P.set(a.sh.x, a.sh.y + bob, a.sh.z); ik(p, a.T, a.L1, a.L2, a.s > 0 ? POLE_R : POLE_L, a.E, a.H);
        putSeg(a.ua, p, a.E); putSeg(a.fa, a.E, a.H); putSeg(a.br, _e.copy(a.E).lerp(a.H, 0.25), _f.copy(a.E).lerp(a.H, 0.92));
        a.el.position.copy(a.E); a.hd.position.copy(a.H); }
      shield.position.copy(arms[1].H).add(_e.set(-0.06, 0.1, 0.17)); };
    u.tick = function(now, q){
      var bob = Math.sin(now * 1.8 + q) * 0.006 * k, j, x, y, dd, ca = cape.geometry.attributes.position.array, cb = u.capeBase, pa2 = plume.geometry.attributes.position.array, pb = u.plumeBase;
      up.position.y = bob; head.rotation.y += ((u.look || 0) * 0.45 - head.rotation.y) * 0.08; head.rotation.x = Math.sin(now * 0.9 + q) * 0.02;
      for (j = 0; j < ca.length; j += 3){ x = cb[j]; y = cb[j + 1]; dd = Math.min(1, -y / (0.95 * k));
        ca[j + 2] = cb[j + 2] - dd * 0.06 * k - dd * dd * Math.sin(now * 2.2 + y * 5 / k + x * 3 / k + q) * 0.05 * k + Math.sin(x * 20 / k) * 0.01 * k * dd; ca[j] = x * (1 + dd * 0.12); }
      cape.geometry.attributes.position.needsUpdate = true; cape.geometry.computeVertexNormals();
      for (j = 0; j < pa2.length; j += 3) pa2[j] = pb[j] + Math.sin(now * 3.1 + pb[j + 2] * 9 / k + q) * 0.014 * k * (pb[j + 1] + 0.05 * k) / (0.15 * k);
      plume.geometry.attributes.position.needsUpdate = true;
      ringM.opacity = 0.45 + 0.15 * Math.sin(now * 3 + q); u.pose(bob); };
    u.tick(0, 0);
    g.visible = false; scene.add(g); return g;
  }

  // Dragon (+x ki taraf munh): chhilke wali khaal, seeng, daant, jhilli jaise par, hilti hui poonch
  function makeDragon(){
    var outer = new THREE.Group(), g = new THREE.Group(), u = {}, i, DS = 0.5; g.scale.set(DS, DS, DS); outer.add(g);
    var sT = scaleTex('#6b2210', '#d2551d', '#260a03', 4, 2), sB = scaleTex('#303030', '#ffffff', '#000000', 4, 2), bT = scaleTex('#9c7236', '#f2d18a', '#5e4216', 3, 4), bB = scaleTex('#303030', '#ffffff', '#000000', 3, 4);
    var skin = SM(0xffffff, 0.48, 0.2, {map: sT, bumpMap: sB, bumpScale: 1.4, emissive: 0x240800}), belly = SM(0xffffff, 0.5, 0.08, {map: bT, bumpMap: bB, bumpScale: 1.0}),
        horn = SM(0xe9dcc0, 0.4, 0.15), claw = SM(0x211a16, 0.35, 0.4), eyeM = new THREE.MeshBasicMaterial({color: 0xffb000}), mouthM = SM(0x7a1414, 0.6, 0, {emissive: 0x6a1000, emissiveIntensity: 0.8}),
        tooth = SM(0xf4ecd8, 0.3, 0.1), spineM = SM(0x401508, 0.5, 0.3), boneM = SM(0x4a1a10, 0.55, 0.25), dark = SM(0x120808, 0.5, 0.3),
        membrane = SM(0x8a2418, 0.7, 0, {side: THREE.DoubleSide, transparent: true, opacity: 0.93, emissive: 0x3a0800, emissiveIntensity: 0.6});
    ell(g, skin, [1.95, 0.85, 0.82], [0, 0, 0], 1, 28); ell(g, belly, [1.8, 0.6, 0.7], [0.1, -0.3, 0], 1, 24); ell(g, skin, [0.9, 0.88, 0.86], [0.95, 0.08, 0], 1, 22); ell(g, skin, [0.8, 0.8, 0.8], [-1.0, 0.05, 0], 1, 20);
    var N = [[1.5, 0.35, 0], [1.95, 0.8, 0], [2.3, 1.3, 0], [2.7, 1.65, 0], [3.1, 1.75, 0]], NR = [0.55, 0.46, 0.38, 0.33, 0.3];
    chain(g, skin, N, NR, 1);
    chain(g, belly, N.map(function(p){ return [p[0] + 0.07, p[1] - 0.1, 0]; }), NR.map(function(r){ return r * 0.78; }), 1);
    for (i = 0; i < 9; i++){ var bx = 1.3 - i * 0.37, by = 0.85 * Math.sqrt(Math.max(0, 1 - Math.pow(bx / 1.95, 2))) + 0.02, hh = 0.32 - i * 0.012; cone(g, spineM, [bx, by + hh * 0.4, 0], 0.07, hh, 1, [0, 0, 0.35]); }
    for (i = 1; i < N.length; i++) cone(g, spineM, [N[i][0] - 0.06, N[i][1] + NR[i] * 0.95 + 0.08, 0], 0.06, 0.24, 1, [0, 0, 0.45]);
    // sir
    var head = new THREE.Group(); head.position.set(3.1, 1.75, 0); head.rotation.z = -0.25; g.add(head); u.head = head;
    ell(head, skin, [0.52, 0.36, 0.38], [0.1, 0, 0], 1, 22); ell(head, skin, [0.7, 0.2, 0.25], [0.85, -0.02, 0], 1, 20); ell(head, mouthM, [0.65, 0.1, 0.2], [0.8, -0.1, 0], 1, 14);
    cone(head, horn, [1.3, 0.2, 0], 0.05, 0.16, 1, [0, 0, -0.3]);
    [-1, 1].forEach(function(s){
      ball(head, dark, [1.45, 0.09, s * 0.1], 0.03, 1); ell(head, skin, [0.2, 0.06, 0.1], [0.5, 0.28, s * 0.27], 1, 10).rotation.x = -s * 0.4;
      ball(head, eyeM, [0.62, 0.17, s * 0.3], 0.075, 1, 1, 1, 0.8); ell(head, dark, [0.012, 0.07, 0.03], [0.69, 0.17, s * 0.315], 1, 8);
      cone(head, horn, [0.1, -0.05, s * 0.38], 0.06, 0.4, 1, [s * 0.7, 0, 1.2]);
      chain(head, horn, [[0.0, 0.3, s * 0.24], [-0.3, 0.55, s * 0.34], [-0.75, 0.62, s * 0.48], [-1.1, 0.42, s * 0.6]], [0.1, 0.08, 0.05, 0.012], 1);
      for (var t = 0; t < 7; t++) cone(head, tooth, [0.55 + t * 0.14, -0.21, s * 0.17], 0.03, 0.14, 1, [Math.PI, 0, 0]); });
    var jaw = new THREE.Group(); jaw.position.set(0.28, -0.16, 0); head.add(jaw); u.jaw = jaw;
    ell(jaw, skin, [0.62, 0.11, 0.2], [0.42, -0.03, 0], 1, 16); ell(jaw, mouthM, [0.46, 0.04, 0.14], [0.45, 0.06, 0], 1, 10);
    [-1, 1].forEach(function(s){ for (var t = 0; t < 6; t++) cone(jaw, tooth, [0.3 + t * 0.1, 0.12, s * 0.15], 0.025, 0.11, 1); });
    // taange (udte waqt samete hue)
    function leg(x0, s, hind){
      var hip = [x0, -0.3, s * 0.62], kn = hind ? [x0 + 0.3, -0.95, s * 0.66] : [x0 - 0.35, -0.95, s * 0.62], an = hind ? [x0 - 0.35, -1.45, s * 0.6] : [x0 + 0.25, -1.4, s * 0.58], r = hind ? [0.3, 0.2, 0.12] : [0.22, 0.15, 0.09];
      chain(g, skin, [hip, kn, an], r, 1); ell(g, skin, [0.2, 0.06, 0.14], [an[0] + 0.1, an[1] - 0.05, an[2]], 1, 10);
      for (var j = -1; j <= 1; j++) cone(g, claw, [an[0] + 0.28, an[1] - 0.1, an[2] + j * 0.09], 0.04, 0.2, 1, [0, 0, -2.0]); }
    [-1, 1].forEach(function(s){ leg(-0.75, s, true); leg(0.95, s, false); });
    // poonch: ek ke andar ek jodh
    var TL = [0.85, 0.85, 0.85, 0.8, 0.78, 0.72, 0.66, 0.6, 0.55].map(function(v){ return v * 0.85; }), TR = [0.5, 0.44, 0.38, 0.33, 0.28, 0.23, 0.18, 0.14, 0.1, 0.06], par = g, tj = [];
    for (i = 0; i < TL.length; i++){
      var jn = new THREE.Group(); jn.position.set(i ? -TL[i - 1] : -1.7, 0, 0); par.add(jn);
      var cg = new THREE.CylinderGeometry(TR[i + 1], TR[i], TL[i], 14, 1); cg.rotateZ(Math.PI / 2); cg.translate(-TL[i] / 2, 0, 0);
      jn.add(new THREE.Mesh(cg, skin)); jn.add(new THREE.Mesh(new THREE.SphereGeometry(TR[i], 14, 10), skin));
      cone(jn, spineM, [-TL[i] * 0.5, TR[i] + 0.08, 0], TR[i] * 0.35 + 0.03, 0.22 - i * 0.012, 1, [0, 0, 0.3]);
      tj.push(jn); par = jn; }
    var sh = new THREE.Shape(); sh.moveTo(0, 0); sh.quadraticCurveTo(-0.2, 0.5, -0.8, 0); sh.quadraticCurveTo(-0.2, -0.5, 0, 0);
    var bg = new THREE.ExtrudeGeometry(sh, {depth: 0.04, bevelEnabled: false}); bg.translate(0, 0, -0.02); bg.rotateX(Math.PI / 2);
    var blade = new THREE.Mesh(bg, skin); blade.position.set(-TL[TL.length - 1], 0, 0); par.add(blade);
    // par: haddi + jhilli
    function wing(side){
      var w = new THREE.Group(), c = new THREE.Group(), K = 1.2; w.position.set(0.3, 0.75, side * 0.5); g.add(w); c.rotation.x = side * Math.PI / 2; w.add(c);
      var Sh = [0.1 * K, 0], Wr = [0.6 * K, 1.6 * K], F = [[1.6, 3.1], [0.5, 3.9], [-0.7, 3.4], [-1.6, 2.2]].map(function(p){ return [p[0] * K, p[1] * K]; }), Rt = [-1.15 * K, 0.15 * K];
      var s2 = new THREE.Shape(); s2.moveTo(Sh[0], Sh[1]); s2.lineTo(Wr[0], Wr[1]); s2.lineTo(F[0][0], F[0][1]);
      for (var q = 1; q < 4; q++){ var a = F[q - 1], b = F[q]; s2.quadraticCurveTo((a[0] + b[0]) / 2 * 0.8 + Wr[0] * 0.2, (a[1] + b[1]) / 2 * 0.78 + Wr[1] * 0.22, b[0], b[1]); }
      s2.quadraticCurveTo((F[3][0] + Rt[0]) / 2 + 0.1, (F[3][1] + Rt[1]) / 2 * 0.8, Rt[0], Rt[1]); s2.lineTo(Sh[0], Sh[1]);
      c.add(new THREE.Mesh(new THREE.ShapeGeometry(s2, 12), membrane));
      seg(c, boneM, [Sh[0], Sh[1], 0], [Wr[0], Wr[1], 0], 0.11, 0.07, 1, 10); ball(c, skin, [Sh[0], Sh[1], 0], 0.2, 1);
      F.forEach(function(f){ seg(c, boneM, [Wr[0], Wr[1], 0], [f[0], f[1], 0], 0.055, 0.012, 1, 8); });
      cone(c, claw, [Wr[0] + 0.15, Wr[1] + 0.05, 0], 0.05, 0.28, 1, [0, 0, -1.2]);
      return w; }
    u.wings = [wing(1), wing(-1)]; u.tail = tj; u.jawOpen = 0; u.jo = 0;
    outer.userData = u; outer.visible = false; scene.add(outer); return outer;
  }
  function glowTex(a, b){ var c = document.createElement('canvas'); c.width = c.height = 64; var g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 2, 32, 32, 32);
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.25, a); gr.addColorStop(0.7, b); gr.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); }
  var fireTex = [glowTex('rgba(255,210,70,.95)', 'rgba(255,110,20,.55)'), glowTex('rgba(255,140,40,.95)', 'rgba(220,50,10,.5)')];
  var fire = [0, 1, 2, 3, 4, 5, 6].map(function(i){ var m = new THREE.Sprite(new THREE.SpriteMaterial({map: fireTex[i % 2], blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0.9})); m.visible = false; scene.add(m); return m; });
  var FLY = 13, foeDir = 1, priceTag = null;
  function flap(now, fast, folded){
    var u = foe.userData, sp = fast ? 16 : 7, a = folded ? 1.3 : Math.sin(now * sp) * 0.8 + 0.1;
    u.wings[0].rotation.x = -a; u.wings[1].rotation.x = a;
    u.wings.forEach(function(w, k){ w.rotation.y = folded ? 0 : (k ? -1 : 1) * Math.cos(now * sp) * 0.18; });
    u.tail.forEach(function(j, i){ j.rotation.z = folded ? 0.04 : Math.sin(now * 3.2 - i * 0.55) * 0.08 - 0.01; j.rotation.y = folded ? 0 : Math.sin(now * 2.1 - i * 0.6) * 0.12; });
    u.jo += (u.jawOpen - u.jo) * 0.25;
    u.jaw.rotation.z = -(0.07 + 0.03 * Math.sin(now * 2.3) + u.jo * 0.62);
    u.head.rotation.z = -0.25 + Math.sin(now * 2.2) * 0.04 - u.jo * 0.15;
  }
  function hideFire(){ fire.forEach(function(f){ f.visible = false; }); }
  var army = {sup: makeMan(0x16a34a, true), res: makeMan(0xdc2626, true), sup2: makeMan(0x16a34a, true), res2: makeMan(0xdc2626, true)};
  var foe = makeDragon(), lance = spear(); lance.visible = false; scene.add(lance);
  var post = {}, watch = {}, fight = null, foeX = 0, foeHas = false;
  var cry = wide('💥 ब्रेक नहीं कर पाया!', '#fde047'); cry.visible = false; cry.renderOrder = 9; scene.add(cry);
  var cry2 = wide('🔥 LEVEL TOOT GAYA!', '#fb923c'); cry2.visible = false; cry2.renderOrder = 9; scene.add(cry2);
  // har yodha ke upar naam ka board: level, haalat (Strong / WTT / WTB) aur kitni baar bachaya
  function makeBoard(){ var c = document.createElement('canvas'); c.width = 320; c.height = 96;
    var t = new THREE.CanvasTexture(c); var sp = new THREE.Sprite(new THREE.SpriteMaterial({map: t, transparent: true, depthTest: false}));
    sp.scale.set(7.4, 2.22, 1); sp.renderOrder = 8; sp.visible = false; sp.userData = {c: c, t: t, key: ''}; scene.add(sp); return sp; }
  var board = {sup: makeBoard(), res: makeBoard()};
  function paint(sp, top, sub, col){
    var u = sp.userData, key = top + '|' + sub + '|' + col; if (u.key === key) return; u.key = key;
    var g = u.c.getContext('2d'); g.clearRect(0, 0, 320, 96); g.fillStyle = 'rgba(15,23,42,.88)'; g.fillRect(4, 4, 312, 88);
    g.strokeStyle = col; g.lineWidth = 6; g.strokeRect(4, 4, 312, 88); g.textAlign = 'center';
    g.fillStyle = '#fff'; g.font = 'bold 34px Arial'; g.fillText(top, 160, 42);
    g.fillStyle = col; g.font = 'bold 28px Arial'; g.fillText(sub, 160, 79); u.t.needsUpdate = true;
  }
  function armyReset(){ watch = {}; fight = null; foeHas = false; lance.visible = false; cry.visible = false; cry2.visible = false; hideFire(); if (priceTag) priceTag.visible = false; }
  function strike(side, type){ if (!fight && post[side] && foe.visible) fight = {side: side, type: type || 'kill', t0: performance.now() / 1000, from: foe.position.x, fy: foe.position.y}; }
  // level ke paas pahunch kar (step ka 20%) wapas mude (step ka 60%) = break nahi kar paya
  function judge(side, lvl, spot, step){
    var w = watch[side]; if (!w || w.lvl !== lvl) w = watch[side] = {lvl: lvl, touch: false, broken: false, saves: 0};
    w.near = Math.abs(spot - lvl) <= 0.6 * step;
    var d = side === 'res' ? spot - lvl : lvl - spot;            // + matlab level ke paar
    if (d > 0.5 * step) { if (!w.broken) strike(side, 'break'); w.broken = true; w.touch = false; }
    else if (d >= -0.2 * step) w.touch = true;
    else if ((w.touch && d <= -0.6 * step) || (w.broken && d < 0)) { w.touch = false; w.broken = false; w.saves++; strike(side); }
  }
  function armyUpdate(p, sx, step, spot){
    post = p; foeX = sx;
    if (!foeHas) { foeHas = true; foe.position.set(sx, FLY, 3); }
    foe.visible = true;
    if (!priceTag) priceTag = makeBoard();
    paint(priceTag, '🐉 PRICE', String(Math.round(spot)), '#fb923c');
    ['sup', 'res'].forEach(function(s){ if (p[s]) judge(s, p[s].lvl, spot, step); });
  }
  function stepArmy(now){
    if (!foeHas) return;
    ['sup', 'res', 'sup2', 'res2'].forEach(function(key, q){
      var g = army[key], at = post[key], u = g.userData;
      if (!at) { g.visible = false; u.born = 0; return; }
      if (!u.born) { u.born = now; g.visible = true; }
      var big = key.length === 3 ? 1.1 : 0.85, grow = Math.min(1, (now - u.born) / 0.6);
      var w = watch[key], mine = fight && fight.side === key, ft = mine ? now - fight.t0 : 0;
      var down = (w && w.broken && !mine) || (mine && fight.type === 'break' && ft > 0.6);   // level toot gaya: yodha gira hua
      var alert = !mine && !down && w && w.near, win = mine && fight.type === 'kill' && ft > 1.3;
      var face = foe.position.x > at.x ? 1 : -1;
      g.position.set(at.x, at.y + Math.sin(now * (alert ? 8 : 2.5) + q) * (alert ? 0.12 : 0.06), at.z);
      g.scale.set(big * grow, big * grow, big * grow);
      g.rotation.set(0, win ? th + (ft - 1.3) * 7 : th, down ? 1.35 : alert ? -0.2 * face : 0);   // jeet par ghoomta hai
      u.spear.visible = !(mine && fight.type === 'kill' && ft > 0.55 && ft < 1.3);
      u.spear.rotation.z = alert || (mine && !win) ? -0.9 * face : 0;                              // bhala price ki taraf
      u.spear.position.y = win ? 2.8 + Math.sin(now * 10) * 0.25 : 2.05;                           // jeet: bhala upar
      u.look = face; u.tick(now, q);                                                               // saans, cape, haath (IK)
      var bd = board[key];
      if (bd) {
        var wt = (data && data.wt || []).filter(function(x){ return x.side === key; })[0];
        var state = down ? '💀 TOOT GAYA' : win ? '🏆 BACHA LIYA' : alert ? '⚔️ SAAVDHAN' : wt ? '⚠️ ' + wt.dir + ' ' + Math.round(wt.pct) + '%' : '💪 STRONG';
        paint(bd, (key === 'sup' ? 'S ' : 'R ') + Math.round(at.lvl), state + (w && w.saves ? ' · 🛡' + w.saves : ''), down || alert ? '#f87171' : wt ? '#fde047' : '#86efac');
        bd.visible = true; bd.position.set(at.x, at.y + 4.9, at.z);
      }
    });
    ['sup', 'res'].forEach(function(k){ if (!post[k]) board[k].visible = false; });
    foe.scale.set(1.35, 1.35, 1.35); foe.userData.jawOpen = 0; lance.visible = false; cry.visible = false; cry2.visible = false; hideFire();
    var tag = function(){ if (priceTag) { priceTag.visible = foe.visible; priceTag.position.set(foe.position.x, foe.position.y + 3.4, foe.position.z); } };
    var face = function(dx){ if (dx > 0.3) foeDir = 1; else if (dx < -0.3) foeDir = -1; foe.rotation.set(0, foeDir > 0 ? 0 : Math.PI, 0); };
    function cruise(){                                           // aaram se spot par mandrata hai
      var dx = foeX - foe.position.x; face(dx);
      foe.position.x += dx * 0.05; foe.position.y += (FLY + Math.sin(now * 2.2) * 0.8 - foe.position.y) * 0.08; foe.position.z += (3 - foe.position.z) * 0.1;
      flap(now, Math.abs(dx) > 1, false);
    }
    if (!fight) { foe.visible = true; cruise(); tag(); return; }
    var t = now - fight.t0, at = post[fight.side];
    if (!at || t > 3.4) { fight = null; foe.position.set(foeX, FLY + 9, 3); foe.visible = true; cruise(); tag(); return; }   // upar se naya dragon utarta hai
    var side = fight.from > at.x ? 1 : -1, hx = at.x + side * 3.6, hy = at.y + 2.4, hz = 2;
    foe.visible = true;
    if (fight.type === 'break') {                                // aag ugalta hua level ke paar
      var beyond = at.x + (fight.side === 'res' ? 4.5 : -4.5), r = Math.min(1, t / 1.6);
      foe.scale.set(1.7, 1.7, 1.7); face(beyond - fight.from);
      foe.position.set(fight.from + (beyond - fight.from) * r, fight.fy + (hy + 2 - fight.fy) * Math.min(1, t / 0.6), 3 - Math.min(1, t / 0.6));
      foe.userData.jawOpen = t > 0.25 && t < 1.95 ? 1 : 0; flap(now, true, false);
      if (t > 0.3 && t < 1.9) fire.forEach(function(f, i){
        var k = (t * 2.2 + i / fire.length) % 1, mx = foe.position.x + foeDir * 4.2, my = foe.position.y + 1.7;
        f.visible = true; f.position.set(mx + (at.x - mx) * k, my + (at.y + 1.8 - my) * k, foe.position.z + (at.z - foe.position.z) * k);
        var fs = 0.8 + k * 3.6; f.scale.set(fs, fs, fs); f.material.opacity = 0.95 - k * 0.5; });
      if (t > 0.6) { cry2.visible = true; cry2.position.set(at.x, at.y + 7.8, 2.5); }
      tag(); return;
    }
    if (t < 0.7) {                                               // level par jhapatta
      var k1 = t / 0.7; face(at.x - fight.from); flap(now, true, false);
      foe.position.set(fight.from + (hx - fight.from) * k1, fight.fy + (hy - fight.fy) * k1, 3 + (hz - 3) * k1);
    } else if (t < 1.15) {                                       // bhala udta hai
      var k = (t - 0.7) / 0.45, a = new THREE.Vector3(at.x, at.y + 2.4, at.z), b = new THREE.Vector3(hx, hy, hz);
      face(-side); flap(now, true, false); foe.position.set(hx, hy, hz); lance.visible = true; lance.position.lerpVectors(a, b, k);
      lance.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.sub(a).normalize());
    } else {                                                     // dragon ghoomta hua girta hai
      var f = Math.min(1, (t - 1.15) / 1.1), y = hy + (0.8 - hy) * f * f;
      foe.rotation.set(f * 2.6, foeDir > 0 ? 0 : Math.PI, -f * 1.2); foe.position.set(hx + side * f * 1.5, y, hz); flap(now, false, true);
      foe.visible = t < 2.8; lance.visible = t < 2.8; lance.position.set(foe.position.x, y + 0.9, hz); lance.rotation.set(0.3, 0, 0.6);
      cry.visible = true; cry.position.set(at.x, at.y + 7.8, 2.5);
    }
    tag();
  }
  function build(){
    if (!data) return;
    while (grp.children.length) { var o = grp.children.pop(); if (o.geometry) o.geometry.dispose(); if (o.material) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); } }
    picks = []; fresh = []; pulse = [];
    var full = data.strikes, a0 = 0, a1 = full.length;
    if (near === null) near = (host.clientWidth || window.innerWidth) < 600;
    if (near) { var at = 0; full.forEach(function(k, i){ if (Math.abs(k - data.spot) < Math.abs(full[at] - data.spot)) at = i; });
      a0 = Math.max(0, at - 5); a1 = Math.min(full.length, at + 6); }
    var S = full.slice(a0, a1), n = S.length, span = 2.6;
    function cut(a){ return (a || full.map(function(){ return 0; })).slice(a0, a1); }
    var cc = cut(data.cchg), pc = cut(data.pchg), c, p;
    if (mode === 'chg') { c = cc.map(Math.abs); p = pc.map(Math.abs); }
    else if (mode === 'gex') { c = cut(data.cgex); p = cut(data.pgex); }
    else { c = cut(mode === 'oi' ? data.coi : data.cvol); p = cut(mode === 'oi' ? data.poi : data.pvol); }
    var tall = c.concat(p);
    if (mode === 'oi') tall = tall.concat(c.map(function(v, i){ return v + Math.max(-cc[i], 0); }), p.map(function(v, i){ return v + Math.max(-pc[i], 0); }));
    var mx = Math.max.apply(null, tall.concat([1])), sc = 20 / mx;
    var x0 = -(n - 1) * span / 2, all = [], hc = [], hp = [];
    var floor = new THREE.Mesh(new THREE.BoxGeometry(n * span + 2, 0.3, 7), new THREE.MeshPhongMaterial({color: soft ? 0x2b3448 : 0x1e293b})); floor.position.set(0, -0.15, 0); grp.add(floor);
    function khamba(i, x, z, val, chg, col, naya, side){
      var h = val * sc, up = mode === 'oi' ? Math.min(Math.max(chg, 0), val) * sc : 0, down = mode === 'oi' ? Math.max(-chg, 0) * sc : 0;
      var base = box(x, z, h - up, col); base.userData = {i: a0 + i, side: side}; grp.add(base); picks.push(base);
      if (up > 0.05) {                                   // aaj juda hua OI: chamakta hissa
        var t = new THREE.Mesh(new THREE.BoxGeometry(1.56, up, 1.56), new THREE.MeshPhongMaterial({color: K(naya), emissive: K(naya), emissiveIntensity: soft ? 0.2 : 0.45}));
        t.position.set(x, h - up / 2, z); t.userData = {i: a0 + i, side: side}; grp.add(t); picks.push(t); fresh.push(t);
      }
      if (down > 0.05) {                                 // ghata hua OI: khali frame
        var eg = new THREE.EdgesGeometry(new THREE.BoxGeometry(1.5, down, 1.5));
        var fr = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({color: K(naya)})); fr.position.set(x, h + down / 2, z); grp.add(fr);
      }
      return h + down;
    }
    for (var i = 0; i < n; i++){
      var x = x0 + i * span, k = S[i];
      var isS = data.sup != null && Math.abs(k - data.sup) < 1e-6, isR = data.res != null && Math.abs(k - data.res) < 1e-6;
      var cneg = mode === 'chg' && cc[i] < 0, pneg = mode === 'chg' && pc[i] < 0;
      hc.push(khamba(i, x, -1.4, c[i], cc[i], cneg ? 0x7f1d1d : isR ? 0xfacc15 : 0xef4444, isR ? 0xfef9c3 : 0xfca5a5, 'C'));
      hp.push(khamba(i, x, 1.4, p[i], pc[i], pneg ? 0x14532d : isS ? 0xfacc15 : 0x22c55e, isS ? 0xfef9c3 : 0xbbf7d0, 'P'));
      all.push({x: x, z: -1.4, h: c[i] * sc, top: hc[i]}); all.push({x: x, z: 1.4, h: p[i] * sc, top: hp[i]});
      // strike khambe ke andar (khadi likhawat), har mode mein: sirf bade khambon par; chhote khambon par nahi
      [[c[i] * sc, -1.4, 0, isR], [p[i] * sc, 1.4, 1, isS]].forEach(function(m){
        var hh = m[0]; if (hh < 3.5) return;
        var vt = vlabel(String(Math.round(k)), m[3] ? '#fde047' : '#ffffff');
        vt.position.set(x, m[2] ? 0.15 + 1.585 : hh - 0.15 - 1.585, m[1] + 0.76); vt.renderOrder = 4; grp.add(vt);
      });
    }
    all.sort(function(a, b){ return b.h - a.h; });
    var top3 = all.slice(0, 3).filter(function(r){ return r.h > 0.05; }), rc = ['#fde047', '#e5e7eb', '#fdba74'];
    top3.forEach(function(r, q){
      var bd = label(String(q + 1), rc[q]); bd.position.set(r.x, r.top + 9.6, r.z); bd.scale.set(4.2, 1.6, 1); grp.add(bd);
    });
    // OI badlav: sabse bade 3 judne / ghatne wale khambon par ▲ / ▼ ke saath ginti
    if (mode === 'oi') {
      var chs = [];
      S.forEach(function(k, q){ chs.push({x: x0 + q * span, z: -1.4, v: cc[q], t: hc[q]}); chs.push({x: x0 + q * span, z: 1.4, v: pc[q], t: hp[q]}); });
      chs.filter(function(r){ return Math.abs(r.v) > 0; }).sort(function(a, b){ return Math.abs(b.v) - Math.abs(a.v); }).slice(0, 3).forEach(function(r){
        var cl = wide((r.v > 0 ? '▲ ' : '▼ ') + num(Math.abs(r.v)), r.v > 0 ? '#fde047' : '#f87171');
        cl.scale.set(8, 1.2, 1); cl.position.set(r.x, r.t + 2.4, r.z); cl.renderOrder = 6; grp.add(cl);
      });
    }
    var sx = xAt(S, x0, span, data.spot);
    var sl = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.12, 8), new THREE.MeshBasicMaterial({color: 0xfb923c})); sl.position.set(sx, 0.2, 0); grp.add(sl);
    var sw = new THREE.Mesh(new THREE.BoxGeometry(0.1, 25, 0.1), new THREE.MeshBasicMaterial({color: 0xfb923c, transparent: true, opacity: 0.35})); sw.position.set(sx, 12.5, 0); grp.add(sw);
    // floor grid: har strike par ek patli line + beech ki line (strike padhna aasan)
    var gp = [];
    for (var gi = 0; gi < n; gi++) { var gx = x0 + gi * span; gp.push(gx, 0.03, -3.5, gx, 0.03, 3.5); }
    gp.push(x0 - span / 2, 0.03, 0, x0 + (n - 1) * span + span / 2, 0.03, 0);
    var gg = new THREE.BufferGeometry(); gg.setAttribute('position', new THREE.Float32BufferAttribute(gp, 3));
    grp.add(new THREE.LineSegments(gg, new THREE.LineBasicMaterial({color: 0x64748b, transparent: true, opacity: soft ? 0.3 : 0.45})));
    // Support (hara) / Resistance (laal) ki chamakti patti: neeche pad + upar tak halka kaanch
    [[data.sup, 0x22c55e], [data.res, 0xef4444]].forEach(function(m){
      if (m[0] == null) return;
      var zj = -1; S.forEach(function(k, q){ if (Math.abs(k - m[0]) < 1e-6) zj = q; });
      if (zj < 0) return;
      var zx = x0 + zj * span;
      var zb = new THREE.Mesh(new THREE.BoxGeometry(span * 0.96, 24, 7), new THREE.MeshBasicMaterial({color: K(m[1]), transparent: true, opacity: 0.1, depthWrite: false}));
      zb.position.set(zx, 12, 0); zb.renderOrder = 1; zb.userData.b = 0.1; grp.add(zb); pulse.push(zb);
      var zp = new THREE.Mesh(new THREE.PlaneGeometry(span * 0.96, 7), new THREE.MeshBasicMaterial({color: K(m[1]), transparent: true, opacity: 0.5, depthWrite: false, side: THREE.DoubleSide}));
      zp.rotation.x = -Math.PI / 2; zp.position.set(zx, 0.05, 0); zp.userData.b = 0.5; grp.add(zp); pulse.push(zp);
    });
    // 📈 Price / 🎲 PROB button: unke zone 3D mein patti ki tarah (laal = Resistance, hara = Support, neela = 68% dayra, narangi = PEAK)
    var zl = [];
    function zoneSet(list, kind){
      var seen = {}, tg = kind === 'px' ? 'P' : 'B', cnt = 0;
      (list || []).slice().sort(function(a, b){ return a.lo - b.lo; }).forEach(function(z){
        if (z.hi < S[0] || z.lo > S[n - 1]) return;
        var dk = Math.round(z.lo) + '_' + Math.round(z.hi); if (seen[dk]) return; seen[dk] = 1;
        var xa = xAt(S, x0, span, Math.max(z.lo, S[0])), xb = xAt(S, x0, span, Math.min(z.hi, S[n - 1])), w = Math.max(xb - xa, 0.8), cx = (xa + xb) / 2;
        var nm = z.name || '', col = nm ? (nm === 'PEAK' ? 0xf59e0b : 0x60a5fa) : z.res ? 0xef4444 : 0x22c55e;
        var tc = nm ? (nm === 'PEAK' ? '#fdba74' : '#93c5fd') : z.res ? '#fca5a5' : '#86efac';
        var hg = kind === 'px' ? 22 : 26, dp = kind === 'px' ? 7.4 : 8.8;
        var sl = new THREE.Mesh(new THREE.BoxGeometry(w, hg, dp), new THREE.MeshBasicMaterial({color: K(col), transparent: true, opacity: nm ? 0.07 : 0.16, depthWrite: false}));
        sl.position.set(cx, hg / 2, 0); sl.renderOrder = 1; grp.add(sl);
        var ed = new THREE.LineSegments(new THREE.EdgesGeometry(sl.geometry), new THREE.LineBasicMaterial({color: K(col), transparent: true, opacity: 0.8}));
        ed.position.copy(sl.position); grp.add(ed);
        var rng = Math.round(z.lo) + '–' + Math.round(z.hi), tx;
        if (nm) tx = (nm === 'PEAK' ? 'PEAK ' : '68% band ') + rng;
        else tx = (z.res ? 'R ' : 'S ') + rng + (kind === 'pb' ? (z.prob != null ? ' · ' + Math.round(z.prob) + '%' : '') : ' · ' + Math.round(z.pct || 0) + '%');
        cnt++; var id = tg + cnt;
        if (zl.length < 10) zl.push('<span style="color:' + tc + '"><b>' + id + '</b> ' + tx + '</span>');
        var tag = label(id, tc); tag.scale.set(2.6, 1, 1); tag.position.set(cx, hg + 0.9 + (cnt % 2) * 0.9, 0); tag.renderOrder = 7; grp.add(tag);
      });
    }
    if (showPx) zoneSet(data.zp, 'px');
    if (showPb) zoneSet(data.zb, 'pb');
    var zlEl = document.getElementById('o3zl'); zlEl.innerHTML = zl.join('<br>'); zlEl.style.display = zl.length ? 'block' : 'none';
    // yodha kahan khade hon: S / R ke khambe par, aur doosra khamba bada (75%+) ho to wahan bhi ek
    var post = {}, step = 1e9;
    for (var q = 1; q < full.length; q++) step = Math.min(step, Math.abs(full[q] - full[q-1]));
    if (step >= 1e9) step = 50;
    function stand(key, lvl, H_, z){ if (lvl == null) return; S.forEach(function(k, q){ if (Math.abs(k - lvl) < 1e-6) post[key] = {x: x0 + q * span, y: H_[q], z: z, lvl: lvl}; }); }
    stand('sup', data.sup, hp, 1.4); stand('res', data.res, hc, -1.4);
    (data.wt || []).forEach(function(w){ if (w.side === 'res') stand('res2', w.y, hc, -1.4); else stand('sup2', w.y, hp, 1.4); });
    armyUpdate(post, sx, step, data.spot);
    // floor par level lines
    var bahar = [], lane = 0;
    // S (Support, Put side) aur R (Resistance, Call side) ke naam wale gol badge
    [['S', data.sup, hp, 1.4, '#16a34a'], ['R', data.res, hc, -1.4, '#dc2626']].forEach(function(m){
      if (m[1] == null) return;
      var j = -1; S.forEach(function(k, q){ if (Math.abs(k - m[1]) < 1e-6) j = q; });
      if (j < 0) { bahar.push(m[0] + ' ' + Math.round(m[1])); return; }
      var cn = document.createElement('canvas'); cn.width = 96; cn.height = 96; var g = cn.getContext('2d');
      g.beginPath(); g.arc(48, 48, 42, 0, 2 * Math.PI); g.fillStyle = m[4]; g.fill(); g.lineWidth = 6; g.strokeStyle = '#fff'; g.stroke();
      g.fillStyle = '#fff'; g.font = 'bold 56px Arial'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(m[0], 48, 52);
      var sp = new THREE.Sprite(new THREE.SpriteMaterial({map: new THREE.CanvasTexture(cn), transparent: true, depthTest: false}));
      sp.scale.set(3.2, 3.2, 1); sp.position.set(x0 + j * span, m[2][j] + 7.2, m[3]); sp.renderOrder = 5; grp.add(sp);
    });
    // WTT / WTB teer: peele khambe se doosre 75%+ wale khambe tak
    (data.wt || []).forEach(function(w){
      var z = w.side === 'res' ? -1.4 : 1.4, H_ = w.side === 'res' ? hc : hp;
      var i1 = S.indexOf(w.k), i2 = S.indexOf(w.y);
      var x1 = xAt(S, x0, span, w.k), x2 = xAt(S, x0, span, w.y);
      if (Math.abs(x2 - x1) < 0.1) return;
      var y1 = (i1 >= 0 ? H_[i1] : 10) + 1, y2 = (i2 >= 0 ? H_[i2] : 10) + 1, peak = Math.min(Math.max(y1, y2) + 6, 27);
      var cur = new THREE.QuadraticBezierCurve3(new THREE.Vector3(x1, y1, z), new THREE.Vector3((x1 + x2) / 2, peak, z), new THREE.Vector3(x2, y2, z));
      var col = w.dir === 'WTT' ? 0x38bdf8 : 0xe879f9, mt = new THREE.MeshBasicMaterial({color: col});
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(cur, 30, 0.18, 6, false), mt));
      var cone = new THREE.Mesh(new THREE.ConeGeometry(0.7, 1.6, 12), mt); cone.position.copy(cur.getPoint(0.97));
      cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), cur.getTangent(0.99).normalize()); grp.add(cone);
      var t = wide(w.dir + ' ' + Math.round(w.pct) + '% → ' + Math.round(w.y), w.dir === 'WTT' ? '#7dd3fc' : '#f0abfc');
      var mid = cur.getPoint(0.5), dirx = x2 > x1 ? 1 : -1;   // label teer ke doosre sire ki taraf khisakta hai, yodha ke board se door
      t.position.set(x1 + dirx * Math.max(Math.abs(x2 - x1) / 2, 10.2), mid.y + 1.4, z); grp.add(t);
    });
    ext = {x: (n - 1) * span / 2 + 3, y: 31, z0: -4, z1: lane > 1 ? 11 : lane ? 9 : 7};
    document.getElementById('o3info').textContent = (mode === 'gex' ? 'GEX (Gamma × OI) · ooncha = bhaav rukne ka zor' : mode === 'oi' ? 'OI · chamakta = aaj juda, khali frame = ghata' : mode === 'chg' ? 'OI badlav (gehra = OI ghata)' : 'Volume') + ' · laal = Call · hara = Put · S = Support · R = Resistance · khamba dabayein' + (bahar.length ? ' · range se bahar: ' + bahar.join(', ') : '');
    document.getElementById('o3atm').textContent = near ? 'Sab strike' : 'ATM ±5';
    tip();
  }
  function num(v){ var a = Math.abs(v); return a >= 1e7 ? (v / 1e7).toFixed(2) + 'Cr' : a >= 1e5 ? (v / 1e5).toFixed(2) + 'L' : String(Math.round(v)); }
  function tip(){
    var el = document.getElementById('o3tip');
    if (!sel || !data) { el.style.display = 'none'; return; }
    var i = data.strikes.indexOf(sel.k); if (i < 0) { el.style.display = 'none'; return; }
    var C = sel.side === 'C', v = function(a, b){ return ((C ? data[a] : data[b]) || [])[i] || 0; };
    var chg = v('cchg', 'pchg'), iv = v('civ', 'piv');
    el.innerHTML = '<b style="color:' + (C ? '#fca5a5' : '#86efac') + '">' + Math.round(sel.k) + ' ' + (C ? 'CALL' : 'PUT') + '</b><br>LTP <b>' + v('cltp', 'pltp').toFixed(2) + '</b><br>OI <b>' + num(v('coi', 'poi')) +
      '</b><br>OI Chg <b>' + (chg > 0 ? '+' : '') + num(chg) + '</b><br>Volume <b>' + num(v('cvol', 'pvol')) + '</b><br>IV <b>' + (iv ? iv.toFixed(1) + '%' : '-') +
      (data.cgex ? '</b><br>GEX <b>' + num(v('cgex', 'pgex')) : '') + '</b><br>PCR <b>' + (data.coi[i] > 0 ? (data.poi[i] / data.coi[i]).toFixed(2) : '-') + '</b>';
    el.style.display = 'block';
  }
  var ray = new THREE.Raycaster(), down = null;
  function tap(e){
    var r = cv.getBoundingClientRect();
    ray.setFromCamera({x: (e.clientX - r.left) / r.width * 2 - 1, y: -(e.clientY - r.top) / r.height * 2 + 1}, cam);
    var hit = ray.intersectObjects(picks)[0];
    sel = hit ? {k: data.strikes[hit.object.userData.i], side: hit.object.userData.side} : null; tip();
  }
  var demoN = 0;
  document.getElementById('o3war').onclick = function(){
    if (fight) return;
    var plan = [['res', 'kill'], ['sup', 'kill'], ['res', 'break'], ['sup', 'break']];
    for (var i = 0; i < plan.length; i++) { var d = plan[demoN++ % plan.length]; if (post[d[0]]) { strike(d[0], d[1]); return; } }
  };
  document.getElementById('o3atm').onclick = function(){ near = !near; tgt.zoom = 1; build(); };
  var drag = null, pin = null;
  cv.addEventListener('pointerdown', function(e){ cv.setPointerCapture(e.pointerId); drag = {x: e.clientX, y: e.clientY}; down = e.isPrimary ? {x: e.clientX, y: e.clientY} : null; });
  cv.addEventListener('pointermove', function(e){ if (!drag) return; tgt.th = Math.min(1, Math.max(-1, tgt.th - (e.clientX - drag.x) * 0.006)); tgt.ph = Math.min(1.45, Math.max(0.25, tgt.ph - (e.clientY - drag.y) * 0.006)); drag = {x: e.clientX, y: e.clientY}; });
  cv.addEventListener('pointerup', function(e){ drag = null; if (down && data && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 8) tap(e); down = null; }); cv.addEventListener('pointercancel', function(){ drag = null; });
  cv.addEventListener('wheel', function(e){ e.preventDefault(); tgt.zoom = Math.min(1.8, Math.max(0.4, tgt.zoom + e.deltaY * 0.001)); }, {passive: false});
  cv.addEventListener('touchmove', function(e){ if (e.touches.length === 2){ var d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
    if (pin) tgt.zoom = Math.min(1.8, Math.max(0.4, tgt.zoom - (d - pin) * 0.003)); pin = d; drag = null; down = null; } }, {passive: true});
  cv.addEventListener('touchend', function(){ pin = null; });
  var MB = {o3oi: 'oi', o3vol: 'vol', o3chg: 'chg'}, prevMode = 'oi';
  function gUi(){ var e = document.getElementById('o3gex'), on = mode === 'gex'; e.textContent = 'GEX' + (on ? ' ✓' : '');
    e.style.background = on ? '#7c3aed' : '#1f2937'; e.style.color = on ? '#fff' : '#e5e7eb'; e.style.borderColor = on ? '#fff' : '#475569'; }
  function modeUi(){ Object.keys(MB).forEach(function(k){ document.getElementById(k).style.cssText += MB[k] === mode ? ';background:#fde047;color:#111827' : ';background:#1f2937;color:#fde047'; }); gUi(); }
  function mb(id, m){ document.getElementById(id).onclick = function(){ mode = m; prevMode = m; modeUi(); build(); }; }
  mb('o3oi', 'oi'); mb('o3vol', 'vol'); mb('o3chg', 'chg');
  document.getElementById('o3gex').onclick = function(){ mode = mode === 'gex' ? prevMode : 'gex'; modeUi(); build(); };   // dobara dabane par band
  modeUi();
  function zUi(){
    [['o3px', showPx, '📈 Price'], ['o3pb', showPb, '🎲 PROB']].forEach(function(b){
      var e = document.getElementById(b[0]); e.textContent = b[2] + (b[1] ? ' ✓' : '');
      e.style.background = b[1] ? '#7c3aed' : '#1f2937'; e.style.color = b[1] ? '#fff' : '#e5e7eb'; e.style.borderColor = b[1] ? '#fff' : '#475569'; });
  }
  zUi();
  document.getElementById('o3px').onclick = function(){ showPx = !showPx; try { localStorage.setItem('o3px', showPx ? '1' : '0'); } catch(e) {} zUi(); build(); };
  document.getElementById('o3pb').onclick = function(){ showPb = !showPb; try { localStorage.setItem('o3pb', showPb ? '1' : '0'); } catch(e) {} zUi(); build(); };
  document.getElementById('o3rst').onclick = function(){ tgt = {th: 0.45, ph: 1.08, zoom: 1}; sel = null; tip(); };
  var fsb = document.getElementById('o3fs');
  function isFS(){ return document.fullscreenElement || document.webkitFullscreenElement; }
  function noFS(){ document.getElementById('o3info').textContent = 'Is browser mein Full Screen support nahi. Sidebar ka Focus mode use karein.'; }
  fsb.onclick = function(){
    try {
      if (isFS()) { (document.exitFullscreen || document.webkitExitFullscreen).call(document); return; }
      var pr = (host.requestFullscreen || host.webkitRequestFullscreen).call(host);
      if (pr && pr.catch) pr.catch(noFS);
    } catch(e) { noFS(); }
  };
  function fsUpd(){ fsb.textContent = isFS() ? '✖ Exit' : '⛶ Full'; tgt.zoom = 1; }
  document.addEventListener('fullscreenchange', fsUpd);
  document.addEventListener('webkitfullscreenchange', fsUpd);
  // time-lapse: har minute ka snapshot (is phone / browser mein), aur Support / Resistance badalne par alert
  var live = null, hkey = null, follow = true, timer = null, alertT = null;
  function el(id){ return document.getElementById(id); }
  function save(){ try { localStorage.setItem(hkey, JSON.stringify(hist)); } catch(e) {} }
  function load(key){
    var h = [];
    try {
      for (var i = localStorage.length - 1; i >= 0; i--) { var k = localStorage.key(i); if (k && k.indexOf('o3h:') === 0 && k.slice(-10) !== key.slice(-10)) localStorage.removeItem(k); }
      h = JSON.parse(localStorage.getItem(key)) || [];
    } catch(e) {}
    return h;
  }
  function slider(){
    var n = hist.length;
    el('o3time').style.display = n > 1 ? 'flex' : 'none';
    el('o3sl').max = Math.max(n - 1, 0);
    if (follow) el('o3sl').value = Math.max(n - 1, 0);
    el('o3tm').textContent = follow ? (live && live.t || '') : (hist[+el('o3sl').value] || {}).t || '';
  }
  function show(i){ follow = false; el('o3sl').value = i; data = hist[i]; build(); slider(); }
  function stop(){ if (timer) clearInterval(timer); timer = null; el('o3play').textContent = '▶'; }
  function goLive(){ stop(); follow = true; data = live; build(); slider(); }
  el('o3sl').oninput = function(){ stop(); show(+this.value); };
  el('o3live').onclick = goLive;
  el('o3play').onclick = function(){
    if (timer) { stop(); return; }
    var i = follow || +el('o3sl').value >= hist.length - 1 ? 0 : +el('o3sl').value;
    show(i); el('o3play').textContent = '⏸';
    timer = setInterval(function(){ if (i >= hist.length - 1) { stop(); return; } show(++i); }, 450);
  };
  function warn(old, p){
    var msg = [];
    [['Support', 'sup'], ['Resistance', 'res']].forEach(function(m){
      if (old[m[1]] != null && p[m[1]] != null && old[m[1]] !== p[m[1]]) msg.push(m[0] + ' ' + Math.round(old[m[1]]) + ' → ' + Math.round(p[m[1]]));
    });
    if (!msg.length) return;
    var a = el('o3alert'); a.textContent = '⚠ ' + (p.t ? p.t + ' · ' : '') + msg.join(' · '); a.style.display = 'block';
    var on = false, t0 = Date.now(); if (alertT) clearInterval(alertT);
    alertT = setInterval(function(){ on = !on; a.style.background = on ? '#dc2626' : '#b45309'; if (Date.now() - t0 > 20000) { clearInterval(alertT); a.style.display = 'none'; } }, 500);
    a.onclick = function(){ clearInterval(alertT); a.style.display = 'none'; };
  }
  window.__update = function(p){
    if (!p || p.v === lastV) return; lastV = p.v;
    var key = 'o3h:' + p.hk;
    if (key !== hkey) { stop(); hkey = key; hist = load(key); armyReset(); live = null; follow = true; sel = null; el('o3alert').style.display = 'none'; }
    if (live) warn(live, p);
    live = p;
    if (!p.past && p.t) {
      var last = hist[hist.length - 1];
      if (!last || last.t < p.t) { hist.push(p); if (hist.length > 400) hist.shift(); save(); }
      else if (last.t === p.t) hist[hist.length - 1] = p;
    }
    if (follow) { data = p; build(); }
    slider();
  };
  function loop(){ var nw = host.clientWidth, nh = host.clientHeight; if (nw && nh && (nw !== W || nh !== H)) { W = nw; H = nh; renderer.setSize(W, H, false); cam.aspect = probe.aspect = W / H; cam.updateProjectionMatrix(); probe.updateProjectionMatrix(); } th += (tgt.th - th) * 0.15; ph += (tgt.ph - ph) * 0.15; zoom += (tgt.zoom - zoom) * 0.15; rad += (fitRad() * zoom - rad) * 0.15; fresh.forEach(function(m){ m.material.emissiveIntensity = soft ? 0.2 : 0.35 + 0.3 * Math.sin(performance.now() / 260); }); var pn = performance.now(); pulse.forEach(function(m, q){ m.material.opacity = m.userData.b * (0.72 + 0.28 * Math.sin(pn / 520 + q)); }); stepArmy(pn / 1000); place(); renderer.render(scene, cam); requestAnimationFrame(loop); }
  place(); loop();
})();
</script>"""


def oi3d_levels(df, spot, expiry):
    """3D floor ki level lines: [naam, strike, rang]. Max Pain poori chain se, Wall / Flip wahi jo GEX view mein hain."""
    out = []
    try:
        k = df["Strike"].astype(float).values
        c_oi, p_oi = df["Call OI"].astype(float).values, df["Put OI"].astype(float).values
        pain = [(np.maximum(s - k, 0) * c_oi).sum() + (np.maximum(k - s, 0) * p_oi).sum() for s in k]
        out.append(["Max Pain", float(k[int(np.argmin(pain))]), "#38bdf8"])
    except Exception:
        pass
    try:
        info = gex_map(df, spot, expiry)[2] if expiry else {}
        for name, key, col in (("Call Wall", "cw", "#f87171"), ("Put Wall", "pw", "#4ade80")):
            if info.get(key):
                out.append([name, float(info[key][0]), col])
        if info.get("flip") is not None:
            out.append(["G-Flip", float(info["flip"]), "#c084fc"])
    except Exception:
        pass
    return out


def oi3d_arrows():
    """WTT / WTB teer: LTP Calculator tareeka wale level (k) se doosre 75%+ strike (y) tak."""
    p = st.session_state.get("pdf_sr") or {}
    out = []
    for key, side in (("supply", "res"), ("demand", "sup")):
        r = p.get(key)
        if r and r.get("status") in ("T", "B") and r.get("y") is not None:
            out.append({"side": side, "k": float(r["k"]), "y": float(r["y"]), "pct": float(r["ypct"]),
                        "dir": "WTT" if r["status"] == "T" else "WTB"})
    return out


def render_oi3d(df, spot, expiry=None):
    """Live 3D khambe: har strike par Call (laal) aur Put (hara) ka OI / Volume. Shell ek hi baar banta hai, data JS se push hota hai (camera nahi hilta)."""
    try:
        d = table_view(df, spot)
        lv = st.session_state.get("oc_levels") or {}
        pay = {"strikes": [float(x) for x in d["Strike"]],
               "coi": [float(x) for x in d["Call OI"]], "poi": [float(x) for x in d["Put OI"]],
               "cvol": [float(x) for x in d["Call Vol"]], "pvol": [float(x) for x in d["Put Vol"]],
               "cchg": [float(x) for x in (d["Call OI Chg"] if "Call OI Chg" in d.columns else [0] * len(d))],
               "pchg": [float(x) for x in (d["Put OI Chg"] if "Put OI Chg" in d.columns else [0] * len(d))],
               "spot": float(spot), "sup": lv.get("sup"), "res": lv.get("res")}
        for key, col in (("cltp", "Call LTP"), ("pltp", "Put LTP"), ("civ", "Call IV"), ("piv", "Put IV")):
            vals = d[col] if col in d.columns else [0] * len(d)
            pay[key] = [iv_pct(v) if "IV" in col else float(v or 0) for v in vals]
        for key, gc, oc in (("cgex", "Call Gamma", "Call OI"), ("pgex", "Put Gamma", "Put OI")):
            gam = pd.to_numeric(d[gc], errors="coerce").fillna(0.0) if gc in d.columns else [0.0] * len(d)
            pay[key] = [float(g) * float(o) * float(spot) ** 2 * 0.01 for g, o in zip(gam, d[oc])]
        past = bool(st.session_state.get("_is_past"))
        now = cur_past_t() if past else pd.Timestamp.now(tz="Asia/Kolkata")
        live_hours = now.weekday() < 5 and dt_time(9, 15) <= now.time() <= dt_time(15, 30)
        pay["hk"] = f"{inst_name}|{expiry}|{chart_day}"
        pay["t"] = f"{now:%H:%M}" if (past or live_hours) else ""     # market band ho to snapshot nahi
        pay["past"] = past or chart_day != today_ist()
        pay["lv"], pay["wt"] = oi3d_levels(df, spot, expiry), oi3d_arrows()
        pay["zp"], pay["zb"] = st.session_state.get("_o3_price") or [], st.session_state.get("_o3_prob") or []   # Price / PROB zone (pichhle refresh ke)
        components.html(OI3D_SHELL.replace("__H__", "440"), height=450)
        components.html(push_html("oi3d", pay), height=0)
    except Exception as _e:
        st.caption(f"3D khambe nahi bane: {_e}")







TABLE_3D_CSS = """<style>
  #oc table{border-collapse:separate !important;border-spacing:0 4px !important;}
  #oc td{border-bottom:none !important;
         box-shadow:inset 0 2px 0 rgba(255,255,255,.75),inset 0 -3px 0 rgba(0,0,0,.16),0 3px 3px rgba(0,0,0,.14);}
  #oc td:first-child{border-radius:12px 0 0 12px;}
  #oc td:last-child{border-radius:0 12px 12px 0;}
  #oc td .v{text-shadow:0 1px 0 rgba(255,255,255,.55);}
  #oc th{box-shadow:inset 0 2px 0 rgba(255,255,255,.8),inset 0 -3px 0 rgba(0,0,0,.14),0 3px 4px rgba(0,0,0,.15);}
  #oc tr.spotrow td{border-radius:12px;box-shadow:inset 0 3px 0 rgba(255,255,255,.45),inset 0 -4px 0 rgba(0,0,0,.28),0 6px 10px rgba(0,0,0,.35);}
  #oc .pb{box-shadow:inset 0 1px 0 rgba(255,255,255,.9),0 2px 0 rgba(0,0,0,.22);}
  #oc .pb.q100{background:linear-gradient(180deg,#4b5563,#111827 55%,#000) !important;
               box-shadow:inset 0 2px 0 rgba(255,255,255,.3),0 3px 0 #a16207,0 5px 6px rgba(0,0,0,.4) !important;}
  #oc .pb.q75{background:linear-gradient(180deg,#a78bfa,#7c3aed 55%,#5b21b6) !important;
              box-shadow:inset 0 2px 0 rgba(255,255,255,.4),0 3px 0 #4c1d95,0 5px 6px rgba(0,0,0,.4) !important;}
  #oc .chip,#oc .cz,#oc .bt,#oc .sp{box-shadow:inset 0 1px 0 rgba(255,255,255,.5),0 2px 0 rgba(0,0,0,.28);}
  #oc .zb,#oc #fsbtn{background-image:linear-gradient(180deg,rgba(255,255,255,.38),rgba(0,0,0,.18));border-radius:999px;margin-bottom:6px;
        text-shadow:0 1px 0 rgba(0,0,0,.4);box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 4px 0 rgba(0,0,0,.38),0 8px 9px rgba(0,0,0,.28);}
  #oc .zb:active,#oc #fsbtn:active{transform:translateY(3px);box-shadow:inset 0 2px 0 rgba(255,255,255,.4),0 1px 0 rgba(0,0,0,.38);}
  #oc #shtime{box-shadow:inset 0 3px 4px rgba(0,0,0,.22),0 2px 0 rgba(255,255,255,.9);margin-bottom:6px;}
  #oc #wallbar>*{border-radius:10px;box-shadow:inset 0 2px 0 rgba(255,255,255,.35),0 4px 0 rgba(0,0,0,.38),0 8px 9px rgba(0,0,0,.28);margin-bottom:6px;}
  #oc #wallbar>span{display:inline-block;}
</style>"""


def table_shell_html():
    """Ye hissa kabhi badalta nahi, isliye refresh par iframe reload nahi hota (Full Screen bana rehta hai)."""
    return (
        DARK_CSS + TABLE_CSS + (TABLE_3D_CSS if chain_3d_on else "")
        + '<div id="oc" class="' + _wc() + '"><div class="bar"><div id="wallbar" title="सबसे बड़ी OI वॉल"></div><input type="time" id="shtime" value="09:16" step="60"><button class="zb sb" id="shgo">🔀 Shifting</button><button class="zb sx" id="shclr" title="Shifting hatao">✖</button><button class="zb" id="tzo">－</button><button class="zb" id="tzi">＋</button><button class="zb" id="tfit">⤢ Fit</button><button id="fsbtn" onclick="toggleFS()">⛶ Full Screen</button></div>'
        + '<div class="wrap" id="wrap"><div style="padding:14px;color:#6b7280;font-size:13px;font-family:Arial">Option chain load ho raha hai…</div></div></div>'
        + FS_JS + SCROLL_JS + TABLE_UPDATE_JS + SHIFT_BRIDGE_JS + BLEED_JS
    )




SHIFT_BRIDGE_JS = r"""
<script>
(function(){
  function bridge(val){
    try {
      var P = window.parent, d = P.document;
      var inp = d.querySelector('input[aria-label="shift_bridge"]');
      if (!inp) { alert('Shifting abhi shuru nahi ho paayi. Page ek baar refresh karke dobara try karein.'); return; }
      var setter = Object.getOwnPropertyDescriptor(P.HTMLInputElement.prototype, 'value').set;
      inp.focus();
      setter.call(inp, val);
      inp.dispatchEvent(new Event('input', {bubbles: true}));
      inp.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
      inp.dispatchEvent(new KeyboardEvent('keypress', {key: 'Enter', code: 'Enter', keyCode: 13, charCode: 13, which: 13, bubbles: true}));
      inp.blur();
    } catch(e) { alert('Shifting abhi shuru nahi ho paayi. Page ek baar refresh karke dobara try karein.'); }
  }
  var go = document.getElementById('shgo'), clr = document.getElementById('shclr'), tm = document.getElementById('shtime');
  if (go) go.onclick = function(){ bridge('go|' + (tm && tm.value ? tm.value : '09:16') + '|' + Date.now()); };
  if (clr) clr.onclick = function(){ bridge('clear|' + Date.now()); };
})();
</script>"""


PUSH_TEMPLATE = """
<script>
(function(){
  var CID = "__CID__", PAYLOAD = __PAYLOAD__;
  function findShell(){
    try {
      var fr = window.parent.document.querySelectorAll('iframe');
      for (var i = 0; i < fr.length; i++) {
        try { var w = fr[i].contentWindow; if (w && w.__cid === CID && w.__update) return w; } catch(e) {}
      }
    } catch(e) {}
    return null;
  }
  function tick(){ var w = findShell(); if (w) { try { w.__update(PAYLOAD); } catch(e) {} } }
  tick(); setInterval(tick, 600);
})();
</script>"""


def push_html(cid, payload):
    """Naya data chhupe hue (height=0) iframe se dikhne wale chart/table mein JS se daal diya jata hai."""
    payload = dict(payload)
    raw = json.dumps(payload, sort_keys=True, default=float)
    payload["v"] = hashlib.md5(raw.encode()).hexdigest()
    body = json.dumps(payload, default=float).replace("</", "<\\/")
    return PUSH_TEMPLATE.replace("__CID__", cid).replace("__PAYLOAD__", body)



def _strength_txt(score):
    return "Strong" if score >= 70 else "Medium" if score >= 45 else "Weak"


def _pfmt(v):
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"


def zone_groups(ana, show_vol=True, show_oi=True):
    """Volume zone aur OI zone agar ek hi jagah (overlap) hon to ek group mein (⭐ dono mile)."""
    groups = []
    for z in (ana or {}).get("zones", []):
        if (z["basis"] == "vol" and not show_vol) or (z["basis"] == "oi" and not show_oi):
            continue
        for g in groups:
            if g["side"] == z["side"] and abs(g["level"] - float(z["strike"])) < z["width"]:
                g["members"].append(z)
                break
        else:
            groups.append({"side": z["side"], "level": float(z["strike"]), "low": z["low"], "high": z["high"],
                           "width": z["width"], "members": [z]})
    return groups


def zone_name(g, tag=True):
    """Chart label: SUPPLY 1 / SUPPLY 2 / DEMAND 1 / DEMAND 2, aur (tag=True ho to) basis (Vol / OI)."""
    side = "SUPPLY" if g["side"] == "supply" else "DEMAND"
    num = str(min(m["rank"] for m in g["members"]))
    if not tag:
        return f"{side} {num}"
    bases = {m["basis"] for m in g["members"]}
    tg = " (Vol+OI)" if len(bases) > 1 else (" (Vol)" if "vol" in bases else " (OI)")
    return f"{side} {num}{tg}"


def group_tag(g):
    parts = [("V" if m["basis"] == "vol" else "O") + str(m["rank"])
             for m in sorted(g["members"], key=lambda m: (m["basis"] != "vol", m["rank"]))]
    short = ("SUP " if g["side"] == "supply" else "DEM ") + "+".join(parts)
    both = len({m["basis"] for m in g["members"]}) > 1
    drop = any(m["rank"] == 2 for m in g["members"])
    return short, both, drop


BREACH_CANDLES = 2   # itni lagatar candles zone ke bahar band hon tabhi "toota"


def breach_check(c, ana, need=BREACH_CANDLES):
    """Har zone ke liye: kya spot zone ke bahar lagataar `need` candle close ho chuka hai?
    Supply tuta = close zone se UPAR. Demand tuta = close zone se NEECHE.
    Chart ke candles (time, close) pe chalta hai. Return: list of dicts (sirf toote zone)."""
    if c is None or len(c) < need or not ana:
        return []
    closes = [float(x) for x in c["close"].tolist()]
    last = closes[-need:]
    out = []
    for z in zone_groups(ana):
        lo, hi = float(z["low"]), float(z["high"])
        if z["side"] == "supply" and all(x > hi for x in last):
            out.append({"side": "supply", "low": lo, "high": hi, "close": last[-1], "n": need,
                        "short": group_tag(z)[0], "dir": "upar"})
        elif z["side"] == "demand" and all(x < lo for x in last):
            out.append({"side": "demand", "low": lo, "high": hi, "close": last[-1], "n": need,
                        "short": group_tag(z)[0], "dir": "neeche"})
    return out


def option_weak_hint(sh_or_none, side, zone_low, zone_high):
    """Ye sirf sanket hai: zone ki strike ka OI ghat raha ho (unwinding) to 'kamzor' hint."""
    return None


def zone_items(ana, show_vol=True, show_oi=True, breached=None, legacy=False):
    items = []
    for g in zone_groups(ana, show_vol, show_oi):
        short, both, drop = group_tag(g)
        has_oi = any(m["basis"] == "oi" for m in g["members"])
        sup = g["side"] == "supply"
        color = ("#ef4444" if has_oi else "#9f1239") if sup else ("#16a34a" if has_oi else "#4d7c0f")
        alpha = 0.26 if both else 0.18 if any(m["rank"] == 1 for m in g["members"]) else 0.10
        broke = bool(breached) and any(abs(float(b["low"]) - float(g["low"])) < 1e-6 and b["side"] == g["side"] for b in breached)
        pct_parts = []
        for m in sorted(g["members"], key=lambda m: (m["basis"] != "vol", m["rank"])):
            tg = "Vol" if m["basis"] == "vol" else "OI"
            pct_parts.append(f"{tg} {pct_s(m['pct'])}")
            sec = (ana or {}).get("second", {}).get((m["basis"], g["side"]))
            if sec and sec["strike"] != fs(float(m["strike"])):
                pct_parts.append(f"2nd {tg} {sec['strike']:g} {pct_s(sec['pct'])}")
        pct_txt = " · ".join(pct_parts)
        nm = zone_name(g, tag=False)
        prim = next((m for m in g["members"] if m["basis"] == "vol"), None) or min(g["members"], key=lambda m: m["rank"])
        sec = (ana or {}).get("second", {}).get((prim["basis"], g["side"]))
        prim_pct = f"{pct_s(prim['pct'])}"
        sec_part = ""
        if sec and sec["strike"] != fs(float(prim["strike"])):
            sec_part = f" · 2nd {sec['strike']:g} {pct_s(sec['pct'])}"
        pct_txt = prim_pct + sec_part
        flags = f"{'✖ ' if broke else ''}{'⭐ ' if both else ''}{'💧 ' if drop else ''}"
        label = flags + f"{nm} · {pct_txt}"
        main_label = flags + f"{nm} · {prim_pct}"
        sec_col = "#15803d" if g["side"] == "demand" else "#b91c1c"   # Support (demand) hara, Resistance (supply) laal
        if broke:
            color, alpha = "#6b7280", 0.06                       # toota zone: dhundhla slate rang
        sec_k = float(sec["strike"]) if sec_part else None
        sec_t = (f"2nd {sec['strike']:g} {pct_s(sec['pct'])}") if sec_part else ""
        items.append({"label": label, "main": main_label, "sec": "", "seccol": sec_col, "short": short,
                      "secK": sec_k, "secT": sec_t,
                      "shortp": f"{short} · {prim_pct}{sec_part}",
                      "lo": float(g["low"]), "hi": float(g["high"]), "color": color,
                      "alpha": alpha, "level": fs(g["level"]), "key": g["side"], "single": True, "broke": broke, "pct": float(prim["pct"]),
                      "volonly": all(m["basis"] == "vol" for m in g["members"])})
    return items


def merged_levels(df, spot):
    """Advanced hisaab ke sab tarike (OI+Volume, Premium, Gamma, Price action) milakar: har line ka EK naam.
    SUPPORT / RESISTANCE (sehmati) + BUY SL / SELL SL. Support = BUY entry, Resistance = BUY target (SELL ka ulta)."""
    d = df.sort_values("Strike").reset_index(drop=True)
    step = float(d["Strike"].astype(float).diff().dropna().min() or 50.0)
    spot = float(spot)
    today = today_ist()
    hist30 = fetch_hist_range(inst_key, "30minute", today - timedelta(days=12), today)
    meth = adv_methods(d, spot, step, hist30)
    sup, _ = adv_consensus(meth["sup"], spot, step)
    res, _ = adv_consensus(meth["res"], spot, step)
    if sup is None or res is None or res <= sup:
        return []
    atr = None
    try:
        c1, s1, _e = fetch_candles(inst_key)
        if s1 == "intraday":
            atr = adv_atr(c1)
    except Exception:
        pass
    buf = atr * 1.5 if atr else step * 0.4
    tch = {}
    try:
        daily = fetch_hist_range(inst_key, "day", today - timedelta(days=400), today)
        td, iv = trading_days_to(expiry_date), atm_iv(d, spot)
        for nm, lv in (("S", sup), ("R", res)):
            r_ = adv_probability(daily, spot, lv, iv, td)
            if r_:
                tch[nm] = r_[0][1]
    except Exception:
        pass
    tag = lambda k: f" · {tch[k]:.0f}%" if k in tch else ""
    return [(f"SUPPORT {sup:,.0f}{tag('S')}", float(sup), "#16a34a"), (f"RESISTANCE {res:,.0f}{tag('R')}", float(res), "#dc2626"),
            (f"BUY SL {sup - buf:,.0f}", float(sup - buf), "#b91c1c"), (f"SELL SL {res + buf:,.0f}", float(res + buf), "#b91c1c")]


def level_lines(ana, spot):
    out = [(f"SPOT {_pfmt(spot)}", float(spot), "#f97316")]
    if ana and not ana.get("hist"):
        try:                                   # SPOT ke saath Total PCR + trend teer
            _pr = pcr_trend_store().get((inst_name, str(expiry_date), str(today_ist()))) or []
            if _pr:
                _ar = "▲" if len(_pr) > 1 and _pr[-1][1] > _pr[0][1] + 0.02 else "▼" if len(_pr) > 1 and _pr[-1][1] < _pr[0][1] - 0.02 else "="
                out[0] = (f"SPOT {_pfmt(spot)} · PCR {_pr[-1][1]:.2f}{_ar}", float(spot), "#f97316")
        except Exception:
            pass
        out.append((f"MP {ana['max_pain']}", float(ana["max_pain"]), "#8b5cf6"))
        out += [x for x in (ana.get("merged") or []) if abs(x[1] - float(spot)) < float(spot) * 0.05]
        try:                                   # Max Gain (option buyers ka sabse zyada payout)
            _ctx = st.session_state.get("chain_ctx") or {}
            if _ctx.get("df") is not None:
                _mg = pain_curve(_ctx["df"], float(spot))[2]
                if round(_mg) != round(float(ana["max_pain"])):
                    out.append((f"MG {_pfmt(_mg)}", float(_mg), "#ca8a04"))
        except Exception:
            pass
        try:                                   # chalta hua trade: Entry / SL / Target / Trailing SL
            _tm = st.session_state.get("trade_mgr")
            if _tm and _tm.get("inst") == inst_name:
                _rs = st.session_state.get("trade_res") or {}
                if _rs.get("status", "OPEN") == "OPEN":
                    _sl = float(_rs.get("sl", _tm["sl"]))
                    out += [(f"ENTRY {_pfmt(_tm['entry'])}", float(_tm["entry"]), "#2563eb"),
                            (f"{'TRAIL SL' if _sl != _tm['sl'] else 'SL'} {_pfmt(_sl)}", _sl, "#dc2626"),
                            (f"TARGET {_pfmt(_tm['tg'])}", float(_tm["tg"]), "#16a34a")]
        except Exception:
            pass
        taken = {round(v) for _, v, _ in out}
        n_liq = 0
        for lq in ana.get("liq") or []:
            if lq["strike"] not in taken and n_liq < 2:
                out.append((f"LIQ {lq['strike']}", float(lq["strike"]), "#0891b2"))
                n_liq += 1
    return out


def _nice_step(rng, target=6):
    raw = max(rng, 1e-9) / target
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _spread(ys, gap=15):
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    res, prev = list(ys), -1e9
    for i in order:
        res[i] = max(res[i], prev + gap)
        prev = res[i]
    return res


def _legend():
    chips = (
        ("SUPPLY ZONE (Resistance)", "#ef4444"), ("DEMAND ZONE (Support)", "#16a34a"),
        ("SPOT", "#f97316"), ("MP = MAX PAIN", "#8b5cf6"), ("LIQ = LIQUIDITY", "#0891b2"),
    )
    return "".join(
        f'<span style="display:inline-block;margin:0 10px 4px 0;font-size:12px;font-weight:700;color:var(--fg,#111)">'
        f'<span style="display:inline-block;width:11px;height:11px;border-radius:3px;background:{c};margin-right:5px;vertical-align:-1px"></span>{t}</span>'
        for t, c in chips
    )


FS_JS = """
<script>
  var oc = document.getElementById('oc'), btn = document.getElementById('fsbtn');
  function isFS(){ return document.fullscreenElement || document.webkitFullscreenElement; }
  function toggleFS(){
    try {
      if (!isFS()) {
        var f = oc.requestFullscreen || oc.webkitRequestFullscreen;
        var p = f.call(oc);
        if (p && p.catch) p.catch(function(){ alert('Is browser mein Full Screen support nahi. Sidebar ka Focus mode use karein.'); });
      } else {
        (document.exitFullscreen || document.webkitExitFullscreen).call(document);
      }
    } catch(e) { alert('Is browser mein Full Screen support nahi. Sidebar ka Focus mode use karein.'); }
  }
  function upd(){ btn.textContent = isFS() ? '✖ Exit Full Screen' : '⛶ Full Screen'; }
  document.addEventListener('fullscreenchange', upd);
  document.addEventListener('webkitfullscreenchange', upd);
</script>"""


ZOOM_JS = r"""
<script>
(function(){
var CFG = __CFG__;
var svg = document.getElementById('svg'), stage = document.getElementById('stage'), info = document.getElementById('info');
var W = CFG.W, H = CFG.H, L = CFG.L, T = CFG.T, B = CFG.B, pw = CFG.pw, ph = CFG.ph;
var GRID = CFG.dark ? '#263241' : '#eef0f3', HALO = CFG.dark ? '#0e1117' : '#fff';
var D = null, n = 0, sel = -1, touched = false, lastV = null, HINT = info.textContent;
var DEF = {a: 0, b: 1, lo: 0, hi: 1}, view = {a: 0, b: 1, lo: 0, hi: 1};
function copyDef(){ return {a: DEF.a, b: DEF.b, lo: DEF.lo, hi: DEF.hi}; }
function chartKey(sg){ return String(sg).split('|').slice(0, 3).join('|'); }   // inst|tf|src — breach count / zone badlav se chart 'naya' na maana jaye
function setData(nd){
  var same = (D !== null) && chartKey(D.sig) === chartKey(nd.sig);
  var prev = {a: view.a, b: view.b, lo: view.lo, hi: view.hi}, oldN = n;
  D = nd; n = D.n;
  DEF = {a: D.defA, b: D.defB, lo: D.lo, hi: D.hi};
  if (same && prev.b - prev.a > 0.5 && prev.hi > prev.lo) {
    // same chart ka refresh: chart frame (X-window + Y-range) wahi rahe, sirf price (candles / lines) naye bhav par
    var sh = n - oldN;
    view.a = prev.a + sh; view.b = prev.b + sh; view.lo = prev.lo; view.hi = prev.hi;
    markModeBtns(); clampView(); saveView(); draw();
    return;
  }
  // naya chart (instrument / timeframe / pehli baar): fresh fit
  view = copyDef(); touched = false; sel = -1;
  try {
    var o0 = JSON.parse(window.name || '{}') || {}, z0 = o0.z;
    if (z0 && z0.sig === D.sig) { view.a = n - z0.ra; view.b = n - z0.rb; view.lo = z0.lo; view.hi = z0.hi; touched = true; }
  } catch(e) {}
  if (!(view.b - view.a > 0.5)) { view = copyDef(); touched = false; }
  markModeBtns();
  if (!touched) fitPoi();
  clampView(); saveView(); draw();
}

function saveView(){                          // har refresh par current frame save: nayi iframe bhi wahi frame uthaaye
  try {
    var o = {}; try { o = JSON.parse(window.name || '{}') || {}; } catch(e) { o = {}; }
    o.z = {sig: D.sig, ra: n - view.a, rb: n - view.b, lo: view.lo, hi: view.hi};
    window.name = JSON.stringify(o);
  } catch(e) {}
}
function persist(clear){
  touched = !clear;
  try {
    var o = {}; try { o = JSON.parse(window.name || '{}') || {}; } catch(e) { o = {}; }
    if (clear) { delete o.z; } else { o.z = {sig: D.sig, ra: n - view.a, rb: n - view.b, lo: view.lo, hi: view.hi}; }
    window.name = JSON.stringify(o);
  } catch(e) {}
}
function clampView(){
  var minSpan = Math.min(5, n), maxSpan = Math.max(n * 3, 10), span = view.b - view.a, c;
  if (span < minSpan) { c = (view.a + view.b) / 2; view.a = c - minSpan / 2; view.b = c + minSpan / 2; }
  if (span > maxSpan) { c = (view.a + view.b) / 2; view.a = c - maxSpan / 2; view.b = c + maxSpan / 2; }
  c = (view.a + view.b) / 2;
  if (c < 0) { view.a -= c; view.b -= c; } else if (c > n) { view.a -= c - n; view.b -= c - n; }
  var minY = (DEF.hi - DEF.lo) * 0.02;
  if (view.hi - view.lo < minY) { var m = (view.hi + view.lo) / 2; view.lo = m - minY / 2; view.hi = m + minY / 2; }
  if (CFG.anchorBottom) view.lo = 0;
}
function zoomX(f, cx){ view.a = cx - (cx - view.a) * f; view.b = cx + (view.b - cx) * f; }
function zoomY(f, cy){ if (CFG.anchorBottom) cy = 0; view.lo = cy - (cy - view.lo) * f; view.hi = cy + (view.hi - cy) * f; }
function rect(){ return stage.getBoundingClientRect(); }
function idxAt(vx){ return view.a + (vx - L) / pw * (view.b - view.a); }
function valAt(vy){ return view.hi - (vy - T) / ph * (view.hi - view.lo); }
function niceStep(rng, target){
  var raw = Math.max(rng, 1e-9) / target, mag = Math.pow(10, Math.floor(Math.log10(raw))), ms = [1, 2, 2.5, 5, 10];
  for (var i = 0; i < ms.length; i++) { if (raw <= ms[i] * mag) return ms[i] * mag; }
  return 10 * mag;
}
function pfmt(v){ return Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US') : v.toFixed(2); }
function spread(ys, gap){
  var idx = ys.map(function(_, i){ return i; }).sort(function(p, q){ return ys[p] - ys[q]; }), res = ys.slice(), prev = -1e9;
  idx.forEach(function(i){ res[i] = Math.max(res[i], prev + gap); prev = res[i]; });
  return res;
}
function f1(x){ return x.toFixed(1); }

var obOnly = false;
var MODE = 'price', TF = 5, DS = {price: {}, vol: {}, oi: null, liq: null, m1: null, m2: null, cz: null, gk: null, mg: null};
var XB = {liq: 'zliq', cz: 'zcz', mg: 'zmg', pb: 'zpb', gx: 'zgx', vr: 'zvr', pc: 'zpc', pg: 'zpg'};                 // alag view wale button
function isX(m){ return XB.hasOwnProperty(m); }
var wantX = null;
try { var o3 = JSON.parse(window.name || '{}') || {}; if (isX(o3.xv) && ['liq', 'm1', 'm2', 'cz', 'mg'].indexOf(o3.xv) < 0) wantX = o3.xv; } catch(e) {}
var smcOn = false;
var labOn = false;
var lvOn = false, LVRE = /^(SUPPORT|RESISTANCE|BUY SL|SELL SL|MG |ENTRY|TRAIL SL|SL |TARGET)/;   // 📐 LEVELS button
var poiOn = false, poiD = null, zonesOff = false, rngD = null, rngOn = true;
function rangeLines(){                                    // वीकली / 1 दिन lines chart par nahi dikhti (DEEP ke hisaab mein shamil)
  return [];
  if (!rngD || !rngOn) return [];
  var f = function(v){ return Math.round(v).toLocaleString('en-IN'); }, r = Math.round;
  var out = [{val: rngD.hi, lab: 'Weekly Resistance ' + f(rngD.hi), tag: 'वीक R ' + r(rngD.hi), color: '#c026d3', dash: '6 4', wk: 1},
             {val: rngD.lo, lab: 'Weekly Support ' + f(rngD.lo), tag: 'वीक S ' + r(rngD.lo), color: '#c026d3', dash: '6 4', wk: 1}];
  if (rngD.dhi && rngD.dlo) out.push(
             {val: rngD.dhi, lab: '1 दिन रेजिस्टेंस ' + f(rngD.dhi), tag: 'दिन R ' + r(rngD.dhi), color: '#64748b', dash: '2 4', wk: 1},
             {val: rngD.dlo, lab: '1 दिन सपोर्ट ' + f(rngD.dlo), tag: 'दिन S ' + r(rngD.dlo), color: '#64748b', dash: '2 4', wk: 1});
  return out;
}
function poiLine(){ return (poiOn && poiD) ? poiD.levels.map(function(l){ return {val: l.val, lab: l.lab.replace(/ \(.*\)/, '').replace('🎯 ', ''), color: l.color, dash: '8 3'}; }) : []; }
function fitPoi(){
  if (!poiOn || !poiD || !D || MODE === 'oi' || isX(MODE)) return;
  var vals = poiD.levels.map(function(l){ return l.val; });
  poiD.zones.forEach(function(z){ vals.push(z.lo, z.hi); });
  var lo = Math.min.apply(null, [view.lo].concat(vals)), hi = Math.max.apply(null, [view.hi].concat(vals)), r = hi - lo;
  view.lo = lo - r * 0.04; view.hi = hi + r * 0.14;
}
function getDS(m){ var k = modeKey(m); if (k === 'oi') return DS.oi; if (isX(k)) return DS[k]; var bucket = (k === 'vol') ? DS.vol : DS.price; return (bucket && bucket[TF]) || null; }
function tick(e, on){ if (e) e.textContent = e.textContent.replace(' ✓', '') + (on ? ' ✓' : ''); }
var lastMin = 5;                                          // 1m / 5m / 15m mein se sirf ek button dikhta hai; dabane par agla (1 → 5 → 15 → 1)
function markTFBtns(){
  if (TF === 1 || TF === 5 || TF === 15) lastMin = TF;
  [1,5,15,60,1440].forEach(function(t){ var e = document.getElementById('t' + t); if (e) {
    e.style.outline = (t === TF) ? '2px solid #facc15' : 'none'; tick(e, t === TF);
    if (t <= 15) e.style.display = (t === lastMin) ? '' : 'none';
  } });
}
function modeKey(m){ return (m === 'vol') ? 'vol' : (m === 'oi') ? 'oi' : isX(m) ? m : 'price'; }
function setOverlaysVisible(v){ ['zp','za','zt'].forEach(function(id){ var e = document.getElementById(id); if (e) e.style.display = v ? '' : 'none'; }); }
function markModeBtns(){
  var act = {price:'mP', oi:'mO', vol:'mV', ob:'mB'}[MODE];
  ['mP','mO','mV','mB'].forEach(function(id){ var e = document.getElementById(id), on = (id === act) && !(id === 'mP' && zonesOff); if (e) { e.style.outline = on ? '2px solid #facc15' : 'none'; tick(e, on); } });
  Object.keys(XB).forEach(function(k){ var x = document.getElementById(XB[k]); if (x) { var on2 = (MODE === k); x.style.outline = on2 ? '2px solid #facc15' : 'none'; x.style.background = on2 ? '#6d28d9' : '#1f2937'; tick(x, on2); } });
}
function saveLiq(){ wantX = isX(MODE) ? MODE : null; try { var o = JSON.parse(window.name || '{}') || {}; o.xv = wantX; window.name = JSON.stringify(o); } catch(e) {} }
function switchMode(m){
  var nd = getDS(m);
  if (!nd) return;
  MODE = m; obOnly = (m === 'ob');
  D = nd; n = D.n;
  DEF = {a: D.defA, b: D.defB, lo: D.lo, hi: D.hi};
  view = copyDef(); touched = false; sel = -1;
  setOverlaysVisible(m !== 'oi');
  saveLiq();
  markModeBtns();
  fitPoi();
  draw();
}
function switchTF(t){
  TF = t;
  if (isX(MODE)) { MODE = 'price'; saveLiq(); markModeBtns(); }
  var nd = getDS(MODE);
  if (!nd) return;
  D = nd; n = D.n;
  DEF = {a: D.defA, b: D.defB, lo: D.lo, hi: D.hi};
  view = copyDef(); touched = false; sel = -1;
  markTFBtns();
  fitPoi();
  draw();
}
function obFit(){
  var zz = obOnly ? D.zones.filter(function(z){ return z.short === 'OB'; }) : D.zones;
  var lo = Infinity, hi = -Infinity;
  D.c.forEach(function(c){ if (c[2] < lo) lo = c[2]; if (c[1] > hi) hi = c[1]; });
  zz.forEach(function(z){ if (z.lo < lo) lo = z.lo; if (z.hi > hi) hi = z.hi; });
  if (!isFinite(lo) || !isFinite(hi)) return null;
  var pad = (hi - lo) * 0.04 || 5;
  return [lo - pad, hi + pad];
}
var MCTX = document.createElement('canvas').getContext('2d');
function textW(s, size){ MCTX.font = '700 ' + size + 'px Arial'; return MCTX.measureText(s).width; }
function liqBands(cl, Y){
  D.lq.bands.forEach(function(z){
    var y1 = Y(z.hi), y2 = Y(z.lo);
    cl.push('<rect x="' + L + '" y="' + f1(y1) + '" width="' + pw + '" height="' + f1(Math.max(y2 - y1, 3)) + '" fill="' + z.fill + '" fill-opacity="0.28" stroke="' + z.color + '" stroke-width="1"/>');
  });
  D.lq.sweeps.forEach(function(w){
    var y = Y(w.val);
    cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(y) + '" y2="' + f1(y) + '" stroke="#6b7280" stroke-width="1.6" stroke-dasharray="7 4"/>');
  });
}
function liqLabels(cl, Y){
  function chip(x, y, s, col){
    var w = textW(s, 9.5) + 10;
    cl.push('<rect x="' + f1(x) + '" y="' + f1(y - 10) + '" width="' + f1(w) + '" height="14" fill="' + HALO + '" fill-opacity="0.93" stroke="' + col + '" stroke-width="0.8"/>' +
            '<text x="' + f1(x + 5) + '" y="' + f1(y) + '" font-size="9.5" font-weight="700" fill="' + col + '">' + s + '</text>');
  }
  function box(items, head, top){                        // view ke bahar wale level: upar / niche ki list
    if (!items.length) return 0;
    var rows = [[]], used = 0;
    items.forEach(function(it){
      var w = textW(it.lab, 10) + 16;
      if (used + w > pw - 12 && rows[rows.length - 1].length) { rows.push([]); used = 0; }
      rows[rows.length - 1].push({it: it, x: used}); used += w;
    });
    var h = 18 + rows.length * 14, y0 = top ? T : T + ph - h;
    cl.push('<rect x="' + L + '" y="' + f1(y0) + '" width="' + pw + '" height="' + h + '" fill="' + HALO + '" fill-opacity="0.95" stroke="#cbd5e1"/>' +
            '<text x="' + (L + 6) + '" y="' + f1(y0 + 13) + '" font-size="10" font-weight="700" fill="' + (CFG.dark ? '#e5e7eb' : '#111827') + '">' + head + '</text>');
    rows.forEach(function(r, k){ r.forEach(function(o){ cl.push('<text x="' + f1(L + 6 + o.x) + '" y="' + f1(y0 + 27 + k * 14) + '" font-size="10" font-weight="700" fill="' + o.it.color + '">' + o.it.lab + '</text>'); }); });
    return h;
  }
  var up = D.lq.levels.filter(function(z){ return z.lo > view.hi; });
  var dn = D.lq.levels.filter(function(z){ return z.hi < view.lo; });
  function ahead(x, yTip, dir, col){ cl.push('<path d="M' + f1(x) + ' ' + f1(yTip) + ' L' + f1(x - 5) + ' ' + f1(yTip - dir * 10) + ' L' + f1(x + 5) + ' ' + f1(yTip - dir * 10) + ' Z" fill="' + col + '"/>'); }
  function aconn(x, yA, yB, col){ cl.push('<line x1="' + f1(x) + '" x2="' + f1(x) + '" y1="' + f1(yA) + '" y2="' + f1(yB) + '" stroke="' + col + '" stroke-width="2.4"/>'); ahead(x, yB, yB > yA ? 1 : -1, col); }
  D.lq.levels.forEach(function(z){                        // zoom karke view mein aaye to line / patti
    if (z.lo > view.hi || z.hi < view.lo || !(z.always || z.lo > D.lq.dhi || z.hi < D.lq.dlo)) return;
    var y1 = Y(z.hi), y2 = Y(z.lo);
    if (z.arrow) {                                        // BUY ▲ / SELL ▼ : entry se target (hara) aur SL (laal) ki taraf teer
      var sx = L + pw - 22 - (z.slot || 0) * 48, up = z.arrow === 'up';
      if (z.to !== undefined) aconn(sx, y2, Y(z.to), '#15803d');
      if (z.sl !== undefined) aconn(sx - 15, y2, Y(z.sl), '#b91c1c');
      cl.push('<path d="M' + f1(sx) + ' ' + f1(y2 + (up ? -9 : 9)) + ' L' + f1(sx - 8) + ' ' + f1(y2 + (up ? 5 : -5)) + ' L' + f1(sx + 8) + ' ' + f1(y2 + (up ? 5 : -5)) + ' Z" fill="' + z.color + '" stroke="#fff" stroke-width="1"/>');
    }
    cl.push('<rect x="' + L + '" y="' + f1(y1) + '" width="' + pw + '" height="' + f1(Math.max(y2 - y1, 1.6)) + '" fill="' + z.color + '" fill-opacity="' + (z.alpha !== undefined ? z.alpha : (z.hi > z.lo ? 0.25 : 0.9)) + '"/>');
    chip(L + 6, y1 - 3, z.lab, z.color);
  });
  var hu = box(up, (MODE === 'liq' ? 'Chart ke upar (price yahan tak nahi pahucha):' : 'Chart ke upar:'), true);
  var hd = box(dn, (MODE === 'liq' ? 'Chart ke niche (price yahan tak nahi pahucha):' : 'Chart ke niche:'), false);
  var items = D.lq.bands.map(function(z){ return {y: z.above ? Y(z.hi) - 5 : Y(z.lo) + 13, s: z.lab, c: z.color}; })
    .concat(D.lq.sweeps.map(function(w){ return {y: Y(w.val) + 14, s: w.lab, c: CFG.dark ? '#cbd5e1' : '#374151'}; }))
    .filter(function(m){ return m.y > T - 4 && m.y < T + ph + 18; });
  var ys = spread(items.map(function(m){ return Math.max(m.y, T + hu + 12); }), 16);
  items.forEach(function(m, k){ chip(Math.max(L + 2, L + pw - textW(m.s, 9.5) - 14), Math.min(ys[k], T + ph - hd - 5), m.s, m.c); });
  if (D.lq.plans) {                                       // 🎯 ENTRY / EXIT (SL) / TARGET: line, position-box aur price tag
    if (!D.lq.plans.length) chip(L + 4, T + hu + 14, 'TRADE PLAN: abhi setup nahi · WAIT', '#64748b');
    var xs = L + pw * 0.58, xe = L + pw - 4, tags = [];
    function yc(v){ return Math.max(T + 8, Math.min(T + ph - 8, Y(v))); }
    function oor(v){ var y = Y(v); return y < T + 8 ? '▲ ' : (y > T + ph - 8 ? '▼ ' : ''); }
    D.lq.plans.forEach(function(P){
      var buy = P.side === 'BUY', yE = yc(P.ent), yS = yc(P.sl), yT = yc(P.tg), op = P.weak ? 0.55 : 1;
      cl.push('<rect x="' + f1(xs) + '" y="' + f1(Math.min(yE, yT)) + '" width="' + f1(xe - xs) + '" height="' + f1(Math.max(Math.abs(yT - yE), 1)) + '" fill="#16a34a" fill-opacity="' + (0.12 * op) + '"/>' +
              '<rect x="' + f1(xs) + '" y="' + f1(Math.min(yE, yS)) + '" width="' + f1(xe - xs) + '" height="' + f1(Math.max(Math.abs(yS - yE), 1)) + '" fill="#dc2626" fill-opacity="' + (0.12 * op) + '"/>');
      [[yE, '#2563eb', 1.8], [yS, '#dc2626', 1.4], [yT, '#16a34a', 1.4]].forEach(function(ln){
        cl.push('<line x1="' + f1(xs) + '" x2="' + f1(xe) + '" y1="' + f1(ln[0]) + '" y2="' + f1(ln[0]) + '" stroke="' + ln[1] + '" stroke-width="' + ln[2] + '" stroke-dasharray="6 4" stroke-opacity="' + op + '"/>');
      });
      var tag = P.weak ? (P.against ? ' · ⛔ bias ulta' : ' · ⚠ kamzor') : '';
      tags.push({y: yE - 3, c: '#2563eb', s: (buy ? '🟢 BUY' : '🔴 SELL') + ' ENTRY ' + oor(P.ent) + pfmt(P.ent) + (P.now ? ' (abhi)' : ' (wait)') + ' · ' + P.grade + ' · 1:' + P.rr.toFixed(1) + tag});
      tags.push({y: yS + (buy ? 14 : -3), c: '#dc2626', s: '✖ EXIT (SL) ' + oor(P.sl) + pfmt(P.sl) + ' · risk ' + Math.round(Math.abs(P.ent - P.sl)) + ' pt'});
      tags.push({y: yT + (buy ? -3 : 14), c: '#16a34a', s: '🎯 TARGET ' + oor(P.tg) + pfmt(P.tg) + ' · +' + Math.round(Math.abs(P.tg - P.ent)) + ' pt'});
    });
    var tys = spread(tags.map(function(t){ return t.y; }), 16);
    tags.forEach(function(t, k){ chip(Math.max(L + 2, xe - 92 - textW(t.s, 9.5) - 10), Math.max(T + 12, Math.min(T + ph - 4, tys[k])), t.s, t.c); });
  }
  if (D.lq.adv) {                                         // 🎯 POC ADV badge: ek number (-100..+100) + conviction
    var A = D.lq.adv, an = (A.v > 0 ? '+' : '') + Math.round(A.v);
    var t1 = '🎯 POC ADV  ' + an, t2 = A.lab + ' · conv ' + Math.round(A.conv) + '% · ' + A.n + ' level';
    var bw = Math.max(textW(t1, 14), textW(t2, 9.5)) + 16, bx = L + pw - bw - 6, by = T + hu + 6;
    cl.push('<rect x="' + f1(bx) + '" y="' + f1(by) + '" width="' + f1(bw) + '" height="36" rx="6" fill="' + A.col + '" fill-opacity="0.96" stroke="#ffffff" stroke-width="1.2"/>' +
            '<text x="' + f1(bx + 8) + '" y="' + f1(by + 16) + '" font-size="14" font-weight="800" fill="#ffffff">' + t1 + '</text>' +
            '<text x="' + f1(bx + 8) + '" y="' + f1(by + 30) + '" font-size="9.5" font-weight="700" fill="#ffffff" fill-opacity="0.95">' + t2 + '</text>');
  }
  chip(L + 4, T + ph - hd - 6, D.lq.title, '#2563eb');
}
function drawPrice(){
  var liqOn = (isX(MODE) && D.lq), showPoi = poiOn && poiD && !liqOn;
  var clean = zonesOff && MODE === 'price';           // Price ka ✓ hataya: zone chart se hat jate hain
  var ZS0 = clean ? [] : poiOn ? D.zones.filter(function(z){ return z.short !== 'OB' && !z.vo; }) : D.zones;   // POI on: OB aur sirf-Volume wale zone chhup jate hain
  var ZS = smcOn ? ZS0 : ZS0.filter(function(z){ return ['PREM','DISC'].indexOf(z.short) < 0; });
  var LN = (smcOn || TF >= 60) ? D.lines : D.lines.filter(function(l){ return l.dash !== '4 3'; });
  if (lvOn === false) LN = LN.filter(function(l){ return !LVRE.test(l.lab); });
  if (clean) LN = LN.filter(function(l){ return l.lab.indexOf('SPOT') === 0 || (lvOn !== false && (LVRE.test(l.lab) || l.lab.indexOf('MP ') === 0)); });
  if (!liqOn) LN = LN.concat(poiLine());
  LN = LN.concat(rangeLines());
  var a = view.a, b = view.b, lo = view.lo, hi = view.hi, span = b - a, slot = pw / span, rng = hi - lo;
  function Y(v){ return T + (hi - v) / rng * ph; }
  function X(i){ return L + (i - a + 0.5) * slot; }
  var out = ['<defs><clipPath id="cp"><rect x="' + L + '" y="' + T + '" width="' + pw + '" height="' + ph + '"/></clipPath></defs>'];
  var cl = [], ticks = [], step = niceStep(rng, 6), v = Math.ceil(lo / step) * step, g = 0;
  while (v <= hi && g++ < 80) {
    var y = Y(v);
    cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(y) + '" y2="' + f1(y) + '" stroke="' + GRID + '"/>');
    ticks.push({y: y, t: pfmt(v)});
    v += step;
  }
  var zl = [];
  ZS.forEach(function(z){
    var y1 = Y(z.hi), y2 = Y(z.lo);
    cl.push('<rect x="' + L + '" y="' + f1(y1) + '" width="' + pw + '" height="' + f1(Math.max(y2 - y1, 2)) + '" fill="' + z.color + '" opacity="' + z.alpha + '"/>');
    cl.push('<rect x="' + L + '" y="' + f1(y2 - 3) + '" width="' + pw + '" height="3" fill="#000" fill-opacity="0.22"/><rect x="' + L + '" y="' + f1(y1) + '" width="' + pw + '" height="2" fill="#fff" fill-opacity="0.55"/>');
    [y1, y2].forEach(function(yy){ cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(yy) + '" y2="' + f1(yy) + '" stroke="' + z.color + '" stroke-width="1" opacity="0.55"/>'); });
    zl.push([z, y1, y2]);
  });
  if (liqOn) liqBands(cl, Y);
  var i0 = Math.max(0, Math.floor(a) - 1), i1 = Math.min(n - 1, Math.ceil(b) + 1), cw = Math.min(Math.max(1.2, slot * 0.7), 40);
  for (var i = i0; i <= i1; i++) {
    var c = D.c[i], col = c[3] >= c[0] ? '#16a34a' : '#dc2626', x = X(i), yo = Y(c[0]), yc = Y(c[3]);
    var top = Math.min(yo, yc), bh = Math.max(Math.abs(yo - yc), 1), hol = hollowOn && c[3] >= c[0];
    var wick = function(p, q){ return '<line x1="' + f1(x) + '" x2="' + f1(x) + '" y1="' + f1(p) + '" y2="' + f1(q) + '" stroke="' + col + '"/>'; };
    var ext = '';
    if (d3On && cw > 4) {
      var dx = Math.min(cw * 0.32, 6), dy = dx * 0.7, x0 = x - cw / 2, x1 = x + cw / 2, up_ = c[3] >= c[0];
      var ctop = up_ ? '#4ade80' : '#f87171', cside = up_ ? '#166534' : '#7f1d1d';
      ext = '<polygon points="' + f1(x0) + ',' + f1(top) + ' ' + f1(x1) + ',' + f1(top) + ' ' + f1(x1 + dx) + ',' + f1(top - dy) + ' ' + f1(x0 + dx) + ',' + f1(top - dy) + '" fill="' + ctop + '"/>' +
            '<polygon points="' + f1(x1) + ',' + f1(top) + ' ' + f1(x1 + dx) + ',' + f1(top - dy) + ' ' + f1(x1 + dx) + ',' + f1(top + bh - dy) + ' ' + f1(x1) + ',' + f1(top + bh) + '" fill="' + cside + '"/>';
    }
    cl.push('<g><title>' + D.tips[i] + '</title>' + (hol ? wick(Y(c[1]), top) + wick(top + bh, Y(c[2])) : wick(Y(c[1]), Y(c[2]))) +
            ext + '<rect x="' + f1(x - cw / 2) + '" y="' + f1(top) + '" width="' + f1(cw) + '" height="' + f1(bh) + '" fill="' + (hol ? 'transparent' : col) + '"' + (hol ? ' stroke="' + col + '" stroke-width="1.2"' : '') + '/></g>');
  }
  var zv = zl.filter(function(q){ return !(q[2] < T || q[1] > T + ph); });
  var zy = zv.map(function(q){ var t = (q[2] - q[1]) >= 20 ? (q[0].side === 'demand' ? q[2] - 6 : q[1] + 13) : q[1] - 4; return Math.min(Math.max(t, T + 12), T + ph - 4); });
  zy = spread(zy, 13);
  zv.forEach(function(q, k){
    cl.push('<text x="' + (L + 6) + '" y="' + f1(Math.min(zy[k], T + ph - 3)) + '" font-size="11" font-weight="700" fill="' + (q[0].side === 'supply' ? '#b91c1c' : '#15803d') + '" stroke="' + HALO + '" stroke-width="3" paint-order="stroke">' + q[0].main + (q[0].sec ? '<tspan fill="' + q[0].seccol + '">' + q[0].sec + '</tspan>' : '') + '</text>');
  });
  var secSeen = {};
  ZS.forEach(function(z){
    if (z.secK === null || z.secK === undefined || !z.secT) return;
    var key = z.secK + '|' + z.seccol; if (secSeen[key]) return; secSeen[key] = 1;
    var ys = Y(z.secK);
    if (ys < T || ys > T + ph) return;
    cl.push('<text x="' + (L + 6) + '" y="' + f1(ys + 12) + '" font-size="10" font-weight="700" fill="' + z.seccol + '" stroke="' + HALO + '" stroke-width="3" paint-order="stroke">' + z.secT + '</text>');
  });
  LN.forEach(function(l){
    var y = Y(l.val);
    cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(y + 2) + '" y2="' + f1(y + 2) + '" stroke="#000" stroke-opacity="0.25" stroke-width="1.4" stroke-dasharray="' + l.dash + '"/>');
    cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(y) + '" y2="' + f1(y) + '" stroke="' + l.color + '" stroke-width="1.4" stroke-dasharray="' + l.dash + '"/>');
    if (l.wk) cl.push('<text x="' + (L + pw - 4) + '" y="' + f1(y - 4) + '" font-size="10" font-weight="700" fill="' + l.color + '" text-anchor="end" stroke="' + HALO + '" stroke-width="3" paint-order="stroke">' + l.lab + '</text>');
  });
  if (liqOn) liqLabels(cl, Y);
  if (showPoi) {
    var txt = function(x, y, s, col, anc){              // rangeen patti par safed likhawat
      var w = s.length * 5.7 + 10, bx = anc === 'end' ? x - w : x;
      cl.push('<rect x="' + f1(bx) + '" y="' + f1(y - 6.5) + '" width="' + f1(w) + '" height="13" rx="4" fill="#000" fill-opacity="0.38"/>');
      cl.push('<rect x="' + f1(bx) + '" y="' + f1(y - 9.5) + '" width="' + f1(w) + '" height="13" rx="4" fill="' + col + '"/>' +
              '<text x="' + f1(bx + w / 2) + '" y="' + f1(y) + '" font-size="9.5" font-weight="700" fill="#fff" text-anchor="middle">' + s + '</text>');
    };
    var marks = [];
    poiD.zones.forEach(function(z){
      var y1 = Y(z.hi), y2 = Y(z.lo);
      if (y2 < T || y1 > T + ph) return;
      cl.push('<rect x="' + L + '" y="' + f1(y1) + '" width="' + pw + '" height="' + f1(Math.max(y2 - y1, 2)) + '" fill="' + z.color + '" fill-opacity="0.16" stroke="' + z.color + '" stroke-width="1.2" stroke-dasharray="3 3"/>');
      if (!marks.some(function(m){ return m.s === z.lab; })) marks.push({y: (y1 + y2) / 2 + 4, s: z.lab, c: z.color, left: z.side === 'demand'});
    });
    poiD.levels.forEach(function(l){ var y = Y(l.val); if (y >= T && y <= T + ph) marks.push({y: y - 4, s: l.lab, c: l.color}); });
    [true, false].forEach(function(left){                 // demand baayein, supply (aur POI/R/S) daayein
      var side = marks.filter(function(m){ return !!m.left === left; });
      var my = spread(side.map(function(m){ return Math.max(m.y, T + 38); }), 15);
      side.forEach(function(m, k){ txt(left ? L + 62 : L + pw - 2, Math.min(my[k], T + ph - 3), m.s, m.c, left ? 'start' : 'end'); });
    });
    poiD.head.forEach(function(h, k){ txt(L + 6, T + 12 + k * 16, h, k ? '#7c3aed' : '#2563eb', 'start'); });
  }
  if (fpOn && !isX(MODE)) fpDraw(cl, Y);                  // 👣 Footprint (option volume)
  out.push('<g clip-path="url(#cp)">' + cl.join('') + '</g>');
  if (d3On) {                                                    // 3D base: chart ke neeche patti (upar ki chamakti sataha + saamne ka dhalan)
    var fy = T + ph;
    out.push('<defs><linearGradient id="vzfl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#64748b"/><stop offset="1" stop-color="#1e293b"/></linearGradient></defs>' +
             '<polygon points="' + (L + 6) + ',' + (fy - 5) + ' ' + (L + pw) + ',' + (fy - 5) + ' ' + (L + pw) + ',' + fy + ' ' + L + ',' + fy + '" fill="#cbd5e1" fill-opacity="0.9"/>' +
             '<rect x="' + L + '" y="' + fy + '" width="' + pw + '" height="9" fill="url(#vzfl)"/>' +
             '<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + fy + '" y2="' + fy + '" stroke="#f8fafc" stroke-opacity="0.8"/>');
  }
  var tg = LN.map(function(l){
    var y = Y(l.val), arrow = '';
    if (y < T) { y = T + 9; arrow = '\u25B2 '; } else if (y > T + ph) { y = T + ph - 9; arrow = '\u25BC '; }
    return {l: l, y: y, t: arrow + ((LVRE.test(l.lab) || /PCR|^MP /.test(l.lab)) ? l.lab : pfmt(l.val))};
  });
  ZS.forEach(function(z){                       // screen se bahar ke zone ka tag (▲ / ▼)
    var yc = Y((z.lo + z.hi) / 2);
    if (yc < T || yc > T + ph) tg.push({l: {color: z.color}, y: yc < T ? T + 9 : T + ph - 9, t: (yc < T ? '\u25B2 ' : '\u25BC ') + pfmt((z.lo + z.hi) / 2)});
  });
  var ys = spread(tg.map(function(o){ return o.y; }), 15);
  ticks.forEach(function(q){                    // sirf price (bina patti): plot ke daayen kinare par, tag ke paas wale chhod do
    if (tg.some(function(o, k){ return Math.abs(ys[k] - q.y) < 11; })) return;
    out.push('<text x="' + (L + pw - 4) + '" y="' + f1(q.y + 3) + '" font-size="10" fill="#9ca3af" text-anchor="end" stroke="' + HALO + '" stroke-width="3" paint-order="stroke">' + q.t + '</text>');
  });
  tg.forEach(function(o, k){                    // sirf price likha rahega (SPOT / सपोर्ट / वीक R जैसा naam nahi)
    var tw = Math.max(50, o.t.length * 5.7 + 10);
    out.push('<rect x="' + (L + pw - tw - 2) + '" y="' + f1(ys[k] - 4) + '" width="' + tw + '" height="15" rx="4" fill="#000" fill-opacity="0.4"/>');
    out.push('<rect x="' + (L + pw - tw - 2) + '" y="' + f1(ys[k] - 8) + '" width="' + tw + '" height="15" rx="4" fill="' + o.l.color + '" fill-opacity="0.92"/>' +
             '<text x="' + (L + pw - 2 - tw / 2) + '" y="' + f1(ys[k] + 3) + '" font-size="9.5" font-weight="700" fill="#fff" text-anchor="middle">' + o.t + '</text>');
    out.push('<rect x="' + (L + pw - tw - 1) + '" y="' + f1(ys[k] - 7) + '" width="' + (tw - 2) + '" height="4" rx="2" fill="#fff" fill-opacity="0.22"/>');
  });
  for (var k = 0; k < 5; k++) {
    var idx = Math.round(a + span * k / 4 - 0.5);
    if (idx < 0 || idx > n - 1) continue;
    var xx = Math.min(Math.max(X(idx), L + 22), L + pw - 22);
    out.push('<text x="' + f1(xx) + '" y="' + (H - 8) + '" font-size="10" fill="#6b7280" text-anchor="middle">' + D.labels[idx] + '</text>');
  }
  svg.innerHTML = out.join('');
}

function drawOI(){
  var a = view.a, b = view.b, hi = view.hi, span = b - a, slot = pw / span;
  function Y(v){ return T + (1 - v / hi) * ph; }
  function X(i){ return L + (i - a + 0.5) * slot; }
  function XS(s){ return X((s - D.s0) / D.sstep); }
  var out = ['<defs><clipPath id="cp"><rect x="' + L + '" y="' + T + '" width="' + pw + '" height="' + ph + '"/></clipPath></defs>'];
  var cl = [], step = niceStep(hi / 1e5, 5) * 1e5, t = 0, g = 0;
  while (t <= hi && g++ < 80) {
    var y = Y(t);
    cl.push('<line x1="' + L + '" x2="' + (L + pw) + '" y1="' + f1(y) + '" y2="' + f1(y) + '" stroke="' + GRID + '"/>');
    out.push('<text x="' + (L - 4) + '" y="' + f1(y + 3) + '" font-size="10" fill="#9ca3af" text-anchor="end">' + Math.round(t / 1e5) + 'L</text>');
    t += step;
  }
  var zt = [];
  D.zones.forEach(function(z, zi){
    var x1 = Math.max(L, XS(z.a) - slot / 2), x2 = Math.min(L + pw, XS(z.b) + slot / 2);
    if (x2 <= x1) return;
    cl.push('<rect x="' + f1(x1) + '" y="' + T + '" width="' + f1(x2 - x1) + '" height="' + ph + '" fill="' + z.color + '" opacity="' + z.alpha + '"/>' +
            '<rect x="' + f1(x1) + '" y="' + T + '" width="' + f1(x2 - x1) + '" height="' + ph + '" fill="none" stroke="' + z.color + '" stroke-width="1" stroke-dasharray="4 3" opacity="0.6"/>');
    var dem = z.key.indexOf('demand') === 0;
    zt.push('<text x="' + f1(dem ? x2 : x1) + '" y="' + (T - 8 - (zi % 2) * 12) + '" font-size="10" font-weight="700" fill="' + z.color + '" text-anchor="' + (dem ? 'end' : 'start') + '">' + z.short + '</text>');
  });
  var i0 = Math.max(0, Math.floor(a) - 1), i1 = Math.min(n - 1, Math.ceil(b) + 1), bw = Math.min(Math.max(2, slot * 0.38), 30);
  if (labOn) {
    for (var li = i0; li <= i1; li++) {
      var lx = X(li), cy = Y(D.call[li]), py = Y(D.put[li]);
      if (D.clab) {
        cl.push('<text x="' + f1(lx - bw / 2) + '" y="' + f1(Math.max(T + 9, cy - 16)) + '" font-size="8" font-weight="700" fill="#b91c1c" text-anchor="middle">' + D.clab[li][0] + '</text>' +
                '<text x="' + f1(lx - bw / 2) + '" y="' + f1(Math.max(T + 18, cy - 6)) + '" font-size="8" font-weight="700" fill="#b91c1c" text-anchor="middle">' + D.clab[li][1] + '</text>');
        cl.push('<text x="' + f1(lx + bw / 2) + '" y="' + f1(Math.max(T + 9, py - 16)) + '" font-size="8" font-weight="700" fill="#15803d" text-anchor="middle">' + D.plab[li][0] + '</text>' +
                '<text x="' + f1(lx + bw / 2) + '" y="' + f1(Math.max(T + 18, py - 6)) + '" font-size="8" font-weight="700" fill="#15803d" text-anchor="middle">' + D.plab[li][1] + '</text>');
      }
    }
  }
  for (var i = i0; i <= i1; i++) {
    var x = X(i);
    cl.push('<g><title>' + D.tips[i] + '</title>' +
            '<rect x="' + f1(x - bw - 0.5) + '" y="' + f1(Y(D.call[i])) + '" width="' + f1(bw) + '" height="' + f1(Math.max(Y(0) - Y(D.call[i]), 0)) + '" fill="#ef4444"/>' +
            '<rect x="' + f1(x + 0.5) + '" y="' + f1(Y(D.put[i])) + '" width="' + f1(bw) + '" height="' + f1(Math.max(Y(0) - Y(D.put[i]), 0)) + '" fill="#22c55e"/></g>');
  }
  var tags = [];
  D.lines.filter(function(l){ return lvOn !== false || !LVRE.test(l.lab); }).concat(poiLine()).concat(rangeLines()).forEach(function(l){
    var x = XS(l.val);
    if (x < L || x > L + pw) return;
    cl.push('<line x1="' + f1(x) + '" x2="' + f1(x) + '" y1="' + (T - 52) + '" y2="' + (T + ph) + '" stroke="' + l.color + '" stroke-width="1.6" stroke-dasharray="' + l.dash + '"/>');
    tags.push([x, l]);
  });
  out.push('<g clip-path="url(#cp)">' + cl.join('') + '</g>', zt.join(''));
  var vis = Math.max(1, i1 - i0 + 1), skip = Math.max(1, Math.ceil(vis / 11));
  for (var j = Math.max(0, Math.floor(a)); j <= Math.min(n - 1, Math.ceil(b)); j++) {
    var isAtm = j === D.atm;
    if (isAtm || (j % skip === 0 && Math.abs(j - D.atm) > Math.max(1, Math.floor(skip / 2)))) {
      var lx = X(j);
      if (lx < L + 6 || lx > L + pw - 6) continue;
      out.push('<text x="' + f1(lx) + '" y="' + (H - 16) + '" font-size="9.5" text-anchor="middle"' + (isAtm ? ' font-weight="800" fill="#2563eb"' : ' fill="#6b7280"') + '>' + D.slabels[j] + '</text>');
    }
  }
  tags.sort(function(p, q){ return p[0] - q[0]; });
  tags.forEach(function(q, k){
    var x = q[0], l = q[1], ty = T - 56 + (k % 2) * 16, w = 6.2 * l.lab.length + 8, bx = Math.min(Math.max(x - w / 2, L), L + pw - w);
    out.push('<rect x="' + f1(bx) + '" y="' + f1(ty - 11) + '" width="' + f1(w) + '" height="15" rx="4" fill="' + l.color + '"/>' +
             '<text x="' + f1(bx + w / 2) + '" y="' + f1(ty) + '" font-size="9.5" font-weight="700" fill="#fff" text-anchor="middle">' + l.lab + '</text>');
  });
  out.push('<text x="' + (L + pw / 2) + '" y="' + (H - 2) + '" font-size="10" fill="#9ca3af" text-anchor="middle">Strike  (laal = Call ' + D.mlab + ', hara = Put ' + D.mlab + ')</text>');
  svg.innerHTML = out.join('');
}

function draw(){ if (!D) return; if (MODE === 'oi') drawOI(); else drawPrice(); window.__view = view; window.__mode = MODE; window.__tf = TF; }
var _rafQ = false;
function changed(){ clampView(); if (!_rafQ) { _rafQ = true; requestAnimationFrame(function(){ _rafQ = false; persist(false); draw(); }); } }

var P = {};
function handle(e, p, zone){
  var r = rect(), k = W / r.width;
  var ids = Object.keys(P).filter(function(id){ return P[id].z === 'plot'; });
  if (zone === 'plot' && ids.length >= 2) {
    var q1 = P[ids[0]], q2 = P[ids[1]], ox1 = q1.x, oy1 = q1.y, ox2 = q2.x, oy2 = q2.y;
    p.x = e.clientX; p.y = e.clientY; p.moved = true;
    var odx = Math.abs(ox1 - ox2), ody = Math.abs(oy1 - oy2), ndx = Math.abs(q1.x - q2.x), ndy = Math.abs(q1.y - q2.y);
    var mx = ((q1.x + q2.x) / 2 - r.left) * k, my = ((q1.y + q2.y) / 2 - r.top) * k;
    if (odx >= ody) { if (ndx > 4 && odx > 4) zoomX(odx / ndx, idxAt(mx)); }
    else if (ndy > 4 && ody > 4) { zoomY(ody / ndy, valAt(my)); }
    changed(); return;
  }
  var dxv = (e.clientX - p.x) * k, dyv = (e.clientY - p.y) * k;
  p.x = e.clientX; p.y = e.clientY;
  if (Math.abs(e.clientX - p.sx) + Math.abs(e.clientY - p.sy) > 5) p.moved = true;
  if (zone === 'plot') {
    var span = view.b - view.a; view.a -= dxv / pw * span; view.b -= dxv / pw * span;
    if (CFG.panY) { var yr = view.hi - view.lo; view.lo += dyv / ph * yr; view.hi += dyv / ph * yr; }
  } else if (zone === 'yaxis') { zoomY(Math.exp(dyv * 0.008), (view.hi + view.lo) / 2); }
  else if (zone === 'xaxis') { zoomX(Math.exp(-dxv * 0.008), (view.a + view.b) / 2); }
  changed();
}
function showSel(e){
  var r = rect(), k = W / r.width, i = Math.floor(idxAt((e.clientX - r.left) * k));
  if (i < 0 || i >= n) { sel = -1; info.textContent = HINT; draw(); return; }
  sel = i; info.textContent = D.tips[i]; draw();
}
function bind(id, zone){
  var el = document.getElementById(id);
  el.addEventListener('pointerdown', function(e){
    try { el.setPointerCapture(e.pointerId); } catch(_) {}
    P[e.pointerId] = {x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, z: zone, moved: false};
  });
  el.addEventListener('pointermove', function(e){ var p = P[e.pointerId]; if (p) handle(e, p, zone); });
  el.addEventListener('pointerup', function(e){ var p = P[e.pointerId]; delete P[e.pointerId]; if (p && zone === 'plot' && !p.moved) showSel(e); });
  el.addEventListener('pointercancel', function(e){ delete P[e.pointerId]; });
}
bind('zp', 'plot'); bind('za', 'yaxis'); bind('zt', 'xaxis');

function wheelF(e){ return e.deltaY > 0 ? 1.12 : 1 / 1.12; }
document.getElementById('za').addEventListener('wheel', function(e){ e.preventDefault(); zoomY(wheelF(e), (view.hi + view.lo) / 2); changed(); }, {passive: false});
document.getElementById('zt').addEventListener('wheel', function(e){ e.preventDefault(); zoomX(wheelF(e), (view.a + view.b) / 2); changed(); }, {passive: false});
document.getElementById('zp').addEventListener('wheel', function(e){
  var r = rect(), k = W / r.width;
  if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoomX(wheelF(e), idxAt((e.clientX - r.left) * k)); changed(); }
  else if (e.shiftKey) { e.preventDefault(); zoomY(wheelF(e), valAt((e.clientY - r.top) * k)); changed(); }
}, {passive: false});

function reset(){ view.a = DEF.a; view.b = DEF.b; view.lo = DEF.lo; view.hi = DEF.hi; sel = -1; info.textContent = HINT; persist(true); fitPoi(); draw(); }
if (document.getElementById('zrs')) document.getElementById('zrs').addEventListener('click', reset);
var zall = document.getElementById('zall');
if (zall) zall.addEventListener('click', function(){ if (D) { var r = obOnly ? obFit() : null; view.lo = r ? r[0] : D.flo; view.hi = r ? r[1] : D.fhi; changed(); } });
var MB = {mP:'price', mO:'oi', mV:'vol', mB:'ob'};
Object.keys(MB).forEach(function(id){ var e = document.getElementById(id); if (e) e.addEventListener('click', function(){
  var m = MB[id];
  if (m === 'price' && MODE === 'price') zonesOff = !zonesOff;      // ✓ wala Price dobara: zone hatao / lao
  else { zonesOff = false; if (m === MODE) m = 'price'; }           // ✓ wala OI / Vol dobara: chart se hatao
  switchMode(m); markModeBtns(); draw();
}); });
[1,5,15,60,1440].forEach(function(t){ var e = document.getElementById('t' + t); if (e) e.addEventListener('click', function(){
  if (t <= 15) { var o = [1,5,15]; switchTF((TF === 1 || TF === 5 || TF === 15) ? o[(o.indexOf(TF) + 1) % 3] : lastMin); }
  else switchTF(t);
}); });
Object.keys(XB).forEach(function(k){
  var btn = document.getElementById(XB[k]);
  if (btn) btn.addEventListener('click', function(){
    if (MODE === k) { switchMode('price'); return; }
    if (!DS[k]) { info.textContent = 'Is view ke liye data abhi nahi mila.'; return; }
    info.textContent = HINT; zonesOff = false; switchMode(k);
  });
});
var zpoi = document.getElementById('zpoi');
poiOn = false;                                                   // POI button hata diya
function applyPoi(){
  if (zpoi) { zpoi.textContent = poiOn ? '🎯 POI ✓' : '🎯 POI'; zpoi.style.background = poiOn ? '#d97706' : '#1f2937'; }
}
if (zpoi) zpoi.addEventListener('click', function(){
  if (isX(MODE)) { poiOn = false; switchMode('price'); }       // LIQ se POI dabane par POI on
  poiOn = !poiOn; applyPoi(); if (poiOn && MODE === 'vol') { switchMode('price'); } if (D) { if (!touched) view = copyDef(); fitPoi(); } draw();
  try { var o = JSON.parse(window.name || '{}') || {}; o.poi = poiOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e) {}
});
applyPoi();
var zrg = document.getElementById('zrg');                       // 📐 दिन / वीकली सपोर्ट-रेजिस्टेंस का बटन
try { var o3 = JSON.parse(window.name || '{}') || {}; rngOn = (o3.rg !== 0); } catch(e) {}
function applyRg(){ if (zrg) { zrg.textContent = rngOn ? '📐 दिन/वीक S-R ✓' : '📐 दिन/वीक S-R'; zrg.style.background = rngOn ? '#c026d3' : '#1f2937'; } }
if (zrg) zrg.addEventListener('click', function(){
  rngOn = !rngOn; applyRg(); if (D) draw();
  try { var o = JSON.parse(window.name || '{}') || {}; o.rg = rngOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e) {}
});
applyRg();
var d3On = true;                                                 // 3D candle (gehrai) + neeche base
var hollowOn = false;                                            // Candle / Hollow Candle ka chunav (phone mein yaad rehta hai)
try { hollowOn = localStorage.getItem('veerHollow') === '1'; } catch(e) {}
try { var o4 = JSON.parse(window.name || '{}') || {}; if (o4.hc !== undefined) hollowOn = (o4.hc === 1); } catch(e) {}
function applyCd(){
  [['cdF', !hollowOn, 'Candle'], ['cdH', hollowOn, 'Hollow Candle']].forEach(function(q){
    var e = document.getElementById(q[0]); if (e) { e.textContent = q[2] + (q[1] ? ' ✓' : ''); e.style.background = q[1] ? '#0f766e' : '#1f2937'; }
  });
}
['cdF', 'cdH'].forEach(function(id){ var e = document.getElementById(id); if (e) e.addEventListener('click', function(){
  hollowOn = (id === 'cdH'); applyCd(); if (D) draw();
  try { localStorage.setItem('veerHollow', hollowOn ? '1' : '0'); } catch(e) {}
  try { var o = JSON.parse(window.name || '{}') || {}; o.hc = hollowOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e) {}
}); });
applyCd(); if (D) draw();

function applyLv(){ var e = document.getElementById('zlv'); if (e) { e.textContent = '📐 LEVELS' + (lvOn ? ' ✓' : ''); e.style.background = lvOn ? '#0f766e' : '#1f2937'; } }
(function(){ var e = document.getElementById('zlv'); if (e) e.addEventListener('click', function(){
  lvOn = !lvOn; applyLv(); if (D) draw();
  try { var o = JSON.parse(window.name || '{}') || {}; o.lv = lvOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e2) {}
}); })();
applyLv(); if (D) draw();
// ---------------- 👣 Footprint (option chain ke strike-wise Call / Put volume) ----------------
// Asli footprint (kisne buy / sell kiya) nahi hai. Har strike par Call Volume (laal) aur Put Volume (hara).
// Mode: Din (poore din) / 5 min / 15 min (taaza volume). POC + 70% Value Area, 3x Imbalance, aur Buildup tag (LB / SB / SC / LU).
var fpOn = false, fpMode = 0;

function fpFmt(v){ return v >= 1e7 ? (v / 1e7).toFixed(1) + 'Cr' : v >= 1e5 ? (v / 1e5).toFixed(1) + 'L' : v >= 1e3 ? (v / 1e3).toFixed(0) + 'K' : String(Math.round(v)); }
function fpCol(rgb, t){                                         // halka -> gehra rang
  t = Math.pow(Math.max(0, Math.min(1, t)), 0.7);
  return 'rgb(' + [0, 1, 2].map(function(k){ return Math.round(255 + (rgb[k] - 255) * (0.12 + 0.88 * t)); }).join(',') + ')';
}
function fpTagCol(t){ return t === 'LB' ? '#15803d' : t === 'SB' ? '#b91c1c' : t === 'SC' ? '#1d4ed8' : '#b45309'; }
function fpRatio(x){ return (x >= 10 ? String(Math.round(Math.min(x, 99))) : x.toFixed(1)) + 'x'; }
function fpDraw(cl, Y){
  var R = (fpMode === 1 ? D.fp5 : fpMode === 2 ? D.fp15 : D.fp), fb = false, lbl = 'Poore din';
  if (fpMode && !R) { R = D.fp; fb = true; }                    // itna purana data abhi jama nahi hua -> poore din ka
  R = R || [];
  if (fpMode && !fb) lbl = 'Pichhle ' + ((D.fpm || {})[fpMode === 1 ? '5' : '15'] || (fpMode === 1 ? 5 : 15)) + ' min';
  var cw = 62, sw = 46, w = cw * 2 + sw, x0 = L + pw - w - 6;
  function chip(y, txt, col){
    var tw = textW(txt, 10) + 12, xx = x0 + w - tw;
    cl.push('<rect x="' + f1(xx) + '" y="' + f1(y) + '" width="' + f1(tw) + '" height="15" rx="4" fill="' + col + '"/>' +
            '<text x="' + f1(xx + tw / 2) + '" y="' + f1(y + 11) + '" font-size="10" font-weight="700" fill="#fff" text-anchor="middle">' + txt + '</text>');
  }
  if (!R.length) { chip(T + 4, 'Option volume nahi aaya', '#64748b'); return; }
  var mxC = 0, mxP = 0, totC = 0, totP = 0, last = D.c[D.n - 1][3], atm = R[0][0];
  var tot = R.map(function(r){ return r[1] + r[2]; });
  R.forEach(function(r){
    mxC = Math.max(mxC, r[1]); mxP = Math.max(mxP, r[2]); totC += r[1]; totP += r[2];
    if (Math.abs(r[0] - last) < Math.abs(atm - last)) atm = r[0];
  });
  var stp = R.length > 1 ? Math.abs(R[1][0] - R[0][0]) : 50;
  // POC = sabse zyada (Call + Put) volume wali strike; Value Area = POC se shuru karke 70% volume
  var pi = 0; tot.forEach(function(v, i){ if (v > tot[pi]) pi = i; });
  var allT = totC + totP, lo = pi, hi = pi, acc = tot[pi];
  while (allT > 0 && acc < 0.7 * allT && (lo > 0 || hi < R.length - 1)) {
    var u = hi < R.length - 1 ? tot[hi + 1] : -1, d = lo > 0 ? tot[lo - 1] : -1;
    if (u >= d) { hi++; acc += tot[hi]; } else { lo--; acc += tot[lo]; }
  }
  // Imbalance: ek taraf ka volume doosri taraf se 3 guna ya zyada (bahut kam volume wali strike ignore)
  var minV = 0.1 * (tot[pi] || 0), nC = 0, nP = 0;
  var imb = R.map(function(r){
    var big = Math.max(r[1], r[2]), sm = Math.min(r[1], r[2]);
    if (big < minV || big <= 0 || big < 3 * Math.max(sm, 1)) return null;
    var side = r[1] > r[2] ? 1 : -1;
    if (side > 0) nC++; else nP++;
    return { side: side, ratio: big / Math.max(sm, 1) };
  });
  function cell(x, y, wd, h, fill, txt, bold, hi2, tag, sub){
    var st = hi2 === 2 ? ' stroke="#7c2d12" stroke-width="2"' : hi2 === 1 ? ' stroke="#f59e0b" stroke-width="2"' : hi2 === 3 ? ' stroke="#6d28d9" stroke-width="2"' : ' stroke="#ffffff" stroke-width="0.6"';
    var s = '<rect x="' + f1(x) + '" y="' + f1(y) + '" width="' + f1(wd) + '" height="' + f1(h) + '" fill="' + fill + '"' + st + '/>';
    if (h >= 9) {
      var fs = Math.max(7, Math.min(10, h - 2)), two = !!sub && h >= 22;
      s += '<text x="' + f1(x + wd / 2) + '" y="' + f1(y + h / 2 + (two ? -0.5 : 3.5)) + '" font-size="' + fs +
           '" font-weight="' + (bold ? 800 : 600) + '" fill="#0f172a" text-anchor="middle">' + txt +
           (tag ? '<tspan dx="3" font-size="' + Math.max(6, fs - 1) + '" font-weight="800" fill="' + fpTagCol(tag) + '">' + tag + '</tspan>' : '') + '</text>';
      if (two) s += '<text x="' + f1(x + wd / 2) + '" y="' + f1(y + h / 2 + 9.5) + '" font-size="8" font-weight="800" fill="#7c2d12" text-anchor="middle">' + sub + '</text>';
    }
    cl.push(s);
  }
  // POC ki dashed line aur Value Area ki patti (chart ke bagal mein)
  var yPoc = Y(R[pi][0]);
  if (yPoc >= T && yPoc <= T + ph)
    cl.push('<line x1="' + f1(L) + '" x2="' + f1(x0 - 6) + '" y1="' + f1(yPoc) + '" y2="' + f1(yPoc) + '" stroke="#7c3aed" stroke-width="1" stroke-dasharray="5 4" opacity="0.7"/>' +
            '<text x="' + f1(x0 - 8) + '" y="' + f1(yPoc - 3) + '" font-size="9" font-weight="800" fill="#6d28d9" text-anchor="end">POC ' + Math.round(R[pi][0]) + '</text>');
  var vy1 = Math.max(Y(R[hi][0] + stp / 2), T), vy2 = Math.min(Y(R[lo][0] - stp / 2), T + ph);
  if (vy2 > vy1) cl.push('<rect x="' + f1(x0 - 5) + '" y="' + f1(vy1) + '" width="3" height="' + f1(vy2 - vy1) + '" fill="#7c3aed" opacity="0.85"/>');
  R.forEach(function(r, i){
    var y1 = Y(r[0] + stp / 2), y2 = Y(r[0] - stp / 2), h = Math.max(y2 - y1 - 1, 1);
    if (y2 < T || y1 > T + ph) return;
    var im = imb[i], iC = im && im.side > 0, iP = im && im.side < 0, sub = im ? fpRatio(im.ratio) : '';
    cell(x0, y1, cw, h, fpCol([220, 38, 38], mxC ? r[1] / mxC : 0), fpFmt(r[1]), r[1] === mxC, iC ? 2 : (r[1] === mxC && mxC > 0 ? 1 : 0), r[3] || '', iC ? sub : '');
    cell(x0 + cw, y1, sw, h, i === pi ? '#ddd6fe' : r[0] === atm ? '#fde68a' : (i >= lo && i <= hi ? '#f1f5f9' : '#e2e8f0'), String(Math.round(r[0])), r[0] === atm || i === pi, i === pi ? 3 : 0, '', '');
    cell(x0 + cw + sw, y1, cw, h, fpCol([22, 163, 74], mxP ? r[2] / mxP : 0), fpFmt(r[2]), r[2] === mxP, iP ? 2 : (r[2] === mxP && mxP > 0 ? 1 : 0), r[4] || '', iP ? sub : '');
  });
  chip(T + 4, 'Option Vol · ' + lbl + ' · Call ' + fpFmt(totC) + ' | Put ' + fpFmt(totP), '#334155');
  chip(T + 21, totP >= totC ? 'Put zyada (support)' : 'Call zyada (resistance)', totP >= totC ? '#15803d' : '#b91c1c');
  chip(T + 38, 'POC ' + Math.round(R[pi][0]) + ' · VA ' + Math.round(R[lo][0]) + '-' + Math.round(R[hi][0]), '#6d28d9');
  var ny = T + 55;
  if (nC + nP > 0) { chip(ny, 'Imbalance 3x: Call ' + nC + ' · Put ' + nP, '#7c2d12'); ny += 17; }
  if (fb) chip(ny, 'Taaza data jama ho raha, abhi poore din ka', '#64748b');
}
var zfp = document.getElementById('zfp'), zfm = document.getElementById('zfm');
function applyFP(){
  if (zfp) {
    zfp.textContent = fpOn ? '👣 Footprint ✓' : '👣 Footprint';
    zfp.style.background = fpOn ? '#7c3aed' : '#1f2937';
  }
  if (zfm) {
    zfm.style.display = fpOn ? '' : 'none';
    zfm.textContent = '⏱ ' + ['Din', '5 min', '15 min'][fpMode];
    zfm.style.background = fpMode ? '#0f766e' : '#1f2937';
  }
}
if (zfp) zfp.addEventListener('click', function(){
  fpOn = !fpOn; applyFP(); changed();
  try { var o = JSON.parse(window.name || '{}') || {}; o.fp = fpOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e) {}
});
if (zfm) zfm.addEventListener('click', function(){
  fpMode = (fpMode + 1) % 3; applyFP(); changed();
  try { var o = JSON.parse(window.name || '{}') || {}; o.fm = fpMode; window.name = JSON.stringify(o); } catch(e) {}
});
applyFP();
markTFBtns();
var zm = document.getElementById('zm'), zp = document.getElementById('zp'), zoomOn = true;
try { var o1 = JSON.parse(window.name || '{}') || {}; if (o1.zm === 0) zoomOn = false; } catch(e) {}
function applyMode(){
  zp.style.touchAction = zoomOn ? 'none' : 'pan-y';
  zm.textContent = zoomOn ? '\u270B Zoom' : '\uD83D\uDCDC Scroll';
  zm.style.background = zoomOn ? '#16a34a' : '#1f2937';
}
zm.addEventListener('click', function(){
  zoomOn = !zoomOn; applyMode();
  try { var o = JSON.parse(window.name || '{}') || {}; o.zm = zoomOn ? 1 : 0; window.name = JSON.stringify(o); } catch(e) {}
});
applyMode();
stage.addEventListener('dblclick', reset);
if (document.getElementById('zin')) document.getElementById('zin').addEventListener('click', function(){ zoomX(0.7, (view.a + view.b) / 2); zoomY(0.7, (view.hi + view.lo) / 2); changed(); });
if (document.getElementById('zout')) document.getElementById('zout').addEventListener('click', function(){ zoomX(1 / 0.7, (view.a + view.b) / 2); zoomY(1 / 0.7, (view.hi + view.lo) / 2); changed(); });

function layoutOverlays(){
  var pc = function(x, tot){ return (x / tot * 100).toFixed(3) + '%'; };
  var zp = document.getElementById('zp'), za = document.getElementById('za'), zt = document.getElementById('zt');
  zp.style.left = pc(L, W); zp.style.top = pc(T, H); zp.style.width = pc(pw, W); zp.style.height = pc(ph, H);
  za.style.left = pc(CFG.yax[0], W); za.style.top = pc(T, H); za.style.width = pc(CFG.yax[1] - CFG.yax[0], W); za.style.height = pc(ph, H);
  zt.style.left = pc(L, W); zt.style.top = pc(T + ph, H); zt.style.width = pc(pw, W); zt.style.height = pc(H - T - ph, H);
}
function setH(nh){
  H = nh; ph = H - T - B;
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
  layoutOverlays(); draw();
}
function fitH(){                                          // chart utna ooncha ho ki niche time wali line bhi dikhe
  var fsEl = document.fullscreenElement || document.webkitFullscreenElement;
  if (CFG.kind !== 'price' && !fsEl) { if (H !== CFG.H) setH(CFG.H); return; }
  var st = document.getElementById('stage'), top = document.querySelector('.top'), za = document.getElementById('zal'), inf = document.getElementById('info');
  var chrome = (top ? top.offsetHeight : 0) + (za ? za.offsetHeight : 0) + (inf ? inf.offsetHeight : 0) + 14;
  var availH = window.innerHeight - chrome, availW = st.offsetWidth;
  if (!availW || availH <= 0) return;
  var nh = Math.round(W * availH / availW);
  nh = Math.max(340, Math.min(fsEl ? 1400 : CFG.H, nh));
  if (Math.abs(nh - H) > 2) setH(nh);
}
function onFS(){ setTimeout(fitH, 80); setTimeout(fitH, 350); }
window.addEventListener('resize', function(){ setTimeout(fitH, 60); });
if (window.ResizeObserver) {                              // buttons nayi line mein jayein ya patti aaye to dobara fit
  var ro = new ResizeObserver(function(){ requestAnimationFrame(fitH); });
  ['.top', '#zal'].forEach(function(q){ var el = document.querySelector(q); if (el) ro.observe(el); });
}
var zaList = [], zaOpen = false;
function paintAlerts(){
  var za = document.getElementById('zal'); if (!za) return;
  za.style.height = (zaOpen && zaList.length > 1) ? '' : '26px';   // fixed height: chart ki H kabhi na badle
  var show = zaOpen ? zaList : zaList.slice(0, 1);
  za.innerHTML = show.map(function(a, i){
    var c = {broke: ['#fee2e2', '#b91c1c'], 'in': ['#ffedd5', '#c2410c'], near: ['#fef9c3', '#a16207']}[a.kind];
    var more = (i === 0 && zaList.length > 1) ? '<span style="float:right;padding-left:8px">' + (zaOpen ? '▲' : '+' + (zaList.length - 1) + ' ▼') + '</span>' : '';
    return '<div style="margin:3px 8px 0 8px;padding:3px 9px;border-radius:7px;font-size:12px;line-height:1.5;font-weight:700;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;cursor:pointer;background:' + c[0] + ';color:' + c[1] + ';border:1px solid ' + c[1] + '">' + more + a.text + '</div>';
  }).join('');
}
(function(){ var za = document.getElementById('zal'); if (za) za.addEventListener('click', function(){ if (zaList.length > 1) { zaOpen = !zaOpen; paintAlerts(); fitH(); } }); })();
document.addEventListener('fullscreenchange', onFS);
document.addEventListener('webkitfullscreenchange', onFS);
layoutOverlays();
window.__cid = CFG.kind;
window.__update = function(p){
  if (p.v === lastV) return;
  var first = (lastV === null); lastV = p.v;
  if (p.alerts !== undefined) { zaList = p.alerts; if (zaList.length < 2) zaOpen = false; paintAlerts(); }
  if (p.price) DS.price = p.price;
  if (p.vol) DS.vol = p.vol;
  if (p.oi) DS.oi = p.oi;
  if (p.poi !== undefined) poiD = p.poi;
  if (p.rng !== undefined) rngD = p.rng;
  Object.keys(XB).forEach(function(k){ if (p[k] !== undefined) DS[k] = p[k]; });
  if (isX(MODE) && !DS[MODE]) { switchMode('price'); }
  if (wantX && MODE !== wantX && DS[wantX]) {
    switchMode(wantX);
  } else if (p.mode && p.mode !== MODE && !isX(MODE)) {
    switchMode(p.mode);
  } else if (MODE === 'vol' || MODE === 'oi') {
    var nd = getDS(MODE); if (nd) { D = nd; n = D.n; changed(); }
  } else {
    var nd2 = getDS(MODE); if (nd2) setData(nd2);
  }
  var w = document.getElementById('wait'); if (w) w.style.display = 'none';
  fitH(); setTimeout(fitH, 120);
  if (first && window.__restoreScroll) window.__restoreScroll();
};
})();
</script>"""


_CHART_CFG = {
    "price": {"kind": "price", "W": 440, "H": 1000, "L": 2, "R": 2, "T": 10, "B": 26, "panY": True, "anchorBottom": False},
    "oi": {"kind": "oi", "W": 440, "H": 354, "L": 32, "R": 6, "T": 70, "B": 34, "panY": False, "anchorBottom": True},
}


def _cfg(kind):
    c = dict(_CHART_CFG[kind])
    c["pw"], c["ph"] = c["W"] - c["L"] - c["R"], c["H"] - c["T"] - c["B"]
    c["yax"] = [c["L"] + c["pw"] - 52, c["L"] + c["pw"]] if kind == "price" else [0, c["L"]]
    return c


def zoom_shell_html(kind, inst=""):
    """Har chart instance ka alag cid: inst = '-main' ya '-daily' (warna dono charts ek-dusre ko overwrite karte hain)."""
    h_ = _zoom_shell_html_base(kind)
    if inst:
        h_ = h_.replace("window.__cid = CFG.kind;", f"window.__cid = CFG.kind + {json.dumps(inst)};")
    return h_


def _zoom_shell_html_base(kind):
    """Chart ka dhancha: kabhi badalta nahi, isliye refresh par chart reload/chhota nahi hota."""
    cfg = _cfg(kind)
    cfg["dark"] = _dark()
    svgbg = "#0e1117" if cfg["dark"] else "#fff"
    W, H, L, T, pw, ph = cfg["W"], cfg["H"], cfg["L"], cfg["T"], cfg["pw"], cfg["ph"]
    ratio = W / H

    def pc(x, tot):
        return f"{x / tot * 100:.3f}%"

    ax0, ax1 = cfg["yax"]
    css = (
        "<meta charset=\"utf-8\"><style>body{margin:0;font-family:Arial,Helvetica,sans-serif;background:#fff}"
        ".sc{overflow-x:auto;padding:0}"
        ".top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:6px;padding:6px 8px 0 8px;position:sticky;top:0;z-index:20;background:#fff}"
        ".btns{display:flex;flex-wrap:wrap;gap:5px}"
        ".btns button{background:#2563eb;color:#fff;border:none;border-radius:7px;padding:6px 10px;font-size:14px;font-weight:700;cursor:pointer;line-height:1.3}"
        "#oc:fullscreen .btns button,#oc:-webkit-full-screen .btns button{padding:2px 6px;font-size:10px}"
        ".btns button.g{background:#1f2937;padding:6px 10px}"
        ".btns button{position:relative;margin-bottom:4px;border:2px solid rgba(255,255,255,.7);color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.85);"
        "box-shadow:inset 0 1px 0 rgba(255,255,255,.55),inset 0 -2px 0 rgba(0,0,0,.28),0 3px 0 rgba(0,0,0,.55),0 6px 9px rgba(0,0,0,.4);transition:transform .05s}"
        ".btns button:nth-child(7n+1):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#dc2626 !important}"
        ".btns button:nth-child(7n+2):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#ea580c !important}"
        ".btns button:nth-child(7n+3):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#16a34a !important}"
        ".btns button:nth-child(7n+4):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#0d9488 !important}"
        ".btns button:nth-child(7n+5):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#2563eb !important}"
        ".btns button:nth-child(7n+6):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#7c3aed !important}"
        ".btns button:nth-child(7n+7):is(:not([style*=background]),[style*=\"31, 41, 55\"]){background-color:#db2777 !important}"
        ".btns button::after{content:'';position:absolute;inset:0;border-radius:inherit;pointer-events:none;"
        "background:linear-gradient(180deg,rgba(255,255,255,.34) 0%,rgba(255,255,255,.05) 46%,rgba(0,0,0,.12) 52%,rgba(0,0,0,.38) 100%)}"
        ".btns button:active{opacity:1;transform:translateY(3px);"
        "box-shadow:inset 0 1px 0 rgba(255,255,255,.35),inset 0 -1px 0 rgba(0,0,0,.28),0 0 0 rgba(0,0,0,.5),0 1px 3px rgba(0,0,0,.3)}"
        "#zal{height:26px;overflow:hidden}#info{font-size:11px;color:#334155;min-height:16px;padding:4px 10px 4px 10px;line-height:1.35}#info:empty{display:none}"
        "#wait{font-size:13px;color:#6b7280;padding:14px 10px}"
        "#stage{position:relative;line-height:0;user-select:none;-webkit-user-select:none}"
        ".ov{position:absolute}"
        "#zp{touch-action:pan-y;cursor:crosshair}#za,#zt{touch-action:none}#za{cursor:ns-resize}#zt{cursor:ew-resize}"
        "#oc{background:#fff}"
        "#oc:fullscreen{overflow:auto;padding:6px}#oc:-webkit-full-screen{overflow:auto;padding:6px}"
        "#oc:fullscreen .inner,#oc:-webkit-full-screen .inner{max-width:none!important;width:100%!important;min-width:0!important}"
        "#oc:fullscreen #info,#oc:-webkit-full-screen #info,#oc:fullscreen .top>div:first-child,#oc:-webkit-full-screen .top>div:first-child{display:none!important}"
        "</style>"
    )
    hint = ""
    html = (
        f'{css}<div id="oc" class="{_wc()}"><div class="top"><div></div>'
        '<div class="btns">'
        + ('<button id="zall" class="g" title="Saare zone/levels dikhao">⤢ Sab</button>' if kind == "price" else "")
        + '<button id="zm" class="g">✋ Zoom</button>' + ('<button id="t1" class="g" title="1 minute">1m</button><button id="t5" class="g" title="5 minute">5m</button><button id="t15" class="g" title="15 minute">15m</button><button id="t60" class="g" title="1 ghanta (structure)">1H</button><button id="t1440" class="g" title="1 din (structure)">1D</button><button id="cdF" class="g" title="Bhari hui candle">Candle</button><button id="cdH" class="g" title="Hari candle khali, laal bhari">Hollow Candle</button>' if kind == "price" else "") + ('<button id="zpb" class="g" title="Option prices se expiry ki sambhavna + parivaar-wise score (vol / OI / price)">🎲 PROB</button><button id="zpg" class="g" title="प्रतिशत का खेल: पीले बॉक्स का % बढ़ रहा / घट रहा / ग़ायब, और उससे तेज़ी-मंदी का संकेत">📊 % खेल</button><button id="zgx" class="g" title="Dealer Gamma Map: Gamma Flip, Call / Put GEX Wall, aaj ki fresh deewar, acceleration zone">⚡ GEX</button><button id="zpc" class="g" title="POC Magnet: POC, Value Area (VAL-VAH), Call POC / Put POC aur POC plan ke BUY / SELL teer">🎯 POC</button><button id="zvr" class="g" title="VEER: sirf option chain (Greeks, Time Value, IV badlav, buildup, Buy/Sell qty, sambhavna). Koi indicator nahi. Sab gate pass to BUY / SELL, warna WAIT">🦁 VEER</button><button id="mP" class="g" title="Price + Zones">📈 Price</button><button id="mO" class="g" title="OI bars">📊 OI</button>' if kind == "price" else "") + '<button id="fsbtn" onclick="toggleFS()">⛶ Full Screen</button></div></div>'
        f'<div id="zal"></div><div id="info">{hint}</div><div id="wait">Chart load ho raha hai…</div>'
        '<div class="sc"><div class="inner" style="min-width:360px;max-width:none;margin:0"><div id="stage">'
        f'<svg id="svg" viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="background:{svgbg};display:block"></svg>'
        f'<div id="zp" class="ov" style="left:{pc(L, W)};top:{pc(T, H)};width:{pc(pw, W)};height:{pc(ph, H)}"></div>'
        f'<div id="za" class="ov" style="left:{pc(ax0, W)};top:{pc(T, H)};width:{pc(ax1 - ax0, W)};height:{pc(ph, H)}"></div>'
        f'<div id="zt" class="ov" style="left:{pc(L, W)};top:{pc(T + ph, H)};width:{pc(pw, W)};height:{pc(H - T - ph, H)}"></div>'
        + '</div></div></div></div>'
    )
    return DARK_CSS + html + ZOOM_JS.replace("__CFG__", json.dumps(cfg)) + FS_JS + SCROLL_JS + BLEED_JS


def detect_ob(c, mult=1.5, keep=3):
    """Order block (anumaan, pakka nahi): strong candle (body > mult x average body) ke PEHLE ki aakhri ulti candle.
    Strong upar ki candle -> bullish OB = pehli laal candle; strong neeche ki candle -> bearish OB = pehli hari candle.
    Sirf aakhri 'keep' OB."""
    c = c.reset_index(drop=True)
    o = c["open"].astype(float)
    h = c["high"].astype(float)
    l = c["low"].astype(float)
    cl = c["close"].astype(float)
    body = (cl - o).abs()
    avg = body.rolling(20, min_periods=5).mean().shift(1)
    out = []
    for i in range(len(c)):
        a = avg.iloc[i]
        if not (a == a) or a <= 0 or body.iloc[i] <= mult * a:
            continue
        want_bull = cl.iloc[i] > o.iloc[i]
        for j in range(i - 1, max(-1, i - 11), -1):
            if want_bull and cl.iloc[j] < o.iloc[j]:
                out.append(("bull", float(l.iloc[j]), float(h.iloc[j])))
                break
            if (not want_bull) and cl.iloc[j] > o.iloc[j]:
                out.append(("bear", float(l.iloc[j]), float(h.iloc[j])))
                break
    seen, uniq = set(), []
    for x in out:
        k = (x[0], round(x[1], 2), round(x[2], 2))
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq[-keep:]


def smc_items(c):
    """SMC (Price mode): BOS/CHoCH lines aur Premium/Discount zones. Simple rules, anumaan."""
    c = c.reset_index(drop=True)
    h = c["high"].astype(float).values
    l = c["low"].astype(float).values
    cl = c["close"].astype(float).values
    n = len(c)
    zones, lines = [], []
    if n < 6:
        return zones, lines
    # BOS / CHoCH: confirmed swing (2 candle dono taraf) ke toot-ne par
    trend, last_hi, last_lo, events = None, None, None, []
    for j in range(n):
        k = j - 2
        if 2 <= k < n - 2:
            if h[k] == max(h[k - 2:k + 3]):
                last_hi = float(h[k])
            if l[k] == min(l[k - 2:k + 3]):
                last_lo = float(l[k])
        if last_hi is not None and cl[j] > last_hi:
            events.append(("CHoCH" if trend == "down" else "BOS", "UP", last_hi))
            trend, last_hi = "up", None
        if last_lo is not None and cl[j] < last_lo:
            events.append(("CHoCH" if trend == "up" else "BOS", "DOWN", last_lo))
            trend, last_lo = "down", None
    for kind, d, v in events[-1:]:
        col = "#16a34a" if d == "UP" else "#dc2626"
        lines.append((f"{kind} {'↑' if d == 'UP' else '↓'}", float(v), col))
    # Premium / Discount: pichhle 50 candles ki range
    W = min(50, n)
    H, L = float(max(h[-W:])), float(min(l[-W:]))
    eq = (H + L) / 2
    zones.append({"label": "", "main": "Premium", "sec": "", "seccol": "", "secK": None, "secT": "", "short": "PREM",
                  "side": "supply", "lo": eq, "hi": H, "color": "#f87171", "alpha": 0.06})
    zones.append({"label": "", "main": "Discount", "sec": "", "seccol": "", "secK": None, "secT": "", "short": "DISC",
                  "side": "demand", "lo": L, "hi": eq, "color": "#4ade80", "alpha": 0.06})
    lines.append(("EQ", eq, "#94a3b8"))
    return zones, lines


def zone_shift_pts(pct):
    """Zone ki strength ke hisaab se shift: 85-89% par 10 point, 90% ya upar par 20 point, 85% se kam par 0."""
    if pct is None:
        return 0
    if pct >= 90:
        return 20
    if pct >= 85:
        return 10
    return 0


WEAK_SHIFT_PTS = 10          # dono weak (85% se kam) hone par shift (points)
WEAK_MODES = ["Andar (support upar, resistance neeche)", "Bahar (support neeche, resistance upar)", "Koi shift nahi"]


def apply_zone_offset(items):
    """Overlap wale support/resistance ka shift:
    - kam se kam ek strong (85%+): strong zone ka shift (85-89 -> 10, 90+ -> 20). Support neeche, resistance upar.
    - dono weak (85% se kam): sidebar ke mode ke hisaab se (Andar / Bahar / koi nahi), WEAK_SHIFT_PTS points."""
    if not items:
        return items
    mode = WEAK_MODES[0]          # automatic: dono weak hone par Andar (support upar, resistance neeche)
    sup = [it for it in items if it["key"] == "supply"]
    dem = [it for it in items if it["key"] == "demand"]
    delta = {}
    for d_ in dem:
        for s_ in sup:
            if d_["lo"] <= s_["hi"] and s_["lo"] <= d_["hi"]:
                dp = d_.get("pct")
                sp = s_.get("pct")
                d_strong = dp is not None and dp >= 85
                s_strong = sp is not None and sp >= 85
                if d_strong or s_strong:
                    if d_strong:
                        delta[id(d_)] = -zone_shift_pts(dp)
                    if s_strong:
                        delta[id(s_)] = zone_shift_pts(sp)
                elif mode.startswith("Andar"):
                    delta[id(d_)] = WEAK_SHIFT_PTS
                    delta[id(s_)] = -WEAK_SHIFT_PTS
                elif mode.startswith("Bahar"):
                    delta[id(d_)] = -WEAK_SHIFT_PTS
                    delta[id(s_)] = WEAK_SHIFT_PTS
    for it in items:
        dl = delta.get(id(it), 0)
        if dl:
            it["lo"] += dl
            it["hi"] += dl
    return items


def price_chart_data(c, spot, ana, xfmt="%H:%M", sig="", fit_all=False, show_vol=True, show_oi=True, breached=None, legacy=False, extra=None):
    items, lines = apply_zone_offset(zone_items(ana, show_vol, show_oi, breached, legacy)), level_lines(ana, spot)
    vi_z = []   # Supply 1/2 Zone aur Demand 1/2 Zone chart se hata diye
    vals = [z_[k_] for z_ in vi_z for k_ in ("lo", "hi")] + [c["low"].min(), c["high"].max()] + [v for _, v, _ in lines] + [i["lo"] for i in items] + [i["hi"] for i in items]
    flo, fhi = float(min(vals)), float(max(vals))
    fpad = (fhi - flo) * 0.04 or 5
    flo, fhi = flo - fpad, fhi + fpad                      # saare zone + levels
    vis = c.tail(90)                                       # default: aakhri 90 candles hi dikhao
    cl, ch = float(vis["low"].min()), float(vis["high"].max())
    crng = max(ch - cl, abs(float(spot)) * 0.002)
    lo, hi = cl - crng * 0.35, ch + crng * 0.35            # candles saaf dikhein
    if fit_all:
        lo, hi = flo, fhi
    rows = list(c.reset_index(drop=True).itertuples())
    ob_zones = []                                          # OB BULL / OB BEAR chart se hata diya
    smc_zones, smc_lines = ([], [])
    if legacy:
        smc_zones, smc_lines = smc_items(c)
    if extra:
        smc_zones = list(smc_zones) + list(extra.get("zones", []))
        smc_lines = list(smc_lines) + [(x["lab"], x["val"], x["color"]) for x in extra.get("lines", [])]
    return {
        "sig": sig, "n": len(rows),
        "c": [[float(r.open), float(r.high), float(r.low), float(r.close)] for r in rows],
        "labels": [f"{r.time:{xfmt}}" for r in rows],
        "tips": [f"{r.time:%d %b %H:%M}  O {r.open:.2f}  H {r.high:.2f}  L {r.low:.2f}  C {r.close:.2f}" for r in rows],
        "zones": [{"label": i["label"], "main": i.get("main", i["label"]), "sec": i.get("sec", ""), "seccol": i.get("seccol", ""),
                   "secK": i.get("secK"), "secT": i.get("secT", ""),
                   "short": i["short"], "side": i["key"], "lo": i["lo"], "hi": i["hi"], "color": i["color"], "alpha": i["alpha"], "vo": bool(i.get("volonly"))} for i in items] + vi_z + ob_zones + smc_zones,
        "lines": [{"lab": lab, "val": float(val), "color": col, "dash": "2 3" if lab.startswith("LIQ") else "5 4"} for lab, val, col in lines] + [{"lab": lab, "val": float(val), "color": col, "dash": "4 3"} for lab, val, col in smc_lines],
        "lo": lo, "hi": hi, "flo": flo, "fhi": fhi, "defA": max(0, len(rows) - 90), "defB": len(rows) + 1,
    }


def _int_tv(ltp, strike, spot, is_call):
    """(INT, TV) label pair: INT = intrinsic, TV = LTP - INT (negative ho to '—')."""
    intr = max(float(spot) - float(strike), 0.0) if is_call else max(float(strike) - float(spot), 0.0)
    tv = float(ltp) - intr
    return [f"INT {intr:.0f}", f"TV {tv:.0f}" if tv >= 0 else "TV —"]


def oi_chart_data(df, spot, n, ana, sig="", show_vol=True, show_oi=True, metric="oi"):
    d = df.sort_values("Strike").reset_index(drop=True)
    ai = int((d["Strike"] - spot).abs().idxmin())
    v = d.iloc[max(ai - n, 0): ai + n + 1].reset_index(drop=True)
    strikes = v["Strike"].astype(float).tolist()
    sstep = min([b - a for a, b in zip(strikes, strikes[1:])] or [50])
    atm = float(d.loc[ai, "Strike"])
    cc, pc_ = ("Call Vol", "Put Vol") if metric == "vol" else ("Call OI", "Put OI")
    ymax = max(float(v[cc].max()), float(v[pc_].max()), 1.0) * 1.1
    zones = [
        {"key": it["key"], "short": it.get("shortp", it["short"]), "a": it["level"], "b": it["level"], "color": it["color"], "alpha": it["alpha"]}
        for it in apply_zone_offset(zone_items(ana, show_vol, show_oi))
    ]
    lines = [
        {"lab": lab, "val": float(val), "color": col, "dash": "2 3" if lab.startswith("LIQ") else "5 4"}
        for lab, val, col in level_lines(ana, spot)
    ]
    return {
        "sig": "oi|" + sig + "|" + metric, "n": len(strikes), "mlab": "Vol" if metric == "vol" else "OI",
        "s0": strikes[0], "sstep": sstep, "atm": strikes.index(atm) if atm in strikes else -1,
        "slabels": [str(fs(s)) for s in strikes],
        "call": [float(x) for x in v[cc]], "put": [float(x) for x in v[pc_]],
        "tips": ([f'{fs(r["Strike"])}  Call Vol {fmt_vol(r["Call Vol"])}  Put Vol {fmt_vol(r["Put Vol"])}' for _, r in v.iterrows()]
                 if metric == "vol" else
                 [f'{fs(r["Strike"])}  Call OI {r["Call OI"] / 1e5:.1f}L  Put OI {r["Put OI"] / 1e5:.1f}L' for _, r in v.iterrows()]),
        "zones": zones, "lines": lines, "lo": 0.0, "hi": ymax, "defA": 0, "defB": len(strikes),
        "clab": [_int_tv(ltp, s_, spot, True) for ltp, s_ in zip(v["Call LTP"].tolist(), strikes)],
        "plab": [_int_tv(ltp, s_, spot, False) for ltp, s_ in zip(v["Put LTP"].tolist(), strikes)],
    }


def resample_candles(c, minutes):
    if minutes <= 1 or c.empty:
        return c
    o = (c.set_index("time")
          .resample(f"{minutes}min")
          .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
          .dropna().reset_index())
    return o


# ---------------- Optional: Claude AI commentary ----------------











# ---------------- Shifting: option ki intraday history (button dabane par) ----------------




# ---------------- Pressure matrix (9:17 se 3 ghante, support/resistance ke tees) ----------------
PRESS_START, PRESS_END = dt_time(9, 17), dt_time(12, 17)
PRESS_LABEL = {"STRONG": "मज़बूत (दायरा)", "UP": "⬆ बुलिश", "DOWN": "⬇ बेयरिश"}
PRESS_COL = {("STRONG", "STRONG"): 1, ("STRONG", "DOWN"): 2, ("STRONG", "UP"): 3,
             ("DOWN", "STRONG"): 4, ("UP", "STRONG"): 5, ("DOWN", "DOWN"): 6,
             ("UP", "UP"): 7, ("DOWN", "UP"): 8, ("UP", "DOWN"): 9}


def _win_metrics(view, hist, end=None):
    """Har option ke liye 9:17 se 'end' tak ka Volume, aakhri OI, aur kya OI badh raha hai (aur volume dusre half mein zyada)."""
    end = end or PRESS_END
    rows = []
    for _, r in view.iterrows():
        for side, kc in (("Call", "Call Key"), ("Put", "Put Key")):
            h = hist.get(r.get(kc))
            if h is None or h.empty:
                continue
            tm = h["time"].dt.time
            w = h[(tm >= PRESS_START) & (tm <= end)]
            if w.empty:
                continue
            half = max(len(w) // 2, 1)
            v1 = float(w["vol"].iloc[:half].sum())
            v2 = float(w["vol"].iloc[half:].sum())
            rows.append({"side": side, "strike": float(r["Strike"]), "vol": float(w["vol"].sum()),
                         "oi_last": float(w["oi"].iloc[-1]),
                         "rising": bool(float(w["oi"].iloc[-1]) > float(w["oi"].iloc[0]) and v2 >= v1)})
    return pd.DataFrame(rows)


def _zone_state(m, side, zone_k, spot, kind):
    """Shart (aapke niyam ke hisaab se):
    - Bahar wali taraf (res: zone se upar; sup: zone se neeche): Volume AUR OI dono 75%+ aur badhte hon.
    - Andar wali taraf (spot ki taraf): dono mein se ek bhi 75%+ aur badhta ho.
    res: bahar = UP (bullish), andar = DOWN (bearish). sup: bahar = DOWN (bearish), andar = UP (bullish)."""
    if m.empty or zone_k is None:
        return "STRONG", None
    x = m[m["side"] == side].copy()
    if x.empty:
        return "STRONG", None
    x["sv"] = x["vol"] / max(float(x["vol"].max()), 1.0) * 100
    x["so"] = x["oi_last"] / max(float(x["oi_last"].max()), 1.0) * 100
    if kind == "res":
        out_m = x["strike"] > zone_k
        in_m = (x["strike"] > spot) & (x["strike"] < zone_k)
        out_state, in_state = "UP", "DOWN"
    else:
        out_m = x["strike"] < zone_k
        in_m = (x["strike"] < spot) & (x["strike"] > zone_k)
        out_state, in_state = "DOWN", "UP"
    cand = x[out_m & (x["sv"] >= 75) & (x["so"] >= 75) & x["rising"]]
    if not cand.empty:
        return out_state, float(cand.sort_values("vol", ascending=False).iloc[0]["strike"])
    cand = x[in_m & ((x["sv"] >= 75) | (x["so"] >= 75)) & x["rising"]]
    if not cand.empty:
        return in_state, float(cand.sort_values("vol", ascending=False).iloc[0]["strike"])
    return "STRONG", None


def _timeline(view, hist, end_t, side, cand_k, zone_k, kind, state, spot):
    """Har minute par dekhta hai ki candidate strike ki shart poori hai ya nahi, aur us se intervals banata hai."""
    if cand_k is None or state == "STRONG":
        return None
    key_col = "Call Key" if side == "Call" else "Put Key"
    rows = []
    for _, r in view.iterrows():
        h = hist.get(r.get(key_col))
        if h is None or h.empty:
            continue
        tm = h["time"].dt.time
        w = h[(tm >= PRESS_START) & (tm <= end_t)]
        if w.empty:
            continue
        w = w.assign(strike=float(r["Strike"]))
        rows.append(w[["time", "strike", "vol", "oi"]])
    if not rows:
        return None
    allw = pd.concat(rows)
    pv = allw.pivot_table(index="time", columns="strike", values="vol", aggfunc="sum").fillna(0).sort_index().rolling(15, min_periods=1).sum()  # pichle 15 min ka volume (current pace)
    po = allw.pivot_table(index="time", columns="strike", values="oi", aggfunc="last").sort_index().ffill().bfill()
    if cand_k not in pv.columns or cand_k not in po.columns:
        return None
    sv = pv.div(pv.max(axis=1).replace(0, 1), axis=0) * 100
    so = po.div(po.max(axis=1).replace(0, 1), axis=0) * 100
    rising = po[cand_k] > po[cand_k].iloc[0]
    if kind == "res":
        outside = state == "UP"
    else:
        outside = state == "DOWN"
    if outside:
        cond = (sv[cand_k] >= 75) & (so[cand_k] >= 75) & rising
    else:
        cond = ((sv[cand_k] >= 75) | (so[cand_k] >= 75)) & rising
    cond = cond.astype(bool)
    intervals, start, prev = [], None, None
    for t, ok in cond.items():
        if ok and start is None:
            start = t
        if not ok and start is not None:
            intervals.append((start, prev))
            start = None
        prev = t
    if start is not None:
        intervals.append((start, prev))
    if not intervals:
        return {"strike": cand_k, "text": f"{cand_k:g} par shart kabhi poori nahi hui"}
    parts = [f"{a:%H:%M} se {b:%H:%M} tak poori"for a, b in intervals]
    txt = f"{cand_k:g} par: " + ", ".join(parts)
    if start is None and intervals and intervals[-1][1] != cond.index[-1]:
        txt += f"; {intervals[-1][1]:%H:%M} ke baad 75% se neeche gaya"
    elif start is not None:
        txt += "; abhi tak chal rahi hai"
    return {"strike": cand_k, "text": txt}


# Notes ke hisaab se: Resistance aur Support ka trend (volume %, pichle 30 min se) -> 9 column








# ---------------- Price backtest: zone par price kitni baar ruka (sirf candles, koi alert nahi) ----------------
def zone_backtest(c, ana, look=12):
    """Har zone ke liye: price kitni baar zone mein aaya, aur aage 'look' candles mein wo ruka (rukaa) ya toota (2 candle lagatar bahar close).
    Supply: upar se aakar zone ke andar aaye. Demand: neeche se. Ye sirf ek jhalak hai, pakka saboot nahi."""
    rows = []
    if c is None or len(c) < 3 or not ana:
        return rows
    c = c.reset_index(drop=True)
    hi_s, lo_s, cl_s = c["high"].astype(float).values, c["low"].astype(float).values, c["close"].astype(float).values
    n = len(c)
    for it in zone_items(ana):
        side, lo, hi = it["key"], float(it["lo"]), float(it["hi"])
        touches = rukaa = toota = dekha = 0
        for i in range(1, n):
            if side == "supply":
                entered = hi_s[i] >= lo and hi_s[i - 1] < lo
            else:
                entered = lo_s[i] <= hi and lo_s[i - 1] > hi
            if not entered:
                continue
            touches += 1
            out = "dekha"
            for j in range(i + 1, min(n, i + 1 + look)):
                if side == "supply":
                    if cl_s[j] < lo:
                        out = "rukaa"; break
                    if cl_s[j] > hi and j + 1 < n and cl_s[j + 1] > hi:
                        out = "toota"; break
                else:
                    if cl_s[j] > hi:
                        out = "rukaa"; break
                    if cl_s[j] < lo and j + 1 < n and cl_s[j + 1] < lo:
                        out = "toota"; break
            if out == "rukaa":
                rukaa += 1
            elif out == "toota":
                toota += 1
            else:
                dekha += 1
        pct = round(rukaa / (rukaa + toota) * 100, 1) if (rukaa + toota) else None
        rows.append({"Zone": it["label"], "Touch": touches, "Ruka": rukaa, "Toota": toota,
                     "Dekha nahi": dekha, "Ruka %": pct})
    return rows


def zone_test_table_html(rows):
    """Backtest table: light/dark dono mein padhne layak (st.dataframe light mode mein gehra dikhta tha)."""
    cols = ["Zone", "Touch", "Ruka", "Toota", "Dekha nahi", "Ruka %"]
    th = "".join(f'<th style="text-align:left;padding:6px 8px;background:#f3f4f6;color:#111;border-bottom:2px solid #d1d5db">{c}</th>' for c in cols)
    body = ""
    for r in rows:
        pct = "—" if r["Ruka %"] is None else f'{r["Ruka %"]}%'
        cells = [r["Zone"], r["Touch"], r["Ruka"], r["Toota"], r["Dekha nahi"], pct]
        body += "<tr>" + "".join(
            f'<td style="padding:6px 8px;color:#111;background:#ffffff;border-bottom:1px solid #e5e7eb">{c}</td>' for c in cells) + "</tr>"
    return ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px">'
            f'<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')


# ---------------- Volume matrix (Volume + Zone wale notes ke hisaab se, sirf Volume, koi OI nahi) ----------------
WTT, WTB = "Weak towards top (WTT)", "Weak towards bottom (WTB)"








# ---------------- Candles (price chart ke liye) ----------------
EMPTY_ANA = {"hist": True, "zone_sets": {"vol": {"supply": [], "demand": []}, "oi": {"supply": [], "demand": []}},
             "liq": [], "max_pain": None, "zone_width": 15, "step": 50}


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_candles_for_day(inst_key, day):
    """Ek trading din ke 1-minute candles (Upstox historical-candle)."""
    key = enc(inst_key)
    d = day.strftime("%Y-%m-%d")
    try:
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/{key}/1minute/{d}/{d}", headers=HEADERS, timeout=20).json()
        cs = (r.get("data") or {}).get("candles") or []
        if not cs:
            return pd.DataFrame(), "none", f"{d} ka candle data khali aaya"
        c = pd.DataFrame(cs).iloc[:, :6]
        c.columns = ["time", "open", "high", "low", "close", "volume"]
        c["time"] = pd.to_datetime(c["time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        return c.sort_values("time").reset_index(drop=True), "intraday", ""
    except Exception as e:
        return pd.DataFrame(), "error", str(e)[:150]


@st.cache_data(ttl=3, show_spinner=False)
def fetch_candles(inst_key):
    key = enc(inst_key)

    def parse(data):
        cs = (data.get("data") or {}).get("candles") or []
        if not cs:
            return pd.DataFrame()
        c = pd.DataFrame(cs).iloc[:, :6]
        c.columns = ["time", "open", "high", "low", "close", "volume"]
        c["time"] = pd.to_datetime(c["time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        return c.sort_values("time").reset_index(drop=True)

    def why(r):
        try:
            e = r.get("errors") or []
            if e:
                return str(e[0].get("message") or e[0])[:200]
            return str(r.get("message") or r.get("status") or "khali jawab")[:200]
        except Exception:
            return str(r)[:200]

    err = ""
    try:
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/intraday/{key}/1minute", headers=HEADERS, timeout=20).json()
        c = parse(r)
        if not c.empty:
            return c, "intraday", ""
        err = "Intraday: " + why(r)
        to, frm = today_ist(), today_ist() - timedelta(days=7)
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/{key}/30minute/{to}/{frm}", headers=HEADERS, timeout=20).json()
        c = parse(r)
        if not c.empty:
            return c, "history", ""
        return pd.DataFrame(), "none", err + " | History: " + why(r)
    except Exception as e:
        return pd.DataFrame(), "error", f"{err} {e}".strip()


def current_shift():
    sh = st.session_state.get("shift")
    if sh and sh.get("inst") == inst_name and sh.get("exp") == expiry_date and not sh.get("error"):
        return sh
    return None


def pdf_sr_side(d, ref, atm, win, side):
    """LTP Calculator PDF ke niyam (bhag 3, 4, 6, 7):
    - Imaginary Line ka joda (ref ke neeche / upar wali strike) se OTM ki taraf chalo (Call: upar, Put: neeche).
    - Volume-max aur OI-max, jo pehle mile wahi Resistance / Support. Dono ek strike par ho to Vol+OI.
    - Peela box = apne column ki dusri sabse badi value, tabhi jab wo sabse badi ke 75% se zyada ho.
    - Status Strong / WTT / WTB: Case A (ek factor) aur Case B (dono factor) ki shartein.
    side = "supply" (Resistance, Call) ya "demand" (Support, Put). Wapas dict ya None."""
    res = side == "supply"
    ks = sorted(float(x) for x in d["Strike"].unique() if abs(float(x) - atm) <= win + 1e-9)
    if len(ks) < 2:
        return None
    below, above = [k for k in ks if k < ref], [k for k in ks if k > ref]
    lo_k = below[-1] if below else ks[0]
    hi_k = above[0] if above else ks[-1]
    seq = [k for k in ks if k >= lo_k] if res else [k for k in reversed(ks) if k <= hi_k]
    if not seq:
        return None
    pre = "Call" if res else "Put"
    rows = {float(a): b for a, b in zip(d["Strike"], d.to_dict("records"))}
    col = lambda c: [(k, float(rows[k][f"{pre} {c}"])) for k in seq if k in rows]
    vi, oi = col("Vol"), col("OI")
    if not vi or not oi:
        return None

    def first_max(items):
        best = None
        for k_, v_ in items:
            if best is None or v_ > best[1]:
                best = (k_, v_)
        return best

    def yellow(items, top, name):
        if top[1] <= 0:
            return None, 0.0
        # PDF: column ka doosra sabse bada (ITM strike bhi ginte). Sabse bade se upar wali ITM value search ke bahar hai.
        rest = [(k_, float(rows[k_][f"{pre} {name}"])) for k_ in ks if k_ != top[0] and k_ in rows]
        rest = [x for x in rest if x[1] <= top[1]]
        if not rest:
            return None, 0.0
        k2, v2 = max(rest, key=lambda x: x[1])
        pc = v2 / top[1] * 100
        return (k2 if pc > 75 else None), pc

    tv, to = first_max(vi), first_max(oi)
    if tv[1] <= 0 and to[1] <= 0:
        return None
    k = next(x for x in seq if x == tv[0] or x == to[0])
    hit_v, hit_o = (k == tv[0]), (k == to[0])
    yv, pv = yellow(vi, tv, "Vol")
    yo, po = yellow(oi, to, "OI")
    toward = (lambda y: y < k) if res else (lambda y: y > k)      # line ki taraf = Resistance ke liye neeche, Support ke liye upar
    wt, wa = ("B", "T") if res else ("T", "B")                    # line ki taraf: Resistance WTB / Support WTT
    st_of = lambda y: "S" if y is None else (wt if toward(y) else wa)
    if hit_v and hit_o:                                           # Case B
        sv, so = st_of(yv), st_of(yo)
        if wt in (sv, so):
            status, y, p = wt, (yv if sv == wt else yo), (pv if sv == wt else po)
        elif sv == so == wa:
            status, y, p = wa, (yv if pv >= po else yo), max(pv, po)
        else:
            status, y, p = "S", None, max(pv, po)
        basis = "Vol+OI"
    else:                                                         # Case A
        (dy, dp_), (oy, _op) = ((yv, pv), (yo, po)) if hit_v else ((yo, po), (yv, pv))
        sd = st_of(dy)
        if sd == wt:
            status, y, p = wt, dy, dp_
        elif oy is not None and toward(oy):                       # dusra factor line ki taraf paar kar gaya
            status, y, p = wt, oy, _op
        else:
            status, y, p = sd, dy, dp_
        basis = "Vol" if hit_v else "OI"
    return {"k": k, "status": status, "y": y, "ypct": float(p), "basis": basis, "hit_v": hit_v, "hit_o": hit_o,
            "cols": {"Vol": {"top": tv[0], "max": tv[1], "yellow": yv}, "OI": {"top": to[0], "max": to[1], "yellow": yo}}}


def pdf_track(side, r):
    """Prtishat ka khel (Game of Percentage): pichhle refresh se tulna karke chalan batata hai.
    - Pila box wala % badh raha / ghat raha / box ghayab.
    - Status hamesha PDF bhag 7 se aata hai; yahan use badla nahi jata."""
    key = f"pg_{inst_name}_{expiry_date}_{side}"
    s0 = st.session_state.get(key) or {}
    k, y, pct, status = r["k"], r["y"], r["ypct"], r["status"]
    trend, last, vanish, shift = s0.get("trend"), s0.get("pct"), s0.get("vanish"), s0.get("shift")
    if s0 and not st.session_state.get("_is_past"):
        if float(s0["k"]) != float(k):                           # level khisak gaya
            trend, last, vanish = None, (pct if y is not None else None), None
            shift = f"{fs(s0['k'])} → {fs(k)}"
        else:
            same_box = y is not None and s0.get("y") is not None and float(y) == float(s0["y"])
            if same_box and last is not None:
                if pct > last + 0.05:
                    trend, last = "up", pct
                elif pct < last - 0.05:
                    trend, last = "down", pct
            elif y is None and s0.get("y") is not None:
                trend, vanish = None, s0.get("status")           # box ghayab
            elif y is not None:
                trend, vanish, last = None, None, pct            # naya box
    elif y is not None:
        last = pct
    st.session_state[key] = {"k": k, "y": y, "pct": last, "status": status, "trend": trend,
                             "vanish": vanish, "shift": shift}
    return dict(r, trend=trend, vanish=(vanish if y is None else None), shift=shift)


def pg_read(r):
    """Chalan + status -> (text, 'bull' / 'bear' / None). PDF / course ki talika: WTB badhe = mandi, WTT badhe = tezi."""
    stt, tr, van = r["status"], r.get("trend"), r.get("vanish")
    if stt in ("B", "T"):
        w = "WTB" if stt == "B" else "WTT"
        bull_if_up = stt == "T"
        if tr == "up":
            return f"{w} {r['ypct']:.0f}% ▲ बढ़ रहा → " + ("तेज़ी" if bull_if_up else "मंदी"), ("bull" if bull_if_up else "bear")
        if tr == "down":
            return f"{w} {r['ypct']:.0f}% ▼ घट रहा → " + ("मंदी" if bull_if_up else "तेज़ी"), ("bear" if bull_if_up else "bull")
        return f"{w} {r['ypct']:.0f}% (चलन का इंतज़ार)", None
    if van == "B":
        return "WTB ग़ायब → तेज़ी का दबाव (EOR+1)", "bull"
    if van == "T":
        return "WTT ग़ायब → मंदी का दबाव (EOS-1)", "bear"
    return "Strong", None


def pg_chart_zones(step):
    """Chart ke '% खेल' button ke liye: support / resistance ki line + pila box + chalan."""
    p = st.session_state.get("pdf_sr")
    if not p:
        return None, ""
    zs, bits = [], []
    h = step * 0.06
    for key, sup in (("demand", True), ("supply", False)):
        r = p.get(key)
        if not r:
            continue
        txt, _dr = pg_read(r)
        word = "सपोर्ट" if sup else "रेजिस्टेंस"
        lab = f"{word} {fs(r['k'])} [{r['basis']}] · {txt}"
        if r.get("shift"):
            lab += f" · शिफ्ट {r['shift']}"
        zs.append({"sup": sup, "full": (r["k"] - h, r["k"] + h), "name": word, "lab": lab, "color": "#15803d" if sup else "#b91c1c"})
        if r.get("y") is not None:
            zs.append({"sup": sup, "full": (r["y"] - h, r["y"] + h), "name": "पीला", "lab": f"🟨 पीला बॉक्स {fs(r['y'])} · {r['ypct']:.0f}%", "color": "#ca8a04"})
        bits.append(f"{word}: {txt}")
    return zs, "📊 प्रतिशत का खेल · " + " | ".join(bits)


def pdf_sr_tag(r):
    """Support / Resistance wali strike par: [Vol/OI], aur level mazboot ho to Strong.
    WTT / WTB yahan nahi; wo pdf_move_tags se peele box wali strike par dikhta hai."""
    return ""      # [Vol] / [OI] aur "· Strong" ab strike par nahi dikhte


def pdf_move_tags(pdf):
    """{peele box wali strike: [tag]} : WTT / WTB aur dusre sabse bade ka %."""
    out = {}
    return out     # "रेजिस्टेंस ⬇ WTB 83%" wali patti ab strike ke neeche nahi dikhti
    for side, word, cls in (("supply", "रेजिस्टेंस", "rm"), ("demand", "सपोर्ट", "sm")):
        r = (pdf or {}).get(side)
        if not r or r["status"] == "S" or r.get("y") is None:
            continue
        ar = {"up": " ▲", "down": " ▼"}.get(r.get("trend"), "")
        st_ = "⬆ WTT" if r["status"] == "T" else "⬇ WTB"
        out.setdefault(float(r["y"]), []).append(f'<div class="cz {cls}">{word} {st_} {r["ypct"]:.0f}%{ar}</div>')
    return out


def pdf_line_txt():
    """Imaginary Line (SPOT wali patti) par: support / resistance ki sthiti aur dusre sabse bade ka %."""
    p = st.session_state.get("pdf_sr")
    if not p:
        return ""
    bits = []
    for key, lab in (("demand", "सपोर्ट"), ("supply", "रेजिस्टेंस")):
        r = p.get(key)
        if r:
            bits.append(f"{lab} {fs(r['k'])} " + ("Strong" if r["status"] == "S" else ("⬆WTT" if r["status"] == "T" else "⬇WTB")) + f" ({r['ypct']:.0f}%)" + {"up": "▲", "down": "▼"}.get(r.get("trend"), ""))
    return " | ".join(bits)


def pdf_state_override(sup, res):
    """zone_marks ne jo PDF wale Support / Resistance nikale, wahi (status, peela strike) COA ko do."""
    p = st.session_state.get("pdf_sr")
    if not pdf_sr_on or not p or p.get("inst") != inst_name or p.get("exp") != expiry_date:
        return None
    a, b = p.get("demand"), p.get("supply")
    if not a or not b or float(a["k"]) != float(sup) or float(b["k"]) != float(res):
        return None
    return a, b


def zone_marks(ana, df, spot, levels_out=None):
    """Option chain ke labels (dono side ek hi strike par ho to cell mein 3 hisse):
    - Zone 1: SUPPORT - WTT (support) / RESISTANCE - WTB (resistance).
    - Baaki (75% rule): S / R, numbering 1,2.. (ek ho to bina number).
    - Ek hi strike par support aur resistance dono ho:  upar resistance (laal), beech strike, neeche support (hara).
    Pressure matrix chalaya ho to zone 1 ke label mein uska state bhi."""
    st_txt = {"STRONG": "मज़बूत", "UP": "बुलिश", "DOWN": "बेयरिश"}
    pr = st.session_state.get("pressure") or {}
    same = bool(pr) and pr.get("inst") == inst_name and pr.get("exp") == expiry_date and not pr.get("error")
    st.session_state["pdf_sr"] = None
    pdf_store = {}
    vs = (ana or {}).get("zone_sets", {}).get("vol", {}) if ana else {}
    if df is None or df.empty or not vs:
        return {}
    d = df.sort_values("Strike").reset_index(drop=True)
    atm = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])
    mx = {c: max(float(d[c].max()), 1.0) for c in ("Call Vol", "Call OI", "Put Vol", "Put OI")}

    def pcts(row, side):
        return (float(row[f"{side} Vol"]) / mx[f"{side} Vol"] * 100, float(row[f"{side} OI"]) / mx[f"{side} OI"] * 100)

    def ok_2(row, side, inner):
        pv, po = pcts(row, side)
        return (max(pv, po) >= 75) if inner else (pv >= 75 and po >= 75)

    sup_map, res_map = {}, {}                                    # strike -> (label, bg)
    sr_tag = {}
    if pdf_sr_on:
        st.caption(f"📘 LTP Calculator tareeka · Imaginary Line = CMP {float(spot):,.2f} · "
                   "🟦 sabse zyada Volume · 🟩 Put max OI · 🩷 Call max OI · 🟨 doosra (75%+) · ⚫ gol % = 100% · 🟣 gol % = 75% se upar · gehra gulabi / hara = ITM")

    def numbered(entries, letter, word, bg, extra_zone1, target):
        z1 = [e for e in entries if e[3]]
        others = sorted([e for e in entries if not e[3]], key=lambda e: e[0])
        for _, k, tag, _ in z1:
            # Reversal (EOS / EOR) ab option chain table mein har strike par build_table_body se aata hai
            target[fs(k)] = (word + sr_tag.get(word, "") + extra_zone1, bg)                 # zone 1: SUPPORT / RESISTANCE
        # 75% wale extra strikes option chain mein nahi dikhte: sirf zone 1 (SUPPORT / RESISTANCE)

    def _rec_lv(side, val):
        if levels_out is not None:
            levels_out[side] = val
        return val

    def pick_z1(side):
        """Zone 1 = Volume wala ya OI wala zone, jo bhi samne (strike par) zyada % ka ho."""
        cols = "Put" if side == "demand" else "Call"
        if pdf_sr_on:      # LTP Calculator PDF ke niyam: line se OTM ki taraf, Vol / OI ka pehla max (pdf_sr_side)
            r_ = pdf_sr_side(table_view(d, spot), float(spot), atm, float("inf"), side)
            if r_ is None:
                return _rec_lv(side, None)
            r_ = pdf_track(side, r_)
            pdf_store[side] = r_
            sr_tag["SUPPORT" if side == "demand" else "RESISTANCE"] = pdf_sr_tag(r_)
            return _rec_lv(side, r_["k"])
        opts = []
        for basis in ("vol", "oi"):
            zl = (ana or {}).get("zone_sets", {}).get(basis, {}).get(side) or []
            if zl:
                k = float(zl[0]["primary"]["strike"])
                rows_k = d[d["Strike"] == k]
                if not rows_k.empty:
                    pv, po = pcts(rows_k.iloc[0], cols)
                    opts.append((round(max(pv, po), 6), -abs(k - spot), k))   # tie par market ke sabse paas wala
        # Sirf option chain mein dikhne wale strike (ATM ke dono taraf TABLE_STRIKES) se hi Support/Resistance
        _stp = float(pd.Series(sorted(d["Strike"].astype(float).unique())).diff().dropna().min() or 50.0)
        _win = TABLE_STRIKES * _stp
        opts = [o for o in opts if abs(o[2] - atm) <= _win]
        if not opts:                                              # zone chain ke bahar ho to chain ki sabse mazboot strike
            _sd = d[(d["Strike"] >= atm) & (d["Strike"] <= atm + _win)] if side == "supply" else d[(d["Strike"] <= atm) & (d["Strike"] >= atm - _win)]
            for _, _r in _sd.iterrows():
                opts.append((round(max(pcts(_r, cols)), 6), -abs(float(_r["Strike"]) - spot), float(_r["Strike"])))
        if not opts:
            return _rec_lv(side, None)
        # Tikne wala rule (WTT/WTB): pichla level tab tak wahi rahe, jab tak apni side ke kisi dusre
        # strike (upar ya neeche) par 75%+ na ho jaye. Tab hi level khiskega. Market level paar kar jaye to naya chuno.
        _key = f"sticky_{inst_name}_{expiry_date}_{side}"
        _prev = st.session_state.get(_key)
        if _prev is not None and abs(float(_prev) - atm) <= _win and ((side == "supply" and _prev >= atm) or (side == "demand" and _prev <= atm)):
            _pr = d[d["Strike"] == _prev]
            if not _pr.empty:
                _prev_p = max(pcts(_pr.iloc[0], cols))
                _ahead = d[(d["Strike"] != _prev) & (d["Strike"] >= atm) & (d["Strike"] <= atm + _win)] if side == "supply" \
                    else d[(d["Strike"] != _prev) & (d["Strike"] <= atm) & (d["Strike"] >= atm - _win)]
                _mv = []
                for _, _r in _ahead.iterrows():
                    _pv, _po = pcts(_r, cols)
                    if max(_pv, _po) >= 75 and max(_pv, _po) > _prev_p:     # sirf tab khiske jab naya strike pichhle se zyada mazboot ho (jhoola band)
                        _mv.append((max(_pv, _po), -abs(float(_r["Strike"]) - float(_prev)), float(_r["Strike"])))
                _new = max(_mv)[2] if _mv else float(_prev)
                if _new != float(_prev):
                    st.session_state[_key + "_old"] = float(_prev)
                st.session_state[_key] = _new
                return _rec_lv(side, _new)
        # Pehle market ke bilkul paas (3 strike ke andar) ka dekho: wahan 75%+ ho to wahi lo, door ka OI nahi
        near_o = [o for o in opts if abs(o[2] - atm) <= 3 * _stp]
        _pick = max(near_o)[2] if (near_o and max(o[0] for o in near_o) >= 75) else max(opts)[2]
        if _prev is not None and float(_pick) != float(_prev):
            st.session_state[_key + "_old"] = float(_prev)
        st.session_state[_key] = float(_pick)
        return _rec_lv(side, _pick)

    s1 = pick_z1("demand")
    if s1 is not None:
        entries = [(abs(s1 - atm), s1, "WTT", True)]
        for _, r in d.iterrows():
            k = float(r["Strike"])
            if k == s1 or k > atm:
                continue
            if k > s1:
                if ok_2(r, "Put", True):
                    entries.append((abs(k - atm), k, "WTT", False))
            else:
                if ok_2(r, "Put", False):
                    entries.append((abs(k - atm), k, "WTB", False))
        extra = f" · {st_txt.get(pr['support']['state'], '')}" if same else ""
        numbered(entries, "S", "SUPPORT", "#15803d", extra, sup_map)

    r1 = pick_z1("supply")
    if r1 is not None:
        entries = [(abs(r1 - atm), r1, "WTB", True)]
        for _, r in d.iterrows():
            k = float(r["Strike"])
            if k == r1 or k < atm:
                continue
            if k < r1:
                if ok_2(r, "Call", True):
                    entries.append((abs(k - atm), k, "WTB", False))
            else:
                if ok_2(r, "Call", False):
                    entries.append((abs(k - atm), k, "WTT", False))
        extra = f" · {st_txt.get(pr['resistance']['state'], '')}" if same else ""
        numbered(entries, "R", "RESISTANCE", "#b91c1c", extra, res_map)

    if pdf_sr_on:
        st.session_state["pdf_sr"] = {"inst": inst_name, "exp": expiry_date,
                                      "demand": pdf_store.get("demand"), "supply": pdf_store.get("supply")}
    m = {}
    for key in set(sup_map) | set(res_map):
        sup = sup_map.get(key)
        res = res_map.get(key)
        if sup and res:
            m[key] = {"dual": [(f"🔴 {res[0]}", "#b91c1c"), (f"🟢 {sup[0]}", "#15803d")], "fg": "#ffffff", "numfg": "#ffffff", "txt": ""}
        else:
            lab, bg = sup or res
            icon = "🟢" if bg == "#15803d" else "🔴"
            m[key] = {"bg": bg, "fg": "#ffffff", "numfg": "#ffffff", "txt": f"{icon} {lab}"}
    return m


# ---------------- COA 1.0: 9 scenario + 4 Magical Lines + Golden Rules + Risk (LTP Calculator playbook) ----------------
COA_TILT = 50      # dusre strike par itna % ho to dabav (WTT/WTB) maano; 75%+ = shift pakka
COA_NAMES = {1: ("आदर्श स्थिति", "#475569"), 2: ("तेज़ी (Bullish)", "#0369a1"), 3: ("मंदी (Bearish)", "#b45309"),
             4: ("तेज़ी (Bullish)", "#0369a1"), 5: ("मंदी (Bearish)", "#b45309"), 6: ("Bull Run (बहुत तेज़ी)", "#15803d"),
             7: ("Blood Bath (बहुत मंदी)", "#b91c1c"), 8: ("ट्रेड योग्य नहीं, इंतज़ार", "#475569"), 9: ("ट्रेड योग्य नहीं, इंतज़ार", "#7c3aed")}
PDF_NO = {1: "1.1", 2: "1.3", 3: "1.2", 4: "1.5", 5: "1.4", 6: "1.7", 7: "1.6", 8: "1.9", 9: "1.8"}    # andar ka number -> PDF ka COA number
COA_PLAN = {1: "Dono Strong: Bottom EOS se Call (CE) / Futures kharido, Top EOR se Put (PE) / Futures becho.",
            2: "Support Strong, Resistance WTT (tezi): Bottom EOS se kharido. Top WTT-1 ke diversion se.",
            3: "Support Strong, Resistance WTB (mandi): Top EOR se becho. Bottom EOS-1 ke diversion se (support tootne ka dabav).",
            4: "Support WTT, Resistance Strong (tezi): Bottom EOS se kharido. Top EOR+1 ke diversion se.",
            5: "Support WTB, Resistance Strong (mandi): Top EOR se becho. Bottom WTB+1 ke diversion se.",
            6: "Bull Run: dono taraf tezi ka dabav. Upar koi Top nahi, mandi wala (bearish) trade na lein. Bottom EOS se kharido.",
            7: "Blood Bath: dono taraf mandi ka dabav. Neeche koi Bottom nahi, tezi wala (bullish) trade na lein. Top EOR se becho.",
            8: "Support WTT aur Resistance WTB: trade yogya nahi, wait karein jab tak ek Strong na ho.",
            9: "Support WTB aur Resistance WTT: trade yogya nahi, wait karein jab tak ek Strong na ho."}
COA_TABLE = {("S", "S"): 1, ("S", "T"): 2, ("S", "B"): 3, ("T", "S"): 4, ("B", "S"): 5, ("T", "T"): 6, ("B", "B"): 7, ("T", "B"): 8, ("B", "T"): 9}   # Chart of Accuracy: WTT = dusra strike UPAR, WTB = dusra strike NEECHE
PDF_TOPBOT = {1: ("EOR", "EOS"), 2: ("WTT-1", "EOS"), 3: ("EOR", "EOS-1"), 4: ("EOR+1", "EOS"),
              5: ("EOR", "WTB+1"), 6: (None, "EOS"), 7: ("EOR", None)}     # PDF bhag 10.3: (Top, Bottom). 8 / 9 = wait
# (support state, resistance state): S = Strong, T = WTT (upar ki taraf), B = WTB (neeche ki taraf)


SHOW_COA_BOX = False   # True karo to COA 1.0 ka poora box (Magical Lines, Trade plan, rules) phir dikhega
COA_CONFIRM = 3    # naya Support/Resistance itne refresh lagatar aaye tabhi COA scenario badlega


def coa_steady_levels(lv):
    """Support/Resistance har refresh par do strike ke beech jhool sakta hai (jaise 26000 <-> 27500, dono 100%).
    Isse COA scenario 7 <-> 8 palatta tha aur poora box hilta tha. Naya level COA_CONFIRM baar lagatar aaye tabhi maano."""
    key = f"coa_steady_{inst_name}_{expiry_date}"
    new = (lv.get("demand"), lv.get("supply"))
    stt = st.session_state.get(key)
    if not stt or None in stt["cur"]:
        st.session_state[key] = {"cur": new, "cand": None, "cnt": 0}
        return dict(lv)
    if new == stt["cur"]:
        stt["cand"], stt["cnt"] = None, 0
    elif new == stt["cand"]:
        stt["cnt"] += 1
        if stt["cnt"] >= COA_CONFIRM:
            stt["cur"], stt["cand"], stt["cnt"] = new, None, 0
    else:
        stt["cand"], stt["cnt"] = new, 1
    out = dict(lv)
    out["demand"], out["supply"] = stt["cur"]
    return out


EREV_UNWIND_MIN = 5      # unwinding itne minute ke andar napi jaati hai
EREV_UNWIND_PCT = 1.0    # itne % ya zyada OI ghate to "tez unwinding"


def erev_touch_count(c, level, step):
    """1-min candles mein price ne level ko kitni alag-alag baar chhua.
    Door (strike gap ka 30%) gaye bina wapas aana naya touch nahi ginte."""
    tol, away = step * 0.1, step * 0.3
    n, armed = 0, True
    for hi, lo in zip(c["high"].astype(float), c["low"].astype(float)):
        if armed and lo - tol <= level <= hi + tol:
            n, armed = n + 1, False
        elif not armed and (lo > level + away or hi < level - away):
            armed = True
    return n


def erev_day_candles():
    try:
        if chart_day != today_ist():
            c = fetch_candles_for_day(inst_key, chart_day)[0]
            return c[c["time"].dt.time <= cur_past_t()] if not c.empty else c
        c, src, _ = fetch_candles(inst_key)
        if c.empty or src != "intraday":
            return pd.DataFrame()
        return c[c["time"].dt.date == pd.Timestamp.now(tz="Asia/Kolkata").date()]
    except Exception:
        return pd.DataFrame()


def erev_unwinding(strike, side, oi):
    """Pichhle kuch minute mein is strike ka OI kitne % badla. None = abhi data jama ho raha hai."""
    key = f"erev_oi_{inst_name}_{expiry_date}_{side}_{strike}"
    now = time.time()
    hist = [x for x in st.session_state.get(key, []) if now - x[0] <= EREV_UNWIND_MIN * 60]
    hist.append((now, float(oi)))
    st.session_state[key] = hist
    if now - hist[0][0] < 120 or hist[0][1] <= 0:
        return None
    return (hist[-1][1] - hist[0][1]) / hist[0][1] * 100


def erev_checks(d, spot, step, sup, res, eos, eor):
    """E-Reversal guide ke 3 niyam: unwinding, first touch, agli strike ka OI badlav filter.
    Wapas: {"EOS": [(naam, ok, text), ...], "EOR": [...]}  ok = True / False / None (pata nahi)."""
    ist = pd.Timestamp.now(tz="Asia/Kolkata")
    past = chart_day != today_ist()
    market = ist.weekday() < 5 and dt_time(9, 15) <= ist.time() <= dt_time(15, 30)
    candles = erev_day_candles()
    out = {}
    for nm, level, main, nxt, side in (("EOS", eos, sup, sup - step, "Put"), ("EOR", eor, res, res + step, "Call")):
        m, x = d[d["Strike"] == main], d[d["Strike"] == nxt]
        checks = []
        # 1) Unwinding
        if past or not market or m.empty:
            checks.append(("Unwinding", None, "sirf live bazaar mein"))
        else:
            ch = erev_unwinding(main, side, m.iloc[0][f"{side} OI"])
            if ch is None:
                checks.append(("Unwinding", None, "data jama ho raha hai (2 min)"))
            elif ch <= -EREV_UNWIND_PCT:
                checks.append(("Unwinding", False, f"{side} unwinding tez ({ch:+.1f}% OI)"))
            else:
                checks.append(("Unwinding", True, f"{side} unwinding tez nahi ({ch:+.1f}% OI)"))
        # 2) First touch
        if candles.empty:
            checks.append(("Touch", None, "aaj ke candle nahi mile"))
        else:
            n = erev_touch_count(candles, level, step)
            here = abs(spot - level) <= step * 0.1
            if n == 0:
                checks.append(("Touch", True, "abhi tak chhua nahi"))
            elif n == 1 and here:
                checks.append(("Touch", True, "pehla touch"))
            else:
                checks.append(("Touch", False, f"{n} baar chhu chuka, level kamzor"))
        # 3) Delta OI filter
        if m.empty or x.empty:
            checks.append(("OI filter", None, "agli strike ka data nahi"))
        else:
            a, b = float(x.iloc[0][f"{side} OI Chg"]), float(m.iloc[0][f"{side} OI Chg"])
            checks.append(("OI filter", a < b, f"{fs(nxt)} ka {side} OI badlav {fs(main)} se {'kam' if a < b else 'kam nahi'}"))
        out[nm] = checks
    return out


def erev_badge(chk):
    """Upar wale Scenario badge ke neeche chhoti do line: EOS aur EOR ki teeno jaanch."""
    mark = {True: "✅", False: "⚠️", None: "⏳"}
    short = {"Unwinding": "Unwind", "Touch": "Touch", "OI filter": "ΔOI"}
    rows = []
    for nm, checks in chk.items():
        tip = " | ".join(t for _, _, t in checks).replace("'", "")
        rows.append(f"<span title='{tip}' style='white-space:nowrap'><b>{nm}</b> "
                    + " · ".join(f"{short[k]}{mark[ok]}" for k, ok, _ in checks) + "</span>")
    return "<br>" + "<br>".join(rows)


def coa_pdf_plans(d, step, spot, sup, res, ss, sk, rs, rk):
    """PDF bhag 10.3 (COA 1.0) ke hisaab se BUY / SELL plan.
    #1 = table ka Top / Bottom (SELL / BUY). #2 = agar wo level toote to agle strike ka diversion (PDF 10.4: pehli hit sabse safe).
    Entry = magical line (Call: strike + LTP, Put: strike - LTP), Exit = agle strike ka diversion, Target = saamne ki line."""
    n = COA_TABLE[(ss, rs)]
    nm, ncol = COA_NAMES[n]
    sn = {"S": "Strong", "T": "WTT ⬆", "B": "WTB ⬇"}
    head = (f"COA {PDF_NO[n]}", f"{nm} · S {sn[ss]} / R {sn[rs]}", ncol)

    def ltp(k, c):
        r = d[d["Strike"] == k]
        try:
            return float(r.iloc[0][c]) if not r.empty else 0.0
        except Exception:
            return 0.0

    dp = lambda k: float(k) - ltp(k, "Put LTP")
    dc = lambda k: float(k) + ltp(k, "Call LTP")

    def na(why):
        return dict({"na": True, "note": "#1", "tag": "#1", "why": why}, alt={"na": True, "note": "#2", "tag": "#2", "why": why})

    tb = PDF_TOPBOT.get(n)
    if tb is None:
        return {"BUY": na("इंतज़ार करें"), "SELL": na("इंतज़ार करें"), "_scn": head}

    def strike_of(tok, bottom):
        off, core = 0, tok
        if tok.endswith("+1"):
            off, core = 1, tok[:-2]
        elif tok.endswith("-1"):
            off, core = -1, tok[:-2]
        base = sup if core == "EOS" else res if core == "EOR" else (sk if bottom else rk)
        return None if base is None else float(base) + off * step

    def mk(ent, sl, tg, tag):
        return {"ent": ent, "sl": sl, "tg": [tg], "rr": abs(tg - ent) / max(abs(ent - sl), 1e-9), "wait": abs(spot - ent), "note": tag, "tag": tag}

    def build(tok, bottom):
        k = strike_of(tok, bottom) if tok else None
        if k is None:
            return na("इस स्थिति में नहीं")
        f, sg = (dp, -1) if bottom else (dc, 1)
        far = lambda e, v: min(v, e - 0.3 * step) if bottom else max(v, e + 0.3 * step)
        ent = f(k)
        sl = far(ent, f(k + sg * step))
        tg = dc(res) if bottom else dp(sup)
        if (bottom and tg <= ent + 0.5 * step) or (not bottom and tg >= ent - 0.5 * step):
            tg = ent - sg * 2 * step
        p1 = mk(ent, sl, tg, f"#1 {tok}")
        k2 = k + sg * step                                   # level toota to agla strike ka diversion
        ent2 = f(k2)
        sl2 = far(ent2, f(k2 + sg * step))
        tg2 = ent
        if (bottom and tg2 <= ent2 + 0.5 * step) or (not bottom and tg2 >= ent2 - 0.5 * step):
            tg2 = ent2 - sg * 2 * step
        return dict(p1, alt=mk(ent2, sl2, tg2, "#2 ब्रेक"))

    return {"BUY": build(tb[1], True), "SELL": build(tb[0], False), "_scn": head}


def coa_scenario_plans(df, spot, sup, res):
    """Chart of Accuracy (9 scenario) ki table se BUY / SELL plan: Safe Bottom, Risky Bottom, Safe Top, Risky Top.
    Entry = scenario wala level (EOS / EOR / WTT / WTB, +-1 strike). Exit = agla strike wala level. Target = saamne ki line (EOR / EOS).
    Table mein laal (khali) cell = us scenario mein us jagah trade nahi."""
    if df is None or df.empty or sup is None or res is None:
        return None
    d = df.sort_values("Strike").reset_index(drop=True)
    ks = sorted(d["Strike"].astype(float).unique())
    step = float(pd.Series(ks).diff().dropna().min() or 50.0)
    atm = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])
    mx = {c: max(float(d[c].max()), 1.0) for c in ("Call Vol", "Call OI", "Put Vol", "Put OI")}

    def pct(k, side):
        r = d[d["Strike"] == k]
        if r.empty:
            return 0.0
        r = r.iloc[0]
        return max(float(r[f"{side} Vol"]) / mx[f"{side} Vol"], float(r[f"{side} OI"]) / mx[f"{side} OI"]) * 100

    def state(level, side):
        best = None
        for k in ks:
            if abs(k - atm) > TABLE_STRIKES * step:
                continue
            if k == level or (side == "Call" and k < atm) or (side == "Put" and k > atm):
                continue
            p = pct(k, side)
            if p >= COA_TILT and (best is None or p > best[0]):
                best = (p, k)
        if best is None:
            return "S", None
        return ("T" if best[1] > level else "B"), best[1]

    ss, sk = state(sup, "Put")
    rs, rk = state(res, "Call")
    _ov = pdf_state_override(sup, res)
    if _ov:                                   # PDF wale niyam: Strong / WTT / WTB seedha zone_marks se
        return coa_pdf_plans(d, step, spot, sup, res, _ov[0]["status"], _ov[0]["y"], _ov[1]["status"], _ov[1]["y"])
    n = COA_TABLE[(ss, rs)]

    def ltp(k, col):
        r = d[d["Strike"] == k]
        try:
            return float(r.iloc[0][col]) if not r.empty else 0.0
        except Exception:
            return 0.0

    dp = lambda k: float(k) - ltp(k, "Put LTP")      # bottom (support) ka level
    dc = lambda k: float(k) + ltp(k, "Call LTP")     # top (resistance) ka level
    chart = {"SB": {1: "EOS-1", 2: "EOS", 3: None, 4: "EOS", 5: None, 6: "EOS", 7: None, 8: "WTT-1", 9: "WTB"},
             "RB": {1: "EOS", 2: "EOS+1", 3: "EOS-1", 4: "EOS+1", 5: "WTB+1", 6: "EOS+1", 7: None, 8: "WTT", 9: "WTB+1"},
             "RT": {1: "EOR", 2: "WTT-1", 3: "EOR-1", 4: "EOR+1", 5: "EOR-1", 6: None, 7: "EOR-1", 8: "WTB", 9: "WTT-1"},
             "ST": {1: "EOR+1", 2: None, 3: "EOR", 4: None, 5: "EOR", 6: None, 7: "EOR", 8: "WTB+1", 9: "WTT"}}

    def resolve(tok, bottom):
        if not tok:
            return None
        off, core = 0, tok
        if tok.endswith("+1"):
            off, core = 1, tok[:-2]
        elif tok.endswith("-1"):
            off, core = -1, tok[:-2]
        base = sup if core == "EOS" else res if core == "EOR" else (sk if bottom else rk)
        if base is None:
            return None
        k = float(base) + off * step
        return k, (dp(k) if bottom else dc(k))

    def build(key, bottom, tag):
        r = resolve(chart[key].get(n), bottom)
        if r is None:
            return {"na": True, "note": tag, "tag": tag}
        k, ent = r
        if bottom:
            sl = min(dp(k - step), ent - 0.3 * step)
            tg = dc(res)
            if tg <= ent + 0.5 * step:
                tg = ent + 2 * step
        else:
            sl = max(dc(k + step), ent + 0.3 * step)
            tg = dp(sup)
            if tg >= ent - 0.5 * step:
                tg = ent - 2 * step
        risk = max(abs(ent - sl), 1e-9)
        return {"ent": ent, "sl": sl, "tg": [tg], "rr": abs(tg - ent) / risk, "wait": abs(spot - ent), "note": tag, "tag": tag}

    buy_safe, buy_risky = build("SB", True, "सेफ"), build("RB", True, "रिस्की")
    sell_safe, sell_risky = build("ST", False, "सेफ"), build("RT", False, "रिस्की")
    nm, ncol = COA_NAMES[n]
    return {"BUY": dict(buy_safe, alt=buy_risky), "SELL": dict(sell_safe, alt=sell_risky), "_scn": (n, nm, ncol)}


def coa_panel(df, spot, lv, wkr=None):
    """Option chain ke abhi ke data se: support/resistance ki state, 9 scenarios mein se kaun sa, 4 magical lines, checklist, risk."""
    sup, res = lv.get("demand"), lv.get("supply")
    if df is None or df.empty or sup is None or res is None:
        return ""
    d = df.sort_values("Strike").reset_index(drop=True)
    ks = sorted(d["Strike"].astype(float).unique())
    step = float(pd.Series(ks).diff().dropna().min() or 50.0)
    atm = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])
    mx = {c: max(float(d[c].max()), 1.0) for c in ("Call Vol", "Call OI", "Put Vol", "Put OI")}

    def pct(k, side):
        r = d[d["Strike"] == k]
        if r.empty:
            return 0.0, 0.0
        r = r.iloc[0]
        return float(r[f"{side} Vol"]) / mx[f"{side} Vol"] * 100, float(r[f"{side} OI"]) / mx[f"{side} OI"] * 100

    def state(level, side):
        best = None
        for k in ks:
            if abs(k - atm) > TABLE_STRIKES * step:          # option chain mein dikhne wale strike hi
                continue
            if k == level or (side == "Call" and k < atm) or (side == "Put" and k > atm):
                continue
            p = max(pct(k, side))
            if p >= COA_TILT and (best is None or p > best[0]):
                best = (p, k)
        if best is None:
            return "S", None, 0.0
        return ("T" if best[1] > level else "B"), best[1], best[0]

    ss, sk, sp = state(sup, "Put")
    rs, rk, rp = state(res, "Call")
    _ov = pdf_state_override(sup, res)
    if _ov:
        ss, sk, sp = _ov[0]["status"], _ov[0]["y"], (_ov[0]["ypct"] if _ov[0]["y"] is not None else 0.0)
        rs, rk, rp = _ov[1]["status"], _ov[1]["y"], (_ov[1]["ypct"] if _ov[1]["y"] is not None else 0.0)
    n = COA_TABLE[(ss, rs)]
    nm, ncol = COA_NAMES[n]
    sn = {"S": "Strong", "T": "WTT ⬆", "B": "WTB ⬇"}
    # Magical lines: Diversion = Call side: Strike + Call LTP, Put side: Strike - Put LTP (premium breakeven)
    def ltp(k, col):
        r = d[d["Strike"] == k]
        try:
            return float(r.iloc[0][col]) if not r.empty else 0.0
        except Exception:
            return 0.0

    def div_c(k):
        return float(k) + ltp(k, "Call LTP")

    def div_p(k):
        return float(k) - ltp(k, "Put LTP")

    EOS, EOR = div_p(sup), div_c(res)
    EOS1, EOR1 = div_p(sup - step), div_c(res + step)
    lines = [("EOR+1", EOR1, f"{fs(res + step)} ka diversion. WTT hone par yahin se sharp reversal (Put)"),
             ("EOR", EOR, f"{fs(res)} ka diversion. Top: Put (PE) buying / Call ka target"),
             ("EOS", EOS, f"{fs(sup)} ka diversion. Bottom: Call (CE) buying / Put ka target"),
             ("EOS-1", EOS1, f"{fs(sup - step)} ka diversion. WTB hone par yahin se strong bounce (Call)")]
    nxt_up = div_p(sup + step) if ltp(sup + step, "Put LTP") > 0 else EOS + step       # Call trade ka pehla target
    nxt_dn = div_c(res - step) if ltp(res - step, "Call LTP") > 0 else EOR - step      # Put trade ka pehla target
    ent = {1: ("C", "P"), 2: ("C",), 3: ("P",), 4: ("C",), 5: ("P",), 6: ("C",), 7: ("P",), 8: (), 9: ()}[n]
    trades = []
    for e_ in ent:
        if e_ == "C":
            trades.append(("Call (CE) kharidein", EOS, nxt_up, EOR, EOS1, "neeche"))
        elif e_ == "P":
            trades.append(("Put (PE) kharidein", EOR, nxt_dn, EOS, EOR1, "upar"))
        elif e_ == "P8":
            trades.append(("Put (PE) · EOR+1 se", EOR1, EOR, EOS, EOR1 + step, "upar"))
        else:
            trades.append(("Call (CE) · EOS-1 se", EOS1, EOS, EOR, EOS1 - step, "neeche"))
    avoid = []
    if rs == "T" and rp >= 75:
        avoid.append("Resistance WTT 75%+ : EOR par Put avoid karein; dips (EOS) par CE dekhein.")
    if ss == "B" and sp >= 75:
        avoid.append("Support WTB 75%+ : EOS par Call avoid karein; top (EOR) par PE dekhein.")
    # Risk
    risks = []
    old = st.session_state.get(f"sticky_old_{inst_name}_{expiry_date}")
    for side_nm, lvl, sd, oldk in (("Support", sup, "Put", st.session_state.get(f"sticky_{inst_name}_{expiry_date}_demand_old")),
                                    ("Resistance", res, "Call", st.session_state.get(f"sticky_{inst_name}_{expiry_date}_supply_old"))):
        if oldk is not None and oldk != lvl and max(pct(oldk, sd)) >= 75:
            risks.append(f"State of Confusion: {side_nm} {fs(oldk)} se {fs(lvl)} par shift hua, par {fs(oldk)} par phir 75%+ hai (dono taraf khinchav). SL hit hone ke chance zyada.")
    for side_nm, lvl, sd in (("Support", sup, "Put"), ("Resistance", res, "Call")):
        pv, po = pct(lvl, sd)
        if pv >= 75 and po >= 75:
            risks.append(f"{side_nm} {fs(lvl)} par Volume aur OI dono 75%+ ({pv:.0f}% / {po:.0f}%): is line par ulta (opposite) reversal trade na lein.")
    try:
        now_ = pd.Timestamp.now(tz="Asia/Kolkata")
        if str(expiry_date) == str(now_.date()) and (now_.hour, now_.minute) >= (13, 30):
            risks.append("Expiry ka aakhri 2 ghanta (1:30 ke baad): Gamma spike aur short covering, data tezi se badalta hai. Naya trade avoid.")
    except Exception as _hx:
        _dbg("coa_panel", _hx)
    _lo_, _hi_ = (min(EOS, EOR), max(EOS, EOR))
    if _lo_ + step * 0.3 < spot < _hi_ - step * 0.3 and not any(abs(spot - v_) <= step * 0.3 for _, v_, _ in lines):
        risks.append("Mid-range entry (sabse badi galti): spot EOS aur EOR ke beech mein hai. Yahan FOMO mein trade na lein, SL chhota aur target door hota hai.")
    for side_nm, lvl, sd in (("Support", sup, "Put"), ("Resistance", res, "Call")):
        pv, po = pct(lvl, sd)
        if pv >= 75 and po < 75:
            risks.append(f"{side_nm} {fs(lvl)} par sirf Volume 75%+ ({pv:.0f}%), OI {po:.0f}%: OI / price action dekhe bina turant ulti taraf trade na lein.")
    risks.append("Badi khabar / event (RBI, Budget, global news) ke waqt levels temporary fail ho sakte hain. (Ye app khud nahi pakad sakta.)")
    try:
        erev = erev_checks(d, spot, step, sup, res, EOS, EOR)
    except Exception:
        erev = {}
    # Golden rules
    tol = step * 0.3
    touch = [nm_ for nm_, v_, _ in lines if abs(spot - v_) <= tol]
    prevp = st.session_state.get("coa_prev_pct", {})
    rows = []
    rows.append(("1. Line touch", ("✅ Price " + "/".join(touch) + " par hai" if touch else f"⏳ Wait: price EOS {fs(EOS)} / EOR {fs(EOR)} par nahi (spot {spot:,.0f}). Beech mein entry nahi."),))
    stab = []
    for nm_, st_, k_, p_ in (("Resistance", rs, rk, rp), ("Support", ss, sk, sp)):
        if st_ == "S":
            stab.append(f"{nm_}: Strong")
            continue
        old_p = prevp.get(nm_)
        trend = "" if old_p is None else (" · badh raha hai ⚠" if p_ > old_p + 0.5 else " · ghat raha hai ✅" if p_ < old_p - 0.5 else " · sthir")
        flag = "75%+ cross ⚠ avoid" if p_ >= 75 else "75% se neeche ✅"
        stab.append(f"{nm_}: {sn[st_]} {fs(k_)} par {p_:.0f}% ({flag}){trend}")
        prevp[nm_] = p_
    st.session_state["coa_prev_pct"] = prevp
    rows.append(("2. Percentage stability", " | ".join(stab)))
    rows.append(("3. Candle behavior", "Line par pahunchne ke baad 5m / 15m candle mein rejection wick ya reversal sign dekhein (chart par khud)."))
    wk = ""
    if wkr:
        w_lo, w_hi = wkr
        wk = (f"Weekly Range {fs(w_lo)} – {fs(w_hi)}. " + ("⚠ Spot range ke BAHAR hai: breakout, bada trending move aa sakta hai." if (spot > w_hi or spot < w_lo)
              else "Spot range ke andar hai: reversal chalte hain."))
    rows.append(("4. Weekly Range boundary", wk or "Weekly range abhi nahi mili."))
    for nm_, checks_ in erev.items():
        rows.append((f"{nm_} E-Reversal jaanch", " | ".join(f"{ {True: '✅', False: '⚠️', None: '⏳'}[ok]} {t}" for _, ok, t in checks_)))
    dk = _dark()
    bg, fg, bd = ("#161b26", "#e5e7eb", "#2a3342") if dk else ("#ffffff", "#111827", "#d1d5db")
    sub = "#9ca3af" if dk else "#4b5563"
    h = [f"<div style='font-family:Arial,sans-serif;background:{bg};color:{fg};border:1px solid {bd};border-radius:12px;padding:12px;margin:8px 0'>"]
    h.append(f"<div style='font-size:12px;color:{sub};font-weight:700'>COA 1.0 · LTP Calculator</div>")
    # badge mein teer: WTT = ⬆, WTB = ⬇, Strong = "Strong"
    _ar = {"S": "Strong", "T": "<b style='color:#fde047;font-size:18px'>⬆</b>", "B": "<b style='color:#fde047;font-size:18px'>⬇</b>"}
    st.session_state["coa_badge"] = (f"<span style='background:{ncol};color:#fff;border-radius:8px;padding:4px 10px;"
                                     f"font-weight:800;font-size:13px;white-space:nowrap;display:inline-block'>COA {PDF_NO[n]}: {nm}"
                                     f" &nbsp;|&nbsp; S {_ar[ss]} &nbsp;R {_ar[rs]}</span>")
    if erev:
        st.session_state["coa_badge"] += erev_badge(erev)
    h.append(f"<div style='margin:6px 0'><span style='background:{ncol};color:#fff;border-radius:8px;padding:4px 10px;font-weight:800;font-size:16px'>COA {PDF_NO[n]}: {nm}</span></div>")
    h.append(f"<div style='font-size:13px;margin-bottom:4px'>Support: <b>{fs(sup)}</b> ({sn[ss]}{'' if sk is None else f' → {fs(sk)} {sp:.0f}%'}) · Resistance: <b>{fs(res)}</b> ({sn[rs]}{'' if rk is None else f' → {fs(rk)} {rp:.0f}%'})</div>")
    h.append(f"<div style='font-size:14px;font-weight:700;margin:6px 0'>🎯 {COA_PLAN[n]}</div>")
    h.append(f"<table style='width:100%;border-collapse:collapse;font-size:13px;margin:6px 0;table-layout:fixed;font-variant-numeric:tabular-nums'>"
             f"<colgroup><col style='width:18%'><col style='width:15%'><col style='width:13%'><col style='width:54%'></colgroup><tr style='color:{sub}'><th align=left>Magical Line</th><th align=right>Level</th><th align=right>Spot se</th><th align=left style='padding-left:10px'>Kaam</th></tr>")
    for nm_, v_, why in lines:
        h.append(f"<tr style='border-top:1px solid {bd}'><td><b>{nm_}</b></td><td align=right><b>{fs(v_)}</b></td><td align=right>{v_ - spot:+,.0f}</td><td style='padding-left:10px;color:{sub}'>{why}</td></tr>")
    h.append("</table>")
    for a_ in avoid:
        h.append(f"<div style='font-size:13px;font-weight:700;color:#dc2626;margin:3px 0'>⛔ {a_}</div>")
    h.append(f"<div style='font-weight:800;margin-top:8px'>📌 Trade plan (diversion se)</div>")
    for nm_, en_, t1_, t2_, sl_, dr_ in trades:
        h.append(f"<div style='font-size:13px;margin:3px 0'><b>{nm_}</b>: entry <b>{fs(en_)}</b> → pehla target <b>{fs(t1_)}</b> (~{abs(t1_ - en_):.0f} pts) → poora target <b>{fs(t2_)}</b> · SL: <b>{fs(sl_)}</b> se {dr_} candle close</div>")
    h.append(f"<div style='font-weight:800;margin-top:8px'>✔ Trade se pehle jaanch</div>")
    for a_, b_ in rows:
        h.append(f"<div style='font-size:13px;margin:3px 0'><b>{a_}:</b> {b_}</div>")
    h.append("<div style='font-weight:800;margin-top:8px;color:#dc2626'>⚠ No-trade / risk</div>")
    for r_ in risks:
        h.append(f"<div style='font-size:13px;margin:3px 0'>• {r_}</div>")
    h.append(f"<div style='font-size:12px;color:{sub};margin-top:8px'>Final rule: 9 scenario → 75% shift verify → State of Confusion check → tabhi EOS / EOR par trade.</div></div>")
    return "".join(h)


def _iv_txt(v):
    try:
        f_ = float(v)
        return "—" if f_ != f_ else f"{iv_pct(f_):.1f}"
    except Exception:
        return "—"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_option_day(key, day_str):
    """Ek option ke ek trading din ke 1-minute candles (time, open, high, low, close, volume, oi)."""
    try:
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/{enc(key)}/1minute/{day_str}/{day_str}", headers=HEADERS, timeout=20).json()
        cs = (r.get("data") or {}).get("candles") or []
        if not cs:
            return None
        names = ["time", "open", "high", "low", "close", "volume", "oi"]
        c = pd.DataFrame(cs).iloc[:, :len(names)]
        c.columns = names[:c.shape[1]]
        c["time"] = pd.to_datetime(c["time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        if "oi" not in c.columns:
            c["oi"] = 0.0
        return c.sort_values("time").reset_index(drop=True)
    except Exception:
        return None


def build_past_chain(df, day, t_clock, n):
    """Us din ka option chain t_clock tak: LTP (last close), cumulative Volume, OI, OI Chg (din ki shuruaat se)."""
    d = df.sort_values("Strike").reset_index(drop=True)
    idx_c, _, idx_err = fetch_candles_for_day(inst_key, day)
    if idx_c.empty:
        return None, None, f"Index ka candle data nahi mila: {idx_err}"
    t = pd.Timestamp(datetime.combine(day, t_clock))
    sp = idx_c[idx_c["time"] <= t]
    spot_t = float(sp["close"].iloc[-1]) if not sp.empty else float(idx_c["open"].iloc[0])
    ai = int((d["Strike"] - spot_t).abs().idxmin())
    view = d.iloc[max(ai - n, 0): ai + n + 1].copy()
    day_str = day.strftime("%Y-%m-%d")
    keys = [k for k in list(view["Call Key"]) + list(view["Put Key"]) if isinstance(k, str) and k]
    hist = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for k, h in zip(keys, ex.map(lambda k_: fetch_option_day(k_, day_str), keys)):
            hist[k] = h
    rows = []
    for _, r in view.iterrows():
        row = {"Strike": float(r["Strike"]), "Call IV": np.nan, "Put IV": np.nan}
        for side in ("Call", "Put"):
            h = hist.get(r.get(f"{side} Key"))
            ltp = oi = vol = oi_chg = 0.0
            if h is not None and not h.empty:
                upto = h[h["time"] <= t]
                if not upto.empty:
                    last = upto.iloc[-1]
                    ltp = float(last["close"])
                    oi = float(last["oi"])
                    vol = float(upto["volume"].sum())
                    oi_chg = oi - float(h["oi"].iloc[0])
            row[f"{side} LTP"] = ltp
            row[f"{side} OI"] = oi
            row[f"{side} Vol"] = vol
            row[f"{side} OI Chg"] = oi_chg
        rows.append(row)
    out = pd.DataFrame(rows)
    if out[["Call LTP", "Put LTP"]].abs().sum().sum() == 0:
        return None, spot_t, "Is samay tak option ka data nahi mila (expiry ya date check karein)."
    return out, spot_t, ""


def render_past_chain(df, n, day, t_clock):
    with st.spinner("Pichhle din ka option chain nikal raha hoon..."):
        pdf, spot_t, err = build_past_chain(df, day, t_clock, n)
    if pdf is None:
        st.warning(err or "Data nahi mila.")
        return
    st.caption(f"📅 {day:%d-%m-%Y} {t_clock:%H:%M} tak ka option chain (spot {spot_t:,.2f}). "
               "OI aur Volume us samay tak ke hain, OI Chg din ki shuruaat se. IV is view mein nahi hai (—).")
    body = build_table_body(pdf, spot_t, n, EMPTY_ANA, False, inst_name, None, {}, None)
    components.html(table_shell_html(), height=TABLE_H, scrolling=True)
    components.html(push_html("table", {"html": body}), height=0)


@st.cache_data(ttl=5, show_spinner=False)
def fetch_india_vix():
    """India VIX ka abhi ka bhav (Upstox quote). Na mile to None."""
    try:
        r = requests.get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + enc("NSE_INDEX|India VIX"),
                         headers=HEADERS, timeout=10).json()
        v = float(next(iter((r.get("data") or {}).values()))["last_price"])
        return v if v > 0 else None
    except Exception:
        return None


def vix_ranges(base, vix):
    """Move = base x VIX% / sqrt(252 din | 52 hafte | 12 mahine). Wapas: [(naam, move, niche, upar)]."""
    out = []
    for name, per in (("1 Din", 252), ("1 Hafta", 52), ("1 Mahina", 12)):
        mv = float(base) * float(vix) / 100 / math.sqrt(per)
        out.append((name, mv, float(base) - mv, float(base) + mv))
    return out


def vix_range_html(base, vix, base_name):
    rows = "".join(
        f"<tr><td style='padding:3px 6px;font-weight:700'>{name}</td><td style='padding:3px 6px;text-align:right'>±{mv:,.0f}</td>"
        f"<td style='padding:3px 6px;text-align:right;color:#15803d;font-weight:700'>{lo:,.0f}</td>"
        f"<td style='padding:3px 6px;text-align:right;color:#b91c1c;font-weight:700'>{hi:,.0f}</td></tr>"
        for name, mv, lo, hi in vix_ranges(base, vix))
    head = "".join(f"<th style='padding:3px 6px;text-align:{a};font-weight:600;opacity:.7'>{t}</th>"
                   for t, a in (("Range", "left"), ("Move", "right"), ("Bottom", "right"), ("Top", "right")))
    return ("<div class='v3d' style='background:#fff7ed;color:#111827;border:1px solid #fdba74;border-radius:8px;padding:7px 8px;font-size:13px;margin:4px 0'>"
            f"<b>📅 India VIX {vix:.2f}</b> · base {base_name} <b>{base:,.0f}</b>"
            f"<table style='width:100%;max-width:430px;border-collapse:collapse;margin-top:3px'><tr>{head}</tr>{rows}</table></div>")


def day_range_now(spot):
    """1 दिन ki range (VIX se) – chart mein lines ke liye. (lo, hi) ya None."""
    if inst_key != "NSE_INDEX|Nifty 50":
        return None
    vix = fetch_india_vix()
    if not vix:
        return None
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    live = now.weekday() < 5 and dt_time(9, 15) <= now.time() <= dt_time(15, 35)
    prev = prev_close_for(now.date()) if live else None
    base = prev if prev else float(spot)
    r = vix_ranges(base, vix)[0]
    return float(r[2]), float(r[3])




def weekly_range_alert(q, spot, ana=None):
    """Spot वीकली रेंज ke upar/neeche ke hisse ke paas aaye ya bahar nikle to ek baar bolo (mute ho to chup)."""
    if not q or chart_day != today_ist():
        return
    lo, hi = float(q["lo"]), float(q["hi"])
    if hi <= lo:
        return
    key = f"{inst_name}|{expiry_date}"
    mem = st.session_state.get("rng_alert") or {}
    prev = mem.get("st") if mem.get("key") == key else None
    pos = (float(spot) - lo) / (hi - lo)
    if pos > 1:
        cur = "above"
    elif pos < 0:
        cur = "below"
    elif pos >= 0.9 or (prev == "top" and pos >= 0.85):
        cur = "top"
    elif pos <= 0.1 or (prev == "bot" and pos <= 0.15):
        cur = "bot"
    else:
        cur = "mid"
    st.session_state["rng_alert"] = {"key": key, "st": cur, "n": mem.get("n", 0) + (1 if prev is not None and cur != prev else 0)}
    if prev is None or cur == prev:                 # pehli baar ya badlav nahi: chup
        return
    up = cur in ("above", "top")
    msg = {"above": f"स्पॉट वीकली रेंज के ऊपर निकल गया, ऊपर की रेंज {hi:,.0f}",
           "below": f"स्पॉट वीकली रेंज के नीचे निकल गया, नीचे की रेंज {lo:,.0f}",
           "top": f"स्पॉट वीकली रेंज के ऊपरी हिस्से के पास है, ऊपर की रेंज {hi:,.0f}",
           "bot": f"स्पॉट वीकली रेंज के निचले हिस्से के पास है, नीचे की रेंज {lo:,.0f}"}.get(cur)
    if not msg:
        return
    try:
        st.toast("📣 " + msg)
    except Exception as _hx:
        _dbg("weekly_range_alert", _hx)
    tg_alert(f"{inst_name}: {msg}")


def render_vix_range(spot):
    """Sirf Nifty 50: market time mein base pichhla close (range din bhar fix), baaki samay abhi ka bhav."""
    if inst_key != "NSE_INDEX|Nifty 50":
        return
    vix = fetch_india_vix()
    if not vix:
        st.caption("📅 India VIX nahi mila, isliye Din / Hafta / Mahina range nahi bani.")
        return
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    live = now.weekday() < 5 and dt_time(9, 15) <= now.time() <= dt_time(15, 35)
    prev = prev_close_for(now.date()) if live else None
    base, name = (prev, "pichhla close") if prev else (float(spot), "abhi ka bhav")
    return vix_range_html(base, vix, name)


def render_table(df, spot, n, ana, show_summary, label, height):
    _vix_html = None
    try:
        _vix_html = render_vix_range(spot)
    except Exception as _e:
        st.caption(f"VIX range nahi bani: {_e}")
    try:
        _hist = st.session_state.setdefault("wall_hist", {})
        _wkey = f"{inst_name}|{expiry_date}|{chart_day}"
        _hist[_wkey] = wall_shift(atm_window(df, spot, n), _hist.get(_wkey, {}), f"{pd.Timestamp.now(tz='Asia/Kolkata'):%H:%M}" if chart_day == today_ist() else f"{cur_past_t():%H:%M}")
        ana["walls"] = _hist[_wkey]
        _wall_bar = wall_bar_html(_hist[_wkey])
    except Exception as _e:
        _wall_bar = ""
        st.caption(f"OI wall nahi bana: {_e}")
    if _vix_html:                                  # VIX box upar Nifty LIVE ke side mein
        try:
            _vix_slot.markdown(_vix_html.replace("\n", " "), unsafe_allow_html=True)
        except Exception:
            st.markdown(_vix_html.replace("\n", " "), unsafe_allow_html=True)
    components.html(table_shell_html(), height=height, scrolling=True)
    vm_txt = None
    _iv = iv_max_info(df, spot, n)
    if _iv:
        vm_txt = " · ".join(x for x in [vm_txt, f"IV max {fs(_iv['strike'])} ({_iv['iv']:.1f}%)"] if x)
    _lv_out = {}
    try:
        ana["scen"] = st.session_state.get("scen_plan_show")
    except Exception:
        pass
    _marks = zone_marks(ana, df, spot, levels_out=_lv_out)
    try:
        _pl = pdf_line_txt()
        if _pl:
            vm_txt = " · ".join(x for x in [vm_txt, _pl] if x)
    except Exception:
        pass
    _tbl = build_table_body(df, spot, n, ana, show_summary, label, current_shift(), _marks, vm_txt,
                            pdf=st.session_state.get("pdf_sr") if pdf_sr_on else None)
    st.session_state["oc_levels"] = {"inst": inst_name, "exp": expiry_date,
                                     "sup": float(_lv_out["demand"]) if _lv_out.get("demand") is not None else None,
                                     "res": float(_lv_out["supply"]) if _lv_out.get("supply") is not None else None}
    _coa = None
    st.session_state["coa_badge"] = ""
    try:
        try:
            _q_ = atm_straddle(df, spot)
            _wk = (float(_q_["lo"]), float(_q_["hi"])) if _q_ else None
        except Exception:
            _wk = None
        _coa = coa_panel(df, spot, _lv_out, _wk)     # option chain wale hi SUPPORT / RESISTANCE: chain badle to scenario bhi turant badle
    except Exception as _e:
        st.caption(f"COA panel nahi bana: {_e}")
    # Call/put wall ki jagah sirf Scenario wala laal/rangeen box
    components.html(push_html("table", {"html": _tbl, 
                                        "wall": st.session_state.get("coa_badge", "")}), height=0)
    try:
        if _coa and SHOW_COA_BOX:      # COA box chhupa hai; scenario ka hisaab / rules aur upar ka badge chalte rahenge
            st.markdown("<div style='height:640px;overflow-y:auto;overflow-x:hidden'>" + _coa.replace("\n", " ") + "</div>", unsafe_allow_html=True)
    except Exception as _e:
        st.caption(f"COA panel nahi bana: {_e}")
    _sh = st.session_state.get("shift")
    if _sh and _sh.get("inst") == inst_name and _sh.get("exp") == expiry_date:
        if _sh.get("error"):
            st.warning(_sh["error"])
        else:
            st.caption(f"Shifting {_sh['cut']} se {_sh['asof']} tak. {_sh['n_ok']}/{_sh['n_all']} options ki history mili.")


# ---------------- Scoreboard: kaun sa tarika (GREEK / PROB / DEEP / Price / Confluence) sabse sahi ----------------








def _ist_now():
    return ist_now()                       # ek hi jagah (upar wala ist_now) se India ka samay






# ---------------- ⚡ GEX: Dealer Gamma Map (option chain se, baaki sab tarikon se alag) ----------------
def gex_map(df, spot, expiry):
    """Dealer Gamma Exposure (GEX) – option bechne wale (dealer / writer) ko hedge karne ke liye kahan khareedna-bechna padega.
    Har strike ke Call / Put OI aur us strike ki IV se Black-Scholes Gamma khud nikalte hain, phir 'agar spot X hota' to
    kul Net GEX kitna hota – ye poori rekha (profile) banti hai:
      • Gamma Flip  : jahan Net GEX 0 ko kaatta hai. Upar = +ve Gamma (dealer ulta trade karte hain → range, palatna);
                      neeche = -ve Gamma (dealer saath mein trade karte hain → tez trend, gap).
      • Call GEX Wall: spot ke upar sabse bhari Call Gamma – yahan bikwali (resistance).
      • Put GEX Wall : spot ke neeche sabse bhari Put Gamma – yahan kharidari (support).
      • Fresh Wall  : sirf aaj nayi bani OI (OI Chg > 0) se – aaj ke writer kahan khade hain.
      • Acceleration: Call wall ke upar / Put wall ke neeche – deewar tooti to hedging se tez bhaag.
    Wapas: (zones, title, info) – zones method_chart_data / plans_from_zones ke format mein."""
    if df is None or df.empty:
        return [], "", {}
    spot = float(spot)
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call OI Chg", "Put OI Chg"):
        d[c] = pd.to_numeric(d.get(c, 0), errors="coerce").fillna(0.0)
    d = d.sort_values("Strike").reset_index(drop=True)
    ks = d["Strike"].astype(float).values
    if len(ks) < 6:
        return [], "", {}
    step = float(np.min(np.diff(np.unique(ks)))) or 50.0
    a_iv = atm_iv(d, spot) or 12.0
    civ = np.array([iv_pct(v) or a_iv for v in d.get("Call IV", pd.Series([0] * len(d)))], dtype=float)
    piv = np.array([iv_pct(v) or a_iv for v in d.get("Put IV", pd.Series([0] * len(d)))], dtype=float)
    coi, poi = d["Call OI"].values.astype(float), d["Put OI"].values.astype(float)
    cfr, pfr = np.clip(d["Call OI Chg"].values, 0, None), np.clip(d["Put OI Chg"].values, 0, None)
    T = years_to_expiry(expiry)

    def gam(S, iv):                                               # vectorised Black-Scholes Gamma (sab strikes ek saath)
        sg = np.maximum(iv, 0.5) / 100
        sq = sg * math.sqrt(T)
        d1 = (np.log(S / ks) + (RISK_FREE + sg * sg / 2) * T) / sq
        return np.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) / (S * sq)

    def net(S, w_c=coi, w_p=poi):
        return float(np.sum((w_c * gam(S, civ) - w_p * gam(S, piv)) * S * S * 0.01))

    # 1) profile: spot ke aas-paas har aadhe strike par Net GEX
    lo_s, hi_s = max(ks.min(), spot - 12 * step), min(ks.max(), spot + 12 * step)
    grid = np.arange(lo_s, hi_s + step / 4, step / 4)
    prof = np.array([net(S) for S in grid])
    flips = [grid[i] - prof[i] * (grid[i + 1] - grid[i]) / (prof[i + 1] - prof[i])
             for i in range(len(grid) - 1) if prof[i] == 0 or prof[i] * prof[i + 1] < 0]
    flip = min(flips, key=lambda x: abs(x - spot)) if flips else None
    g_now = net(spot)
    scale = max(np.max(np.abs(prof)), 1e-9)

    # 2) strike-wise GEX aaj ke spot par
    cg, pg = coi * gam(spot, civ) * spot * spot * 0.01, poi * gam(spot, piv) * spot * spot * 0.01
    cgf, pgf = cfr * gam(spot, civ) * spot * spot * 0.01, pfr * gam(spot, piv) * spot * spot * 0.01
    above, below = ks > spot, ks < spot

    def top(arr, mask):
        if not mask.any() or arr[mask].max() <= 0:
            return None
        i = np.where(mask)[0][int(np.argmax(arr[mask]))]
        return float(ks[i]), float(arr[i] / max(arr.max(), 1e-9) * 100)

    cw, pw = top(cg, above), top(pg, below)
    cwf, pwf = top(cgf, above), top(pgf, below)
    pad = step * 0.15
    zs = []
    if cw:
        zs.append({"name": "⚡ Call GEX Wall", "sup": True, "full": (cw[0] - pad, cw[0] + pad), "s": 3, "color": "#dc2626",
                   "lab": f"⚡ Call GEX Wall {cw[0]:.0f} · resistance ({cw[1]:.0f}%)"})
        zs.append({"name": "⚡ Upar tez bhaag", "sup": True, "full": (cw[0] + step * 0.5, cw[0] + step * 1.5), "s": 1, "color": "#f97316",
                   "alpha": 0.10, "lab": f"⚡ Acceleration ▲ {cw[0] + step * 0.5:.0f}-{cw[0] + step * 1.5:.0f} (wall toota to tezi)"})
    if pw:
        zs.append({"name": "⚡ Put GEX Wall", "sup": False, "full": (pw[0] - pad, pw[0] + pad), "s": 3, "color": "#16a34a",
                   "lab": f"⚡ Put GEX Wall {pw[0]:.0f} · support ({pw[1]:.0f}%)"})
        zs.append({"name": "⚡ Neeche tez girawat", "sup": False, "full": (pw[0] - step * 1.5, pw[0] - step * 0.5), "s": 1, "color": "#f97316",
                   "alpha": 0.10, "lab": f"⚡ Acceleration ▼ {pw[0] - step * 1.5:.0f}-{pw[0] - step * 0.5:.0f} (wall toota to tez girawat)"})
    if cwf and (not cw or cwf[0] != cw[0]):
        zs.append({"name": "⚡ Fresh Call Wall", "sup": True, "full": (cwf[0] - pad, cwf[0] + pad), "s": 2, "color": "#fb7185",
                   "lab": f"⚡ Aaj ki Call deewar {cwf[0]:.0f}"})
    if pwf and (not pw or pwf[0] != pw[0]):
        zs.append({"name": "⚡ Fresh Put Wall", "sup": False, "full": (pwf[0] - pad, pwf[0] + pad), "s": 2, "color": "#4ade80",
                   "lab": f"⚡ Aaj ki Put deewar {pwf[0]:.0f}"})
    if flip is not None:
        zs.append({"name": "⚡ Gamma Flip", "sup": flip > spot, "full": (flip - pad, flip + pad), "s": 2, "color": "#7c3aed",
                   "lab": f"⚡ Gamma Flip {flip:.0f} · {'upar range / neeche trend'}"})
    pos = g_now > 0
    reg = "+ve Gamma: range, levels se palatna (wall par ulta trade)" if pos else "-ve Gamma: tez trend / gap, wall toote to saath chalo"
    # Gamma regime ke hisaab se aaj ki andaazan chaal (IV wali chaal x regime)
    mv = spot * a_iv / 100 * math.sqrt(1 / 252) * (0.8 if pos else 1.3)
    zs.append({"name": "⚡ Regime range", "sup": False, "full": (spot - mv, spot - mv + pad), "s": 0, "color": "#64748b", "alpha": 0.06,
               "lab": f"⚡ Regime range neeche {spot - mv:.0f}"})
    zs.append({"name": "⚡ Regime range", "sup": True, "full": (spot + mv - pad, spot + mv), "s": 0, "color": "#64748b", "alpha": 0.06,
               "lab": f"⚡ Regime range upar {spot + mv:.0f}"})
    title = (f"⚡ GEX · {'🟢' if pos else '🔴'} {reg} · Net GEX {g_now / scale * 100:+.0f}%"
             + (f" · Flip {flip:,.0f} ({'spot upar' if spot > flip else 'spot neeche'})" if flip is not None else " · Flip nahi mila"))
    info = {"flip": flip, "pos": pos, "net": g_now / scale * 100, "cw": cw, "pw": pw, "mv": mv}
    return zs, title, info


# ---------------- 🦁 VEER: sirf option chain ka gehra hisaab (koi indicator / candle nahi) ----------------
# Har strike par: Greeks (Delta / Gamma / Vega / Theta), Time Value aur uska badlav, IV aur uska badlav (kal ke bhav se
# khud nikala), OI buildup (kaun khareed raha / kaun bech raha), order book ka Buy / Sell qty, bid-ask par kaun aakramak.
# Inse: dishaa (bias), deewar (support / resistance), market kahan tak ja sakta hai (IV range + option prices ki
# sambhavna = risk-neutral density), aur kaun sa option khareedna sabse sasta / asardaar.
VEER_MIN_BIAS = 35.0        # dishaa ka zor (0-100)
VEER_MIN_AGREE = 0.65       # tarikon ki sahmati
VEER_MIN_VOTES = 5          # kam se kam itne tarikon mein saaf dishaa
VEER_MIN_RR = 1.5           # jokhim : faayda
VEER_WIN = 10               # ATM ke dono taraf kitne strike tak hisaab


def _vr_bs(S, K, T, sg, call, r=RISK_FREE):
    """Vectorised Black-Scholes. sg = IV (0.12 jaisa). Wapas: price, delta, gamma, vega (1% IV), theta (roz)."""
    K = np.asarray(K, dtype=float)
    sg = np.maximum(np.asarray(sg, dtype=float), 1e-4)
    T = max(float(T), 1e-6)
    sq = sg * math.sqrt(T)
    d1 = (np.log(S / K) + (r + sg * sg / 2) * T) / sq
    d2 = d1 - sq
    from math import erf
    N = np.vectorize(lambda x: 0.5 * (1 + erf(x / math.sqrt(2))))
    pdf = np.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    disc = K * math.exp(-r * T)
    Nd1, Nd2 = N(d1), N(d2)
    if call:
        px = S * Nd1 - disc * Nd2
        de = Nd1
        th = -S * pdf * sg / (2 * math.sqrt(T)) - r * disc * Nd2
    else:
        px = disc * (1 - Nd2) - S * (1 - Nd1)
        de = Nd1 - 1
        th = -S * pdf * sg / (2 * math.sqrt(T)) + r * disc * (1 - Nd2)
    return px, de, pdf / (S * sq), S * pdf * math.sqrt(T) / 100, th / 365


def _vr_iv(price, S, K, T, call):
    """Bhav se IV (bisection, sab strikes ek saath). Na nikle to nan. Wapas % mein."""
    price, K = np.asarray(price, dtype=float), np.asarray(K, dtype=float)
    intr = np.maximum(S - K, 0) if call else np.maximum(K - S, 0)
    ok = (price > intr + 0.05) & (price > 0)
    lo, hi = np.full(len(K), 0.005), np.full(len(K), 3.0)
    for _ in range(45):
        mid = (lo + hi) / 2
        p = _vr_bs(S, K, T, mid, call)[0]
        up = p > price
        hi = np.where(up, mid, hi)
        lo = np.where(up, lo, mid)
    out = (lo + hi) / 2 * 100
    return np.where(ok & (out > 0.6) & (out < 290), out, np.nan)


def _vr_n(a):
    a = np.nan_to_num(np.asarray(a, dtype=float))
    m = np.max(np.abs(a)) if len(a) else 0
    return a / m if m > 0 else a * 0


def veer_engine(df, spot, expiry, dte=1.0, book=None, hist=None):
    """🦁 VEER – sirf option chain se faisla. Wapas: (zones, title, plans, info).
    book = {(strike, 'Call'/'Put'): (buy_qty, sell_qty)} (order book), na ho to us hisse ka vote nahi."""
    spot = float(spot)
    info = {"gates": [], "votes": [], "verdict": "WAIT", "bias": 0.0, "agree": 0.0, "grade": "", "why": "",
            "levels": [], "heavy": {}, "build": [], "rng": {}, "pick": None, "regime": "", "table": [], "unusual": [],
            "money": None, "exit": [], "hist": []}
    if df is None or df.empty:
        return [], "", {}, info
    d = df.copy()
    cols = ("Strike", "Call OI", "Put OI", "Call OI Chg", "Put OI Chg", "Call LTP", "Put LTP", "Call PClose", "Put PClose",
            "Call Vol", "Put Vol", "Call Bid", "Call Ask", "Put Bid", "Put Ask")
    for c in cols:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) if c in d.columns else 0.0
    d = d.sort_values("Strike").reset_index(drop=True)
    ks_all = d["Strike"].astype(float).values
    if len(ks_all) < 8:
        return [], "", {}, info
    step = float(np.min(np.diff(np.unique(ks_all)))) or 50.0
    atm_i = int(np.argmin(np.abs(ks_all - spot)))
    w = d.iloc[max(0, atm_i - VEER_WIN): atm_i + VEER_WIN + 1].reset_index(drop=True)
    K = w["Strike"].astype(float).values
    T = years_to_expiry(expiry)
    a_iv = atm_iv(d, spot) or 12.0
    civ = np.array([iv_pct(v) or a_iv for v in w.get("Call IV", pd.Series([0] * len(w)))], dtype=float)
    piv = np.array([iv_pct(v) or a_iv for v in w.get("Put IV", pd.Series([0] * len(w)))], dtype=float)
    cl, pl = w["Call LTP"].values, w["Put LTP"].values
    cpc, ppc = w["Call PClose"].values, w["Put PClose"].values
    coi, poi = w["Call OI"].values, w["Put OI"].values
    cdo, pdo = w["Call OI Chg"].values, w["Put OI Chg"].values
    cvol, pvol = w["Call Vol"].values, w["Put Vol"].values

    # ---- 1) Greeks (aaj) ----
    _, cde, cga, cve, cth = _vr_bs(spot, K, T, civ / 100, True)
    _, pde, pga, pve, pth = _vr_bs(spot, K, T, piv / 100, False)

    # ---- 2) kal ka spot (put-call parity se, kal ke close bhav) + kal ki IV ----
    now = _ist_now()
    gap = 3 if now.weekday() == 0 else 1
    T0 = T + gap / 365
    near = np.argsort(np.abs(K - spot))[:5]
    sp_prev = [cpc[i] - ppc[i] + K[i] * math.exp(-RISK_FREE * T0) for i in near if cpc[i] > 0 and ppc[i] > 0]
    s0 = float(np.median(sp_prev)) if sp_prev else None
    if s0 is not None and abs(s0 - spot) > spot * 0.08:
        s0 = None
    civ_now, piv_now = _vr_iv(cl, spot, K, T, True), _vr_iv(pl, spot, K, T, False)
    if s0:
        civ0, piv0 = _vr_iv(cpc, s0, K, T0, True), _vr_iv(ppc, s0, K, T0, False)
        dciv, dpiv = civ_now - civ0, piv_now - piv0
    else:
        dciv = dpiv = np.full(len(K), np.nan)

    # ---- 3) Time value (extrinsic) aur uska badlav (theta ka asar hata kar) ----
    ctv, ptv = np.maximum(cl - np.maximum(spot - K, 0), 0), np.maximum(pl - np.maximum(K - spot, 0), 0)
    if s0:
        ctv0, ptv0 = np.maximum(cpc - np.maximum(s0 - K, 0), 0), np.maximum(ppc - np.maximum(K - s0, 0), 0)
        cxs, pxs = (ctv - ctv0) - cth * gap, (ptv - ptv0) - pth * gap        # decay ke baad bhi kitna badha / ghata
    else:
        cxs = pxs = np.zeros(len(K))
    ai = int(np.argmin(np.abs(K - spot)))
    straddle = float(cl[ai] + pl[ai]) if cl[ai] > 0 and pl[ai] > 0 else 0.0

    # ---- 4) buildup (OI + bhav) aur delta-wazan wala flow ----
    cdp = np.where((cl > 0) & (cpc > 0), cl - cpc, 0.0)
    pdp = np.where((pl > 0) & (ppc > 0), pl - ppc, 0.0)

    def tag(doi, dp):
        if doi > 0:
            return "Long Buildup" if dp > 0 else "Short Buildup"
        if doi < 0:
            return "Short Covering" if dp > 0 else "Long Unwinding"
        return "—"
    zn = np.abs(K - spot) <= 6 * step
    cflow = np.sign(cdp) * np.abs(cdo) * cde                 # bhav upar = khareedne wala haavi
    pflow = np.sign(pdp) * np.abs(pdo) * pde
    den = float(np.sum((np.abs(cdo) * np.abs(cde) + np.abs(pdo) * np.abs(pde))[zn]))
    v_flow = float(np.clip(np.sum((cflow + pflow)[zn]) / den, -1, 1)) if den > 0 else 0.0
    info["build"] = [(float(K[i]), tag(cdo[i], cdp[i]), float(cdo[i]), tag(pdo[i], pdp[i]), float(pdo[i]))
                     for i in range(len(K)) if abs(K[i] - spot) <= 4 * step]

    votes = []
    votes.append(("Delta-wazan OI flow (kaun khareed / bech raha)", v_flow, 3.0,
                  f"Call {np.sum(cdo[zn]) / 1e5:+.1f}L · Put {np.sum(pdo[zn]) / 1e5:+.1f}L"))

    # ---- 5) order book: Buy qty vs Sell qty (delta-wazan) ----
    cbq, caq, pbq, paq = (np.zeros(len(K)) for _ in range(4))
    if book:
        for i, k in enumerate(K):
            cbq[i], caq[i] = book.get((float(k), "Call"), (0.0, 0.0))
            pbq[i], paq[i] = book.get((float(k), "Put"), (0.0, 0.0))
        ct, pt = cbq + caq, pbq + paq
        num = np.sum(np.where(ct > 0, (cbq - caq) / np.maximum(ct, 1), 0) * np.abs(cde) * np.sqrt(ct))
        num -= np.sum(np.where(pt > 0, (pbq - paq) / np.maximum(pt, 1), 0) * np.abs(pde) * np.sqrt(pt))
        dn = np.sum(np.abs(cde) * np.sqrt(ct)) + np.sum(np.abs(pde) * np.sqrt(pt))
        if dn > 0:
            votes.append(("Order book: Buy vs Sell qty", float(np.clip(num / dn * 2.5, -1, 1)), 2.0,
                          f"Call B/S {cbq.sum() / 1e5:.1f}L/{caq.sum() / 1e5:.1f}L · Put B/S {pbq.sum() / 1e5:.1f}L/{paq.sum() / 1e5:.1f}L"))

        def heavy(b, a, side):
            out = {}
            if b.sum() > 0:
                i = int(np.argmax(b))
                out["buy"] = (float(K[i]), float(b[i]), float(b[i] / b.sum() * 100))
            if a.sum() > 0:
                i = int(np.argmax(a))
                out["sell"] = (float(K[i]), float(a[i]), float(a[i] / a.sum() * 100))
            return out
        info["heavy"] = {"Call": heavy(cbq, caq, "Call"), "Put": heavy(pbq, paq, "Put")}

    # ---- 6) bid-ask: LTP ask ke paas = aakramak kharid, bid ke paas = aakramak bikri ----
    def aggr(ltp, bid, ask):
        sp = ask - bid
        return np.where((bid > 0) & (ask > bid) & (ltp > 0), np.clip((ltp - bid) / np.where(sp > 0, sp, 1), 0, 1) * 2 - 1, 0.0)
    ca, pa = aggr(cl, w["Call Bid"].values, w["Call Ask"].values), aggr(pl, w["Put Bid"].values, w["Put Ask"].values)
    wc, wp = np.abs(cde) * np.sqrt(cvol) * zn, np.abs(pde) * np.sqrt(pvol) * zn
    if (wc.sum() + wp.sum()) > 0 and (np.any(ca != 0) or np.any(pa != 0)):
        votes.append(("Bid-Ask aakraman (LTP kis taraf)", float(np.clip((np.sum(ca * wc) - np.sum(pa * wp)) / (wc.sum() + wp.sum()) * 1.5, -1, 1)),
                      1.0, ""))

    # ---- 7) IV ka badlav (vega-wazan): Call IV Put se zyada badhi = upar ki maang ----
    mc, mp = zn & np.isfinite(dciv), zn & np.isfinite(dpiv)
    if mc.sum() >= 3 and mp.sum() >= 3:
        ivc = float(np.average(dciv[mc], weights=cve[mc] + 1e-9))
        ivp = float(np.average(dpiv[mp], weights=pve[mp] + 1e-9))
        votes.append(("IV badlav: Call vs Put", float(np.clip((ivc - ivp) / 1.5, -1, 1)), 1.5, f"Call IV {ivc:+.1f} · Put IV {ivp:+.1f}"))
        info["div"] = (ivc, ivp)

    # ---- 8) Time value (decay hata kar) ka flow ----
    ex_c, ex_p = float(np.sum(cxs[zn])), float(np.sum(pxs[zn]))
    if s0 and (abs(ex_c) + abs(ex_p)) > 0:
        votes.append(("Time value (theta ke baad) Call vs Put", float(np.clip((ex_c - ex_p) / (abs(ex_c) + abs(ex_p)), -1, 1)),
                      1.2, f"Call {ex_c:+.0f} · Put {ex_p:+.0f}"))

    # ---- 9) Skew: 25-delta risk reversal ka badlav ----
    def rr25(ivc_, ivp_):
        try:
            i1, i2 = int(np.nanargmin(np.abs(cde - 0.25))), int(np.nanargmin(np.abs(pde + 0.25)))
            return float(ivc_[i1] - ivp_[i2])
        except Exception:
            return None
    if s0:
        r_now, r_old = rr25(civ_now, piv_now), rr25(civ0, piv0)
        if r_now is not None and r_old is not None and np.isfinite(r_now) and np.isfinite(r_old):
            votes.append(("Skew (25Δ risk reversal) badlav", float(np.clip((r_now - r_old) / 1.0, -1, 1)), 1.0,
                          f"RR {r_old:+.1f} → {r_now:+.1f}"))

    # ---- 10) Fresh PCR (aaj ki nayi OI) ----
    fc, fp = float(np.clip(cdo[zn], 0, None).sum()), float(np.clip(pdo[zn], 0, None).sum())
    if fc > 0 and fp > 0:
        r_ = fp / fc
        votes.append(("Aaj ki nayi OI ka PCR", float(np.clip(math.log(r_) / math.log(3), -1, 1)), 1.5, f"{r_:.2f}"))

    # ---- 11) Max Pain kheench (expiry paas) ----
    ca_, pa_ = d["Call OI"].values, d["Put OI"].values
    pay = [float(np.sum(ca_ * np.maximum(0, X - ks_all) + pa_ * np.maximum(0, ks_all - X))) for X in ks_all]
    pin = float(ks_all[int(np.argmin(pay))])
    if dte <= 2:
        votes.append(("Max Pain kheench", float(np.clip((pin - spot) / (3 * step), -1, 1)), 0.8, f"{pin:.0f}"))

    # ---- 12) Charm: samay beetne par dealer ka hedge (expiry paas) ----
    gi = {}
    try:
        _z, _t, gi = gex_map(df, spot, expiry)
    except Exception:
        gi = {}
    if dte <= 3:
        dt_ = min(T * 0.5, 1 / (365 * 6))
        _, cde2, *_r = _vr_bs(spot, K, T - dt_, civ / 100, True)
        _, pde2, *_r = _vr_bs(spot, K, T - dt_, piv / 100, False)
        dD = float(np.sum(coi * (cde2 - cde) - poi * (pde2 - pde)))      # dealer: Call long, Put short (GEX jaisa)
        tot = float(np.sum(coi + poi)) or 1.0
        votes.append(("Charm: dealer hedge (samay ke saath)", float(np.tanh(-dD / (0.004 * tot))), 0.8, ""))

    # ---- 12b) Premium flow: paisa (Volume x Premium) kis taraf, bhav ki dishaa ke saath ----
    mc_ = cvol * cl * zn
    mp_ = pvol * pl * zn
    mt = float(mc_.sum() + mp_.sum())
    if mt > 0:
        vm = float(np.clip((np.sum(mc_ * np.sign(cdp)) - np.sum(mp_ * np.sign(pdp))) / mt * 1.5, -1, 1))
        votes.append(("Premium flow (₹ Volume x Premium)", vm, 1.5, f"Call ₹{mc_.sum() / 1e7:,.0f} Cr · Put ₹{mp_.sum() / 1e7:,.0f} Cr"))
        info["money"] = (float(mc_.sum()), float(mp_.sum()))

    # ---- 12c) Vanna: IV ke rukh se dealer ka hedge (IV girne / badhne par dealer kharidega ya bechega) ----
    if "div" in info:
        ivt = (info["div"][0] + info["div"][1]) / 2
        def vanna(sgp):
            sg_ = np.maximum(sgp / 100, 1e-4)
            sq_ = sg_ * math.sqrt(T)
            d1_ = (np.log(spot / K) + (RISK_FREE + sg_ * sg_ / 2) * T) / sq_
            return -np.exp(-d1_ * d1_ / 2) / math.sqrt(2 * math.pi) * (d1_ - sq_) / sg_ / 100
        dDv = float(np.sum(coi * vanna(civ) - poi * vanna(piv)) * ivt)
        tot_ = float(np.sum(coi + poi)) or 1.0
        votes.append(("Vanna: IV ke rukh se dealer hedge", float(np.tanh(-dDv / (0.004 * tot_))), 0.8, f"ATM IV rukh {ivt:+.1f}"))

    # ---- 12d) Flow ki raftaar: pichhli readings mein bias badh raha ya ghat raha ----
    hb = [x[1] for x in (hist or [])]
    if len(hb) >= 4:
        votes.append(("Flow ki raftaar (pichhli readings)", float(np.clip((hb[-1] - hb[-4]) / 25, -1, 1)), 1.0,
                      f"{hb[-4]:+.0f} → {hb[-1]:+.0f}"))

    # ---- 12e) Asaamaanya activity: Volume / OI bahut zyada (aaj ka naya bada khel) ----
    un = []
    for side_, vol_, oi_, doi_, dp_ in (("CE", cvol, coi, cdo, cdp), ("PE", pvol, poi, pdo, pdp)):
        rat = vol_ / np.maximum(oi_, 1)
        med = float(np.median(rat[rat > 0])) if np.any(rat > 0) else 0
        for i in np.argsort(rat)[::-1][:3]:
            if med > 0 and rat[i] >= 2 * med and vol_[i] > 0:
                un.append((float(K[i]), side_, float(rat[i]), float(rat[i] / med), tag(doi_[i], dp_[i])))
    info["unusual"] = sorted(un, key=lambda x: -x[3])[:4]

    # ---- पर्दे के पीछे: शक वाले इशारे (सिर्फ़ चेतावनी, vote नहीं) ----
    dark = []
    for sd_, oi_, doi_, dp_, vol_, ltp_, de_, th_, bq_, aq_, m_ in (
            ("CE", coi, cdo, cdp, cvol, cl, cde, cth, cbq, caq, K > spot),
            ("PE", poi, pdo, pdp, pvol, pl, pde, pth, pbq, paq, K < spot)):
        if not m_.any():
            continue
        i = int(np.argmax(np.where(m_, oi_, -1)))          # सबसे बड़ी OI दीवार
        if doi_[i] > 0 and dp_[i] > 0:
            dark.append(f"🎭 {K[i]:,.0f} {sd_} दीवार पर शक: OI के साथ भाव भी बढ़ा, यानी खरीदार ज़्यादा; इसे पक्की दीवार न मानें")
        elif doi_[i] < 0 and dp_[i] > 0:
            dark.append(f"🏃 {K[i]:,.0f} {sd_} दीवार टूट सकती है: writer पोज़िशन काट रहे हैं")
        pend = (bq_ + aq_) / np.maximum(vol_, 1)
        med = float(np.median(pend[pend > 0])) if np.any(pend > 0) else 0.0
        for j in np.where(zn & (pend > 4 * med) & (bq_ + aq_ > 0))[0][:2] if med > 0 else []:
            dark.append(f"👻 {K[j]:,.0f} {sd_}: order बहुत, सौदे कम (दिखावटी order हो सकते हैं)")
        ch = vol_ / np.maximum(np.abs(doi_), 1)
        j = int(np.argmax(np.where(zn, vol_, -1)))          # सबसे ज़्यादा volume वाली strike
        if vol_[j] > 0 and ch[j] > 20:
            dark.append(f"🔁 {K[j]:,.0f} {sd_}: volume भारी पर OI लगभग वहीं; ज़्यादातर अंदर-बाहर की trading")
        far = m_ & (np.abs(K - spot) >= 3 * step) & (ltp_ > 0) & (doi_ > 0)
        if far.any():
            j = int(np.argmax(np.where(far, vol_, -1)))
            dark.append(f"🎰 {K[j]:,.0f} {sd_} lottery जाल: ITM रहने की संभावना लगभग {abs(de_[j]) * 100:.0f}%, "
                        f"रोज़ का theta ₹{abs(th_[j]):.1f} (भाव ₹{ltp_[j]:.1f})")
    # सच्चाई जाँच: दिखने वाली 2-2 सबसे बड़ी OI दीवारें असली writer की हैं या नहीं
    truth = []
    for sd_, oi_, doi_, dp_, bq_, aq_, div_, m_ in (("CE", coi, cdo, cdp, cbq, caq, dciv, K > spot),
                                                    ("PE", poi, pdo, pdp, pbq, paq, dpiv, K < spot)):
        for i in [j for j in np.argsort(oi_)[::-1] if m_[j] and oi_[j] > 0][:2]:
            tests = [("नई OI जुड़ी", bool(doi_[i] > 0)), ("भाव गिरा (बेचने वाले भारी)", bool(dp_[i] < 0))]
            if bq_[i] + aq_[i] > 0:
                tests.append(("order book में sell ज़्यादा", bool(aq_[i] > bq_[i])))
            if np.isfinite(div_[i]):
                tests.append(("IV घटी", bool(div_[i] < 0)))
            ok_ = sum(t[1] for t in tests)
            res_ = "✅ भरोसे लायक" if ok_ / len(tests) >= 0.75 else "⚠️ अधूरा सबूत" if ok_ / len(tests) >= 0.5 else "❌ भरोसा न करें"
            truth.append(f"{res_}: <b>{K[i]:,.0f} {sd_}</b> ({ok_}/{len(tests)}) · "
                         + " · ".join(("✔ " if v else "✘ ") + n for n, v in tests))
    info["dark"] = truth + dark

    # ---- 12f) Synthetic future (put-call parity): basis fair carry se upar / neeche ----
    near_f = [i for i in near if cl[i] > 0 and pl[i] > 0]
    if len(near_f) >= 3:
        fwd = float(np.median([K[i] + (cl[i] - pl[i]) * math.exp(RISK_FREE * T) for i in near_f]))
        basis, fair = fwd - spot, spot * (math.exp(RISK_FREE * T) - 1)
        votes.append(("Synthetic future ka premium / discount", float(np.clip((basis - fair) / (0.0015 * spot), -1, 1)),
                      1.0, f"basis {basis:+.0f} · fair {fair:+.0f}"))

    # ---- 12g) Phanse hue writer: aaj ki nayi OI ka breakeven toot chuka? (entry = andaaza) ----
    new_c, new_p = np.clip(cdo, 0, None) * zn, np.clip(pdo, 0, None) * zn
    be_c = K + np.where(cpc > 0, (cl + cpc) / 2, cl)
    be_p = K - np.where(ppc > 0, (pl + ppc) / 2, pl)
    tr_c = float(new_c[(spot > be_c) & (cl > 0)].sum() / new_c.sum()) if new_c.sum() > 0 else 0.0
    tr_p = float(new_p[(spot < be_p) & (pl > 0)].sum() / new_p.sum()) if new_p.sum() > 0 else 0.0
    if tr_c > 0 or tr_p > 0:
        votes.append(("Phanse writer (breakeven toota)", float(np.clip((tr_c - tr_p) * 2, -1, 1)), 1.5,
                      f"Call {tr_c * 100:.0f}% · Put {tr_p * 100:.0f}%"))

    wsum = sum(x[2] for x in votes)
    bias = 100.0 * sum(x[1] * x[2] for x in votes) / wsum if wsum else 0.0
    nz = [(x[1], x[2]) for x in votes if abs(x[1]) >= 0.1]
    dirn = 1 if bias > 0 else -1
    agree = (sum(wt for v, wt in nz if np.sign(v) == dirn) / sum(wt for _, wt in nz)) if nz else 0.0
    info.update(votes=votes, bias=bias, agree=agree)
    pos_g = bool(gi.get("pos", True))
    info["regime"] = ("+ve Gamma: range / deewar se palatna" if pos_g else "-ve Gamma: tez chaal, deewar toote to saath")

    # ---- 13) deewar: support / resistance ki taakat ----
    gc, gp = coi * cga, poi * pga
    sellc = np.where(cbq + caq > 0, caq / np.maximum(cbq + caq, 1), 0.5)
    sellp = np.where(pbq + paq > 0, paq / np.maximum(pbq + paq, 1), 0.5)
    above, below = K > spot, K < spot

    def strength(oi, fr, gm, sl, doi, dp, mask):
        s = (0.30 * _vr_n(np.where(mask, oi, 0)) + 0.25 * _vr_n(np.where(mask, np.clip(fr, 0, None), 0))
             + 0.20 * _vr_n(np.where(mask, gm, 0)) + 0.15 * np.where(mask, sl, 0)
             + 0.10 * ((doi > 0) & (dp <= 0) & mask))
        weak = (doi < 0) & (dp > 0) & mask                       # writer bhaag rahe (short covering) = deewar kamzor
        return np.where(weak, s * 0.7, s), weak
    rs, rweak = strength(coi, cdo, gc, sellc, cdo, cdp, above)
    ss, sweak = strength(poi, pdo, gp, sellp, pdo, pdp, below)
    pad = step * 0.2
    res = sorted([(float(K[i]), float(rs[i]), bool(rweak[i])) for i in np.argsort(rs)[::-1][:4] if above[i] and rs[i] > 0.15], key=lambda x: x[0])
    sup = sorted([(float(K[i]), float(ss[i]), bool(sweak[i])) for i in np.argsort(ss)[::-1][:4] if below[i] and ss[i] > 0.15], key=lambda x: -x[0])
    res, sup = res[:3], sup[:3]
    info["levels"] = [("R", *x) for x in res] + [("S", *x) for x in sup]
    sc_ = lambda t: {"Long Buildup": "LB", "Short Buildup": "SB", "Short Covering": "SC", "Long Unwinding": "LU"}.get(t, "—")
    for i in range(len(K)):
        if abs(K[i] - spot) <= 5 * step:
            cbs = float(cbq[i] / (cbq[i] + caq[i]) * 100) if cbq[i] + caq[i] > 0 else None
            pbs = float(pbq[i] / (pbq[i] + paq[i]) * 100) if pbq[i] + paq[i] > 0 else None
            info["table"].append({"k": float(K[i]), "atm": i == ai,
                                  "c": (sc_(tag(cdo[i], cdp[i])), float(cdo[i]), cbs, float(dciv[i]) if np.isfinite(dciv[i]) else None, float(ctv[i])),
                                  "p": (sc_(tag(pdo[i], pdp[i])), float(pdo[i]), pbs, float(dpiv[i]) if np.isfinite(dpiv[i]) else None, float(ptv[i])),
                                  "r": float(rs[i]) if above[i] else None, "s": float(ss[i]) if below[i] else None})

    # ---- 14) market kahan tak: IV range + option prices ki sambhavna (risk-neutral density) ----
    sd_day = spot * a_iv / 100 * math.sqrt(1 / 252)
    rng = {"day": (spot - sd_day, spot + sd_day), "straddle": straddle, "pin": pin}
    try:
        dc = d[(d["Call LTP"] > 0) | (d["Put LTP"] > 0)]
        kk = dc["Strike"].astype(float).values
        disc = np.exp(-RISK_FREE * T)
        cc = np.where(kk >= spot, dc["Call LTP"].values, dc["Put LTP"].values + spot - kk * disc)
        ok = (cc > 0) & np.isfinite(cc)
        kk, cc = kk[ok], cc[ok]
        if len(kk) >= 8:
            cc = np.minimum.accumulate(cc)                        # call bhav strike ke saath ghatna chahiye
            g2 = np.diff(cc, 2) / (np.diff(kk)[:-1] * np.diff(kk)[1:])
            dens = np.clip(g2, 0, None) / disc
            km = kk[1:-1]
            if dens.sum() > 0:
                pdf_ = dens / dens.sum()
                cdf = np.cumsum(pdf_)
                q = lambda p: float(np.interp(p, cdf, km))
                rng.update(e16=q(0.16), e50=q(0.50), e84=q(0.84), mode=float(km[int(np.argmax(pdf_))]),
                           p_up=float(1 - np.interp(spot, km, cdf)))
                rng["cdf"] = (km, cdf)
    except Exception as _hx:
        _dbg("veer_engine", _hx)
    info["rng"] = {k_: v_ for k_, v_ in rng.items() if k_ != "cdf"}

    def p_exp(level, above_):
        if "cdf" not in rng:
            return None
        c_ = float(np.interp(level, *rng["cdf"]))
        return (1 - c_) * 100 if above_ else c_ * 100

    # ---- 15) faisla + plan ----
    side = "BUY" if bias > 0 else "SELL"
    gates = []
    gates.append((f"दिशा का ज़ोर (bias) ≥ {VEER_MIN_BIAS:.0f}", abs(bias) >= VEER_MIN_BIAS, f"{bias:+.0f}"))
    # chaal pehle hi bahut ho chuki ho to peechha mat karo (aaj ki chaal vs IV ka 1-din expected move)
    if s0 and sd_day > 0:
        used = (spot - s0) * dirn / sd_day
        gates.append(("चाल अभी बाकी है (expected move का < 150%)", bool(used < 1.5), f"{used * 100:.0f}%"))
    mv_ = VEER_MIN_VOTES if book else VEER_MIN_VOTES - 1          # order book na ho (purana din) to ek kam
    gates.append((f"तरीकों में सहमति ≥ {VEER_MIN_AGREE * 100:.0f}% (और ≥ {mv_} तरीके)",
                  agree >= VEER_MIN_AGREE and len(nz) >= mv_, f"{agree * 100:.0f}% · {len(nz)} तरीके"))
    hb2 = hb[-2:]
    if len(hb2) == 2:
        stab = all(np.sign(b_) == dirn and abs(b_) >= 20 for b_ in hb2)
        gates.append(("स्थिरता: पिछली 2 readings में भी यही दिशा (≥ 20)", bool(stab), " · ".join(f"{b_:+.0f}" for b_ in hb2)))
    else:
        gates.append(("स्थिरता: पिछली 2 readings में भी यही दिशा (≥ 20)", True, "पहली readings · जाँच अभी नहीं"))
    mine, opp = (sup, res) if side == "BUY" else (res, sup)
    plan = None
    reach = 0.6 * sd_day
    buf = max(step * 0.4, 0.2 * sd_day)
    ent_l = mine[0] if mine else None
    gates.append(("पास में मज़बूत दीवार (एंट्री / SL के लिए)", ent_l is not None and abs(ent_l[0] - spot) <= reach + step,
                  f"{ent_l[0]:.0f} · ताक़त {ent_l[1] * 100:.0f}%" if ent_l else "नहीं मिली"))
    if ent_l is not None:
        lv = ent_l[0]
        if side == "BUY":
            ent = spot if spot - lv <= 0.35 * sd_day else lv + pad
            sl = lv - buf
        else:
            ent = spot if lv - spot <= 0.35 * sd_day else lv - pad
            sl = lv + buf
        risk = abs(ent - sl)
        tgs = []
        for k_, s_, wk_ in opp:
            tp = k_ - pad if side == "BUY" else k_ + pad
            dist = (tp - ent) if side == "BUY" else (ent - tp)
            if dist <= 0:
                continue
            if risk > 0 and dist / risk >= VEER_MIN_RR:
                tgs.append(tp)
            elif s_ >= 0.7 and not wk_ and not tgs:              # beech mein mazboot (aur kamzor nahi) deewar = rasta band
                break
        if not tgs and risk > 0 and opp == [] and "e84" in rng:
            far = rng["e84"] if side == "BUY" else rng["e16"]
            if abs(far - ent) / risk >= VEER_MIN_RR:
                tgs.append(far)
        if tgs:
            plan = {"ent": float(ent), "sl": float(sl), "tg": [float(t) for t in tgs[:2]],
                    "rr": abs(tgs[0] - ent) / risk, "wait": abs(spot - ent)}
    gates.append((f"टारगेट तक जोखिम:फ़ायदा ≥ 1:{VEER_MIN_RR} (बीच में मज़बूत दीवार नहीं)", plan is not None,
                  f"1:{plan['rr']:.1f}" if plan else "ऐसा टारगेट नहीं"))
    ptouch = None
    if plan:
        ptouch = touch_prob(spot, plan["tg"][0], a_iv, max(dte, 1))
    gates.append(("टारगेट छूने की संभावना ≥ 35% (IV से)", ptouch is not None and ptouch >= 35, f"{ptouch:.0f}%" if ptouch is not None else "—"))
    gates.append(("भाव एंट्री के पहुँच में", plan is not None and plan["wait"] <= reach, f"{plan['wait']:.0f} pt दूर" if plan else "—"))

    # ---- 16) kaun sa option khareedein (Greeks + theta + spread) ----
    pick = None
    if plan:
        call = side == "BUY"
        ivs, ltp = (civ, cl) if call else (piv, pl)
        bid, ask = (w["Call Bid"].values, w["Call Ask"].values) if call else (w["Put Bid"].values, w["Put Ask"].values)
        hold = min(T * 0.5, 1 / 365)                               # ~1 din ka samay ghata kar
        best = None
        for i in range(len(K)):
            if ltp[i] <= 0 or abs(K[i] - spot) > 4 * step:
                continue
            p_t = float(_vr_bs(plan["tg"][0], [K[i]], T - hold, [ivs[i] / 100], call)[0][0])
            p_s = float(_vr_bs(plan["sl"], [K[i]], T - hold, [ivs[i] / 100], call)[0][0])
            p_e = float(ltp[i]) if plan["wait"] <= pad else float(_vr_bs(plan["ent"], [K[i]], T, [ivs[i] / 100], call)[0][0])
            gain, loss = p_t - p_e, p_e - p_s
            if gain <= 0 or loss <= 0:
                continue
            spr = float((ask[i] - bid[i]) / ltp[i]) if ask[i] > bid[i] > 0 else 0.05
            de_ = float(abs((cde if call else pde)[i]))
            th_ = abs((cth if call else pth)[i]) / p_e
            sc = gain / loss - 3 * spr - 2 * th_ - (0.5 if not 0.3 <= de_ <= 0.7 else 0)
            if best is None or sc > best[0]:
                best = (sc, i, p_t, p_s, spr, de_, th_, p_e)
        if best:
            sc, i, p_t, p_s, spr, de_, th_, p_e = best
            pick = {"name": f"{K[i]:.0f} {'CE' if call else 'PE'}", "ltp": float(ltp[i]), "ent": p_e, "sl": float(max(p_s, 0.05)),
                    "tg": float(p_t), "delta": de_, "theta": float((cth if call else pth)[i]), "spread": spr * 100,
                    "iv": float(ivs[i]), "tv": float((ctv if call else ptv)[i]),
                    "be": abs(float((cth if call else pth)[i])) / max(de_, 0.05),
                    "tg2": (float(_vr_bs(plan["tg"][1], [K[i]], T - hold, [ivs[i] / 100], call)[0][0]) if len(plan["tg"]) > 1 else None)}
    info["pick"] = pick
    gates.append(("Option liquid (bid-ask spread ≤ 3%)", bool(pick is not None and pick["spread"] <= 3),
                  f"{pick['name']} · {pick['spread']:.1f}%" if pick else "—"))
    info["gates"] = gates
    ok = all(g[1] for g in gates)
    info["levels"] = [(sd_, k_, s_, wk_, touch_prob(spot, k_, a_iv, max(dte, 1))) for sd_, k_, s_, wk_ in info["levels"]]
    if plan:
        lvl = ent_l[0]
        info["exit"] = [f"SL: भाव {plan['sl']:,.0f} के पार बंद हो" + (f" (option ~{pick['sl']:.1f})" if pick else ""),
                        f"T1 {plan['tg'][0]:,.0f} पर आधा मुनाफ़ा बुक करें, बाकी का SL एंट्री पर" + (f" (option ~{pick['tg']:.1f})" if pick else ""),
                        f"Bias {'0 से नीचे' if side == 'BUY' else '0 से ऊपर'} चला जाए तो तुरंत निकलें",
                        f"{lvl:,.0f} की दीवार पर ⚠ 'कमज़ोर' दिखे (writers भागें) तो निकलें",
                        (f"Theta: option हर दिन ~{abs(pick['theta']):.1f} घटेगा, यानी रोज़ कम से कम {pick['be']:.0f} pt चाल चाहिए" if pick else "")]
        info["exit"] = [x for x in info["exit"] if x]

    # ---- 17) chart ke zone ----
    zones = []
    for sd_, lst in (("R", res), ("S", sup)):
        for i, (k_, s_, wk_) in enumerate(lst, 1):
            col = "#dc2626" if sd_ == "R" else "#16a34a"
            pe = p_exp(k_, sd_ == "R")
            zones.append({"name": f"VEER {sd_}{i}", "sup": sd_ == "R", "full": (k_ - pad, k_ + pad), "s": int(round(s_ * 5)),
                          "color": col, "alpha": 0.08 + 0.25 * s_,
                          "lab": f"🦁 {'रेज़िस्टेंस' if sd_ == 'R' else 'सपोर्ट'} {i} · {k_:.0f} · ताक़त {s_ * 100:.0f}%"
                                 + (" · ⚠ कमज़ोर हो रही" if wk_ else "") + (f" · expiry {pe:.0f}%" if pe is not None else "")
                                 + (f" · छूना {touch_prob(spot, k_, a_iv, max(dte, 1)):.0f}%" if touch_prob(spot, k_, a_iv, max(dte, 1)) is not None else "")})
    lo_d, hi_d = rng["day"]
    zones.append({"name": "VEER दिन range", "sup": False, "full": (lo_d - pad * 0.3, lo_d + pad * 0.3), "s": 0, "color": "#64748b",
                  "alpha": 0.10, "lab": f"🦁 आज की IV range नीचे {lo_d:.0f}"})
    zones.append({"name": "VEER दिन range", "sup": True, "full": (hi_d - pad * 0.3, hi_d + pad * 0.3), "s": 0, "color": "#64748b",
                  "alpha": 0.10, "lab": f"🦁 आज की IV range ऊपर {hi_d:.0f}"})
    if "e16" in rng:
        zones.append({"name": "VEER expiry", "sup": False, "full": (rng["e16"] - pad * 0.3, rng["e16"] + pad * 0.3), "s": 0,
                      "color": "#7c3aed", "alpha": 0.10, "lab": f"🦁 Expiry 68% range नीचे {rng['e16']:.0f}"})
        zones.append({"name": "VEER expiry", "sup": True, "full": (rng["e84"] - pad * 0.3, rng["e84"] + pad * 0.3), "s": 0,
                      "color": "#7c3aed", "alpha": 0.10, "lab": f"🦁 Expiry 68% range ऊपर {rng['e84']:.0f}"})
    zones.append({"name": "VEER pin", "sup": pin > spot, "full": (pin - pad * 0.4, pin + pad * 0.4), "s": 0, "color": "#8b5cf6",
                  "alpha": 0.12, "lab": f"🦁 Max Pain {pin:.0f}"})
    if gi.get("flip") is not None:
        fl = float(gi["flip"])
        zones.append({"name": "VEER flip", "sup": fl > spot, "full": (fl - pad * 0.4, fl + pad * 0.4), "s": 0, "color": "#0891b2",
                      "alpha": 0.12, "lab": f"🦁 Gamma Flip {fl:.0f}"})
    pl_out = {}
    if ok and plan:
        grade = "A+" if (abs(bias) >= 55 and agree >= 0.8 and ent_l[1] >= 0.6) else "A"
        plan["note"] = f"VEER {grade}" + (f" · {pick['name']}" if pick else "")
        pl_out[side] = plan
        info["grade"], info["verdict"] = grade, side
        up = side == "BUY"
        zones.append({"name": f"VEER {side}", "sup": not up, "full": (plan["ent"] - pad * 0.5, plan["ent"] + pad * 0.5),
                      "s": 9, "color": "#15803d" if up else "#b91c1c", "alpha": 0.30, "arrow": "up" if up else "down",
                      "to": plan["tg"][0], "sl": plan["sl"], "slot": 0,
                      "lab": f"🦁 VEER {side} {grade} · एंट्री {plan['ent']:.0f} · SL {plan['sl']:.0f} · T {plan['tg'][0]:.0f} · 1:{plan['rr']:.1f}"
                             + (f" · {pick['name']} @{pick['ent']:.0f}" if pick else "")})
        info["why"] = (f"भाव एंट्री से {plan['wait']:.0f} pt दूर – पहुँचने का इंतज़ार (limit)" if plan["wait"] > pad
                       else "भाव एंट्री ज़ोन में है")
        title = f"🦁 VEER · {side} {grade} · bias {bias:+.0f} · मेल {agree * 100:.0f}% · सब {len(gates)} गेट ✓"
    else:
        fail = [g[0].split(" (")[0] for g in gates if not g[1]]
        info["why"] = "; ".join(fail[:2])
        title = f"🦁 VEER · WAIT (रुकें) · bias {bias:+.0f} · मेल {agree * 100:.0f}% · {sum(1 for g in gates if g[1])}/{len(gates)} गेट ✓"
    return zones, title, pl_out, info


def veer_book(df, spot):
    """VEER ke liye ATM ke aas-paas ke options ka order book (Buy / Sell qty). {(strike, side): (buy, sell)}"""
    try:
        d = df.copy()
        d["Strike"] = pd.to_numeric(d["Strike"], errors="coerce")
        d = d.sort_values("Strike").reset_index(drop=True)
        i = int((d["Strike"] - float(spot)).abs().idxmin())
        v = d.iloc[max(0, i - VEER_WIN): i + VEER_WIN + 1]
        if "Call Key" not in v.columns:
            return {}
        keys = tuple(k for k in list(v["Call Key"]) + list(v["Put Key"]) if isinstance(k, str) and k)
        q = fetch_buy_sell(keys) if keys else {}
        out = {}
        for _, r in v.iterrows():
            for side in ("Call", "Put"):
                k = r.get(f"{side} Key")
                if k in q:
                    out[(float(r["Strike"]), side)] = q[k]
        return out
    except Exception:
        return {}


def gamma_blast(df, spot, expiry_day, hist, now):
    """Gamma Blast ka MAHAUL: straddle ka phoolna + tez chaal + ATM OI ka bhaagna + expiry. Andaaza hai, pakka signal nahi.
    hist list yahin badalti hai (aakhri 15 minute)."""
    d = df.sort_values("Strike")
    ks = d["Strike"].astype(float).to_numpy()
    atm = int(np.argmin(np.abs(ks - float(spot))))
    snap = {float(r["Strike"]): (float(r["Call LTP"]), float(r["Put LTP"]), float(r["Call OI"]), float(r["Put OI"]))
            for _, r in d.iloc[max(atm - 4, 0):atm + 5].iterrows()}
    hist[:] = [h for h in hist if now - h[0] <= 900]
    if not hist or now - hist[-1][0] >= 10:
        hist.append((now, float(spot), snap))
    k = float(ks[atm])
    old = [h for h in hist if 240 <= now - h[0] <= 660 and k in h[2]]     # 4 se 11 minute purani readings
    if not old:
        return None
    five = min(old, key=lambda h: abs(now - h[0] - 300))
    strad = snap[k][0] + snap[k][1]
    base = min(h[2][k][0] + h[2][k][1] for h in old)
    grow = (strad / base - 1) * 100 if base > 0 else 0.0
    move = float(spot) - five[1]
    near = [x for x in sorted(snap, key=lambda x: abs(x - k))[:5] if x in five[2]]
    drop = {}
    for side, i in (("Call", 2), ("Put", 3)):
        was = sum(five[2][x][i] for x in near)
        drop[side] = (1 - sum(snap[x][i] for x in near) / was) * 100 if was > 0 else 0.0
    side = max(drop, key=drop.get)
    checks = [(30, grow >= 8, f"Straddle {grow:+.0f}% (≥ +8%)"),
              (25, strad > 0 and abs(move) >= 0.25 * strad, f"5 min chaal {move:+.0f} pt (≥ {0.25 * strad:.0f})"),
              (25, drop[side] >= 3, f"ATM {side} OI {-drop[side]:+.1f}% (≤ −3%)"),
              (20, expiry_day, "Aaj expiry hai")]
    score = sum(w for w, ok, _ in checks if ok)
    way = "⬆️ upar" if move > 0 else "⬇️ neeche"
    if expiry_day and score >= 70:
        status = f"🔴 Gamma Blast ka mahaul · abhi jhukav {way}"
    elif score >= 45:
        status = f"🟡 Nazar rakhein · jhukav {way}"
    else:
        status = "🟢 Shant"
    return {"score": score, "status": status, "checks": [(ok, t) for _, ok, t in checks]}


def veer_panel_html(info):
    """VEER: faisla, gate, har tarike ka vote, deewar, kahan buy / sell zyada, range aur option chunav."""
    if not info or not info.get("gates"):
        return "<div style='padding:10px'>VEER: abhi data kam hai.</div>"
    dk = _dark()
    fg = "#e5e7eb" if dk else "#111827"
    v = info["verdict"]
    col = "#16a34a" if v == "BUY" else "#dc2626" if v == "SELL" else "#64748b"
    sec = lambda t: f"<div style='margin-top:8px;font-weight:800;font-size:13px'>{t}</div>"
    row = lambda t: f"<div style='font-size:12.5px;margin:1px 0'>{t}</div>"
    h = (f"<div style='font-size:20px;font-weight:900;color:{col}'>🦁 VEER: "
         f"{'▲ BUY (CE)' if v == 'BUY' else '▼ SELL (PE)' if v == 'SELL' else '⏸ WAIT (रुकें)'}"
         + (f" · ग्रेड {info['grade']}" if info.get("grade") else "") + "</div>")
    if info.get("why"):
        h += f"<div style='font-size:13px;margin:2px 0 4px;opacity:.85'>{info['why']}</div>"
    h += row(f"Bias <b>{info['bias']:+.0f}</b> · सहमति <b>{info['agree'] * 100:.0f}%</b> · {info.get('regime', '')}")
    b_ = max(-100.0, min(100.0, info["bias"]))                    # bias ka meter: -100 (mandi) ... +100 (tezi)
    h += ("<div style='position:relative;height:12px;margin:6px 0 2px;border-radius:6px;"
          "background:linear-gradient(90deg,#dc2626,#f59e0b 40%,#94a3b8 50%,#84cc16 60%,#16a34a)'>"
          f"<div style='position:absolute;left:calc({(b_ + 100) / 2:.1f}% - 3px);top:-3px;width:6px;height:18px;background:{fg};border-radius:3px'></div></div>"
          "<div style='display:flex;justify-content:space-between;font-size:10px;opacity:.7'><span>▼ मंदी -100</span><span>0</span><span>तेज़ी +100 ▲</span></div>")
    hs_ = info.get("hist") or []
    if len(hs_) >= 2:
        h += row("Bias का सफ़र (पिछली readings): " + " → ".join(f"{x:+.0f}" for x in hs_[-8:]))
    pk = info.get("pick")
    if pk:
        h += sec("🎯 कौन सा option")
        h += row(f"<b>{pk['name']}</b> · अभी {pk['ltp']:.1f} · एंट्री ~{pk['ent']:.1f} → SL {pk['sl']:.1f} · टारगेट {pk['tg']:.1f} · Δ {pk['delta']:.2f} · "
                 f"θ {pk['theta']:.1f}/दिन · IV {pk['iv']:.1f}% · Time value {pk['tv']:.1f} · spread {pk['spread']:.1f}%")
        if pk.get("tg2"):
            h += row(f"T2 पर option ~{pk['tg2']:.1f} · theta निकालने के लिए रोज़ ~{pk['be']:.0f} pt चाल चाहिए")
    if info.get("exit"):
        h += sec("🚪 कब निकलें")
        h += "".join(row("• " + x) for x in info["exit"])
    h += sec("✅ जाँच-सूची")
    h += "".join(row(f"{'✅' if ok else '❌'} {nm} <span style='opacity:.7'>· {tx}</span>") for nm, ok, tx in info["gates"])
    h += sec("🧮 हर तरीके का वोट")
    h += "".join(row(f"{'🟢' if x > 0.1 else '🔴' if x < -0.1 else '⚪'} {nm} <span style='opacity:.7'>({x:+.2f} · वज़न {wt:g}"
                     f"{' · ' + tx if tx else ''})</span>") for nm, x, wt, tx in info["votes"])
    r = info.get("rng") or {}
    h += sec("📍 मार्केट कहाँ तक जा सकता है")
    if r.get("day"):
        h += row(f"आज (IV से, ~68%): {r['day'][0]:,.0f} – {r['day'][1]:,.0f}")
    if r.get("straddle"):
        h += row(f"ATM straddle (expiry तक बाज़ार जितनी चाल का दाम दे रहा): ±{r['straddle']:.0f}")
    if r.get("e16") is not None:
        h += row(f"Expiry (option prices की संभावना): 68% {r['e16']:,.0f} – {r['e84']:,.0f} · बीच {r['e50']:,.0f} · "
                 f"सबसे संभावित {r['mode']:,.0f} · ऊपर बंद होने की संभावना {r['p_up'] * 100:.0f}%")
    h += row(f"Max Pain {r.get('pin', 0):,.0f}")
    if info.get("levels"):
        h += sec("🧱 दीवारें (OI + नई OI + Gamma + Sell qty + buildup)")
        h += "".join(row(f"{'🔴 R' if s_ == 'R' else '🟢 S'} {k:,.0f} · ताक़त {st_ * 100:.0f}%"
                         + (f" · छूने की संभावना {tp_:.0f}%" if tp_ is not None else "") + (" · ⚠ writers भाग रहे (कमज़ोर)" if wk else ""))
                     for s_, k, st_, wk, tp_ in info["levels"])
    hv = info.get("heavy") or {}
    if hv:
        h += sec("📊 कहाँ Buy / Sell ज़्यादा (order book)")
        for side in ("Call", "Put"):
            x = hv.get(side) or {}
            if x.get("buy"):
                h += row(f"{side} MAX BUY: <b>{x['buy'][0]:,.0f}</b> · {x['buy'][1] / 1e5:.1f}L qty ({x['buy'][2]:.0f}%)")
            if x.get("sell"):
                h += row(f"{side} MAX SELL: <b>{x['sell'][0]:,.0f}</b> · {x['sell'][1] / 1e5:.1f}L qty ({x['sell'][2]:.0f}%)")
    if info.get("dark"):
        h += sec("🕵️ पर्दे के पीछे (अनुमान, पक्का सबूत नहीं)")
        h += "".join(row(x) for x in info["dark"])
    if info.get("unusual"):
        h += sec("🔥 असामान्य activity (Volume / OI बहुत ज़्यादा)")
        h += "".join(row(f"<b>{k:,.0f} {sd}</b> · Vol/OI {r_:.1f}x (आम से {m_:.1f} गुना) · {t_}") for k, sd, r_, m_, t_ in info["unusual"])
    if info.get("table"):
        h += sec("🗺 Strike heatmap (CE बाएँ · PE दाएँ)")
        def cell(v, good):
            if v is None:
                return "<td>—</td>"
            a = min(abs(v), 1.0)
            c_ = f"rgba(22,163,74,{0.12 + 0.5 * a:.2f})" if good else f"rgba(220,38,38,{0.12 + 0.5 * a:.2f})"
            return f"<td style='background:{c_}'>"
        bull = {"CE": {"LB": 1, "SC": 1, "SB": -1, "LU": -1}, "PE": {"LB": -1, "SC": -1, "SB": 1, "LU": 1}}   # buildup ka bazaar par asar
        bcol = lambda sd, t: "#16a34a" if bull[sd].get(t, 0) > 0 else "#dc2626" if bull[sd].get(t, 0) < 0 else fg
        th_ = "".join(f"<th>{x}</th>" for x in ("Buildup", "OI Chg", "Buy%", "ΔIV", "TV", "Strike", "TV", "ΔIV", "Buy%", "OI Chg", "Buildup", "दीवार"))
        trs = ""
        mx = max([abs(r_["c"][1]) for r_ in info["table"]] + [abs(r_["p"][1]) for r_ in info["table"]] + [1])
        for r_ in info["table"]:
            c, p_ = r_["c"], r_["p"]
            def bsc(x, put=False):                               # Put mein zyada kharid = mandi, isliye ulta rang
                return "<td>—</td>" if x is None else cell((x - 50) / 50, (x < 50) if put else (x >= 50)) + f"{x:.0f}%</td>"
            def ivc(x):
                return "<td>—</td>" if x is None else f"<td>{x:+.1f}</td>"
            wl = (f"<td style='color:#dc2626;font-weight:700'>R {r_['r'] * 100:.0f}%</td>" if r_["r"] is not None and r_["r"] > 0.15
                  else f"<td style='color:#16a34a;font-weight:700'>S {r_['s'] * 100:.0f}%</td>" if r_["s"] is not None and r_["s"] > 0.15 else "<td></td>")
            atm_s = " style='outline:2px solid #f59e0b'" if r_["atm"] else ""
            trs += (f"<tr{atm_s}>"
                    f"<td style='color:{bcol('CE', c[0])};font-weight:700'>{c[0]}</td>"
                    + cell(c[1] / mx, bull["CE"].get(c[0], 0) > 0) + f"{c[1] / 1e5:+.1f}L</td>" + bsc(c[2]) + ivc(c[3]) + f"<td>{c[4]:.0f}</td>"
                    f"<td style='font-weight:900'>{r_['k']:,.0f}</td>"
                    f"<td>{p_[4]:.0f}</td>" + ivc(p_[3]) + bsc(p_[2], True) + cell(p_[1] / mx, bull["PE"].get(p_[0], 0) > 0) + f"{p_[1] / 1e5:+.1f}L</td>"
                    f"<td style='color:{bcol('PE', p_[0])};font-weight:700'>{p_[0]}</td>" + wl + "</tr>")
        h += ("<div style='overflow-x:auto'><table style='border-collapse:collapse;font-size:11.5px;text-align:center;width:100%'>"
              f"<thead><tr style='opacity:.75'>{th_}</tr></thead><tbody>{trs}</tbody></table></div>"
              "<div style='font-size:10.5px;opacity:.7'>LB = Long Buildup · SB = Short Buildup · SC = Short Covering · LU = Long Unwinding · "
              "हरा = बाज़ार के लिए तेज़ी (CE: LB/SC · PE: SB/LU), लाल = मंदी · Buy% = order book में खरीद का हिस्सा · TV = time value</div>")
    return f"<div style='color:{fg};padding:8px 10px;border:1px solid #94a3b8;border-radius:10px'>{h}</div>"






def _pct_txt(p):
    """100 -> 100%, baaki ek dashmlav ke saath (67.4%)."""
    return "100%" if p >= 99.95 else f"{p:.1f}%"


def strike_ladder_html(df, spot, n=12):
    """Chart ke Footprint jaisa strike ladder: bada strike UPAR, chota NEECHE.
    Call Vol + % + tag (laal) | Strike | Put Vol + % + tag (hara).
    % : Call side mein sabse bhari strike = 100%, Put side mein alag sabse bhari strike = 100% (dono side ka alag-alag).
    Peela = spot (ATM), baingni kinara = POC (Call+Put milakar sabse zyada volume), narangi kinara = apni side ka 100% wala."""
    rows = footprint_ladder(df, spot, n)
    if not rows:
        return ""
    rows = sorted(rows, key=lambda r: r[0], reverse=True)               # bada upar, chota neeche
    atm = min(rows, key=lambda r: abs(r[0] - float(spot)))[0]
    poc = max(rows, key=lambda r: r[1] + r[2])[0]
    mc, mp = max([r[1] for r in rows] + [1]), max([r[2] for r in rows] + [1])
    tagc = {"LB": "#15803d", "SC": "#15803d", "SB": "#b91c1c", "LU": "#b91c1c"}      # Call: LB/SC = tezi, SB/LU = mandi
    tagp = {"LB": "#b91c1c", "SC": "#b91c1c", "SB": "#15803d", "LU": "#15803d"}      # Put ulta
    out = ["<div style='margin-top:8px;padding:8px;border:1px solid #cbd5e1;border-radius:10px;font-variant-numeric:tabular-nums'>",
           "<div style='font-weight:800;font-size:14px;margin-bottom:4px'>🪜 Strike ladder <span style='font-weight:400;color:#64748b;font-size:11.5px'>"
           "▲ bada strike upar · ▼ chota neeche · Call Vol | Strike | Put Vol</span></div>",
           "<table style='width:100%;border-collapse:separate;border-spacing:0 2px;text-align:center;font-size:12.5px'>"]
    for k, cv, pv, ct, pt in rows:
        pc_, pp_ = cv / mc * 100, pv / mp * 100
        a_c, a_p = 0.12 + 0.6 * pc_ / 100, 0.12 + 0.6 * pp_ / 100
        bc = "border:2px solid #f59e0b;" if cv == mc else ""
        bp = "border:2px solid #f59e0b;" if pv == mp else ""
        if k == poc:
            mid = "background:#ede9fe;border:2px solid #7c3aed;font-weight:900"
        elif k == atm:
            mid = "background:#fde68a;font-weight:900"
        else:
            mid = "background:#f1f5f9;font-weight:700"
        out.append(
            "<tr>"
            f"<td style='background:rgba(220,38,38,{a_c:.2f});{bc}padding:4px 5px;border-radius:6px 0 0 6px'><b>{fmt_vol(cv)}</b> "
            f"<span style='font-size:11px'>{_pct_txt(pc_)}</span> <span style='color:{tagc.get(ct, '#64748b')};font-weight:800'>{ct}</span></td>"
            f"<td style='{mid};padding:4px 5px'>{k:.0f}</td>"
            f"<td style='background:rgba(22,163,74,{a_p:.2f});{bp}padding:4px 5px;border-radius:0 6px 6px 0'><b>{fmt_vol(pv)}</b> "
            f"<span style='font-size:11px'>{_pct_txt(pp_)}</span> <span style='color:{tagp.get(pt, '#64748b')};font-weight:800'>{pt}</span></td></tr>")
    out.append("</table><div style='color:#64748b;font-size:11px;margin-top:4px'>% = apni side ki sabse bhari strike ke mukable (Call aur Put ka alag-alag, sabse bhari = 100%) · "
               "narangi kinara = 100% wali · baingni = POC · peela = spot (ATM) · LB Long Buildup · SB Short Buildup · SC Short Covering · "
               "LU Long Unwinding · Volume option chain se (poora din)</div></div>")
    return "".join(out)


def poc_engine(df, spot, hist=None, n=12):
    """🎯 POC Magnet: footprint ke volume se POC + 70% Value Area, spot ki sthiti, POC ka khisakna (migration) aur uska paper-trade plan.
    Wapas: (info, plans). plans = {"BUY"/"SELL": {ent, sl, tg:[..], rr}} (plans_from_zones jaisa, scoreboard mein track hota hai)."""
    rows = footprint_ladder(df, spot, n)                              # ascending strike: [strike, call vol, put vol, tag, tag]
    if len(rows) < 5:
        return None, {}
    spot = float(spot)
    ks = [r[0] for r in rows]
    tot = [r[1] + r[2] for r in rows]
    allt = float(sum(tot))
    if allt <= 0:
        return None, {}
    step = min([b - a for a, b in zip(ks, ks[1:]) if b > a] or [50.0])
    pi = max(range(len(tot)), key=lambda i: tot[i])
    lo = hi = pi
    acc = tot[pi]
    while acc < 0.7 * allt and (lo > 0 or hi < len(ks) - 1):          # chart wale JS jaisa hi Value Area
        u = tot[hi + 1] if hi < len(ks) - 1 else -1
        d = tot[lo - 1] if lo > 0 else -1
        if u >= d:
            hi += 1
            acc += tot[hi]
        else:
            lo -= 1
            acc += tot[lo]
    poc, val, vah = ks[pi], ks[lo], ks[hi]
    cpoc = max(rows, key=lambda r: r[1])[0]                           # Call ki sabse bhari strike (resistance)
    ppoc = max(rows, key=lambda r: r[2])[0]                           # Put ki sabse bhari strike (support)
    tc, tp = sum(r[1] for r in rows), sum(r[2] for r in rows)
    pcr = tp / tc if tc > 0 else 0.0
    # POC kitna khisak chuka (history se)
    mig = 0.0
    hp = [h for h in (hist or [])]
    if hp:
        mig = poc - hp[0][1]
    mdir = "up" if mig >= step else "down" if mig <= -step else "flat"
    w = max(vah - val, step)
    if spot > vah + step * 0.25:
        pos = "above"
    elif spot < val - step * 0.25:
        pos = "below"
    else:
        pos = "inside"
    if pos == "inside":
        verdict = (f"Value Area ke andar: range ka din. POC {poc:,.0f} magnet jaisa kaam karega. "
                   f"VAH {vah:,.0f} ke paas bechna, VAL {val:,.0f} ke paas kharidna theek rehta hai (target POC).")
    elif pos == "above":
        verdict = (f"Spot VA ke upar, POC bhi upar khisak raha ({mig:+.0f}): tezi ko sweekriti mili, VAH {vah:,.0f} tak pullback par kharidari." if mdir == "up"
                   else f"Spot VA ke upar par POC saath nahi aaya: wapas POC {poc:,.0f} tak laut-ne ka chance (fade).")
    else:
        verdict = (f"Spot VA ke neeche, POC bhi neeche khisak raha ({mig:+.0f}): mandi ko sweekriti mili, VAL {val:,.0f} tak uchhaal par bikwali." if mdir == "down"
                   else f"Spot VA ke neeche par POC saath nahi aaya: wapas POC {poc:,.0f} tak uchhalne ka chance (fade).")
    # ---- paper-trade plan ----
    buf = max(spot * 0.0005, 8.0)
    plans = {}

    def mk(side, ent, sl, tg):
        risk = abs(ent - sl)
        if risk <= 0 or (side == "BUY" and not (tg > ent > sl)) or (side == "SELL" and not (tg < ent < sl)):
            return None
        rr = abs(tg - ent) / risk
        return {"ent": round(ent, 2), "sl": round(sl, 2), "tg": [round(tg, 2)], "rr": rr} if rr >= 1.0 else None

    risk_pts = max(buf * 2, 0.25 * w)
    if pos == "inside":                                               # range: VAH par SELL, VAL par BUY, dono ka target POC (intezaar wale plan)
        pl = mk("SELL", max(vah, spot), max(vah, spot) + risk_pts, poc)
        if pl:
            plans["SELL"] = pl
        pl = mk("BUY", min(val, spot), min(val, spot) - risk_pts, poc)
        if pl:
            plans["BUY"] = pl
    elif pos == "above":
        if mdir == "up":
            pl = mk("BUY", min(vah, spot), min(vah, spot) - risk_pts, spot + 0.5 * w + risk_pts)
        else:
            pl = mk("SELL", max(spot, vah), max(spot, vah) + risk_pts, poc)
        if pl:
            plans["BUY" if mdir == "up" else "SELL"] = pl
    else:
        if mdir == "down":
            pl = mk("SELL", max(val, spot), max(val, spot) + risk_pts, spot - 0.5 * w - risk_pts)
        else:
            pl = mk("BUY", min(spot, val), min(spot, val) - risk_pts, poc)
        if pl:
            plans["SELL" if mdir == "down" else "BUY"] = pl
    info = {"poc": poc, "val": val, "vah": vah, "cpoc": cpoc, "ppoc": ppoc, "pcr": pcr, "mig": mig, "mdir": mdir, "pos": pos,
            "verdict": verdict, "dist": spot - poc, "path": [h[1] for h in (hist or [])][-8:], "plans": plans, "step": step}
    return info, plans


def poc_pro_apply(info, df, spot, ana=None, gxi=None, vri=None, n=12):
    """🎯 POC ko option chain ke baaki advance tarikon se milao: OI deewar, naya OI, GEX, Max Pain, ATM straddle range,
    buildup, OI PCR aur VEER bias. Har plan par confluence (kitne tarike usi level par sahmat) ke hisaab se grade A+ / A / B / C lagta hai;
    sirf A+ / A / B plan scoreboard mein track hote hain, C (kamzor) sirf panel mein dikhta hai."""
    if not info:
        return info, {}
    spot = float(spot)
    d = df.sort_values("Strike").reset_index(drop=True)
    ai = int((d["Strike"].astype(float) - spot).abs().idxmin())
    v = d.iloc[max(ai - n, 0): ai + n + 1]
    ks = v["Strike"].astype(float).values
    num = lambda c: pd.to_numeric(v.get(c, 0), errors="coerce").fillna(0.0).values.astype(float)
    coi, poi, cch, pch = num("Call OI"), num("Put OI"), num("Call OI Chg"), num("Put OI Chg")
    up_, dn_ = ks > spot, ks < spot
    pick = lambda arr, m: (float(ks[np.where(m)[0][int(np.argmax(arr[m]))]]) if m.any() and arr[m].max() > 0 else None)
    cwall, pwall = pick(coi, up_), pick(poi, dn_)                       # OI ki deewar
    cfresh, pfresh = pick(cch, up_), pick(pch, dn_)                     # aaj ka naya OI
    mp = None
    try:
        mp = float(str((ana or {}).get("max_pain")).replace(",", ""))
    except Exception as _hx:
        _dbg("poc_pro_apply", _hx)
    pcr_oi = float(poi.sum() / coi.sum()) if coi.sum() > 0 else 0.0
    tc, tp = float(np.clip(cch, 0, None).sum()), float(np.clip(pch, 0, None).sum())
    net_chg = float((pch.sum() - cch.sum()) / (abs(pch.sum()) + abs(cch.sum()))) if (abs(pch.sum()) + abs(cch.sum())) > 0 else 0.0
    gx = gxi or {}
    g_cw = (gx.get("cw") or (None,))[0]
    g_pw = (gx.get("pw") or (None,))[0]
    g_flip, g_pos = gx.get("flip"), gx.get("pos")
    stg = None
    try:
        stg = atm_straddle(d, spot)
    except Exception as _hx:
        _dbg("poc_pro_apply", _hx)
    bull = {"CE": {"LB": 1, "SC": 1, "SB": -1, "LU": -1}, "PE": {"LB": -1, "SC": -1, "SB": 1, "LU": 1}}
    rows = footprint_ladder(df, spot, n)
    bt = [bull["CE"].get(r[3], 0) + bull["PE"].get(r[4], 0) for r in rows]
    bu = (sum(bt) / (2 * len(bt))) if bt else 0.0                      # -1..+1
    vb = float((vri or {}).get("bias", 0.0)) / 100.0
    comp = [("Spot VA mein kahan", {"above": 1, "below": -1, "inside": 0}[info["pos"]], 20),
            ("POC ka khisakna", {"up": 1, "down": -1, "flat": 0}[info["mdir"]], 20),
            ("OI PCR (Put OI ÷ Call OI)", max(-1, min(1, (pcr_oi - 1) / 0.5)), 15),
            ("Naya OI (Put - Call)", max(-1, min(1, net_chg)), 15),
            ("Buildup (LB/SB/SC/LU)", max(-1, min(1, bu * 2)), 10),
            ("VEER bias", max(-1, min(1, vb)), 20 if vri else 0)]
    wsum = sum(w for _, _, w in comp) or 1
    bias = sum(x * w for _, x, w in comp) / wsum * 100
    step = float(info["step"])
    tol = step * 1.5
    near = lambda a, b: a is not None and b is not None and abs(a - b) <= tol

    def conf(level, side):                                             # side: "SELL" (call taraf) / "BUY" (put taraf)
        src = []
        if side == "SELL":
            for nm, lv in (("Call OI deewar", cwall), ("Naya Call OI", cfresh), ("GEX Call wall", g_cw), ("Call POC", info["cpoc"]),
                           ("Straddle upar", stg["hi"] if stg else None)):
                if near(level, lv):
                    src.append(nm)
        else:
            for nm, lv in (("Put OI deewar", pwall), ("Naya Put OI", pfresh), ("GEX Put wall", g_pw), ("Put POC", info["ppoc"]),
                           ("Straddle neeche", stg["lo"] if stg else None)):
                if near(level, lv):
                    src.append(nm)
        return src

    out = {}
    notes = {}
    for sd, pl in info["plans"].items():
        # jis level par plan khada hai, usi par sahmati: entry (VAH / VAL / spot) ke paas
        lv = pl["ent"]
        src = conf(lv, sd)
        sc = len(src)
        aligned = (bias >= 20) if sd == "BUY" else (bias <= -20)
        against = (bias <= -35) if sd == "BUY" else (bias >= 35)
        fade = info["pos"] == "inside" or (info["pos"] == "above" and sd == "SELL") or (info["pos"] == "below" and sd == "BUY")
        if aligned:
            sc += 1
        if g_pos is False and fade:                                    # -ve gamma: palatna (fade) kamzor
            sc -= 1
        grade = "A+" if sc >= 3 else "A" if sc == 2 else "B" if sc == 1 else "C"
        notes[sd] = {"grade": grade, "src": src, "aligned": aligned, "against": against, "fade": fade}
        if grade != "C" and not against:
            pl2 = dict(pl)
            pl2["note"] = f"POC {grade}"
            out[sd] = pl2
    info.update({"cwall": cwall, "pwall": pwall, "cfresh": cfresh, "pfresh": pfresh, "max_pain": mp, "pcr_oi": pcr_oi, "bias": bias,
                 "comp": comp, "g_flip": g_flip, "g_pos": g_pos, "g_cw": g_cw, "g_pw": g_pw, "stg": stg, "pnotes": notes})
    info["plans_all"] = info["plans"]
    info["plans"] = out                                                # ab sirf grade wale plan (tracker bhi inhi ko lega)
    return info, out


def poc_full(df, spot, hist, ana=None, gxi=None, vri=None):
    info, _ = poc_engine(df, float(spot), hist)
    return poc_pro_apply(info, df, spot, ana, gxi, vri)


# ---------------- 🧭 Value Migration Pro: POC Master Guide ke rules (calculation) ----------------
PV_STORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poc_profile_store.json")
_pv_lock = threading.Lock()
PV_KEEP_DAYS = 15


def _pv_load():
    try:
        with open(PV_STORE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _pv_save(s):
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PV_STORE), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
        os.replace(tmp, PV_STORE)
    except Exception as _hx:
        _dbg("_pv_save", _hx)


def _pv_va(prof):
    """{strike: volume} -> (poc, val, vah, strikes, volumes). 70% Value Area, POC se bahar ki taraf (bada pados pehle)."""
    ks = sorted(prof)
    tot = [float(prof[k]) for k in ks]
    allt = sum(tot)
    if len(ks) < 3 or allt <= 0:
        return None
    pi = max(range(len(ks)), key=lambda i: tot[i])
    lo = hi = pi
    acc = tot[pi]
    while acc < 0.7 * allt and (lo > 0 or hi < len(ks) - 1):
        u = tot[hi + 1] if hi < len(ks) - 1 else -1
        d = tot[lo - 1] if lo > 0 else -1
        if u >= d:
            hi += 1
            acc += tot[hi]
        else:
            lo -= 1
            acc += tot[lo]
    return ks[pi], ks[lo], ks[hi], ks, tot


def pv_engine(df, spot, hist, info, inst, day, live=True, n=12):
    """POC & Value Migration Master Guide ke rules ko option chain ke volume profile par lagata hai.
    Wapas: dict (shape, edge, HVN / LVN, dPOC migration, acceptance vs rejection, prev POC, nPOC, composite, IB POC, chop, score).
    Dhyan: yeh option chain ka (Call + Put) strike-wise volume profile hai, asli price-volume profile nahi."""
    if not info:
        return None
    spot = float(spot)
    prof = {}
    for r in footprint_ladder(df, spot, n):
        prof[float(r[0])] = float(r[1]) + float(r[2])
    if len(prof) < 5:
        return None
    step = float(info.get("step") or 50.0)
    now = _ist_now()

    # ---- din ka profile store (live mein hi likhta hai) ----
    store, today = {}, {}
    with _pv_lock:
        store = _pv_load()
        days = store.setdefault(inst, {})
        today = days.setdefault(day, {"prof": {}})
        if live:
            merged = {float(k): float(v) for k, v in today.get("prof", {}).items()}
            merged.update(prof)                                    # chain ka volume din bhar badhta hai: taaza value rakho
            today["prof"] = {str(k): v for k, v in merged.items()}
            today["hi"] = max(float(today.get("hi", spot)), spot)
            today["lo"] = min(float(today.get("lo", spot)), spot)
            vv = _pv_va(merged)
            if vv:
                today["poc"], today["val"], today["vah"] = vv[0], vv[1], vv[2]
            hm = now.hour * 60 + now.minute
            if "ib_poc" not in today and 10 * 60 + 15 <= hm <= 10 * 60 + 45 and vv:
                today["ib_poc"] = vv[0]                            # Initial Balance (9:15-10:15) ke baad ka POC
            for old in sorted(days)[:-PV_KEEP_DAYS]:
                days.pop(old, None)
            _pv_save(store)
    full = {float(k): float(v) for k, v in today.get("prof", {}).items()} or prof
    cur = _pv_va(full) or _pv_va(prof)
    if not cur:
        return None
    poc, val, vah, ks, tot = cur
    allt = float(sum(tot)) or 1.0
    pv_ = {ks[i]: tot[i] for i in range(len(ks))}
    pocv = pv_[poc]

    # ---- profile shape: spike vs broad HVN, HVN / LVN ----
    hvn, lvn = [], []
    for i in range(1, len(ks) - 1):
        if tot[i] >= tot[i - 1] and tot[i] >= tot[i + 1] and tot[i] >= 0.6 * pocv:
            hvn.append(ks[i])
        if tot[i] <= tot[i - 1] and tot[i] <= tot[i + 1] and tot[i] <= 0.4 * pocv:
            lvn.append(ks[i])
    share = pocv / allt
    pi = ks.index(poc)
    nb = [tot[j] for j in (pi - 1, pi + 1) if 0 <= j < len(ks)]
    wide = sum(1 for t in tot if t >= 0.6 * pocv)
    if share >= 0.18 and nb and (sum(nb) / len(nb)) <= 0.5 * pocv:
        shape = "spike"
    elif wide >= 3:
        shape = "broad"
    else:
        shape = "normal"
    wva = max(vah - val, step)
    rel = (poc - val) / wva
    edge = "low" if rel <= 0.25 else "high" if rel >= 0.75 else "mid"
    vwas = sum(k * v for k, v in pv_.items()) / allt                 # volume-weighted average strike (VWAP jaisa)
    vdiff = vwas - poc

    # ---- dPOC migration (history se) ----
    pocs = [float(h[1]) for h in (hist or [])] + [float(info["poc"])]
    spots = [float(h[2]) for h in (hist or [])][-12:] + [spot]
    net = pocs[-1] - pocs[0]
    if len(pocs) < 6:
        mig = "wait"
    elif net >= step:
        mig = "up"
    elif net <= -step:
        mig = "down"
    elif max(pocs) - min(pocs) < step:
        mig = "stall"
    else:
        mig = "drift"
    # ---- acceptance vs rejection (spot ka POC ke saath vyavhaar) ----
    touched = any(abs(s - poc) <= 0.5 * step for s in spots[:-1])
    dist = spot - poc
    if len(spots) < 6:
        ar = "wait"
    elif touched and abs(dist) >= step:
        ar = "reject_up" if dist > 0 else "reject_down"
    elif abs(dist) <= step and (max(spots) - min(spots)) <= 2 * step:
        ar = "accept"
    else:
        ar = "none"
    # ---- breakout validity (guide ka core rule) ----
    pos = info["pos"]
    if pos == "inside":
        brk = "inside"
    elif (pos == "above" and mig == "up") or (pos == "below" and mig == "down"):
        brk = "valid"
    elif mig in ("stall", "drift"):
        brk = "fakeout"
    else:
        brk = "unconfirmed"
    chop = pos == "inside" and mig in ("stall", "wait") and ar in ("accept", "wait", "none")

    # ---- pichhle sessions: prev POC, nPOC, composite ----
    prior = [d for d in sorted(store.get(inst, {})) if d < day][-5:]
    pdat = {d: store[inst][d] for d in prior}
    prev = pdat[prior[-1]] if prior else None
    prev_bias = None
    if prev and prev.get("poc") is not None:
        pp, pl_, ph_ = float(prev["poc"]), float(prev.get("val", prev["poc"])), float(prev.get("vah", prev["poc"]))
        prev_bias = {"poc": pp, "val": pl_, "vah": ph_, "side": "above" if spot > pp + step * 0.25 else "below" if spot < pp - step * 0.25 else "at",
                     "inva": pl_ <= spot <= ph_}
    npoc = []
    for i, d in enumerate(prior):
        pc = pdat[d].get("poc")
        if pc is None:
            continue
        later = [pdat[x] for x in prior[i + 1:]] + [{"hi": today.get("hi", spot), "lo": today.get("lo", spot)}]
        hit = any(float(x.get("lo", 1e18)) <= float(pc) <= float(x.get("hi", -1e18)) for x in later)
        if not hit:
            npoc.append({"lv": float(pc), "age": len(prior) - i, "day": d})
    comp = None
    if prior:
        cp = {}
        for d in prior[-4:] + [day]:
            src = full if d == day else pdat[d].get("prof", {})
            for k, v in src.items():
                cp[float(k)] = cp.get(float(k), 0.0) + float(v)
        cv = _pv_va(cp)
        if cv:
            comp = {"poc": cv[0], "val": cv[1], "vah": cv[2], "days": len(prior[-4:]) + 1,
                    "side": "above" if spot > cv[0] + step * 0.25 else "below" if spot < cv[0] - step * 0.25 else "at"}
    ib = today.get("ib_poc")

    # ---- score (-100 mandi .. +100 tezi) ----
    def sg(x):
        return 1.0 if x > 0 else -1.0 if x < 0 else 0.0
    parts = []
    if brk == "valid":
        parts.append(("Breakout + POC saath", sg(1 if pos == "above" else -1), 30))
    elif brk in ("fakeout", "unconfirmed"):
        parts.append(("Breakout, POC saath nahi (ulta jhukav)", -0.5 * sg(1 if pos == "above" else -1), 30))
    else:
        parts.append(("VA ke andar (beech)", 0.0, 30))
    parts.append(("dPOC khisakna", {"up": 1.0, "down": -1.0}.get(mig, 0.0), 25))
    if prev_bias:
        parts.append(("Pichhle din ka POC", {"above": 1.0, "below": -1.0}.get(prev_bias["side"], 0.0), 10))
    if comp:
        parts.append(("Composite POC", {"above": 1.0, "below": -1.0}.get(comp["side"], 0.0), 15))
    parts.append(("Volume-avg strike vs POC", sg(vdiff) if abs(vdiff) >= step * 0.25 else 0.0, 10))
    if ib is not None:
        parts.append(("IB POC", sg(spot - float(ib)) if abs(spot - float(ib)) >= step * 0.25 else 0.0, 10))
    gpos = info.get("g_pos")
    if pos != "inside" and gpos is not None:                       # -ve gamma breakout ko tez karta hai, +ve gamma wapas kheenchta hai
        parts.append(("Greek (gamma)", sg(1 if pos == "above" else -1) * (-0.5 if gpos else 0.5), 10))
    ws = sum(w for _, _, w in parts) or 1
    score = sum(x * w for _, x, w in parts) / ws * 100
    # ---- stance ----
    if chop:
        stance = ("NO-TRADE / CHOP", "#64748b", "VA ke andar aur POC sthir: beech mein breakout na pakdein, VAH / VAL ke paas hi kaam karein ya trade chhodein.")
    elif brk == "valid":
        stance = ("TREND · breakout sahi", "#15803d" if pos == "above" else "#b91c1c",
                  "Price VA ke bahar aur POC bhi usi disha mein khisak raha: naye prices ko sweekriti mili, pullback par saath chalein.")
    elif brk in ("fakeout", "unconfirmed"):
        stance = ("FAKEOUT KA KHATRA", "#b45309",
                  "Price VA ke bahar par POC saath nahi aaya: breakout peeche mat bhaagein, POC tak wapsi ka dhyan rakhein.")
    else:
        stance = ("RANGE · VA ke andar", "#b45309", f"VAH {vah:,.0f} ke paas bechna, VAL {val:,.0f} ke paas kharidna, target POC {poc:,.0f}.")
    # ---- aas-paas ke level ----
    lv = [("POC", poc), ("VAH", vah), ("VAL", val)]
    lv += [("HVN", x) for x in hvn if x != poc]
    if prev_bias:
        lv.append(("Pichhla POC", prev_bias["poc"]))
    if comp:
        lv.append(("Composite POC", comp["poc"]))
    lv += [(f"nPOC ({x['age']}d)", x["lv"]) for x in npoc]
    ab = sorted([x for x in lv if x[1] > spot + 1e-9], key=lambda x: x[1])[:3]
    be = sorted([x for x in lv if x[1] < spot - 1e-9], key=lambda x: -x[1])[:3]
    lvn_up = min([x for x in lvn if x > spot], default=None)
    lvn_dn = max([x for x in lvn if x < spot], default=None)
    return {"poc": poc, "val": val, "vah": vah, "share": share, "shape": shape, "wide": wide, "edge": edge, "rel": rel,
            "hvn": hvn, "lvn": lvn, "vwas": vwas, "vdiff": vdiff, "mig": mig, "net": net, "ar": ar, "brk": brk, "chop": chop,
            "prev": prev_bias, "npoc": npoc, "comp": comp, "ib": ib, "score": score, "parts": parts, "stance": stance,
            "greek": {"iv": atm_iv(df, spot), "gpos": gpos, "flip": info.get("g_flip"), "stg": info.get("stg")},
            "above": ab, "below": be, "lvn_up": lvn_up, "lvn_dn": lvn_dn, "step": step, "pos": pos, "days": len(prior)}


def pv_panel_html(pv, spot):
    if not pv:
        return ""
    f0 = lambda x: "—" if x is None else f"{float(x):,.0f}"
    sc = pv["score"]
    col = "#15803d" if sc >= 20 else "#b91c1c" if sc <= -20 else "#b45309"
    lab = "tezi" if sc >= 20 else "mandi" if sc <= -20 else "sideways"
    nm, sc_col, why = pv["stance"]
    barp = min(max((sc + 100) / 2, 0), 100)
    bar = ("<div style='position:relative;height:10px;margin:6px 4px 10px;border-radius:5px;background:linear-gradient(90deg,#fecaca,#fef3c7,#bbf7d0)'>"
           f"<div style='position:absolute;left:calc({barp:.0f}% - 5px);top:-2px;width:10px;height:14px;border-radius:3px;background:{col};border:2px solid #fff'></div></div>")
    shape = {"spike": "sharp SPIKE POC (pinpoint reaction)", "broad": f"broad HVN ({pv['wide']} strike, balance zone)", "normal": "normal shape"}[pv["shape"]]
    edge = {"low": "⚠ Poor/Edge POC: VAL ke paas (neeche ki taraf aggressive positioning)", "high": "⚠ Poor/Edge POC: VAH ke paas (upar ki taraf aggressive positioning)",
            "mid": "POC value ke beech mein (balanced)"}[pv["edge"]]
    mig = {"up": "▲ POC upar khisak raha (acceptance)", "down": "▼ POC neeche khisak raha (acceptance)", "stall": "▬ POC atka hua (stalled)",
           "drift": "↔ POC idhar-udhar (saaf disha nahi)", "wait": "data jama ho raha (~3 min)"}[pv["mig"]]
    ar = {"accept": "ACCEPTANCE: price POC ke paas ruk kar naya volume bana raha", "reject_up": "REJECTION: POC chhoo kar upar palta",
          "reject_down": "REJECTION: POC chhoo kar neeche palta", "none": "POC par abhi koi saaf acceptance / rejection nahi", "wait": "data jama ho raha"}[pv["ar"]]
    brk = {"valid": "✅ Breakout valid: VA ke bahar + POC saath", "fakeout": "⛔ Fakeout risk: VA ke bahar par POC sthir / saath nahi",
           "unconfirmed": "⛔ Breakout POC se confirm nahi", "inside": "VA ke andar (breakout nahi)"}[pv["brk"]]
    rows = [f"<div><b>Shape:</b> {shape} · POC volume {pv['share'] * 100:.0f}%</div>",
            f"<div>{edge}</div>",
            f"<div><b>Volume-avg strike</b> {pv['vwas']:,.0f} ({pv['vdiff']:+.0f} POC se) · {'volume upar jama' if pv['vdiff'] > pv['step'] * .25 else 'volume neeche jama' if pv['vdiff'] < -pv['step'] * .25 else 'POC ke saath aligned'}</div>",
            f"<div><b>dPOC:</b> {mig}</div><div><b>POC par:</b> {ar}</div><div><b>Breakout check:</b> {brk}</div>"]
    if pv["prev"]:
        p = pv["prev"]
        rows.append(f"<div><b>Pichhla din:</b> POC {f0(p['poc'])} · VA {f0(p['val'])}–{f0(p['vah'])} · spot POC se {p['side'] == 'above' and 'upar' or p['side'] == 'below' and 'neeche' or 'paas'}"
                    f"{' · VA ke andar' if p['inva'] else ''}</div>")
    else:
        rows.append("<div style='color:#64748b'>Pichhle din ka profile abhi store mein nahi: aaj ka din save ho raha, kal se Prev POC / nPOC / Composite chalenge.</div>")
    if pv["comp"]:
        c = pv["comp"]
        rows.append(f"<div><b>Composite ({c['days']} din):</b> POC {f0(c['poc'])} · VA {f0(c['val'])}–{f0(c['vah'])}</div>")
    if pv["npoc"]:
        rows.append("<div><b>Naked POC (bina chhuye):</b> " + " · ".join(f"{f0(x['lv'])} ({x['age']}d)" for x in pv["npoc"]) + "</div>")
    rows.append(f"<div><b>IB POC:</b> {f0(pv['ib']) if pv['ib'] is not None else '10:15–10:45 ke beech app chalu ho to banta hai'}</div>")
    lv = lambda L: " · ".join(f"{n} {f0(x)}" for n, x in L) or "—"
    gk = pv.get("greek") or {}
    if gk:
        sg_ = gk.get("stg")
        rows.append("<div><b>Greeks:</b> ATM IV " + (f"{gk['iv']:.1f}" if gk.get("iv") else "—") + " · Gamma "
                    + ("+ve (pin / range, breakout kamzor)" if gk.get("gpos") else "-ve (tez trend, breakout tez)" if gk.get("gpos") is not None else "—")
                    + f" · Flip {f0(gk.get('flip'))}"
                    + (f" · Straddle {sg_['lo']:,.0f}–{sg_['hi']:,.0f} · θ {sg_['theta']:.1f}/din · ν {sg_['vega']:.1f}" if sg_ else "") + "</div>")
    rows.append(f"<div style='margin-top:3px'>⬆ Upar ke level: {lv(pv['above'])}</div><div>⬇ Neeche ke level: {lv(pv['below'])}</div>")
    if pv["lvn_up"] is not None or pv["lvn_dn"] is not None:
        rows.append(f"<div>⚡ Kam volume (LVN, tez chalne wali jagah): upar {f0(pv['lvn_up'])} · neeche {f0(pv['lvn_dn'])}</div>")
    comps = " · ".join(f"{n} {x * 1:+.1f}" for n, x, w in pv["parts"])
    return ("<div style='margin-top:8px;padding:8px;border:1px solid #99f6e4;border-radius:10px;font-size:13px;line-height:1.5'>"
            f"<div style='font-weight:800;font-size:14px'>🧭 Value Migration Pro <span style='color:{sc_col}'>{nm}</span></div>"
            f"<div style='font-weight:700;color:{col}'>Score {sc:+.0f} ({lab})</div>{bar}"
            + "".join(rows) +
            f"<div style='margin:4px 0;font-weight:700'>{why}</div>"
            f"<div style='color:#64748b;font-size:11px'>Score: {comps}</div>"
            "<div style='color:#64748b;font-size:11px;margin-top:3px'>Yeh option chain (Call + Put) ke strike-wise volume se bana profile hai, asli price-volume profile nahi. Paper analysis hai, salah nahi.</div></div>")


def pv_level_status(L, step, c5, df, mdir, gex=None):
    """Level ka haal: TOOTA (candle close paar + 2 candle tike) / FAKEOUT (paar gaya par wapas andar) / TIKA (level ne roka) / None (abhi test nahi).
    Saath mein option chain se alignment: todne ki disha mein OI badlav (Call / Put) saath hai ya ulta, aur POC ki disha."""
    try:
        if c5 is None or len(c5) < 4:
            return None
        cl = [float(x) for x in c5["close"].tail(12)]
        hi = [float(x) for x in c5["high"].tail(12)]
        lo = [float(x) for x in c5["low"].tail(12)]
        buf = max(step * 0.1, 3.0)
        last, prev = cl[-1], cl[-2]
        came_below = any(c < L - buf for c in cl[:-1])
        came_above = any(c > L + buf for c in cl[:-1])
        st_ = None
        if last > L + buf and prev > L and came_below:
            st_ = "up"
        elif last < L - buf and prev < L and came_above:
            st_ = "down"
        elif max(cl[-4:-1]) > L + buf and last <= L and came_below:
            st_ = "fake_up"
        elif min(cl[-4:-1]) < L - buf and last >= L and came_above:
            st_ = "fake_down"
        elif any(h >= L - buf for h in hi[-6:]) and last < L - buf and not came_above:
            st_ = "held_res"
        elif any(l_ <= L + buf for l_ in lo[-6:]) and last > L + buf and not came_below:
            st_ = "held_sup"
        if st_ is None:
            return None
        d = df.sort_values("Strike")
        k = pd.to_numeric(d["Strike"], errors="coerce").astype(float)
        near = d[(k >= L - step * 1.5) & (k <= L + step * 1.5)]
        cch = float(pd.to_numeric(near.get("Call OI Chg", 0), errors="coerce").fillna(0).sum())
        pch = float(pd.to_numeric(near.get("Put OI Chg", 0), errors="coerce").fillna(0).sum())
        sg = lambda x: 1 if x > 0 else -1 if x < 0 else 0
        if st_ in ("up", "fake_down", "held_sup"):          # tezi ki taraf: Call OI ghate (writer bhaage), Put OI badhe (support bane)
            pts = (1 if sg(cch) <= 0 else -1) + (1 if sg(pch) > 0 else -1)
            dirn = 1
        else:                                               # mandi ki taraf: Put OI ghate, Call OI badhe
            pts = (1 if sg(pch) <= 0 else -1) + (1 if sg(cch) > 0 else -1)
            dirn = -1
        oi = "OI saath ✔" if pts == 2 else "OI aadha ~" if pts == 0 else "OI ulta ✘"
        pc = ("POC ✔" if (mdir == "up" and dirn > 0) or (mdir == "down" and dirn < 0) else
              "POC ulta ✘" if (mdir == "up" and dirn < 0) or (mdir == "down" and dirn > 0) else "POC sthir")
        gk = ""
        if gex:
            if st_ in ("up", "down"):
                gk = " · γ tez ✔" if gex < 0 else " · γ pin ✘"
            else:
                gk = " · γ pin ✔" if gex > 0 else " · γ tez ✘"
        name = {"up": "TOOTA ▲", "down": "TOOTA ▼", "fake_up": "FAKEOUT (upar se wapas)", "fake_down": "FAKEOUT (neeche se wapas)",
                "held_res": "TIKA (resistance ne roka)", "held_sup": "TIKA (support ne roka)"}[st_]
        return f"{name} · {oi} · {pc}{gk}", st_, pts
    except Exception:
        return None


def pv_greeks(df, lv, step):
    """Level ke sabse paas ke strike ka Greek hisaab: Delta (upar rehne ka andaza %), IV, Gamma (GEX: Call - Put), Theta, Vega."""
    try:
        d = df.copy()
        d["_k"] = pd.to_numeric(d["Strike"], errors="coerce").astype(float)
        near = d[(d["_k"] - lv).abs() <= step * 0.75]
        if near.empty:
            return None
        r = near.loc[(near["_k"] - lv).abs().idxmin()]
        num = lambda row, c: float(np.nan_to_num(pd.to_numeric(row.get(c, 0), errors="coerce")))
        ivs = [x for x in (iv_pct(r.get("Call IV", 0)), iv_pct(r.get("Put IV", 0))) if x > 0]
        cd = abs(num(r, "Call Delta"))
        gex = sum(num(x, "Call Gamma") * num(x, "Call OI") - num(x, "Put Gamma") * num(x, "Put OI") for _, x in near.iterrows())
        return {"k": float(r["_k"]), "iv": (sum(ivs) / len(ivs)) if ivs else 0.0, "pab": (cd * 100 if 0 < cd <= 1 else None), "gex": gex,
                "theta": num(r, "Call Theta") + num(r, "Put Theta"), "vega": num(r, "Call Vega") + num(r, "Put Vega")}
    except Exception:
        return None


def _pv_gtxt(g):
    if not g:
        return ""
    t = []
    if g["pab"] is not None:
        t.append(f"Δ{g['pab']:.0f}%")
    if g["iv"] > 0:
        t.append(f"IV{g['iv']:.1f}")
    t.append("γ pin" if g["gex"] > 0 else "γ tez" if g["gex"] < 0 else "γ 0")
    t.append(f"θ{g['theta']:.1f}")
    t.append(f"ν{g['vega']:.1f}")
    return " ".join(t)


def _pv_pct(spot, lv, nx, iv, td):
    """'41% → 25,700 28%': aaj bache samay mein pehle is level tak pahunchne ka % (IV se), phir aage ke agle level tak ka %. Disha ki guarantee nahi."""
    p1 = touch_prob(float(spot), float(lv), iv, td)
    if p1 is None:
        return ""
    out = f" · {p1:.0f}%"
    if nx is not None:
        p2 = touch_prob(float(spot), float(nx), iv, td)
        if p2 is not None:
            out += f" → {nx:,.0f} {p2:.0f}%"
    return out


def _pv_short(df, lv, step, g, stx):
    """Chart label ka chhota hissa: sirf sankhya / nishan. V volume, OI Call/Put, Δ IV γ (+ pin / - tez) θ ν, aur status ke nishan."""
    try:
        d = df.copy()
        d["_k"] = pd.to_numeric(d["Strike"], errors="coerce").astype(float)
        near = d[(d["_k"] - lv).abs() <= step * 0.75]
        gsum = lambda c: float(pd.to_numeric(near.get(c, 0), errors="coerce").fillna(0).sum())
        t = [f"V{fmt_vol(gsum('Call Vol') + gsum('Put Vol'))}", f"OI {fmt_vol(gsum('Call OI'))}/{fmt_vol(gsum('Put OI'))}"] if not near.empty else []
        if g:
            gg = []
            if g["pab"] is not None:
                gg.append(f"Δ{g['pab']:.0f}")
            if g["iv"] > 0:
                gg.append(f"IV{g['iv']:.1f}")
            gg.append("γ+" if g["gex"] > 0 else "γ−" if g["gex"] < 0 else "γ0")
            gg.append(f"θ{g['theta']:.0f}")
            gg.append(f"ν{g['vega']:.0f}")
            t.append(" ".join(gg))
        if stx:
            x = stx[0]
            for a_, b_ in (("TOOTA ▲", "TOOTA▲"), ("TOOTA ▼", "TOOTA▼"), (" (upar se wapas)", ""), (" (neeche se wapas)", ""), (" (resistance ne roka)", ""),
                           (" (support ne roka)", ""), ("OI saath ✔", "OI✔"), ("OI aadha ~", "OI~"), ("OI ulta ✘", "OI✘"), ("POC ulta ✘", "POC✘"),
                           ("POC sthir", "POC•"), ("γ tez ✔", "γ✔"), ("γ pin ✔", "γ✔"), ("γ tez ✘", "γ✘"), ("γ pin ✘", "γ✘")):
                x = x.replace(a_, b_)
            t.append(x.replace(" · ", " "))
        return (" · " + " · ".join(t)) if t else ""
    except Exception:
        return ""


def _pv_vo(df, lv, step):
    """Level ke sabse paas ke strike ka (Call + Put) volume aur OI: 'Vol 21Cr · OI C 8L P 27L'. df na ho to khali."""
    try:
        d = df.copy()
        d["_k"] = pd.to_numeric(d["Strike"], errors="coerce").astype(float)
        near = d[(d["_k"] - lv).abs() <= step * 0.75]
        if near.empty:
            return "—"
        g = lambda c: float(pd.to_numeric(near.get(c, 0), errors="coerce").fillna(0).sum())
        return f"Vol {fmt_vol(g('Call Vol') + g('Put Vol'))} · OI C {fmt_vol(g('Call OI'))} P {fmt_vol(g('Put OI'))}"
    except Exception:
        return "—"


def poc_adv_score(info, spot):
    """🎯 POC ADV: POC ke saare advance features ka EK number (-100 .. +100) aur conviction (0-100).
    Features: Value Migration Pro score (dPOC, breakout, acceptance, prev / composite / IB POC) + option-chain bias (OI PCR, naya OI,
    buildup, VEER) + POC magnet kheench (sirf VA ke andar) ; phir Gamma regime se tez / halka. Conviction = dono tarike ek disha mein?
    + POC par kitne level (OI wall, GEX, Max Pain, prev / naked POC, HVN) ek saath + breakout sahi / chop.
    Ye anumaan hai, kisi ka official formula nahi. Paper analysis."""
    if not info:
        return None
    spot = float(spot)
    pv = info.get("pv") or {}
    step = float(info.get("step") or 50.0)
    poc, val, vah = float(info["poc"]), float(info["val"]), float(info["vah"])
    pvs = float(pv.get("score", 0.0)) / 100.0 if pv else None
    bias = float(info.get("bias", 0.0)) / 100.0 if "bias" in info else None
    inside = info.get("pos") == "inside"
    half = max((vah - val) / 2.0, step)
    pull = max(-1.0, min(1.0, (poc - spot) / half))                    # spot POC se neeche -> upar kheench (+), upar -> neeche (-)
    parts = []
    if pvs is not None:
        parts.append(("Value Migration", pvs, 30.0))
    if bias is not None:
        parts.append(("OI + Buildup + VEER", bias, 30.0))
    if inside:
        parts.append(("POC magnet kheench", pull, 15.0))
    if not parts:
        return None
    ws = sum(w for _, _, w in parts)
    raw = sum(x * w for _, x, w in parts) / ws * 100.0
    gp = info.get("g_pos")                                             # +ve gamma: range (halka) / -ve gamma: tez trend
    gm = 1.0 if gp is None else (0.9 if gp else 1.15)
    val_ = max(-100.0, min(100.0, raw * gm))
    # ---- confluence: POC ke paas (1.5 strike) kitne alag level ----
    tol = step * 1.5
    pool = [("OI Call wall", info.get("cwall")), ("OI Put wall", info.get("pwall")), ("Max Pain", info.get("max_pain")),
            ("Gamma Flip", info.get("g_flip")), ("GEX Call", info.get("g_cw")), ("GEX Put", info.get("g_pw")),
            ("Call POC", info.get("cpoc")), ("Put POC", info.get("ppoc"))]
    if pv.get("prev"):
        pool.append(("Pichhla POC", pv["prev"].get("poc")))
    if pv.get("comp"):
        pool.append(("Composite POC", pv["comp"].get("poc")))
    if pv.get("ib") is not None:
        pool.append(("IB POC", pv["ib"]))
    pool += [("nPOC", x.get("lv")) for x in (pv.get("npoc") or [])]
    pool += [("HVN", x) for x in (pv.get("hvn") or []) if x is not None and abs(float(x) - poc) > 1e-9]
    near = []
    for nm, lv in pool:
        try:
            if lv is not None and abs(float(lv) - poc) <= tol:
                near.append(nm)
        except Exception as _hx:
            _dbg("poc_adv_score", _hx)
    nlv = len(near)
    # ---- conviction ----
    conv = 15.0 + min(abs(val_), 60.0) / 60.0 * 30.0 + min(nlv, 5) / 5.0 * 25.0
    if pvs is not None and bias is not None:
        if abs(pvs) >= 0.10 and abs(bias) >= 0.10:
            conv += 20.0 if (pvs > 0) == (bias > 0) else -15.0
    brk = pv.get("brk")
    if brk == "valid":
        conv += 15.0
    elif brk in ("fakeout", "unconfirmed"):
        conv -= 10.0
    if pv.get("chop"):
        conv -= 25.0
    conv = max(0.0, min(100.0, conv))
    if val_ >= 40:
        lab, col = "STRONG TEZI", "#15803d"
    elif val_ >= 15:
        lab, col = "TEZI", "#16a34a"
    elif val_ <= -40:
        lab, col = "STRONG MANDI", "#b91c1c"
    elif val_ <= -15:
        lab, col = "MANDI", "#dc2626"
    else:
        lab, col = "SIDEWAYS", "#b45309"
    if pv.get("chop"):
        lab += " · NO-TRADE"
    return {"v": round(val_, 1), "conv": round(conv, 0), "lab": lab, "col": col, "n": nlv, "near": near, "raw": round(raw, 1), "gm": gm,
            "parts": [(nm, round(x, 2), w) for nm, x, w in parts]}


def poc_plan_view(info, spot):
    """🎯 Chart par dikhane ke liye trade plan: Entry / Exit (SL) / Target + RR + grade.
    Tracked plan (grade A+ / A / B) pehle; na ho to kamzor (C) ya bias-ulta plan bhi 'kamzor' tag ke saath, taaki level dikhe par trade ka dhoka na ho."""
    if not info:
        return []
    spot = float(spot)
    step = float(info.get("step") or 50.0)
    tr = info.get("plans") or {}
    src = tr if tr else (info.get("plans_all") or {})
    notes = info.get("pnotes") or {}
    out = []
    for sd, pl in sorted(src.items()):
        try:
            nt = notes.get(sd, {})
            grade = nt.get("grade") or (str(pl.get("note", ""))[4:] or "-")
            weak = (not tr) or grade == "C" or bool(nt.get("against"))
            out.append({"side": sd, "ent": float(pl["ent"]), "sl": float(pl["sl"]), "tg": float(pl["tg"][0]), "rr": float(pl["rr"]),
                        "grade": grade, "now": abs(float(pl["ent"]) - spot) <= step * 0.25, "weak": bool(weak), "against": bool(nt.get("against"))})
        except Exception:
            continue
    return out


def pv_level_score(df, lv, step, spot, c, g, stx, p1, volmax):
    """⭐ VALUE level ki taaqat (0-100): chart label ke saare features ko jodkar EK number.
    Confluence 25 (kitne level ek jagah) + Volume 20 (chain ke sabse bhari strike se kitna) + OI 15 (level ki rakhwali karne wali side:
    upar wale level par Call OI, neeche wale par Put OI) + Gamma 15 (γ+ pin = level chipakta, γ- = tez toota) + Status 15 (TIKA / FAKEOUT = level chala,
    TOOTA = level toota) + Reach 10 (aaj bache samay mein chhoone ka %). Grade: A+ >=75, A >=60, B >=45, baaki C. Anumaan hai, official formula nahi."""
    try:
        conf = min(float(c.get("w", 0.0)) / 8.0, 1.0)
        volr, oir = 0.5, 0.5
        d = df.copy()
        d["_k"] = pd.to_numeric(d["Strike"], errors="coerce").astype(float)
        near = d[(d["_k"] - lv).abs() <= step * 0.75]
        if not near.empty:
            gs = lambda col: float(pd.to_numeric(near[col], errors="coerce").fillna(0).sum()) if col in near.columns else 0.0
            vol = gs("Call Vol") + gs("Put Vol")
            volr = min(vol / volmax, 1.0) if volmax > 0 else 0.5
            coi, poi = gs("Call OI"), gs("Put OI")
            if coi + poi > 0:
                dom = (coi if lv > float(spot) else poi) / (coi + poi)          # level ki rakhwali karne wali side ka hissa
                oir = max(0.0, min(1.0, (dom - 0.35) / 0.4))
        gam = 0.5
        if g:
            gam = 1.0 if g["gex"] > 0 else 0.0 if g["gex"] < 0 else 0.5
        st = 0.5                                                       # abhi test nahi hua
        if stx:
            st = {"held_res": 1.0, "held_sup": 1.0, "fake_up": 0.8, "fake_down": 0.8, "up": 0.0, "down": 0.0}.get(stx[1], 0.5)
        reach = 0.5 if p1 is None else max(0.0, min(1.0, float(p1) / 100.0))
        parts = [("Confluence", conf, 25), ("Volume", volr, 20), ("OI", oir, 15), ("Gamma", gam, 15), ("Status", st, 15), ("Reach", reach, 10)]
        sc = int(round(sum(x * w for _, x, w in parts)))
        grade = "A+" if sc >= 75 else "A" if sc >= 60 else "B" if sc >= 45 else "C"
        return {"s": sc, "grade": grade, "parts": [(n, round(x, 2), w) for n, x, w in parts]}
    except Exception:
        return None


def pv_chart_zones(info, spot, c5=None, df=None):
    """🧭 VALUE: POC, VA, pichhla / composite / naked / IB POC, HVN, OI deewar, Max Pain, Gamma Flip sab ko jod kar (confluence) chart par
    sirf EK naam ke level dikhata hai. Kitne level ek jagah mile, wahi us level ki taaqat hai."""
    pvx = (info or {}).get("pv")
    if not info or not pvx:
        return [], ""
    spot = float(spot)
    st_ = float(info["step"])
    pad = st_ * 0.08
    src = [(info["poc"], 3.0, "POC"), (info["vah"], 2.0, "VAH"), (info["val"], 2.0, "VAL"), (info.get("cpoc"), 1.0, "CallPOC"),
           (info.get("ppoc"), 1.0, "PutPOC"), (info.get("cwall"), 2.0, "CallOI-wall"), (info.get("pwall"), 2.0, "PutOI-wall"),
           (info.get("max_pain"), 2.0, "MaxPain"), (info.get("g_flip"), 2.0, "GammaFlip"), (info.get("g_cw"), 1.0, "GEX-Call"),
           (info.get("g_pw"), 1.0, "GEX-Put")]
    p_ = pvx.get("prev")
    if p_:
        src += [(p_["poc"], 2.0, "PrevPOC"), (p_["vah"], 1.0, "PrevVAH"), (p_["val"], 1.0, "PrevVAL")]
    if pvx.get("comp"):
        src += [(pvx["comp"]["poc"], 3.0, "Composite")]
    if pvx.get("ib") is not None:
        src.append((float(pvx["ib"]), 2.0, "IB-POC"))
    src += [(x["lv"], 3.0, "nPOC") for x in (pvx.get("npoc") or [])]
    src += [(x, 1.5, "HVN") for x in (pvx.get("hvn") or [])]
    src = sorted((float(a), w, nm) for a, w, nm in src if a is not None)
    cl = []
    for a, w, nm in src:
        if cl and a - cl[-1]["hi"] <= st_ * 1.5 and a - cl[-1]["lo"] <= st_ * 3:
            c = cl[-1]
            c["w"] += w
            c["n"] += 1
            c["sum"] += a * w
            c["hi"] = a
            if nm not in c["nm"]:
                c["nm"].append(nm)
        else:
            cl.append({"w": w, "n": 1, "sum": a * w, "hi": a, "lo": a, "nm": [nm]})
    for c in cl:
        c["lv"] = c["sum"] / c["w"]
    cl = [c for c in cl if c["n"] >= 2 or c["w"] >= 3]
    above = sorted([c for c in cl if c["lv"] > spot], key=lambda c: c["lv"])[:3]
    below = sorted([c for c in cl if c["lv"] <= spot], key=lambda c: -c["lv"])[:3]
    pick = above + below
    if not pick:
        return [], ""
    iv_ = 0.0
    try:
        iv_ = atm_iv(df, spot) if df is not None else 0.0
    except Exception as _hx:
        _dbg("pv_chart_zones", _hx)
    nw_ = _ist_now()
    mleft = 15 * 60 + 30 - (nw_.hour * 60 + nw_.minute)
    td_ = max(mleft, 5) / 375.0 if 0 < mleft < 375 else 1.0           # aaj bacha hua samay (market band ho to poora agla din)
    allab = sorted([c for c in cl if c["lv"] > spot], key=lambda c: c["lv"])
    allbe = sorted([c for c in cl if c["lv"] <= spot], key=lambda c: -c["lv"])

    def _nx(c):
        lst = allab if c["lv"] > spot else allbe
        for k_, x_ in enumerate(lst):
            if x_ is c:
                return lst[k_ + 1]["lv"] if k_ + 1 < len(lst) else None
        return None
    volmax = 0.0
    if df is not None:
        try:                                                           # chain ki sabse bhari strike ka (Call + Put) volume
            _cv = pd.to_numeric(df["Call Vol"], errors="coerce").fillna(0) if "Call Vol" in df.columns else 0
            _pv = pd.to_numeric(df["Put Vol"], errors="coerce").fillna(0) if "Put Vol" in df.columns else 0
            volmax = float(np.max(np.asarray(_cv + _pv, dtype=float)))
        except Exception:
            volmax = 0.0
    for c in pick:                                                     # har level ka Greek / status / ⭐ taaqat
        c["_gk"] = pv_greeks(df, c["lv"], st_) if df is not None else None
        c["_stx"] = (pv_level_status(c["lv"], st_, c5, df, info.get("mdir"), (c["_gk"] or {}).get("gex"))
                     if (c5 is not None and df is not None) else None)
        c["_p1"] = touch_prob(float(spot), float(c["lv"]), iv_, td_)
        c["_ls"] = (pv_level_score(df, c["lv"], st_, spot, c, c["_gk"], c["_stx"], c["_p1"], volmax) if df is not None else None)
    top = max(pick, key=lambda c: ((c["_ls"] or {}).get("s", 0), c["w"]))      # purple = sabse zyada ⭐ wala level
    zs = []
    for c in pick:
        up = c["lv"] > spot
        strong = c is top
        ls_ = c["_ls"]
        star = f" ⭐{ls_['s']}{ls_['grade'] if ls_['grade'] != 'C' else ''}" if ls_ else ""
        zs.append({"name": "VALUE", "sup": up, "full": (c["lv"] - pad, c["lv"] + pad), "s": min(9, int(round(c["w"]))),
                   "color": "#6d28d9" if strong else ("#b91c1c" if up else "#15803d"), "alpha": 0.40 if strong else 0.24,
                   "lab": f"🧭 VALUE {c['lv']:,.0f}{star}" + _pv_pct(spot, c['lv'], _nx(c), iv_, td_) + _pv_short(df, c['lv'], st_, c["_gk"], c["_stx"])})
    return zs, f"🧭 VALUE · {pvx['stance'][0]} {pvx['score']:+.0f} · POC {info['poc']:,.0f}"


def poc_chart_zones(info, spot):
    """🎯 POC chart view ke level: POC, Value Area (VAL-VAH), Call POC / Put POC aur POC plan ke BUY / SELL teer."""
    if not info:
        return [], ""
    st_ = float(info["step"])
    pad = st_ * 0.08
    zs = []
    zs.append({"name": "POC VA", "sup": False, "full": (info["val"], info["vah"]), "s": 0, "color": "#7c3aed", "alpha": 0.07,
               "lab": f"🎯 Value Area {info['val']:,.0f} – {info['vah']:,.0f} (70% volume)"})
    zs.append({"name": "POC", "sup": info["poc"] > float(spot), "full": (info["poc"] - pad, info["poc"] + pad), "s": 5, "color": "#6d28d9", "alpha": 0.35,
               "lab": f"🎯 POC {info['poc']:,.0f} · spot se {info['dist']:+.0f} pt · POC {({'up': '▲ upar', 'down': '▼ neeche', 'flat': 'sthir'})[info['mdir']]}"})
    if info["cpoc"] != info["poc"]:
        zs.append({"name": "Call POC", "sup": True, "full": (info["cpoc"] - pad, info["cpoc"] + pad), "s": 3, "color": "#dc2626", "alpha": 0.25,
                   "lab": f"🎯 Call POC {info['cpoc']:,.0f} · resistance"})
    if info["ppoc"] != info["poc"]:
        zs.append({"name": "Put POC", "sup": False, "full": (info["ppoc"] - pad, info["ppoc"] + pad), "s": 3, "color": "#16a34a", "alpha": 0.25,
                   "lab": f"🎯 Put POC {info['ppoc']:,.0f} · support"})
    for nm_, lv_, col_, lab_ in (("OI Call wall", info.get("cwall"), "#b91c1c", "OI Call deewar"), ("OI Put wall", info.get("pwall"), "#15803d", "OI Put deewar"),
                                 ("Max Pain", info.get("max_pain"), "#0ea5e9", "Max Pain"), ("GEX Flip", info.get("g_flip"), "#7c3aed", "Gamma Flip")):
        if lv_ is not None and abs(lv_ - info["poc"]) > pad:
            zs.append({"name": nm_, "sup": lv_ > float(spot), "full": (lv_ - pad, lv_ + pad), "s": 2, "color": col_, "alpha": 0.18,
                       "lab": f"🎯 {lab_} {lv_:,.0f}"})
    for i_, (sd, pl) in enumerate(sorted(info["plans"].items())):
        up = sd == "BUY"
        zs.append({"name": f"POC {sd}", "sup": not up, "full": (pl["ent"] - pad, pl["ent"] + pad), "s": 9, "color": "#15803d" if up else "#b91c1c",
                   "alpha": 0.30, "arrow": "up" if up else "down", "to": pl["tg"][0], "sl": pl["sl"], "slot": i_,
                   "lab": f"🎯 POC {sd} {pl.get('note', '')[4:]} · एंट्री {pl['ent']:.0f} · SL {pl['sl']:.0f} · T {pl['tg'][0]:.0f} · 1:{pl['rr']:.1f}"})
    pvx = info.get("pv") or {}
    if pvx.get("comp") and abs(pvx["comp"]["poc"] - info["poc"]) > pad:
        zs.append({"name": "Composite POC", "sup": pvx["comp"]["poc"] > float(spot), "full": (pvx["comp"]["poc"] - pad, pvx["comp"]["poc"] + pad), "s": 3,
                   "color": "#0d9488", "alpha": 0.22, "lab": f"🧭 Composite POC {pvx['comp']['poc']:,.0f} ({pvx['comp']['days']} din)"})
    if pvx:
        pv_p = pvx.get("prev")
        if pv_p:
            for nm_, lv_, lab_ in (("Prev POC", pv_p["poc"], "Pichhla POC"), ("Prev VAH", pv_p["vah"], "Pichhla VAH"), ("Prev VAL", pv_p["val"], "Pichhla VAL")):
                if abs(lv_ - info["poc"]) > pad:
                    zs.append({"name": nm_, "sup": lv_ > float(spot), "full": (lv_ - pad, lv_ + pad), "s": 2, "color": "#0369a1",
                               "alpha": 0.30 if nm_ == "Prev POC" else 0.14, "lab": f"🧭 {lab_} {lv_:,.0f}"})
        if pvx.get("ib") is not None and abs(float(pvx["ib"]) - info["poc"]) > pad:
            zs.append({"name": "IB POC", "sup": float(pvx["ib"]) > float(spot), "full": (float(pvx["ib"]) - pad, float(pvx["ib"]) + pad), "s": 2,
                       "color": "#c2410c", "alpha": 0.22, "lab": f"🧭 IB POC {float(pvx['ib']):,.0f}"})
        for x_ in (pvx.get("hvn") or [])[:4]:
            if abs(x_ - info["poc"]) > pad:
                zs.append({"name": "HVN", "sup": x_ > float(spot), "full": (x_ - pad, x_ + pad), "s": 2, "color": "#7c3aed", "alpha": 0.14,
                           "lab": f"🧭 HVN {x_:,.0f} (volume bhari, price rukta)"})
        for x_ in (pvx.get("lvn") or [])[:4]:
            zs.append({"name": "LVN", "sup": x_ > float(spot), "full": (x_ - st_ * 0.3, x_ + st_ * 0.3), "s": 1, "color": "#f59e0b", "alpha": 0.12,
                       "lab": f"🧭 LVN {x_:,.0f} (kam volume, tez chalta)"})
    for x_ in (pvx.get("npoc") or [])[:3]:
        zs.append({"name": "nPOC", "sup": x_["lv"] > float(spot), "full": (x_["lv"] - pad, x_["lv"] + pad), "s": 3,
                   "color": "#475569", "alpha": 0.22, "lab": f"🧭 nPOC {x_['lv']:,.0f} ({x_['age']} din purana, bina chhuya)"})
    pn = {"above": "VA ke upar", "below": "VA ke neeche", "inside": "VA ke andar"}[info["pos"]]
    stx = (f" · 🧭 {pvx['stance'][0]} {pvx['score']:+.0f}" if pvx else "")
    return zs, f"🎯 POC {info['poc']:,.0f} · VA {info['val']:,.0f}-{info['vah']:,.0f} · {pn}" + stx


def _poc_pro_html(info):
    if "bias" not in info:
        return ""
    f0 = lambda x: "—" if x is None else f"{x:,.0f}"
    b = info["bias"]
    bc = "#15803d" if b >= 15 else "#b91c1c" if b <= -15 else "#b45309"
    bl = "tezi" if b >= 15 else "mandi" if b <= -15 else "sideways"
    h = (f"<div>OI deewar: Call <b>{f0(info['cwall'])}</b> · Put <b>{f0(info['pwall'])}</b> · Naya OI: Call <b>{f0(info['cfresh'])}</b> · Put <b>{f0(info['pfresh'])}</b></div>"
         f"<div>Max Pain <b>{f0(info['max_pain'])}</b> · OI PCR <b>{info['pcr_oi']:.2f}</b> · GEX Flip <b>{f0(info['g_flip'])}</b> "
         f"({'+ve gamma: range' if info['g_pos'] else '-ve gamma: tez trend' if info['g_pos'] is not None else 'nahi mila'})"
         + (f" · Straddle {info['stg']['lo']:,.0f}–{info['stg']['hi']:,.0f}" if info.get("stg") else "") + "</div>"
         f"<div style='margin-top:3px'>Sab tarikon ka bias: <b style='color:{bc}'>{b:+.0f} ({bl})</b> "
         + " · ".join(f"{nm} {x:+.1f}" for nm, x, w in info["comp"] if w) + "</div>")
    for sd, nt in info.get("pnotes", {}).items():
        why = ", ".join(nt["src"]) or "koi OI / GEX level nahi mila"
        tag = "⛔ bias ulta" if nt["against"] else ("track nahi (C)" if nt["grade"] == "C" else "tracked")
        h += (f"<div style='font-size:12px;color:#475569'>{'🟢 BUY' if sd == 'BUY' else '🔴 SELL'} grade <b>{nt['grade']}</b> · sahmati: {why}"
              f"{' · bias saath' if nt['aligned'] else ''} · {tag}</div>")
    return h


def poc_panel_html(info, spot):
    if not info:
        return ""
    sp = float(spot)
    pc = {"above": "#15803d", "below": "#b91c1c", "inside": "#b45309"}[info["pos"]]
    pn = {"above": "VA ke UPAR", "below": "VA ke NEECHE", "inside": "VA ke ANDAR"}[info["pos"]]
    ar = {"up": "▲ upar khisak raha", "down": "▼ neeche khisak raha", "flat": "▬ sthir"}[info["mdir"]]
    path = " → ".join(f"{x:,.0f}" for x in info["path"][-6:]) if len(info["path"]) >= 2 else ""
    w = max(info["vah"] - info["val"], 1.0)
    pos_pct = min(max((sp - info["val"]) / w * 100, -15), 115)                      # VA patti par spot ki jagah
    poc_pct = (info["poc"] - info["val"]) / w * 100
    bar = ("<div style='position:relative;height:14px;margin:8px 6px 14px;border-radius:7px;background:#ede9fe'>"
           f"<div style='position:absolute;left:{poc_pct:.0f}%;top:-3px;width:3px;height:20px;background:#7c3aed'></div>"
           f"<div style='position:absolute;left:calc({pos_pct:.0f}% - 6px);top:0;width:12px;height:14px;border-radius:50%;background:#f59e0b;border:2px solid #fff'></div>"
           f"<div style='position:absolute;left:0;top:16px;font-size:10px;color:#64748b'>VAL {info['val']:,.0f}</div>"
           f"<div style='position:absolute;right:0;top:16px;font-size:10px;color:#64748b'>VAH {info['vah']:,.0f}</div></div>")
    pl = info["plans"]
    plan_txt = "".join(
        f"<div>{'🟢 BUY' if sd == 'BUY' else '🔴 SELL'} · एंट्री {p['ent']:,.0f} · SL {p['sl']:,.0f} · टारगेट {p['tg'][0]:,.0f} · RR {p['rr']:.1f}</div>"
        for sd, p in pl.items()) or "<div style='color:#64748b'>Abhi plan nahi (RR 1 se kam ya jagah saaf nahi).</div>"
    return ("<div style='margin-top:8px;padding:8px;border:1px solid #c4b5fd;border-radius:10px;font-size:13px;line-height:1.5'>"
            f"<div style='font-weight:800;font-size:14px'>🎯 POC Magnet <span style='color:#6d28d9'>POC {info['poc']:,.0f}</span> · "
            f"<span style='color:{pc}'>{pn}</span></div>{bar}"
            f"<div>Spot POC se <b>{info['dist']:+.0f}</b> pts door · POC {ar}"
            + (f" <span style='color:#64748b'>({path})</span>" if path else "") + "</div>"
            f"<div>Call POC (resistance) <b>{info['cpoc']:,.0f}</b> · Put POC (support) <b>{info['ppoc']:,.0f}</b> · Put÷Call volume <b>{info['pcr']:.2f}</b></div>"
            + _poc_pro_html(info) +
            f"<div style='margin:4px 0;font-weight:700'>{info['verdict']}</div>{plan_txt}"
            "<div style='color:#64748b;font-size:11px;margin-top:4px'>Volume option chain se (poora din). Yeh salah nahi hai.</div></div>")




# ---------------- Advanced hisaab: har cheez alag-alag tarikon se ----------------
def adv_swings(c, spot, step, pivot=3):
    """Price action: 30-min candles ke swing low/high; jis bhaav par sabse zyada swing, wahi level."""
    out = {}
    h, l = c["high"].astype(float).values, c["low"].astype(float).values
    for side, arr, pick in (("sup", l, min), ("res", h, max)):
        sw = [float(arr[i]) for i in range(pivot, len(arr) - pivot) if arr[i] == pick(arr[i - pivot:i + pivot + 1])]
        sw = [v for v in sw if (v <= spot if side == "sup" else v >= spot) and abs(v - spot) <= step * TABLE_STRIKES]
        if sw:
            out[side] = max(sw, key=lambda v: (sum(abs(v - w) <= step * 0.3 for w in sw), -abs(v - spot)))
    return out


def adv_methods(df, spot, step, hist30):
    """{"sup": {tarika: level}, "res": {...}}"""
    d = df.sort_values("Strike").reset_index(drop=True)
    near = d[(d["Strike"] - spot).abs() <= step * TABLE_STRIKES]
    out = {"sup": {}, "res": {}}
    swings = adv_swings(hist30, spot, step) if hist30 is not None and not hist30.empty else {}
    for key, side, sign in (("sup", "Put", -1), ("res", "Call", 1)):
        x = near[(near["Strike"] - spot) * sign >= 0]
        if x.empty:
            continue
        oi, vol = x[f"{side} OI"].astype(float), x[f"{side} Vol"].astype(float)
        if oi.max() > 0:
            score = 0.7 * oi / oi.max() + 0.3 * vol / max(vol.max(), 1.0)
            out[key]["OI + Volume"] = float(x.loc[score.idxmax(), "Strike"])
        if vol.max() > 0:
            r = x.loc[vol.idxmax()]
            if float(r[f"{side} LTP"] or 0) > 0:
                out[key]["Premium (EOS/EOR)"] = float(r["Strike"]) + sign * float(r[f"{side} LTP"])
        if f"{side} Gamma" in x.columns:
            gex = x[f"{side} Gamma"].astype(float).abs() * oi
            if gex.max() > 0:
                out[key]["Gamma (GEX)"] = float(x.loc[gex.idxmax(), "Strike"])
        if key in swings:
            out[key]["Price action"] = swings[key]
    return out


def adv_consensus(levels, spot, step):
    """Jo level ek strike gap ke andar hon unhe milao. Sabse zyada tarike wala group (barabar ho to spot ke paas wala)."""
    vals = sorted(levels.values())
    if not vals:
        return None, 0
    groups = [[v for v in vals if 0 <= v - a <= step] for a in vals]
    best = max(groups, key=lambda g: (len(g), -abs(float(np.median(g)) - spot)))
    if len(best) < 2:
        return min(vals, key=lambda v: abs(v - spot)), 1
    return float(np.median(best)), len(best)


def adv_atr(c, n=14):
    """5-minute ATR."""
    if c is None or c.empty:
        return None
    x = c.set_index("time").resample("5min").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    prev = x["close"].shift()
    tr = pd.concat([x["high"] - x["low"], (x["high"] - prev).abs(), (x["low"] - prev).abs()], axis=1).max(axis=1)
    return float(tr.tail(n).mean()) if len(tr) >= n else None


def adv_probability(daily, spot, level, iv, td, sims=20000):
    """[(tarika, chhoone ka %, expiry par level ke paar band hone ka %)]"""
    up = level >= spot
    dist = level / spot - 1
    out = []
    if iv and iv > 0:
        z = abs(math.log(level / spot)) / (iv / 100 * math.sqrt(td / 252))
        out.append(("IV formula", touch_prob(spot, level, iv, td), 100 * (1 - _ncdf(z))))
    if daily is None or len(daily) < 60:
        return out
    h, l, c = (daily[k].astype(float).values for k in ("high", "low", "close"))
    # Purana record: har din se agle td din mein utni doori chali ya nahi
    hit, end = [], []
    for i in range(len(c) - td):
        ext = h[i + 1:i + td + 1].max() if up else l[i + 1:i + td + 1].min()
        a, b = ext / c[i] - 1, c[i + td] / c[i] - 1
        hit.append(a >= dist if up else a <= dist)
        end.append(b >= dist if up else b <= dist)
    out.append(("Purana record", 100 * float(np.mean(hit)), 100 * float(np.mean(end))))
    # Simulation: purane dinon ko random jod kar hazaaron raaste
    rc, rh, rl = c[1:] / c[:-1], h[1:] / c[:-1], l[1:] / c[:-1]
    idx = np.random.default_rng(7).integers(0, len(rc), size=(sims, td))
    path = np.cumprod(rc[idx], axis=1)
    start = np.hstack([np.ones((sims, 1)), path[:, :-1]])
    ext = (start * (rh if up else rl)[idx])
    ext = ext.max(axis=1) - 1 if up else ext.min(axis=1) - 1
    last = path[:, -1] - 1
    out.append(("Simulation", 100 * float(np.mean(ext >= dist if up else ext <= dist)),
                100 * float(np.mean(last >= dist if up else last <= dist))))
    return out


def adv_trade_result(after, level, side, target, stop):
    """level chhoone ke baad pehle target aaya ya stop. side +1 = support se BUY, -1 = resistance se SELL.
    Ek hi candle mein dono hon to stop maano (sakht hisaab). None = chhua hi nahi, "open" = din khatam."""
    touched = False
    for hi, lo in zip(after["high"].astype(float), after["low"].astype(float)):
        first = not touched
        if first:
            if not (lo <= level if side > 0 else hi >= level):
                continue
            touched = True
        if (lo <= level - stop) if side > 0 else (hi >= level + stop):
            return "stop"
        # pehli candle ka target na ginein: pata nahi touch se pehle bana ya baad mein
        if not first and ((hi >= level + target) if side > 0 else (lo <= level - target)):
            return "target"
    return "open" if touched else None


@st.cache_data(ttl=86400, show_spinner=False)
def adv_index_day(key, day_str):
    """Beete din ke index candles (cache: refresh se jaanch rukey to dobara se shuru na ho)."""
    return fetch_candles_for_day(key, date.fromisoformat(day_str))[0]


def adv_backtest(df, step, days):
    """Pichhle dinon mein 9:30 ke data se EOS/EOR banao aur dekho pehla touch palta ya toota. Sirf abhi wali expiry."""
    rules = [("Target bada", step * 0.6, step * 0.4), ("Barabar", step * 0.5, step * 0.5)]
    res = {r[0]: {"target": 0, "stop": 0, "open": 0} for r in rules}
    used, day = 0, today_ist()
    bar = st.progress(0.0, text="Purana data la raha hoon...")
    for tries in range(days * 2):
        if used >= days:
            break
        day -= timedelta(days=1)
        if day.weekday() >= 5:
            continue
        idx = adv_index_day(inst_key, day.isoformat())
        if idx.empty:
            continue
        t0 = pd.Timestamp(datetime.combine(day, dt_time(9, 30)))
        before, after = idx[idx["time"] <= t0], idx[idx["time"] > t0]
        if before.empty or after.empty:
            continue
        sp = float(before["close"].iloc[-1])
        view = df[(df["Strike"] - sp).abs() <= step * 8]
        keys = [k for k in list(view["Call Key"]) + list(view["Put Key"]) if isinstance(k, str) and k]
        with ThreadPoolExecutor(max_workers=4) as ex:
            data = dict(zip(keys, ex.map(lambda k_: fetch_option_day(k_, day.strftime("%Y-%m-%d")), keys)))
        got = False
        for side, col, sign in ((1, "Put", -1), (-1, "Call", 1)):
            best = None
            for _, r in view.iterrows():
                k, h = float(r["Strike"]), data.get(r.get(f"{col} Key"))
                if (k - sp) * sign < 0 or h is None:
                    continue
                upto = h[h["time"] <= t0]
                if upto.empty:
                    continue
                oi, ltp = float(upto["oi"].iloc[-1]), float(upto["close"].iloc[-1])
                if oi > 0 and (best is None or oi > best[0]):
                    best = (oi, k + sign * ltp)
            if best is None or (sp - best[1]) * side <= 0:      # 9:30 par price pehle hi level ke paar
                continue
            got = True
            for name, tg, sl in rules:
                out = adv_trade_result(after, best[1], side, tg, sl)
                if out:
                    res[name][out] += 1
        used += int(got)
        bar.progress(min(used / days, 1.0), text=f"{used}/{days} din ho gaye")
    bar.empty()
    return {"used": used, "rules": rules, "res": res}


ADV_DS_METHODS = ("OI", "Naya OI", "Volume", "Premium paisa", "Gamma")


def adv_demand_supply(df, spot, step):
    """Demand = spot ke niche Put side, Supply = spot ke upar Call side. 5 tarikon se har strike ko ank."""
    near = df[(df["Strike"] - spot).abs() <= step * TABLE_STRIKES]
    out = {}
    for key, side, sign in (("demand", "Put", -1), ("supply", "Call", 1)):
        x = near[(near["Strike"] - spot) * sign >= 0].reset_index(drop=True)
        if x.empty:
            out[key] = {"picks": {}, "zones": []}
            continue
        num = lambda c: pd.to_numeric(x[f"{side} {c}"], errors="coerce").fillna(0.0) if f"{side} {c}" in x.columns else x["Strike"] * 0.0
        raw = {"OI": num("OI"), "Naya OI": num("OI Chg").clip(lower=0), "Volume": num("Vol"),
               "Premium paisa": num("OI") * num("LTP"), "Gamma": num("OI") * num("Gamma").abs()}
        use = {m: v / v.max() for m, v in raw.items() if v.max() > 0}
        if not use:
            out[key] = {"picks": {}, "zones": []}
            continue
        score = sum(use.values()) / len(use) * 100
        picks = {m: float(x.loc[v.idxmax(), "Strike"]) for m, v in use.items()}
        zones = []
        votes = x["Strike"].astype(float).map(lambda k_: sum(v == k_ for v in picks.values()))
        for i in pd.DataFrame({"v": votes, "s": score}).sort_values(["v", "s"], ascending=False).index[:2]:   # pehle vote, phir taakat
            r = x.loc[i]
            k = float(r["Strike"])
            g = lambda c: float(r.get(f"{side} {c}", 0) or 0)
            bid, ask, ltp = g("Bid"), g("Ask"), g("LTP")
            spread = (ask - bid) / ((ask + bid) / 2) * 100 if ask >= bid > 0 else None
            liq = "—" if spread is None else "Achhi" if spread <= 0.5 else "Theek" if spread <= 2 else "Kamzor"
            zones.append({"strike": k, "lo": min(k, k + sign * ltp), "hi": max(k, k + sign * ltp), "score": float(score[i]),
                          "votes": sum(v == k for v in picks.values()), "of": len(use), "liq": liq, "spread": spread,
                          "bq": g("BidQty"), "aq": g("AskQty"), "chg": g("OI Chg")})
        out[key] = {"picks": picks, "zones": zones}
    return out


def adv_demand_supply_view(df, spot, step):
    st.markdown("**⭐ Demand / Supply / Liquidity zone (5 tarike ek saath)**")
    ds = adv_demand_supply(df, spot, step)
    f0 = lambda v: "—" if v is None else f"{v:,.0f}"
    rows = ["| Tarika | Demand (Put) | Supply (Call) |", "|---|---|---|"]
    for m in ADV_DS_METHODS:
        rows.append(f"| {m} | {f0(ds['demand']['picks'].get(m))} | {f0(ds['supply']['picks'].get(m))} |")
    st.markdown("\n".join(rows))
    rows = ["| Zone | Range | Taakat | Tarike mile | OI | Liquidity (spread) | Bid / Ask qty |", "|---|---|---|---|---|---|---|"]
    for key, nm in (("supply", "🔴 Supply"), ("demand", "🟢 Demand")):
        for i, z in enumerate(ds[key]["zones"], 1):
            sp_ = "" if z["spread"] is None else f" ({z['spread']:.1f}%)"
            state = "ban raha ⬆" if z["chg"] > 0 else "ghat raha ⚠️" if z["chg"] < 0 else "sthir"
            qty = f"{z['bq']:,.0f} / {z['aq']:,.0f}" if z["bq"] or z["aq"] else "—"
            rows.append(f"| {nm} {i} · {z['strike']:,.0f} | {z['lo']:,.0f} – {z['hi']:,.0f} | {z['score']:.0f}/100 | "
                        f"{z['votes']}/{z['of']} | {state} | {z['liq']}{sp_} | {qty} |")
    st.markdown("\n".join(rows))
    st.caption("Taakat = paanchon ank ka ausat. Range strike se premium ki doori tak (EOS / EOR). "
               "Liquidity batati hai option aasani se khareed-bech sakte hain ya nahi; ye level ke tikne ki guarantee nahi.")


def adv_volume_kind(row, side):
    """Bhaav (kal ke close se) aur OI badlav se andaza: is strike par zyada kya hua."""
    ltp, prev = float(row.get(f"{side} LTP", 0) or 0), float(row.get(f"{side} PClose", 0) or 0)
    chg = float(row.get(f"{side} OI Chg", 0) or 0)
    if ltp <= 0 or prev <= 0 or ltp == prev or chg == 0:
        return "saaf nahi"
    if chg > 0:
        return "Writing (bikri)" if ltp < prev else "Buying (kharid)"
    return "Short covering" if ltp > prev else "Long unwinding"


def adv_volume_view(df, spot, step):
    """Volume se Demand / Supply: sabse zyada volume wali strike, OI ke muqable volume aur abhi ka taza volume."""
    st.markdown("**📊 Volume se Demand / Supply**")
    near = df[(df["Strike"] - spot).abs() <= step * TABLE_STRIKES]
    now = time.time()
    rows = ["| Zone | Volume | Sabse bade ka % | Volume ÷ OI | Kya ho raha | Matlab | Pichhle 5 min ka volume |", "|---|---|---|---|---|---|---|"]
    for side, nm, sign in (("Call", "🔴 Supply", 1), ("Put", "🟢 Demand", -1)):
        x = near[(near["Strike"] - spot) * sign >= 0]
        if x.empty or float(x[f"{side} Vol"].max() or 0) <= 0:
            continue
        top = float(x[f"{side} Vol"].max())
        for i, (_, r) in enumerate(x.nlargest(2, f"{side} Vol").iterrows(), 1):
            k, vol, oi = float(r["Strike"]), float(r[f"{side} Vol"]), float(r[f"{side} OI"])
            kind = adv_volume_kind(r, side)
            mean = {"Writing (bikri)": "level mazboot ✅", "Buying (kharid)": "level par hamla ⚠️",
                    "Short covering": "level kamzor ⚠️", "Long unwinding": "dabav ghat raha"}.get(kind, "—")
            # taza volume: din ka kul volume har refresh par save karke antar
            key = f"adv_vol_{inst_name}_{expiry_date}_{side}_{k}"
            hist = [h for h in st.session_state.get(key, []) if now - h[0] <= 300] + [(now, vol)]
            st.session_state[key] = hist
            fresh = f"{max(vol - hist[0][1], 0):,.0f} ({(now - hist[0][0]) / 60:.0f} min)" if now - hist[0][0] >= 60 else "jama ho raha"
            rows.append(f"| {nm} {i} · {k:,.0f} | {vol:,.0f} | {vol / top * 100:.0f}% | {'—' if oi <= 0 else f'{vol / oi:.1f}x'} | "
                        f"{kind} | {mean} | {fresh} |")
    st.markdown("\n".join(rows))
    st.caption("Volume mein har sauda ek kharidar aur ek bechne wale ka hota hai, isliye 'Kya ho raha' bhaav aur OI badlav se "
               "lagaya andaza hai. Volume ÷ OI zyada ho to intraday khareed-bikri zyada, tikne wali position kam.")


def adv_greeks(df, spot, step):
    """Har Greek x OI: demand (spot ke niche Put) aur supply (spot ke upar Call) ki sabse badi strike.
    Saath mein net Gamma (Call - Put), jo batata hai bazaar range mein rehne wala hai ya tez chalne wala."""
    near = df[(df["Strike"] - spot).abs() <= step * TABLE_STRIKES].sort_values("Strike")
    num = lambda x, c: pd.to_numeric(x[c], errors="coerce").fillna(0.0)
    out = {"picks": {}, "net": 0.0, "flip": None}
    for g in ("Delta", "Gamma", "Vega", "Theta"):
        out["picks"][g] = {}
        for key, side, sign in (("demand", "Put", -1), ("supply", "Call", 1)):
            x = near[(near["Strike"] - spot) * sign >= 0]
            if x.empty:
                continue
            v = num(x, f"{side} {g}").abs() * num(x, f"{side} OI")
            if v.max() > 0:
                i = v.idxmax()
                out["picks"][g][key] = (float(x.loc[i, "Strike"]), float(v.max() / v.sum() * 100),
                                        abs(float(x.loc[i, f"{side} Delta"] or 0)))
    net = num(near, "Call Gamma").abs() * num(near, "Call OI") - num(near, "Put Gamma").abs() * num(near, "Put OI")
    out["net"] = float(net.sum())
    ks, v = near["Strike"].astype(float).values, net.values
    cross = [(ks[i - 1] + ks[i]) / 2 for i in range(1, len(v)) if v[i - 1] * v[i] < 0]
    if cross:
        out["flip"] = float(min(cross, key=lambda c: abs(c - spot)))
    return out


def adv_greeks_view(df, spot, step):
    st.markdown("**🔬 Greeks se Demand / Supply**")
    g = adv_greeks(df, spot, step)
    kaam = {"Delta": "bechne walon ka direction wala risk", "Gamma": "bhaav yahan chipakne / tez hone ka asar",
            "Vega": "IV badalne ka sabse bada asar", "Theta": "time decay ka sabse bada paisa"}

    def cell(p):
        return "—" if p is None else f"{p[0]:,.0f} ({p[1]:.0f}%)"

    rows = ["| Greek × OI | Demand (Put) | Supply (Call) | Kya batata hai |", "|---|---|---|---|"]
    for name, sides in g["picks"].items():
        rows.append(f"| {name} | {cell(sides.get('demand'))} | {cell(sides.get('supply'))} | {kaam[name]} |")
    st.markdown("\n".join(rows))
    cells = []
    for key, nm in (("demand", "Demand"), ("supply", "Supply")):
        got = [s_[key][0] for s_ in g["picks"].values() if key in s_]
        if got:
            best = max(set(got), key=lambda k: (got.count(k), -abs(k - spot)))
            d_ = next(s_[key][2] for s_ in g["picks"].values() if key in s_ and s_[key][0] == best)
            hold = f", Delta se expiry par tikne ka andaza ~{(1 - d_) * 100:.0f}%" if 0 < d_ < 1 else ""
            cells.append(f"**{nm} {best:,.0f}** ({got.count(best)}/{len(got)} Greek mile{hold})")
    if cells:
        st.markdown("Sehmati: " + " · ".join(cells))
    mood = ("**+ve Gamma**: range mein rehne / level se palatne ka jhukav" if g["net"] > 0
            else "**-ve Gamma**: tez chaal / level tootne ka jhukav" if g["net"] < 0 else "Gamma santulit")
    st.markdown(mood + (f" · Gamma flip lagbhag **{g['flip']:,.0f}**" if g["flip"] else ""))
    st.caption("Ye maan kar chala gaya hai ki Call aur Put zyadatar bechne walon ke paas hain aur dealer ka hedge usi hisaab se hai. "
               "Asal mein kaun kis taraf hai, data nahi batata.")


def adv_chart_zones(df, spot, step, hist30):
    """🧩 MILA ZONE: saare tarikon ko milakar chart ke liye zyada se zyada 2 Supply aur 2 Demand zone.
    Ek jaise tarikon (jaise chaaron Greek) ka ek hi vote ginte hain."""
    ds, gr, lv = adv_demand_supply(df, spot, step), adv_greeks(df, spot, step), adv_methods(df, spot, step, hist30)
    zones = []
    for key, sr, word, col, sign in (("supply", "res", "SUPPLY", "#dc2626", 1), ("demand", "sup", "DEMAND", "#16a34a", -1)):
        pts = []                                                       # (level, parivaar)
        for m, k in ds[key]["picks"].items():
            pts.append((k, "Vol" if m == "Volume" else "Greek" if m == "Gamma" else "OI"))
        pts += [(s_[key][0], "Greek") for s_ in gr["picks"].values() if key in s_]
        for m, fam in (("Premium (EOS/EOR)", "EOS" if sign < 0 else "EOR"), ("Price action", "Price")):
            if m in lv[sr]:
                pts.append((lv[sr][m], fam))
        for i in (1, 2):
            if not pts:
                break
            groups = [[p for p in pts if 0 <= p[0] - a <= step] for a, _ in pts]
            best = max(groups, key=lambda g: (len({f for _, f in g}), len(g), -abs(g[0][0] - spot)))
            vals = [v for v, _ in best]
            mid, pad = (min(vals) + max(vals)) / 2, max((max(vals) - min(vals)) / 2, step * 0.15)
            fams = [f for f in ("OI", "Vol", "Greek", "EOS", "EOR", "Price") if any(f == f_ for _, f_ in best)]
            if i == 2 and len(fams) < 3:      # kamzor doosra zone chart par bheed hi karta hai
                break
            zones.append({"sup": sign > 0, "full": (mid - pad, mid + pad), "color": col, "alpha": 0.24 if i == 1 else 0.12,
                          "lab": f"{word} {mid - pad:.0f}-{mid + pad:.0f}"})
            pts = [p for p in pts if not (mid - pad - step * 0.5 <= p[0] <= mid + pad + step * 0.5)]
    return zones


def render_advanced(df, spot, expiry):
    with st.expander("🧮 Advanced hisaab (alag-alag tarikon se)"):
        if not st.toggle("Hisaab chalu karein", key="adv_on"):
            return
        d = df.sort_values("Strike").reset_index(drop=True)
        step = float(d["Strike"].astype(float).diff().dropna().min() or 50.0)
        spot = float(spot)
        today = today_ist()
        hist30 = fetch_hist_range(inst_key, "30minute", today - timedelta(days=12), today)
        daily = fetch_hist_range(inst_key, "day", today - timedelta(days=400), today)
        five = fetch_hist_range(inst_key, "1minute", today - timedelta(days=7), today)
        live = fetch_candles(inst_key)
        if live[1] == "intraday":
            five = pd.concat([five, live[0]]).drop_duplicates("time").sort_values("time")

        adv_demand_supply_view(d, spot, step)
        adv_volume_view(d, spot, step)
        adv_greeks_view(d, spot, step)
        st.markdown("**1) Support / Resistance**")
        meth = adv_methods(d, spot, step, hist30)
        final = {}
        rows = ["| Tarika | Support | Resistance |", "|---|---|---|"]
        for m in ("OI + Volume", "Premium (EOS/EOR)", "Gamma (GEX)", "Price action"):
            a, b = meth["sup"].get(m), meth["res"].get(m)
            rows.append(f"| {m} | {'—' if a is None else f'{a:,.0f}'} | {'—' if b is None else f'{b:,.0f}'} |")
        cells = []
        for key in ("sup", "res"):
            v, n = adv_consensus(meth[key], spot, step)
            final[key] = (v, n)
            cells.append("—" if v is None else f"**{v:,.0f}** ({n}/{len(meth[key])} mile{'' if n > 1 else ' ⚠️ kamzor'})")
        rows.append(f"| **Sehmati** | {cells[0]} | {cells[1]} |")
        st.markdown("\n".join(rows))
        sup, res = final["sup"][0], final["res"][0]
        if sup is None or res is None or res <= sup:
            st.caption("Dono level saaf nahi mile, aage ka hisaab nahi ho sakta.")
            return

        st.markdown("**2) Entry, Exit, Target**")
        atr = adv_atr(five)
        stops = [("Strike gap", step * 0.4)] + ([("ATR", atr * 1.5)] if atr else [])
        rows = ["| Trade | SL tarika | Entry | Exit (SL) | Target | RR |", "|---|---|---|---|---|---|"]
        for tag, ent, tg, sg in (("BUY", sup, res, -1), ("SELL", res, sup, 1)):
            for nm, buf in stops:
                rr = abs(tg - ent) / buf if buf > 0 else 0
                rows.append(f"| {tag} | {nm} | {ent:,.0f} | {ent + sg * buf:,.0f} | {tg:,.0f} | {rr:.1f}{'' if rr >= 1.5 else ' ⚠️'} |")
        st.markdown("\n".join(rows))
        plans = st.session_state.get("adv_plans") or {}
        for tag, ent in (("BUY", sup), ("SELL", res)):
            got = [(m, float(p[tag]["ent"])) for m, p in plans.items() if p and p.get(tag)]
            if got:
                st.caption(f"{tag} cards se milaan: " + " · ".join(
                    f"{m} {v:,.0f} {'✅' if abs(v - ent) <= step * 0.5 else '⚠️ alag'}" for m, v in got))

        td = trading_days_to(expiry)
        iv = atm_iv(d, spot)
        st.markdown(f"**3) Probability** (expiry tak {td} trading din)")
        rows = ["| Level | Tarika | Chhoone ka % | Paar band hone ka % |", "|---|---|---|---|"]
        for nm, lv in (("Support", sup), ("Resistance", res)):
            if (lv - spot) * (1 if nm == "Resistance" else -1) <= 0:
                rows.append(f"| {nm} {lv:,.0f} | spot is level par / paar hai | — | — |")
                continue
            for m, touch, close in adv_probability(daily, spot, lv, iv, td):
                rows.append(f"| {nm} {lv:,.0f} | {m} | {touch:.0f}% | {close:.0f}% |")
        st.markdown("\n".join(rows))
        st.caption("Purana record aur Simulation ek hi purane data se bante hain, isliye poori tarah alag saboot nahi.")

        st.markdown("**4) Reversal ki jaanch (purane din)**")
        key = f"adv_bt_{inst_name}_{expiry}"
        if st.button("Pichhle 10 din par jaanchein", key="adv_bt_btn"):
            st.session_state[key + "_run"] = True
        if st.session_state.get(key + "_run"):      # app refresh se beech mein ruke to agli baar aage se chalega
            st.session_state[key] = adv_backtest(d, step, 10)
            st.session_state[key + "_run"] = False
        bt = st.session_state.get(key)
        if not bt:
            return
        if not bt["used"]:
            st.caption("Is expiry ke option ka purana data nahi mila.")
            return
        rows = ["| Niyam (target / SL point) | Target | SL | Faisla nahi | Sahi % | Andhe andaze se |", "|---|---|---|---|---|---|"]
        for name, tg, sl in bt["rules"]:
            r = bt["res"][name]
            done = r["target"] + r["stop"]
            win = f"{100 * r['target'] / done:.0f}%" if done else "—"
            rows.append(f"| {name} ({tg:.0f} / {sl:.0f}) | {r['target']} | {r['stop']} | {r['open']} | {win} | ~{100 * sl / (tg + sl):.0f}% |")
        st.markdown("\n".join(rows))
        st.caption(f"{bt['used']} din ka data. Sample bahut chhota hai, ise pakka saboot na maanein. "
                   "'Sahi %' andhe andaze se kaafi upar ho tabhi niyam mein dum hai. Brokerage / slippage shaamil nahi.")


def render_charts(df, spot, ana, n_strikes, height=1250):
    _q = None
    try:
        _q = atm_straddle(df, spot)
        pass                                                          # ATM straddle strip hata diya
    except Exception as _hx:
        _dbg("render_charts", _hx)
    _dr = None
    try:
        _dr = day_range_now(spot)
    except Exception as _hx:
        _dbg("render_charts", _hx)
    try:
        weekly_range_alert(_q, spot, ana)
    except Exception as _hx:
        _dbg("render_charts", _hx)
    mode = "price"          # mode aur timeframe ab chart ke toolbar (Price / OI / Vol / OB, 1m / 5m / 15m) se badalte hain
    tf = 5                  # zone test ke liye default timeframe
    is_hist = chart_day != today_ist()
    if is_hist:
        candles, src, err = fetch_candles_for_day(inst_key, chart_day)
        if not candles.empty:
            candles = candles[candles["time"] <= pd.Timestamp(datetime.combine(chart_day, cur_past_t()))].reset_index(drop=True)
        st.caption(f"📅 {chart_day.strftime('%d-%m-%Y')} {cur_past_t():%H:%M} tak ka chart (candles, zones, OI us samay tak ke).")
    else:
        candles, src, err = fetch_candles(inst_key)
        if not candles.empty:
            st.session_state["day_hi"] = float(candles["high"].max())
            st.session_state["day_lo"] = float(candles["low"].min())
    if candles.empty:
        st.warning(
            "Candle data nahi mila, isliye sirf zones aur levels dikha raha hoon. "
            f"Upstox ka jawab: {err or 'khali'}"
        )
    _sd_df = df
    if fresh_vol_on and not st.session_state.get("_is_past"):
        try:
            _sd_df, _mins = fresh_vol_df(df, st.session_state.setdefault(f"fvol_{inst_name}_{expiry_date}", []), time.time())
            st.caption(f"🔱 Supply/Demand strike: pichhle {_mins} minute ke volume se" if _mins
                       else "🔱 Supply/Demand strike: abhi poore din ke volume se (taaza data 5 minute mein, market band ho to nahi)")
        except Exception as _e:
            st.caption(f"Taaza volume nahi bana: {_e}")
    price_sets, vol_sets = {}, {}
    for t_ in (1, 5, 15):
        if candles.empty:
            cdl = pd.DataFrame({"time": [pd.Timestamp("2000-01-01")], "open": [spot], "high": [spot],
                                "low": [spot], "close": [spot], "volume": [0]})
            xfmt, sig_ = "%H:%M", f"{inst_name}|fake|{t_}"
            br = []
        else:
            if src == "intraday":
                cdl, xfmt = resample_candles(candles, t_), "%H:%M"
                br_c = cdl
                br = breach_check(br_c, ana)
            else:
                cdl, xfmt = candles, "%d %b %H:%M"
                br = []
            sig_ = f"{inst_name}|{t_}|{src}|{len(br)}"
        if t_ == tf:
            st.session_state["breaches"] = br
        price_sets[str(t_)] = price_chart_data(cdl.tail(200), spot, ana, xfmt, sig_ + "|p", False, show_vol_zones, show_oi_zones, br, True)
        vol_sets[str(t_)] = vi_only(price_chart_data(cdl.tail(200), spot, ana, xfmt, sig_ + "|v", False, True, False, br, False),
                                    sd_levels(_sd_df, spot, vi_mode.startswith("IV")))
    oi_data = oi_chart_data(df, spot, min(n_strikes, 15), ana, inst_name, show_vol_zones, show_oi_zones)
    months_s, sw_on, bos_on = render_structure_controls()
    sp_, sv_ = structure_chart_sets_cached(inst_key, months_s, sw_on, bos_on)
    price_sets.update(sp_)
    vol_sets.update(sv_)
    _tf_lbl = st.session_state.get("struct_tf", "1 दिन")
    _tr = structure_trend(inst_key, _tf_lbl, months_s)
    # Smooth chart: har refresh par yeh box kuch der khali hota tha aur chart upar-neeche koodta tha.
    # Isliye pichhla box turant dikha dete hain, naya bante hi badal dete hain (jagah kabhi khali nahi hoti).
    _plan_key = (inst_name, str(chart_day))
    _PM = ["⭐ Confluence", "📈 Price", "Δ GREEK", "🎲 PROB", "🧠 DEEP", "⚡ GEX"]   # sirf andar ke naam; selector hata diya
    _pm = _PM[3]                                                                      # BUY / SELL box ab hamesha PROB se (na ho to Confluence / GEX / Price)
    components.html(plan_shell_html(), height=120)     # BUY / SELL plan yahin dikhega; ye dhancha har refresh par wahi rehta hai
    _plan_push = st.empty()                            # naya plan yahan se andar bhejte hain (jagah fix, element ginti fix)
    _plan_html = ""
    _plan_new = False
    _all_plans = {}
    try:                            # 📈 Price: option-chain ke Volume / OI wale supply-demand zone
        _pz_ = [{"sup": z["side"] == "supply", "full": (float(z["low"]), float(z["high"])), "s": float(z.get("pct", 0))}
                for z in (ana.get("zones") or [])]
        st.session_state["_o3_price"] = [{"lo": float(z["low"]), "hi": float(z["high"]), "res": z["side"] == "supply", "pct": float(z.get("pct", 0))}
                                         for z in (ana.get("zones") or [])]      # 3D chart ke Price button ke liye
        if _pz_:
            _all_plans["Price"] = plans_from_zones(_pz_, spot)
    except Exception as _hx:
        _dbg("render_charts", _hx)
    components.html(zoom_shell_html("price", "-main"), height=height, scrolling=True)
    # mode sirf tab bhejें jab badle, warna page refresh par chart apne aap price mode mein wapas chala jata
    _prev_mode = st.session_state.get("_cmode")
    send_mode = mode if _prev_mode != mode else None
    st.session_state["_cmode"] = mode
    try:
        _liq = liq_chart_data(day_5m_candles(candles, src), float(spot),
                              ana.get("vi") or volume_iv_levels(df, spot, vi_mode.startswith("IV")),
                              poi_levels(df, spot, ana, n_strikes), inst_name)
    except Exception as _e:
        _liq = None
        st.caption(f"Liquidity view nahi bana: {_e}")
    _m1 = _m2 = _cz = _gk = _mg = _dp = _pb = _gx = _vr = _pc = _az = _pg = None
    _gx_info = None
    _pz = _gz = _dx = _mega = None
    _veer_info, _veer_plans = None, {}
    try:
        if _liq:
            # M1 Premium view hata diya (COMBO / MEGA ke hisaab mein M1 ab bhi shamil hai)
            _c5 = day_5m_candles(candles, src)
            _day = _c5["time"].iloc[-1].date()
            _p0 = prev_close_for(_day) if _day == today_ist() else float(spot)   # market band: agle din ke level
            _iv = atm_iv(df, float(spot))
            # M2 IV view hata diya (COMBO / MEGA ke hisaab mein M2 ab bhi shamil hai)
            _combo = ana.get("combo")
            if _combo is None:
                _combo = build_combo(df, spot, ana, n_strikes, _c5)
            add_touch(_combo, float(spot), _iv, trading_days_to(expiry_date))
            _cz = method_chart_data(_liq, _combo, f"COMBO · {_day:%d %b}", "cz")
            _gz, _gn = greek_ranges(df, float(spot), trading_days_to(expiry_date))
            if _gn:
                st.caption("Greek range mein ye tarike nahi ban paaye (data 0 / nahi aaya): " + ", ".join(_gn))
            _gxmap = {"IV": "G-IV", "STR": "G-STR", "Δ16": "G-Δ", "Γ Wall": "G-Γ"}
            _extra = [(_gxmap[z["name"]], z["full"][0], z["full"][1]) for z in _gz if z["name"] in _gxmap]
            _mega = build_combo(df, spot, ana, n_strikes, _c5, extra=_extra, total=9, min_n=3, word_pre="MEGA ")
            add_touch(_mega, float(spot), _iv, trading_days_to(expiry_date))
            _mg = method_chart_data(_liq, _mega, f"MEGA · sab 9 tarike · {_day:%d %b}", "mg")
            try:                                          # PROB ko Greek / DEEP ke level chahiye (unka alag chart ya plan ab nahi)
                _dx, _dinfo = deep_sources(df, float(spot), ana, n_strikes, (float(_q["lo"]), float(_q["hi"])) if _q else None, _dr)
                _dextra = _extra + _dx
                _pz, _ptitle, _pplans = prob_view(df, spot, ana, n_strikes, _dextra, _c5, _iv, trading_days_to(expiry_date))
                st.session_state["_o3_prob"] = [{"lo": float(z["full"][0]), "hi": float(z["full"][1]), "res": bool(z.get("sup")) and not z.get("name"),
                                                 "prob": (None if z.get("prob") is None else float(z["prob"])), "name": z.get("name", "")}
                                                for z in (_pz or [])]      # 3D chart ke PROB button ke liye
                if _pplans:
                    _all_plans["PROB"] = _pplans
                if _pz:
                    _pb = method_chart_data(_liq, _pz, _ptitle + f" · {_day:%d %b}", "pb")
            except Exception as _e2:
                st.caption(f"PROB view nahi bana: {_e2}")
            try:                                          # 🧩 MILA ZONE: saare tarike ek chart par
                _stp = float(df["Strike"].astype(float).sort_values().diff().dropna().min() or 50.0)
                _h30 = fetch_hist_range(inst_key, "30minute", today_ist() - timedelta(days=12), today_ist())
                _azz = adv_chart_zones(df, float(spot), _stp, _h30)
                if _azz:
                    _az = method_chart_data(_liq, _azz, f"🧩 MILA ZONE · 5 mein se kitne mile · {_day:%d %b}", "az")
            except Exception as _eaz:
                st.caption(f"Mila zone nahi bana: {_eaz}")
            try:                                          # ⚡ GEX: dealer gamma map
                _gxz, _gxt, _gxi = gex_map(df, float(spot), expiry_date)
                _gx_info = _gxi
                if _gxz:
                    _gx = method_chart_data(_liq, _gxz, _gxt + f" · {_day:%d %b}", "gx")
                    _gxp = plans_from_zones([z for z in _gxz if z.get("s", 0) > 0], spot)
                    if _gxp:
                        _all_plans["GEX"] = _gxp
            except Exception as _e5:
                st.caption(f"GEX view nahi bana: {_e5}")
            try:                                          # 📊 प्रतिशत का खेल (PDF): pila box ka chalan
                _stp_pg = float(df["Strike"].astype(float).sort_values().diff().dropna().min() or 50.0)
                _pgz, _pgt = pg_chart_zones(_stp_pg)
                if _pgz:
                    _pg = method_chart_data(_liq, _pgz, _pgt + f" · {_day:%d %b}", "pg")
            except Exception as _epg:
                st.caption(f"% खेल view nahi bana: {_epg}")
            try:                                          # 🦁 VEER: sirf option chain ka gehra hisaab
                _hk = f"_veer_hist_{inst_name}_{expiry_date}"         # bias ka itihaas (flow ki raftaar / sthirta ke liye)
                _vh = [] if st.session_state.get("_is_past") else list(st.session_state.get(_hk, []))
                _vrz, _vrt, _vrp, _vri = veer_engine(df, float(spot), expiry_date, trading_days_to(expiry_date),
                                                     book=None if st.session_state.get("_is_past") else veer_book(df, float(spot)), hist=_vh)
                if not st.session_state.get("_is_past"):
                    _now_t = _ist_now()
                    if not _vh or (_now_t - _vh[-1][0]).total_seconds() >= 20:     # har ~20 second par ek reading
                        _vh.append((_now_t, float(_vri.get("bias", 0.0)), float(spot)))
                        st.session_state[_hk] = _vh[-60:]
                _vri["hist"] = [x[1] for x in _vh]
                _veer_info = _vri
                if _vrz:
                    _vr = method_chart_data(_liq, _vrz, _vrt + f" · {_day:%d %b}", "vr")
                if _vrp:
                    _veer_plans = _vrp
            except Exception as _e6:
                st.caption(f"VEER view nahi bana: {_e6}")
    except Exception as _e:
        st.caption(f"M1 / M2 / Greek view nahi bana: {_e}")
    _poc_info, _poc_plans, _pv_info = None, {}, None
    try:                               # 🎯 POC Magnet
        _hk2 = f"_poc_hist_{inst_name}_{expiry_date}"
        _ph = [] if st.session_state.get("_is_past") else list(st.session_state.get(_hk2, []))
        _poc_info, _poc_plans = poc_full(df, float(spot), _ph, ana, _gx_info, _veer_info)
        _pv_info = None
        if _poc_info:
            try:
                _live = not st.session_state.get("_is_past")
                _pday = _ist_now().strftime("%Y-%m-%d") if _live else str(chart_day)[:10]
                _pv_info = pv_engine(df, float(spot), _ph, _poc_info, inst_name, _pday, _live)
                _poc_info["pv"] = _pv_info
            except Exception as _epv:
                st.caption(f"Value Migration nahi bana: {_epv}")
            try:                                                       # 🎯 POC ADV: sab advance features ka ek number
                _poc_info["adv"] = poc_adv_score(_poc_info, float(spot))
            except Exception as _eadv:
                st.caption(f"POC ADV nahi bana: {_eadv}")
        if _poc_info and _liq:                                         # chart ke liye bhi yahin se (🎯 POC button)
            try:
                _c5v = locals().get("_c5")
                if _c5v is None and candles is not None and not candles.empty:
                    _c5v = day_5m_candles(candles, src)
            except Exception:
                _c5v = None
            _pcz, _pct = pv_chart_zones(_poc_info, float(spot), _c5v, df) if _poc_info.get("pv") else poc_chart_zones(_poc_info, float(spot))
            if _pcz:
                _pc = method_chart_data(_liq, _pcz, _pct + f" · {_ist_now():%d %b}", "pc", adv=_poc_info.get("adv"),
                                     plans=(poc_plan_view(_poc_info, float(spot)) if _poc_info.get("pv") else None))
        if _poc_info and not st.session_state.get("_is_past"):
            _nt = _ist_now()
            if not _ph or (_nt - _ph[-1][0]).total_seconds() >= 30:           # har ~30 second par ek reading
                _ph.append((_nt, float(_poc_info["poc"]), float(spot)))
                st.session_state[_hk2] = _ph[-60:]
    except Exception as _e7:
        st.caption(f"POC view nahi bana: {_e7}")
    st.session_state["adv_plans"] = dict(_all_plans)
    try:                               # BUY / SELL box: PROB, na ho to Confluence, GEX, Price
        _htmls = {}
        for _k, _lbl in (("Price", _PM[1]), ("PROB", _PM[3]), ("GEX", _PM[5])):
            if _all_plans.get(_k):
                _htmls[_lbl] = plan_box_html(_all_plans[_k])
        _conf = confluence_plans(_all_plans, spot) if len(_all_plans) >= 2 else {}
        if _conf:
            _htmls[_PM[0]] = plan_box_html(_conf)
        _coa_pl = None
        try:                           # Chart of Accuracy scenario ke hisaab se BUY / SELL
            _ocl = st.session_state.get("oc_levels") or {}
            if _ocl.get("sup") is not None and _ocl.get("res") is not None:
                _coa_pl = coa_scenario_plans(df, float(spot), float(_ocl["sup"]), float(_ocl["res"]))
        except Exception as _e5:
            _coa_pl = None
            st.caption(f"COA plan nahi bana: {_e5}")
        if _coa_pl:
            _htmls["🧭 COA"] = plan_box_html(_coa_pl)
        _show = next((k for k in ("🧭 COA", _PM[3], _PM[0], _PM[5], _PM[1]) if k in _htmls), None)
        try:                           # option chain ke strike par entry / exit / target tag ke liye wahi plan
            _by = {"🧭 COA": _coa_pl, _PM[1]: _all_plans.get("Price"), _PM[3]: _all_plans.get("PROB"), _PM[5]: _all_plans.get("GEX"), _PM[0]: _conf}
            if _show and _by.get(_show):
                st.session_state["scen_plan_show"] = _by[_show]
            else:
                st.session_state.pop("scen_plan_show", None)
        except Exception:
            pass
        if _show:
            _plan_html = _htmls[_show]
            _plan_new = True
    except Exception as _e3:
        st.caption(f"Plan box nahi bana: {_e3}")
    with _plan_push:                   # plan na bane to khali bhejo: box sikud jata hai, par element hata nahi (neeche ka sab sthir)
        components.html(push_html("plan", {"html": _plan_html}), height=0)
    components.html(push_html("price-main", {"price": price_sets, "vol": vol_sets, "oi": oi_data, "mode": send_mode, "poi": None, "liq": _liq, "m1": _m1, "m2": _m2, "cz": _cz, "mg": _mg, "pb": _pb, "gx": _gx, "vr": _vr, "pc": _pc, "pg": _pg, "az": _az, "alerts": ana.get("zalerts") or [],
                                                 "rng": ({"lo": float(_q["lo"]), "hi": float(_q["hi"]),
                                                          "dlo": (_dr[0] if _dr else None), "dhi": (_dr[1] if _dr else None)} if _q else None)}), height=0)


# ---------------- Page ----------------
def cur_past_t():
    return st.session_state.get("past_t", dt_time(11, 0))


def _shift_past(delta):
    base = datetime.combine(today_ist(), cur_past_t()) + timedelta(minutes=delta)
    lo_ = datetime.combine(today_ist(), dt_time(9, 15))
    hi_ = datetime.combine(today_ist(), dt_time(15, 30))
    st.session_state["past_t"] = min(max(base, lo_), hi_).time()


def _toggle_play():
    st.session_state["play_on"] = not st.session_state.get("play_on", False)


def _advance_play():
    """Play on ho to ek minute aage; 15:30 par ruk jaye."""
    if cur_past_t() >= dt_time(15, 30):
        st.session_state["play_on"] = False
        return
    _shift_past(1)
























def shift_analysis(view, hist, cutoff):
    """cutoff se pehle (jaise 9:20 tak) aur uske baad ka fark: volume kahan shift hua, OI kahan jama hua.
    view: chain ki rows (Strike, Call Key, Put Key); hist: {instrument_key: DataFrame[time, vol, oi]}"""
    rows = []
    for _, r in view.iterrows():
        for side, kc in (("Call", "Call Key"), ("Put", "Put Key")):
            h = hist.get(r.get(kc))
            if h is None or h.empty:
                continue
            tm = h["time"].dt.time
            before, after = h[tm < cutoff], h[tm >= cutoff]
            oi_now = float(h["oi"].iloc[-1])
            if len(before):
                oi_b = float(before["oi"].iloc[-1])
            elif len(after):
                oi_b = float(after["oi"].iloc[0])
            else:
                continue
            rows.append({"side": side, "strike": fs(r["Strike"]), "vol_before": float(before["vol"].sum()),
                         "vol_after": float(after["vol"].sum()), "oi_before": oi_b, "oi_now": oi_now, "oi_chg": oi_now - oi_b})
    t = pd.DataFrame(rows)
    out = {}
    for side in ("Call", "Put"):
        x = t[t["side"] == side] if not t.empty else t
        if x is None or x.empty:
            out[side] = None
            continue
        vb = x.sort_values("vol_before", ascending=False).iloc[0]
        va = x.sort_values("vol_after", ascending=False).head(2)
        oa = x[x["oi_chg"] > 0].sort_values("oi_chg", ascending=False).head(2)
        oc = x.sort_values("oi_chg").iloc[0]
        va_l = [(fs(r["strike"]), float(r["vol_after"])) for _, r in va.iterrows() if r["vol_after"] > 0]
        oa_l = [(fs(r["strike"]), float(r["oi_chg"])) for _, r in oa.iterrows()]
        if len(va_l) > 1 and va_l[1][1] < 0.25 * va_l[0][1]:       # bahut chhota doosra naam mat dikhao
            va_l = va_l[:1]
        if len(oa_l) > 1 and oa_l[1][1] < 0.25 * oa_l[0][1]:
            oa_l = oa_l[:1]
        out[side] = {
            "vol_before_top": (fs(vb["strike"]), float(vb["vol_before"])) if vb["vol_before"] > 0 else None,
            "vol_after_top": va_l,
            "oi_add_top": oa_l,
            "oi_cut_top": (fs(oc["strike"]), float(oc["oi_chg"])) if oc["oi_chg"] < 0 else None,
        }
    return out


def fetch_option_hist(key):
    try:
        data = requests.get(f"https://api.upstox.com/v2/historical-candle/intraday/{enc(key)}/1minute",
                            headers=HEADERS, timeout=20).json()
        cs = (data.get("data") or {}).get("candles") or []
        if not cs:
            e = data.get("errors") or [{}]
            return key, None, str(e[0].get("message") or ("aaj ka candle data khali aaya" if data.get("status") == "success" else (data.get("status") or "khali")))[:80]
        c = pd.DataFrame(cs).iloc[:, :7]
        c.columns = ["time", "o", "h", "l", "c", "vol", "oi"]
        c["time"] = pd.to_datetime(c["time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        return key, c[["time", "vol", "oi", "h", "l", "c"]].sort_values("time").reset_index(drop=True), ""
    except Exception as e:
        return key, None, str(e)[:80]


def build_shift(df, spot, n, cutoff):
    d = df.sort_values("Strike").reset_index(drop=True)
    ai = int((d["Strike"] - spot).abs().idxmin())
    view = d.iloc[max(ai - n, 0): ai + n + 1]
    if "Call Key" not in view.columns:
        return {"error": "Option ke instrument key nahi mile."}
    keys = [k for k in list(view["Call Key"]) + list(view["Put Key"]) if isinstance(k, str) and k]
    if not keys:
        return {"error": "Upstox chain mein option ke instrument key nahi aaye, isliye shifting nahi nikal sakta."}
    hist, errs = {}, []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for key, h, e in ex.map(fetch_option_hist, keys):
            if h is not None:
                hist[key] = h
            else:
                errs.append(e)
    if not hist:
        return {"error": "Option ki history nahi aayi. Upstox ka jawab: " + (errs[0] if errs else "khali")}
    res = shift_analysis(view, hist, cutoff)
    res.update({"cut": cutoff.strftime("%H:%M"), "asof": max(h["time"].max() for h in hist.values()).strftime("%H:%M"),
                "n_ok": len(hist), "n_all": len(keys)})
    return res


def _run_shift():
    """Callback: naye samay par shifting nikalo (table isi run mein update ho)."""
    ctx = st.session_state.get("chain_ctx")
    if not ctx:
        return
    cut = st.session_state.get("shift_time", dt_time(9, 16))
    res = build_shift(ctx["df"], ctx["spot"], ctx["n"], cut)
    st.session_state["shift"] = {"inst": ctx["inst"], "exp": ctx["exp"], **res}


def _clear_shift():
    st.session_state["shift"] = None


def _shift_bridge_cb():
    """Option chain ki bar ke Shifting button se aaya sandesh: 'go|HH:MM|id' ya 'clear|id'."""
    parts = str(st.session_state.get("shift_bridge") or "").split("|")
    if parts[0] == "go" and len(parts) >= 2:
        try:
            hh, mm = parts[1].split(":")[:2]
            st.session_state["shift_time"] = dt_time(int(hh), int(mm))
        except Exception as _hx:
            _dbg("_shift_bridge_cb", _hx)
        _run_shift()
    elif parts[0] == "clear":
        _clear_shift()


FEED_NIFTY_KEY = "NSE_INDEX|Nifty 50"


@st.cache_resource
def get_nifty_feed_v2():
    """Ek hi WebSocket connection (app ke saath). Authorize URL analytics token (ya access token) se."""
    try:
        an_tok = str(st.secrets.get("UPSTOX_ANALYTICS_TOKEN") or "").strip()
    except Exception:                                   # secrets.toml hi na ho (sirf .env)
        an_tok = ""
    an_tok = an_tok or os.getenv("UPSTOX_ANALYTICS_TOKEN", "").strip()
    tok = an_tok or ACCESS_TOKEN
    src = "analytics token" if an_tok else "access token"
    resp = requests.get("https://api.upstox.com/v3/feed/market-data-feed/authorize",
                        headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"}, timeout=15)
    try:
        js = resp.json()
    except Exception:
        js = {}
    if "data" not in js or not (js.get("data") or {}).get("authorized_redirect_uri"):
        errs = js.get("errors") or []
        msg = js.get("message") or (errs[0].get("message") if errs and isinstance(errs[0], dict) else None)
        raise RuntimeError(f"authorize fail ({src}, HTTP {resp.status_code}): {msg or str(js)[:120]}")
    return FeedClient(js["data"]["authorized_redirect_uri"], [FEED_NIFTY_KEY], mode="ltpc")


def _has_secret(name):
    try:
        return bool(st.secrets.get(name))
    except Exception:
        return False


def render_live_nifty_banner():
    """Phase 1: Nifty ka live LTP aur din ka change %."""
    try:
        fc = get_nifty_feed_v2()
    except Exception as e:
        st.caption(f"🔴 Live feed start nahi hua: {str(e)[:140]}")
        return
    d = fc.latest().get(FEED_NIFTY_KEY)
    if d:
        st.session_state["_last_nifty_live"] = d
    else:
        d = st.session_state.get("_last_nifty_live")
    if d:
        pct = change_pct(d["ltp"], d["cp"])
        dk = _dark()
        bg = "#0f172a" if dk else "#ffffff"
        fg = "#e5e7eb" if dk else "#111827"
        bd = "#334155" if dk else "#e5e7eb"
        if pct is None:
            pc, pct_txt = fg, "—"
        else:
            pc = ("#4ade80" if pct >= 0 else "#f87171") if dk else ("#15803d" if pct >= 0 else "#b91c1c")
            pct_txt = f"{pct:+.2f}%"
        st.markdown(
            f"<div style='position:relative;z-index:1;display:inline-block;min-width:230px;font-variant-numeric:tabular-nums;padding:8px 14px;border-radius:14px;border:1px solid {bd};background:{bg};color:{fg}"
            + (f";background-image:linear-gradient(180deg,rgba(255,255,255,.35),transparent 45%);margin:0 0 12px;box-shadow:inset 0 2px 0 rgba(255,255,255,.55),inset 0 -4px 0 rgba(0,0,0,.14),0 6px 0 {bd},0 11px 16px rgba(0,0,0,.28)" if chain_3d_on else "") + "'>"
            f"<div style='font-size:14px;font-weight:600;opacity:.85'>🔴 Nifty LIVE</div>"
            f"<div style='font-size:44px;font-weight:800;line-height:1.1" + (";text-shadow:0 2px 0 rgba(0,0,0,.18),0 5px 6px rgba(0,0,0,.25)" if chain_3d_on else "") + f"'>{d['ltp']:,.2f}</div>"
            f"<div style='font-size:18px;font-weight:700;color:{pc}'>{pct_txt}</div></div>",
            unsafe_allow_html=True)
    else:
        stt = fc.status()
        st.caption(f"🔴 Live feed: connected={stt['connected']} · attempts={stt['attempts']} · "
                   f"event={stt['last_event']} · msgs={stt['msgs']}"
                   + (f" · error={stt['last_error']}" if stt['last_error'] else ""))


def live_option_overlay(df, spot, n):
    """Option window ke keys WebSocket par 'full' mode mein; sab keys ka data aane par hi table mein live values lagti hain."""
    try:
        fc = get_nifty_feed_v2()
    except Exception:
        return df, "live option: feed off (REST values)"
    d = df.sort_values("Strike").reset_index(drop=True)
    ai = int((d["Strike"] - spot).abs().idxmin())
    win = d.iloc[max(ai - n, 0): ai + n + 1]
    keys = [k for k in list(win["Call Key"]) + list(win["Put Key"]) if isinstance(k, str) and k]
    if not keys:
        return df, "live option: keys nahi mile (REST values)"
    fc.subscribe(keys)
    snap = fc.latest()
    got = [k for k in keys if snap.get(k) and snap[k].get("vtt") is not None]
    if len(got) < len(keys):
        return df, f"live option: {len(got)}/{len(keys)} keys aaye, REST values use ho rahi hain"
    # WebSocket atak jaye (mobile sleep / disconnect) to purani values REST ke taaza data ko na dabayein
    _sig = hash(tuple((k, snap[k].get("ltp"), snap[k].get("vtt"), snap[k].get("oi")) for k in keys))
    _wd = live_option_overlay.__dict__.setdefault("wd", {"sig": None, "t": time.time()})
    if _wd["sig"] != _sig:
        _wd["sig"], _wd["t"] = _sig, time.time()
    elif time.time() - _wd["t"] > 5:
        return df, f"WebSocket {int(time.time() - _wd['t'])}s se same data de raha hai, REST use ho raha hai"
    out = df.copy()
    for idx in out.index:
        for side in ("Call", "Put"):
            k = out.at[idx, f"{side} Key"]
            if isinstance(k, str) and snap.get(k) and snap[k].get("vtt") is not None:
                v = snap[k]
                out.at[idx, f"{side} LTP"] = v["ltp"]
                out.at[idx, f"{side} Vol"] = v["vtt"]
                out.at[idx, f"{side} OI"] = v["oi"]
                out.at[idx, f"{side} IV"] = v["iv"]
    return out, f"live option: {len(got)}/{len(keys)} keys (WebSocket, OI Chg REST se)"












def break_oi_alerts(df, spot, levels, step):
    """Support ke neeche ya Resistance ke upar nikalne par, us strike ka Call/Put OI% ya Volume% `step` point badhe to bolo."""
    if df is None or df.empty or not levels:
        return []
    key = (levels.get("inst"), levels.get("exp"))
    state = st.session_state.get("brk_watch")
    if not state or state.get("key") != key:
        state = st.session_state["brk_watch"] = {"key": key}
    cols = (("Call OI", "कॉल ओआई"), ("Put OI", "पुट ओआई"), ("Call Vol", "कॉल वॉल्यूम"), ("Put Vol", "पुट वॉल्यूम"))
    out = []
    for side, name, lv_key, broke in (("sup", "सपोर्ट", "sup", lambda k: spot < k), ("res", "रेजिस्टेंस", "res", lambda k: spot > k)):
        w = state.get(side)
        if w and not broke(w["k"]):                      # price wapas aa gaya
            state.pop(side)
            w = None
        k = w["k"] if w else levels.get(lv_key)          # tootne ke baad wahi level pakde rakho
        if k is None or not broke(k):
            continue
        row = df[df["Strike"].astype(float) == float(k)]
        if row.empty:
            continue
        pct = {c: 100.0 * float(row.iloc[0][c] or 0) / max(float(df[c].max() or 0), 1.0) for c, _ in cols}
        where = "के नीचे" if side == "sup" else "के ऊपर"
        if not w:
            state[side] = {"k": float(k), "base": pct}
            out.append(f"ध्यान दें, प्राइस {name} {k:,.0f} {where} निकल गया है। " +
                       ", ".join(f"{h} {pct[c]:.0f} प्रतिशत" for c, h in cols) + "।")
            continue
        up = [(c, h) for c, h in cols if pct[c] - w["base"][c] >= step]
        if up:
            out.append(f"{name} {k:,.0f} {where}, " +
                       ", ".join(f"{h} {w['base'][c]:.0f} से बढ़कर {pct[c]:.0f} प्रतिशत" for c, h in up) + " हो गया है।")
            for c, _ in up:
                w["base"][c] = pct[c]
    return out




# ---------------- Advanced: OI speed, S/R shifting, Fake breakout ----------------
@st.cache_resource
def oi_history_store():
    """OI/Volume ke snapshot server ki memory mein (page refresh par bane rehte hain, app restart par saaf)."""
    return {}


def oi_snapshot(df, key, now):
    hist = oi_history_store().setdefault(key, [])
    if not hist or now - hist[-1]["t"] >= 5:
        hist.append({"t": now, "d": {float(r["Strike"]): (float(r["Call OI"] or 0), float(r["Put OI"] or 0),
                                                          float(r["Call Vol"] or 0), float(r["Put Vol"] or 0))
                                     for _, r in df.iterrows()}})
        while hist and now - hist[0]["t"] > 17 * 60:
            hist.pop(0)
    return hist


def snap_ago(hist, now, secs):
    """`secs` pehle ka snapshot. Utna purana data na ho (ya beech mein bada gap ho) to None."""
    for h in reversed(hist):
        if now - h["t"] >= secs:
            return h if now - h["t"] <= secs + 90 else None
    return None


def volume_between(a, b):
    """Do snapshot ke beech trade hua volume (sirf dono mein maujood strikes)."""
    return sum(max(b["d"][k][2] - a["d"][k][2], 0) + max(b["d"][k][3] - a["d"][k][3], 0) for k in a["d"] if k in b["d"])


def shift_alerts(df, key, now):
    """Sabse bada Call OI (resistance) / Put OI (support) doosri strike par jaye to batao.
    Baar-baar palatne se bachne ke liye: naya strike 2% bada ho aur 15 second tika rahe."""
    ss = st.session_state
    state = ss.get("shift_watch")
    if not state or state["key"] != key:
        state = ss["shift_watch"] = {"key": key, "log": []}
    out = []
    for side, col, name in (("res", "Call OI", "रेजिस्टेंस"), ("sup", "Put OI", "सपोर्ट"),
                            ("vres", "Call Vol", "वॉल्यूम रेजिस्टेंस"), ("vsup", "Put Vol", "वॉल्यूम सपोर्ट")):
        top = df.loc[df[col].astype(float).idxmax()]
        k, v = float(top["Strike"]), float(top[col] or 0)
        w = state.get(side)
        if v <= 0:
            continue
        if not w:
            state[side] = {"k": k, "cand": None, "t": now}
            continue
        old = df[df["Strike"].astype(float) == w["k"]]
        old_v = float(old.iloc[0][col] or 0) if not old.empty else 0.0
        if k == w["k"] or v < old_v * 1.02:
            w["cand"] = None
            continue
        if w["cand"] != k:
            w["cand"], w["t"] = k, now
        elif now - w["t"] >= 15:
            way = "ऊपर" if k > w["k"] else "नीचे"
            out.append(f"{name} शिफ्ट हुआ, {w['k']:,.0f} से {way} {k:,.0f} पर।")
            if side[0] == "v":              # volume wali shift ka record alag (screen par dikhta hai)
                state.setdefault("vlog", []).append(
                    f"{datetime.utcfromtimestamp(now + 19800):%H:%M} · {'Resistance' if side == 'vres' else 'Support'} "
                    f"{w['k']:,.0f} → {k:,.0f} {'⬆️' if k > w['k'] else '⬇️'}")
                del state["vlog"][:-8]
                w["k"], w["cand"] = k, None
                continue
            en = "Resistance" if side == "res" else "Support"
            state["log"].append(f"{datetime.utcfromtimestamp(now + 19800):%H:%M} · {en} {w['k']:,.0f} → {k:,.0f} "
                                f"{'⬆️' if k > w['k'] else '⬇️'}")
            del state["log"][:-5]
            w["k"], w["cand"] = k, None
    return out


def fake_breakout_alerts(hist, key, now):
    """Level tootne ke 60 second baad volume ki raftaar, tootne se pehle ke 5 minute se milao.
    1.2 guna se kam = volume saath nahi de raha. 5 minute ke andar price wapas aaye = breakout fail."""
    ss = st.session_state
    state = ss.get("fake_watch")
    if not state or state["key"] != key:
        state = ss["fake_watch"] = {"key": key, "last": ""}
    broken = ss.get("brk_watch") or {}
    broken = broken if broken.get("key") == key else {}
    out = []
    for side, name in (("sup", "सपोर्ट"), ("res", "रेजिस्टेंस")):
        w, b = state.get(side), broken.get(side)
        if w and (not b or b["k"] != w["k"]):                 # price wapas aa gaya
            if not b and w["say"] and now - w["t0"] <= 300:
                out.append(f"सावधान, {name} {w['k']:,.0f} का ब्रेक फेल हुआ, प्राइस वापस आ गया है।")
            w["end"] = now
            state["old_" + side] = state.pop(side)
            w = None
        if not b:
            continue
        if not w:
            prev = state.get("old_" + side)
            again = bool(prev and prev["k"] == b["k"] and now - prev["end"] < 300)   # level ke aas-paas jhoolna
            w = state[side] = {"k": b["k"], "t0": now, "done": again, "say": not again,
                               "base": snap_ago(hist, now, 300), "start": hist[-1] if hist else None}
        if w["done"] or now - w["t0"] < 60:
            continue
        w["done"] = True
        base, start, end = w["base"], w["start"], hist[-1]
        before = volume_between(base, start) / (start["t"] - base["t"]) if base and start and start["t"] > base["t"] else 0
        if before <= 0 or end["t"] <= start["t"]:
            out.append(f"{name} {w['k']:,.0f} के ब्रेक पर वॉल्यूम जाँचने के लिए पूरा डेटा नहीं है।")
            continue
        ratio = volume_between(start, end) / (end["t"] - start["t"]) / before
        if ratio < 1.2:
            out.append(f"सावधान, {name} {w['k']:,.0f} टूटा है पर वॉल्यूम साथ नहीं दे रहा, फेक ब्रेकआउट हो सकता है।")
            tag = "⚠️ Fake breakout ho sakta hai"
        else:
            out.append(f"{name} {w['k']:,.0f} के ब्रेक पर वॉल्यूम साथ दे रहा है।")
            tag = "✅ Volume saath de raha hai"
        state["last"] = f"{'Support' if side == 'sup' else 'Resistance'} {w['k']:,.0f}: {tag} (volume {ratio:.1f} guna)"
    return out


def advanced_alerts(df, key, now=None):
    if df is None or df.empty:
        return []
    now = time.time() if now is None else now
    hist = oi_snapshot(df, key, now)
    return shift_alerts(df, key, now) + fake_breakout_alerts(hist, key, now)


# ---------------- Aaj ka option chain record (sirf ek din, naya din hote hi purana saaf) ----------------
@st.cache_resource
def day_rec_state():
    return {"lock": threading.Lock(), "last": {}}


def day_rec_dir():
    d = os.path.join(tempfile.gettempdir(), "veer_day_data")
    os.makedirs(d, exist_ok=True)
    return d


def record_day_data(df, spot, inst, expiry, now=None):
    """Purane din ki files mitao; market time (Mon-Fri 9:15-15:30) mein har minute ek snapshot jodo.
    Wapas aaj ki file ka path deta hai."""
    now = now or ist_now()
    today = f"{now:%Y%m%d}"
    folder = day_rec_dir()
    name = "".join(ch if ch.isalnum() else "_" for ch in f"{inst}_{expiry}")
    path = os.path.join(folder, f"{today}_{name}.csv")
    state = day_rec_state()
    with state["lock"]:
        for f in os.listdir(folder):
            if f.endswith(".csv") and not f.startswith(today):
                os.remove(os.path.join(folder, f))
        open_ = now.weekday() < 5 and dt_time(9, 15) <= now.time() < dt_time(15, 31)
        minute = f"{now:%H:%M}"
        if open_ and df is not None and not df.empty and state["last"].get(path) != minute:
            snap = df.copy()
            snap.insert(0, "Spot", spot)
            snap.insert(0, "Time", minute)
            snap.insert(0, "Date", f"{now:%Y-%m-%d}")
            new = not os.path.exists(path)
            snap.to_csv(path, mode="a", header=new, index=False)
            state["last"][path] = minute
    return path


def render_day_data(df, spot, inst, expiry):
    path = record_day_data(df, spot, inst, expiry)
    data, mins, first, last = b"", 0, "", ""
    if os.path.exists(path):
        with open(path, "rb") as fh:
            data = fh.read()
        times = sorted({ln.split(b",")[1] for ln in data.splitlines()[1:] if ln.count(b",") > 2})
        if times:
            mins, first, last = len(times), times[0].decode(), times[-1].decode()
    st.caption(f"💾 Aaj ka data: {mins} minute save ({first}–{last})" if mins else "💾 Aaj ka data: abhi kuch save nahi (market time mein banega)")
    st.download_button("📥 Aaj ka data download karein", data, file_name=os.path.basename(path), mime="text/csv",
                       disabled=not mins, key="dl_day_data")


# ---------------- Backtest (record kiye gaye option chain CSV par) ----------------
def backtest_chain(data, look=15):
    """CSV (har minute ka snapshot) par jaanch:
    Resistance = sabse bada Call OI strike, Support = sabse bada Put OI strike (pichle minute tak ke data se).
    Test: spot level ke 0.1% paas aaye to agle `look` minute dekho. Toota = lagatar 2 minute level ke paar."""
    need = {"Date", "Time", "Spot", "Strike", "Call OI", "Put OI", "Call Vol", "Put Vol"}
    if not need <= set(data.columns):
        raise ValueError("CSV mein ye column nahi hain: " + ", ".join(sorted(need - set(data.columns))))
    tests, shifts = [], []
    for day, d in data.groupby("Date"):
        snaps = []
        for t, s in d.groupby("Time"):
            s = s.drop_duplicates("Strike").set_index("Strike")
            snaps.append({"t": t, "spot": float(s["Spot"].iloc[0]), "s": s,
                          "res": float(s["Call OI"].astype(float).idxmax()), "sup": float(s["Put OI"].astype(float).idxmax())})
        for side, sign, name in (("res", 1, "Resistance"), ("sup", -1, "Support")):
            busy = 0
            for i in range(1, len(snaps)):
                k = snaps[i - 1][side]
                tol = k * 0.001
                gap = (k - snaps[i]["spot"]) * sign           # + : abhi level ke andar ki taraf
                prev_gap = (k - snaps[i - 1]["spot"]) * sign
                if i < busy or not (prev_gap > tol >= gap):    # andar se level ke paas aaya
                    continue
                nxt = snaps[i:i + look + 1]
                beyond = [(x["spot"] - k) * sign > 0 for x in nxt]
                brk = next((j for j in range(len(nxt) - 1) if beyond[j] and beyond[j + 1]), None)
                full = len(nxt) == look + 1
                if brk is None and not full:                    # din ka data khatam, faisla nahi
                    continue
                row = {"Date": day, "Time": snaps[i]["t"], "Level": f"{name} {k:,.0f}",
                       "Result": "Toota" if brk is not None else "Ruka", "Volume": "—", "Breakout": "—"}
                if brk is not None:
                    b = i + brk
                    if b >= 6 and b + 1 < len(snaps):
                        def vol(a, z):
                            x, y = snaps[a]["s"], snaps[z]["s"]
                            ks = x.index.intersection(y.index)
                            return sum(float((y.loc[ks, c] - x.loc[ks, c]).clip(lower=0).sum()) for c in ("Call Vol", "Put Vol"))
                        before = vol(b - 6, b - 1) / 5
                        if before > 0:
                            ratio = vol(b - 1, b + 1) / 2 / before
                            row["Volume"] = f"{ratio:.1f}x ({'saath' if ratio >= 1.2 else 'kamzor'})"
                    after = snaps[b + 1:b + 6]
                    if any((x["spot"] - k) * sign <= 0 for x in after):
                        row["Breakout"] = "Fail"
                    elif len(after) == 5:
                        row["Breakout"] = "Tika"
                tests.append(row)
                busy = i + look
            # OI shifting: naya top strike 2 minute tika rahe, phir `look` minute mein spot kidhar gaya
            cur = snaps[0][side] if snaps else None
            for i in range(1, len(snaps) - 1):
                k = snaps[i][side]
                if k != cur and snaps[i + 1][side] == k:
                    if i + 1 + look < len(snaps):
                        move = snaps[i + 1 + look]["spot"] - snaps[i + 1]["spot"]
                        shifts.append({"Date": day, "Time": snaps[i + 1]["t"], "Shift": f"{name} {cur:,.0f} → {k:,.0f}",
                                       f"{look} min baad": f"{move:+.0f} pts", "Same disha": "Haan" if move * (k - cur) > 0 else "Nahi"})
                    cur = k
    return pd.DataFrame(tests), pd.DataFrame(shifts)


def backtest_summary(tests, shifts):
    out = []
    for name in ("Support", "Resistance"):
        t = tests[tests["Level"].str.startswith(name)] if not tests.empty else tests
        if len(t):
            held = int((t["Result"] == "Ruka").sum())
            out.append(f"**{name}:** {len(t)} test · {held} baar ruka · {len(t) - held} baar toota")
        else:
            out.append(f"**{name}:** koi test nahi bana")
    if not tests.empty:
        weak = tests[tests["Volume"].str.contains("kamzor") & tests["Breakout"].isin(["Fail", "Tika"])]
        if len(weak):
            out.append(f"**Kamzor volume wale breakout:** {len(weak)} mein se {int((weak['Breakout'] == 'Fail').sum())} fail hue")
    if not shifts.empty:
        out.append(f"**OI shifting:** {len(shifts)} mein se {int((shifts['Same disha'] == 'Haan').sum())} baar price usi disha mein gaya")
    return "  \n".join(out)


def render_backtest():
    up = st.file_uploader("Purani CSV (khali chhodo to aaj ka data)", key="bt_file")
    run = st.button("🧪 Backtest chalao", key="bt_run")
    if run:
        try:
            if up is not None:
                up.seek(0)
                data, src = pd.read_csv(up), up.name
            else:
                files = sorted((os.path.join(day_rec_dir(), f) for f in os.listdir(day_rec_dir()) if f.endswith(".csv")),
                               key=os.path.getmtime)
                if not files:
                    raise ValueError("Aaj ka data abhi save nahi hua. Market time mein app khuli rakhein, ya CSV upload karein.")
                data, src = pd.read_csv(files[-1]), "aaj ka data"
            tests, shifts = backtest_chain(data)
            st.session_state["bt"] = {"src": src, "mins": len(data[["Date", "Time"]].drop_duplicates()),
                                      "tests": tests, "shifts": shifts}
        except Exception as e:
            st.session_state["bt"] = {"error": str(e)}
    bt = st.session_state.get("bt")
    if not bt:
        return
    if "error" in bt:
        st.warning(bt["error"])
        return
    st.markdown(f"**Nateeja** ({bt['src']}, {bt['mins']} minute)  \n" + backtest_summary(bt["tests"], bt["shifts"]))
    for tbl in (bt["tests"], bt["shifts"]):
        if not tbl.empty:
            st.markdown(html_table(tbl.tail(30), _dark()), unsafe_allow_html=True)
    st.caption("Spot har minute ek baar liya gaya hai, isliye beech ke wick nahi dikhte. "
               "Ek din ka sample chhota hai, ye pakka saboot ya trade advice nahi hai.")




# ---------------- Telegram alert (phone par message) ----------------
def _secret(name):
    try:
        v = st.secrets.get(name)
    except Exception:
        v = None
    return str(v or os.getenv(name) or "").strip()


TG_TOKEN, TG_CHAT = _secret("TELEGRAM_BOT_TOKEN"), _secret("TELEGRAM_CHAT_ID")


@st.cache_resource
def _tg_memory():
    return {"sent": {}, "error": "", "lock": threading.Lock()}


def tg_alert(text, repeat_after=900):
    """Telegram par message. Wahi message 15 minute tak dobara nahi jata."""
    if not (TG_TOKEN and TG_CHAT):
        return
    mem, now = _tg_memory(), time.time()
    with mem["lock"]:
        if now - mem["sent"].get(text, 0) < repeat_after:
            return
        mem["sent"] = {k: v for k, v in mem["sent"].items() if now - v < 86400}
        mem["sent"][text] = now

    def send():
        try:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              data={"chat_id": TG_CHAT, "text": text}, timeout=10)
            mem["error"] = "" if r.ok else str(r.json().get("description", r.status_code))
        except Exception as e:                       # token URL mein hota hai, isliye poora error nahi dikhate
            mem["error"] = type(e).__name__

    threading.Thread(target=send, daemon=True).start()


def market_open():
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    return now.weekday() < 5 and dt_time(9, 15) <= now.time() <= dt_time(15, 35)


# ---------------- Straddle chart, IV Smile, Payoff ----------------
@st.cache_data(ttl=60, show_spinner=False)
def straddle_history(ce_key, pe_key):
    """ATM CE + PE ka 1-minute band bhav. Aaj data na ho to pichhla trading din."""
    ce, pe = fetch_option_hist(ce_key)[1], fetch_option_hist(pe_key)[1]
    if ce is not None and pe is not None:
        ce, pe = ce[["time", "c"]], pe[["time", "c"]]
    else:
        for back in range(1, 8):
            day = str(today_ist() - timedelta(days=back))
            ce, pe = fetch_option_day(ce_key, day), fetch_option_day(pe_key, day)
            if ce is not None and pe is not None:
                ce = ce[["time", "close"]].rename(columns={"close": "c"})
                pe = pe[["time", "close"]].rename(columns={"close": "c"})
                break
        else:
            return None
    m = ce.merge(pe, on="time", suffixes=("_ce", "_pe"))
    if m.empty:
        return None
    return pd.DataFrame({"time": m["time"], "Straddle": m["c_ce"] + m["c_pe"],
                         "CE": m["c_ce"], "PE": m["c_pe"]}).set_index("time")


def payoff_table(legs, spot):
    """legs: [('CE'|'PE', 'Buy'|'Sell', strike, premium, qty)]. Expiry par profit / loss (charges ke bina)."""
    ks = [leg[2] for leg in legs]
    lo, hi = min(ks + [spot]) * 0.97, max(ks + [spot]) * 1.03
    x = np.unique(np.concatenate([np.linspace(lo, hi, 121), ks]))
    y = np.zeros_like(x)
    for typ, side, k, prem, qty in legs:
        value = np.maximum(x - k, 0) if typ == "CE" else np.maximum(k - x, 0)
        y += (value - prem) * qty * (1 if side == "Buy" else -1)
    return pd.DataFrame({"Expiry par spot": x, "Profit / Loss (Rs)": y}).set_index("Expiry par spot")


@st.cache_data(ttl=60, show_spinner=False)
def oi_day_history(keys):
    """Har option ka 1-minute OI. Aaj data na ho to pichhla trading din. Wapas: DataFrame (time x key)."""
    def today_one(k):
        c = fetch_option_hist(k)[1]
        return k, None if c is None else c.set_index("time")["oi"]

    def day_one(k, day):
        c = fetch_option_day(k, day)
        return k, None if c is None else c.set_index("time")["oi"]

    with ThreadPoolExecutor(max_workers=6) as ex:
        got = dict(ex.map(today_one, keys))
        if all(v is None for v in got.values()):
            for back in range(1, 8):
                day = str(today_ist() - timedelta(days=back))
                got = dict(ex.map(lambda k: day_one(k, day), keys))
                if any(v is not None for v in got.values()):
                    break
    if any(v is None for v in got.values()):          # koi strike chhoot jaye to total galat hoga
        return None
    return pd.DataFrame(got).sort_index().ffill().dropna()


def render_oi_tracker(d, atm_k):
    with st.expander("📊 OI Tracker (din bhar OI kaise badla)"):
        if not st.checkbox("OI Tracker chalu karein", key="oi_tracker_on"):
            return
        ai = int((d["Strike"] - atm_k).abs().idxmin())
        view = d.iloc[max(ai - 5, 0): ai + 6]
        ce, pe = list(view["Call Key"]), list(view["Put Key"])
        h = oi_day_history(tuple(ce + pe))
        if h is None or h.empty:
            st.caption("Sab strike ka OI data abhi nahi mila. Thodi der baad dekhein.")
            return
        st.caption(f"{h.index[0]:%d-%m %H:%M} se {h.index[-1]:%H:%M} tak · ATM ke aas-paas {len(view)} strike")
        st.markdown("**Kul OI: Call vs Put**")
        st.line_chart(pd.DataFrame({"Call OI": h[ce].sum(axis=1), "Put OI": h[pe].sum(axis=1)}))
        st.markdown("**Kul OI ka badlav (shuru se)**")
        st.line_chart(pd.DataFrame({"Call OI badlav": h[ce].sum(axis=1) - h[ce].iloc[0].sum(),
                                    "Put OI badlav": h[pe].sum(axis=1) - h[pe].iloc[0].sum()}))
        strikes = [float(k) for k in view["Strike"]]
        tag = f"oik_{inst_name}_{expiry_date}"
        if st.session_state.get(tag) not in strikes:
            st.session_state[tag] = min(strikes, key=lambda k: abs(k - atm_k))
        k = st.selectbox("Ek strike dekhein", strikes, key=tag)
        row = view.loc[view["Strike"] == k].iloc[0]
        st.line_chart(pd.DataFrame({"Call OI": h[row["Call Key"]], "Put OI": h[row["Put Key"]]}))


@st.cache_data(ttl=180, show_spinner=False)
def vol_surface_data(inst_key_, expiries, spot_band=0.04):
    """Har expiry ke OTM option ka IV (spot ke neeche Put, upar Call). Wapas: DataFrame (expiry x strike)."""
    rows = {}
    for exp in expiries:
        d, sp = fetch_option_chain(inst_key_, exp)
        if d.empty or not sp:
            continue
        d = d[(d["Strike"] - sp).abs() <= sp * spot_band]
        ivs = {}
        for _, r in d.iterrows():
            v = iv_pct(r["Put IV"] if r["Strike"] < sp else r["Call IV"])
            if v and v > 0:
                ivs[float(r["Strike"])] = round(float(v), 2)
        if ivs:
            rows[exp] = ivs
    if not rows:
        return None
    t = pd.DataFrame.from_dict(rows, orient="index")
    return t[sorted(t.columns)]


def vol_surface_html(t):
    """Plotly ka 3D surface (browser mein CDN se, koi nayi library install nahi)."""
    z = [[None if v != v else float(v) for v in row] for row in t.values]
    data = json.dumps({"x": [float(c) for c in t.columns], "y": [str(i)[5:] for i in t.index], "z": z})
    return ("<div id='vs' style='width:100%;height:440px;background:#fff'></div>"
            "<script src='https://cdn.plot.ly/plotly-2.35.2.min.js'></script><script>"
            "var d=" + data + ";"
            "if(window.Plotly){Plotly.newPlot('vs',[{type:'surface',x:d.x,y:d.y,z:d.z,colorscale:'Viridis',connectgaps:true}],"
            "{margin:{l:0,r:0,t:0,b:0},scene:{xaxis:{title:{text:'Strike'}},yaxis:{title:{text:'Expiry'},type:'category'},"
            "zaxis:{title:{text:'IV %'}}}},{responsive:true,displayModeBar:false});}"
            "else{document.getElementById('vs').textContent='3D chart load nahi hua. Internet check karein.';}</script>")



def render_vol_surface():
    with st.expander("🌋 Vol Surface (strike x expiry ka IV, 3D)"):
        if not st.checkbox("Vol Surface chalu karein", key="vol_surface_on"):
            return
        today_ = str(today_ist())
        exps = tuple([e for e in expiry_options if str(e) >= today_][:5])
        t = vol_surface_data(inst_key, exps)
        if t is None or len(t) < 2:
            st.caption("3D ke liye kam se kam 2 expiry ka data chahiye. Abhi nahi mila.")
            return
        components.html(vol_surface_html(t), height=450)
        st.caption("Upar utha hissa = mehenga option (zyada IV). Ungli se ghumakar dekhein.")


def render_extra_charts(df, spot):
    d = df.sort_values("Strike").reset_index(drop=True)
    atm = d.loc[(d["Strike"] - spot).abs().idxmin()]

    with st.expander("📉 Straddle chart (ATM CE + PE)"):
        h = straddle_history(atm.get("Call Key"), atm.get("Put Key"))
        if h is None:
            st.caption("Straddle ka candle data nahi mila.")
        else:
            st.caption(f"Strike {atm['Strike']:,.0f} · {h.index[-1]:%d-%m %H:%M} · Straddle {h['Straddle'].iloc[-1]:,.2f}")
            st.line_chart(h)

    render_oi_tracker(d, float(atm["Strike"]))

    with st.expander("🙂 IV Smile"):
        iv = d[(d["Strike"] - spot).abs() <= spot * 0.05]
        sm = pd.DataFrame({"Strike": iv["Strike"],
                           "Call IV": [iv_pct(v) or np.nan for v in iv["Call IV"]],
                           "Put IV": [iv_pct(v) or np.nan for v in iv["Put IV"]]}).set_index("Strike")
        st.line_chart(sm)

    render_vol_surface()

    with st.expander("💰 Payoff chart (expiry par profit / loss)"):
        strikes = [float(k) for k in d["Strike"]]
        legs = []
        for i in (1, 2):
            c1, c2, c3, c4 = st.columns(4)
            tag = f"pf{i}_{inst_name}_{expiry_date}"
            typ = c1.selectbox(f"Leg {i}", ["CE", "PE"] if i == 1 else ["Koi nahi", "CE", "PE"], key=tag + "t")
            side = c2.selectbox("Buy / Sell", ["Buy", "Sell"], key=tag + "s")
            st.session_state.setdefault(tag + "k", float(atm["Strike"]))
            if st.session_state[tag + "k"] not in strikes:
                st.session_state[tag + "k"] = float(atm["Strike"])
            k = c3.selectbox("Strike", strikes, key=tag + "k")
            qty = c4.number_input("Quantity (lot size x lots)", min_value=1, value=1, step=1, key=tag + "q")
            if typ == "Koi nahi":
                continue
            prem = float(d.loc[d["Strike"] == k, "Call LTP" if typ == "CE" else "Put LTP"].iloc[0])
            if prem <= 0:
                st.caption(f"{k:,.0f} {typ} ka bhav nahi mila.")
                continue
            st.caption(f"{side} {k:,.0f} {typ} @ {prem:,.2f}")
            legs.append((typ, side, k, prem, qty))
        if legs:
            p = payoff_table(legs, float(spot))
            st.line_chart(p)
            st.caption(f"Is chart ki range mein: sabse zyada faayda Rs {p.iloc[:, 0].max():,.0f}, "
                       f"sabse zyada nuksan Rs {p.iloc[:, 0].min():,.0f}. Range ke bahar isse zyada ho sakta hai.")


# ---------------- Max Pain / Max Gain, Total PCR trend, Auto SL-Target-Trailing ----------------
@st.cache_resource
def pcr_trend_store():
    """Din bhar ka PCR record: server ki memory mein (page reload par bana rehta hai, app restart par saaf)."""
    return {}


def pcr_trend_record(df, spot):
    """Har minute ek reading: Total PCR (poori chain) aur ATM ke aas-paas ka PCR. Market band ho to naya point nahi judta."""
    store = pcr_trend_store()
    today = str(today_ist())
    for k_ in [k_ for k_ in store if k_[2] != today]:
        store.pop(k_, None)
    rows = store.setdefault((inst_name, str(expiry_date), today), [])
    tc, tp = float(df["Call OI"].sum()), float(df["Put OI"].sum())
    if tc <= 0 or (rows and not market_open()):
        return rows
    near = pcr_window(df, spot, 5)[0]
    stamp = ist_now().replace(second=0, microsecond=0)
    row = (stamp, tp / tc, float(near), float(spot))
    if rows and rows[-1][0] == stamp:
        rows[-1] = row
    else:
        rows.append(row)
    return rows


def pain_curve(df, spot, band=0.05):
    """Har strike par expiry hui to option buyers ko kul payout (= writers ka nuksan). Wapas: (curve, max_pain, max_gain)."""
    d = df.sort_values("Strike").reset_index(drop=True)
    k = d["Strike"].astype(float).values
    c_oi, p_oi = d["Call OI"].astype(float).values, d["Put OI"].astype(float).values
    pay = np.array([(np.maximum(s - k, 0) * c_oi).sum() + (np.maximum(k - s, 0) * p_oi).sum() for s in k])
    curve = pd.Series(pay, index=k)
    mp = float(k[int(np.argmin(pay))])
    win = curve[(curve.index >= spot * (1 - band)) & (curve.index <= spot * (1 + band))]
    mg = float(win.idxmax()) if len(win) else float(k[int(np.argmax(pay))])
    return curve, mp, mg


def atr_points(c5, n=14):
    """5 minute candles se ATR (points). Candle kam ho to None."""
    if c5 is None or len(c5) < 3:
        return None
    h, l, cl = (c5[x].astype(float) for x in ("high", "low", "close"))
    tr = pd.concat([h - l, (h - cl.shift()).abs(), (l - cl.shift()).abs()], axis=1).max(axis=1)
    v = float(tr.tail(n).mean())
    return v if v > 0 else None


def simulate_trade(tm, bars, spot_now):
    """Entry ke baad ke 1-minute candles par SL / Target / Trailing SL chalao (candle mein pehle SL maana jata hai = safe andaaz).
    tm: side, entry, sl, tg, risk, act_r (trailing kitne R par shuru), trail_r (best bhav se kitni R door)."""
    buy = tm["side"] == "BUY"
    sgn = 1 if buy else -1
    entry, tg, risk = tm["entry"], tm["tg"], tm["risk"]
    sl, best = tm["sl"], entry
    out = {"status": "OPEN", "sl": sl, "best": best, "exit": None, "trailing": False}

    def step(hi, lo):
        nonlocal sl, best
        worst_px, best_px = (lo, hi) if buy else (hi, lo)
        if (worst_px - sl) * sgn <= 0:
            out["exit"] = sl
            out["status"] = "SL" if sl == tm["sl"] else ("BREAKEVEN" if sl == entry else "TRAIL SL")
            return True
        if (best_px - tg) * sgn >= 0:
            out["exit"], out["status"] = tg, "TARGET"
            return True
        if (best_px - best) * sgn > 0:
            best = best_px
        if (best - entry) * sgn >= tm["act_r"] * risk:
            new_sl = best - sgn * tm["trail_r"] * risk
            if (new_sl - sl) * sgn > 0:
                sl = new_sl
            out["trailing"] = True
        return False

    done = False
    for _, b in bars.iterrows():
        if step(float(b["high"]), float(b["low"])):
            done = True
            break
    if not done and spot_now:
        done = step(float(spot_now), float(spot_now))
    out["sl"], out["best"] = sl, best
    if out["exit"] is not None:
        out["pnl"] = (out["exit"] - entry) * sgn
    else:
        out["pnl"] = ((float(spot_now) if spot_now else entry) - entry) * sgn
    return out


def render_trade_tools(df, spot, ana, is_past=False):
    """Screen par kuch nahi dikhata: PCR record + Auto SL / Target / Trailing. Lines chart par aati hain.
    Sirf sidebar mein ek chhota 'Trade track' selector."""
    spot = float(spot)
    if is_past:
        return
    pcr_trend_record(df, spot)
    tm = st.session_state.get("trade_mgr")
    if tm and tm.get("inst") != inst_name:
        tm = None
    pick = st.sidebar.selectbox("Trade track (auto SL / Target / Trailing)", ["Band", "BUY abhi", "SELL abhi"],
                                index={"BUY": 1, "SELL": 2}.get((tm or {}).get("side"), 0), key="tm_pick")
    want = {"Band": None, "BUY abhi": "BUY", "SELL abhi": "SELL"}[pick]
    if want is None:
        st.session_state.pop("trade_mgr", None)
        st.session_state.pop("trade_res", None)
        return
    if not tm or tm["side"] != want:
        try:
            _c, _s, _ = fetch_candles(inst_key)
            atr = atr_points(day_5m_candles(_c, _s))
        except Exception:
            atr = None
        sgn = 1 if want == "BUY" else -1
        risk = (atr or spot * 0.003) * 1.5
        tm = {"inst": inst_name, "side": want, "entry": spot, "sl": spot - sgn * risk, "tg": spot + sgn * risk * 2,
              "risk": risk, "rr": 2.0, "act_r": 1.0, "trail_r": 1.0, "t0": ist_now()}
        st.session_state["trade_mgr"] = tm
        st.session_state.pop("trade_res", None)
    try:
        _c, _s, _ = fetch_candles(inst_key)
        bars = _c[_c["time"] > tm["t0"].replace(second=0, microsecond=0)] if _s == "intraday" else pd.DataFrame(columns=["high", "low"])
    except Exception:
        bars = pd.DataFrame(columns=["high", "low"])
    res = simulate_trade(tm, bars, spot)
    st.session_state["trade_res"] = res
    if res["status"] == "OPEN":
        st.sidebar.caption(f"{tm['side']} {tm['entry']:,.0f} · P&L {res['pnl']:+,.1f} pts ({res['pnl'] / tm['risk']:+.2f}R)"
                           + (" · 🔒 trailing" if res["trailing"] else ""))
    else:
        st.sidebar.caption(f"Trade band: {res['status']} · {res['pnl']:+,.1f} pts ({res['pnl'] / tm['risk']:+.2f}R)")


def render_page():
    df, spot = fetch_option_chain(inst_key, expiry_date)
    if not df.empty and chart_day == today_ist():
        df, _ov_msg = live_option_overlay(df, spot, n_strikes)
        st.session_state["_ov_msg"] = _ov_msg
    is_past = chart_day != today_ist()
    st.session_state["_is_past"] = is_past
    if is_past and st.session_state.get("play_on"):
        _advance_play()
    if is_past and not df.empty:
        pdf, pspot, perr = build_past_chain(df, chart_day, cur_past_t(), n_strikes)
        if pdf is None:
            st.warning(perr or "Is samay ka data nahi mila.")
            return
        df, spot = pdf, pspot

    if df.empty:
        st.warning(f"⚠️ {inst_name} ka data load nahi hua! Upstox Access Token check karein. Stock ho to uske F&O options na hon ya symbol badal gaya ho to bhi data nahi aata.")
    else:
        zp_state = st.session_state.get("zone_prev") or {}
        prev_z = zp_state.get("z") if (zp_state.get("inst") == inst_name and zp_state.get("exp") == expiry_date) else None
        if not is_past:                       # data sach mein badal raha hai ya nahi, saaf dikhao
            now_ = ist_now()
            sig_d = (float(spot), round(float(df[["Call LTP", "Put LTP", "Call Vol", "Put Vol"]].sum().sum()), 2))
            fr = st.session_state.get("fresh_sig")
            if not fr or fr[0] != (inst_name, expiry_date):
                fr = st.session_state["fresh_sig"] = ((inst_name, expiry_date), sig_d, now_, False)
            elif fr[1] != sig_d:
                fr = st.session_state["fresh_sig"] = (fr[0], sig_d, now_, True)
            age = int((now_ - fr[2]).total_seconds())
            seen = f"data aakhri baar {fr[2]:%H:%M:%S} par badla" if fr[3] else "abhi tak data mein badlav nahi dikha"
            open_ = now_.weekday() < 5 and (9, 15) <= (now_.hour, now_.minute) < (15, 30)
            msg = f"Screen refresh {now_:%H:%M:%S} · {seen} · {st.session_state.get('_ov_msg', '')}"
            if not open_:
                st.info(f"⚪ Market band hai · {msg}")
            elif age >= 30:
                st.error(f"🔴 DATA RUKA HUA HAI ({age} second se) · {msg}")
            elif fr[3]:
                st.success(f"🟢 LIVE · {msg}")
            else:
                st.warning(f"🟡 Jaanch ho rahi hai · {msg}")
        ana = analyze(df, spot, zone_pts, prev_z,
                      None if is_past else st.session_state.get("day_hi"), None if is_past else st.session_state.get("day_lo"))
        ana = liquidity_extras(df, spot, ana, None if is_past else veer_book(df, float(spot)),
                               None if is_past else st.session_state.get("day_hi"), None if is_past else st.session_state.get("day_lo"))
        ana["vi"] = volume_iv_levels(df, spot, vi_mode.startswith("IV")) if show_vi else None
        try:
            _mc = st.session_state.get("_merged_cache")        # bhaari hisaab har 60 second mein ek baar
            _same = bool(_mc) and _mc[0] == (inst_name, expiry_date)
            if is_past:
                ana["merged"] = []
            elif _same and (ist_now() - _mc[1]).total_seconds() < 60:
                ana["merged"] = _mc[2]
            else:
                try:
                    _new = merged_levels(df, spot)
                except Exception as _em2:
                    _dbg("merged_levels", _em2)
                    _new = []
                if not _new and _same:                        # data atka / level na bana to pichhli sahi lines rakho (gayab na hon)
                    _new = _mc[2]
                ana["merged"] = _new
                st.session_state["_merged_cache"] = ((inst_name, expiry_date), ist_now(), _new)
        except Exception as _em:
            ana["merged"] = []
            _dbg("merged_levels", _em)
        _voc = st.session_state.get("oc_levels") or {}
        _voc = _voc if _voc.get("inst") == inst_name else None
        _alerts = break_oi_alerts(df, spot, _voc, break_step)
        _akey = (inst_name, expiry_date)
        if not is_past:
            try:
                _alerts += advanced_alerts(df, _akey)
            except Exception as _e:
                st.caption(f"Advanced alert nahi bana: {_e}")
        try:
            if is_past:
                _cd, _src, _ = fetch_candles_for_day(inst_key, chart_day)
                if not _cd.empty:
                    _cd = _cd[_cd["time"] <= pd.Timestamp(datetime.combine(chart_day, cur_past_t()))].reset_index(drop=True)
            else:
                _cd, _src, _ = fetch_candles(inst_key)
            _c5a = day_5m_candles(_cd, _src)
            ana["combo"] = build_combo(df, spot, ana, n_strikes, _c5a)
            run_zone_alerts(ana, spot, _c5a)          # chart ki patti; Telegram par zone alert background se jata hai
        except Exception as _e:
            st.caption(f"COMBO zone / alert nahi bana: {_e}")

        if not is_past and market_open():
            for _msg in _alerts:
                tg_alert(f"{inst_name}: {_msg}")
        _sw = st.session_state.get("shift_watch") or {}
        _vs_slot = st.empty()                  # patti aaye ya jaye, ye jagah (element ginti) wahi rehti hai
        if not is_past and _sw.get("key") == _akey and _sw.get("vlog"):
            _vs_slot.info("📊 Volume shift (naya upar): " + "  |  ".join(reversed(_sw["vlog"])))
        try:
            _dem = ana["zone_sets"]["oi"]["demand"]
            _sup = ana["zone_sets"]["oi"]["supply"]
            st.session_state["oc_levels"] = {"inst": inst_name, "exp": expiry_date,
                                             "sup": float(_dem[0]["strike"]) if _dem else None,
                                             "res": float(_sup[0]["strike"]) if _sup else None}
        except Exception as _hx:
            _dbg("render_page", _hx)
        st.session_state["zone_prev"] = {
            "inst": inst_name, "exp": expiry_date,
            "z": {f"{b_}_{sd}": ana["zone_sets"][b_][sd][0]["strike"]
                  for b_ in ("vol", "oi") for sd in ("supply", "demand") if ana["zone_sets"][b_][sd]},
        }
        supply, demand = ana["supply"], ana["demand"]
        if focus_mode:
            st.markdown("<style>.block-container{padding-top:0.3rem !important;padding-bottom:0 !important;}.stApp h1,.stApp [data-testid=stCaptionContainer]{display:none !important;}</style>", unsafe_allow_html=True)
            st.caption(f"{inst_name} Spot {spot:,.2f} | Expiry {expiry_date} | PCR {ana['pcr']:.2f}")
            render_table(df, spot, n_strikes, ana, show_summary, inst_name, 780)
            return

        if chart_focus:
            st.markdown("<style>.block-container{padding-top:0.3rem !important;padding-bottom:0 !important;}.stApp h1,.stApp [data-testid=stCaptionContainer]{display:none !important;}</style>", unsafe_allow_html=True)
            st.caption(f"{inst_name} Spot {spot:,.2f} | Expiry {expiry_date} | Bias {ana['bias']}")
            render_charts(df, spot, ana, n_strikes, height=1300)
            return

        # ---- Smart Analysis (heading, line aur Market Bias patti hata di gayi) ----
        bias_col = "#dcfce7" if "BULL" in ana["bias"] else "#fee2e2" if "BEAR" in ana["bias"] else "#fef9c3"

        # ---- Table ----
        st.markdown("---")
        if is_past:
            pb1, pb2, pb3, pb4 = st.columns([1, 1, 1.4, 1.6])
            pb1.button("⏮ 1 min", on_click=_shift_past, args=(-1,))
            pb2.button("⏭ 1 min", on_click=_shift_past, args=(1,))
            pb3.button("⏸ Stop" if st.session_state.get("play_on") else "▶ Play", on_click=_toggle_play)
            pb4.selectbox("Speed (sec/min)", [1, 2, 3, 5], index=2, key="play_secs")
            st.caption(f"📅 {chart_day:%d-%m-%Y} · {cur_past_t():%H:%M} tak (pichhla data)")
        st.session_state["chain_ctx"] = {"df": df, "spot": spot, "n": n_strikes, "inst": inst_name, "exp": expiry_date}
        render_table(df, spot, n_strikes, ana, show_summary, inst_name, TABLE_H)

        # ---- Charts with Supply / Demand zones ----
        render_charts(df, spot, ana, n_strikes)
        try:
            render_trade_tools(df, spot, ana, is_past)
        except Exception as _e:
            st.caption(f"Trade tools nahi bane: {_e}")





@st.cache_data(ttl=600, show_spinner=False)
def fetch_hist_range(inst_key, interval, start_d, end_d):
    """Upstox historical-candle (day / 30minute) ek range ke liye."""
    key = enc(inst_key)
    try:
        r = requests.get(f"https://api.upstox.com/v2/historical-candle/{key}/{interval}/{end_d:%Y-%m-%d}/{start_d:%Y-%m-%d}",
                         headers=HEADERS, timeout=20).json()
        cs = (r.get("data") or {}).get("candles") or []
        if not cs:
            return pd.DataFrame()
        c = pd.DataFrame(cs).iloc[:, :6]
        c.columns = ["time", "open", "high", "low", "close", "volume"]
        c["time"] = pd.to_datetime(c["time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        return c.sort_values("time").reset_index(drop=True)
    except Exception:
        return pd.DataFrame()








def daily_structure(d, pivot=2, keep=4):
    """Daily price structure: swing high/low (support/resistance), BOS (breakout / breakdown), CHoCH (reversal)."""
    d = d.reset_index(drop=True)
    h = d["high"].astype(float).values
    l = d["low"].astype(float).values
    cl = d["close"].astype(float).values
    tm = d["time"]
    n = len(d)
    sh, sl = {}, {}
    for k in range(pivot, n - pivot):
        if h[k] == max(h[k - pivot:k + pivot + 1]):
            sh[k] = float(h[k])
        if l[k] == min(l[k - pivot:k + pivot + 1]):
            sl[k] = float(l[k])
    events, bos_lines = [], []
    trend, last_sh, last_sl = None, None, None
    for j in range(n):
        k = j - pivot
        if k in sh:
            last_sh = sh[k]
        if k in sl:
            last_sl = sl[k]
        if last_sh is not None and cl[j] > last_sh:
            kind = "CHoCH UP (reversal)" if trend == "down" else "BOS UP (breakout)"
            trend = "up"
            events.append((tm.iloc[j], kind, float(cl[j])))
            bos_lines.append((kind, last_sh))
            last_sh = None
        if last_sl is not None and cl[j] < last_sl:
            kind = "CHoCH DOWN (reversal)" if trend == "up" else "BOS DOWN (breakdown)"
            trend = "down"
            events.append((tm.iloc[j], kind, float(cl[j])))
            bos_lines.append((kind, last_sl))
            last_sl = None
    lines = []
    for k in sorted(sh)[-keep:]:
        lines.append({"lab": f"SH {sh[k]:,.1f}", "val": sh[k], "color": "#94a3b8", "dash": "2 3"})
        events.append((tm.iloc[k], "Swing High", sh[k]))
    for k in sorted(sl)[-keep:]:
        lines.append({"lab": f"SL {sl[k]:,.1f}", "val": sl[k], "color": "#94a3b8", "dash": "2 3"})
        events.append((tm.iloc[k], "Swing Low", sl[k]))
    for kind, lv in bos_lines[-3:]:
        if "CHoCH UP" in kind:
            lab, col = f"Reversal UP {lv:,.1f}", "#16a34a"
        elif "CHoCH DOWN" in kind:
            lab, col = f"Reversal DOWN {lv:,.1f}", "#dc2626"
        elif "BOS UP" in kind:
            lab, col = f"Breakout {lv:,.1f}", "#16a34a"
        else:
            lab, col = f"Breakdown {lv:,.1f}", "#dc2626"
        lines.append({"lab": lab, "val": lv, "color": col, "dash": "5 4"})
    return [], lines, events


def _set_struct(key, val):
    st.session_state[key] = val


def _flip_struct(key):
    st.session_state[key] = not st.session_state.get(key, True)


def swing_points(d, pivot):
    """Confirmed swing high / low: [(index, price), ...] dono lists, time order mein."""
    h = d["high"].astype(float).values
    l = d["low"].astype(float).values
    n = len(d)
    sh, sl = [], []
    for k in range(pivot, n - pivot):
        if h[k] == max(h[k - pivot:k + pivot + 1]):
            sh.append((k, float(h[k])))
        if l[k] == min(l[k - pivot:k + pivot + 1]):
            sl.append((k, float(l[k])))
    return sh, sl


def trend_from_swings(sh, sl):
    """Last 2 swing high aur 2 swing low se: HH+HL = UPTREND, LH+LL = DOWNTREND, warna RANGE."""
    if len(sh) < 2 or len(sl) < 2:
        return "KAM DATA", "swing 2 se kam hain"
    hh = sh[-1][1] > sh[-2][1]
    hl = sl[-1][1] > sl[-2][1]
    lh = sh[-1][1] < sh[-2][1]
    ll = sl[-1][1] < sl[-2][1]
    if hh and hl:
        return "UPTREND", "HH aur HL"
    if lh and ll:
        return "DOWNTREND", "LH aur LL"
    return "RANGE / MIXED", "swings ka order saaf nahi"


@st.cache_data(ttl=300, show_spinner=False)
def structure_trend(inst_key, tf_pick, months):
    """Chune hue timeframe aur range ke liye trend. Returns dict ya None."""
    today = today_ist()
    start = today - timedelta(days=31 * months + 5)
    if tf_pick == "1 घंटा":
        m = fetch_hist_range(inst_key, "30minute", start, today)
        if m.empty:
            return None
        d = m.set_index("time").resample("60min", origin="start_day", offset="9h15min").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna().reset_index()
        pv = 3
    else:
        d = fetch_hist_range(inst_key, "day", start, today)
        pv = 2
    if d is None or d.empty:
        return None
    sh, sl = swing_points(d, pv)
    label, detail = trend_from_swings(sh, sl)
    return {"label": label, "detail": detail,
            "sh": sh[-1][1] if sh else None, "sl": sl[-1][1] if sl else None}


@st.cache_data(ttl=600, show_spinner=False)
def structure_events_df(inst_key, months):
    """1 दिन aur 1 घंटा ke SH/SL, BOS, CHoCH events ek table mein (latest pehle)."""
    today = today_ist()
    start = today - timedelta(days=31 * months + 5)
    out = []
    d = fetch_hist_range(inst_key, "day", start, today)
    if not d.empty:
        _z, _l, ev = daily_structure(d, pivot=2, keep=4)
        out += [(t_, "1 दिन", k_, p_) for t_, k_, p_ in ev]
    m = fetch_hist_range(inst_key, "30minute", start, today)
    if not m.empty:
        h1 = m.set_index("time").resample("60min", origin="start_day", offset="9h15min").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna().reset_index()
        if not h1.empty:
            _z, _l, ev = daily_structure(h1, pivot=3, keep=4)
            out += [(t_, "1 घंटा", k_, p_) for t_, k_, p_ in ev]
    if not out:
        return pd.DataFrame()
    df = pd.DataFrame(out, columns=["Time", "TF", "Event", "Price"])
    df["Time"] = pd.to_datetime(df["Time"])
    df = df.sort_values("Time", ascending=False).reset_index(drop=True)
    df["Time"] = df["Time"].dt.strftime("%d-%m-%Y %H:%M")
    df["Price"] = df["Price"].round(2)
    return df


def render_structure_controls():
    """Chart ke upar ke 1M/2M/4M/SH-SL/BO-Rev buttons hata diye gaye; pehle se chuni hui values hi use hoti hain (2 mahina, SH/SL + BO/Rev on)."""
    st.session_state.setdefault("struct_months", 2)
    st.session_state.setdefault("struct_sw", True)
    st.session_state.setdefault("struct_bos", True)
    months = st.session_state["struct_months"]
    sw_on, bos_on = st.session_state["struct_sw"], st.session_state["struct_bos"]
    return months, sw_on, bos_on


def _struct_filter(lines, sw_on, bos_on):
    out = []
    for l_ in lines:
        is_sw = l_["lab"].startswith(("SH", "SL"))
        if (is_sw and sw_on) or ((not is_sw) and bos_on):
            out.append(l_)
    return out


@st.cache_data(ttl=300, show_spinner=False)
def structure_chart_sets_cached(inst_key_, months, sw_on, bos_on):
    """Structure chart ke price/volume sets: 5 minute cache (har rerun par dobara na banein)."""
    return structure_chart_sets(months, sw_on, bos_on)


def structure_chart_sets(months, sw_on, bos_on):
    """1D (key 1440) aur 1H (key 60) ka structure data, same chart ke liye."""
    today = today_ist()
    start = today - timedelta(days=31 * months + 5)
    out_p, out_v = {}, {}
    d = fetch_hist_range(inst_key, "day", start, today)
    if not d.empty:
        zones, lines, _ev = daily_structure(d, pivot=2, keep=4)
        data = price_chart_data(d, float(d["close"].iloc[-1]), EMPTY_ANA, "%d %b", f"sD{months}{sw_on}{bos_on}", True, False, False, [], False,
                                extra={"zones": zones, "lines": _struct_filter(lines, sw_on, bos_on)})
        out_p["1440"] = data
        out_v["1440"] = data
    m = fetch_hist_range(inst_key, "30minute", start, today)
    if not m.empty:
        h1 = m.set_index("time").resample("60min", origin="start_day", offset="9h15min").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna().reset_index()
        if not h1.empty:
            zones, lines, _ev = daily_structure(h1, pivot=3, keep=4)
            data = price_chart_data(h1, float(h1["close"].iloc[-1]), EMPTY_ANA, "%d %b %H:%M", f"sH{months}{sw_on}{bos_on}", True, False, False, [], False,
                                    extra={"zones": zones, "lines": _struct_filter(lines, sw_on, bos_on)})
            out_p["60"] = data
            out_v["60"] = data
    return out_p, out_v


# ---------------- POI + Confluence (option chain level vs chart zone) ----------------
def poi_levels(df, spot, ana, n=None):
    """Option chain se: POI (Call+Put OI max), top Call/Put OI strikes. Sirf ATM ke upar/niche n strikes (jo table me dikhte hain)."""
    d = df.sort_values("Strike").reset_index(drop=True).copy()
    if n:
        i0 = int((d["Strike"].astype(float) - spot).abs().idxmin())
        d = d.iloc[max(0, i0 - n): i0 + n + 1].reset_index(drop=True)
    d["Total OI"] = d["Call OI"].astype(float) + d["Put OI"].astype(float)
    poi = float(d.loc[d["Total OI"].idxmax(), "Strike"])
    top_c = d.nlargest(3, "Call OI")["Strike"].astype(float).tolist()
    top_p = d.nlargest(3, "Put OI")["Strike"].astype(float).tolist()
    fresh_c = float(d.loc[d["Call OI Chg"].idxmax(), "Strike"])
    fresh_p = float(d.loc[d["Put OI Chg"].idxmax(), "Strike"])
    return {"poi": poi, "top_call": top_c, "top_put": top_p,
            "fresh_call": fresh_c, "fresh_put": fresh_p}


def with_prev_days(candles):
    """Subah ke time aaj ki candles kam hoti hain, isliye zone ke liye pichle dino ki 1-minute candles bhi jodo."""
    if candles is None or candles.empty:
        return candles
    day = candles["time"].iloc[-1].date()
    prev = fetch_hist_range(inst_key, "1minute", day - timedelta(days=7), day - timedelta(days=1))
    if prev.empty:
        return candles
    new = candles[candles["time"].dt.date > prev["time"].iloc[-1].date()]
    return pd.concat([prev, new], ignore_index=True)


def chart_zones_15m(candles):
    """Chart ke zones: 15 min candles par detect_ob (bull = demand, bear = supply). Sirf jo abhi tak touch na hue (fresh)."""
    if candles is None or candles.empty:
        return []
    candles = with_prev_days(candles)
    c15 = resample_candles(candles, 15).reset_index(drop=True)
    if len(c15) < 10:
        return []
    out = []
    for kind, lo, hi in detect_ob(c15, mult=1.5, keep=6):
        cap = globals().get("zone_cap", 25)
        if cap and hi - lo > cap:                          # range chhoti: price ki taraf wala kinara rakho
            if kind == "bull":
                lo = hi - cap                              # demand: upar ka hissa (price pehle yahin aata hai)
            else:
                hi = lo + cap                              # supply: neeche ka hissa
        out.append({"type": "demand" if kind == "bull" else "supply", "lo": lo, "hi": hi})
    return out


def poi_confluence(lv, zones, tol):
    """Option chain ka level chart zone ke andar (ya tol points ke paas) ho to STRONG."""
    hits = []
    chain = [("POI", lv["poi"])] + [("Call OI", k) for k in lv["top_call"]] + [("Put OI", k) for k in lv["top_put"]]
    for name, k in chain:
        for z in zones:
            if z["lo"] - tol <= k <= z["hi"] + tol:
                # Call OI resistance hai -> supply se match; Put OI support hai -> demand se match; POI dono
                ok = (name == "POI") or (name == "Call OI" and z["type"] == "supply") or (name == "Put OI" and z["type"] == "demand")
                if ok:
                    hits.append(f"{name} {fs(k)} + {z['type'].upper()} zone {fs(round(z['lo']))}–{fs(round(z['hi']))}")
    return hits


def number_zones(zones, spot):
    """Demand aur Supply ki alag ginti: spot ke sabse paas wala zone 1."""
    out, count = [], {"demand": 0, "supply": 0}
    for z in sorted(zones, key=lambda z: abs((z["lo"] + z["hi"]) / 2 - spot)):
        count[z["type"]] += 1
        out.append(dict(z, no=count[z["type"]]))
    return out


def poi_chart_data(df, spot, ana, candles):
    """POI button ka data: POI/R/S levels, Range aur chain+chart match, sab chart ke andar banta hai."""
    lv = poi_levels(df, spot, ana, n_strikes)
    zones = chart_zones_15m(candles)
    tol = max(float(ana.get("step", 50)), spot * 0.0006)
    sup, res = ana.get("demand"), ana.get("supply")
    zr = f"{fs(sup['primary']['strike'])}–{fs(res['primary']['strike'])}" if sup and res else "—"
    poi, r, s_ = lv["poi"], lv["top_call"][0], lv["top_put"][0]
    levels = {}                                            # ek hi strike par POI/R/S ho to ek hi line
    for name, k, col in (("🎯 POI", poi, "#d97706"), ("R", r, "#dc2626"), ("S", s_, "#15803d")):
        it = levels.setdefault(k, {"names": [], "color": col})
        it["names"].append(name)
    out_l = [{"val": float(k), "color": it["color"],
              "lab": f"{' + '.join(it['names'])} {fs(k)}" + (f" ({k - spot:+.0f})" if k == poi else "")}
             for k, it in levels.items()]
    matched = []
    for z in number_zones([z for z in zones if poi_confluence(lv, [z], tol)], spot):
        matched.append({"lo": z["lo"], "hi": z["hi"], "side": z["type"],
                        "lab": f"{z['type'].upper()} {z['no']} · {fs(round(z['lo']))}–{fs(round(z['hi']))}",
                        "color": "#15803d" if z["type"] == "demand" else "#dc2626"})
    return {"levels": out_l, "zones": matched,
            "head": [f"Range {zr}", f"OI Range {fs(s_)}–{fs(r)}"]}


def html_table(df, dark):
    """Theme-aware HTML table (st.dataframe Streamlit ke system theme se chalta hai, isliye ye use karte hain)."""
    import html as _h
    fg = "#e5e7eb" if dark else "#111827"
    head_bg = "#1e293b" if dark else "#eef2f7"
    line = "#334155" if dark else "#e5e7eb"
    def cell(v):
        if v is None or (isinstance(v, float) and v != v):
            return "—"
        if isinstance(v, float):
            return f"{v:,.2f}"
        return _h.escape(str(v))
    head = "".join(f"<th style='padding:5px 6px;text-align:right;background:{head_bg};font-size:11px;"
                   f"border-bottom:1px solid {line}'>{_h.escape(str(c))}</th>" for c in df.columns)
    rows = []
    for _, r in df.iterrows():
        tds = "".join(f"<td style='padding:5px 6px;text-align:right;border-bottom:1px solid {line}'>{cell(v)}</td>" for v in r.values)
        rows.append(f"<tr>{tds}</tr>")
    return (f"<div style='overflow-x:auto;color:{fg}'><table style='width:100%;border-collapse:collapse;font-size:12px;color:{fg}'>"
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")








# Auto refresh: sirf data wala hissa dobara bante hai (fragment), poora page nahi, isliye screen smooth rehti hai
with _banner_slot:
    if hasattr(st, "fragment"):
        st.fragment(run_every=0.5)(render_live_nifty_banner)()   # Nifty LIVE: har 0.5 second
    else:
        render_live_nifty_banner()


# Background jaanch: browser band ho tab bhi (app jaagti rahe to) Telegram par zone alert
with st.sidebar.expander("📲 Telegram alert"):
    if TG_TOKEN and TG_CHAT:
        _reg = background_recorder()
        _reg["job"] = background_step
        st.caption(f"Background: {_reg['status']}")
        if st.button("Test message bhejo"):
            tg_alert(f"Veer Zone Pro test {ist_now():%H:%M:%S}", repeat_after=0)
            st.caption("Bhej diya. Telegram check karein.")
        if _tg_memory()["error"]:
            st.warning("Telegram error: " + _tg_memory()["error"])
    else:
        st.caption("Secrets mein TELEGRAM_BOT_TOKEN aur TELEGRAM_CHAT_ID daalein.")

if auto_refresh and hasattr(st, "fragment"):
    st.fragment(run_every=float(refresh_secs))(render_page)()
elif st.session_state.get("play_on") and hasattr(st, "fragment"):
    st.fragment(run_every=f"{int(st.session_state.get('play_secs', 3))}s")(render_page)()
else:
    render_page()
    if auto_refresh:                      # purane Streamlit version ke liye
        time.sleep(refresh_secs)
        st.rerun()


st.markdown(
    '<style>div[data-testid="stElementContainer"]:has(input[aria-label="shift_bridge"]),'
    'div[data-testid="stTextInput"]:has(input[aria-label="shift_bridge"])'
    '{position:absolute !important;left:-9999px;width:1px;height:1px;overflow:hidden;opacity:0;}'
    '[data-stale="true"],.stale-element{opacity:1 !important;transition:none !important;filter:none !important;}'
    '[data-testid="stMain"]{overflow-anchor:auto;font-variant-numeric:tabular-nums;}'
    'iframe{transition:none !important;}</style>',
    unsafe_allow_html=True)
st.text_input("shift_bridge", key="shift_bridge", label_visibility="collapsed", on_change=_shift_bridge_cb)
components.html(ANTI_SHAKE_JS, height=0)


# Chhupi galtiyan (pehle chup-chaap dab jaati thi): sirf dekhne ke liye, ginti = kitni baar aayi
with st.sidebar.expander("🛠 Chhupi galtiyan (debug)"):
    _hid = list(getattr(_VLOG, "veer_buf", []))
    if not _hid:
        st.caption("Abhi koi chhupi galti nahi mili ✅")
    else:
        st.caption(f"{len(_hid)} alag galti, nayi sabse upar. Baar-baar aaye to ×ginti badhti hai.")
        for _t, _w, _m, _n in reversed(_hid[-15:]):
            st.text(f"{_t}  {_w}" + (f"  ×{_n}" if _n > 1 else "") + f"\n   {_m}")
        if st.button("Saaf karo", key="clear_hidden_err"):
            _VLOG.veer_buf.clear()
            st.rerun()
