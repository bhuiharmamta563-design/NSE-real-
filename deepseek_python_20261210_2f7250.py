"""
Veer Zone Pro: Indices + Stocks (single file: app.py)

Install : pip install streamlit pandas numpy requests python-dotenv
Run     : streamlit run app.py

Secrets / .env keys:
  UPSTOX_ACCESS_TOKEN = "..."   (required, roz naya token)
  GEMINI_API_KEY      = "..."   (optional, FREE AI - aistudio.google.com)
  ANTHROPIC_API_KEY   = "..."   (optional, paid AI)
  GEMINI_MODEL        = "..."   (optional, default gemini-flash-latest)
"""
import hashlib
import json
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
import base64
import requests
import streamlit as st
import streamlit.components.v1 as components
from upstox_feed import FeedClient, change_pct
from dotenv import load_dotenv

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
    except Exception:
        pass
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

st.title(f"📊 Veer Zone Pro · {inst_name}")
st.caption("Live Option Chain & Zone Analytics")
_top_l, _top_r = st.columns([1, 2.2], gap="small")
_banner_slot = _top_l.container()
_vix_slot = _top_r.empty()


# ---------------- Expiry dates (auto) ----------------
def nifty_fallback_expiries(n=6):
    """API na chale to Nifty ki weekly expiry (har Mangalwar) khud nikalo. Holiday shift ka check nahi."""
    out, d = [], date.today()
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
                out = [e for e in exp if e >= str(date.today())]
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
    out, d = [], date.today()
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


chart_day = date.today()
st.session_state.setdefault("past_t", dt_time(11, 0))
zone_pts = {"supply": 0.0, "demand": 0.0}
show_vol_zones = st.sidebar.checkbox("📊 Volume zones chart par dikhao", value=True)
show_oi_zones = st.sidebar.checkbox("📈 OI zones chart par dikhao", value=True)
show_vi = st.sidebar.checkbox("🎯 Volume + IV Level (chart par)", value=True)
vi_mode = st.sidebar.radio("Level ki doori", ["Fixed (20-40 / 60-80)", "IV ke hisaab se"], index=1)
focus_mode = st.sidebar.checkbox("📺 Focus mode (sirf option chain)", value=False)
chart_focus = st.sidebar.checkbox("📈 Charts Focus mode (sirf charts)", value=False)
auto_refresh = st.sidebar.checkbox("🔄 Auto refresh (smooth, screen wahin rahegi)", value=True)
refresh_secs = 0.8
if auto_refresh:
    refresh_secs = st.sidebar.selectbox("Refresh kitne second mein", [0.8, 1, 2, 3, 4, 5, 10, 15, 30, 60], index=0)
# ===== NEW: Advanced Dealer Flow toggle (default OFF; baaki app untouched) =====
adv_dealer = st.sidebar.checkbox("🔬 Advanced Dealer Flow (GEX / Vanna / Charm / Skew)", value=False, key="adv_dealer_flow")
# ===== /NEW =====
break_step = 3.0
zone_cap = 25


# ---------------- Greeks: Black-Scholes (Upstox ke Greeks na aayen to) ----------------
RISK_FREE = 0.065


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
    return max(sec, 3600) / (365 * 86400)


def fill_greeks(df, spot, expiry):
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
        data = requests.get(url, headers=HEADERS).json()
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
                "Call Vol": cm.get("volume", 0),
                "Call OI Chg": cm.get("oi", 0) - cm.get("prev_oi", 0),
                "Call OI": cm.get("oi", 0),
                "Call IV": cg.get("iv", 0),
                "Call LTP": cm.get("ltp", 0),
                "Call Bid": cm.get("bid_price", 0), "Call Ask": cm.get("ask_price", 0),
                "Put Bid": pm.get("bid_price", 0), "Put Ask": pm.get("ask_price", 0),
                "Call PClose": cm.get("close_price", 0), "Put PClose": pm.get("close_price", 0),
                "Strike": item.get("strike_price"),
                "Call Key": c.get("instrument_key"),
                "Put Key": p.get("instrument_key"),
                "Put LTP": pm.get("ltp", 0),
                "Put IV": pg.get("iv", 0),
                "Put OI": pm.get("oi", 0),
                "Put OI Chg": pm.get("oi", 0) - pm.get("prev_oi", 0),
                "Put Vol": pm.get("volume", 0),
                "Call Delta": cg.get("delta", 0) or 0, "Put Delta": pg.get("delta", 0) or 0,
                "Call Gamma": cg.get("gamma", 0) or 0, "Put Gamma": pg.get("gamma", 0) or 0,
                "Call Vega": cg.get("vega", 0) or 0, "Put Vega": pg.get("vega", 0) or 0,
                "Call Theta": cg.get("theta", 0) or 0, "Put Theta": pg.get("theta", 0) or 0,
            })
        return fill_greeks(pd.DataFrame(rows), spot, expiry), spot
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame(), 0


