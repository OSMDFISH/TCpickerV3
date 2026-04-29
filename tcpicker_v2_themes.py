# tcpicker_v2_improved.py
# TCPicker V2.2 — UI shell for the modular build.
#
# Run:
#   streamlit run tcpicker_v2_improved.py
#
# Modules:
#   tcp_data       — bundled race data, JSON persistence (cards, expert order, PPs)
#   tcp_handicap   — odds, scoring, validation, pace analysis, wet-track adjustment
#   tcp_betting    — exotics, Pick N, Monte Carlo, bet history, printable export
#   tcp_auth       — credential storage, login, MFA, admin UI
#
# Features (vs. tcpicker_v2.py 2.0-clean):
#   C1-C6, S1-S6, U1-U5, Q1-Q2  — corrections, security hardening, UX, code quality
#   F1   Past Performances tab with bundled 2026 Derby PPs and CSV import
#   F2   Web-history search links per horse (Google, HRN, BloodHorse, Equibase, TwinSpires)
#   F3   Click-a-row-in-Rankings → drill into history inline
#   #1   Pace scenario analysis (speed/stalker/closer breakdown + race shape)
#   #2   Track condition selector (Fast/Good/Sloppy/Muddy) re-weights Score by Wet Track
#   #3   Pick 3 / Pick 4 / Pick 5 multi-race calculator
#   #4   Bet history tracker with JSON persistence + ROI summary
#   #5   Editable expert/AI ordering (saved to JSON)
#   #6   Race card persistence (save / load JSON)
#   #7   Pytest tests (see tests/test_tcpicker.py)
#   #8   Module split: data / handicap / betting / auth
#   #9   Targeted CSV-import error messages
#   #10  Monte Carlo race simulator
#   #11  Printable bet plan (clipboard / betting window)

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Dict, List

import pandas as pd
import streamlit as st

from tcp_data import (
    DERBY_2026_FIELD,
    DEFAULT_EXPERT_AI_ORDER,
    LIMITED_TRACKS,
    PP_COLUMNS,
    REQUIRED_COLUMNS,
    TRIPLE_CROWN_RACES,
    get_horse_pps_from,
    load_card_from_json,
    load_expert_order,
    load_past_performances,
    merge_pp_imports,
    save_card_to_json,
    save_expert_order,
    save_past_performances,
)
from tcp_handicap import (
    SCORE_WEIGHTS,
    analyze_pace,
    diagnose_card_import,
    normalize_card,
    odds_to_probability_percent,
    parse_fractional_odds,
    score_card,
    validate_card,
)
from tcp_betting import (
    bankroll_recommendation,
    build_bets,
    build_estimated_payout_table,
    build_exotic_cost_table,
    build_pick_n_grid,
    calculate_exotic_cost,
    calculate_pick_n,
    calculate_win_place_show,
    delete_bet,
    estimate_exotic_payout,
    format_bet_plan_text,
    history_summary,
    load_bet_history,
    monte_carlo_simulate,
    record_bet,
    update_bet_payout,
)
from tcp_auth import render_user_admin_tab, require_login


APP_NAME = "TCPicker"
APP_VERSION = "2.2-modular"


# -----------------------------
# Web-history search links (F2)
# -----------------------------

def web_search_links(horse_name: str) -> Dict[str, str]:
    q = urllib.parse.quote_plus(f"{horse_name} horse 2026 past performances")
    horse_q = urllib.parse.quote_plus(horse_name)
    horse_slug = urllib.parse.quote(horse_name.replace(" ", "_"))
    return {
        "Google": f"https://www.google.com/search?q={q}",
        "Horse Racing Nation": f"https://www.horseracingnation.com/horse/{horse_slug}",
        "BloodHorse": f"https://www.bloodhorse.com/horse-racing/horses/search?q={horse_q}",
        "Equibase": f"https://www.equibase.com/profiles/SearchResults.cfm?searchType=horse&type=Horse&searchValue={horse_q}",
        "TwinSpires": f"https://www.twinspires.com/edge/search?q={horse_q}",
    }


def render_web_search_links(horse_name: str) -> None:
    if not horse_name:
        return
    links = web_search_links(horse_name)
    st.markdown(f"**Look up {horse_name}'s history on the web:**")
    bullets = " · ".join(f"[{name}]({url})" for name, url in links.items())
    st.markdown(bullets)




# -----------------------------
# Colorful Streamlit theme helpers
# -----------------------------

