"""
Veer Zone Pro: Indices + Stocks (single file: app.py)

Install : pip install -r requirements.txt   (streamlit pandas numpy requests python-dotenv)
          upstox_feed.py isi folder mein app.py ke saath rakhein (FeedClient, change_pct)
Run     : streamlit run app.py

Secrets / .env keys:
  UPSTOX_ACCESS_TOKEN = "..."   (required, roz naya token)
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
from datetime import datetime, timedelta
from datetime import time as dt_time
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from upstox_feed import FeedClient
from dotenv import load_dotenv
from veer_calc import (
    today_ist,
    INDEXES,
    STOCKS,
    OTHER_STOCK,
    enc,
    PAGE_DARK,
    PAGE_LIGHT,
    SIDEBAR_FIX,
    INPUT_CSS_LIGHT,
    INPUT_CSS_DARK,
    STATIC_3D_CSS,
    nifty_fallback_expiries,
    last_trading_days,
    zone_pts,
    vi_mode,
    fresh_vol_on,
    DIV_MODES,
    GD_VARIANTS,
    break_step,
    RISK_FREE,
    _ncdf,
    bs_greeks,
    years_to_expiry,
    fill_greeks,
    touch_prob,
    add_touch,
    gamma_profile,
    fs,
    gamma_delta_value,
    NEAR_K,
    SHIFT_FRAC,
    iv_pct,
    volume_iv_levels,
    footprint_ladder,
    buildup_code,
    fresh_vol_df,
    sd_levels,
    vi_only,
    vi_chart_zones,
    liquidity_areas,
    opening_sweeps,
    strength_strikes,
    method1_zones,
    atm_iv,
    method2_zones,
    combo_zones,
    combo_moves,
    implied_density,
    plans_from_zones,
    confluence_plans,
    PLAN_JS,
    atm_straddle,
    atm_window,
    wall_shift,
    wall_bar_html,
    strike_extra_tags,
    zone_alerts,
    ist_now,
    trading_days_to,
    greek_ranges,
    liq_chart_data,
    pcr_window,
    SCROLL_JS,
    pct_s,
    iv_max_info,
    fmt_vol,
    chg_cell,
    plain_cell,
    ltp_cell,
    shift_header_html,
    buildup_tag,
    into_cell,
    bs_html,
    TABLE_STRIKES,
    TABLE_H,
    table_view,
    pdf_cell,
    shift_step,
    DV_BG,
    DV_DN,
    DV_UP,
    DV_BORDER,
    DV_MUTED,
    DARK_CSS,
    TABLE_CSS,
    TABLE_UPDATE_JS,
    ANTI_SHAKE_JS,
    BLEED_JS,
    TABLE_3D_CSS,
    CTL_CSS,
    DIV_MENU_HTML,
    WR_TBL_JS,
    DIV_MENU_JS,
    SHIFT_BRIDGE_JS,
    PUSH_TEMPLATE,
    push_html,
    _pfmt,
    zone_groups,
    zone_name,
    group_tag,
    BREACH_CANDLES,
    breach_check,
    zone_items,
    FS_JS,
    ZOOM_JS,
    _CHART_CFG,
    _cfg,
    smc_items,
    zone_shift_pts,
    WEAK_SHIFT_PTS,
    WEAK_MODES,
    apply_zone_offset,
    _int_tv,
    resample_candles,
    EMPTY_ANA,
    pdf_sr_side,
    pdf_sr_tag,
    COA_TILT,
    COA_NAMES,
    PDF_NO,
    COA_PLAN,
    COA_TABLE,
    PDF_TOPBOT,
    SHOW_COA_BOX,
    EREV_UNWIND_MIN,
    EREV_UNWIND_PCT,
    erev_touch_count,
    soc_classify,
    SOC_GUIDE,
    _iv_txt,
    vix_ranges,
    vix_range_html,
    _ist_now,
    VEER_MIN_BIAS,
    VEER_MIN_AGREE,
    VEER_MIN_VOTES,
    VEER_MIN_RR,
    VEER_WIN,
    _vr_bs,
    _vr_iv,
    _vr_n,
    poc_engine,
    PV_KEEP_DAYS,
    _pv_va,
    pv_level_status,
    pv_greeks,
    _pv_pct,
    _pv_short,
    poc_plan_view,
    pv_level_score,
    ltp_chart_zones,
    poc_chart_zones,
    adv_swings,
    adv_consensus,
    adv_atr,
    adv_probability,
    adv_demand_supply,
    adv_greeks,
    veer_lines,
    WR_ACC,
    wr_levels,
    shift_analysis,
    FEED_NIFTY_KEY,
    snap_ago,
    volume_between,
    market_open,
    pain_curve,
    atr_points,
    simulate_trade,
    _side_ladder,
    sandwich_view,
    sandwich_zone_items,
    sandwich_html,
    AI_API_URL,
    AI_DEFAULT_MODEL,
    AI_CACHE_TTL_SECONDS,
    AI_REQUEST_TIMEOUT,
    AI_SYSTEM_PROMPT,
    AIAnalysisError,
    daily_structure,
    swing_points,
    trend_from_swings,
    _struct_filter,
    poi_levels,
)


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


@st.cache_resource(show_spinner=False)
def http_session():
    """Ek hi connection baar-baar use hota hai (keep-alive), har call par naya TLS handshake nahi."""
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=20, max_retries=1))
    return s


HTTP = http_session()


def resolve_stock(symbol):
    """Stock symbol -> Upstox instrument_key (Instrument Search API), session mein yaad rakhta hai."""
    cache = st.session_state.setdefault("stock_keys", {})
    if symbol in cache:
        return cache[symbol]
    try:
        r = HTTP.get(
            "https://api.upstox.com/v2/instruments/search",
            headers=HEADERS,
            params={"query": symbol, "exchanges": "NSE", "segments": "EQ", "records": 10},
            timeout=20,
        ).json()
        if r.get("status") != "success":                      # token expire waghera ab debug log mein dikhega
            _dbg("resolve_stock", RuntimeError(str(r.get("errors") or r)[:120]))
        items = [i for i in r.get("data", []) if i.get("instrument_type") == "EQ"]
        exact = [i for i in items if str(i.get("trading_symbol", "")).upper() == symbol.upper()]
        hit = (exact or items or [None])[0]
        if hit:
            cache[symbol] = hit["instrument_key"]
            return cache[symbol]
    except Exception as _hx:
        _dbg("resolve_stock", _hx)
    return None


theme_pick = st.sidebar.radio("Theme", ["🌙 Dark", "🌆 Dim", "🌤️ Soft", "☀️ Light"], horizontal=True, index=2)
st.session_state["theme_dark"] = theme_pick.startswith(("🌙", "🌆"))
brightness = st.sidebar.slider("🔆 Roshni kam / zyada (%)", 0, 100, 100, 5)
BRIGHT_CSS = ("<style>.stApp::before {content:''; position:fixed; inset:0; pointer-events:none; z-index:1000001;transform:translateZ(0);will-change:transform;"
              f"background:rgba(0,0,0,{(100 - brightness) * 0.009:.3f});}}</style>")
# Dim = Dark se thoda halka, Soft = Light se kam chamak: poore screen par ek patli rang ki parat (click par asar nahi)
_tint = {"🌆 Dim": ("#121927", "screen"), "🌤️ Soft": ("#d8c9a3", "multiply")}.get(theme_pick)
THEME_TINT = ("<style>.stApp::after {content:''; position:fixed; inset:0; pointer-events:none; z-index:1000000;transform:translateZ(0);will-change:transform;"
              f"background:{_tint[0]}; mix-blend-mode:{_tint[1]};}}</style>") if _tint else ""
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
# View button: title ke neeche ek hi line mein, 4 rangeen button
_vk = ".st-key-k_view"
_vg = f"{_vk} div[role=radiogroup]"      # har Streamlit version mein: group ka har seedha bachcha = ek button
_vcss = (f"{_vk},{_vk} div[data-testid=stRadio],{_vg}{{width:100% !important;max-width:100% !important;}}"
         f"{_vg}{{display:flex !important;flex-direction:row !important;flex-wrap:nowrap !important;gap:5px !important;}}"
         f"{_vg}>*{{flex:1 1 auto;display:flex;justify-content:center;border-radius:10px;opacity:.6;}}"
         f"{_vg} label{{width:100%;margin:0 !important;padding:9px 3px !important;display:flex;justify-content:center;}}"
         f"{_vg} label div:has(+ [data-testid=stMarkdownContainer]),{_vg} label div:has(+ div [data-testid=stMarkdownContainer]){{display:none !important;}}"
         f"{_vg} label p{{font-size:clamp(.72rem,3.3vw,.95rem);font-weight:800;white-space:nowrap;color:#fff !important;}}"
         f"{_vg}>*:has(input:checked){{opacity:1;box-shadow:inset 0 0 0 2px #fff,0 0 0 2px #111;}}")
for _i, _c in enumerate(["#7c3aed,#c026d3", "#1d4ed8,#0284c7", "#047857,#0d9488", "#c2410c,#dc2626"], 1):
    _vcss += f"{_vg}>*:nth-child({_i}){{background:linear-gradient(135deg,{_c});}}"
st.markdown(f"<style>{_vcss}</style>", unsafe_allow_html=True)
view = st.radio("View", ["Sab", "Option chain", "Chart", "LTP Zone"], key="k_view", label_visibility="collapsed")
focus_mode, chart_focus, zone_only = view == "Option chain", view == "Chart", view == "LTP Zone"
_top_l, _top_r = st.columns([1, 2.2], gap="small")
_banner_slot = _top_l.container()   # Nifty LIVE banner yahin dikhega (fragment niche define hone ke baad bharta hai)
_vix_slot = _top_r.empty()          # India VIX range ka box Nifty LIVE ke side mein


@st.cache_data(ttl=300, show_spinner=False)
def fetch_expiries(inst_key):
    """Expiry list (5 minute cache). Failure par exception: cache mein nahi jata, agli run mein dobara try hota hai."""
    url = f"https://api.upstox.com/v2/option/contract?instrument_key={enc(inst_key)}"
    last_msg = "koi jawab nahi"
    for attempt in range(3):
        try:
            resp = HTTP.get(url, headers=HEADERS, timeout=20)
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
sandwich_on = st.sidebar.checkbox("🥪 Sandwich ज़ोन चार्ट पर दिखाओ", value=True,
                                  help="Spot ke sabse paas ki Call/Put deewar, badi deewar aur patle strike chart par patti ke roop mein")


chart_day = today_ist()   # historical ab nahi; hamesha aaj ka data
st.session_state.setdefault("past_t", dt_time(11, 0))   # pichhli date ka replay samay (page ke buttons se badalta hai)
show_vol_zones = st.sidebar.checkbox("📊 Volume zones chart par dikhao", value=True)
sw_detail = st.sidebar.checkbox("🥪 Sandwich: zyada likha hua (OI, Volume, tag)", value=False)
show_oi_zones = st.sidebar.checkbox("📈 OI zones chart par dikhao", value=True)
show_vi = st.sidebar.checkbox("🎯 Volume + IV Level (chart par)", value=True)
chart_gap_pct = st.sidebar.slider("📐 Chart ke upar/niche khali jagah (%)", 0, 30, 10, step=5,
                                  help="Zone charts (VEER ZONE, COMBO, MEGA, PROB, GEX...) mein candle ke upar-niche kitni khali jagah rahe. Kam = candle bade dikhengi. Badalne par chart ka zoom reset hota hai.")
CHART_GAP = chart_gap_pct / 100.0
pdf_sr_on = st.sidebar.checkbox("📘 Support / Resistance: LTP Calculator tareeka", value=True)
if st.session_state.get("div_mode") not in DIV_MODES:
    st.session_state["div_mode"] = DIV_MODES[0]
DIV_MODE = st.sidebar.radio("🧮 Diversion formula (EOS / EOR)", DIV_MODES, key="div_mode",
                            help="EOS = Support strike − Put diversion, EOR = Resistance strike + Call diversion. "
                                 "Premium: diversion = us side ka LTP. LTP Ratio: Step × Side LTP ÷ (Call LTP + Put LTP). "
                                 "Delta: Step × (Delta + Gamma ka hisaab) × 0.85 (Gamma ka tareeka neeche chuno). Combined: teeno ka average. "
                                 "Option chain aur chart ke 🧮 button se bhi badal sakte hain.")

if st.session_state.get("gd_variant") not in GD_VARIANTS:
    st.session_state["gd_variant"] = GD_VARIANTS[5]      # default: 6) Delta × (1 + √(Gamma·Step)); ATM par ~25-26 points ke aas paas
GD_VARIANT = st.sidebar.selectbox("γ Delta mein Gamma kaise milana hai (Delta aur Combined mode mein)", GD_VARIANTS, key="gd_variant",
                                  help="Delta ke saath Gamma ko kaise milana hai: jod, ghata, guna, % ya varg-mool. '7) Sirf Delta' chunne par Gamma nahi lagta. Chart aur option chain ke EOS / EOR turant badal jayenge.")
SHOW_MID_DIV = st.sidebar.checkbox("〰️ Chart par beech wale strike ke EOS·M / EOR·M", value=True, key="k_mid_div",
                                   help="Support aur Resistance ke beech jo strike spot ke sabse paas ho, uske do level (neeche EOS·M, upar EOR·M) chart par dikhte hain.")
chain_3d_on = st.sidebar.checkbox("🧊 Option chain 3D look", value=True, key="k_chain_3d")
show_div_chain = st.sidebar.checkbox("🔀 Option chain mein har strike par EOS / EOR (Diversion)", value=True, key="k_div_chain",
                                      help="Call LTP ke neeche EOR (Strike + Call diversion), Put LTP ke neeche EOS (Strike − Put diversion). Upar chuna hua Diversion formula lagta hai.")


auto_refresh = st.sidebar.checkbox("🔄 Auto refresh (smooth, screen wahin rahegi)", value=True)
refresh_secs = 1
if auto_refresh:
    refresh_secs = st.sidebar.selectbox("Refresh kitne second mein", [0.2, 0.3, 0.5, 0.8, 1, 2, 3, 4, 5, 10, 15, 30, 60], index=4)


# ---------------- Option chain data ----------------
@st.cache_data(ttl=0.7, show_spinner=False)
def fetch_option_chain(inst_key, expiry):
    url = (
        "https://api.upstox.com/v2/option/chain"
        f"?instrument_key={enc(inst_key)}&expiry_date={expiry}"
    )
    try:
        data = HTTP.get(url, headers=HEADERS, timeout=10).json()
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


def div_offset_by(d, k, side, step, mode):
    """Diversion (points) ek strike par, diye hue mode se. mode: "Premium" | "LTP Ratio" | "Delta" | "Combined".
    Combined = jitne tareeke bane unka average. Data na mile to 0.0."""
    try:
        r = d[d["Strike"] == k]
        if r.empty:
            return 0.0
        r = r.iloc[0]
        own = float(r.get(f"{side} LTP", 0) or 0)
        oth = float(r.get(("Put" if side == "Call" else "Call") + " LTP", 0) or 0)
        if own <= 0:
            return 0.0
        dl = abs(float(r.get(f"{side} Delta", 0) or 0))
        gm = abs(float(r.get(f"{side} Gamma", 0) or 0))      # Delta ke andar Gamma ka hisaab (sidebar ka tareeka); Combined mein bhi yahi Delta jata hai
        vals = {"Premium": own,
                "LTP Ratio": float(step) * own / (own + oth) if own + oth > 0 else None,
                "Delta": float(step) * gamma_delta_value(dl, gm, float(step), float(k), globals().get("GD_VARIANT", GD_VARIANTS[5])) * 0.85 if dl > 0 else None}
        if mode.startswith("Combined"):
            ok = [v for v in vals.values() if v is not None]
            return sum(ok) / len(ok) if ok else own
        key = "Delta" if mode.startswith("Delta") else ("LTP Ratio" if mode.startswith("LTP Ratio") else "Premium")
        v = vals[key]
        if v is None:                               # Delta nahi mila: LTP Ratio, phir Premium
            v = vals["LTP Ratio"] if vals["LTP Ratio"] is not None else own
        return float(v)
    except Exception:
        return 0.0


def div_offset(d, k, side, step):
    """Sidebar ke DIV_MODE wala diversion (points). EOS = K - Put diversion, EOR = K + Call diversion."""
    return div_offset_by(d, k, side, step, globals().get("DIV_MODE", "Premium"))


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


def plan_box_html(plans):
    """PROB view: Chart ke upar BUY aur SELL plan, bold aur halke rang mein (entry = neela, exit = laal, target = hara)."""
    f0 = lambda v: f"{v:,.0f}"
    dk = _dark()
    chip = ("display:inline-flex;flex-direction:column;align-items:center;justify-content:center;min-width:90px;flex:1 1 90px;"
            "box-sizing:border-box;padding:10px 4px;border-radius:999px;line-height:1.1")
    # (background, border, text): halke tint + patla border + gehra text, taaki rang kam gaadha dikhe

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


HI_COLOR, CYAN_COLOR = "#7c3aed", "#a5f3fc"      # 100% / 75% se upar / 60% se upar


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


@st.cache_data(ttl=5, show_spinner=False)
def fetch_buy_sell(keys):
    """Har option ki pending Buy / Sell quantity (Upstox full market quote). {instrument_key: (buy, sell)}"""
    try:
        r = HTTP.get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + enc(",".join(keys)),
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


@st.cache_resource
def shift_track_store():
    return {}


def shift_badges(pdf):
    """Strike -> badge HTML. Bayan = R (Call), dayan = S (Put)."""
    now = ist_now()
    live = not st.session_state.get("_is_past") and now.weekday() < 5 and "09:15" <= now.strftime("%H:%M") <= "15:30"
    cells = {}
    for side, col in (("supply", 0), ("demand", 1)):
        r = (pdf or {}).get(side)
        key = (inst_name, str(expiry_date), str(now.date()), side)
        s = shift_track_store().get(key, {})
        if live and r:
            s = shift_step(s, side, float(r["k"]), None if r["y"] is None else float(r["y"]), float(r["ypct"]), now)
            shift_track_store()[key] = s
        if not s and r and not st.session_state.get("_is_past"):     # bazaar band: sirf abhi ki sthiti (save nahi)
            s = shift_step({}, side, float(r["k"]), None if r["y"] is None else float(r["y"]), float(r["ypct"]), now)
            s["log"], s["closed"] = ["Bazaar band: sirf aakhri sthiti, samay ki ginti khule bazaar mein"], True
        if not s or st.session_state.get("_is_past"):
            continue
        k, y, p, frm = s["k"], s["y"], s["p"], s.get("from")
        d_ = s.get("dir", "")
        letter, color = ("R", "#b91c1c") if col == 0 else ("S", "#15803d")
        story = "&#10;".join(s.get("log", [])).replace('"', "'")
        def put(strike, text, bg, fg):
            cells.setdefault(strike, ["", ""])[col] = (
                f'<span data-story="{story}" style="background:{bg};color:{fg};border:1.5px solid {color if bg == "#fff" else bg};'
                f'border-radius:6px;padding:0 3px;white-space:nowrap;cursor:pointer">{letter} {text}</span>')
        if frm is not None:
            put(k, f"⚠ {s['t']:%H:%M}", "#facc15", "#111")
            put(frm, f"⚠ {p:.0f}%{d_}", "#facc15", "#111")
        elif y is not None:
            arrow = "⬆" if y > k else "⬇"
            put(k, f"{arrow}{p:.0f}%{d_}{'' if s.get('closed') else '<br>' + str(int((s['seen'] - s['t']).total_seconds() // 60)) + 'm (' + s['t'].strftime('%H:%M') + ')'}", color, "#fff")
            put(y, f"{arrow}{p:.0f}%{d_}", "#fff", color)
        note = s.get("note")
        if note and frm is None and (s["seen"] - note[2]).total_seconds() < 300:
            put(note[0], note[1], "#fff", color)
    return {k: ('<div style="display:flex;justify-content:space-between;gap:2px;font-size:10px;font-weight:800;margin-top:2px">'
                f'<span>{v[0]}</span><span>{v[1]}</span></div>') for k, v in cells.items()}


def build_table_body(df, spot, n, ana=None, show_summary=True, inst_label="SPOT", shift=None, marks=None, vm_txt=None, compact=False,
                     pdf=None, slim=False, erev=None):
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

    def _fix_col(col, ser):                            # dikhne wale strikes mein jo sabse bada ho wahi 100%; baaki uske hisaab se (100 se upar kabhi nahi)
        try:
            m = float(ser.max())
            if col and m > float(col["max"]) * 1.0000001:
                y = col["top"] if (col.get("top") is not None and float(col["max"]) / m > 0.75) else col.get("yellow")
                return {"top": float(view.loc[ser.idxmax(), "Strike"]), "max": m, "yellow": y}
        except Exception as _hx:
            _dbg("fix_col", _hx)
        return col
    for _side_d, _cc in ((pdf_c, ("Call OI", "Call Vol")), (pdf_p, ("Put OI", "Put Vol"))):
        if _side_d and _side_d.get("cols"):
            _cols = dict(_side_d["cols"])
            _cols["OI"] = _fix_col(_cols.get("OI"), view[_cc[0]])
            _cols["Vol"] = _fix_col(_cols.get("Vol"), view[_cc[1]])
            _side_d = dict(_side_d); _side_d["cols"] = _cols
            if _cc[0] == "Call OI":
                pdf_c = _side_d
            else:
                pdf_p = _side_d

    bsm = {} if (compact or slim) else buy_sell_map(view)
    extra = strike_extra_tags(view["Strike"], ana)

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
    ncols = 7 if compact else ((6 if show_summary else 5) if slim else (12 if show_summary else 11))
    rows, spot_done = [], False
    try:
        _shb = shift_badges(pdf)
    except Exception as e_:
        _dbg("shift_badges", e_)
        _shb = {}
    pcr_tags = []
    _wrm = wr_table_map(view)
    top_tags = []        # strike number ke JUST UPAR dikhne wali chiz (▼ ▲ box)
    _ps = build_table_body.__dict__.get("_prev_spot")            # pichhle refresh ke bhav se tulna: upar 🐂, neeche 🐻, barabar 😐
    _toon = "😐" if _ps is None or float(spot) == _ps else ("🐂" if float(spot) > _ps else "🐻")
    if _ps is None or float(spot) != _ps:
        build_table_body._prev_spot = float(spot)
    _toon = build_table_body.__dict__.setdefault("_toon", "😐") if _toon == "😐" and _ps is not None else _toon
    build_table_body._toon = _toon
    _bar_bg = {"🐂": "linear-gradient(90deg,#16a34a,#22c55e,#16a34a)",        # bhav upar: hara
               "🐻": "linear-gradient(90deg,#b91c1c,#ef4444,#b91c1c)"}.get(_toon, "linear-gradient(90deg,#2563eb,#3b82f6,#2563eb)")   # neeche: laal, barabar: neela
    spot_row = (                      # sirf market bhav + chhota cartoon
        f'<tr class="spotrow"><td colspan="{ncols}" style="background:{_bar_bg}">▶ '
        f'<span style="display:inline-block;border:2px solid #fff;border-radius:999px;padding:0 9px;background:rgba(0,0,0,.28);font-size:13px;line-height:1.35">{spot:,.2f}</span> '
        f'<span style="display:inline-block;width:22px;height:22px;line-height:22px;border:2px solid #fff;border-radius:50%;background:#fff;font-size:13px;text-align:center;vertical-align:middle">{_toon}</span> ◀</td></tr>'
    )
    try:
        _vmax = {"Call": float(view.loc[view["Call Vol"].astype(float).idxmax(), "Strike"]),
                 "Put": float(view.loc[view["Put Vol"].astype(float).idxmax(), "Strike"])}
    except Exception:
        _vmax = {"Call": None, "Put": None}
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
        _soft = {"#15803d": "#86efac", "#b91c1c": "#fca5a5"}     # Support / Resistance: halka rang, kaala text
        if mk and mk.get("bg") in _soft:
            mk = {**mk, "bg": _soft[mk["bg"]], "fg": "#111111", "numfg": "#111111"}
        strike_bg = mk["bg"] if (mk and mk.get("bg")) else "#c7d2fe"          # support/resistance strike ka rang, baaki ek hi color
        if mk and mk.get("dual"):
            bg_css = "background-image:linear-gradient(to bottom,#b91c1c 50%,#15803d 50%)"
        else:
            bg_css = f"background-color:{strike_bg}"

        rv_html = ""
        _dv_c = _dv_p = ""
        _dv_strike = ""
        if show_div_chain and slim and not compact:      # slim (mobile) view: LTP column nahi, isliye strike ke neeche
            try:
                _st_ = float(d["Strike"].diff().dropna().min() or 50.0)
                _rr = view.loc[view["Strike"] == s].iloc[0]
                _eosv = lambda m: float(s) - div_offset_by(view, s, "Put", _st_, m)
                _eorv = lambda m: float(s) + div_offset_by(view, s, "Call", _st_, m)
                _fm = DIV_MODE
                _ok_p, _ok_c = float(_rr.get("Put LTP", 0) or 0) > 0, float(_rr.get("Call LTP", 0) or 0) > 0
                _sty = "font-size:9px;font-weight:700;line-height:1.25;white-space:nowrap"
                if float(s) == _vmax["Put"] and _ok_p or float(s) == _vmax["Call"] and _ok_c:
                    # Ye box ab strike ke JUST UPAR dikhta hai (neeche nahi). Rang yahin se badlein: DV_BG (peeche ka), DV_DN (▼), DV_UP (▲)
                    _sd, _col, _sym, _fn = (("Put", DV_DN, "▼", _eosv) if float(s) == _vmax["Put"] else ("Call", DV_UP, "▲", _eorv))
                    _L = [f"{_sym}{lb} {_fn(md):,.0f}" for lb, md in (("Prem", "Premium"), ("Ratio", "LTP Ratio"), ("Delta", "Delta"), ("Comb", "Combined"))]
                    _oth = (f'<span style="color:{DV_UP}">▲{_eorv(_fm):,.0f}</span>' if _sd == "Put" else f'<span style="color:{DV_DN}">▼{_eosv(_fm):,.0f}</span>')
                    _dv_strike = (f'<div style="{_sty};color:{_col};background:{DV_BG};border:1px solid {_col};border-radius:6px;padding:1px 3px;margin-bottom:2px">'
                                  f'{_L[0]} · {_L[1]}<br>{_L[2]} · {_L[3]}<br><span style="color:{DV_MUTED}">max Vol</span> {_oth}</div>')
                elif _ok_p and _ok_c:
                    _dv_strike = (f'<div style="{_sty};background:{DV_BG};border:1px solid {DV_BORDER};border-radius:6px;padding:1px 4px;margin-bottom:2px;display:flex;justify-content:space-between;gap:6px">'
                                  f'<span style="color:{DV_DN}">▼{_eosv(_fm):,.0f}</span><span style="color:{DV_UP}">▲{_eorv(_fm):,.0f}</span></div>')
            except Exception as _e:
                _dbg("div_chain_slim", _e)
        if show_div_chain and not (compact or slim):
            try:
                _st_ = float(d["Strike"].diff().dropna().min() or 50.0)

                def _dv_html(side, sign, col, tag):
                    if float(view.loc[view["Strike"] == s].iloc[0].get(f"{side} LTP", 0) or 0) <= 0:
                        return ""
                    if float(s) == _vmax[side]:             # sabse zyada Volume wala strike: chaaron tareeke
                        _ls = []
                        for _lb, _md in (("Prem", "Premium"), ("Ratio", "LTP Ratio"), ("Delta", "Delta"), ("Comb", "Combined")):
                            _v = float(s) + sign * div_offset_by(view, s, side, _st_, _md)
                            _ls.append(f'<div style="font-size:9px;font-weight:{800 if _md == "Combined" else 600}">{_lb} {_v:,.1f}</div>')
                        return (f'<div style="font-size:9px;font-weight:800;color:{col};border-top:1px solid {col};margin-top:1px">{tag} (max Vol)</div>'
                                f'<div style="color:{col}">' + "".join(_ls) + '</div>')
                    _o = div_offset(view, s, side, _st_)       # baaki strike: chuna hua ek hi formula
                    return f'<div style="font-size:9px;font-weight:700;color:{col}">{tag} {float(s) + sign * _o:,.1f}</div>' if _o > 0 else ""
                _dv_c = _dv_html("Call", 1, "#15803d", "EOR▲")
                _dv_p = _dv_html("Put", -1, "#b91c1c", "EOS▼")
            except Exception as _e:
                _dbg("div_chain", _e)

        zone_td = ""
        if show_summary:
            sbg = "#faf5ff"
            zone_td = f'<td style="background-color:{sbg}">{"".join(tags.get(fs(s), [])) or "-"}</td>'

        _p = r["Put OI"] / r["Call OI"] if r["Call OI"] else 0
        # R% / S% wale shift badge hata diye (user ki maang); _dv_strike ab strike ke upar jata hai
        pcr_tags.append(f'<div class="sp">PCR {_p:.2f}</div>' + "".join(extra.get(float(s), [])) + ((erev or {}).get(float(s), "")) + "".join(_wrm.get(float(s), [])))
        top_tags.append(_dv_strike)
        rows.append(
            f'<tr class="{"atm" if is_atm else ""}">'
            # CALLS: IV | LTP | OI Chg | OI | Volume  (Volume strike ke paas)
            + ("" if (compact or slim) else plain_cell(_iv_txt(r["Call IV"]), cbg))
            + ("" if (compact or slim) else into_cell(ltp_cell(r["Call LTP"], cbg, True, s, spot, r.get("Call Delta", 0), r.get("Call Gamma", 0), _dv_c), bs_html(bsm.get((s, "Call")))))
            + ("" if slim else into_cell(chg_cell(r["Call OI Chg"], cbg), buildup_tag(r, "Call")))
            + (pdf_cell(f'{r["Call OI"] / 1e5:.1f}', r["Call OI"], s, pdf_c["cols"]["OI"], "Call OI", cbg, True) if pdf_c else
               bar_cell(f'{r["Call OI"] / 1e5:.1f}', r["Call OI"] / mx["Call OI"] * 100, cbg, "rgba(248,113,113,.55)", "to left", "red"))
            + (pdf_cell(fmt_vol(r["Call Vol"]), r["Call Vol"], s, pdf_c["cols"]["Vol"], "Vol", cbg, True) if pdf_c else
               bar_cell(fmt_vol(r["Call Vol"]), r["Call Vol"] / mx["Call Vol"] * 100, cbg, "rgba(251,146,60,.35)", "to left", "red"))
            + into_cell((f'<td style="background:linear-gradient(to bottom,#b91c1c 0 48%,#15803d 52% 100%);font-weight:800;font-size:20px;color:#ffffff">'
               f'<div style="font-size:11px;font-weight:700;color:#fecaca">{mk["top"]}</div>{fs(s)}'
               f'<div style="font-size:11px;font-weight:700;color:#bbf7d0">{mk["bot"]}</div></td>' if (mk and mk.get("both")) else
               (f'<td style="{bg_css};font-weight:800;font-size:20px;color:#ffffff">' + f'<div style="font-size:11px;font-weight:700;color:#ffffff">{mk["dual"][0][0]}</div>{fs(s)}<div style="font-size:11px;font-weight:700;color:#ffffff">{mk["dual"][1][0]}</div></td>' if (mk and mk.get("dual")) else f'<td style="{bg_css};font-weight:800;font-size:14px{(";color:" + mk["numfg"]) if mk else ""}">{fs(s)}' + (f'<div style="font-size:9px;font-weight:700;color:{mk["fg"]}">{mk["txt"]}</div>' if mk else '') + '</td>')), rv_html)
            + "<!--/strike-->"
            # PUTS: Volume | OI | OI Chg | LTP | IV | Zone  (PCR column hata diya)
            + (pdf_cell(fmt_vol(r["Put Vol"]), r["Put Vol"], s, pdf_p["cols"]["Vol"], "Vol", pbg, False) if pdf_p else
               bar_cell(fmt_vol(r["Put Vol"]), r["Put Vol"] / mx["Put Vol"] * 100, pbg, "rgba(96,165,250,.35)", "to right", "green"))
            + (pdf_cell(f'{r["Put OI"] / 1e5:.1f}', r["Put OI"], s, pdf_p["cols"]["OI"], "Put OI", pbg, False) if pdf_p else
               bar_cell(f'{r["Put OI"] / 1e5:.1f}', r["Put OI"] / mx["Put OI"] * 100, pbg, "rgba(74,222,128,.6)", "to right", "green"))
            + ("" if slim else into_cell(chg_cell(r["Put OI Chg"], pbg), buildup_tag(r, "Put")))
            + ("" if (compact or slim) else into_cell(ltp_cell(r["Put LTP"], pbg, False, s, spot, r.get("Put Delta", 0), r.get("Put Gamma", 0), _dv_p), bs_html(bsm.get((s, "Put")))))
            + ("" if (compact or slim) else plain_cell(_iv_txt(r["Put IV"]), pbg))
            + zone_td
            + "</tr>"
        )
    if not spot_done:
        rows.append(spot_row)

    for i, h in enumerate(rows):
        if "<!--/strike-->" in h:
            head_, tail_ = h.split("<!--/strike-->")
            k_ = head_.rfind("</td>")
            _o_ = head_.rfind("<td", 0, k_)                 # strike wale cell ka shuru
            _g_ = head_.find(">", _o_) + 1 if _o_ >= 0 else -1
            _top = top_tags.pop(0)
            if _g_ > 0 and _g_ <= k_:
                rows[i] = head_[:_g_] + _top + head_[_g_:k_] + pcr_tags.pop(0) + head_[k_:] + tail_
            else:
                rows[i] = head_[:k_] + pcr_tags.pop(0) + head_[k_:] + tail_

    put_cols = (3 if show_summary else 2) if slim else (6 if show_summary else 5)
    call_cols = 2 if slim else (3 if compact else 5)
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
    if slim:
        head2 = "<tr><th>OI (L)</th><th>Volume</th><th>Strike</th><th>Volume</th><th>OI (L)</th>" + ("<th>Zone</th>" if show_summary else "") + "</tr>"
        minw = 440 if show_summary else 380
    elif compact:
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


def table_shell_html():
    """Ye hissa kabhi badalta nahi, isliye refresh par iframe reload nahi hota (Full Screen bana rehta hai)."""
    return (
        DARK_CSS + TABLE_CSS + (TABLE_3D_CSS if chain_3d_on else "") + CTL_CSS
        + '<div id="oc" class="' + _wc() + '"><div class="bar"><div id="wallbar"></div><div id="tools">'
        + '<input type="time" id="shtime" value="09:16" step="60"><button class="zb sb" id="shgo" title="Shifting">🔀 Shift</button><button class="zb sx" id="shclr" title="Shifting hatao">✖</button>'
        + '<button class="zb" id="tzo">－</button><button class="zb" id="tzi">＋</button><button class="zb" id="tfit">⤢ Fit</button><button class="zb" id="wrbtn" title="Weekly Range level strike ke paas dikhao">📏 WR</button>'
        + DIV_MENU_HTML + '<button id="fsbtn" onclick="toggleFS()" title="Full Screen">⛶ Full Screen</button></div></div>'
        + '<div class="wrap" id="wrap"><div style="padding:14px;color:#6b7280;font-size:13px;font-family:Arial">Option chain load ho raha hai…</div></div></div>'
        + FS_JS + SCROLL_JS + TABLE_UPDATE_JS + SHIFT_BRIDGE_JS + DIV_MENU_JS + WR_TBL_JS + BLEED_JS
    )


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
        _sw = ana.get("sandwich")
        if sandwich_on and _sw:                # Put-Call OI ka kendra (bichla bhav)
            out.append((f"OI MID {_sw['mid']:,.0f}", float(_sw["mid"]), "#0ea5e9"))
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
        + ('<button id="zwr" class="g" title="Weekly Range L1/L2/L3 (Close ± n×(Call+Put 1st OTM LTP))">📏 WR</button>' if kind == "price" else "")
        + '<button id="zm" class="g">✋ Zoom</button>' + ('<button id="t1" class="g" title="1 minute">1m</button><button id="t5" class="g" title="5 minute">5m</button><button id="t15" class="g" title="15 minute">15m</button><button id="cdH" class="g" title="Hari candle khali, laal bhari">Hollow Candle</button>' if kind == "price" else "") + ('<button id="zlc" class="g" title="LTP Calculator ke niyam: Support / Resistance (Vol / OI), peela box aur status (Strong / WTT / WTB)">🧮 LTP</button><button id="zsw" class="g" title="Sandwich: spot ke neeche/upar ka PCR, OI kendra, Call/Put deewar aur sambhavit range">🥪 Sandwich</button><button id="mP" class="g" title="Price + Zones">📈 Price</button>' if kind == "price" else "") + (DIV_MENU_HTML if kind == "price" else "") + '<button id="fsbtn" onclick="toggleFS()">⛶ Full Screen</button></div></div>'
        f'<div id="zal"></div><div id="info">{hint}</div><div id="wait">Chart load ho raha hai…</div>'
        '<div class="sc"><div class="inner" style="min-width:360px;max-width:none;margin:0"><div id="stage">'
        f'<svg id="svg" viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="background:{svgbg};display:block"></svg>'
        f'<div id="zp" class="ov" style="left:{pc(L, W)};top:{pc(T, H)};width:{pc(pw, W)};height:{pc(ph, H)}"></div>'
        f'<div id="za" class="ov" style="left:{pc(ax0, W)};top:{pc(T, H)};width:{pc(ax1 - ax0, W)};height:{pc(ph, H)}"></div>'
        f'<div id="zt" class="ov" style="left:{pc(L, W)};top:{pc(T + ph, H)};width:{pc(pw, W)};height:{pc(H - T - ph, H)}"></div>'
        + '</div></div></div></div>'
    )
    return DARK_CSS + html + ZOOM_JS.replace("__CFG__", json.dumps(cfg)) + FS_JS + SCROLL_JS + DIV_MENU_JS + BLEED_JS


def price_chart_data(c, spot, ana, xfmt="%H:%M", sig="", fit_all=False, show_vol=True, show_oi=True, breached=None, legacy=False, extra=None):
    items, lines = apply_zone_offset(zone_items(ana, show_vol, show_oi, breached, legacy)), level_lines(ana, spot)
    if sandwich_on and legacy:                             # Sandwich deewarein: sirf main price chart par
        items = items + sandwich_zone_items(ana, items)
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


# ---------------- Shifting: option ki intraday history (button dabane par) ----------------


# ---------------- Pressure matrix (9:17 se 3 ghante, support/resistance ke tees) ----------------


# Notes ke hisaab se: Resistance aur Support ka trend (volume %, pichle 30 min se) -> 9 column


# ---------------- Price backtest: zone par price kitni baar ruka (sirf candles, koi alert nahi) ----------------


# ---------------- Volume matrix (Volume + Zone wale notes ke hisaab se, sirf Volume, koi OI nahi) ----------------
WTT, WTB = "Weak towards top (WTT)", "Weak towards bottom (WTB)"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_candles_for_day(inst_key, day):
    """Ek trading din ke 1-minute candles (Upstox historical-candle)."""
    key = enc(inst_key)
    d = day.strftime("%Y-%m-%d")
    try:
        r = HTTP.get(f"https://api.upstox.com/v2/historical-candle/{key}/1minute/{d}/{d}", headers=HEADERS, timeout=20).json()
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
        r = HTTP.get(f"https://api.upstox.com/v2/historical-candle/intraday/{key}/1minute", headers=HEADERS, timeout=20).json()
        c = parse(r)
        if not c.empty:
            return c, "intraday", ""
        err = "Intraday: " + why(r)
        to, frm = today_ist(), today_ist() - timedelta(days=7)
        r = HTTP.get(f"https://api.upstox.com/v2/historical-candle/{key}/30minute/{to}/{frm}", headers=HEADERS, timeout=20).json()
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


# (support state, resistance state): S = Strong, T = WTT (upar ki taraf), B = WTB (neeche ki taraf)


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

    dp = lambda k: float(k) - div_offset(d, k, "Put", step)
    dc = lambda k: float(k) + div_offset(d, k, "Call", step)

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

    dp = lambda k: float(k) - div_offset(d, k, "Put", step)      # bottom (support) ka level
    dc = lambda k: float(k) + div_offset(d, k, "Call", step)     # top (resistance) ka level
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


# ---------------- SOC (Shift Of Chart): 1 / 2 / 3 ghanta (LTP Calculator Bullish / Bearish SOC study notes) ----------------
@st.cache_resource(show_spinner=False)
def soc_store():
    """Din mein pehli baar dekhe gaye Support / Resistance (server ki memory; app restart par saaf)."""
    return {}


def soc_html(sup, res, ss, rs, sk, rk, sup_full, res_full):
    now = ist_now()
    past = bool(st.session_state.get("_is_past"))
    live = not past and now.weekday() < 5 and "09:15" <= now.strftime("%H:%M") <= "15:30"
    key = (inst_name, str(expiry_date), str(now.date()))
    rec = None if past else soc_store().get(key)
    if rec is None:
        rec = {"sup": float(sup), "res": float(res), "at": now.strftime("%H:%M")}
        if live:
            soc_store()[key] = rec
        else:
            rec["at"] = None
    d, hrs = soc_classify(float(sup), float(res), rec["sup"], rec["res"], ss, rs, sup_full, res_full)
    if d:
        head = f"SOC: {hrs} घंटा {'Bullish ⬆' if d > 0 else 'Bearish ⬇'}"
        head_html = (f"<span style='color:#fef3c7'>SOC:</span> <span style='color:#cffafe'>{hrs} घंटा</span> "
                     f"<span style='color:{'#ecfccb' if d > 0 else '#fee2e2'}'>{'Bullish ⬆' if d > 0 else 'Bearish ⬇'}</span>")
        col = "#15803d" if d > 0 else "#b91c1c"
    else:
        head = "SOC: साफ़ नहीं (उलटे संकेत)" if hrs is None else "SOC: नहीं (दोनों स्तर स्थिर)"
        head_html = f"<span style='color:#fef3c7'>{head}</span>"
        col = "#475569"

    def side(name, base, cur, state, other):
        t = f"{name} " + (f"{fs(base)}→{fs(cur)}" if base != cur else f"{fs(cur)}")
        return t + ("" if state == "S" or other is None else f" {'WTT' if state == 'T' else 'WTB'} {fs(other)}")

    note = f"{rec['at']} से तुलना" if rec["at"] else "पिछला शिफ्ट रिकॉर्ड नहीं: सिर्फ़ अभी का WTT / WTB"
    return ("<div><details class='soc'>"
            f"<summary style='background:{col};color:#fff;border-radius:8px;padding:4px 10px;font-weight:800;font-size:13px;cursor:pointer'>{head_html} <span style='color:#fef3c7'>▾</span></summary>"
            "<div style='max-height:220px;overflow:auto;padding:5px 8px;font-size:11px;line-height:1.5'>" + SOC_GUIDE + f"<br>{note}</div></details></div>")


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
        return float(k) + div_offset(d, k, "Call", step)

    def div_p(k):
        return float(k) - div_offset(d, k, "Put", step)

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
    h.append(f"<div style='font-size:11px;color:{sub}'>Diversion formula: <b>{DIV_MODE}</b></div>")
    # badge mein teer: WTT = ⬆, WTB = ⬇, Strong = "Strong"
    _ar = {"S": "Strong", "T": "<b style='color:#fef3c7;font-size:18px'>⬆</b>", "B": "<b style='color:#fef3c7;font-size:18px'>⬇</b>"}
    _nm1, _sep, _nm2 = nm.partition(" (")
    _cn = (f"<span style='color:#fef3c7'>COA {PDF_NO[n]}:</span> <span style='color:#ffffff'>{_nm1}</span>"
           + (f" <span style='color:#cffafe'>({_nm2}</span>" if _sep else ""))
    _cs = "<span style='color:#dcfce7'>S</span>"
    _cr = "<span style='color:#fed7aa'>R</span>"
    st.session_state["coa_badge"] = (f"<span style='background:{ncol};color:#fff;border-radius:8px;padding:4px 10px;"
                                     f"font-weight:800;font-size:13px;white-space:nowrap;display:inline-block'>{_cn}"
                                     f" &nbsp;|&nbsp; {_cs} {_ar[ss]} &nbsp;{_cr} {_ar[rs]}</span>")
    try:                                   # SOC box: COA badge ke theek neeche (Full Screen mein bhi)
        st.session_state["coa_badge"] += soc_html(sup, res, ss, rs, sk, rk,
                                                  min(pct(sup, "Put")) >= 75, min(pct(res, "Call")) >= 75)
    except Exception as _sx:
        _dbg("soc", _sx)
    h.append(f"<div style='margin:6px 0'><span style='background:{ncol};color:#fff;border-radius:8px;padding:4px 10px;font-weight:800;font-size:16px'>COA {PDF_NO[n]}: {nm}</span></div>")
    h.append(f"<div style='font-size:13px;margin-bottom:4px'>Support: <b>{fs(sup)}</b> ({sn[ss]}{'' if sk is None else f' → {fs(sk)} {sp:.0f}%'}) · Resistance: <b>{fs(res)}</b> ({sn[rs]}{'' if rk is None else f' → {fs(rk)} {rp:.0f}%'})</div>")
    h.append(f"<div style='font-size:14px;font-weight:700;margin:6px 0'>🎯 {COA_PLAN[n]}</div>")
    h.append(f"<table style='width:100%;border-collapse:collapse;font-size:13px;margin:6px 0;table-layout:fixed;font-variant-numeric:tabular-nums'>"
             f"<colgroup><col style='width:18%'><col style='width:15%'><col style='width:13%'><col style='width:54%'></colgroup><tr style='color:{sub}'><th align=left>Magical Line</th><th align=right>Level</th><th align=right>Spot se</th><th align=left style='padding-left:10px'>Kaam</th></tr>")
    for nm_, v_, why in lines:
        h.append(f"<tr style='border-top:1px solid {bd}'><td><b>{nm_}</b></td><td align=right><b>{fs(v_)}</b></td><td align=right>{v_ - spot:+,.0f}</td><td style='padding-left:10px;color:{sub}'>{why}</td></tr>")
    h.append("</table>")
    try:                                              # 4 tareeke ek saath: EOS / EOR + min-max band
        _cmp = []
        for _nm, _md in (("Premium", "Premium"), ("LTP Ratio", "LTP Ratio"), ("Delta", "Delta"), ("Combined", "Combined")):
            _cmp.append((_nm, float(sup) - div_offset_by(d, sup, "Put", step, _md), float(res) + div_offset_by(d, res, "Call", step, _md)))
        _eos_v = [c_[1] for c_ in _cmp[:3]]; _eor_v = [c_[2] for c_ in _cmp[:3]]
        h.append(f"<div style='font-weight:800;margin-top:6px'>🔀 Formula compare (EOS / EOR)</div>")
        h.append(f"<table style='width:100%;border-collapse:collapse;font-size:13px;margin:4px 0;font-variant-numeric:tabular-nums'>"
                 f"<tr style='color:{sub}'><th align=left>Tareeka</th><th align=right>EOS</th><th align=right>EOR</th></tr>")
        for _nm, _a, _b in _cmp:
            _w = "font-weight:800;" if _nm == "Combined" else ""
            h.append(f"<tr style='border-top:1px solid {bd};{_w}'><td>{_nm}</td><td align=right>{_a:,.2f}</td><td align=right>{_b:,.2f}</td></tr>")
        h.append("</table>")
        h.append(f"<div style='font-size:12px;color:{sub}'>Band (teeno ka min–max): EOS <b>{min(_eos_v):,.0f} – {max(_eos_v):,.0f}</b> · EOR <b>{min(_eor_v):,.0f} – {max(_eor_v):,.0f}</b>. "
                 f"Teeno paas hon to level pakka, door hon to Premium alag bata raha hai.</div>")
    except Exception as _e:
        _dbg("div_compare", _e)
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


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_option_day(key, day_str):
    """Ek option ke ek trading din ke 1-minute candles (time, open, high, low, close, volume, oi)."""
    try:
        r = HTTP.get(f"https://api.upstox.com/v2/historical-candle/{enc(key)}/1minute/{day_str}/{day_str}", headers=HEADERS, timeout=20).json()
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


@st.cache_data(ttl=5, show_spinner=False)
def fetch_india_vix():
    """India VIX ka abhi ka bhav (Upstox quote). Na mile to None."""
    try:
        r = HTTP.get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + enc("NSE_INDEX|India VIX"),
                         headers=HEADERS, timeout=10).json()
        v = float(next(iter((r.get("data") or {}).values()))["last_price"])
        return v if v > 0 else None
    except Exception:
        return None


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


def erev_map(df, spot, bias=0, minutes=5):
    """{strike: html} -- har strike ke neeche E-Rev: Put side = K - x (support tuta to), Call side = K + x (resistance paar hua to).
    x us strike ki taakat se badalta hai: s = Gamma x OI 40% + OI 30% + Volume 30% (0..1). x = sigma x (0.6 - 0.35 s):
    taakatwar strike par x chhota (bhav wahin chipakta hai), kamzor par bada."""
    out = {}
    try:
        d = df.reindex(columns=["Strike", "Call LTP", "Put LTP", "Call Gamma", "Put Gamma", "Call IV", "Put IV",
                                "Call OI", "Put OI", "Call Vol", "Put Vol"]
                       ).apply(pd.to_numeric, errors="coerce").dropna(subset=["Strike"]).fillna(0.0)
        d = d.sort_values("Strike").drop_duplicates("Strike").reset_index(drop=True)
        ivs = [iv_pct(v_) for v_ in pd.concat([d["Call IV"], d["Put IV"]])]
        a_iv = float(np.median([v_ for v_ in ivs if v_ > 0] or [12.0]))
        ok = np.abs(d["Strike"] - spot) <= 0.06 * spot
        def nz(z):                                   # percentile (rank) -- ek bada wall baaki sab ko 0 na kar de
            r_ = z.where(ok & (z > 0)).rank(pct=True)
            return r_.fillna(0.0)
        st_ = {}
        for sd in ("Put", "Call"):
            live = d[f"{sd} LTP"] > 0
            g = (d[f"{sd} Gamma"].abs() * d[f"{sd} OI"]).where(live, 0.0)
            st_[sd] = (0.4 * nz(g) + 0.3 * nz(d[f"{sd} OI"].where(live, 0.0)) + 0.3 * nz(d[f"{sd} Vol"].where(live, 0.0))).clip(0, 1)
        for i in range(len(d)):
            k = float(d.at[i, "Strike"])
            parts = []
            for sd, up in (("Put", False), ("Call", True)):
                if d.at[i, f"{sd} LTP"] <= 0:
                    continue
                v = iv_pct(d.at[i, f"{sd} IV"]) or a_iv
                sig = float(spot) * v / 100.0 * math.sqrt(minutes / 93750.0)
                x = round(sig * (0.6 - 0.35 * float(st_[sd].iloc[i])), 1)
                parts.append((f'<span style="color:#15803d">C↑{_pfmt(k + x)}</span>' if up else f'<span style="color:#b91c1c">P↓{_pfmt(k - x)}</span>')
                             + f'<span style="opacity:.6;font-weight:600"> ({x:g})</span>')
    except Exception as e_:
        _dbg("erev_map", e_)
    return out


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
    # Din / Hafta / Mahina range box hata diya (user ki maang)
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
    try:
        _mn = 5                                  # E-Reversal x (minute): sidebar se hata diya, pehle jaisa 5
        _erv_ = erev_map(df, spot, ana.get("bias"), _mn)
    except Exception as _e:
        _dbg("erev_table", _e)
        _erv_ = None
    _tbl = build_table_body(df, spot, n, ana, show_summary, label, current_shift(), _marks, vm_txt,
                            pdf=st.session_state.get("pdf_sr") if pdf_sr_on else None, slim=True, erev=_erv_)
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
                                        "wall": st.session_state.get("coa_badge", ""), "div": DIV_MODES.index(DIV_MODE)}), height=0)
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


def sandwich_chart_zones(sv, spot, ana, df, expiry):
    """🥪 Sandwich chart view: sabse paas ki Call / Put deewar, agli aur sabse badi deewar, patle raste, OI kendra, Max Pain
    aur in sab se bani sambhavit range (kitne se kitna). Range deewaron se bana anumaan hai, guarantee nahi."""
    DET = bool(globals().get("sw_detail", False))        # sidebar: zyada likha hua
    spot = float(spot)
    step = float(ana.get("step") or 50.0)
    pad = step * 0.12
    iv = atm_iv(df, spot)
    td = trading_days_to(expiry)
    L = lambda x: f"{x / 1e5:,.1f}L"
    f0 = lambda v: f"{v:,.0f}"

    def tp(k):
        p = touch_prob(spot, k, iv, td)
        return f" · छूना {p:.0f}%" if p is not None else ""

    def vol(k, sup):
        """Us strike ka option Volume (resistance = Call Vol, support = Put Vol), lakh mein."""
        try:
            col_ = "Call Vol" if sup else "Put Vol"
            v = float(df.loc[df["Strike"].astype(float).sub(float(k)).abs().idxmin(), col_] or 0)
            return f" · Vol {v / 1e5:,.1f}L" if v > 0 else ""
        except Exception:
            return ""

    # Option chain jaisa: har taraf (upar Call / neeche Put) OI aur Volume ke sabse zyada (#1) aur doosre (#2) strike
    _kk = df["Strike"].astype(float)
    top = {}                                                   # (sup, "OI"/"Vol") -> [(strike, value)] top 2
    for sup_, mask_, c_oi, c_vol in ((True, _kk > spot, "Call OI", "Call Vol"), (False, _kk <= spot, "Put OI", "Put Vol")):
        for tag_, col_ in (("OI", c_oi), ("Vol", c_vol)):
            try:
                sub = df[mask_]
                sub = sub[sub[col_].astype(float) > 0].nlargest(2, col_)
                top[(sup_, tag_)] = [(float(r["Strike"]), float(r[col_])) for _, r in sub.iterrows()]
            except Exception:
                top[(sup_, tag_)] = []

    def rank(k, sup):
        t = []
        for tag_ in ("OI", "Vol"):
            for n_, (kk_, _v) in enumerate(top.get((sup, tag_), []), 1):
                if abs(kk_ - float(k)) < 1e-6:
                    t.append(f"{tag_} #{n_}")
        return (" · 🏅" + " ".join(t)) if t else ""

    # LTP Calculator tareeka (pdf_sr_side): Vol-max / OI-max (pehla) aur peela box (doosra, 75%+)
    ltpc = {}
    try:
        _tv = table_view(df, spot)
        _atm = float(df.iloc[(df["Strike"].astype(float) - spot).abs().argmin()]["Strike"])
        for sup_, sd_ in ((True, "supply"), (False, "demand")):
            r_ = pdf_sr_side(_tv, spot, _atm, float("inf"), sd_)
            if r_:
                ltpc[sup_] = r_
    except Exception as _lx:
        _dbg("sandwich_ltpcalc", _lx)

    def ltp_tag(k, sup):
        r_ = ltpc.get(sup)
        if not r_:
            return ""
        t = []
        if abs(r_["k"] - float(k)) < 1e-6:
            t.append(f"LTP-Calc #1 ({r_['basis']})")
        if r_.get("y") is not None and abs(r_["y"] - float(k)) < 1e-6:
            t.append(f"LTP-Calc #2 पीला {r_['ypct']:.0f}%")
        return (" · 🧮" + " ".join(t)) if t else ""

    zs = []
    shown = set()
    for ld, sup, col, nm in ((sv.get("res"), True, "#dc2626", "रेजिस्टेंस"), (sv.get("sup"), False, "#16a34a", "सपोर्ट")):
        if not ld:
            continue
        k0, o0 = ld["near"]
        shown.add((sup, k0))
        shown.add((sup, ld["nxt"][0])) if ld["nxt"] else None
        shown.add((sup, ld["big"][0]))
        x = ld.get("chg")
        tag = "" if not x else (" ▲ मज़बूत" if x > 0 else " ▼ कमज़ोर")
        zs.append({"name": "SW " + nm, "sup": sup, "full": (k0 - pad, k0 + pad), "color": col, "alpha": 0.30,
                   "lab": (f"🥪 {nm} {f0(k0)} · {L(o0)}{vol(k0, sup)}{rank(k0, sup)}{ltp_tag(k0, sup)}{tag}{tp(k0)}" if DET else f"{f0(k0)}{tp(k0)}")})
        if ld["nxt"]:
            kn, on = ld["nxt"]
            zs.append({"name": "SW अगली", "sup": sup, "full": (kn - pad, kn + pad), "color": col, "alpha": 0.16,
                       "lab": (f"🥪 अगली {f0(kn)} · {L(on)}{vol(kn, sup)}{rank(kn, sup)}{ltp_tag(kn, sup)}{tp(kn)}" if DET else f"{f0(kn)}{tp(kn)}")})
        kb, ob = ld["big"]
        if kb != k0 and not (ld["nxt"] and kb == ld["nxt"][0]):
            zs.append({"name": "SW बड़ी", "sup": sup, "full": (kb - pad, kb + pad), "color": col, "alpha": 0.12,
                       "lab": (f"🥪 सबसे बड़ी {f0(kb)} · {L(ob)}{vol(kb, sup)}{rank(kb, sup)}{ltp_tag(kb, sup)}{tp(kb)}" if DET else f"{f0(kb)}{tp(kb)}")})
        for t in ld["thin"][:3]:
            try:
                tk = float(t)
            except Exception:
                continue
            zs.append({"name": "SW पतला", "sup": sup, "full": (tk - pad * 0.6, tk + pad * 0.6), "color": "#6b7280", "alpha": 0.10,
                       "lab": (f"🥪 पतला रास्ता {f0(tk)}" if DET else f"{f0(tk)}{tp(tk)}")})
    # LTP Calculator ke #1 aur #2 (peela) strike jo abhi tak nahi dikhe
    for sup, r_ in ltpc.items():
        for kv, nm in ((r_["k"], "#1"), (r_.get("y"), "#2 पीला")):
            if kv is None or (sup, float(kv)) in shown:
                continue
            kv = float(kv)
            shown.add((sup, kv))
            col = "#dc2626" if sup else "#16a34a"
            side_nm = "Resistance" if sup else "Support"
            extra = f" · {r_['ypct']:.0f}%" if nm != "#1" else f" · {r_['basis']}"
            zs.append({"name": "SW LTP", "sup": sup, "full": (kv - pad * 0.8, kv + pad * 0.8), "color": col, "alpha": 0.12,
                       "lab": (f"🥪 🧮 LTP-Calc {side_nm} {nm} {f0(kv)}{extra}{tp(kv)}" if DET else f"{f0(kv)}{tp(kv)}")})
    # OI / Volume ke #1, #2 strike jo upar ki deewaron mein nahi aaye
    for (sup, tag_), lst in top.items():
        for n_, (kv, val) in enumerate(lst, 1):
            if (sup, kv) in shown:
                continue
            shown.add((sup, kv))
            col = "#dc2626" if sup else "#16a34a"
            nm = ("Call" if sup else "Put") + (" OI" if tag_ == "OI" else " Volume")
            zs.append({"name": "SW Top", "sup": sup, "full": (kv - pad * 0.8, kv + pad * 0.8), "color": col, "alpha": 0.10,
                       "lab": (f"🥪 {nm} #{n_} {f0(kv)} · {val / 1e5:,.1f}L{tp(kv)}" if DET else f"{f0(kv)}{tp(kv)}")})
    # sambhavit range
    lo = hi = None
    title = "🥪 SANDWICH"
    if sv.get("res") and sv.get("sup") and sv["res"]["near"][0] > sv["sup"]["near"][0]:
        lo, hi = sv["sup"]["near"][0], sv["res"]["near"][0]
        pos = f" · spot रेंज में {sv['pos']:.0f}% पर" if sv.get("pos") is not None else ""
        zs.append({"name": "SW रेंज", "sup": False, "full": (lo, hi), "color": "#2563eb", "alpha": 0.08,
                   "lab": (f"🥪 संभावित रेंज {f0(lo)} – {f0(hi)} ({f0(hi - lo)} अंक){pos}" if DET else f"रेंज {f0(lo)} – {f0(hi)}")})
        blo, bhi = sv["sup"]["big"][0], sv["res"]["big"][0]
        if (blo < lo or bhi > hi) and bhi > blo:
            zs.append({"name": "SW बड़ी रेंज", "sup": False, "full": (blo, bhi), "color": "#7c3aed", "alpha": 0.04,
                       "lab": (f"🥪 बड़ी रेंज (सबसे बड़ी दीवारें) {f0(blo)} – {f0(bhi)}" if DET else f"बड़ी रेंज {f0(blo)} – {f0(bhi)}")})
        title = f"🥪 SANDWICH · रेंज {f0(lo)}–{f0(hi)} ({f0(hi - lo)} अंक)"
    zs.append({"name": "SW OI केंद्र", "sup": sv["mid"] > spot, "full": (sv["mid"] - pad * 0.5, sv["mid"] + pad * 0.5), "color": "#0ea5e9",
               "alpha": 0.25, "lab": (f"🥪 OI केंद्र {f0(sv['mid'])} (Put {f0(sv['wp'])} · Call {f0(sv['wc'])})" if DET else f"OI केंद्र {f0(sv['mid'])}")})
    try:
        mp = float(str(ana.get("max_pain")).replace(",", ""))
        zs.append({"name": "SW Max Pain", "sup": mp > spot, "full": (mp - pad * 0.5, mp + pad * 0.5), "color": "#8b5cf6", "alpha": 0.25,
                   "lab": (f"🥪 Max Pain {f0(mp)} · spot से {spot - mp:+,.0f}" if DET else f"Max Pain {f0(mp)}")})
    except Exception as _hx:
        _dbg("sandwich_chart_zones", _hx)
    title += f" · PCR {sv['pcr_below']:.2f}/{sv['pcr_above']:.2f}"
    return zs, title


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
                out[key]["Premium (EOS/EOR)"] = float(r["Strike"]) + sign * (div_offset(x, float(r["Strike"]), side, float(step)) or float(r[f"{side} LTP"]))
        if f"{side} Gamma" in x.columns:
            gex = x[f"{side} Gamma"].astype(float).abs() * oi
            if gex.max() > 0:
                out[key]["Gamma (GEX)"] = float(x.loc[gex.idxmax(), "Strike"])
        if key in swings:
            out[key]["Price action"] = swings[key]
    return out


def adv_chart_zones(df, spot, step, hist30):
    """🧩 VEER ZONE: saare tarikon ko milakar chart ke liye zyada se zyada 2 Supply aur 2 Demand zone.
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


