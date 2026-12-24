"""
EGX Whale Hunter — نظام التصميم (V11.5)
وضعين: داكن (Terminal) وفاتح (Fintech). كل الألوان tokens في مكان واحد،
والـ CSS والشارتات بيقروا منها، فأي تعديل في لون بيتطبق على البرنامج كله.
"""
import copy

PALETTES = {
    "dark": {  # Luxury Terminal: أسود مزرقّ عميق + ذهبي شامبين، أرقام mono
        "bg": "#05070D", "bg2": "#090D16", "surface": "#0C1220", "surface2": "#111A2E",
        "border": "#1E2A44", "border2": "#2E405F", "text": "#F2F5FB", "muted": "#9AA9C4",
        "accent": "#E3B341", "accent2": "#F6D57A", "on_accent": "#1A1405",
        "up": "#34D399", "down": "#FB7185", "gold": "#E3B341",
        "up_bg": "rgba(52,211,153,.12)", "down_bg": "rgba(251,113,133,.12)", "gold_bg": "rgba(227,179,65,.14)",
        "glow": "rgba(227,179,65,.18)", "grid": "rgba(148,163,184,.05)",
        "shadow": "0 18px 42px rgba(0,0,0,.5)", "plotly_base": "plotly_dark",
    },
    "light": {  # Porcelain Private: بورسلين بارد + كحلي ملكي + برونزي
        "bg": "#EEF1F6", "bg2": "#E4EAF3", "surface": "#FFFFFF", "surface2": "#F7F9FC",
        "border": "#D9E1EE", "border2": "#B9C4D8", "text": "#0A1322", "muted": "#52637C",
        "accent": "#1E3A8A", "accent2": "#B45309", "on_accent": "#FFFFFF",
        "up": "#047857", "down": "#DC2626", "gold": "#B45309",
        "up_bg": "#ECFDF5", "down_bg": "#FEF2F2", "gold_bg": "#FFFBEB",
        "glow": "rgba(30,58,138,.12)", "grid": "rgba(15,23,42,.035)",
        "shadow": "0 12px 32px rgba(10,19,34,.09)", "plotly_base": "plotly_white",
    },
}

FONT_URL = "https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&family=IBM+Plex+Mono:wght@500;600;700&display=swap"


def palette(mode: str) -> dict:
    return PALETTES["dark" if mode == "dark" else "light"]