# ---------------- Smart analysis engine (Supply / Demand zones) ----------------
def fs(x):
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


NEAR_K = 10
SHIFT_FRAC = 0.4


def analyze(df, spot, zone_pts=0.0, prev=None):
    d = df.sort_values("Strike").reset_index(drop=True).copy()
    diffs = np.diff(d["Strike"].astype(float).values)
    diffs = diffs[diffs > 0]
    step = float(diffs.min()) if len(diffs) else 50.0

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
    chgmax = {c: max(float(d[f"{c} OI Chg"].abs().max()), 1.0) for c in ("Call", "Put")}

    def make_zone(basis, side, rank, row):
        c = "Call" if side == "supply" else "Put"
        base = "Vol" if basis == "vol" else "OI"
        k = float(row["Strike"])
        pct = float(row[f"{c} {base}"]) / colmax[f"{c} {base}"] * 100
        chg = float(row[f"{c} OI Chg"])
        wz = w_side[side]
        hz = wz / 2
        _fr = max(-1.0, min(1.0, chg / chgmax[c]))
        _sh = _fr * wz * SHIFT_FRAC
        ctr = k - _sh if side == "supply" else k + _sh
        z = {
            "basis": basis, "side": side, "rank": rank, "strike": fs(k), "pct": pct,
            "primary": {"strike": fs(k), "score": pct, "oi": float(row[f"{c} OI"]),
                        "vol": float(row[f"{c} Vol"]), "chg": chg, "fresh": chg > 0},
            "low": round(ctr - hz, 2), "high": round(ctr + hz, 2), "width": wz, "shift": round(ctr - k, 2),
        }
        z["dist"] = (z["low"] - spot) if side == "supply" else (spot - z["high"])
        return z

    zone_sets = {"vol": {"supply": [], "demand": []}, "oi": {"supply": [], "demand": []}}
    second_store = {}
    for basis in ("vol", "oi"):
        for side in ("supply", "demand"):
            col = ("Call " if side == "supply" else "Put ") + ("Vol" if basis == "vol" else "OI")
            pool = d[d["Strike"] >= spot - step] if side == "supply" else d[d["Strike"] <= spot + step]
            pool = pool[pool[col] > 0]
            if pool.empty:
                continue
            atm_k = float(d.loc[(d["Strike"] - spot).abs().idxmin(), "Strike"])
            if side == "supply":
                near = pool[(pool["Strike"] >= atm_k) & (pool["Strike"] <= atm_k + NEAR_K * step)]
            else:
                near = pool[(pool["Strike"] <= atm_k + step) & (pool["Strike"] >= atm_k - NEAR_K * step)]
            if near.empty:
                near = pool
            i1 = near[col].idxmax()
            _near_rule = False
            if side == "demand":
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
            kp = (prev or {}).get(f"{basis}_{side}")
            if kp is not None and not _near_rule:
                rp = near[near["Strike"] == kp]
                if not rp.empty and float(rp[col].iloc[0]) >= 0.85 * float(near[col].max()):
                    i1 = rp.index[0]
            out = [make_zone(basis, side, 1, d.loc[i1])]
            k1, lim = float(d.loc[i1, "Strike"]), 10 * step
            if side == "supply":
                cand = pool[(pool["Strike"] > k1) & (pool["Strike"] <= k1 + lim)]
            else:
                cand = pool[(pool["Strike"] < k1) & (pool["Strike"] >= k1 - lim)]
            cand = cand[cand[col] >= 0.6 * colmax[col]]
            for rk, ix in enumerate(cand.sort_values(col, ascending=False).index, start=2):
                out.append(make_zone(basis, side, rk, d.loc[ix]))
            zone_sets[basis][side] = out
    zones_flat = [z for b_ in ("oi", "vol") for sd in ("supply", "demand") for z in zone_sets[b_][sd]]
    supply = (zone_sets["oi"]["supply"] or zone_sets["vol"]["supply"] or [None])[0]
    demand = (zone_sets["oi"]["demand"] or zone_sets["vol"]["demand"] or [None])[0]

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
        if int(sp_.notna().sum()) >= 3:
            sp_pct = sp_
            parts.append((0.15, (1 - (sp_ / 0.10).clip(0, 1)).fillna(0)))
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

    k = d["Strike"].values
    c_oi, p_oi = d["Call OI"].values, d["Put OI"].values
    pain = [(np.maximum(s - k, 0) * c_oi).sum() + (np.maximum(k - s, 0) * p_oi).sum() for s in k]
    max_pain = fs(k[int(np.argmin(pain))])

    tot_c, tot_p = float(d["Call OI"].sum()), float(d["Put OI"].sum())
    pcr = tot_p / max(tot_c, 1)
    chg_c, chg_p = float(d["Call OI Chg"].sum()), float(d["Put OI Chg"].sum())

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