WR_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_range_saved.json")


def wr_load_all():
    try:
        with open(WR_FILE, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def wr_get(inst):
    """Save kiya hua Weekly Range (close, call, put) is index ke liye. Nahi ho to None."""
    mem = st.session_state.get("wr_saved")
    if mem is None:
        mem = wr_load_all()
        st.session_state["wr_saved"] = mem
    v = mem.get(str(inst))
    try:
        if isinstance(v, dict) and float(v.get("close") or 0) > 0 and float(v.get("call") or 0) + float(v.get("put") or 0) > 0:
            return v
    except Exception:
        pass
    return None


def wr_put(inst, data):
    """data=None to hata do. Session mein bhi, file mein bhi (file Streamlit Cloud par restart ke baad ud sakti hai)."""
    mem = dict(st.session_state.get("wr_saved") or wr_load_all())
    if data is None:
        mem.pop(str(inst), None)
    else:
        mem[str(inst)] = data
    st.session_state["wr_saved"] = mem
    try:
        tmp = WR_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(mem, f, ensure_ascii=False, indent=1)
        os.replace(tmp, WR_FILE)
        return True
    except Exception as e_:
        _dbg("wr_put", e_)
        return False


def wr_lines():
    """Chart ki lines (label 'WR ...' se shuru; chart ke 📏 WR button se dikhti / chhupti hain)."""
    try:
        d = wr_get(inst_name)
        if not d:
            return []
        out = []
        for nm, v, n in wr_levels(d):
            col = (("#dc2626", "#b91c1c", "#7f1d1d") if nm[0] == "R" else ("#22c55e", "#15803d", "#14532d"))[n - 1]
            out.append({"lab": f"WR {nm} {v:,.0f} · {WR_ACC[n]}", "val": v, "color": col, "dash": ("10 4", "6 4", "3 3")[n - 1]})
        return out
    except Exception as _e:
        _dbg("wr_lines", _e)
        return []


def wr_table_map(view):
    """Option chain: har level ke sabse paas wale strike par tag (sirf jo level table ki range mein aaye)."""
    out = {}
    try:
        d = wr_get(inst_name)
        if not d:
            return out
        ks = sorted(float(x) for x in view["Strike"])
        if len(ks) < 2:
            return out
        stp = min(b - a for a, b in zip(ks, ks[1:]))
        for nm, v, n in wr_levels(d):
            k = min(ks, key=lambda x: abs(x - v))
            if abs(k - v) <= stp:
                col = "#b91c1c" if nm[0] == "R" else "#15803d"
                out.setdefault(k, []).append(f'<div class="wrtag" style="color:{col}">📏 {nm} {v:,.0f}</div>')
    except Exception as _e:
        _dbg("wr_table_map", _e)
    return out


def wr_auto_save():
    """Expiry ke din market band (3:45 ke baad: agli expiry ke contract 3:45 tak chalte hain, closing bhi tab tak banti hai) agli expiry ki chain se Weekly Range EK HI BAAR nikal kar save. Pura hafta wahi lines."""
    try:
        now = _ist_now()
        exps = sorted(str(e) for e in expiry_options)
        if now.time() < dt_time(15, 45) or len(exps) < 2 or exps[0] != now.date().isoformat():
            return
        nxt = exps[1]
        cur = wr_get(inst_name)
        if cur and str(cur.get("exp")) == nxt:                       # is hafte ka ban chuka: dobara nahi
            return
        tkey = f"wr_try_{inst_name}"
        if time.time() - float(st.session_state.get(tkey, 0)) < 60:  # fail ho to minute mein ek baar hi koshish
            return
        st.session_state[tkey] = time.time()
        d2, sp2 = fetch_option_chain(inst_key, nxt)
        if d2 is None or d2.empty or not sp2:
            return
        d2 = d2.sort_values("Strike").reset_index(drop=True)
        up = d2[d2["Strike"].astype(float) > float(sp2)].head(1)
        dn = d2[d2["Strike"].astype(float) < float(sp2)].tail(1)
        if not len(up) or not len(dn):
            return
        c_, p_ = float(up["Call LTP"].iloc[0]), float(dn["Put LTP"].iloc[0])
        if c_ > 0 and p_ > 0:
            wr_put(inst_name, {"close": round(float(sp2), 2), "call": round(c_, 2), "put": round(p_, 2), "exp": nxt,
                               "saved": f"{now:%d %b %H:%M} (auto)"})
    except Exception as _e:
        _dbg("wr_auto_save", _e)


def _white_table(rows):
    """Safed table (dark theme mein bhi kaali nahi hoti)."""
    css = "border:1px solid #cbd5e1;padding:6px 8px;color:#0f172a;"
    head = "".join(f"<th style='{css}background:#e2e8f0;text-align:left'>{k}</th>" for k in rows[0])
    body = "".join("<tr>" + "".join(f"<td style='{css}background:#fff'>{x}</td>" for x in r.values()) + "</tr>" for r in rows)
    return f"<table style='width:100%;border-collapse:collapse;margin-bottom:8px'><tr>{head}</tr>{body}</table>"


def render_weekly_range_controls(df, spot):
    wr_auto_save()
    with st.expander("📏 Weekly Range (L1 / L2 / L3)", expanded=False):
        st.caption("Auto: expiry ke din 3:45 ke baad agli expiry ki chain se ek hi baar ban kar save ho jata hai (app khula ho to), phir pura hafta wahi lines. Rule: Closing price = Spot, Call-side aur Put-side ka 1st OTM LTP. "
                   "W = Call LTP + Put LTP. Resistance Ln = Close + n×W, Support Ln = Close − n×W (n = 1, 2, 3). "
                   "Chart aur option chain ke 📏 WR button se dikhte hain.")
        d0 = df.sort_values("Strike").reset_index(drop=True)
        up = d0[d0["Strike"].astype(float) > float(spot)].head(1)
        dn = d0[d0["Strike"].astype(float) < float(spot)].tail(1)
        c_ltp = float(up["Call LTP"].iloc[0]) if len(up) else 0.0
        p_ltp = float(dn["Put LTP"].iloc[0]) if len(dn) else 0.0
        c_k = float(up["Strike"].iloc[0]) if len(up) else 0.0
        p_k = float(dn["Strike"].iloc[0]) if len(dn) else 0.0
        st.write(f"Chain se abhi: Close (Spot) **{float(spot):,.2f}** · Call 1st OTM **{c_k:,.0f}** LTP **{c_ltp:,.2f}** · Put 1st OTM **{p_k:,.0f}** LTP **{p_ltp:,.2f}** · Expiry **{expiry_date}**")
        st.caption("Dhyan: market chalu ho to ye abhi ke bhav hain. Rule ke liye expiry ke din market band hone ke baad (closing) ke bhav save karo.")
        b1, b2 = st.columns(2)
        if b1.button("💾 Chain se save karo", key="wr_save_chain", disabled=not (c_ltp > 0 and p_ltp > 0)):
            ok = wr_put(inst_name, {"close": round(float(spot), 2), "call": round(c_ltp, 2), "put": round(p_ltp, 2),
                                    "exp": str(expiry_date), "saved": f"{_ist_now():%d %b %H:%M}"})
            st.session_state["wr_msg"] = "Save ho gaya." if ok else "Is session mein save hua, par file mein likh nahi paya (restart par ud sakta hai)."
            st.rerun()
        if b2.button("🗑 Hatao", key="wr_clear"):
            wr_put(inst_name, None)
            st.session_state["wr_msg"] = "Hata diya."
            st.rerun()
        cur = wr_get(inst_name) or {}
        m1, m2, m3 = st.columns(3)
        mc = m1.number_input("Close", value=float(cur.get("close", 0.0) or 0.0), step=0.05, format="%.2f", key="wr_in_c")
        ml = m2.number_input("Call 1st OTM LTP", value=float(cur.get("call", 0.0) or 0.0), step=0.05, format="%.2f", key="wr_in_cl")
        mp = m3.number_input("Put 1st OTM LTP", value=float(cur.get("put", 0.0) or 0.0), step=0.05, format="%.2f", key="wr_in_pl")
        if st.button("💾 Haath se likhe number save karo", key="wr_save_man", disabled=not (mc > 0 and ml + mp > 0)):
            wr_put(inst_name, {"close": float(mc), "call": float(ml), "put": float(mp), "exp": str(expiry_date), "saved": f"{_ist_now():%d %b %H:%M} (manual)"})
            st.session_state["wr_msg"] = "Save ho gaya."
            st.rerun()
        if st.session_state.get("wr_msg"):
            st.info(st.session_state.pop("wr_msg"))
        cur = wr_get(inst_name)
        if cur:
            w = float(cur["call"]) + float(cur["put"])
            st.write(f"Save kiya: Close **{float(cur['close']):,.2f}** · W = {float(cur['call']):,.2f} + {float(cur['put']):,.2f} = **{w:,.2f}** · {cur.get('saved', '')}")
            rows_ = [{"Level": nm, "Value": round(v, 1), "Accuracy": WR_ACC[n]} for nm, v, n in wr_levels(cur)]
            st.markdown(_white_table(rows_), unsafe_allow_html=True)
            lv_ = {nm: v for nm, v, _ in wr_levels(cur)}
            diff_ = [{"Difference": f"R-L{n} − S-L{n}", "Value": round(lv_[f"R-L{n}"] - lv_[f"S-L{n}"], 1)} for n in (1, 2, 3)]
            st.markdown(_white_table(diff_), unsafe_allow_html=True)
        else:
            st.caption("Abhi koi Weekly Range save nahi hai.")


def div_lines(df, spot):
    """Chart par EOS / EOR (chuna hua Diversion formula) Support / Resistance ke strike se."""
    try:
        ocl = st.session_state.get("oc_levels") or {}
        if ocl.get("inst") != inst_name or ocl.get("exp") != expiry_date:
            return []
        d = df.sort_values("Strike").reset_index(drop=True)
        step = float(d["Strike"].diff().dropna().min() or 50.0)
        short = {"Premium": "Prem", "LTP": "Ratio", "Delta": "Delta", "Combined": "Comb"}.get(DIV_MODE.split()[0], "")
        out = []
        for key, side, sign, col, nm in (("sup", "Put", -1, "#15803d", "EOS"), ("res", "Call", 1, "#b91c1c", "EOR")):
            k = ocl.get(key)
            if k is None:
                continue
            off = div_offset(d, float(k), side, step)
            if off > 0:
                v = float(k) + sign * off
                out.append({"lab": f"{nm} {short} {v:,.0f}", "val": v, "color": col, "dash": "6 3"})
        # Support aur Resistance ke BICH mein agar theek ek strike ho, to uske bhi do level (EOS neeche, EOR upar) - jahan se reverse ho sakta hai
        # (beech mein kitne bhi strike hon: spot ke SABSE PAAS wale ek strike ke hi do level; sidebar ke checkbox se band bhi kar sakte hain)
        _s, _r = ocl.get("sup"), ocl.get("res")
        if globals().get("SHOW_MID_DIV", True) and _s is not None and _r is not None and float(_s) < float(_r):
            mid = [float(x) for x in d["Strike"] if float(_s) < float(x) < float(_r)]
            if mid:
                mk = min(mid, key=lambda x: abs(x - float(spot)))
                for side, sign, col, nm in (("Put", -1, "#15803d", "EOS·M"), ("Call", 1, "#b91c1c", "EOR·M")):
                    off = div_offset(d, mk, side, step)
                    if off > 0:
                        v = mk + sign * off
                        out.append({"lab": f"{nm} {mk:,.0f} {short} {v:,.0f}", "val": v, "color": col, "dash": "2 3"})
        return out
    except Exception as _e:
        _dbg("div_lines", _e)
        return []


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
    veer = veer_lines(df, spot) + div_lines(df, spot)
    _wrl = wr_lines()
    for d_ in list(price_sets.values()) + [oi_data]:
        d_["lines"] = d_["lines"] + veer
    for d_ in price_sets.values():                      # Weekly Range sirf price chart par (📏 WR button se dikhti hain)
        d_["lines"] = d_["lines"] + _wrl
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
    # BUY / SELL plan box (COA header ke saath) hata diya (user ki maang); wapas chahiye to neeche ki line uncomment karein
    # components.html(plan_shell_html(), height=120)
    # (_plan_push slot ab chart ke NEECHE banta hai, chart ke upar koi aisa element nahi jo har refresh par aaye-jaye)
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
    # Chart hilne ki wajah: pehle ye khali slot chart ke UPAR tha. Har refresh par wo kuch der khali hota (chart 16px upar koodta),
    # phir bharta (chart wapas neeche). Ab slot chart ke neeche hai aur banate hi pichhle plan se bhar diya jata hai.
    _plan_push = st.empty()
    with _plan_push:
        components.html(push_html("plan", {"html": st.session_state.get("_plan_last", "")}), height=0)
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
    _m1 = _m2 = _cz = _gk = _mg = _dp = _pb = _pc = _az = None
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
            try:                                          # 🧩 VEER ZONE: saare tarike ek chart par
                _stp = float(df["Strike"].astype(float).sort_values().diff().dropna().min() or 50.0)
                _h30 = fetch_hist_range(inst_key, "30minute", today_ist() - timedelta(days=12), today_ist())
                _azz = adv_chart_zones(df, float(spot), _stp, _h30)
                if _azz:
                    _az = method_chart_data(_liq, _azz, f"🧩 VEER ZONE · 5 mein se kitne mile · {_day:%d %b}", "az")
            except Exception as _eaz:
                st.caption(f"Veer zone nahi bana: {_eaz}")
            try:                                          # ⚡ GEX: dealer gamma map
                _gxz, _gxt, _gxi = gex_map(df, float(spot), expiry_date)
                _gx_info = _gxi
                if _gxz:
                    _gxp = plans_from_zones([z for z in _gxz if z.get("s", 0) > 0], spot)
                    if _gxp:
                        _all_plans["GEX"] = _gxp
            except Exception as _e5:
                st.caption(f"GEX view nahi bana: {_e5}")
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
    _lc_chart = None
    try:
        if _liq:
            _lzs, _ltt = ltp_chart_zones(df, float(spot))
            if _lzs:
                _lc_chart = method_chart_data(_liq, _lzs, _ltt + f" · {_ist_now():%d %b}", "lc")
    except Exception as _e9:
        st.caption(f"LTP view nahi bana: {_e9}")
    _sw_chart = None
    try:                               # 🥪 Sandwich button: chart par range + deewarein
        if _liq and ana.get("sandwich"):
            _szs, _stt = sandwich_chart_zones(ana["sandwich"], float(spot), ana, df, expiry_date)
            if _szs:
                _sw_chart = method_chart_data(_liq, _szs, _stt + f" · {_ist_now():%d %b}", "sw")
    except Exception as _e8:
        st.caption(f"Sandwich view nahi bana: {_e8}")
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
    st.session_state["_plan_last"] = _plan_html
    with _plan_push:                   # plan na bane to khali bhejo: box sikud jata hai, par element hata nahi (neeche ka sab sthir)
        components.html(push_html("plan", {"html": _plan_html}), height=0)
    components.html(push_html("price-main", {"price": price_sets, "vol": vol_sets, "oi": oi_data, "mode": send_mode, "poi": None, "liq": _liq, "m1": _m1, "m2": _m2, "cz": _cz, "mg": _mg, "pb": _pb, "pc": _pc, "sw": _sw_chart, "lc": _lc_chart, "az": _az, "alerts": ana.get("zalerts") or [], "div": DIV_MODES.index(DIV_MODE),
                                                 "rng": ({"lo": float(_q["lo"]), "hi": float(_q["hi"]),
                                                          "dlo": (_dr[0] if _dr else None), "dhi": (_dr[1] if _dr else None)} if _q else None)}), height=0)


# ---------------- Page ----------------
def _timed(label, fn):
    """Har hissa kitna time leta hai, neeche chhota sa likha aata hai."""
    def run(*a, **k):
        t = time.perf_counter()
        out = fn(*a, **k)
        st.caption(f"⏱ {label}: {time.perf_counter() - t:.2f} s")
        return out
    return run


render_charts = _timed("Chart", render_charts)
render_table = _timed("Table", render_table)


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


def fetch_option_hist(key):
    try:
        data = HTTP.get(f"https://api.upstox.com/v2/historical-candle/intraday/{enc(key)}/1minute",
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
    elif parts[0] == "div" and len(parts) >= 2:
        try:
            st.session_state["div_mode"] = DIV_MODES[int(parts[1])]
        except Exception as _hx:
            _dbg("_shift_bridge_cb_div", _hx)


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
    resp = HTTP.get("https://api.upstox.com/v3/feed/market-data-feed/authorize",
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
        cols = (df[k].tolist() for k in ("Strike", "Call OI", "Put OI", "Call Vol", "Put Vol"))
        hist.append({"t": now, "d": {float(k): (float(a or 0), float(b or 0), float(c or 0), float(d or 0))
                                     for k, a, b, c, d in zip(*cols)}})
        while hist and now - hist[0]["t"] > 17 * 60:
            hist.pop(0)
    return hist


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


# ---------------- Backtest (record kiye gaye option chain CSV par) ----------------


# ---------------- Secrets padhne ka helper ----------------


# ---------------- Straddle chart, IV Smile, Payoff ----------------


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


def render_sandwich(df, spot, ana, key, is_past=False):
    if "sandwich" in (ana or {}):
        sv = ana["sandwich"]
    else:
        sv = sandwich_view(df, spot, None if is_past else oi_history_store().get(key), None if is_past else time.time())
    if sv and False:                      # panel hata diya (chart wala 🥪 Sandwich button chalta rahega)
        st.markdown(sandwich_html(sv, spot, ana), unsafe_allow_html=True)


def _get_secret(name, default=None):
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return value or os.environ.get(name) or default


def _call_openrouter(api_key, model, summary_json):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "Veer Zone Pro",
    }
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": "Option chain summary:\n" + summary_json},
        ],
        "max_tokens": 500,
        "temperature": 0.3,
    }
    try:
        resp = requests.post(
            AI_API_URL, headers=headers, json=body, timeout=AI_REQUEST_TIMEOUT
        )
    except requests.Timeout:
        raise AIAnalysisError("Server ne time par jawab nahi diya. Dobara try karein.")
    except requests.RequestException:
        raise AIAnalysisError("Internet ya OpenRouter se connect nahi ho paya.")

    if resp.status_code == 401:
        raise AIAnalysisError("API key galat hai ya hat chuki hai. Secrets check karein.")
    if resp.status_code == 402:
        raise AIAnalysisError("OpenRouter account mein credit/balance ki dikkat hai.")
    if resp.status_code == 429:
        raise AIAnalysisError(
            "Free limit khatam ho gayi (20 request/minute, 50/din). Thodi der baad try karein."
        )
    if resp.status_code != 200:
        raise AIAnalysisError(f"OpenRouter error {resp.status_code}. Dobara try karein.")

    try:
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise AIAnalysisError("Jawab samajh nahi aaya. Dobara try karein.")

    text = (text or "").strip()
    if not text:
        raise AIAnalysisError("Model ne khali jawab diya. Dobara try karein.")
    return text


