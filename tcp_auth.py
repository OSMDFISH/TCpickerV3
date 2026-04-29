from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import random
import time
from pathlib import Path
from typing import Dict, Any

import streamlit as st

USERS_FILE = Path(os.environ.get("TCPICKER_USERS_FILE", "tcpicker_users.json"))
DEFAULT_USERNAME = "TRIPLE CROWN"
DEFAULT_PASSWORD = "RACE#2026!"
PBKDF2_ROUNDS = 200_000
MAX_FAILED_ATTEMPTS = 10
LOCKOUT_SECONDS = 15 * 60


def _hash_password(password: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return "pbkdf2_sha256$%d$%s$%s" % (
        PBKDF2_ROUNDS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, rounds_s, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds_s))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _norm(username: str) -> str:
    return " ".join(str(username or "").strip().upper().split())


def _default_users() -> Dict[str, Any]:
    key = _norm(DEFAULT_USERNAME)
    return {
        key: {
            "username": DEFAULT_USERNAME,
            "password_hash": _hash_password(DEFAULT_PASSWORD),
            "role": "admin",
            "mfa_enabled": False,
            "cell_number": "",
            "failed_attempts": 0,
            "locked_until": 0,
            "must_change_password": False,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
    }


def load_users() -> Dict[str, Any]:
    if not USERS_FILE.exists():
        users = _default_users()
        save_users(users)
        return users
    try:
        with USERS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        # Normalize older files and ensure default user exists.
        users: Dict[str, Any] = {}
        for _, user in data.items():
            name = user.get("username", "")
            if name:
                users[_norm(name)] = user
        if _norm(DEFAULT_USERNAME) not in users:
            users.update(_default_users())
            save_users(users)
        return users
    except Exception:
        users = _default_users()
        save_users(users)
        return users


def save_users(users: Dict[str, Any]) -> None:
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with USERS_FILE.open("w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)


def _init_session() -> None:
    st.session_state.setdefault("authenticated", False)
    st.session_state.setdefault("username", "")
    st.session_state.setdefault("role", "")
    st.session_state.setdefault("must_change_password", False)


def _show_login() -> None:
    st.title("TCPicker Login")
    st.caption("Enter your username and password.")
    with st.form("tcpicker_login_form", clear_on_submit=False):
        username = st.text_input("Username", value="")
        password = st.text_input("Password", value="", type="password")
        submitted = st.form_submit_button("Login", use_container_width=True)

    if not submitted:
        st.stop()

    users = load_users()
    key = _norm(username)
    user = users.get(key)
    now = int(time.time())

    if not user:
        st.error("Invalid username or password.")
        st.stop()

    locked_until = int(user.get("locked_until", 0) or 0)
    if locked_until > now:
        mins = max(1, int((locked_until - now) / 60))
        st.error(f"Account locked. Try again in about {mins} minute(s).")
        st.stop()

    if not _verify_password(password, user.get("password_hash", "")):
        user["failed_attempts"] = int(user.get("failed_attempts", 0) or 0) + 1
        if user["failed_attempts"] >= MAX_FAILED_ATTEMPTS:
            user["locked_until"] = now + LOCKOUT_SECONDS
            user["failed_attempts"] = 0
        users[key] = user
        save_users(users)
        st.error("Invalid username or password.")
        st.stop()

    user["failed_attempts"] = 0
    user["locked_until"] = 0
    users[key] = user
    save_users(users)

    # Optional simple MFA placeholder. Real SMS should be wired to Twilio in production.
    if user.get("mfa_enabled"):
        if "mfa_code" not in st.session_state:
            st.session_state["mfa_code"] = f"{random.randint(100000, 999999)}"
            st.info("MFA is enabled. SMS delivery is not configured in this local module, so the test code is shown below.")
            st.code(st.session_state["mfa_code"])
        entered = st.text_input("6-digit MFA code", key="mfa_entered")
        if st.button("Verify MFA", use_container_width=True):
            if entered == st.session_state.get("mfa_code"):
                st.session_state.pop("mfa_code", None)
            else:
                st.error("Invalid MFA code.")
                st.stop()
        else:
            st.stop()

    st.session_state["authenticated"] = True
    st.session_state["username"] = user.get("username", username)
    st.session_state["role"] = user.get("role", "user")
    st.session_state["must_change_password"] = bool(user.get("must_change_password", False))
    st.rerun()


def require_login() -> None:
    _init_session()
    if not st.session_state.get("authenticated"):
        _show_login()


def render_user_admin_tab() -> None:
    st.subheader("User Administration")
    if st.session_state.get("role") != "admin":
        st.warning("Admin access required.")
        return

    users = load_users()
    rows = []
    for user in users.values():
        rows.append({
            "Username": user.get("username", ""),
            "Role": user.get("role", "user"),
            "MFA Enabled": bool(user.get("mfa_enabled", False)),
            "Cell Number": user.get("cell_number", ""),
            "Failed Attempts": int(user.get("failed_attempts", 0) or 0),
            "Locked": int(user.get("locked_until", 0) or 0) > int(time.time()),
        })
    st.dataframe(rows, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### Add or update user")
    with st.form("add_update_user"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        role = st.selectbox("Role", ["user", "admin"], index=0)
        mfa_enabled = st.checkbox("Enable MFA", value=False)
        cell_number = st.text_input("Cell number", value="")
        submitted = st.form_submit_button("Save User", use_container_width=True)

    if submitted:
        if not username.strip():
            st.error("Username is required.")
            return
        key = _norm(username)
        existing = users.get(key, {})
        if not password and not existing:
            st.error("Password is required for a new user.")
            return
        users[key] = {
            "username": username.strip(),
            "password_hash": _hash_password(password) if password else existing.get("password_hash"),
            "role": role,
            "mfa_enabled": bool(mfa_enabled),
            "cell_number": cell_number.strip(),
            "failed_attempts": 0,
            "locked_until": 0,
            "must_change_password": False,
            "created_at": existing.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S")),
        }
        save_users(users)
        st.success("User saved.")
        st.rerun()

    st.divider()
    st.markdown("#### Reset default admin")
    if st.button("Reset default TRIPLE CROWN admin password", use_container_width=True):
        users[_norm(DEFAULT_USERNAME)] = _default_users()[_norm(DEFAULT_USERNAME)]
        save_users(users)
        st.success("Default admin reset. Username: TRIPLE CROWN")