# ---------------- Volume + IV Level ----------------
def iv_pct(v):
    try:
        f_ = float(v)
    except Exception:
        return 0.0
    if f_ != f_ or f_ <= 0:
        return 0.0
    return f_ * 100 if f_ <= 3 else f_


def volume_iv_levels(df, spot, use_iv=True):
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
        else:
            u = 20.0 if 20000 <= float(spot) <= 30000 else float(spot) * 0.0008
            offs, how = [(u, 2 * u), (3 * u, 4 * u)], "Fixed"
        zones = [tuple(sorted((k + sign * a, k + sign * b))) for a, b in offs]
        ltp = float(row.get(f"{side} LTP", 0) or 0)
        out[key] = {"strike": k, "iv": iv, "move": move, "how": how, "zones": zones,
                    "be": k + sign * ltp, "ltp": ltp, "vol": float(row[f"{side} Vol"]),
                    "chg": float(row.get(f"{side} OI Chg", 0) or 0)}
    return out


def vi_only(data, lv):
    zones = vi_chart_zones(lv) if lv else []
    lines = [l for l in data["lines"] if l["lab"].startswith("SPOT")]
    vals = ([v for z in zones for v in (z["lo"], z["hi"])] + [l["val"] for l in lines]
            + [c[1] for c in data["c"]] + [c[2] for c in data["c"]])
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.04 or 5
    near = ([v for z in zones for v in (z["lo"], z["hi"])] + [l["val"] for l in lines]
            + [v for c in data["c"][-90:] for v in (c[1], c[2])])
    npad = (max(near) - min(near)) * 0.06 or 5
    return dict(data, zones=zones, lines=lines, lo=min(near) - npad, hi=max(near) + npad, flo=lo - pad, fhi=hi + pad)


def vi_chart_zones(lv):
    out = []
    for key, name, color in (("supply", "VI SUPPLY", "#db2777"), ("demand", "VI DEMAND", "#0d9488")):
        for i, (lo, hi) in enumerate(lv[key]["zones"], 1):
            out.append({"label": "", "main": f"{name} {i}", "sec": "", "seccol": "", "secK": None, "secT": "",
                        "short": f"VI{i}", "side": key, "lo": float(lo), "hi": float(hi), "color": color,
                        "alpha": 0.22 if i == 1 else 0.13})
    return out


# ---------------- All-in-One chart (VI + POI + OI + Liquidity + PCR) ----------------
def liquidity_areas(c, spot, tol, keep=2, pivot=2):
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
                continue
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
        found.sort(key=lambda q: (-q["n"], -q["hi"] if kind == "buy" else q["lo"]))
        out += found[:keep]
    return out


def opening_sweeps(c, first=6):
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
    c = candles
    if c is None or c.empty or src != "intraday":
        c = pd.DataFrame()
        for d_ in last_trading_days(6):
            if d_ == date.today():
                continue
            c, _s, _e = fetch_candles_for_day(inst_key, d_)
            if not c.empty:
                break
    if c.empty:
        return c
    c = c[c["time"].dt.date == c["time"].iloc[-1].date()]
    return resample_candles(c, 5).reset_index(drop=True)


def strength_strikes(df, spot):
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
    mv = float(spot) * iv / 100 * np.sqrt(1 / 252)
    if not mv > 0:
        return []
    out = []
    for sg, word in ((1, "SUPPLY"), (-1, "DEMAND")):
        for i, (a, b) in enumerate(((0.5, 0.618), (0.786, 1.0)), 1):
            out.append({"name": f"{word} {i}", "sup": sg > 0, "full": tuple(sorted((p0 + sg * a * mv, p0 + sg * b * mv)))})
    return out