# Sirf safal jawab cache hote hain (exception cache nahi hoti).
@st.cache_data(ttl=AI_CACHE_TTL_SECONDS, show_spinner=False)
def _cached_analysis(api_key, model, summary_json):
    return _call_openrouter(api_key, model, summary_json)


def render_ai_analysis(summary, title="AI Analysis"):
    """Section dikhata hai. Call sirf 'Analyze' button dabane par jati hai."""
    st.subheader(title)

    api_key = _get_secret("OPENROUTER_API_KEY")
    model = _get_secret("OPENROUTER_MODEL", AI_DEFAULT_MODEL)

    if not api_key:
        st.info(
            "AI Analysis ke liye secrets mein OPENROUTER_API_KEY daaliye "
            "(.streamlit/secrets.toml)."
        )
        return

    summary_json = json.dumps(summary, ensure_ascii=False, sort_keys=True, default=str)
    # Live data mein summary har refresh par badalti hai, isliye button aur
    # result ki key symbol par tiki hai (summary ke hash par nahi).
    sym = hashlib.md5(str(summary.get("symbol", "x")).encode("utf-8")).hexdigest()[:8]
    state_key = f"ai_analysis_result_{sym}"
    time_key = f"ai_analysis_time_{sym}"

    if st.button("Analyze", key=f"ai_btn_{sym}"):
        with st.spinner("AI soch raha hai..."):
            try:
                st.session_state[state_key] = _cached_analysis(
                    api_key, model, summary_json
                )
                st.session_state[time_key] = datetime.now().strftime("%H:%M:%S")
            except AIAnalysisError as err:
                st.session_state.pop(state_key, None)
                st.error(str(err))
            except Exception:
                st.session_state.pop(state_key, None)
                st.error("Kuch gadbad ho gayi. Dobara try karein.")

    result = st.session_state.get(state_key)
    if result:
        st.markdown(result)
        st.caption(
            f"Banaya gaya: {st.session_state.get(time_key, '')} (us waqt ke data par). "
            "Yeh sirf AI ka andaza hai, trading salah nahi. Galat bhi ho sakta hai."
        )


