"""Sirf calculation aur helper functions. Inmein Streamlit / screen ka koi kaam nahi."""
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
import html as _html


def today_ist():
    """Aaj ki date India (IST) mein. date.today() server ke samay (Streamlit Cloud = UTC) par chalta hai,
    isliye raat 12 se subah 5:30 (IST) ke beech ek din peeche ki date aati thi."""
    return pd.Timestamp.now(tz="Asia/Kolkata").date()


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
[data-testid=stExpander] details, [data-testid=stExpander] summary, [data-testid=stExpander] summary:hover, [data-testid=stExpander] summary:focus, [data-testid=stExpander] summary:active, [data-testid=stExpander] details[open] > summary {background:#ffffff !important;color:#111111 !important;border-color:#d1d5db !important;}
[data-testid=stExpander] summary *, [data-testid=stExpander] summary svg {color:#111111 !important;fill:#111111 !important;}
[data-testid=stFileUploader] section, [data-testid=stFileUploaderDropzone] {background:#ffffff !important;border:1px dashed #9ca3af !important;}
[data-testid=stFileUploader] section *, [data-testid=stFileUploaderDropzone] * {color:#111111 !important;}
[data-testid=stFileUploader] small, [data-testid=stFileUploaderDropzoneInstructions] * {color:#6b7280 !important;}
[data-testid=stFileUploader] button, [data-testid=stFileUploader] button * {background:#ffffff !important;color:#111111 !important;border:1px solid #d1d5db !important;}
[data-testid=stFileUploader] svg {fill:#111111 !important;}
</style>"""


SIDEBAR_FIX = """<style>
[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stSidebarHeader"] button, [data-testid="stSidebarHeader"] {
  display: flex !important; visibility: visible !important; opacity: 1 !important; z-index: 999999 !important;
}
[data-testid="stHeader"] {display: flex !important; visibility: visible !important;}
/* Sidebar kholne / band karne wale « » button bade (aasani se dab sake) */
[data-testid="stSidebarCollapseButton"] button, [data-testid="stSidebarCollapsedControl"] button, [data-testid="collapsedControl"] button,
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"] > button {
  min-width: 56px !important; min-height: 56px !important; width: 56px !important; height: 56px !important;
  border-radius: 14px !important; background: #2563eb !important; color: #ffffff !important; border: 2px solid #ffffff !important;
  box-shadow: 0 3px 10px rgba(0,0,0,.35) !important; display: inline-flex !important; align-items: center; justify-content: center;
}
[data-testid="stSidebarCollapseButton"] svg, [data-testid="stSidebarCollapsedControl"] svg, [data-testid="collapsedControl"] svg,
[data-testid="stExpandSidebarButton"] svg {width: 34px !important; height: 34px !important; color: #ffffff !important; fill: #ffffff !important;}
[data-testid="stSidebarCollapseButton"] span, [data-testid="stExpandSidebarButton"] span {font-size: 34px !important; color: #ffffff !important;}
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


# ---------------- Expiry dates (auto) ----------------
def nifty_fallback_expiries(n=6):
    """API na chale to Nifty ki weekly expiry (har Mangalwar) khud nikalo. Holiday shift ka check nahi."""
    out, d = [], today_ist()
    while len(out) < n:
        if d.weekday() == 1:          # 1 = Tuesday
            out.append(str(d))
        d += timedelta(days=1)
    return out


def last_trading_days(n=5):
    """Aaj se shuru karke pichhle n weekdays (holidays ka check nahi)."""
    out, d = [], today_ist()
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


zone_pts = {"supply": 0.0, "demand": 0.0}   # zone ki chaudai: auto (spot ka 0.06%)


vi_mode = "Fixed (20-40 / 60-80)"            # sidebar se hata diya: hamesha Fixed


fresh_vol_on = False                         # sidebar se hata diya


DIV_MODES = ["Premium (Strike ± LTP)", "LTP Ratio (Step × Side LTP ÷ (Call+Put))", "Delta (Step × |Delta| × 0.85)",
             "Combined (teeno ka average)"]


GD_VARIANTS = [
    "1) Delta + ½·Gamma·Step   (jod)",
    "2) Delta − ½·Gamma·Step   (ghata)",
    "3) Delta × (1 + Gamma·Step)   (guna)",
    "4) Delta + Gamma% (Γ × Strike ÷ 100)   (1% chaal par Delta ka badlaav)",
    "5) √(Delta² + (Gamma·Step)²)   (varg-mool)",
    "6) Delta × (1 + √(Gamma·Step))   (mool ka guna)",
    "7) Sirf Delta   (Gamma nahi)",
]


break_step = 3.0                             # break ke baad OI/Volume % itna badhe to bole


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


# ---------------- Smart analysis engine (Supply / Demand zones) ----------------
def fs(x):
    """Strike ko saaf dikhao: 25000.0 -> 25000, 392.5 -> 392.5"""
    x = float(x)
    return int(x) if x == int(x) else round(x, 2)


def gamma_delta_value(dl, gm, step, k, variant):
    """Delta (0..1) aur Gamma se 'effective delta'. Result hamesha 0..1 ke beech. Phir div_offset_by mein Step × result × 0.85."""
    v = str(variant)[:2]
    gs = gm * step
    if v.startswith("2"):
        e = dl - 0.5 * gs
    elif v.startswith("3"):
        e = dl * (1.0 + gs)
    elif v.startswith("4"):
        e = dl + gm * k / 100.0
    elif v.startswith("5"):
        e = (dl * dl + gs * gs) ** 0.5
    elif v.startswith("6"):
        e = dl * (1.0 + gs ** 0.5)
    elif v.startswith("7"):
        e = dl
    else:
        e = dl + 0.5 * gs
    return max(0.0, min(1.0, e))


NEAR_K = 10  # Zone 1 (Support/Resistance) spot ke sabse paas ke itne strikes mein se hi chuna jayega


SHIFT_FRAC = 0.4      # zone pressure se kitna khisak sakta hai (chaudai ka 40%). 0 = band, 0.5 = zyada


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


def ist_now():
    return pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)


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


def chg_cell(x, bg):
    color = "#16a34a" if x > 0 else "#dc2626" if x < 0 else "#6b7280"
    return f'<td style="background-color:{bg};color:{color};font-weight:600">{x / 1e5:.1f}</td>'


def plain_cell(text, bg, bold=False):
    w = "font-weight:700;" if bold else ""
    return f'<td style="background-color:{bg};{w}">{text}</td>'


def ltp_cell(ltp, bg, is_call, strike, spot, delta=0.0, gamma=0.0, div_txt=""):
    """LTP aur uske neeche 50 point chaal par andaazan naya LTP."""
    # bhav apni disha mein 50 point chale (Call: upar, Put: neeche) to andaazan naya LTP: Delta + aadha Gamma
    d_, g_ = abs(float(delta or 0)), abs(float(gamma or 0))
    gain = min(d_ * 50 + 0.5 * g_ * 50 * 50, 50.0)
    mv_txt = (f'<div class="mv" style="font-size:9px;font-weight:700;color:{"#15803d" if is_call else "#b91c1c"}">'
              f'{"▲" if is_call else "▼"}50: {float(ltp) + gain:.1f} (+{gain:.1f})</div>') if d_ > 0 and float(ltp) > 0 else ""
    return (f'<td style="background-color:{bg};font-weight:700;">{float(ltp):.2f}' + mv_txt + div_txt + '</td>')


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
    pct = min(value / col["max"] * 100, 100.0) if col["max"] > 0 else 0.0     # 100% se upar kabhi nahi
    pb = "pb q100" if pct >= 99.95 else "pb q75" if pct > 75 else "pb"        # 100% aur 75%+ ke alag gol badge
    if col["max"] > 0 and float(strike) == col["top"]:
        bg, fg = {"Vol": ("#93c5fd", "#111111"), "Put OI": ("#86efac", "#111111"), "Call OI": ("#f9a8d4", "#111111")}[side]
    elif col["yellow"] is not None and float(strike) == col["yellow"]:
        bg, fg = "#fde047", "#111111"
    else:
        # halki patti: maan jitna bada, patti utni lambi (Call laal, Put hari)
        bar, way = ("rgba(248,113,113,.40)", "to left") if call else ("rgba(74,222,128,.50)", "to right")
        w = max(0.0, min(pct, 100.0))
        return (f'<td style="background:linear-gradient({way}, {bar} {w:.0f}%, transparent {w:.0f}%), {itm_bg}">'
                f'<div class="v">{text}</div><div class="{pb}">{pct_s(pct)}</div></td>')
    return f'<td style="background-color:{bg};color:{fg} !important"><div class="v">{text}</div><div class="{pb}">{pct_s(pct)}</div></td>'


def shift_step(s, side, k, y, p, now):
    """Shifting ki kahani: LTP Calculator wale level (k) aur 75%+ wale dusre strike (y) se."""
    hm = now.strftime("%H:%M")
    name = "Support" if side == "demand" else "Resistance"
    def log(t):
        s["log"] = (s.get("log", []) + [f"{hm}  {t}"])[-8:]
    old_k, old_y, done_now = s.get("k"), s.get("y"), False
    if old_k is None:
        if y is not None:
            s["t"], s["tries"] = now, {y: 1}
            log(f"{name} {k:g}: {y:g} par 75%+ ({p:.0f}%), pehli baar dekha")
    elif k != old_k:
        if k == s.get("from"):
            log(f"❌ Shift nahi hua: {name} wapas {k:g}")
            s.update({"from": None, "note": (old_k, "❌", now), "t": now})
        else:
            s.update({"from": old_k, "t": s.get("t") if old_y == k else now, "note": None})
            log(f"{k:g} 100% hokar aage nikla ({old_k:g} se)")
    if s.get("from") is not None and y != s["from"]:
        log(f"✅ Shift poora: {s['from']:g} 75% se neeche, {name} ab {k:g}")
        s.update({"from": None, "note": (k, "✅ " + hm, now), "t": now})
        done_now = True
    if s.get("from") is None and old_k is not None:
        if y is not None and (y != old_y or k != old_k):
            s["t"], s["note"] = now, None                 # har baar 75% paar hone par ginti naye sire se
            n = s.setdefault("tries", {})
            n[y] = n.get(y, 0) + 1
            log(f"{y:g} par 75% paar ({p:.0f}%), {name} {k:g} par dabav (baar {n[y]})")
        elif y is None and old_y is not None and k == old_k and not done_now:
            log(f"❌ Shift nahi hua: {old_y:g} 75% se neeche")
            s["note"] = (old_y, "❌", now)
    if y is None or y != old_y or k != old_k:                  # naya dabav: teer khali
        s["dir"] = ""
    elif p > s.get("p", p) + 0.05:
        s["dir"] = "▲"
    elif p < s.get("p", p) - 0.05:
        s["dir"] = "▼"
    s.update({"k": k, "y": y, "p": p, "seen": now})
    return s


# Strike ke upar wale ▼ ▲ box ke rang (yahin se badlein)
DV_BG = "#ffffff"    # peeche ka rang (safed)


DV_DN = "#b91c1c"    # ▼ ka rang (laal)


DV_UP = "#15803d"    # ▲ ka rang (hara)


DV_BORDER = "#bbbbbb"   # chhote ▼ ▲ box ki kinaar


DV_MUTED = "#555555"    # "max Vol" likhe ka rang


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
      #oc:-webkit-full-screen{overflow:hidden;padding:6px;box-sizing:border-box;display:flex;flex-direction:column;}
      #oc:-webkit-full-screen .bar{flex:none;padding:2px 4px;}
      #oc:-webkit-full-screen .wrap{flex:1 1 auto;min-height:0;overflow:auto;}
      table{width:100%;border-collapse:collapse;font-size:18px;text-align:center;}
      th{position:sticky;top:0;z-index:2;font-size:15px;padding:8px 3px;color:#374151;background:#f9fafb;border-bottom:2px solid #e5e7eb;white-space:nowrap;}
      th.calls{background:#fee2e2;color:#b91c1c;letter-spacing:1px;}
      th.puts{background:#dcfce7;color:#15803d;letter-spacing:1px;}
      th.sum{background:#f3e8ff;color:#7e22ce;letter-spacing:1px;}
      td{padding:7px 3px;border-bottom:1px solid #eef0f3;white-space:nowrap;color:#111;}
      .v{font-size:20px;font-weight:700;}
      .pb{display:inline-block;font-size:12px;color:#15803d;border:1px solid #86efac;border-radius:4px;padding:0 3px;margin-top:2px;background:#f0fdf4;}
      .pb.top-red{color:#b91c1c;border-color:#f87171;background:#fef2f2;font-weight:700;}
      .pb.top-green{color:#166534;border-color:#22c55e;background:#dcfce7;font-weight:700;}
      .pb.hi{color:#6d28d9;border-color:#c4b5fd;background:#fff;font-weight:800;}
      .pb.mid{color:#0f172a;border-color:#0e7490;background:#ffffff;font-weight:900;}
      .pb.cy{color:#155e75;border-color:#22d3ee;background:#ecfeff;font-weight:700;}
      .sh{white-space:normal;font-size:11px;font-weight:600;letter-spacing:0;text-align:left;padding:5px 8px 3px 8px;line-height:1.55;color:#111;position:sticky;left:4px;width:min(360px,calc(100vw - 24px));box-sizing:border-box;}
      th.shmid{white-space:normal;font-size:12px;color:#6b7280;font-weight:700;}

      tr.spotrow td{background:linear-gradient(90deg,#f97316,#ef4444,#f97316);color:#fff;font-weight:800;
                    padding:1px 4px;font-size:11px;line-height:1.2;letter-spacing:0;border:none;}
      .sp{display:block;width:max-content;margin:2px auto 0;font-size:12px;font-weight:700;background:#fff;color:#1d4ed8;border-radius:4px;padding:0 4px;}
      .bt{display:block;width:max-content;margin:2px auto 0;font-size:12px;font-weight:700;border-radius:4px;padding:0 4px;color:#fff;}
      .bt.bg{background:#15803d;} .bt.br{background:#b91c1c;} .bt.bc{background:#0e7490;} .bt.bu{background:#a16207;}
      .bs{font-size:11px;font-weight:700;margin-top:2px;} .bs .b{color:#15803d;} .bs .s{color:#b91c1c;}
      .mx{display:block;width:max-content;margin:2px auto 0;font-size:12px;font-weight:800;color:#fff;border-radius:4px;padding:0 4px;}
      .mxb{background:#166534;} .mxs{background:#991b1b;}
      .chip{display:inline-block;font-size:12px;font-weight:700;border-radius:10px;padding:1px 7px;margin:1px;}
      .cz{display:block;width:max-content;margin:2px auto 0 auto;font-size:12px;font-weight:800;border-radius:6px;padding:1px 6px;color:#fff;border:1px solid #fff;}
      .cz.s{background:#be185d;} .cz.d{background:#0f766e;} .cz.w{background:#b45309;} .cz.l{background:#0891b2;} .pb.q75{background:#7c3aed !important;color:#fff !important;border:2px solid #fff !important;border-radius:999px !important;font-weight:800;padding:1px 9px !important;box-shadow:0 0 0 2px #7c3aed;} .pb.q100{background:#111827 !important;color:#fde047 !important;border:2px solid #fde047 !important;border-radius:999px !important;font-weight:900;font-size:10px;padding:1px 9px !important;box-shadow:0 0 0 2px #111827;} .cz.rm{background:#b91c1c;} .cz.sm{background:#15803d;} .cz.en{background:#2563eb;} .cz.ex{background:#dc2626;} .cz.tg{background:#16a34a;}
      .chip.r{background:#ef4444;color:#fff;} .chip.s{background:#22c55e;color:#fff;} .chip.m{background:#8b5cf6;color:#fff;} .chip.l{background:#0891b2;color:#fff;} .chip.rv{background:#9f1239;color:#fff;} .chip.sv{background:#4d7c0f;color:#fff;}
    </style>"""


TABLE_UPDATE_JS = """
<script>
window.__cid = 'table';
var lastV = null, wrapEl = document.getElementById('wrap');
var zs = 1, fitMode = true, pinch = null, pts = {};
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
  var lab = document.getElementById('tfit'); if (lab) lab.textContent = fitMode ? '⤢ Fit ✓' : '⤢ Fit';
  fitFrame();
}
function fitFrame(){                         // iframe ki fix 1100px uunchai ki jagah table jitni hi jagah lo (khali jagah nahi)
  try {
    if (document.fullscreenElement || document.webkitFullscreenElement) return;
    var fe = window.frameElement, oc = document.getElementById('oc'); if (!fe || !oc) return;
    var h = Math.max(300, Math.ceil(oc.getBoundingClientRect().height) + 8);
    if (Math.abs(fe.offsetHeight - h) > 2) { fe.style.height = h + 'px'; fe.setAttribute('height', h); }
    // Streamlit iframe ke dibbe (aur beech ke wrapper) par bhi 1100px lagata hai: unhe bhi table jitna karo
    var a = fe.parentElement, k = 0;
    while (a && k < 4 && a.tagName !== 'BODY' && !(a.getAttribute && a.getAttribute('data-testid') === 'stVerticalBlock')) {
      if (Math.abs(a.offsetHeight - h) > 2) {
        a.style.setProperty('height', h + 'px', 'important');
        a.style.setProperty('flex', '0 0 auto', 'important');
        a.style.minHeight = h + 'px'; a.__mh = h; a.setAttribute('data-fitmh', '1');
      }
      a = a.parentElement; k++;
    }
    // Streamlit kabhi-kabhi table wale dibbe ko neeche ki kisi aur cheez (jaise legend ke baad wale khali iframe) ko de deta hai:
    // tab purani zabardasti ki 1100px uunchai wahin atki reh jati thi (bada khali hissa). Jo dibba ab table ka nahi, use saaf karo.
    var pd = fe.ownerDocument, old = pd.querySelectorAll('[data-fitmh]'), q;
    for (q = 0; q < old.length; q++) {
      if (!old[q].contains(fe)) {
        old[q].style.removeProperty('height'); old[q].style.removeProperty('flex'); old[q].style.minHeight = '';
        old[q].removeAttribute('data-fitmh');
      }
    }
  } catch (e) {}
}
setInterval(function(){ if (lastV !== null) fitFrame(); }, 700);   // Streamlit dibbe ki uunchai wapas laga de to phir theek karo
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
document.addEventListener('toggle', function(e){ if (e.target.className === 'soc') { barMax = 0; applyZoom(); } }, true);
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
  if (p.wall !== undefined) { var wb = document.getElementById('wallbar'); if (wb) {
    var od = wb.querySelector('details.soc'), wasOpen = od && od.open;
    var tmp = document.createElement('div'); tmp.innerHTML = p.wall || '';
    var out = '';
    for (var ci = 0; ci < tmp.children.length; ci++) out += '<div class="wbox">' + tmp.children[ci].outerHTML + '</div>';
    wb.innerHTML = out;
    var nd = wb.querySelector('details.soc'); if (nd && wasOpen) nd.open = true;
  } }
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


TABLE_3D_CSS = """<style>
  #oc table{border-collapse:separate !important;border-spacing:3px 4px !important;}
  #oc td{border-bottom:none !important;border-radius:14px !important;
         box-shadow:inset 0 2px 0 rgba(255,255,255,.75),inset 0 -3px 0 rgba(0,0,0,.16),0 3px 3px rgba(0,0,0,.14);}
  #oc td .v{text-shadow:0 1px 0 rgba(255,255,255,.55);}
  #oc th{border-radius:10px;box-shadow:inset 0 2px 0 rgba(255,255,255,.8),inset 0 -3px 0 rgba(0,0,0,.14),0 3px 4px rgba(0,0,0,.15);}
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


CTL_CSS = """<style>
/* Header: upar COA + SOC poori chaudai mein, neeche saare button ek hi line mein */
#oc .bar{flex-direction:column;flex-wrap:nowrap;align-items:stretch;gap:6px;padding:4px 4px 9px 4px;}
#oc #wallbar{margin:0;display:flex;flex-direction:column;gap:5px;}
#oc #wallbar>*{margin:0;}
#oc #wallbar>span{display:block;text-align:center;white-space:normal !important;font-size:12px !important;padding:4px 7px !important;}
#oc #wallbar>span b{font-size:13px !important;}
/* COA ka alag box, SOC (S/R line ke saath) ka alag box */
#oc #wallbar{flex:none;height:auto;overflow:visible;flex-direction:row !important;align-items:stretch;gap:6px;}
#oc .bar{flex:none;height:auto;overflow:visible;}
#oc:fullscreen .bar,#oc:-webkit-full-screen .bar{padding:4px 4px 9px 4px;}
#oc #wallbar .wbox{flex:1 1 0;min-width:0;display:flex;flex-direction:column;justify-content:stretch;box-sizing:border-box;padding:0 0 8px 0;margin:0;overflow:visible;background:none;border:none;box-shadow:none;}
#oc #wallbar .wbox>div{flex:1 1 auto;display:flex;flex-direction:column;max-width:100%;box-sizing:border-box;}
#oc #wallbar .wbox details.soc{flex:1 1 auto;display:flex;flex-direction:column;}
/* 3D: baaki buttons jaisa ubhaar, chhaya aur text ki parchhai */
#oc #wallbar .wbox>span,#oc #wallbar .wbox details.soc>summary{display:flex;align-items:center;justify-content:center;flex:1 1 auto;box-sizing:border-box;max-width:100%;min-height:46px;text-align:center;
  white-space:normal !important;font-size:15px !important;line-height:1.3;padding:7px 8px !important;border-radius:12px;list-style:none;
  background-image:linear-gradient(180deg,rgba(255,255,255,.38),rgba(0,0,0,.18));
  text-shadow:0 1px 0 rgba(0,0,0,.4),0 2px 3px rgba(0,0,0,.25);
  box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 4px 0 rgba(0,0,0,.38),0 8px 9px rgba(0,0,0,.28);}
#oc #wallbar .wbox details.soc>summary::-webkit-details-marker{display:none;}
#oc #wallbar .wbox>span b{font-size:16px !important;}
#oc #wallbar .wbox>span:active,#oc #wallbar .wbox details.soc>summary:active{transform:translateY(3px);box-shadow:inset 0 2px 0 rgba(255,255,255,.4),0 1px 0 rgba(0,0,0,.38);}
#oc #wallbar .wbox details.soc>div{margin-top:8px;background:#fff;color:#111;border-radius:10px;border:1px solid #cbd5e1;}
.dk #oc #wallbar .wbox details.soc>div{background:#161b26;color:#e5e7eb;border-color:#475569;}
#oc #tools{display:flex;gap:4px;align-items:center;}
.wrtag{display:none;font-size:9px;font-weight:800;line-height:1.25;white-space:nowrap;background:#fff;border:1px solid currentColor;border-radius:4px;padding:0 3px;margin-top:2px}
html.wr-on .wrtag{display:inline-block}
#oc #tools button{flex:1 1 0;min-width:0;height:34px;margin:0;padding:0 2px;font-size:12px;white-space:nowrap;}
#oc #tools #shgo{flex:1.7 1 0;}
#oc #tools #shtime{flex:2.2 1 0;min-width:0;height:34px;margin:0;padding:2px 4px;box-sizing:border-box;}
/* Full Screen button ka lamba naam chhota dikhe */
#oc #tools #fsbtn{font-size:0;flex:1.5 1 0;}
#oc #tools #fsbtn::after{content:"⛶ Full";font-size:12px;}
#oc:fullscreen #tools #fsbtn::after{content:"✖ Exit";}
#oc:-webkit-full-screen #tools #fsbtn::after{content:"✖ Exit";}
</style>"""


DIV_MENU_HTML = (
    '<span id="dvwrap" style="position:relative;display:inline-block"><button class="zb g" id="dvbtn" title="Diversion formula (EOS / EOR)">🧮 <span id="dvlab">Combined</span> ▾</button>'
    '<div id="dvmenu" style="display:none;position:absolute;right:0;top:100%;margin-top:4px;z-index:99999;background:#111827;border:1px solid #4b5563;border-radius:10px;padding:4px;min-width:170px;box-shadow:0 6px 18px rgba(0,0,0,.45)">'
    '<button class="dvi" data-i="0">Premium</button><button class="dvi" data-i="1">LTP Ratio</button>'
    '<button class="dvi" data-i="2">Delta</button><button class="dvi" data-i="3">Combined</button></div></span>'
    '<style>#dvmenu .dvi{display:block;width:100%;text-align:left;background:transparent;color:#f3f4f6;border:0;border-radius:7px;padding:9px 10px;font-size:13px;font-weight:700;cursor:pointer}'
    '#dvmenu .dvi.on{background:#6d28d9;color:#fff}</style>')


WR_TBL_JS = r"""
<script>
(function(){
  var b = document.getElementById('wrbtn'); if (!b) return;
  b.onclick = function(){
    var on = document.documentElement.classList.toggle('wr-on');
    b.textContent = on ? '\uD83D\uDCCF WR \u2713' : '\uD83D\uDCCF WR';
  };
})();
</script>"""


DIV_MENU_JS = r"""
<script>
(function(){
  var NAMES = ['Premium', 'LTP Ratio', 'Delta', 'Combined'];
  var btn = document.getElementById('dvbtn'), menu = document.getElementById('dvmenu'), lab = document.getElementById('dvlab');
  if (!btn || !menu) return;
  function setLab(i){
    i = (i >= 0 && i < 4) ? i : 3;
    if (lab) lab.textContent = NAMES[i];
    menu.querySelectorAll('.dvi').forEach(function(b){ b.className = 'dvi' + (+b.getAttribute('data-i') === i ? ' on' : ''); });
  }
  function bridge(val){
    try {
      var P = window.parent, d = P.document, inp = d.querySelector('input[aria-label="shift_bridge"]');
      if (!inp) { alert('Formula abhi nahi badla. Page ek baar refresh karke dobara try karein.'); return; }
      var setter = Object.getOwnPropertyDescriptor(P.HTMLInputElement.prototype, 'value').set;
      inp.focus(); setter.call(inp, val);
      inp.dispatchEvent(new Event('input', {bubbles: true}));
      inp.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
      inp.dispatchEvent(new KeyboardEvent('keypress', {key: 'Enter', code: 'Enter', keyCode: 13, charCode: 13, which: 13, bubbles: true}));
      inp.blur();
    } catch(e) { alert('Formula abhi nahi badla. Page ek baar refresh karke dobara try karein.'); }
  }
  btn.onclick = function(e){ e.stopPropagation(); menu.style.display = menu.style.display === 'block' ? 'none' : 'block'; };
  document.addEventListener('click', function(){ menu.style.display = 'none'; });
  menu.querySelectorAll('.dvi').forEach(function(b){
    b.onclick = function(e){ e.stopPropagation(); var i = +b.getAttribute('data-i'); setLab(i); menu.style.display = 'none'; bridge('div|' + i + '|' + Date.now()); };
  });
  var w = 0, t = setInterval(function(){
    if (window.__update && !window.__update.__dv) {
      var o = window.__update;
      window.__update = function(p){ try { if (p && p.div !== undefined && p.div !== null) setLab(+p.div); } catch(e) {} return o.apply(this, arguments); };
      window.__update.__dv = 1; clearInterval(t);
    }
    if (++w > 100) clearInterval(t);
  }, 100);
})();
</script>"""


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
    raw = json.dumps(payload, default=float)          # ek hi baar (pehle bada data do baar banta tha)
    ver = hashlib.md5(raw.encode()).hexdigest()
    body = ('{"v": "' + ver + '", ' + raw[1:]).replace("</", "<\\/")
    return PUSH_TEMPLATE.replace("__CID__", cid).replace("__PAYLOAD__", body)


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


FS_JS = """
<script>
  var oc = document.getElementById('oc'), btn = document.getElementById('fsbtn');
  document.addEventListener('click', function(e){          // Shifting badge dabane par poori kahani
    var b = e.target.closest ? e.target.closest('[data-story]') : null;
    var pop = document.getElementById('shstory');
    if (pop) pop.remove();
    if (!b) return;
    pop = document.createElement('div'); pop.id = 'shstory';
    pop.textContent = '✖  (band karne ke liye kahin bhi dabayein)\\n\\n' + b.getAttribute('data-story');
    pop.style.cssText = 'position:fixed;left:5%;right:5%;top:25%;z-index:99999;background:#fff;color:#111;border:2px solid #1e293b;border-radius:14px;padding:12px;font:700 13px sans-serif;white-space:pre-wrap;box-shadow:0 8px 30px rgba(0,0,0,.35)';
    oc.appendChild(pop);
  });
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
var XB = {liq: 'zliq', cz: 'zcz', mg: 'zmg', pb: 'zpb', gx: 'zgx', vr: 'zvr', pc: 'zpc', pg: 'zpg', sw: 'zsw', lc: 'zlc'};                 // alag view wale button
function isX(m){ return XB.hasOwnProperty(m); }
var wantX = null;
try { var o3 = JSON.parse(window.name || '{}') || {}; if (isX(o3.xv) && ['liq', 'm1', 'm2', 'cz', 'mg', 'gx', 'vr', 'pg'].indexOf(o3.xv) < 0) wantX = o3.xv; } catch(e) {}
var smcOn = false;
var labOn = false;
var wrOn = false;                                                  // 📏 WR button (Weekly Range lines)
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
  var clean = (zonesOff || wrOn) && MODE === 'price';           // Price ka ✓ hataya: zone chart se hat jate hain
  var ZS0 = clean ? [] : poiOn ? D.zones.filter(function(z){ return z.short !== 'OB' && !z.vo; }) : D.zones;   // POI on: OB aur sirf-Volume wale zone chhup jate hain
  var ZS = smcOn ? ZS0 : ZS0.filter(function(z){ return ['PREM','DISC'].indexOf(z.short) < 0; });
  var LN = (smcOn || TF >= 60) ? D.lines : D.lines.filter(function(l){ return l.dash !== '4 3'; });
  if (lvOn === false) LN = LN.filter(function(l){ return !LVRE.test(l.lab); });
  if (!wrOn) LN = LN.filter(function(l){ return l.lab.indexOf('WR ') !== 0; });
  else LN = LN.filter(function(l){ return l.lab.indexOf('SPOT') === 0 || l.lab.indexOf('WR ') === 0; });   // 📏 WR chalu: sirf WR lines (aur SPOT) dikhen
  if (clean) LN = LN.filter(function(l){ return l.lab.indexOf('SPOT') === 0 || /^EO[SR]/.test(l.lab) || l.lab.indexOf('WR ') === 0 || (lvOn !== false && (LVRE.test(l.lab) || l.lab.indexOf('MP ') === 0)); });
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
    return {l: l, y: y, t: arrow + ((LVRE.test(l.lab) || /PCR|^MP |^OI MID|^EO[SR]|^WR /.test(l.lab)) ? l.lab : pfmt(l.val))};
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
var zwr = document.getElementById('zwr');
function setWr(v){ wrOn = !!v; if (zwr) zwr.textContent = wrOn ? '\uD83D\uDCCF WR \u2713' : '\uD83D\uDCCF WR'; }
if (zwr) zwr.addEventListener('click', function(){            // WR chalu: baaki sab (zone, LTP, Sandwich ...) band, sirf WR dikhe
  var on = !wrOn;
  if (on) { zonesOff = false; if (MODE !== 'price') switchMode('price'); }
  setWr(on); markModeBtns(); draw();
});
var MB = {mP:'price', mO:'oi', mV:'vol', mB:'ob'};
Object.keys(MB).forEach(function(id){ var e = document.getElementById(id); if (e) e.addEventListener('click', function(){
  var m = MB[id];
  setWr(false);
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
    setWr(false);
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


def _int_tv(ltp, strike, spot, is_call):
    """(INT, TV) label pair: INT = intrinsic, TV = LTP - INT (negative ho to '—')."""
    intr = max(float(spot) - float(strike), 0.0) if is_call else max(float(strike) - float(spot), 0.0)
    tv = float(ltp) - intr
    return [f"INT {intr:.0f}", f"TV {tv:.0f}" if tv >= 0 else "TV —"]


def resample_candles(c, minutes):
    if minutes <= 1 or c.empty:
        return c
    o = (c.set_index("time")
          .resample(f"{minutes}min")
          .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
          .dropna().reset_index())
    return o


# ---------------- Candles (price chart ke liye) ----------------
EMPTY_ANA = {"hist": True, "zone_sets": {"vol": {"supply": [], "demand": []}, "oi": {"supply": [], "demand": []}},
             "liq": [], "max_pain": None, "zone_width": 15, "step": 50}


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


def pdf_sr_tag(r):
    """Support / Resistance wali strike par: [Vol/OI], aur level mazboot ho to Strong."""
    return ""      # [Vol] / [OI] aur "· Strong" ab strike par nahi dikhte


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


SHOW_COA_BOX = False   # True karo to COA 1.0 ka poora box (Magical Lines, Trade plan, rules) phir dikhega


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


def soc_classify(sup, res, base_sup, base_res, ss, rs, sup_full, res_full):
    """ss / rs: "S" Strong, "T" WTT (upar), "B" WTB (neeche). *_full: level par Volume aur OI dono 75%+.
    Wapas (disha, ghanta): disha +1 Bullish, -1 Bearish, 0 SOC nahi; ghanta None = ulte sanket."""
    lean = {"S": 0, "T": 1, "B": -1}
    mv_s, mv_r = (sup > base_sup) - (sup < base_sup), (res > base_res) - (res < base_res)
    sig = {v for v in (mv_s, mv_r, lean[ss], lean[rs]) if v}
    if not sig:
        return 0, 0
    if len(sig) > 1:                     # ek taraf upar, doosri taraf neeche
        return 0, None
    d = sig.pop()
    if mv_s == d and mv_r == d and sup_full and res_full:
        return d, 3
    main, other = (mv_s, mv_r == d or lean[rs] == d) if d > 0 else (mv_r, mv_s == d or lean[ss] == d)
    return d, (2 if main == d and other else 1)


SOC_GUIDE = (
    "<b>Bullish SOC (तेज़ी)</b><br>"
    "1 घंटा: कोई एक स्तर ऊपर शिफ्ट / WTT। हल्का दबाव।<br>"
    "2 घंटा: सपोर्ट ऊपर शिफ्ट हो चुका और रेजिस्टेंस भी WTT।<br>"
    "3 घंटा: दोनों ऊपर शिफ्ट, नए स्तर पर Volume और OI मज़बूत।<br>"
    "<b>Bearish SOC (मंदी)</b><br>"
    "1 घंटा: कोई एक स्तर नीचे शिफ्ट / WTB। हल्का दबाव।<br>"
    "2 घंटा: रेजिस्टेंस नीचे शिफ्ट हो चुका और सपोर्ट भी WTB।<br>"
    "3 घंटा: दोनों नीचे शिफ्ट, Volume और OI नीचे हावी।<br>"
    "<b>ट्रेड से पहले</b><br>"
    "☐ WTT / WTB SOC साफ़ बना है?<br>☐ 1, 2 या 3 घंटे में से कौन सा?<br>"
    "☐ Volume और OI एक ही दिशा में?<br>☐ Stop-Loss और Risk-Reward तय?<br>"
    "<i>केवल शैक्षिक उद्देश्य के लिए।</i>"
)


def _iv_txt(v):
    try:
        f_ = float(v)
        return "—" if f_ != f_ else f"{iv_pct(f_):.1f}"
    except Exception:
        return "—"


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


def _ist_now():
    return ist_now()                       # ek hi jagah (upar wala ist_now) se India ka samay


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


PV_KEEP_DAYS = 15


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


def ltp_chart_zones(df, spot):
    """🧮 LTP chart view: LTP Calculator ke niyam (pdf_sr_side) se Support / Resistance, peela box (doosra, 75%+), Vol-max aur OI-max, status."""
    spot = float(spot)
    f0 = lambda v: f"{v:,.0f}"
    stn = {"S": "Strong", "T": "WTT ⬆", "B": "WTB ⬇"}
    tv = table_view(df, spot)
    atm = float(df.iloc[(df["Strike"].astype(float) - spot).abs().argmin()]["Strike"])
    step = float(pd.Series(sorted(df["Strike"].astype(float).unique())).diff().dropna().min() or 50.0)
    pad = step * 0.12
    zs, lv = [], {}
    for sup, sd, col, nm in ((True, "supply", "#e11d48", "RESISTANCE"), (False, "demand", "#059669", "SUPPORT")):
        r = pdf_sr_side(tv, spot, atm, float("inf"), sd)
        if not r:
            continue
        lv[sup] = r["k"]
        zs.append({"name": "LTP " + nm, "sup": sup, "full": (r["k"] - pad, r["k"] + pad), "color": col, "alpha": 0.45,
                   "lab": f"🧮 {nm} {f0(r['k'])} · {r['basis']} · {stn.get(r['status'], '')} ({r['ypct']:.0f}%)"})
        if r.get("y") is not None:
            zs.append({"name": "LTP पीला", "sup": sup, "full": (r["y"] - pad, r["y"] + pad), "color": "#f59e0b", "alpha": 0.40,
                       "lab": f"🧮 पीला box {f0(r['y'])} · {r['ypct']:.0f}%"})
        for key, lab in (("Vol", "Volume"), ("OI", "OI")):
            kt = r["cols"][key]["top"]
            if kt != r["k"] and kt != r.get("y"):
                zs.append({"name": "LTP " + lab, "sup": sup, "full": (kt - pad * 0.8, kt + pad * 0.8), "color": ("#7c3aed" if key == "Vol" else "#0891b2"), "alpha": 0.25,
                           "lab": f"🧮 {lab}-max {f0(kt)}"})
    title = "🧮 LTP CALCULATOR"
    return zs, title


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
    sw = np.lib.stride_tricks.sliding_window_view                 # loop ki jagah ek saath
    ext = sw((h if up else l)[1:], td)
    a = (ext.max(axis=1) if up else ext.min(axis=1)) / c[:-td] - 1
    b_ = c[td:] / c[:-td] - 1
    hit, end = (a >= dist, b_ >= dist) if up else (a <= dist, b_ <= dist)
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


def veer_lines(df, spot):
    """Veer Level (chart par): POC (top volume) + PCR + Gamma x Volume, 3 mein se kam se kam 2."""
    tv = df["Call Vol"] + df["Put Vol"]
    gv = df["Call Gamma"] * df["Call Vol"] + df["Put Gamma"] * df["Put Vol"] if {"Call Gamma", "Put Gamma"} <= set(df.columns) else tv * 0
    poc = set(df.loc[tv[tv > 0].nlargest(2).index, "Strike"])
    top = set(df.loc[gv[gv > 0].nlargest(3).index, "Strike"])
    out = []
    for k, coi, poi in zip(df["Strike"], df["Call OI"], df["Put OI"]):
        sup = k < spot
        pcr = poi / coi if coi > 0 else 0
        n = (k in poc) + (k in top) + ((pcr >= 1.5) if sup else (0 < pcr <= 0.67))
        if n >= 2:
            out.append({"lab": f'{"Very STR" if n == 3 else "STR"} {"S" if sup else "R"}', "val": float(k),
                        "color": "#15803d" if sup else "#b91c1c", "dash": "" if n == 3 else "8 4"})
    return out


WR_ACC = {1: "60-70%", 2: "70-90%", 3: "90%+"}


def wr_levels(d):
    """Rule: W = Call 1st OTM LTP + Put 1st OTM LTP. Resistance Ln = close + n*W, Support Ln = close - n*W (n = 1, 2, 3)."""
    w = float(d["call"]) + float(d["put"])
    c = float(d["close"])
    return [(f"R-L{n}", c + n * w, n) for n in (1, 2, 3)] + [(f"S-L{n}", c - n * w, n) for n in (1, 2, 3)]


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


FEED_NIFTY_KEY = "NSE_INDEX|Nifty 50"


def snap_ago(hist, now, secs):
    """`secs` pehle ka snapshot. Utna purana data na ho (ya beech mein bada gap ho) to None."""
    for h in reversed(hist):
        if now - h["t"] >= secs:
            return h if now - h["t"] <= secs + 90 else None
    return None


def volume_between(a, b):
    """Do snapshot ke beech trade hua volume (sirf dono mein maujood strikes)."""
    return sum(max(b["d"][k][2] - a["d"][k][2], 0) + max(b["d"][k][3] - a["d"][k][3], 0) for k in a["d"] if k in b["d"])


def market_open():
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    return now.weekday() < 5 and dt_time(9, 15) <= now.time() <= dt_time(15, 35)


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


# ---------------- Sandwich: spot kin deewaron ke beech hai (naya, chhota panel) ----------------
def _side_ladder(d, spot, side, steps=10):
    """Spot se bahar ki taraf `steps` strike dekho (res = upar Call OI, sup = neeche Put OI).
    near = pehli 60%+ deewar, nxt = uske baad agli 60%+ deewar, big = sabse badi, thin = spot se big tak ke patle (<40%) strike."""
    col = "Call OI" if side == "res" else "Put OI"
    k = d["Strike"].astype(float).values
    v = d[col].astype(float).values
    order = np.argsort(k) if side == "res" else np.argsort(-k)
    idx = [int(i) for i in order if (k[i] > spot if side == "res" else k[i] <= spot)][:steps]
    if not idx or max(v[i] for i in idx) <= 0:
        return None
    top = max(v[i] for i in idx)
    walls = [i for i in idx if v[i] >= 0.6 * top]
    big = max(idx, key=lambda i: v[i])
    near = walls[0]
    nxt = walls[1] if len(walls) > 1 else None
    thin = [fs(k[i]) for i in idx[: idx.index(big) + 1] if v[i] < 0.4 * top]
    return {"near": (float(k[near]), float(v[near])), "nxt": (float(k[nxt]), float(v[nxt])) if nxt is not None else None,
            "big": (float(k[big]), float(v[big])), "thin": thin, "col": col}


def sandwich_view(df, spot, hist=None, now=None, secs=300):
    """Option chain se: spot ke neeche/upar ka PCR, OI ka kendra, sabse paas ki deewarein aur unmein (live) OI badlav."""
    d = df.sort_values("Strike").reset_index(drop=True)
    k = d["Strike"].astype(float).values
    c, p = d["Call OI"].astype(float).values, d["Put OI"].astype(float).values
    if c.sum() <= 0 or p.sum() <= 0:
        return None
    lo, hi = k <= spot, k > spot
    ratio = lambda a, b: float(a) / float(b) if float(b) > 0 else 0.0
    out = {"pcr_below": ratio(p[lo].sum(), c[lo].sum()), "pcr_above": ratio(p[hi].sum(), c[hi].sum()),
           "wc": float((k * c).sum() / c.sum()), "wp": float((k * p).sum() / p.sum())}
    out["mid"] = (out["wc"] + out["wp"]) / 2
    res, sup = _side_ladder(d, spot, "res"), _side_ladder(d, spot, "sup")
    out["res"], out["sup"], out["mins"] = res, sup, None
    base = snap_ago(hist, now, secs) if (hist and now) else None
    if base:                                                   # pichhle `secs` second mein OI kitna badla
        out["mins"] = max(1, int(round((now - base["t"]) / 60)))
        for ld, i in ((res, 0), (sup, 1)):
            if ld:
                old = base["d"].get(ld["near"][0])
                ld["chg"] = (ld["near"][1] - old[i]) if old else None
    if res and sup and res["near"][0] > sup["near"][0]:
        out["pos"] = max(0.0, min(100.0, (spot - sup["near"][0]) / (res["near"][0] - sup["near"][0]) * 100))
        out["span"] = res["near"][0] - sup["near"][0]
    else:
        out["pos"] = out["span"] = None
    if out["pcr_below"] >= 1.5 and 0 < out["pcr_above"] <= 0.67:
        out["verdict"] = "नीचे Put का फ़र्श और ऊपर Call की छत: रेंज बनी है"
    elif out["pcr_below"] >= 1.5:
        out["verdict"] = "नीचे Put का फ़र्श मज़बूत, ऊपर की छत हल्की"
    elif 0 < out["pcr_above"] <= 0.67:
        out["verdict"] = "ऊपर Call की छत भारी, नीचे का फ़र्श हल्का"
    else:
        out["verdict"] = "दोनों तरफ़ का दबाव साफ़ नहीं"
    return out


def sandwich_zone_items(ana, existing=()):
    """Sandwich ki deewarein chart par patti (zone) ke roop mein. Jis strike par pehle se usi taraf ka zone hai, wahan nayi patti nahi
    judti (do labels takrayenge). Patle strike (tez chaal ka raasta) halke slate rang mein."""
    sv = (ana or {}).get("sandwich")
    if not sv:
        return []
    w = float((ana or {}).get("zone_width") or 15)
    _l = lambda x: f"{x / 1e5:,.1f}L"
    items = []

    def covered(k, side):
        return any(i["key"] == side and i["lo"] - 1e-6 <= k <= i["hi"] + 1e-6 for i in list(existing) + items)

    def add(k, side, color, alpha, text, short):
        items.append({"label": text, "main": text, "sec": "", "seccol": "", "short": short, "secK": None, "secT": "", "shortp": text,
                      "lo": float(k) - w / 2, "hi": float(k) + w / 2, "color": color, "alpha": alpha, "level": fs(k), "key": side,
                      "single": True, "broke": False, "pct": 0.0, "volonly": False})

    for ld, side, col, nm in ((sv.get("res"), "supply", "#dc2626", "Sandwich R"), (sv.get("sup"), "demand", "#16a34a", "Sandwich S")):
        if not ld:
            continue
        k0, o0 = ld["near"]
        x = ld.get("chg")
        tag = "" if not x else (" ▲" if x > 0 else " ▼")
        if not covered(k0, side):
            add(k0, side, col, 0.16, f"{nm} {fs(k0)} · {_l(o0)}{tag}", "SW")
        kb, ob = ld["big"]
        if kb != k0 and not covered(kb, side):
            add(kb, side, col, 0.08, f"बड़ी {fs(kb)} · {_l(ob)}", "SW")
        for t in ld["thin"][:2]:
            add(t, side, "#6b7280", 0.10, f"पतला {t}", "SWT")
    return items


def sandwich_html(sv, spot, ana):
    """Sandwich panel ka HTML. CSS grid auto-fit: phone par 2 kaarD, bade screen par 4 (st.columns phone par seedha ek ke neeche ek ho jaata hai)."""
    G, R = "#15803d", "#b91c1c"
    _l = lambda x: f"{x / 1e5:,.1f}L"           # OI lakh mein (aapki table ke 'OI (L)' jaisa)

    def _card(lbl, val, sub=""):
        return ("<div style='border:1px solid rgba(128,128,128,.25);border-radius:8px;padding:6px 10px'>"
                f"<div style='font-size:12px;opacity:.7'>{lbl}</div>"
                f"<div style='font-size:20px;font-weight:600'>{val}</div>"
                + (f"<div style='font-size:11px;opacity:.7'>{sub}</div>" if sub else "") + "</div>")

    cards = [_card("PCR spot से नीचे", f"{sv['pcr_below']:.2f}"),
             _card("PCR spot से ऊपर", f"{sv['pcr_above']:.2f}"),
             _card("OI केंद्र (बीच)", f"{sv['mid']:,.0f}", f"Put {sv['wp']:,.0f} · Call {sv['wc']:,.0f}")]
    try:
        mp = float(str((ana or {}).get("max_pain")).replace(",", ""))
        cards.append(_card("Max pain", f"{mp:,.0f}", f"spot से {spot - mp:+,.0f}"))
    except Exception:
        pass

    def _line(icon, name, ld):
        if not ld:
            return ""
        k0, o0 = ld["near"]
        s = f"{icon} <b>{name} {fs(k0)}</b> ({_l(o0)})"
        x = ld.get("chg")
        if x is not None and sv["mins"]:
            if abs(x) < 0.005 * max(o0, 1):
                s += f"<br>{sv['mins']} मिनट में स्थिर"
            else:
                strong = x > 0                                   # OI badhe = deewar mazboot, ghate = kamzor (dono taraf)
                s += (f"<br>{sv['mins']} मिनट में <b style='color:{G if strong else R}'>"
                      f"{'+' if x > 0 else '−'}{_l(abs(x))} {'▲' if x > 0 else '▼'} {'मज़बूत' if strong else 'कमज़ोर'}</b>")
        nx = []
        if ld["nxt"]:
            nx.append(f"अगली {fs(ld['nxt'][0])} ({_l(ld['nxt'][1])})")
        if ld["big"][0] != k0:
            nx.append(f"सबसे बड़ी {fs(ld['big'][0])} ({_l(ld['big'][1])})")
        if nx:
            s += "<br>" + " → ".join(nx)
        if ld["thin"]:
            s += f"<br>पतला रास्ता: {', '.join(str(t) for t in ld['thin'])}"
        return ("<div style='border:1px solid rgba(128,128,128,.25);border-radius:8px;padding:6px 10px;"
                f"margin-top:6px;font-size:13px;line-height:1.6'>{s}</div>")

    pos = "" if sv["pos"] is None else f" · spot रेंज ({sv['span']:,.0f} अंक) में {sv['pos']:.0f}% पर"
    return ("<div style='margin:4px 0 8px'>"
            "<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px'>" + "".join(cards) + "</div>"
            + _line("🔴", "रेजिस्टेंस", sv["res"]) + _line("🟢", "सपोर्ट", sv["sup"])
            + f"<div style='font-size:12px;opacity:.75;margin-top:6px'>🥪 {sv['verdict']}{pos}</div></div>")


# ---------------- AI Analysis (OpenRouter, free model) ----------------
# Secrets mein OPENROUTER_API_KEY daalein (.streamlit/secrets.toml). Model badalna ho to OPENROUTER_MODEL (default: openrouter/free).
# Call sirf 'Analyze' button dabane par jati hai.
AI_API_URL = "https://openrouter.ai/api/v1/chat/completions"


AI_DEFAULT_MODEL = "openrouter/free"  # OpenRouter khud ek free model chun leta hai


AI_CACHE_TTL_SECONDS = 600  # 10 minute: same data par dobara call nahi jayegi


AI_REQUEST_TIMEOUT = 60


AI_SYSTEM_PROMPT = (
    "You are an options-market analyst assistant for Indian index and stock "
    "options. You are given a summary of option chain data. Write a SHORT "
    "analysis in simple Hinglish (Hindi in Roman letters mixed with common "
    "English trading terms). Use ONLY the numbers given; never invent levels "
    "or data. Format exactly:\n"
    "Bias: Bullish / Bearish / Sideways (ek line mein kaaran)\n"
    "Support: ...\n"
    "Resistance: ...\n"
    "Jhukaav: Buy-side / Sell-side / Wait - sirf ek, saath mein ek SHART "
    "(jaise 'agar <given level> ke upar tike to'). Yeh sirf ek sanket hai, order nahi.\n"
    "COA se mel: summary ke 'coa_badge' se Jhukaav ko milao - 'Mel khata hai' / "
    "'Mel nahi khata' (ek line mein kaaran). Agar coa_badge nahi hai to likho 'COA data nahi'. "
    "Agar Jhukaav aur COA alag hon to Wait ko tarjeeh do.\n"
    "Dhyaan rakhne wali baat: ... (1-2 points)\n"
    "Max 150 words. Strike/level sirf wahi lo jo summary mein diye hain. "
    "Kabhi guarantee ya pakka munafa mat batao. Data kam ya mixed ho to Wait likho."
)


class AIAnalysisError(Exception):
    """Saaf message wali error jo UI mein dikhayi jayegi."""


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


def _struct_filter(lines, sw_on, bos_on):
    out = []
    for l_ in lines:
        is_sw = l_["lab"].startswith(("SH", "SL"))
        if (is_sw and sw_on) or ((not is_sw) and bos_on):
            out.append(l_)
    return out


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