def prev_close_for(day):
    d_ = day
    for _ in range(7):
        d_ -= timedelta(days=1)
        if d_.weekday() < 5:
            c, _s, _e = fetch_candles_for_day(inst_key, d_)
            if not c.empty:
                return float(c["close"].iloc[-1])
    return None


def method_chart_data(base, zones, title, key):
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
    near = [x for x in levels if x["lo"] <= dhi + rng * 0.8 and x["hi"] >= dlo - rng * 0.8]
    lo = min([dlo] + [x["lo"] for x in near]) - rng * 0.18
    hi = max([dhi] + [x["hi"] for x in near]) + rng * 0.22
    out = dict(base)
    out.update(sig=f"{base['sig']}|{key}", lo=lo, hi=hi,
               flo=min([lo] + [x["lo"] - rng * 0.2 for x in levels]), fhi=max([hi] + [x["hi"] + rng * 0.2 for x in levels]),
               lq={"title": title, "bands": [], "sweeps": [], "levels": levels, "dhi": dhi, "dlo": dlo})
    return out


def combo_zones(spot, vi, m1, m2, lv, areas, keep=2, extra=None, total=5, min_n=2, word_pre=""):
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
        lo, hi, who = max(top, key=lambda x: x[1] - x[0])
        for a, b, w in sorted(cl):
            if w == who and abs(a - hi) < 1e-9:
                hi = b
        if hi - lo < pad:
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
    near, step = float(spot) * 0.004, float(spot) * 0.0001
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
    if c5 is None or c5.empty:
        return []
    day = c5["time"].iloc[-1].date()
    p0 = prev_close_for(day) if day == date.today() else float(spot)
    areas = liquidity_areas(c5.reset_index(drop=True), float(spot), max(float(spot) * 0.0006, 0.05), keep=1)
    ana["m2"] = method2_zones(p0, float(spot), atm_iv(df, float(spot))) if p0 else []
    zones = combo_zones(float(spot), ana.get("vi") or volume_iv_levels(df, spot, vi_mode.startswith("IV")),
                        method1_zones(df, float(spot)), ana["m2"],
                        poi_levels(df, spot, ana, n_strikes), areas, keep=keep, extra=extra, total=total, min_n=min_n, word_pre=word_pre)
    if extra:
        return zones
    if hist is None:
        hist = st.session_state.setdefault("combo_hist", {})
    key = f"{inst_name}|{day}"
    hist[key] = combo_moves(zones, float(spot), hist.get(key, []), f"{pd.Timestamp.now(tz='Asia/Kolkata'):%H:%M}")
    return zones


def implied_density(df, spot, T):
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
    cdf = np.maximum.accumulate(np.cumsum(f) * h - 0.5 * f * h)
    cdf = cdf / cdf[-1]
    return {"K": Km, "f": f, "cdf": cdf, "h": h, "cover": raw}


def prob_view(df, spot, ana, n_strikes, extra, c5, iv, td):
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
    sides[True].sort(key=lambda z: z["full"][0])
    sides[False].sort(key=lambda z: -z["full"][1])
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
    buf = max(spot * 0.0005, 8.0)
    plans = {}
    dem = [z for z in sides[False] if z["full"][1] <= spot + buf]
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


