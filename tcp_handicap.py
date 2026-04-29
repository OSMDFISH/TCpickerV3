"""tcp_handicap.py — odds, scoring, validation, pace, and track-condition adjustments.

Streamlit-free; safe to import from tests.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from tcp_data import REQUIRED_COLUMNS, TRIPLE_CROWN_RACES


# -----------------------------
# Odds & probability primitives
# -----------------------------

def parse_fractional_odds(odds: str) -> float:
    text = str(odds).strip().lower().replace("/", "-")
    if text in {"even", "evens"}:
        return 1.0
    if "-" not in text:
        return 10.0
    try:
        a, b = text.split("-", 1)
        b_float = float(b)
        return float(a) / b_float if b_float else 10.0
    except Exception:
        return 10.0


def implied_probability(odds: str) -> float:
    return 1 / (parse_fractional_odds(odds) + 1)


def odds_to_probability_percent(odds: str) -> float:
    return round(implied_probability(odds) * 100, 2)


# -----------------------------
# Active flag coercion
# -----------------------------

def _coerce_active(value: object) -> bool:
    if value is None:
        return True
    try:
        if isinstance(value, float) and math.isnan(value):
            return True
    except TypeError:
        pass
    text = str(value).strip().lower()
    if text == "":
        return True
    if text in {"false", "0", "no", "n", "scratched", "scratch", "off"}:
        return False
    if text in {"true", "1", "yes", "y", "active", "on"}:
        return True
    return True


# -----------------------------
# External rating estimation
# -----------------------------

def estimate_external_ratings_vec(df: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
    base = (
        df["Speed"].astype(float) * 0.35
        + df["Recent Form"].astype(float) * 0.25
        + df["Class"].astype(float) * 0.20
        + df["Distance Fit"].astype(float) * 0.10
        + df["Stamina"].astype(float) * 0.10
    )
    return (60 + base * 0.45).round(1), (90 + base * 0.38).round(1), (65 + base * 0.42).round(1)


# -----------------------------
# Race card normalization & validation
# -----------------------------

def normalize_card(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce an arbitrary input DataFrame into the canonical race-card shape.

    Defensive about missing columns: synthesizes Post by row order when absent,
    fills numeric columns with 50, and only deduplicates by Post when posts were
    user-provided (otherwise dedup would collapse synthesized rows).
    """
    df = df.copy()
    post_was_user_supplied = "Post" in df.columns

    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            if col == "Horse":
                df[col] = ""
            elif col == "Odds":
                df[col] = "10-1"
            elif col == "Active":
                df[col] = True
            elif col in {"Running Style", "Notes"}:
                df[col] = ""
            elif col == "Post":
                df[col] = pd.NA
            else:
                df[col] = 50

    df["Horse"] = df["Horse"].astype(str).str.strip()
    df = df[df["Horse"] != ""].copy()
    df["Active"] = df["Active"].apply(_coerce_active)

    if not post_was_user_supplied:
        df["Post"] = range(1, len(df) + 1)
    else:
        coerced = pd.to_numeric(df["Post"], errors="coerce")
        if coerced.isna().all():
            df["Post"] = range(1, len(df) + 1)
            post_was_user_supplied = False
        else:
            max_post = int(coerced.max()) if coerced.notna().any() else 0
            next_post = max_post + 1
            filled: List[int] = []
            for v in coerced:
                if pd.isna(v):
                    filled.append(next_post)
                    next_post += 1
                else:
                    filled.append(int(v))
            df["Post"] = filled

    numeric_cols = [
        "Post", "Speed", "Recent Form", "Class", "Distance Fit", "Jockey", "Trainer",
        "Beyer Estimate", "Timeform Estimate", "Equibase Estimate", "Stamina", "Wet Track",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(50).astype(float)

    needs_fill = (
        (df["Beyer Estimate"] <= 0) | (df["Timeform Estimate"] <= 0) | (df["Equibase Estimate"] <= 0)
    )
    if needs_fill.any():
        beyer, timeform, equibase = estimate_external_ratings_vec(df)
        df.loc[needs_fill, "Beyer Estimate"] = beyer[needs_fill].astype(float)
        df.loc[needs_fill, "Timeform Estimate"] = timeform[needs_fill].astype(float)
        df.loc[needs_fill, "Equibase Estimate"] = equibase[needs_fill].astype(float)

    df = df.drop_duplicates(subset=["Horse"], keep="first")
    if post_was_user_supplied:
        df = df.drop_duplicates(subset=["Post"], keep="first")
    return df[REQUIRED_COLUMNS].sort_values("Post").reset_index(drop=True)


def validate_card(df: pd.DataFrame, race_name: str) -> List[str]:
    warnings: List[str] = []
    if df is None or df.empty:
        return ["No card loaded."]

    active = df[df["Active"] == True].copy()  # noqa: E712
    if race_name == "Kentucky Derby" and len(active) != 20:
        warnings.append(
            f"Kentucky Derby should have exactly 20 active horses. Current active count: {len(active)}."
        )
    elif race_name in TRIPLE_CROWN_RACES - {"Kentucky Derby"} and not (8 <= len(active) <= 14):
        warnings.append(
            f"{race_name} typically has 8-14 horses. Current active count: {len(active)}."
        )

    if active["Horse"].duplicated().any():
        warnings.append("Duplicate horse names detected.")
    if active["Post"].duplicated().any():
        warnings.append("Duplicate post positions detected.")

    rating_cols = ["Speed", "Recent Form", "Class", "Distance Fit"]
    means = [active[c].mean() for c in rating_cols]
    if all(45 <= m <= 55 for m in means):
        warnings.append("Core ratings appear to be default placeholder values.")
    return warnings


# -----------------------------
# Scoring
# -----------------------------

SCORE_WEIGHTS = {
    "Speed": 0.22, "Recent Form": 0.18, "Class": 0.14, "Distance Fit": 0.13,
    "Public Rating Score": 0.18, "Trainer": 0.06, "Jockey": 0.05, "Post Score": 0.04,
}


def _softmax_share(scores: pd.Series, temperature: float = 8.0) -> pd.Series:
    if scores.empty:
        return scores
    centered = (scores - scores.max()) / max(temperature, 0.001)
    exps = np.exp(centered)
    return exps / exps.sum()


def score_card(df: pd.DataFrame, track_condition: str = "Fast") -> pd.DataFrame:
    """Score the card, optionally re-weighting for off-track conditions.

    track_condition: one of "Fast", "Good", "Sloppy", "Muddy", "Wet". For non-fast
    conditions, the Wet Track rating is mixed into the score and the wet-affinity
    is shown as a separate column for transparency.
    """
    df = normalize_card(df)
    active = df[df["Active"] == True].copy()  # noqa: E712
    if active.empty:
        return pd.DataFrame()

    active["Odds Multiple"] = active["Odds"].apply(parse_fractional_odds)
    active["Market Probability %"] = active["Odds"].apply(lambda x: round(implied_probability(x) * 100, 1))

    active["Beyer Norm"] = ((active["Beyer Estimate"] - 60) / 50 * 100).clip(0, 100)
    active["Timeform Norm"] = ((active["Timeform Estimate"] - 90) / 50 * 100).clip(0, 100)
    active["Equibase Norm"] = ((active["Equibase Estimate"] - 65) / 50 * 100).clip(0, 100)

    active["Public Rating Score"] = (
        active["Beyer Norm"] * 0.40 + active["Timeform Norm"] * 0.25 + active["Equibase Norm"] * 0.35
    )

    active["Post Score"] = active["Post"].apply(
        lambda p: 35 if p == 1 else 55 if 2 <= p <= 4 else 80 if 5 <= p <= 14 else 60
    )

    base_score = sum(active[col] * weight for col, weight in SCORE_WEIGHTS.items())

    # Track-condition adjustment (recommendation #2).
    cond = (track_condition or "Fast").strip().title()
    if cond in {"Sloppy", "Muddy", "Wet"}:
        # Heavy off-track: strong wet-track weighting.
        adjusted = base_score * 0.7 + active["Wet Track"].astype(float) * 0.3
        active["Track Adj"] = "Heavy off-track: 30% Wet Track weighting"
    elif cond == "Good":
        # Slight off-track: small bias toward wet-track horses.
        adjusted = base_score * 0.9 + active["Wet Track"].astype(float) * 0.1
        active["Track Adj"] = "Good track: 10% Wet Track weighting"
    else:
        adjusted = base_score
        active["Track Adj"] = "Fast track: no adjustment"

    active["Score"] = adjusted.round(2)

    active = active.sort_values("Score", ascending=False).reset_index(drop=True)
    active.insert(0, "Rank", range(1, len(active) + 1))

    total_score = active["Score"].sum()
    active["Model Win %"] = (active["Score"] / total_score * 100).round(1) if total_score else 0
    active["Model Win % (calibrated)"] = (_softmax_share(active["Score"]) * 100).round(1)

    active["Edge %"] = (active["Model Win %"] - active["Market Probability %"]).round(1)
    active["Value Label"] = active["Edge %"].apply(
        lambda x: "Overlay" if x >= 3 else "Underlay" if x <= -3 else "Fair"
    )
    active["Recommendation"] = active["Rank"].apply(
        lambda r: "Best Win Bet" if r == 1 else "Use in Exacta/Trifecta" if r <= 3 else "Exotic Add-In" if r <= 6 else "Watch"
    )
    return active


# -----------------------------
# Pace scenario analysis (recommendation #1)
# -----------------------------

PACE_STYLES = {"speed", "stalker", "closer", "unknown"}


def _classify_style(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in {"e", "early", "front", "front-runner", "speed"}:
        return "speed"
    if text in {"p", "presser", "stalker", "stalk"}:
        return "stalker"
    if text in {"s", "sustained", "closer", "deep closer", "late"}:
        return "closer"
    return "unknown"


def analyze_pace(df: pd.DataFrame) -> Dict[str, object]:
    """Count running styles and project the pace shape of the race."""
    if df is None or df.empty:
        return {"counts": {}, "projection": "No data", "favors": "n/a", "horses_by_style": {}}

    active = df[df["Active"] == True].copy() if "Active" in df.columns else df.copy()  # noqa: E712
    styles = active["Running Style"].apply(_classify_style) if "Running Style" in active.columns else pd.Series(["unknown"] * len(active))
    counts = {s: int((styles == s).sum()) for s in PACE_STYLES}

    speed_count = counts.get("speed", 0)
    if speed_count >= 4:
        projection = "Hot pace"
        favors = "Closers and stalkers are favored — expect contested fractions to soften the speed."
    elif speed_count == 3:
        projection = "Honest pace"
        favors = "Balanced — stalkers in the catbird seat."
    elif speed_count <= 1:
        projection = "Slow pace"
        favors = "Speed and tactical stalkers are favored — front runners may control the race."
    else:
        projection = "Moderate pace"
        favors = "Stalkers and tactical types best positioned."

    horses_by_style: Dict[str, List[str]] = {s: [] for s in PACE_STYLES}
    if "Horse" in active.columns:
        for horse, style in zip(active["Horse"].tolist(), styles.tolist()):
            horses_by_style[style].append(str(horse))

    return {
        "counts": counts,
        "projection": projection,
        "favors": favors,
        "horses_by_style": horses_by_style,
    }


# -----------------------------
# Better CSV import error messages (recommendation #9)
# -----------------------------

def diagnose_card_import(df: pd.DataFrame) -> List[str]:
    """Return a list of human-readable warnings about an imported DataFrame.

    Distinct from validate_card — these focus on import-time issues like missing
    columns, non-numeric values where numbers are expected, and duplicate names.
    """
    issues: List[str] = []
    if df is None:
        return ["The uploaded file could not be parsed."]
    if df.empty:
        return ["The uploaded file has no data rows."]

    if "Horse" not in df.columns:
        issues.append("Missing required 'Horse' column — every row needs a horse name.")
    else:
        blanks = (df["Horse"].isna() | (df["Horse"].astype(str).str.strip() == "")).sum()
        if blanks:
            issues.append(f"{blanks} row(s) have a blank Horse name and will be skipped.")

    numeric_expected = ["Speed", "Recent Form", "Class", "Distance Fit", "Jockey", "Trainer", "Stamina", "Wet Track"]
    for col in numeric_expected:
        if col in df.columns:
            non_numeric = pd.to_numeric(df[col], errors="coerce").isna() & df[col].notna()
            if non_numeric.any():
                rows = (non_numeric[non_numeric].index + 1).tolist()
                issues.append(
                    f"Column '{col}' has non-numeric values in row(s) {rows[:5]}{'...' if len(rows) > 5 else ''} — they will be defaulted to 50."
                )

    if "Post" not in df.columns:
        issues.append("No 'Post' column — posts will be assigned in row order.")

    if "Horse" in df.columns and df["Horse"].astype(str).str.strip().duplicated().any():
        dupes = df["Horse"].astype(str).str.strip()
        dup_names = dupes[dupes.duplicated(keep=False)].unique().tolist()
        issues.append(f"Duplicate horse name(s): {', '.join(dup_names)} — only the first occurrence will be kept.")

    return issues