def build_css(mode: str) -> str:
    p = palette(mode)
    v = "\n".join(f"  --{k.replace('_', '-')}: {val};" for k, val in p.items() if k != "plotly_base")
    dark = mode == "dark"
    grid_bg = (f"linear-gradient(var(--grid) 1px, transparent 1px) 0 0/28px 28px, "
               f"linear-gradient(90deg, var(--grid) 1px, transparent 1px) 0 0/28px 28px, ") if dark else ""
    return f"""
<style>
@import url('{FONT_URL}');
:root {{
{v}
  --radius: 18px; --mono: 'IBM Plex Mono', 'Cairo', ui-monospace, monospace;
}}
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, select {{ font-family: 'Cairo', sans-serif !important; }}

/* ---------- الخلفية ---------- */
.stApp, [data-testid="stAppViewContainer"] {{
  background:
    radial-gradient(1200px 560px at 100% -10%, var(--glow), transparent 62%),
    radial-gradient(900px 520px at -10% 10%, {"rgba(227,179,65,.07)" if dark else "rgba(180,83,9,.06)"}, transparent 55%),
    radial-gradient(1000px 700px at 50% 115%, {"rgba(30,58,138,.10)" if dark else "rgba(30,58,138,.05)"}, transparent 60%),
    {grid_bg}var(--bg) !important;
  color: var(--text) !important;
}}
[data-testid="stHeader"] {{ background: transparent !important; }}
.block-container {{ direction: rtl; text-align: right; padding-top: 1.4rem; padding-bottom: 3.5rem; max-width: 1560px; line-height: 1.7; }}
h1 {{ font-size: 34px !important; font-weight: 900 !important; line-height: 1.3; }}
h2 {{ font-size: 26px !important; font-weight: 800 !important; line-height: 1.35; }}
.stApp p, .stApp li, .stApp span, .stApp label, .stMarkdown, h1, h2, h3, h4, h5, h6 {{ color: var(--text); }}
h1, h2, h3, h4, h5 {{ text-wrap: balance; }}
h3, h4, h5 {{ font-weight: 800 !important; letter-spacing: .2px; margin-top: 1.1rem; margin-bottom: .45rem; }}
input, textarea {{ caret-color: var(--accent); }}
:focus-visible {{ outline: 2px solid var(--accent) !important; outline-offset: 2px !important; border-radius: 8px; }}
[data-testid="stCaptionContainer"], .stCaption, small {{ color: var(--muted) !important; }}
hr {{ border-color: var(--border) !important; }}
::selection {{ background: var(--accent); color: var(--on-accent); }}
::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-thumb {{ background: var(--border2); border-radius: 10px; border: 2px solid var(--bg); }}
::-webkit-scrollbar-thumb:hover {{ background: var(--muted); }}
::-webkit-scrollbar-track {{ background: transparent; }}

/* ---------- الهيدر ---------- */
.hero-banner {{
  position: relative; overflow: hidden;
  background: linear-gradient(135deg, var(--surface) 0%, var(--surface2) 58%, var(--bg2) 100%);
  border: 1px solid var(--border2); border-radius: 20px; padding: 26px 30px; margin-bottom: 16px;
  box-shadow: var(--shadow), 0 0 0 1px var(--gold-bg); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px;
}}
.hero-banner::before {{
  content: ""; position: absolute; inset: 0 0 auto 0; height: 2px;
  background: linear-gradient(90deg, transparent, var(--accent), var(--accent2), transparent);
}}
.hero-banner::after {{
  content: ""; position: absolute; inset-inline-end: -60px; top: -80px; width: 280px; height: 280px; border-radius: 50%;
  background: radial-gradient(circle, var(--glow), transparent 65%); pointer-events: none;
}}
.hero-title {{ font-size: 34px; font-weight: 900; color: var(--text); letter-spacing: .2px; line-height: 1.3; }}
.hero-accent {{ color: var(--accent); font-weight: 900; }}
.hero-ver {{ font-family: var(--mono); font-size: 12px; font-weight: 700; color: var(--gold); background: var(--gold-bg); border: 1px solid var(--gold); border-radius: 999px; padding: 3px 12px; vertical-align: middle; margin-right: 8px; }}
.hero-sub {{ font-size: 14.5px; color: var(--muted); margin-top: 6px; line-height: 1.7; }}
.session-pill {{
  display: inline-flex; align-items: center; gap: 9px; background: var(--surface2);
  border: 1px solid var(--gold); color: var(--text); padding: 10px 20px; border-radius: 999px; font-weight: 800; font-size: 14px;
  box-shadow: 0 8px 22px var(--glow);
}}
.session-pill::before {{ content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--up); box-shadow: 0 0 0 0 var(--up); animation: pulse 1.8s infinite; }}
@keyframes pulse {{ 0% {{ box-shadow: 0 0 0 0 rgba(52,211,153,.55); }} 70% {{ box-shadow: 0 0 0 9px rgba(52,211,153,0); }} 100% {{ box-shadow: 0 0 0 0 rgba(52,211,153,0); }} }}

/* ---------- شريط الأسعار ---------- */
.ticker {{ direction: ltr; overflow: hidden; border: 1px solid var(--border2); background: linear-gradient(90deg, var(--surface), var(--surface2), var(--surface)); border-radius: 14px; margin-bottom: 16px; mask-image: linear-gradient(90deg, transparent, #000 6%, #000 94%, transparent); box-shadow: var(--shadow); }}
.ticker-track {{ display: inline-flex; gap: 32px; padding: 12px 0; white-space: nowrap; animation: marquee 60s linear infinite; direction: ltr; }}
.ticker:hover .ticker-track {{ animation-play-state: paused; }}
.tk {{ font-family: var(--mono); font-size: 13px; color: var(--muted); }}
.tk b {{ color: var(--text); margin-right: 6px; font-weight: 700; }}
@keyframes marquee {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-50%); }} }}
@media (prefers-reduced-motion: reduce) {{ .ticker-track, .session-pill::before, .alert-box-success, .alert-box-warn, .alert-box-danger {{ animation: none; }} .kpi-card, .top-card, .stButton > button, .stDownloadButton > button {{ transition: none; }} .kpi-card:hover, .top-card:hover {{ transform: none; }} }}

/* ---------- التبويبات ---------- */
.stTabs [data-baseweb="tab-list"], .stTabs [role="tablist"] {{
  gap: 6px; background: linear-gradient(180deg, var(--surface), var(--surface2)); padding: 8px; border-radius: 18px; border: 1px solid var(--border2);
  flex-wrap: wrap; box-shadow: var(--shadow);
}}
.stTabs [data-baseweb="tab"], .stTabs [data-testid="stTab"] {{
  height: 44px; background: transparent; border-radius: 12px; color: var(--muted) !important;
  font-weight: 700; font-size: 15px; padding: 0 16px; border: 1px solid transparent !important; box-shadow: none; transition: all .18s ease;
}}
.stTabs [data-testid="stTab"]::after, .stTabs [data-testid="stTab"]::before {{ display: none !important; }}
.stTabs > div:first-child {{ border: none !important; box-shadow: none !important; }}
.stTabs [data-baseweb="tab"] p, .stTabs [data-testid="stTab"] p {{ color: inherit !important; }}
.stTabs [data-baseweb="tab"]:hover, .stTabs [data-testid="stTab"]:hover {{ background: var(--surface2); color: var(--text) !important; border-color: var(--border); }}
.stTabs [aria-selected="true"], .stTabs [data-testid="stTab"][data-selected="true"] {{
  background: linear-gradient(135deg, var(--accent), var(--accent2)) !important; color: var(--on-accent) !important;
  border-color: transparent !important; box-shadow: 0 10px 24px var(--glow) !important; font-weight: 800;
}}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

/* ---------- البطاقات ---------- */
.kpi-card {{
  position: relative; overflow: hidden; background: linear-gradient(180deg, var(--surface), var(--surface2)); border: 1px solid var(--border2);
  border-radius: var(--radius); padding: 20px 18px 18px; text-align: center;
  transition: border-color .18s ease, box-shadow .18s ease;
}}
.kpi-card::before {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 1px; background: linear-gradient(90deg, transparent, var(--accent), transparent); opacity: .8; }}
.kpi-card:hover {{ border-color: var(--accent); box-shadow: 0 14px 32px var(--glow); }}
.kpi-label {{ font-size: 13px; color: var(--muted); margin-bottom: 8px; font-weight: 700; letter-spacing: .3px; }}
.kpi-val {{ font-family: var(--mono); font-size: 27px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; line-height: 1.25; }}
.pro-card {{
  background: linear-gradient(180deg, var(--surface), var(--surface2)); border: 1px solid var(--border2);
  border-radius: var(--radius); padding: 20px 22px; margin-bottom: 14px; box-shadow: var(--shadow);
}}
.top-card {{
  background: linear-gradient(180deg, var(--surface) 0%, var(--surface2) 100%); border: 1px solid var(--border2);
  border-radius: 18px; padding: 18px; margin-bottom: 12px; box-shadow: var(--shadow); transition: border-color .2s ease, box-shadow .2s ease, transform .2s ease;
}}
.top-card:hover {{ transform: translateY(-3px); border-color: var(--accent); box-shadow: 0 18px 38px var(--glow); }}
.top-card-gold {{ border: 1px solid var(--gold); box-shadow: 0 0 0 1px var(--gold-bg), 0 10px 30px var(--gold-bg); }}
.top-card-strip {{ display: flex; justify-content: space-between; background: var(--bg2); padding: 8px 10px; border-radius: 10px; font-size: 12px; font-family: var(--mono); }}
.stock-header-strip {{
  background: linear-gradient(90deg, var(--surface) 0%, var(--surface2) 65%, var(--bg2) 100%); border: 1px solid var(--gold);
  border-radius: 18px; padding: 18px 24px; margin-bottom: 16px;
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px; box-shadow: var(--shadow), 0 0 0 1px var(--gold-bg);
}}
.news-item {{ background: linear-gradient(180deg, var(--surface), var(--surface2)); border: 1px solid var(--border2); border-radius: 16px; padding: 15px 18px; margin-bottom: 10px; transition: border-color .18s, box-shadow .18s; }}
.news-item:hover {{ border-color: var(--accent); box-shadow: 0 10px 24px var(--glow); }}

/* ---------- الشارات والتنبيهات ---------- */
.badge-bull, .badge-bear, .badge-warn {{ padding: 5px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 800; white-space: nowrap; letter-spacing: .2px; }}
.badge-bull {{ background: var(--up-bg); color: var(--up); border: 1px solid var(--up); }}
.badge-bear {{ background: var(--down-bg); color: var(--down); border: 1px solid var(--down); }}
.badge-warn {{ background: var(--gold-bg); color: var(--gold); border: 1px solid var(--gold); }}
.alert-box-success, .alert-box-warn, .alert-box-danger {{ border-radius: 12px; padding: 12px 16px; margin-bottom: 10px; color: var(--text); animation: fadeIn .35s ease; border: 1px solid var(--border); }}
.alert-box-success {{ background: var(--up-bg); border-color: var(--up); }}
.alert-box-warn {{ background: var(--gold-bg); border-color: var(--gold); }}
.alert-box-danger {{ background: var(--down-bg); border-color: var(--down); }}
@keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: none; }} }}

.txt-green {{ color: var(--up) !important; }} .txt-red {{ color: var(--down) !important; }} .txt-gold {{ color: var(--gold) !important; }}
.txt-cyan {{ color: var(--accent) !important; }} .txt-white {{ color: var(--text) !important; }} .txt-muted {{ color: var(--muted) !important; }}
.num {{ font-family: var(--mono); font-variant-numeric: tabular-nums; }}

/* ---------- عناصر Streamlit ---------- */
div[data-baseweb="input"], div[data-baseweb="base-input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"], input, textarea {{
  background-color: var(--surface) !important; color: var(--text) !important; border-color: var(--border2) !important; border-radius: 12px !important;
}}
div[data-baseweb="input"] input, div[data-baseweb="base-input"], input {{ min-height: 44px; font-size: 15px !important; }}
input::placeholder, textarea::placeholder {{ color: var(--muted) !important; }}
ul[data-baseweb="menu"], div[data-baseweb="popover"] > div {{ background: var(--surface) !important; color: var(--text) !important; }}
button[data-testid="stNumberInputStepDown"], button[data-testid="stNumberInputStepUp"] {{ background: var(--surface2) !important; color: var(--text) !important; }}
label, label p, [data-testid="stWidgetLabel"] p {{ color: var(--text) !important; font-weight: 600 !important; }}
.stButton > button, .stDownloadButton > button, .stLinkButton > a, [data-testid="stFormSubmitButton"] > button {{
  background: linear-gradient(180deg, var(--surface), var(--surface2)) !important; color: var(--text) !important; border: 1px solid var(--border2) !important;
  border-radius: 12px !important; font-weight: 800 !important; font-size: 15px !important; padding: .6rem 1.15rem !important; min-height: 44px;
  transition: all .18s ease; box-shadow: 0 6px 16px rgba(0,0,0,.12);
}}
.stButton > button:hover, .stDownloadButton > button:hover, .stLinkButton > a:hover, [data-testid="stFormSubmitButton"] > button:hover {{
  border-color: var(--accent) !important; color: var(--accent) !important; transform: translateY(-1px); box-shadow: 0 12px 26px var(--glow);
}}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"] {{
  background: linear-gradient(135deg, var(--accent), var(--accent2)) !important; color: var(--on-accent) !important;
  border: none !important; box-shadow: 0 12px 28px var(--glow); letter-spacing: .2px;
}}
.stButton > button[kind="primary"]:hover {{ filter: brightness(1.08); color: var(--on-accent) !important; transform: translateY(-1px); }}
[data-testid="stExpander"] details, [data-testid="stFileUploaderDropzone"], [data-testid="stForm"] {{
  background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: var(--radius) !important;
}}
[data-testid="stExpander"] summary:hover {{ color: var(--accent) !important; }}
[data-testid="stDataFrame"], [data-testid="stDataEditor"], [data-testid="stPlotlyChart"] {{
  border: 1px solid var(--border2); border-radius: 18px; overflow: hidden; background: linear-gradient(180deg, var(--surface), var(--surface2)); box-shadow: var(--shadow);
}}
[data-testid="stPlotlyChart"] {{ padding: 10px; }}
[data-testid="stAlert"] {{ border-radius: 14px !important; }}
[data-testid="stMetricValue"] {{ font-family: var(--mono); font-size: 30px !important; font-weight: 700; font-variant-numeric: tabular-nums; }}
[data-testid="stMetricLabel"] {{ font-weight: 700; }}
[data-testid="stSidebar"] {{ background: var(--surface) !important; border-left: 1px solid var(--border); }}
[data-testid="stSidebarNavLink"] {{ border-radius: 10px; font-weight: 700; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: var(--gold-bg) !important; color: var(--gold) !important; box-shadow: inset 0 0 0 1px var(--gold); }}
@media (max-width: 760px) {{
  .hero-title {{ font-size: 20px; }} .kpi-val {{ font-size: 17px; }} .block-container {{ padding-left: .8rem; padding-right: .8rem; }}
}}
</style>"""