def plan_box_html(plans):
    f0 = lambda v: f"{v:,.0f}"
    dk = _dark()
    chip = ("display:inline-flex;flex-direction:column;align-items:center;justify-content:center;min-width:90px;flex:1 1 90px;"
            "box-sizing:border-box;padding:10px 4px;border-radius:12px;line-height:1.1")
    tone = ({"ent": ("rgba(59,130,246,.20)", "#3b82f6", "#bfdbfe"), "ex": ("rgba(239,68,68,.20)", "#ef4444", "#fecaca"),
             "tg": ("rgba(34,197,94,.20)", "#22c55e", "#bbf7d0")} if dk else
            {"ent": ("#eff6ff", "#93c5fd", "#1d4ed8"), "ex": ("#fef2f2", "#fca5a5", "#b91c1c"),
             "tg": ("#f0fdf4", "#86efac", "#15803d")})

    def one(lbl, val, k):
        bg_, bd_, tx_ = tone[k]
        return (f"<div style='{chip};background:{bg_};border:2px solid {bd_};color:{tx_}'>"
                f"<span style='font-size:16px;font-weight:800;letter-spacing:.3px'>{lbl}</span>"
                f"<span style='font-size:40px;font-weight:900'>{val}</span></div>")

    def row(tag, tcol, row_bg, row_bd, p, num=""):
        sub = (f"<div style='background:#fff;color:{tcol};font-size:clamp(17px,2.5vw,22px);font-weight:900;margin-top:8px;padding:5px 6px;"
               f"border-radius:8px'>{num}</div>") if num else ""
        pill = (f"<div style='background:{tcol};color:#fff;font-weight:900;font-size:clamp(22px,3.4vw,30px);line-height:1.2;padding:12px 6px;border-radius:12px;"
                f"min-width:clamp(92px,14vw,130px);flex:0 0 auto;white-space:nowrap;box-sizing:border-box;text-align:center'>{tag}{sub}</div>")
        if p:
            chips = one("एंट्री", f0(p["ent"]), "ent") + one("एग्जिट", f0(p["sl"]), "ex") + one("टारगेट", f0(p["tg"][0]), "tg")
        else:
            chips = f"<div style='font-size:21px;font-weight:900;color:{'#fff' if dk else tcol}'>—</div>"
        return (f"<div style='display:flex;flex-wrap:wrap;align-items:center;gap:6px;background:{row_bg};border:2px solid {row_bd};"
                f"border-left:8px solid {row_bd};border-radius:12px;padding:6px 8px;margin-top:6px'>{pill}{chips}</div>")

    buy_bg, sell_bg = ("#14532d", "#7f1d1d") if dk else ("#f0fdf4", "#fef2f2")
    def rows(tag, tcol, bg, bd, p):
        alt = p.get("alt") if p else None
        if not alt and not (p and p.get("note")):
            return row(tag, tcol, bg, bd, p)
        return (row(tag, tcol, bg, bd, p, p.get("note") or "#1")
                + (row(tag, tcol, bg, bd, alt, alt.get("note") or "#2") if alt else ""))

    return (rows("▲ BUY", "#15803d", buy_bg, "#16a34a", plans.get("BUY"))
            + rows("▼ SELL", "#b91c1c", sell_bg, "#dc2626", plans.get("SELL")))


# ===== NEW: Advanced Dealer Flow functions (kisi purane naam ko chhua nahi) =====
def adv_dealer_flow(df, spot, expiry_date):
    """GEX / Vanna / Charm / Skew — dealer positioning ka compact analysis.
    Purane analyze() / build_combo() / gamma_profile() ko chhua nahi; sirf df padhta hai."""
    if df is None or df.empty or not spot:
        return None
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call Gamma", "Put Gamma",
              "Call Delta", "Put Delta", "Call Vega", "Put Vega",
              "Call Theta", "Put Theta", "Call IV", "Put IV"):
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    d = d.sort_values("Strike").reset_index(drop=True)
    if d.empty:
        return None
    spot = float(spot)
    gex = (d["Call Gamma"] * d["Call OI"] - d["Put Gamma"] * d["Put OI"]) * (spot ** 2) * 0.01
    total_gex = float(gex.sum())
    cum = gex.cumsum().values
    zero_gamma = None
    for i in range(len(cum) - 1):
        if cum[i] == 0:
            zero_gamma = float(d["Strike"].iloc[i]); break
        if cum[i] * cum[i + 1] < 0:
            a, b = float(d["Strike"].iloc[i]), float(d["Strike"].iloc[i + 1])
            w = abs(cum[i]) / (abs(cum[i]) + abs(cum[i + 1]))
            zero_gamma = a + w * (b - a); break
    total_vex = float(((d["Call Vega"] * d["Call OI"] - d["Put Vega"] * d["Put OI"]) * 0.01).sum())
    total_charm = float((d["Call Theta"] * d["Call OI"] - d["Put Theta"] * d["Put OI"]).sum())
    ai = int((d["Strike"] - spot).abs().idxmin())
    c_iv, p_iv = float(d.loc[ai, "Call IV"]), float(d.loc[ai, "Put IV"])
    atm_skew = (p_iv - c_iv) * 100 if c_iv > 0 and p_iv > 0 else None
    op = d[(d["Strike"] < spot) & (d["Put Delta"].abs().between(0.20, 0.30))]
    oc = d[(d["Strike"] > spot) & (d["Call Delta"].between(0.20, 0.30))]
    skew_25d = (float(op["Put IV"].mean()) - float(oc["Call IV"].mean())) * 100 if not op.empty and not oc.empty else None
    score, reasons = 0, []
    if total_gex >= 0:
        score += 25; reasons.append("GEX +ve → dealers long gamma, range-bound (stabilise)")
    else:
        score -= 25; reasons.append("GEX −ve → dealers short gamma, volatility badhegi")
    if zero_gamma is not None:
        if spot > zero_gamma:
            score += 15; reasons.append(f"Spot {spot:,.0f} > zero-gamma {zero_gamma:,.0f} → trend-friendly")
        else:
            score -= 15; reasons.append(f"Spot {spot:,.0f} < zero-gamma {zero_gamma:,.0f} → chop risk")
    score += 10 if total_vex >= 0 else -10
    if atm_skew is not None:
        if atm_skew > 3:
            score -= 15; reasons.append(f"ATM put skew +{atm_skew:.1f}% → darr / bearish bias")
        elif atm_skew < -3:
            score += 15; reasons.append(f"ATM call skew {atm_skew:+.1f}% → greed / bullish bias")
        else:
            reasons.append(f"ATM skew {atm_skew:+.1f}% → neutral")
    if skew_25d is not None and skew_25d > 5:
        score -= 10; reasons.append(f"25Δ put skew +{skew_25d:.1f}% → downside hedging zyada")
    score = max(-100, min(100, score))
    if   score >= 40:  verdict, vcol = "BULLISH 🟢",       "#15803d"
    elif score >= 15:  verdict, vcol = "MILD BULLISH 🟢",  "#16a34a"
    elif score <= -40: verdict, vcol = "BEARISH 🔴",       "#b91c1c"
    elif score <= -15: verdict, vcol = "MILD BEARISH 🔴",  "#dc2626"
    else:              verdict, vcol = "NEUTRAL 🟡",       "#ca8a04"
    return {"gex": total_gex, "zero_gamma": zero_gamma, "vex": total_vex, "charm": total_charm,
            "atm_skew": atm_skew, "skew_25d": skew_25d, "score": score,
            "verdict": verdict, "verdict_color": vcol, "reasons": reasons}