def render_ai_section(df, spot, ana):
    """AI Analysis (OpenRouter, free model). Call sirf 'Analyze' button dabane par jati hai.
    Upar wale AI block ko summary bhejta hai."""
    import re as _re
    summ = {"symbol": inst_name, "spot": round(float(spot), 2), "expiry": str(expiry_date)}
    try:
        summ["max_pain"] = str(ana.get("max_pain"))
        summ["pcr"] = round(float(ana.get("pcr")), 2)
        summ["bias"] = _re.sub(r"[^\w /\-]", "", str(ana.get("bias", ""))).strip()
        summ["total_call_oi"] = float(df["Call OI"].sum())
        summ["total_put_oi"] = float(df["Put OI"].sum())
        summ["top_call_oi_strikes"] = [float(x) for x in df.nlargest(3, "Call OI")["Strike"]]
        summ["top_put_oi_strikes"] = [float(x) for x in df.nlargest(3, "Put OI")["Strike"]]
    except Exception as _e:
        _dbg("ai_summary", _e)
    try:
        _ocl = st.session_state.get("oc_levels") or {}
        if _ocl.get("sup") is not None:
            summ["support_level"] = _ocl["sup"]
        if _ocl.get("res") is not None:
            summ["resistance_level"] = _ocl["res"]
        _cb = _re.sub(r"<[^>]+>", " ", st.session_state.get("coa_badge", "") or "")
        _cb = " ".join(_cb.split())
        if _cb:
            summ["coa_badge"] = _cb[:120]
        summ["model_reasons"] = [_re.sub(r"[^\w .,()\-/]", "", str(r_)) for r_ in (ana.get("reasons") or [])[:4]]
    except Exception as _e:
        _dbg("ai_summary2", _e)
    render_ai_analysis(summ)


