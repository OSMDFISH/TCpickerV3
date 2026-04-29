"""tcp_data.py — bundled race data and JSON persistence for TCPicker.

This module is Streamlit-free so it can be unit-tested without UI dependencies.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd


# -----------------------------
# Static reference data
# -----------------------------

TRIPLE_CROWN_RACES = {"Kentucky Derby", "Preakness Stakes", "Belmont Stakes"}

LIMITED_TRACKS: Dict[str, Dict[str, object]] = {
    "Churchill Downs": {
        "city": "Louisville, KY",
        "triple_crown_race": "Kentucky Derby",
        "default_race_number": 12,
        "default_date": dt.date(2026, 5, 2),
    },
    "Pimlico": {
        "city": "Baltimore, MD",
        "triple_crown_race": "Preakness Stakes",
        "default_race_number": 13,
        "default_date": dt.date(2026, 5, 16),
    },
    "Belmont Park": {
        "city": "Elmont, NY",
        "triple_crown_race": "Belmont Stakes",
        "default_race_number": 12,
        "default_date": dt.date(2026, 6, 6),
    },
}

REQUIRED_COLUMNS = [
    "Horse", "Post", "Odds", "Active", "Speed", "Recent Form", "Class",
    "Distance Fit", "Jockey", "Trainer", "Beyer Estimate", "Timeform Estimate",
    "Equibase Estimate", "Running Style", "Stamina", "Wet Track", "Notes",
]

PP_COLUMNS = [
    "Date", "Track", "Race", "Distance", "Surface",
    "Finish", "Margin", "Beyer", "Jockey", "Notes",
]


DERBY_2026_FIELD: List[Dict[str, object]] = [
    {"Post": 1, "Horse": "Renegade", "Odds": "4-1", "Speed": 94, "Recent Form": 94, "Class": 92, "Distance Fit": 82, "Jockey": 96, "Trainer": 94, "Running Style": "stalker", "Stamina": 84, "Wet Track": 72, "Notes": "Favorite/major contender; rail post risk."},
    {"Post": 2, "Horse": "Albus", "Odds": "30-1", "Speed": 82, "Recent Form": 80, "Class": 79, "Distance Fit": 78, "Jockey": 82, "Trainer": 76, "Running Style": "stalker", "Stamina": 78, "Wet Track": 55, "Notes": "Longshot."},
    {"Post": 3, "Horse": "Intrepido", "Odds": "50-1", "Speed": 76, "Recent Form": 74, "Class": 72, "Distance Fit": 72, "Jockey": 78, "Trainer": 74, "Running Style": "unknown", "Stamina": 72, "Wet Track": 50, "Notes": "Deep longshot."},
    {"Post": 4, "Horse": "Litmus Test", "Odds": "30-1", "Speed": 80, "Recent Form": 78, "Class": 82, "Distance Fit": 76, "Jockey": 80, "Trainer": 96, "Running Style": "speed", "Stamina": 74, "Wet Track": 55, "Notes": "Longshot; strong trainer factor."},
    {"Post": 5, "Horse": "Right to Party", "Odds": "30-1", "Speed": 79, "Recent Form": 77, "Class": 78, "Distance Fit": 79, "Jockey": 72, "Trainer": 82, "Running Style": "closer", "Stamina": 82, "Wet Track": 58, "Notes": "Stamina add-in."},
    {"Post": 6, "Horse": "Commandment", "Odds": "6-1", "Speed": 96, "Recent Form": 97, "Class": 96, "Distance Fit": 90, "Jockey": 92, "Trainer": 95, "Running Style": "stalker", "Stamina": 88, "Wet Track": 72, "Notes": "Top contender."},
    {"Post": 7, "Horse": "Danon Bourbon", "Odds": "20-1", "Speed": 82, "Recent Form": 83, "Class": 80, "Distance Fit": 78, "Jockey": 78, "Trainer": 76, "Running Style": "stalker", "Stamina": 78, "Wet Track": 52, "Notes": "Price horse."},
    {"Post": 8, "Horse": "So Happy", "Odds": "15-1", "Speed": 85, "Recent Form": 87, "Class": 85, "Distance Fit": 82, "Jockey": 90, "Trainer": 82, "Running Style": "speed", "Stamina": 80, "Wet Track": 56, "Notes": "Exotics candidate."},
    {"Post": 9, "Horse": "The Puma", "Odds": "10-1", "Speed": 88, "Recent Form": 88, "Class": 86, "Distance Fit": 84, "Jockey": 91, "Trainer": 80, "Running Style": "stalker", "Stamina": 84, "Wet Track": 58, "Notes": "Contender."},
    {"Post": 10, "Horse": "Wonder Dean", "Odds": "30-1", "Speed": 79, "Recent Form": 79, "Class": 77, "Distance Fit": 76, "Jockey": 78, "Trainer": 75, "Running Style": "unknown", "Stamina": 76, "Wet Track": 50, "Notes": "Longshot."},
    {"Post": 11, "Horse": "Incredibolt", "Odds": "20-1", "Speed": 83, "Recent Form": 84, "Class": 80, "Distance Fit": 80, "Jockey": 76, "Trainer": 76, "Running Style": "stalker", "Stamina": 80, "Wet Track": 54, "Notes": "Fringe/value contender."},
    {"Post": 12, "Horse": "Chief Wallabee", "Odds": "8-1", "Speed": 90, "Recent Form": 89, "Class": 90, "Distance Fit": 88, "Jockey": 88, "Trainer": 94, "Running Style": "stalker", "Stamina": 88, "Wet Track": 62, "Notes": "Strong contender."},
    {"Post": 13, "Horse": "Silent Tactic", "Odds": "20-1", "Speed": 82, "Recent Form": 81, "Class": 81, "Distance Fit": 80, "Jockey": 78, "Trainer": 84, "Running Style": "closer", "Stamina": 82, "Wet Track": 58, "Notes": "Exotic add-in."},
    {"Post": 14, "Horse": "Potente", "Odds": "20-1", "Speed": 84, "Recent Form": 83, "Class": 85, "Distance Fit": 82, "Jockey": 84, "Trainer": 96, "Running Style": "speed", "Stamina": 80, "Wet Track": 56, "Notes": "Underneath use."},
    {"Post": 15, "Horse": "Emerging Market", "Odds": "15-1", "Speed": 86, "Recent Form": 90, "Class": 86, "Distance Fit": 84, "Jockey": 95, "Trainer": 92, "Running Style": "closer", "Stamina": 85, "Wet Track": 57, "Notes": "Value contender."},
    {"Post": 16, "Horse": "Pavlovian", "Odds": "30-1", "Speed": 79, "Recent Form": 78, "Class": 78, "Distance Fit": 76, "Jockey": 76, "Trainer": 82, "Running Style": "speed", "Stamina": 76, "Wet Track": 52, "Notes": "Longshot."},
    {"Post": 17, "Horse": "Six Speed", "Odds": "50-1", "Speed": 76, "Recent Form": 74, "Class": 72, "Distance Fit": 72, "Jockey": 82, "Trainer": 74, "Running Style": "unknown", "Stamina": 72, "Wet Track": 50, "Notes": "Deep longshot."},
    {"Post": 18, "Horse": "Further Ado", "Odds": "6-1", "Speed": 95, "Recent Form": 96, "Class": 94, "Distance Fit": 93, "Jockey": 94, "Trainer": 95, "Running Style": "closer", "Stamina": 94, "Wet Track": 70, "Notes": "Strong late-run/stamina profile."},
    {"Post": 19, "Horse": "Golden Tempo", "Odds": "30-1", "Speed": 80, "Recent Form": 80, "Class": 78, "Distance Fit": 78, "Jockey": 90, "Trainer": 80, "Running Style": "closer", "Stamina": 80, "Wet Track": 54, "Notes": "Longshot."},
    {"Post": 20, "Horse": "Fulleffort", "Odds": "20-1", "Speed": 88, "Recent Form": 90, "Class": 86, "Distance Fit": 91, "Jockey": 88, "Trainer": 95, "Running Style": "closer", "Stamina": 92, "Wet Track": 62, "Notes": "Stamina/exotics horse."},
]


DEFAULT_EXPERT_AI_ORDER: Dict[str, int] = {
    "Commandment": 1, "Further Ado": 2, "Renegade": 3, "Chief Wallabee": 4,
    "Emerging Market": 5, "The Puma": 6, "Fulleffort": 7, "So Happy": 8,
    "Potente": 9, "Incredibolt": 10,
}


PAST_PERFORMANCES: Dict[str, List[Dict[str, object]]] = {
    "Renegade": [
        {"Date": "2026-03-28", "Track": "Oaklawn Park", "Race": "Arkansas Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 4L", "Beyer": 98, "Jockey": "Irad Ortiz Jr.",
         "Notes": "Career-best Beyer; promoted to morning-line favorite."},
    ],
    "Albus": [
        {"Date": "2026-04-04", "Track": "Aqueduct", "Race": "Wood Memorial (G2)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "",
         "Notes": "Belated graduation; smart Wood Memorial winner."},
    ],
    "Litmus Test": [
        {"Date": "", "Track": "", "Race": "Drew in after late defection", "Distance": "", "Surface": "",
         "Finish": None, "Margin": "", "Beyer": None, "Jockey": "",
         "Notes": "Trained by Bob Baffert. Limited public PP data — import to add."},
    ],
    "Commandment": [
        {"Date": "2026-04-04", "Track": "Gulfstream Park", "Race": "Florida Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "Luis Saez",
         "Notes": "Defeated The Puma and Chief Wallabee."},
        {"Date": "2026-02-28", "Track": "Gulfstream Park", "Race": "Fountain of Youth (G2)", "Distance": "1 1/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by neck", "Beyer": None, "Jockey": "Luis Saez",
         "Notes": "Held off Chief Wallabee."},
        {"Date": "2026-01-03", "Track": "Gulfstream Park", "Race": "Mucho Macho Man Stakes", "Distance": "1 1/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 6 3/4L", "Beyer": None, "Jockey": "Luis Saez",
         "Notes": "Dominant 2026 debut."},
    ],
    "So Happy": [
        {"Date": "2026-04-04", "Track": "Santa Anita Park", "Race": "Santa Anita Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 2 3/4L", "Beyer": None, "Jockey": "Mike Smith",
         "Notes": "Mike Smith aboard at age 60."},
    ],
    "The Puma": [
        {"Date": "2026-04-04", "Track": "Gulfstream Park", "Race": "Florida Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 2, "Margin": "lost to Commandment", "Beyer": None, "Jockey": "",
         "Notes": "Solid runner-up effort behind Commandment."},
    ],
    "Wonder Dean": [
        {"Date": "2026-03", "Track": "Meydan", "Race": "UAE Derby (G2)", "Distance": "1 3/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "",
         "Notes": "Japan-bred; earned points via Middle East road. Career 6-2-2-0."},
    ],
    "Incredibolt": [
        {"Date": "2026-03-14", "Track": "Colonial Downs", "Race": "Virginia Derby", "Distance": "1 1/8 mi", "Surface": "Dirt (1-turn)",
         "Finish": 1, "Margin": "won by 4L", "Beyer": None, "Jockey": "",
         "Notes": "Long layoff into the Derby after this win."},
        {"Date": "2025-10-26", "Track": "Churchill Downs", "Race": "Street Sense Stakes", "Distance": "1 1/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 1 3/4L", "Beyer": None, "Jockey": "",
         "Notes": "Last-to-first juvenile breakthrough; son of Bolt d'Oro."},
    ],
    "Chief Wallabee": [
        {"Date": "2026-04-04", "Track": "Gulfstream Park", "Race": "Florida Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 3, "Margin": "behind Commandment, The Puma", "Beyer": None, "Jockey": "",
         "Notes": "Third Gulfstream meeting with Commandment."},
        {"Date": "2026-02-28", "Track": "Gulfstream Park", "Race": "Fountain of Youth (G2)", "Distance": "1 1/16 mi", "Surface": "Dirt",
         "Finish": 2, "Margin": "lost by neck to Commandment", "Beyer": None, "Jockey": "",
         "Notes": "Narrowly beaten by the eventual Florida Derby winner."},
        {"Date": "2026-01", "Track": "Gulfstream Park", "Race": "Maiden Special Weight (debut)", "Distance": "", "Surface": "Dirt",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "",
         "Notes": "Did not race as a juvenile; impressive debut win."},
    ],
    "Silent Tactic": [
        {"Date": "2026-02", "Track": "Oaklawn Park", "Race": "Southwest Stakes (G3)", "Distance": "1 1/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 3+L", "Beyer": None, "Jockey": "",
         "Notes": "Closed wide off a fast pace. Career 6-2-4-0; never worse than 2nd."},
        {"Date": "2026-01", "Track": "Oaklawn Park", "Race": "Smarty Jones Stakes", "Distance": "1 mi", "Surface": "Dirt",
         "Finish": 2, "Margin": "compromised by pace", "Beyer": None, "Jockey": "",
         "Notes": "Pace-compromised second."},
    ],
    "Potente": [
        {"Date": "2026-04-04", "Track": "Santa Anita Park", "Race": "Santa Anita Derby (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 2, "Margin": "lost to So Happy", "Beyer": None, "Jockey": "",
         "Notes": "Bob Baffert trainee; $2.4M yearling. Career 3-2-1-0."},
    ],
    "Emerging Market": [
        {"Date": "2026-03", "Track": "Fair Grounds", "Race": "Louisiana Derby (G2)", "Distance": "1 3/16 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "",
         "Notes": "Late-running win secured Derby points."},
    ],
    "Pavlovian": [
        {"Date": "", "Track": "", "Race": "Last prep finished in :38 final 3f", "Distance": "", "Surface": "",
         "Finish": None, "Margin": "", "Beyer": None, "Jockey": "",
         "Notes": "Doug O'Neill trainee. Career 10-2-4-1. Detailed PPs not in public recaps."},
    ],
    "Further Ado": [
        {"Date": "2026-04-04", "Track": "Keeneland", "Race": "Blue Grass Stakes (G1)", "Distance": "1 1/8 mi", "Surface": "Dirt",
         "Finish": 1, "Margin": "won by 11L", "Beyer": 106, "Jockey": "John Velazquez",
         "Notes": "Best Beyer in the field. Brad Cox / Velazquez."},
    ],
    "Golden Tempo": [
        {"Date": "", "Track": "Keeneland (training base)", "Race": "Shipped from Keeneland", "Distance": "", "Surface": "",
         "Finish": None, "Margin": "", "Beyer": None, "Jockey": "",
         "Notes": "Cherie DeVaux trainee. Detailed PPs not in public recaps."},
    ],
    "Fulleffort": [
        {"Date": "2026-03", "Track": "Turfway Park", "Race": "Jeff Ruby Steaks (G3)", "Distance": "1 1/8 mi", "Surface": "Synthetic",
         "Finish": 1, "Margin": "won", "Beyer": None, "Jockey": "",
         "Notes": "Brad Cox trainee; works much better over dirt this spring than last year."},
    ],
}


# -----------------------------
# JSON persistence (recommendation #6 + #5)
# -----------------------------

DATA_DIR = Path.home() / "Documents" / "TCPicker"
CARD_FILE = DATA_DIR / "tcpicker_card.json"
EXPERT_FILE = DATA_DIR / "tcpicker_expert_order.json"
PP_FILE = DATA_DIR / "tcpicker_past_performances.json"


def _ensure_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def save_card_to_json(df: pd.DataFrame, race_name: str = "", path: Optional[Path] = None) -> Path:
    """Persist the current race card to disk so it survives a Streamlit restart."""
    _ensure_dir()
    target = path or CARD_FILE
    payload = {
        "race": race_name,
        "saved_at": dt.datetime.now().isoformat(timespec="seconds"),
        "horses": df.to_dict(orient="records"),
    }
    target.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return target


def load_card_from_json(path: Optional[Path] = None) -> Optional[pd.DataFrame]:
    """Return the saved race card as a DataFrame, or None if no save exists."""
    target = path or CARD_FILE
    if not target.exists():
        return None
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
        horses = payload.get("horses", [])
        if not horses:
            return None
        return pd.DataFrame(horses)
    except Exception:
        return None


def save_expert_order(order: Dict[str, int], path: Optional[Path] = None) -> Path:
    """Persist a custom expert/AI ordering."""
    _ensure_dir()
    target = path or EXPERT_FILE
    target.write_text(json.dumps(order, indent=2), encoding="utf-8")
    return target


def load_expert_order(path: Optional[Path] = None) -> Dict[str, int]:
    """Return a saved expert ordering, falling back to the bundled Derby order."""
    target = path or EXPERT_FILE
    if not target.exists():
        return dict(DEFAULT_EXPERT_AI_ORDER)
    try:
        return {str(k): int(v) for k, v in json.loads(target.read_text(encoding="utf-8")).items()}
    except Exception:
        return dict(DEFAULT_EXPERT_AI_ORDER)


def save_past_performances(pp: Dict[str, List[Dict[str, object]]], path: Optional[Path] = None) -> Path:
    _ensure_dir()
    target = path or PP_FILE
    target.write_text(json.dumps(pp, indent=2, default=str), encoding="utf-8")
    return target


def load_past_performances(path: Optional[Path] = None) -> Dict[str, List[Dict[str, object]]]:
    """Return user-imported PP data merged onto the bundled defaults."""
    merged: Dict[str, List[Dict[str, object]]] = {k: list(v) for k, v in PAST_PERFORMANCES.items()}
    target = path or PP_FILE
    if not target.exists():
        return merged
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
        for horse, starts in loaded.items():
            merged.setdefault(horse, []).extend(starts)
        return merged
    except Exception:
        return merged


def get_horse_pps_from(pp_table: Dict[str, List[Dict[str, object]]], horse_name: str) -> pd.DataFrame:
    starts = pp_table.get(horse_name, [])
    if not starts:
        return pd.DataFrame(columns=PP_COLUMNS)
    df = pd.DataFrame(starts)
    for col in PP_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    return df[PP_COLUMNS]


def merge_pp_imports(pp_table: Dict[str, List[Dict[str, object]]], imported: pd.DataFrame) -> int:
    """Merge a user-supplied PP DataFrame into a PP dict in place. Returns rows added."""
    if imported is None or imported.empty or "Horse" not in imported.columns:
        return 0
    added = 0
    for _, row in imported.iterrows():
        horse = str(row["Horse"]).strip()
        if not horse:
            continue
        entry = {col: (row[col] if col in imported.columns and pd.notna(row.get(col, None)) else "") for col in PP_COLUMNS}
        pp_table.setdefault(horse, []).append(entry)
        added += 1
    return added