def render_adv_dealer_panel(metrics):
    """Option chain ke andar embed hone wala compact panel (adv_dealer checkbox ON hone par)."""
    if not metrics:
        st.info("Advanced panel: data enough nahi (kam strikes ya Greeks missing).")
        return
    m = metrics
    dk = _dark()
    bg  = "#1e293b" if dk else "#f8fafc"
    bd  = "#334155" if dk else "#cbd5e1"
    fg  = "#e5e7eb" if dk else "#0f172a"
    sub = "#94a3b8" if dk else "#475569"

    def card(title, val, color, note=""):
        return (f"<div style='flex:1 1 128px;min-width:128px;background:{bg};border:1px solid {bd};"
                f"border-radius:10px;padding:8px 10px'>"
                f"<div style='font-size:11px;color:{sub};font-weight:600'>{title}</div>"
                f"<div style='font-size:17px;font-weight:800;color:{color};line-height:1.15'>{val}</div>"
                + (f"<div style='font-size:10px;color:{sub}'>{note}</div>" if note else "")
                + "</div>")

    zg  = f"{m['zero_gamma']:,.0f}" if m["zero_gamma"] is not None else "—"
    sk1 = f"{m['atm_skew']:+.2f}%"  if m["atm_skew"]  is not None else "—"
    sk2 = f"{m['skew_25d']:+.2f}%"  if m["skew_25d"]  is not None else "—"
    g_c = "#22c55e" if m["gex"]   >= 0 else "#ef4444"
    v_c = "#22c55e" if m["vex"]   >= 0 else "#ef4444"
    h_c = "#22c55e" if m["charm"] >= 0 else "#ef4444"

    st.markdown(
        f"<div style='background:{bg};border:2px solid {bd};border-radius:12px;padding:10px;margin-top:6px'>"
        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px'>"
        f"<div style='font-size:14px;font-weight:800;color:{fg}'>🔬 Advanced Dealer Flow "
        f"<span style='font-size:11px;color:{sub}'>· GEX / Vanna / Charm / Skew</span></div>"
        f"<div style='font-size:14px;font-weight:800;color:{m['verdict_color']}'>"
        f"{m['verdict']} · score {m['score']:+d}</div></div>"
        f"<div style='display:flex;flex-wrap:wrap;gap:6px'>"
        + card("NET GEX",        f"{m['gex']:+,.0f}",   g_c, "dealer Γ")
        + card("ZERO GAMMA",     zg,                    fg,  "flip level")
        + card("VEX (Vanna)",    f"{m['vex']:+,.0f}",   v_c, "IV shift")
        + card("CHARM",          f"{m['charm']:+,.0f}", h_c, "Θ decay")
        + card("ATM SKEW",       sk1,                   fg,  "put − call IV")
        + card("25Δ SKEW",       sk2,                   fg,  "OTM put − call")
        + "</div>"
        + "".join(f"<div style='font-size:11px;color:{sub};margin-top:4px'>• {r}</div>" for r in m["reasons"])
        + "</div>",
        unsafe_allow_html=True,
    )