def apply_colorful_theme(theme_mode: str = "Light") -> None:
    """Apply selectable Streamlit themes: Light, Dark, or Racing Mode."""
    themes = {
        "Light": {
            "app_bg": "radial-gradient(circle at top left, rgba(37,99,235,0.14), transparent 30%), radial-gradient(circle at top right, rgba(249,115,22,0.12), transparent 26%), linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)",
            "sidebar_bg": "linear-gradient(180deg, #ffffff 0%, #eff6ff 100%)",
            "sidebar_text": "#1d4ed8",
            "sidebar_button_bg": "linear-gradient(90deg, #dbeafe, #bfdbfe)",
            "sidebar_button_text": "#1d4ed8",
            "text": "#0f172a",
            "muted": "#475569",
            "card_bg": "rgba(255,255,255,0.90)",
            "card_border": "rgba(148,163,184,0.35)",
            "metric_bg": "#ffffff",
            "metric_value": "#1d4ed8",
            "tab_bg": "#e0e7ff",
            "tab_text": "#1e1b4b",
            "accent": "linear-gradient(90deg, #2563eb, #7c3aed)",
            "hero": "linear-gradient(135deg, #1d4ed8 0%, #7c3aed 55%, #f97316 100%)",
            "data_border": "rgba(148,163,184,0.30)",
        },
        "Dark": {
            "app_bg": "radial-gradient(circle at top left, rgba(59,130,246,0.18), transparent 28%), radial-gradient(circle at top right, rgba(168,85,247,0.16), transparent 26%), linear-gradient(180deg, #020617 0%, #0f172a 100%)",
            "sidebar_bg": "linear-gradient(180deg, #020617 0%, #111827 100%)",
            "sidebar_text": "#93c5fd",
            "sidebar_button_bg": "rgba(59,130,246,0.18)",
            "sidebar_button_text": "#dbeafe",
            "text": "#e5e7eb",
            "muted": "#cbd5e1",
            "card_bg": "rgba(15,23,42,0.88)",
            "card_border": "rgba(96,165,250,0.30)",
            "metric_bg": "rgba(15,23,42,0.92)",
            "metric_value": "#60a5fa",
            "tab_bg": "rgba(30,41,59,0.95)",
            "tab_text": "#bfdbfe",
            "accent": "linear-gradient(90deg, #3b82f6, #a855f7)",
            "hero": "linear-gradient(135deg, #0f172a 0%, #1d4ed8 48%, #7c3aed 100%)",
            "data_border": "rgba(96,165,250,0.30)",
        },
        "Racing Mode": {
            "app_bg": "radial-gradient(circle at top left, rgba(34,197,94,0.16), transparent 28%), radial-gradient(circle at top right, rgba(250,204,21,0.14), transparent 26%), linear-gradient(180deg, #03120a 0%, #062814 55%, #020617 100%)",
            "sidebar_bg": "linear-gradient(180deg, #03120a 0%, #064e3b 100%)",
            "sidebar_text": "#facc15",
            "sidebar_button_bg": "linear-gradient(90deg, rgba(250,204,21,0.22), rgba(34,197,94,0.20))",
            "sidebar_button_text": "#fef9c3",
            "text": "#fefce8",
            "muted": "#d9f99d",
            "card_bg": "rgba(3,18,10,0.88)",
            "card_border": "rgba(250,204,21,0.38)",
            "metric_bg": "rgba(6,78,59,0.80)",
            "metric_value": "#facc15",
            "tab_bg": "rgba(6,78,59,0.90)",
            "tab_text": "#fef9c3",
            "accent": "linear-gradient(90deg, #16a34a, #facc15)",
            "hero": "linear-gradient(135deg, #052e16 0%, #16a34a 48%, #facc15 100%)",
            "data_border": "rgba(250,204,21,0.38)",
        },
    }
    t = themes.get(theme_mode, themes["Light"])
    st.markdown(
        f"""
        <style>
        .stApp {{ background: {t['app_bg']}; color: {t['text']}; }}
        section[data-testid="stSidebar"] {{ background: {t['sidebar_bg']} !important; }}
        section[data-testid="stSidebar"] * {{ color: {t['sidebar_text']} !important; }}
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] .stMarkdown,
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span {{ color: {t['sidebar_text']} !important; }}
        section[data-testid="stSidebar"] input,
        section[data-testid="stSidebar"] textarea,
        section[data-testid="stSidebar"] div[data-baseweb="select"] * {{ color: {t['sidebar_text']} !important; }}
        section[data-testid="stSidebar"] .stButton > button {{ border: 1px solid rgba(255,255,255,0.25); background: {t['sidebar_button_bg']} !important; color: {t['sidebar_button_text']} !important; }}
        h1, h2, h3, h4, h5, h6 {{ color: {t['text']}; letter-spacing: -0.02em; }}
        .tcp-hero {{ padding: 1.25rem 1.5rem; border-radius: 1.25rem; background: {t['hero']}; color: white; box-shadow: 0 18px 40px rgba(15, 23, 42, 0.22); margin-bottom: 1rem; border: 1px solid {t['card_border']}; }}
        .tcp-hero h1 {{ color: white; margin: 0; font-size: 2.2rem; }}
        .tcp-hero p {{ color: rgba(255,255,255,0.94); margin: 0.35rem 0 0 0; }}
        .tcp-card {{ padding: 1rem; border-radius: 1rem; background: {t['card_bg']}; border: 1px solid {t['card_border']}; box-shadow: 0 10px 26px rgba(15, 23, 42, 0.12); margin: 0.5rem 0 1rem 0; color: {t['text']}; }}
        .tcp-card p {{ color: {t['muted']} !important; }}
        .tcp-pill {{ display: inline-block; padding: 0.28rem 0.65rem; border-radius: 999px; font-size: 0.82rem; font-weight: 800; color: white; background: {t['accent']}; margin-right: 0.35rem; }}
        div[data-testid="stMetric"] {{ background: {t['metric_bg']}; border: 1px solid {t['card_border']}; border-radius: 1rem; padding: 0.8rem 1rem; box-shadow: 0 8px 20px rgba(15, 23, 42, 0.10); }}
        div[data-testid="stMetric"] label {{ color: {t['muted']} !important; font-weight: 800; }}
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {{ color: {t['metric_value']}; }}
        .stTabs [data-baseweb="tab-list"] {{ gap: 0.35rem; flex-wrap: wrap; }}
        .stTabs [data-baseweb="tab"] {{ border-radius: 999px; padding: 0.5rem 0.9rem; background: {t['tab_bg']}; color: {t['tab_text']}; font-weight: 800; }}
        .stTabs [aria-selected="true"] {{ background: {t['accent']} !important; color: white !important; }}
        .stButton > button, .stDownloadButton > button {{ border-radius: 999px; border: 0; color: white; background: {t['accent']}; font-weight: 800; box-shadow: 0 8px 18px rgba(37, 99, 235, 0.22); }}
        .stButton > button:hover, .stDownloadButton > button:hover {{ filter: brightness(1.08); transform: translateY(-1px); }}
        div[data-testid="stDataFrame"] {{ border-radius: 1rem; overflow: hidden; border: 1px solid {t['data_border']}; }}
        div[data-testid="stAlert"] {{ border-radius: 1rem; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def section_card(title: str, body: str = "", icon: str = "🏇") -> None:
    """Small reusable colorful section header."""
    text = f'<div class="tcp-card"><span class="tcp-pill">{icon} {title}</span>'
    if body:
        text += f'<p style="margin:0.65rem 0 0 0;color:#475569;">{body}</p>'
    text += '</div>'
    st.markdown(text, unsafe_allow_html=True)

# -----------------------------
# Cached default-card loader
# -----------------------------

@st.cache_data
def load_derby_card() -> pd.DataFrame:
    df = pd.DataFrame(DERBY_2026_FIELD)
    df["Active"] = True
    df["Beyer Estimate"] = 0.0
    df["Timeform Estimate"] = 0.0
    df["Equibase Estimate"] = 0.0
    return normalize_card(df).copy()


def render_rankings_terms_help() -> None:
    terms = {
        "Rank": "Overall model order after sorting by Score. Rank 1 is the top model pick.",
        "Score": "Combined model score using speed, recent form, class, distance fit, public ratings, jockey/trainer, and post position. Adjusted by Wet Track if track is off.",
        "Model Win %": "Score share — each horse's Score divided by the sum of all Scores. Useful for ordering, not a true probability.",
        "Model Win % (calibrated)": "Softmax-calibrated probability that sums to 100% across the field.",
        "Beyer / Timeform / Equibase Estimate": "Rough estimates of the equivalent ratings; these are not official figures.",
        "Edge %": "Model Win % minus implied probability from odds. Positive may indicate value.",
        "Value Label": "Overlay = model likes the horse more than the odds; Underlay = the opposite; Fair = close.",
    }
    try:
        with st.popover("Ranking Terms"):
            for term, meaning in terms.items():
                st.markdown(f"**{term}** — {meaning}")
    except Exception:
        with st.expander("Ranking Terms", expanded=False):
            for term, meaning in terms.items():
                st.markdown(f"**{term}** — {meaning}")


def health_check(card: pd.DataFrame, ranked: pd.DataFrame, bets: pd.DataFrame, race_name: str) -> Dict[str, object]:
    return {
        "app_version": APP_VERSION, "race": race_name,
        "tracks_limited_to": list(LIMITED_TRACKS.keys()),
        "horses_loaded": int(len(card)) if card is not None else 0,
        "active_horses": int(len(card[card["Active"] == True])) if card is not None and not card.empty else 0,  # noqa: E712
        "rankings_rows": int(len(ranked)) if ranked is not None else 0,
        "bet_rows": int(len(bets)) if bets is not None else 0,
        "warnings": validate_card(card, race_name),
    }


# -----------------------------
# Main UI
# -----------------------------

def main() -> None:
    st.set_page_config(page_title=APP_NAME, page_icon=":horse_racing:", layout="wide")
    require_login()

    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = "Light"

    with st.sidebar:
        st.session_state["theme_mode"] = st.radio(
            "Theme",
            ["Light", "Dark", "Racing Mode"],
            index=["Light", "Dark", "Racing Mode"].index(st.session_state.get("theme_mode", "Light")),
            horizontal=False,
            key="theme_toggle_radio",
            help="Light uses blue sidebar text, Dark is high contrast, Racing Mode gives the app a betting-terminal look.",
        )

    apply_colorful_theme(st.session_state["theme_mode"])

    mode_note = {
        "Light": "Light dashboard with blue sidebar text and bright card styling.",
        "Dark": "Dark high-contrast dashboard for evening handicapping.",
        "Racing Mode": "Betting-terminal style with racing green, gold highlights, and track-board contrast.",
    }.get(st.session_state["theme_mode"], "Colorful Triple Crown dashboard.")

    st.markdown(
        f"""
        <div class="tcp-hero">
            <h1>🏇 {APP_NAME} V2.2</h1>
            <p>{mode_note} Includes pace analysis, wet-track scoring, wager calculators, simulations, and bet history.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Boot session state.
    if "card" not in st.session_state:
        saved_card = load_card_from_json()
        st.session_state.card = saved_card if saved_card is not None else load_derby_card()
    if "expert_order" not in st.session_state:
        st.session_state.expert_order = load_expert_order()
    if "pp_table" not in st.session_state:
        st.session_state.pp_table = load_past_performances()
    if "last_wps_result" not in st.session_state:
        st.session_state["last_wps_result"] = None
    if "last_exotic_result" not in st.session_state:
        st.session_state["last_exotic_result"] = None

    # Sidebar — race setup, bankroll, track condition.
    with st.sidebar:
        st.write(f"Logged in: **{st.session_state.get('username', '')}**")
        if st.button("Logout", use_container_width=True):
            for key in ["authenticated", "username", "role", "must_change_password"]:
                st.session_state[key] = False if key == "authenticated" else ""
            st.rerun()

        st.header("Race Setup")
        race_choice = st.selectbox(
            "Race",
            ["Kentucky Derby", "Preakness Stakes", "Belmont Stakes", "Pick Custom Race"],
            index=0,
        )
        if race_choice == "Kentucky Derby":
            default_track = "Churchill Downs"
        elif race_choice == "Preakness Stakes":
            default_track = "Pimlico"
        elif race_choice == "Belmont Stakes":
            default_track = "Belmont Park"
        else:
            default_track = "Churchill Downs"

        track = st.selectbox("Track", list(LIMITED_TRACKS.keys()),
                             index=list(LIMITED_TRACKS.keys()).index(default_track))
        race_date = st.date_input("Race Date", LIMITED_TRACKS[track]["default_date"])
        race_number = st.number_input("Race Number", 1, 20, LIMITED_TRACKS[track]["default_race_number"])

        st.divider()
        # Recommendation #2 — Track Condition selector.
        track_condition = st.selectbox(
            "Track Condition",
            ["Fast", "Good", "Sloppy", "Muddy", "Wet"],
            index=0,
            help="Off-track conditions re-weight the score by each horse's Wet Track rating.",
        )

        st.divider()
        base_bet = st.number_input("Base Bet / Unit", 0.10, 1000.00, 2.00, 0.50, format="%.2f")
        bankroll = st.number_input("Bankroll", 1.00, 100000.00, 100.00, 10.00, format="%.2f")
        risk_level = st.selectbox("Risk Level", ["Conservative", "Balanced", "Aggressive"], index=1)

        st.divider()
        reset_disabled = track != "Churchill Downs"
        reset_help = ("Switch to Churchill Downs to use this reset."
                      if reset_disabled else "Loads the bundled 2026 Derby field into the editor.")
        if st.button("Reset to Official Derby Field (Churchill Downs)",
                     use_container_width=True, disabled=reset_disabled, help=reset_help):
            st.session_state.card = load_derby_card()
            st.success("Derby field reset.")

        # Recommendation #6 — race card persistence.
        if st.button("Save current card to disk", use_container_width=True):
            try:
                target = save_card_to_json(st.session_state.card, race_name=race_choice)
                st.success(f"Saved to {target}")
            except Exception as e:
                st.error(f"Save failed: {e}")
        if st.button("Load saved card from disk", use_container_width=True):
            saved = load_card_from_json()
            if saved is None:
                st.warning("No saved card found.")
            else:
                st.session_state.card = normalize_card(saved)
                st.success("Loaded saved card.")
                st.rerun()

    # Compute everything once per render.
    card = normalize_card(st.session_state.card)
    ranked = score_card(card, track_condition=track_condition)
    bets = build_bets(ranked, base_bet, bankroll, risk_level)
    pace = analyze_pace(card)

    # Build the expert/AI consensus from the editable order.
    expert_order = st.session_state.expert_order
    if ranked.empty:
        expert_ai = pd.DataFrame()
    else:
        rows = []
        for _, row in ranked.iterrows():
            horse = row["Horse"]
            expert_rank = int(expert_order.get(horse, 99))
            expert_score = max(0, 101 - expert_rank)
            consensus = round(row["Score"] * 0.45 + expert_score * 0.55, 2)
            rows.append({
                "Horse": horse, "Model Rank": row["Rank"], "Model Score": row["Score"],
                "Expert/AI Rank": expert_rank, "Consensus Score": consensus, "Odds": row["Odds"],
                "Use": "Win/Key" if expert_rank == 1 else "Exacta/Trifecta" if expert_rank <= 3 else "Exotic Add-In" if expert_rank <= 8 else "Watch",
            })
        expert_ai = pd.DataFrame(rows).sort_values("Consensus Score", ascending=False).reset_index(drop=True)
        expert_ai.insert(0, "Consensus Rank", range(1, len(expert_ai) + 1))

    tabs = st.tabs([
        "Picks", "Bets", "Multi-Race", "Rankings", "Past Performances",
        "Experts + AI", "Simulate", "History", "Edit Card", "Users", "Health / Export",
    ])

    # ---------- Picks (with pace summary) ----------
    with tabs[0]:
        section_card("Race Command Center", "Top pick, best value, field size, and projected race shape at a glance.", "🏆")
        warnings = validate_card(card, race_choice)
        if warnings:
            for warning in warnings:
                st.warning(warning)
        if ranked.empty:
            st.error("No rankings available. Click Reset to Official Derby Field.")
        else:
            top = ranked.iloc[0]
            value = ranked[ranked["Value Label"] == "Overlay"]
            best_value = value.iloc[0]["Horse"] if not value.empty else top["Horse"]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Top Pick", top["Horse"])
            c2.metric("Model Score", top["Score"])
            c3.metric("Best Value", best_value)
            c4.metric("Field Size", len(ranked))

            # Recommendation #1 — pace scenario panel.
            st.subheader("Pace Scenario")
            counts = pace.get("counts", {})
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Speed", counts.get("speed", 0))
            p2.metric("Stalker", counts.get("stalker", 0))
            p3.metric("Closer", counts.get("closer", 0))
            p4.metric("Unknown", counts.get("unknown", 0))
            st.info(f"**{pace.get('projection')}** — {pace.get('favors')}")
            with st.expander("Field by running style", expanded=False):
                for style, names in pace.get("horses_by_style", {}).items():
                    if names:
                        st.markdown(f"**{style.title()}**: {', '.join(names)}")

            st.subheader("Quick Bet Plan")
            st.dataframe(bets, use_container_width=True, hide_index=True)

    # ---------- Bets (single-race) ----------
    with tabs[1]:
        st.subheader("Single-Race Betting")
        section_card("Bet Builder", "Compare estimated payouts, exotic costs, bankroll risk, and printable ticket plans.", "💸")
        st.markdown("### Estimated Payouts Based on Current Odds")
        payout_stake = st.number_input(
            "Payout table stake", min_value=0.10, value=float(base_bet),
            step=0.50, format="%.2f", key="payout_table_stake",
        )
        payout_table = build_estimated_payout_table(ranked, payout_stake)
        if payout_table.empty:
            st.warning("No current odds payout table available.")
        else:
            st.dataframe(payout_table, use_container_width=True, hide_index=True, height=420)
            st.download_button("Download Estimated Payouts CSV",
                               data=payout_table.to_csv(index=False).encode("utf-8"),
                               file_name="tcpicker_estimated_payouts.csv",
                               mime="text/csv", key="download_estimated_payouts_csv")

        with st.expander("Exotic Box Cost Table", expanded=False):
            exotic_unit_for_table = st.number_input(
                "Exotic cost table unit", min_value=0.10, value=float(base_bet),
                step=0.50, format="%.2f", key="exotic_cost_table_unit",
            )
            max_horses_for_table = st.slider("Max horses in box", 2, 8, 5, key="max_horses_exotic_table")
            st.dataframe(build_exotic_cost_table(max_horses_for_table, exotic_unit_for_table),
                         use_container_width=True, hide_index=True)

        if not bets.empty:
            total_cost = bets["Cost"].sum()
            st.metric("Total Ticket Cost", f"${total_cost:,.2f}")
            st.dataframe(bets, use_container_width=True, hide_index=True)

            # Recommendation #11 — printable bet plan.
            top_pick_name = ranked.iloc[0]["Horse"] if not ranked.empty else ""
            plan_text = format_bet_plan_text(
                race=race_choice, track=track, race_date=str(race_date),
                race_number=int(race_number), bets=bets, bankroll=bankroll,
                risk_level=risk_level, top_pick=top_pick_name,
            )
            with st.expander("Printable bet plan (copy or download)", expanded=False):
                st.code(plan_text, language="text")
                st.download_button(
                    "Download bet plan (.txt)",
                    data=plan_text.encode("utf-8"),
                    file_name="tcpicker_bet_plan.txt",
                    mime="text/plain",
                    key="download_bet_plan_txt",
                )

            # Recommendation #4 — log this plan to bet history.
            with st.expander("Log this plan to bet history", expanded=False):
                bet_idx = st.selectbox(
                    "Which line do you want to log?", bets.index.tolist(),
                    format_func=lambda i: f"{bets.iloc[i]['Bet']} — ${bets.iloc[i]['Cost']:.2f}",
                    key="log_bet_idx",
                )
                log_notes = st.text_input("Notes (optional)", key="log_bet_notes")
                if st.button("Add to bet history", use_container_width=True, key="log_bet_btn"):
                    row = bets.iloc[int(bet_idx)]
                    record_bet(
                        race=race_choice,
                        bet_type=str(row["Bet"]),
                        horses=[h.strip() for h in str(row["Horses"]).split(",")],
                        cost=float(row["Cost"]),
                        notes=log_notes,
                    )
                    st.success("Logged to bet history.")

        st.subheader("Auto Bet Calculator")
        calc_tab1, calc_tab2, calc_tab3 = st.tabs(["Win / Place / Show", "Exacta / Trifecta / Superfecta", "Odds + Bankroll"])

        with calc_tab1:
            c1, c2, c3 = st.columns(3)
            with c1:
                wps_type = st.selectbox("Bet Type", ["Win", "Place", "Show"], key="wps_type")
            with c2:
                wps_horse = st.selectbox("Horse", ranked["Horse"].tolist(), key="wps_horse")
            with c3:
                wps_stake = st.number_input("Stake", min_value=0.10, value=float(base_bet),
                                            step=0.50, format="%.2f", key="wps_stake")
            if st.button("Calculate Win / Place / Show Payout", use_container_width=True, key="btn_calculate_wps_payout"):
                horse_row = ranked[ranked["Horse"] == wps_horse].iloc[0]
                payout = calculate_win_place_show(wps_stake, horse_row["Odds"], wps_type)
                st.session_state["last_wps_result"] = {
                    "horse": wps_horse, "bet_type": wps_type, "odds": horse_row["Odds"],
                    "probability": odds_to_probability_percent(horse_row["Odds"]),
                    "profit": payout["Estimated Profit"], "return": payout["Estimated Return"],
                }
            if st.session_state.get("last_wps_result"):
                result = st.session_state["last_wps_result"]
                p1, p2, p3, p4 = st.columns(4)
                p1.metric("Odds", result["odds"])
                p2.metric("Implied Probability", f"{result['probability']}%")
                p3.metric("Estimated Profit", f"${result['profit']:,.2f}")
                p4.metric("Estimated Return", f"${result['return']:,.2f}")

        with calc_tab2:
            e1, e2, e3 = st.columns(3)
            with e1:
                exotic_type = st.selectbox("Exotic Bet", ["Exacta Box", "Trifecta Box", "Superfecta Box"], key="exotic_type")
            with e2:
                exotic_unit = st.number_input("Unit Amount", min_value=0.10, value=float(base_bet),
                                              step=0.50, format="%.2f", key="exotic_unit")
            with e3:
                st.metric("Bankroll", f"${bankroll:,.2f}")
            default_count = {"Exacta Box": 2, "Trifecta Box": 3, "Superfecta Box": 4}[exotic_type]
            selected_exotic = st.multiselect("Select Horses", ranked["Horse"].tolist(),
                                             default=ranked["Horse"].tolist()[:default_count],
                                             key="selected_exotic_horses")
            if st.button("Calculate Exotic Bet Cost", use_container_width=True, key="btn_calculate_exotic_cost"):
                result = calculate_exotic_cost(exotic_type, len(selected_exotic), exotic_unit)
                st.session_state["last_exotic_result"] = {
                    "bet_type": exotic_type, "horses": selected_exotic,
                    "combinations": result["Combinations"], "unit": result["Unit"],
                    "total_cost": result["Total Cost"],
                }
            if st.session_state.get("last_exotic_result"):
                result = st.session_state["last_exotic_result"]
                ec1, ec2, ec3 = st.columns(3)
                ec1.metric("Combinations", result["combinations"])
                ec2.metric("Unit", f"${result['unit']:,.2f}")
                ec3.metric("Total Cost", f"${result['total_cost']:,.2f}")
                payout_est = estimate_exotic_payout(result["total_cost"], bankroll, result["bet_type"])
                pc1, pc2, pc3, pc4 = st.columns(4)
                pc1.metric("Low Estimate", f"${payout_est['Low Estimate']:,.2f}")
                pc2.metric("Middle Estimate", f"${payout_est['Middle Estimate']:,.2f}")
                pc3.metric("High Estimate", f"${payout_est['High Estimate']:,.2f}")
                pc4.metric("Risk % Bankroll", f"{payout_est['Risk % of Bankroll']}%")

        with calc_tab3:
            odds_choice = st.selectbox("Horse Odds", ranked["Horse"].tolist(), key="odds_probability_horse")
            odds_row = ranked[ranked["Horse"] == odds_choice].iloc[0]
            op1, op2, op3 = st.columns(3)
            op1.metric("Horse", odds_choice)
            op2.metric("Odds", odds_row["Odds"])
            op3.metric("Implied Probability", f"{odds_to_probability_percent(odds_row['Odds'])}%")
            bank = bankroll_recommendation(bankroll, risk_level)
            b1, b2, b3 = st.columns(3)
            b1.metric("Risk Level", risk_level)
            b2.metric("Low Suggested Race Risk", f"${bank['Low Suggested Risk']:,.2f}")
            b3.metric("High Suggested Race Risk", f"${bank['High Suggested Risk']:,.2f}")

    # ---------- Multi-Race (Pick N) ----------
    with tabs[2]:
        st.subheader("Pick 3 / Pick 4 / Pick 5 Calculator")
        section_card("Multi-Race Tickets", "Quickly price Pick N tickets and flag aggressive tickets against your bankroll.", "🎟️")
        st.caption(
            "Cost = product of horses-per-leg × unit. Use 0.50 base for Pick 4/5 at most tracks."
        )
        c1, c2 = st.columns(2)
        with c1:
            pick_unit = st.number_input("Pick N base unit", min_value=0.10, value=0.50, step=0.10, format="%.2f", key="pick_unit")
        with c2:
            num_legs = st.selectbox("How many legs?", [3, 4, 5, 6], index=1, key="pick_num_legs")

        st.markdown(f"##### Enter horses per leg")
        legs_cols = st.columns(int(num_legs))
        legs: List[int] = []
        for i, col in enumerate(legs_cols):
            with col:
                legs.append(st.number_input(f"Leg {i+1}", min_value=1, max_value=14, value=2, key=f"pick_leg_{i}"))

        result = calculate_pick_n(legs, unit=pick_unit)
        m1, m2, m3 = st.columns(3)
        m1.metric(result["Label"], "")
        m2.metric("Combinations", result["Combinations"])
        m3.metric("Total Cost", f"${result['Total Cost']:,.2f}")
        if result["Total Cost"] > bankroll:
            st.error("Ticket exceeds bankroll.")
        elif result["Total Cost"] > bankroll * 0.10:
            st.warning("Aggressive ticket relative to bankroll.")
        else:
            st.success("Ticket within reasonable bankroll range.")

        st.divider()
        st.markdown("#### Pick N cost grid (uniform horses per leg)")
        grid = build_pick_n_grid(max_horses_per_leg=4, num_legs=int(num_legs), unit=pick_unit)
        st.dataframe(grid, use_container_width=True, hide_index=True)

    # ---------- Rankings (clickable + drill-down) ----------
    with tabs[3]:
        st.subheader("Model Rankings")
        section_card("Rankings", "Click a row to drill into a horse, review value labels, and open research links.", "📊")
        render_rankings_terms_help()
        display_cols = [
            "Rank", "Horse", "Post", "Odds", "Score", "Model Win %", "Model Win % (calibrated)",
            "Beyer Estimate", "Timeform Estimate", "Equibase Estimate",
            "Public Rating Score", "Edge %", "Value Label", "Recommendation", "Notes",
        ]
        display_cols = [c for c in display_cols if c in ranked.columns]
        st.caption(
            "Tip: click a row to see that horse's past performances and web-history links. "
            "Track condition: " + track_condition + ". Wet-track adjustment is shown in the Track Adj column on a horse's score."
        )

        try:
            selection = st.dataframe(
                ranked[display_cols], use_container_width=True, hide_index=True, height=600,
                on_select="rerun", selection_mode="single-row", key="rankings_table",
            )
            selected_rows: List[int] = []
            if selection is not None and hasattr(selection, "selection"):
                selected_rows = list(getattr(selection.selection, "rows", []) or [])
            elif isinstance(selection, dict):
                selected_rows = list(((selection.get("selection") or {}).get("rows")) or [])
        except TypeError:
            st.dataframe(ranked[display_cols], use_container_width=True, hide_index=True, height=600)
            selected_rows = []

        st.divider()
        st.markdown("#### Drill into a horse")
        if selected_rows:
            idx = int(selected_rows[0])
            drill_horse = ranked.iloc[idx]["Horse"] if 0 <= idx < len(ranked) else ranked.iloc[0]["Horse"]
        else:
            drill_horse = st.selectbox(
                "Or pick a horse to view their history",
                ranked["Horse"].tolist(), key="rankings_drill_horse",
            )
        if drill_horse:
            st.markdown(f"##### Past performances — **{drill_horse}**")
            pp_df = get_horse_pps_from(st.session_state.pp_table, drill_horse)
            if pp_df.empty:
                st.info(f"No past-performance data on file for {drill_horse}. Use the web links below.")
            else:
                if len(pp_df) < 5:
                    st.caption(f"{len(pp_df)} confirmed start(s) on file.")
                st.dataframe(pp_df.head(5), use_container_width=True, hide_index=True)
            render_web_search_links(drill_horse)

    # ---------- Past Performances ----------
    with tabs[4]:
        st.subheader("Past Performances")
        section_card("Past Performances", "Review starts on file and import more race history by CSV.", "📚")
        st.caption(
            "Bundled from public 2026 Derby race recaps. Import a CSV with a Horse column "
            "and any of the standard PP columns to add more starts."
        )
        if not ranked.empty:
            default_horse = ranked.iloc[0]["Horse"]
            horse_options = ranked["Horse"].tolist()
        else:
            horse_options = list(st.session_state.pp_table.keys())
            default_horse = horse_options[0] if horse_options else ""
        if horse_options:
            pp_horse = st.selectbox(
                "Horse", horse_options,
                index=horse_options.index(default_horse) if default_horse in horse_options else 0,
                key="pp_horse_select",
            )
            pp_df = get_horse_pps_from(st.session_state.pp_table, pp_horse)
            if pp_df.empty:
                st.warning(f"No public past-performance data found for {pp_horse}.")
            else:
                if len(pp_df) < 5:
                    st.info(f"{len(pp_df)} confirmed start(s). Import a CSV below to fill in missing starts.")
                st.dataframe(pp_df.head(5), use_container_width=True, hide_index=True)
            render_web_search_links(pp_horse)

        st.divider()
        st.markdown("#### Field PP coverage")
        coverage = []
        for _, row in ranked.iterrows():
            h = row["Horse"]
            n = len(st.session_state.pp_table.get(h, []))
            coverage.append({
                "Rank": row.get("Rank", ""), "Horse": h, "Starts on file": n,
                "Status": "Full (5+)" if n >= 5 else f"Partial ({n}/5)" if n > 0 else "None",
            })
        if coverage:
            st.dataframe(pd.DataFrame(coverage), use_container_width=True, hide_index=True,
                         height=min(500, 60 + 35 * len(coverage)))

        st.divider()
        with st.expander("Import additional past performances (CSV)", expanded=False):
            st.markdown("CSV must include a `Horse` column. Other recognized columns: " + ", ".join(f"`{c}`" for c in PP_COLUMNS) + ".")
            pp_upload = st.file_uploader("Upload PP CSV", type=["csv"], key="pp_csv_upload")
            if pp_upload is not None:
                try:
                    imported = pd.read_csv(pp_upload)
                except Exception as e:
                    st.error(f"Could not parse CSV: {e}")
                    imported = None
                if imported is not None:
                    added = merge_pp_imports(st.session_state.pp_table, imported)
                    if added:
                        save_past_performances(st.session_state.pp_table)
                        st.success(f"Added {added} past-performance row(s) (saved to disk).")
                    else:
                        st.warning("No rows imported. Check that the CSV has a 'Horse' column.")
            template = pd.DataFrame([{"Horse": "Renegade", **{c: "" for c in PP_COLUMNS}}])
            st.download_button("Download blank PP template CSV",
                               data=template.to_csv(index=False).encode("utf-8"),
                               file_name="tcpicker_pp_template.csv",
                               mime="text/csv", key="download_pp_template_csv")

    # ---------- Experts + AI (editable order) ----------
    with tabs[5]:
        st.subheader("Expert + AI Consensus")
        section_card("Consensus Board", "Blend your expert order with the model score and save your custom ranking.", "🧠")
        st.info("This tab blends the editable expert ranking with the model score.")
        st.dataframe(expert_ai, use_container_width=True, hide_index=True, height=520)

        st.divider()
        # Recommendation #5 — editable expert ordering, persisted to disk.
        st.markdown("#### Edit expert / AI ranks")
        st.caption(
            "Type the rank you'd give each horse from your favorite expert / AI source. "
            "Lower is better. Save to persist."
        )
        editable = pd.DataFrame([
            {"Horse": h, "Expert/AI Rank": int(st.session_state.expert_order.get(h, 99))}
            for h in (ranked["Horse"].tolist() if not ranked.empty else list(st.session_state.expert_order.keys()))
        ])
        edited_order = st.data_editor(
            editable, num_rows="fixed", use_container_width=True, hide_index=True,
            column_config={
                "Horse": st.column_config.TextColumn("Horse", disabled=True),
                "Expert/AI Rank": st.column_config.NumberColumn("Expert/AI Rank", min_value=1, max_value=99),
            },
            key="expert_editor",
        )
        if st.button("Save expert ranks", use_container_width=True, key="save_expert_btn"):
            try:
                new_order = {str(r["Horse"]): int(r["Expert/AI Rank"]) for _, r in edited_order.iterrows()}
                st.session_state.expert_order = new_order
                save_expert_order(new_order)
                st.success("Expert order saved.")
                st.rerun()
            except Exception as e:
                st.error(f"Save failed: {e}")
        if st.button("Reset to bundled Derby order", use_container_width=True, key="reset_expert_btn"):
            st.session_state.expert_order = dict(DEFAULT_EXPERT_AI_ORDER)
            save_expert_order(st.session_state.expert_order)
            st.success("Reset.")
            st.rerun()

    # ---------- Simulate (Monte Carlo) ----------
    with tabs[6]:
        st.subheader("Monte Carlo Simulator")
        section_card("Simulation Lab", "Run weighted simulations to estimate Win, Top 2, and Top 3 frequencies.", "🎲")
        st.caption(
            "Runs N race simulations weighted by Model Win % (calibrated) using Plackett-Luce sampling. "
            "Produces simulated Win / Top 2 / Top 3 percentages across the field."
        )
        c1, c2 = st.columns(2)
        with c1:
            trials = st.number_input("Trials", 100, 100_000, 10_000, 100, key="sim_trials")
        with c2:
            seed = st.number_input("Random seed (optional, 0 = random)", 0, 1_000_000, 0, 1, key="sim_seed")
        if st.button("Run simulation", use_container_width=True, key="run_sim_btn"):
            sim_seed = None if int(seed) == 0 else int(seed)
            sim_df = monte_carlo_simulate(ranked, trials=int(trials), seed=sim_seed)
            st.session_state["sim_result"] = sim_df

        sim_df = st.session_state.get("sim_result")
        if sim_df is not None and not sim_df.empty:
            st.dataframe(sim_df, use_container_width=True, hide_index=True, height=520)
            st.download_button(
                "Download simulation CSV",
                data=sim_df.to_csv(index=False).encode("utf-8"),
                file_name="tcpicker_simulation.csv",
                mime="text/csv", key="download_sim_csv",
            )

    # ---------- History (bet log + ROI) ----------
    with tabs[7]:
        st.subheader("Bet History")
        section_card("ROI Tracker", "Log tickets, update payouts, and monitor net profit/loss over time.", "📒")
        entries = load_bet_history()
        summary = history_summary(entries)
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Total Bets", summary["total_bets"])
        s2.metric("Total Cost", f"${summary['total_cost']:,.2f}")
        s3.metric("Net P/L", f"${summary['net']:,.2f}")
        s4.metric("ROI", f"{summary['roi_percent']}%")
        s5, s6, s7 = st.columns(3)
        s5.metric("Wins", summary["wins"])
        s6.metric("Losses", summary["losses"])
        s7.metric("Open (no result)", summary["open"])

        if entries:
            df = pd.DataFrame(entries)
            df["horses"] = df["horses"].apply(lambda xs: ", ".join(xs) if isinstance(xs, list) else xs)
            st.dataframe(df, use_container_width=True, hide_index=True, height=400)
        else:
            st.info("No bets logged yet. Use the 'Log this plan' panel on the Bets tab.")

        st.divider()
        st.markdown("#### Update result on a bet")
        if entries:
            ids = [int(e["id"]) for e in entries]
            update_id = st.selectbox("Bet ID", ids, key="hist_update_id")
            payout = st.number_input("Payout (0 if losing)", min_value=0.0, value=0.0, step=1.0, format="%.2f", key="hist_payout")
            cu1, cu2 = st.columns(2)
            with cu1:
                if st.button("Save payout", use_container_width=True, key="hist_save_btn"):
                    if update_bet_payout(int(update_id), float(payout)):
                        st.success("Updated.")
                        st.rerun()
                    else:
                        st.error("Bet ID not found.")
            with cu2:
                if st.button("Delete bet", use_container_width=True, key="hist_delete_btn"):
                    if delete_bet(int(update_id)):
                        st.success("Deleted.")
                        st.rerun()
                    else:
                        st.error("Bet ID not found.")

    # ---------- Edit Card ----------
    with tabs[8]:
        st.subheader("Edit Race Card")
        section_card("Race Card Editor", "Import, clean, edit, and save the active field used by the model.", "✏️")
        uploaded = st.file_uploader("Import CSV or Excel", type=["csv", "xlsx", "xls"])
        if uploaded:
            try:
                if uploaded.name.lower().endswith(".csv"):
                    imported = pd.read_csv(uploaded)
                else:
                    imported = pd.read_excel(uploaded)
            except Exception as e:
                st.error(f"Could not parse the file: {e}")
                imported = None
            if imported is not None:
                # Recommendation #9 — surface diagnostic warnings before normalizing.
                issues = diagnose_card_import(imported)
                for issue in issues:
                    st.warning(issue)
                try:
                    st.session_state.card = normalize_card(imported)
                    st.success("Imported card.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Import normalized but failed: {e}")

        edited = st.data_editor(
            card, num_rows="dynamic", use_container_width=True, height=600,
            column_config={
                "Active": st.column_config.CheckboxColumn("Active"),
                "Post": st.column_config.NumberColumn("Post", min_value=1, max_value=24),
                "Speed": st.column_config.NumberColumn("Speed", min_value=0, max_value=120),
                "Recent Form": st.column_config.NumberColumn("Recent Form", min_value=0, max_value=120),
                "Class": st.column_config.NumberColumn("Class", min_value=0, max_value=120),
                "Distance Fit": st.column_config.NumberColumn("Distance Fit", min_value=0, max_value=120),
                "Jockey": st.column_config.NumberColumn("Jockey", min_value=0, max_value=120),
                "Trainer": st.column_config.NumberColumn("Trainer", min_value=0, max_value=120),
                "Beyer Estimate": st.column_config.NumberColumn("Beyer Estimate", min_value=0, max_value=150),
                "Timeform Estimate": st.column_config.NumberColumn("Timeform Estimate", min_value=0, max_value=170),
                "Equibase Estimate": st.column_config.NumberColumn("Equibase Estimate", min_value=0, max_value=150),
            },
        )
        if st.button("Save Edited Card (in-session)", use_container_width=True, key="save_card_inmem"):
            st.session_state.card = normalize_card(edited)
            st.success("Saved (in session).")
            st.rerun()
        if st.button("Save Edited Card to disk", use_container_width=True, key="save_card_disk"):
            normalized = normalize_card(edited)
            st.session_state.card = normalized
            try:
                target = save_card_to_json(normalized, race_name=race_choice)
                st.success(f"Saved to {target}")
            except Exception as e:
                st.error(f"Save failed: {e}")

    # ---------- Users ----------
    with tabs[9]:
        render_user_admin_tab()

    # ---------- Health / Export ----------
    with tabs[10]:
        st.header("Health Check")
        st.json(health_check(card, ranked, bets, race_choice))
        st.divider()
        st.header("Export")
        st.caption("Download the current race card, model rankings, and recommended bet plan.")
        ec1, ec2, ec3 = st.columns(3)
        with ec1:
            st.download_button("Download Rankings CSV",
                               data=ranked.to_csv(index=False).encode("utf-8"),
                               file_name="tcpicker_rankings.csv", mime="text/csv")
        with ec2:
            st.download_button("Download Bets CSV",
                               data=bets.to_csv(index=False).encode("utf-8"),
                               file_name="tcpicker_bets.csv", mime="text/csv")
        with ec3:
            st.download_button("Download Race Card CSV",
                               data=card.to_csv(index=False).encode("utf-8"),
                               file_name="tcpicker_race_card.csv", mime="text/csv")

    st.warning("For entertainment and planning only. No rating estimate or recommendation guarantees wagering results.")


if __name__ == "__main__":
    main()

# End of file.