def render_page():
    # Fragment sirf yahi function dobara chalata hai, poori script nahi. Isliye `chart_day` purani (kal ki) tareekh par atka rehta tha
    # aur chart "pichhla din" maan kar refresh hona band kar deta tha. Ab har refresh par aaj ki tareekh li jaati hai.
    global chart_day
    _td = today_ist()
    if st.session_state.get("_load_day") not in (None, _td):      # raat 12 ke baad: poora page naye din ke liye dobara banao
        st.session_state["_load_day"] = _td
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()
    st.session_state.setdefault("_load_day", _td)
    chart_day = _td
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
        try:                                   # Sandwich: ek baar hisaab, panel aur chart dono wahi use karte hain
            ana["sandwich"] = sandwich_view(df, spot, None if is_past else oi_history_store().get((inst_name, expiry_date)),
                                            None if is_past else time.time())
        except Exception as _es:
            ana["sandwich"] = None
            _dbg("sandwich", _es)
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
            run_zone_alerts(ana, spot, _c5a)          # chart ki patti
        except Exception as _e:
            st.caption(f"COMBO zone / alert nahi bana: {_e}")

        _sw = st.session_state.get("shift_watch") or {}
        _vs_slot = st.empty()                  # patti aaye ya jaye, ye jagah (element ginti) wahi rehti hai
        # Volume shift (naya upar) patti hata di (user ki maang)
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
        if zone_only:
            return
        if focus_mode:
            st.markdown("<style>.block-container{padding-bottom:0 !important;}.stApp h1,.stApp [data-testid=stCaptionContainer]{display:none !important;}</style>", unsafe_allow_html=True)
            st.caption(f"{inst_name} Spot {spot:,.2f} | Expiry {expiry_date} | PCR {ana['pcr']:.2f}")
            render_table(df, spot, n_strikes, ana, show_summary, inst_name, 780)
            return

        if chart_focus:
            st.markdown("<style>.block-container{padding-bottom:0 !important;}.stApp h1,.stApp [data-testid=stCaptionContainer]{display:none !important;}</style>", unsafe_allow_html=True)
            st.caption(f"{inst_name} Spot {spot:,.2f} | Expiry {expiry_date} | Bias {ana['bias']}")
            render_charts(df, spot, ana, n_strikes, height=1300)
            return

        # ---- Smart Analysis (heading, line aur Market Bias patti hata di gayi) ----

        # ---- Table ----
        if is_past:
            pb1, pb2, pb3, pb4 = st.columns([1, 1, 1.4, 1.6])
            pb1.button("⏮ 1 min", on_click=_shift_past, args=(-1,))
            pb2.button("⏭ 1 min", on_click=_shift_past, args=(1,))
            pb3.button("⏸ Stop" if st.session_state.get("play_on") else "▶ Play", on_click=_toggle_play)
            pb4.selectbox("Speed (sec/min)", [1, 2, 3, 5], index=2, key="play_secs")
            st.caption(f"📅 {chart_day:%d-%m-%Y} · {cur_past_t():%H:%M} tak (pichhla data)")
        st.session_state["chain_ctx"] = {"df": df, "spot": spot, "n": n_strikes, "inst": inst_name, "exp": expiry_date}
        try:
            render_sandwich(df, spot, ana, (inst_name, expiry_date), is_past)
        except Exception as _e:
            _dbg("sandwich", _e)
        render_table(df, spot, n_strikes, ana, show_summary, inst_name, TABLE_H)

        try:
            render_weekly_range_controls(df, spot)
        except Exception as _e:
            st.caption(f"Weekly Range nahi bana: {_e}")

        # ---- AI Analysis (OpenRouter free model; sirf 'Analyze' dabane par chalta hai) ----
        try:
            render_ai_section(df, spot, ana)
        except Exception as _e:
            st.caption(f"AI Analysis nahi bana: {_e}")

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
        r = HTTP.get(f"https://api.upstox.com/v2/historical-candle/{key}/{interval}/{end_d:%Y-%m-%d}/{start_d:%Y-%m-%d}",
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


def render_structure_controls():
    """Chart ke upar ke 1M/2M/4M/SH-SL/BO-Rev buttons hata diye gaye; pehle se chuni hui values hi use hoti hain (2 mahina, SH/SL + BO/Rev on)."""
    st.session_state.setdefault("struct_months", 2)
    st.session_state.setdefault("struct_sw", True)
    st.session_state.setdefault("struct_bos", True)
    months = st.session_state["struct_months"]
    sw_on, bos_on = st.session_state["struct_sw"], st.session_state["struct_bos"]
    return months, sw_on, bos_on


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


# Auto refresh: sirf data wala hissa dobara bante hai (fragment), poora page nahi, isliye screen smooth rehti hai


# Feed reset: WebSocket atak jaye to ek button se naya connection (Reboot ki zaroorat nahi)
if st.sidebar.button("🔌 Live feed reset", key="feed_reset_btn"):
    try:
        _old = get_nifty_feed_v2()
        for _m in ("close", "stop", "disconnect"):
            if hasattr(_old, _m):
                try:
                    getattr(_old, _m)()
                except Exception as _hx:
                    _dbg("feed_reset", _hx)
                break
    except Exception as _hx:
        _dbg("feed_reset", _hx)
    get_nifty_feed_v2.clear()
    st.rerun()


if auto_refresh and hasattr(st, "fragment"):
    st.fragment(run_every=float(refresh_secs))(render_page)()
elif st.session_state.get("play_on") and hasattr(st, "fragment"):
    st.fragment(run_every=f"{int(st.session_state.get('play_secs', 3))}s")(render_page)()
else:
    render_page()
    if auto_refresh:                      # purane Streamlit version ke liye
        time.sleep(refresh_secs)
        st.rerun()


# ---------------- LTP-wise Buy / Sell + Pending Orders (Buying / Selling Zone) ----------------
def zone_quote(key):
    """Ek option ka taaza full quote (LTP, volume, 5 level depth)."""
    try:
        r = HTTP.get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + enc(key),
                         headers=HEADERS, timeout=5).json()
        return next(iter((r.get("data") or {}).values()), None)
    except Exception as e:
        _dbg("zone_quote", e)
        return None


