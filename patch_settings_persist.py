src = "D:/my apps/egx_v11_5/egx_scanner.py"
s = open(src, encoding="utf-8").read()

# 1) Add settings persistence loader after watchlist load block
anchor = 'watchlist = _load_watchlist()\nst.session_state["watchlist"] = watchlist\n'
assert anchor in s
persist = anchor + '''
# ===== Settings persistence (V11.5) =====
SETTINGS_FILE = "settings_cache.json"
_DEFAULTS = {
    "cfg_capital": 100000, "cfg_risk_pct": 1.5, "cfg_min_turnover": 0.5,
    "cfg_fee_pct": 0.175, "cfg_fee_fixed": 3.0, "cfg_min_score": 45,
    "cfg_alert_buf": 2.5, "cfg_only_leaders": False, "cfg_tg_port": True,
    "cfg_tg_whales": False, "cfg_live_auto": False, "profile_name": "",
    "tg_token_val": "", "tg_chat_val": "", "sb_url_val": "", "sb_key_val": "",
    "theme_mode": st.session_state.get("theme_mode", "dark"),
}
def _load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            data = json.load(open(SETTINGS_FILE, encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if k not in st.session_state:
                        st.session_state[k] = v
    except Exception:
        pass
    for k, v in _DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v
def _save_settings():
    data = {}
    for k in _DEFAULTS:
        if k in st.session_state:
            data[k] = st.session_state[k]
    for k in ["tg_token_val", "tg_chat_val", "sb_url_val", "sb_key_val", "theme_mode", "profile_name"]:
        if k in st.session_state:
            data[k] = st.session_state[k]
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
_load_settings()
'''
s = s.replace(anchor, persist, 1)

# 2) Add save button in settings tab (after cfg_alert_buf slider)
old = '        st.session_state["cfg_alert_buf"] = st.slider("🔔 حساسية تنبيه قرب الوقف/الهدف (%):", 0.5, 8.0, alert_buffer_pct, 0.5)'
new = ('        st.session_state["cfg_alert_buf"] = st.slider("🔔 حساسية تنبيه قرب الوقف/الهدف (%):", 0.5, 8.0, alert_buffer_pct, 0.5)\n'
       '        if st.button("💾 حفظ الإعدادات (دائم)", width="stretch"):\n'
       '            _save_settings()\n'
       '            st.success("✅ تم حفظ الإعدادات (لن تُفقد عند Refresh).")\n'
       '            st.rerun()')
assert old in s
s = s.replace(old, new, 1)

# 3) Auto-save on theme toggle? Add _save_settings call in _toggle_theme
old_tog = 'def _toggle_theme():\n    st.session_state["theme_mode"] = "light" if st.session_state.get("theme_mode") == "dark" else "dark"'
new_tog = 'def _toggle_theme():\n    st.session_state["theme_mode"] = "light" if st.session_state.get("theme_mode") == "dark" else "dark"\n    _save_settings()'
assert old_tog in s
s = s.replace(old_tog, new_tog, 1)

open(src, "w", encoding="utf-8").write(s)
print("done")
'''
open("D:/my apps/egx_v11_5/patch_settings_persist.py", "w", encoding="utf-8").write(script)
print("written")
'''
# write clean
script = '''src = "D:/my apps/egx_v11_5/egx_scanner.py"
s = open(src, encoding="utf-8").read()

anchor = 'watchlist = _load_watchlist()\\nst.session_state["watchlist"] = watchlist\\n'
assert anchor in s
persist = anchor + '''
# ===== Settings persistence (V11.5) =====
SETTINGS_FILE = "settings_cache.json"
_DEFAULTS = {
    "cfg_capital": 100000, "cfg_risk_pct": 1.5, "cfg_min_turnover": 0.5,
    "cfg_fee_pct": 0.175, "cfg_fee_fixed": 3.0, "cfg_min_score": 45,
    "cfg_alert_buf": 2.5, "cfg_only_leaders": False, "cfg_tg_port": True,
    "cfg_tg_whales": False, "cfg_live_auto": False, "profile_name": "",
    "tg_token_val": "", "tg_chat_val": "", "sb_url_val": "", "sb_key_val": "",
    "theme_mode": st.session_state.get("theme_mode", "dark"),
}
def _load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            data = json.load(open(SETTINGS_FILE, encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if k not in st.session_state:
                        st.session_state[k] = v
    except Exception:
        pass
    for k, v in _DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v
def _save_settings():
    data = {}
    for k in _DEFAULTS:
        if k in st.session_state:
            data[k] = st.session_state[k]
    for k in ["tg_token_val", "tg_chat_val", "sb_url_val", "sb_key_val", "theme_mode", "profile_name"]:
        if k in st.session_state:
            data[k] = st.session_state[k]
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
_load_settings()
'''
s = s.replace(anchor, persist, 1)

old = '        st.session_state["cfg_alert_buf"] = st.slider("🔔 حساسية تنبيه قرب الوقف/الهدف (%):", 0.5, 8.0, alert_buffer_pct, 0.5)'
new = ('        st.session_state["cfg_alert_buf"] = st.slider("🔔 حساسية تنبيه قرب الوقف/الهدف (%):", 0.5, 8.0, alert_buffer_pct, 0.5)\\n'
       '        if st.button("💾 حفظ الإعدادات (دائم)", width="stretch"):\\n'
       '            _save_settings()\\n'
       '            st.success("✅ تم حفظ الإعدادات (لن تُفقد عند Refresh).")\\n'
       '            st.rerun()')
assert old in s
s = s.replace(old, new, 1)

old_tog = 'def _toggle_theme():\\n    st.session_state["theme_mode"] = "light" if st.session_state.get("theme_mode") == "dark" else "dark"'
new_tog = 'def _toggle_theme():\\n    st.session_state["theme_mode"] = "light" if st.session_state.get("theme_mode") == "dark" else "dark"\\n    _save_settings()'
assert old_tog in s
s = s.replace(old_tog, new_tog, 1)

open(src, "w", encoding="utf-8").write(s)
print("done")
'''
open("D:/my apps/egx_v11_5/patch_settings_persist.py", "w", encoding="utf-8").write(script)
print("written")
