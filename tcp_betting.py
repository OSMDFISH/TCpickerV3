"""tcp_betting.py — single-race exotics, Pick N multi-race, Monte Carlo,
bet history persistence, and printable plan export.

Streamlit-free; pure functions plus JSON-backed history.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from tcp_handicap import (
    parse_fractional_odds,
    implied_probability,
    odds_to_probability_percent,
)


# -----------------------------
# Single-race math (existing behaviour preserved)
# -----------------------------

def calculate_win_place_show(stake: float, odds: str, bet_type: str) -> Dict[str, float]:
    odds_multiple = parse_fractional_odds(odds)
    if bet_type == "Win":
        profit = stake * odds_multiple
    elif bet_type == "Place":
        profit = stake * odds_multiple * 0.45
    elif bet_type == "Show":
        profit = stake * odds_multiple * 0.25
    else:
        profit = 0.0
    return {
        "Stake": round(stake, 2),
        "Estimated Profit": round(profit, 2),
        "Estimated Return": round(stake + profit, 2),
    }


def exotic_combinations(bet_type: str, horse_count: int) -> int:
    if bet_type == "Exacta Box":
        return horse_count * (horse_count - 1) if horse_count >= 2 else 0
    if bet_type == "Trifecta Box":
        return horse_count * (horse_count - 1) * (horse_count - 2) if horse_count >= 3 else 0
    if bet_type == "Superfecta Box":
        return horse_count * (horse_count - 1) * (horse_count - 2) * (horse_count - 3) if horse_count >= 4 else 0
    return 0


def calculate_exotic_cost(bet_type: str, horse_count: int, unit: float) -> Dict[str, float]:
    combos = exotic_combinations(bet_type, horse_count)
    return {"Combinations": combos, "Unit": round(unit, 2), "Total Cost": round(combos * unit, 2)}


def estimate_exotic_payout(total_cost: float, bankroll: float, bet_type: str) -> Dict[str, float]:
    if bet_type == "Exacta Box":
        lo, mid, hi = 3, 8, 20
    elif bet_type == "Trifecta Box":
        lo, mid, hi = 8, 25, 75
    elif bet_type == "Superfecta Box":
        lo, mid, hi = 20, 80, 250
    else:
        lo, mid, hi = 1, 1, 1
    return {
        "Low Estimate": round(total_cost * lo, 2),
        "Middle Estimate": round(total_cost * mid, 2),
        "High Estimate": round(total_cost * hi, 2),
        "Risk % of Bankroll": round((total_cost / bankroll * 100), 2) if bankroll else 0.0,
    }


def bankroll_recommendation(bankroll: float, risk_level: str) -> Dict[str, float]:
    if risk_level == "Conservative":
        low, high = 0.01, 0.02
    elif risk_level == "Aggressive":
        low, high = 0.05, 0.10
    else:
        low, high = 0.02, 0.05
    return {"Low Suggested Risk": round(bankroll * low, 2), "High Suggested Risk": round(bankroll * high, 2)}


# -----------------------------
# Recommended-plan builder (Win bet always preserved under bankroll)
# -----------------------------

def build_bets(ranked: pd.DataFrame, base_bet: float, bankroll: float, risk_level: str) -> pd.DataFrame:
    if ranked is None or ranked.empty:
        return pd.DataFrame(columns=["Bet", "Horses", "Reason", "Unit", "Combinations", "Cost"])

    horses = ranked["Horse"].tolist()
    rows: List[Dict[str, object]] = []

    def add(bet: str, horses_list: List[str], reason: str, combos: int, unit: Optional[float] = None) -> None:
        unit_val = float(base_bet if unit is None else unit)
        cost = round(unit_val * combos, 2)
        rows.append({
            "Bet": bet, "Horses": ", ".join(horses_list), "Reason": reason,
            "Unit": unit_val, "Combinations": combos, "Cost": cost,
        })

    add("Win", [horses[0]], "Top model horse", 1)
    if len(horses) >= 2:
        add("Exacta Box", horses[:2], "Top two in either order", 2)
    if len(horses) >= 3 and risk_level in {"Balanced", "Aggressive"}:
        add("Trifecta Box", horses[:3], "Top three in any order", 6)
    if len(horses) >= 4 and risk_level == "Aggressive":
        add("Superfecta Box", horses[:4], "Top four in any order", 24)

    bets = pd.DataFrame(rows)
    if not bets.empty and bets["Cost"].sum() > bankroll:
        win_rows = bets[bets["Bet"] == "Win"]
        other_rows = bets[bets["Bet"] != "Win"].sort_values("Cost")
        kept: List[pd.Series] = []
        running = 0.0
        for _, row in win_rows.iterrows():
            kept.append(row)
            running += float(row["Cost"])
        for _, row in other_rows.iterrows():
            if running + float(row["Cost"]) <= bankroll:
                kept.append(row)
                running += float(row["Cost"])
        bets = pd.DataFrame(kept).reset_index(drop=True)
    return bets


def build_estimated_payout_table(ranked: pd.DataFrame, stake: float) -> pd.DataFrame:
    if ranked is None or ranked.empty:
        return pd.DataFrame()
    rows = []
    for _, row in ranked.iterrows():
        odds = row["Odds"]
        win = calculate_win_place_show(stake, odds, "Win")
        place = calculate_win_place_show(stake, odds, "Place")
        show = calculate_win_place_show(stake, odds, "Show")
        rows.append({
            "Rank": row.get("Rank", ""), "Horse": row["Horse"], "Post": row.get("Post", ""),
            "Odds": odds, "Implied Probability %": odds_to_probability_percent(odds),
            "Win Profit": win["Estimated Profit"], "Win Return": win["Estimated Return"],
            "Place Est. Return": place["Estimated Return"], "Show Est. Return": show["Estimated Return"],
        })
    return pd.DataFrame(rows)


def build_exotic_cost_table(max_horses: int, unit: float) -> pd.DataFrame:
    rows = []
    for n in range(2, max_horses + 1):
        for bet_type in ["Exacta Box", "Trifecta Box", "Superfecta Box"]:
            needed = {"Exacta Box": 2, "Trifecta Box": 3, "Superfecta Box": 4}[bet_type]
            if n >= needed:
                result = calculate_exotic_cost(bet_type, n, unit)
                rows.append({
                    "Bet Type": bet_type, "Horses Used": n, "Combinations": result["Combinations"],
                    "Unit": result["Unit"], "Total Cost": result["Total Cost"],
                })
    return pd.DataFrame(rows)


# -----------------------------
# Pick N multi-race calculator (recommendation #3)
# -----------------------------

def calculate_pick_n(horses_per_leg: List[int], unit: float = 0.50) -> Dict[str, object]:
    """Cost of a Pick N ticket = product of horses per leg * unit.

    Pick 3 / Pick 4 / Pick 5 / Pick 6 typically have 0.50 or 1.00 base units.
    """
    legs = [max(1, int(n)) for n in horses_per_leg if int(n) > 0]
    if len(legs) < 2:
        return {"Legs": legs, "Combinations": 0, "Unit": unit, "Total Cost": 0.0, "Label": "Need 2+ legs"}
    combos = 1
    for n in legs:
        combos *= n
    label_map = {3: "Pick 3", 4: "Pick 4", 5: "Pick 5", 6: "Pick 6"}
    label = label_map.get(len(legs), f"Pick {len(legs)}")
    return {
        "Legs": legs,
        "Combinations": combos,
        "Unit": round(unit, 2),
        "Total Cost": round(combos * unit, 2),
        "Label": label,
    }


def build_pick_n_grid(max_horses_per_leg: int = 4, num_legs: int = 4, unit: float = 0.50) -> pd.DataFrame:
    """Show the cost grid for Pick 3-6 with N horses per leg (uniform)."""
    rows = []
    for legs in range(3, num_legs + 1):
        for n_per_leg in range(1, max_horses_per_leg + 1):
            r = calculate_pick_n([n_per_leg] * legs, unit=unit)
            rows.append({
                "Bet": r["Label"],
                "Horses per leg": n_per_leg,
                "Combinations": r["Combinations"],
                "Unit": r["Unit"],
                "Total Cost": r["Total Cost"],
            })
    return pd.DataFrame(rows)


# -----------------------------
# Monte Carlo simulator (recommendation #10)
# -----------------------------

def monte_carlo_simulate(ranked: pd.DataFrame, trials: int = 10_000, seed: Optional[int] = None) -> pd.DataFrame:
    """Simulate `trials` race outcomes weighted by Model Win % (calibrated).

    For each trial, draw a finishing order via Plackett-Luce (sample without
    replacement weighted by score). Returns a per-horse summary with Win %,
    Top 2 %, Top 3 % across trials.
    """
    if ranked is None or ranked.empty:
        return pd.DataFrame()

    rng = np.random.default_rng(seed)

    # Use calibrated probabilities if available; otherwise normalize Score directly.
    if "Model Win % (calibrated)" in ranked.columns and ranked["Model Win % (calibrated)"].sum() > 0:
        weights = ranked["Model Win % (calibrated)"].astype(float).to_numpy()
    else:
        weights = ranked["Score"].astype(float).to_numpy()
    weights = np.clip(weights, 1e-9, None)
    weights = weights / weights.sum()

    horses = ranked["Horse"].tolist()
    n = len(horses)

    win_count = np.zeros(n)
    top2_count = np.zeros(n)
    top3_count = np.zeros(n)

    for _ in range(trials):
        # Plackett-Luce: sample without replacement weighted by remaining weights.
        remaining_idx = np.arange(n)
        remaining_w = weights.copy()
        order = []
        for k in range(min(3, n)):
            p = remaining_w / remaining_w.sum()
            pick = rng.choice(remaining_idx, p=p)
            order.append(int(pick))
            mask = remaining_idx != pick
            remaining_idx = remaining_idx[mask]
            remaining_w = remaining_w[mask]
        if order:
            win_count[order[0]] += 1
        if len(order) >= 2:
            for i in order[:2]:
                top2_count[i] += 1
        if len(order) >= 3:
            for i in order[:3]:
                top3_count[i] += 1

    df = pd.DataFrame({
        "Horse": horses,
        "Sim Win %": (win_count / trials * 100).round(1),
        "Sim Top 2 %": (top2_count / trials * 100).round(1),
        "Sim Top 3 %": (top3_count / trials * 100).round(1),
    })
    df.insert(0, "Rank", ranked["Rank"].tolist() if "Rank" in ranked.columns else range(1, n + 1))
    return df.sort_values("Sim Win %", ascending=False).reset_index(drop=True)


# -----------------------------
# Bet history with JSON persistence (recommendation #4)
# -----------------------------

HISTORY_DIR = Path.home() / "Documents" / "TCPicker"
HISTORY_FILE = HISTORY_DIR / "tcpicker_bet_history.json"


def _ensure_history_dir() -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)


def load_bet_history(path: Optional[Path] = None) -> List[Dict[str, object]]:
    target = path or HISTORY_FILE
    if not target.exists():
        return []
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_bet_history(entries: List[Dict[str, object]], path: Optional[Path] = None) -> Path:
    _ensure_history_dir()
    target = path or HISTORY_FILE
    target.write_text(json.dumps(entries, indent=2, default=str), encoding="utf-8")
    return target


def record_bet(
    race: str,
    bet_type: str,
    horses: List[str],
    cost: float,
    notes: str = "",
    payout: Optional[float] = None,
    placed_at: Optional[dt.datetime] = None,
    path: Optional[Path] = None,
) -> Dict[str, object]:
    entries = load_bet_history(path)
    entry = {
        "id": len(entries) + 1,
        "placed_at": (placed_at or dt.datetime.now()).isoformat(timespec="seconds"),
        "race": race,
        "bet_type": bet_type,
        "horses": list(horses),
        "cost": float(cost),
        "payout": None if payout is None else float(payout),
        "result": "" if payout is None else ("Win" if payout > 0 else "Loss"),
        "notes": notes,
    }
    entries.append(entry)
    save_bet_history(entries, path)
    return entry


def update_bet_payout(entry_id: int, payout: float, path: Optional[Path] = None) -> bool:
    entries = load_bet_history(path)
    for e in entries:
        if int(e.get("id", -1)) == entry_id:
            e["payout"] = float(payout)
            e["result"] = "Win" if payout > 0 else "Loss"
            save_bet_history(entries, path)
            return True
    return False


def delete_bet(entry_id: int, path: Optional[Path] = None) -> bool:
    entries = load_bet_history(path)
    new_entries = [e for e in entries if int(e.get("id", -1)) != entry_id]
    if len(new_entries) == len(entries):
        return False
    save_bet_history(new_entries, path)
    return True


def history_summary(entries: List[Dict[str, object]]) -> Dict[str, object]:
    """Aggregate ROI and counts across the bet history."""
    if not entries:
        return {
            "total_bets": 0, "total_cost": 0.0, "total_payout": 0.0,
            "net": 0.0, "roi_percent": 0.0, "wins": 0, "losses": 0, "open": 0,
        }
    total_cost = sum(float(e.get("cost", 0)) for e in entries)
    paid = [e for e in entries if e.get("payout") is not None]
    total_payout = sum(float(e.get("payout", 0)) for e in paid)
    paid_cost = sum(float(e.get("cost", 0)) for e in paid)
    net = total_payout - paid_cost
    roi = (net / paid_cost * 100) if paid_cost else 0.0
    wins = sum(1 for e in paid if float(e.get("payout", 0)) > 0)
    losses = sum(1 for e in paid if float(e.get("payout", 0)) <= 0)
    return {
        "total_bets": len(entries),
        "total_cost": round(total_cost, 2),
        "total_payout": round(total_payout, 2),
        "net": round(net, 2),
        "roi_percent": round(roi, 1),
        "wins": wins,
        "losses": losses,
        "open": len(entries) - len(paid),
    }


# -----------------------------
# Printable plan export (recommendation #11)
# -----------------------------

def format_bet_plan_text(
    race: str,
    track: str,
    race_date: str,
    race_number: int,
    bets: pd.DataFrame,
    bankroll: float,
    risk_level: str,
    top_pick: str = "",
) -> str:
    """Render the recommended bet plan as a clipboard/printer-friendly text block.

    Sized for a betting-window slip — narrow, monospaced.
    """
    width = 44
    sep = "-" * width
    lines = [
        "TCPicker — Recommended Bet Plan".center(width),
        sep,
        f"Race:    {race}",
        f"Track:   {track}",
        f"Date:    {race_date}    Race #{race_number}",
        f"Bankroll: ${bankroll:,.2f}    Risk: {risk_level}",
    ]
    if top_pick:
        lines.append(f"Top pick: {top_pick}")
    lines.append(sep)

    if bets is None or bets.empty:
        lines.append("(no bets)")
    else:
        for _, row in bets.iterrows():
            bet = str(row.get("Bet", ""))
            horses = str(row.get("Horses", ""))
            unit = float(row.get("Unit", 0))
            combos = int(row.get("Combinations", 0))
            cost = float(row.get("Cost", 0))
            lines.append(f"{bet}  ({combos} combo, ${unit:.2f} unit)")
            for chunk in _wrap(horses, width - 2):
                lines.append(f"  {chunk}")
            lines.append(f"  cost: ${cost:.2f}")
            lines.append("")
        lines.append(sep)
        total = float(bets["Cost"].sum())
        lines.append(f"TOTAL TICKET COST: ${total:,.2f}")
    lines.append(sep)
    lines.append("For entertainment & planning only.")
    return "\n".join(lines)


def _wrap(text: str, width: int) -> List[str]:
    """Tiny word-wrap. Avoids importing textwrap to keep things lean."""
    words = text.split()
    out: List[str] = []
    current = ""
    for w in words:
        if not current:
            current = w
        elif len(current) + 1 + len(w) <= width:
            current = current + " " + w
        else:
            out.append(current)
            current = w
    if current:
        out.append(current)
    return out or [text[:width]]