def plotly_template(mode: str):
    """قالب Plotly بخلفية شفافة وألوان النظام."""
    import plotly.io as pio
    p = palette(mode)
    name = f"egx_{mode}"
    if name not in pio.templates:
        t = copy.deepcopy(pio.templates[p["plotly_base"]])
        t.layout.paper_bgcolor = "rgba(0,0,0,0)"
        t.layout.plot_bgcolor = "rgba(0,0,0,0)"
        t.layout.font = dict(family="Cairo, sans-serif", color=p["text"], size=13)
        t.layout.colorway = [p["accent"], p["gold"], p["up"], p["down"], p["accent2"], "#F472B6", "#A3E635"]
        for ax in ("xaxis", "yaxis"):
            getattr(t.layout, ax).gridcolor = p["border"]
            getattr(t.layout, ax).zerolinecolor = p["border2"]
            getattr(t.layout, ax).linecolor = p["border2"]
        t.layout.hoverlabel = dict(bgcolor=p["surface2"], bordercolor=p["border2"], font=dict(color=p["text"], family="IBM Plex Mono, Cairo"))
        t.layout.legend = dict(bgcolor="rgba(0,0,0,0)")
        t.data.candlestick = [dict(increasing=dict(line=dict(color=p["up"]), fillcolor=p["up"]),
                                   decreasing=dict(line=dict(color=p["down"]), fillcolor=p["down"]))]
        pio.templates[name] = t
    return name


def ticker_html(items: list) -> str:
    """items: [(symbol, price, change%)] — بيتكرر مرتين عشان الحركة تبان متصلة."""
    if not items:
        return ""
    cells = "".join(
        f'<span class="tk"><b>{s}</b>{px:,.2f} <span class="{"txt-green" if ch >= 0 else "txt-red"}">{"▲" if ch >= 0 else "▼"} {ch:+.2f}%</span></span>'
        for s, px, ch in items)
    return f'<div class="ticker"><div class="ticker-track">{cells}{cells}</div></div>'