# ===== /NEW =====


def deep_sources(df, spot, ana, n_strikes, wk=None, day=None):
    spot = float(spot)
    pad = spot * 0.0006
    pts = lambda nm, k: (nm, float(k) - pad, float(k) + pad)
    d = df.copy()
    for c in ("Strike", "Call OI", "Put OI", "Call OI Chg", "Put OI Chg"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) if c in d.columns else 0.0
    d = d.sort_values("Strike").reset_index(drop=True)
    extra, info = [], {}
    try:
        mp = float(str(ana.get("max_pain")).replace(",", ""))
        extra.append(pts("PIN", mp)); info["pin"] = mp
    except Exception:
        pass
    try:
        if d["Call OI Chg"].max() > 0:
            extra.append(pts("OIΔ", d.loc[d["Call OI Chg"].idxmax(), "Strike"]))
        if d["Put OI Chg"].max() > 0:
            extra.append(pts("OIΔ", d.loc[d["Put OI Chg"].idxmax(), "Strike"]))
    except Exception:
        pass
    try:
        iv = iv_max_info(df, spot, n_strikes)
        if iv:
            extra.append(pts("IVx", iv["strike"]))
    except Exception:
        pass
    try:
        ai = int((d["Strike"] - spot).abs().idxmin())
        v = d.iloc[max(ai - n_strikes, 0): ai + n_strikes + 1]
        v = v[(v["Call OI"] > 0) & (v["Put OI"] > 0)]
        big = max(float(v["Call OI"].max()), float(v["Put OI"].max())) * 0.15 if len(v) else 0
        v = v[(v["Call OI"] + v["Put OI"]) > big]
        if len(v) >= 3:
            pc = v["Put OI"] / v["Call OI"]
            extra.append(pts("PCR", v.loc[pc.idxmax(), "Strike"]))
            extra.append(pts("PCR", v.loc[pc.idxmin(), "Strike"]))
    except Exception:
        pass
    try:
        fl = gamma_profile(df, spot)
        if fl[0]:
            extra.append(pts("FLIP", fl[0]))
        info["gnet"] = fl[1]
    except Exception:
        pass
    if wk:
        extra += [pts("WK", wk[0]), pts("WK", wk[1])]
    if day:
        extra += [pts("DAY", day[0]), pts("DAY", day[1])]
    q = None
    try:
        q = atm_straddle(df, spot)
    except Exception:
        pass
    info.update(pcr=ana.get("pcr"), theta=(q or {}).get("theta"), vega=(q or {}).get("vega"))
    return extra, info


def deep_title(info, n_src):
    bits = [f"DEEP · {n_src} tarike"]
    try:
        bits.append(f"PCR {float(info['pcr']):.2f}")
    except Exception:
        pass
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
    r = df.loc[(df["Strike"] - spot).abs().idxmin()]
    ce, pe = float(r["Call LTP"]), float(r["Put LTP"])
    if not (ce > 0 and pe > 0):
        return None
    k = float(r["Strike"])
    g = lambda c: float(r.get(c, 0) or 0)
    return {"k": k, "ce": ce, "pe": pe, "val": ce + pe, "lo": k - ce - pe, "hi": k + ce + pe,
            "theta": g("Call Theta") + g("Put Theta"), "vega": g("Call Vega") + g("Put Vega")}


def atm_window(df, spot, n):
    d = df.sort_values("Strike").reset_index(drop=True)
    i = int((d["Strike"] - spot).abs().idxmin())
    return d.iloc[max(i - n, 0): i + n + 1].reset_index(drop=True)


def wall_shift(df, prev, now):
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
    out = []
    for side, nm, col in (("Call", "कॉल वॉल", "#b91c1c"), ("Put", "पुट वॉल", "#15803d")):
        w = (walls or {}).get(side)
        if not w:
            continue
        arrow = "" if w["from"] is None else (" ▲" if w["k"] > w["from"] else " ▼")
        out.append(f"<div>🧱 <b style='color:{col}'>{nm} {fs(w['k'])}{arrow}</b></div>")
    return "".join(out)