def render_ltp_zones():
    df, spot = fetch_option_chain(inst_key, expiry_date)
    if df.empty:
        return
    strikes = sorted(df["Strike"].tolist())
    atm = min(strikes, key=lambda k: abs(k - spot))
    c1, c2, c3 = st.columns(3)
    k = c1.selectbox("Strike", strikes, index=strikes.index(atm), key=f"lz_k_{inst_key}_{expiry_date}")
    side = c2.selectbox("CE / PE", ["Call", "Put"], key="lz_side")
    step = c3.selectbox("Price step ₹", [0.5, 1.0, 2.0, 5.0], index=1, key="lz_step")
    key = df.loc[df["Strike"] == k, f"{side} Key"].iloc[0]
    q = zone_quote(key)
    if not q:
        st.info("Quote abhi nahi mila.")
        return
    ltp, vol = float(q.get("last_price") or 0), float(q.get("volume") or 0)
    depth = q.get("depth") or {}
    bids = [(float(x["price"]), float(x["quantity"])) for x in depth.get("buy", []) if x.get("price")]
    asks = [(float(x["price"]), float(x["quantity"])) for x in depth.get("sell", []) if x.get("price")]
    store = st.session_state.setdefault("lz_store", {})
    m = store.setdefault(f"{today_ist()}|{key}|{step}", {"trades": {}, "last": None})
    px = lambda p: round(round(p / step) * step, 2)
    last = m["last"]
    if last and vol > last["vol"]:
        # Anumaan: trade pichhle Ask par / upar = Buy, Bid par / neeche = Sell, beech mein LTP ki disha
        if last["ask"] and ltp >= last["ask"]:
            s = 0
        elif last["bid"] and ltp <= last["bid"]:
            s = 1
        elif ltp != last["ltp"]:
            s = 0 if ltp > last["ltp"] else 1
        else:
            s = last["side"]
        m["trades"].setdefault(px(ltp), [0.0, 0.0])[s] += vol - last["vol"]
    else:
        s = last["side"] if last else 0
    m["last"] = {"vol": vol, "ltp": ltp, "side": s,
                 "bid": bids[0][0] if bids else 0, "ask": asks[0][0] if asks else 0}
    pb, ps = {}, {}
    for book, out in ((bids, pb), (asks, ps)):
        for p, n in book:
            out[px(p)] = out.get(px(p), 0) + n
    # Har level par ab tak ki sabse badi pending quantity, aur LTP wahan se kitni baar lauta
    pk, ret = m.setdefault("peak", {}), m.setdefault("ret", {})
    for i, d in enumerate((pb, ps)):
        for p, n in d.items():
            v = pk.setdefault(p, [0.0, 0.0])
            v[i] = max(v[i], n)
    now_p, prev_p, way = px(ltp), m.get("p"), m.get("way", 0)
    if prev_p is not None and now_p != prev_p:
        new_way = 1 if now_p > prev_p else -1
        if way and new_way != way:
            ret.setdefault(prev_p, [0, 0])[0 if way < 0 else 1] += 1   # [upar lauta, neeche lauta]
        m["way"] = new_way
    m["p"] = now_p

    def zone(i):
        # i=0 Buying, i=1 Selling: volume us taraf zyada + 2 ya zyada baar lauta, unme sabse badi pending
        ok = [p for p, t in m["trades"].items()
              if t[i] > t[1 - i] and ret.get(p, [0, 0])[i] >= 2 and pk.get(p, [0, 0])[i] > 0]
        return max(ok, key=lambda p: pk[p][i]) if ok else None

    buy_z, sell_z = zone(0), zone(1)
    fmt = lambda v: f"{v:,.0f}" if v else "—"
    big_b = max(pb, key=pb.get) if pb else None
    big_s = max(ps, key=ps.get) if ps else None
    bold = lambda txt, on: f"**{txt}**" if on and txt != "—" else txt
    rows = ["| LTP | ख़रीद | बिक्री | पेंडिंग Buy | पेंडिंग Sell |", "|---|---|---|---|---|"]
    for p in sorted(set(m["trades"]) | set(pb) | set(ps) | {x for x in (buy_z, sell_z) if x is not None}, reverse=True):
        t_b, t_s = m["trades"].get(p, (0, 0))
        mark_ = (" 🟥" if p == sell_z else "") + (" 🟩" if p == buy_z else "") + (" ◀" if p == now_p else "")
        rows.append(f"| {p:.2f}{mark_} | {fmt(t_b)} | {fmt(t_s)} | {bold(fmt(pb.get(p, 0)), p == big_b)} "
                    f"| {bold(fmt(ps.get(p, 0)), p == big_s)} |")
    st.caption(f"LTP ₹{ltp:.2f} · कुल पेंडिंग Buy {float(q.get('total_buy_quantity') or 0):,.0f} · "
               f"Sell {float(q.get('total_sell_quantity') or 0):,.0f}")
    with st.container(height=420):
        st.markdown("\n".join(rows))
    z = lambda p: f"₹{p:.2f}" if p is not None else "abhi nahi bana"
    st.markdown(f"- 🟥 **Selling Zone: {z(sell_z)}** — पेंडिंग Sell बड़े, बिक्री ज़्यादा, LTP बार-बार नीचे लौटा\n"
                f"- 🟩 **Buying Zone: {z(buy_z)}** — पेंडिंग Buy बड़े, ख़रीद ज़्यादा, LTP बार-बार ऊपर लौटा")
    st.caption("ख़रीद / बिक्री = panel खुलने के बाद का अनुमान। Pending सिर्फ़ top 5 Bid / Ask level।")


if zone_only or (view == "Sab" and st.toggle("📊 LTP-wise Buy / Sell Zone", value=False, key="lz_on")):
    if hasattr(st, "fragment"):
        st.fragment(run_every=2.0)(render_ltp_zones)()
    else:
        render_ltp_zones()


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