def straddle_strip_html(q):
    dk = _dark()
    bg, fg, bd = ("#1e293b", "#e5e7eb", "#334155") if dk else ("#f1f5f9", "#1e293b", "#cbd5e1")
    return (f"<div style='background:{bg};color:{fg};border:1px solid {bd};border-radius:10px;padding:5px 10px;font-size:12px;line-height:1.5;margin:2px 0'>"
            f"📏 <b>ATM स्ट्रैडल · {fs(q['k'])}</b> : कॉल <b>{q['ce']:.1f}</b> + पुट <b>{q['pe']:.1f}</b> = <b>{q['val']:.1f}</b>"
            f" · एक्सपायरी तक रेंज: <b style='color:#15803d'>{q['lo']:,.0f}</b> से <b style='color:#b91c1c'>{q['hi']:,.0f}</b></div>")


def chain_summary_html(straddle, walls, n=None, notes=()):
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
    out = {}
    ks = [float(x) for x in strikes]
    seen = set()
    for z in sorted((ana or {}).get("combo") or [], key=lambda q: -q["n"]):
        mid = sum(z["full"]) / 2
        k = min(ks, key=lambda x: abs(x - mid))
        gap = min([b - a for a, b in zip(ks, ks[1:]) if b > a] or [0])
        if abs(k - mid) > gap:
            continue
        cls, word = ("s", "S") if z["sup"] else ("d", "D")
        if (k, cls) in seen:
            continue
        seen.add((k, cls))
        out.setdefault(k, []).append(f'<div class="cz {cls}">⭐{word} {z["n"]}/5</div>')
    for side, w in ((ana or {}).get("walls") or {}).items():
        if w["from"] is not None:
            out.setdefault(w["k"], []).append(f'<div class="cz w">{side[0]}-WALL {"▲" if w["k"] > w["from"] else "▼"}</div>')
    return out


def zone_alerts(zones, spot, c5, now, state, near=None):
    near = near if near is not None else float(spot) * 0.0008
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
        word = " ".join(name.split()[:2])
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
        if not any(t == tag and abs(m - mid) <= float(spot) * 0.002 for t, m in seen):
            seen.append((tag, mid))
            speak.append(voice)
    items.sort(key=lambda x: {"broke": 0, "in": 1, "near": 2}[x["kind"]])
    return items[:4], speak


def run_zone_alerts(ana, spot, c5):
    ana["zalerts"] = []
    if c5 is None or c5.empty or c5["time"].iloc[-1].date() != chart_day:
        return []
    if chart_day == date.today():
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
    return {}


def record_zone_results(zones, spot, c5, now, st_):
    now = pd.Timestamp(now)
    snaps = st_.setdefault("snaps", {})
    tests = st_.setdefault("tests", [])
    snaps.setdefault(now.floor("5min"), (now, list(zones)))
    if c5 is None or c5.empty:
        return tests
    gap = float(spot) * 0.0008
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
                frm = 1 if prev > hi else (-1 if prev < lo else 0)
                if not frm or not (lo_ <= hi and hi_ >= lo):
                    continue
                mid = (lo + hi) / 2
                if any(x["Result"] == "Chal raha" and x["Source"] == src and abs((x["Low"] + x["High"]) / 2 - mid) <= float(spot) * 0.002
                       for x in tests):
                    continue
                tests.append({"Time": f"{t0:%H:%M}", "Source": src, "Zone": " ".join(name.split()[:2]), "Low": round(lo, 2),
                              "High": round(hi, 2), "Aaya": "upar se" if frm > 0 else "niche se", "Result": "Chal raha",
                              "Faisla": "", "_from": frm})
        for x in tests:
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
    for key in list(store):
        if key.rsplit("|", 1)[1] != str(today):
            store.pop(key, None)


def ist_now():
    return pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)


def background_step(reg):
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
    ana = analyze(df, spot, zone_pts, None)
    ana["vi"] = volume_iv_levels(df, spot, vi_mode.startswith("IV"))
    c5 = day_5m_candles(c, src)
    combo = build_combo(df, spot, ana, n_strikes, c5, hist=reg["hist"])
    zones = [(src_, z["name"], float(z["full"][0]), float(z["full"][1]))
             for src_, zs in (("COMBO", combo), ("M2", ana.get("m2") or [])) for z in zs]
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
    try:
        e = pd.Timestamp(str(expiry)).date() + timedelta(days=1)
        return max(1, int(np.busday_count(date.today(), e)))
    except Exception:
        return 1


def greek_ranges(df, spot, td):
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
            for j in range(i + 2, len(vals)):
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
    base, bh = y + 150, 100
    text(left, y + 28, "Strike wise PCR (hara: 1 se upar = support, laal: 1 se niche = resistance)")
    bw = (W