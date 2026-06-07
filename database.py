# database.py
from __future__ import annotations

import os
import random
import sqlite3
import unicodedata
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cieszyn_rp.db"

ZAROBKI_PRACA = {
    "Obywatel": 0,
    "Policjant/ka": 6000,
    "Komendant Policji": 8000,
    "Pogotowie Ratunkowe": 6000,
    "Prezes Szpitala": 8000,
    "Straż Pożarna": 6000,
    "Generał Brygadier": 8000,
    "Pomoc Drogowa": 5000,
    "Szef Pomocy Drogowej": 8000,
    "Adwokat": 7000,
    "Prokurator": 8000,
    "Sędzia": 8000,
    "Prezes Sądu Rejonowego": 8000,
    "Prezydent Miasta Cieszyn": 8000,
    "Firma": 5000,
}

def normalize_text(value: str) -> str:
    value = (value or "").strip().lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = "".join(ch for ch in value if ch.isalnum())
    return value

def make_gmail(imie: str, nazwisko: str) -> str:
    base = f"{normalize_text(imie)}{normalize_text(nazwisko)}"
    if not base:
        base = f"user{random.randint(1000,9999)}"
    return f"{base}@gmail.com"

def make_account_number(existing: set[str]) -> str:
    while True:
        nr = f"{random.randint(100000, 999999)}"
        if nr not in existing:
            return nr

def table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}

def ensure_column(cursor, table_name: str, col_name: str, col_def: str):
    cols = table_columns(cursor, table_name)
    if col_name not in cols:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")

def ensure_tables(cursor):
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        login TEXT UNIQUE NOT NULL,
        haslo TEXT NOT NULL,
        imie TEXT NOT NULL,
        nazwisko TEXT NOT NULL,
        plec TEXT NOT NULL,
        discord_id TEXT UNIQUE NOT NULL,
        data_urodzenia TEXT NOT NULL,
        wzrost INTEGER NOT NULL,
        narodowosc TEXT DEFAULT 'Polska',
        nick_roblox TEXT NOT NULL,
        pesel TEXT UNIQUE NOT NULL,
        status TEXT DEFAULT 'pending',
        odrzucenie_powod TEXT,
        saldo INTEGER DEFAULT 10000,
        praca TEXT DEFAULT 'Obywatel',
        praca_2 TEXT DEFAULT 'Brak',
        police_rank TEXT DEFAULT 'Posterunkowy',
        police_service_minutes INTEGER DEFAULT 0,
        police_points INTEGER DEFAULT 0,
        police_pluses INTEGER DEFAULT 0,
        police_minuses INTEGER DEFAULT 0,
        police_last_reset_at TEXT,
        police_service_seconds INTEGER DEFAULT 0,
        police_duty_status TEXT DEFAULT 'off',
        police_duty_started_at TEXT,
        police_duty_last_tick_at TEXT,
        police_duty_last_heartbeat_at TEXT,
        police_duty_session_seconds INTEGER DEFAULT 0,
        justice_service_minutes INTEGER DEFAULT 0,
        justice_service_seconds INTEGER DEFAULT 0,
        justice_duty_status TEXT DEFAULT 'off',
        justice_duty_started_at TEXT,
        justice_duty_last_tick_at TEXT,
        justice_duty_last_heartbeat_at TEXT,
        justice_duty_session_seconds INTEGER DEFAULT 0,
        justice_last_reset_at TEXT,
        lawyer_calls_reset_at TEXT,
        prison_rank TEXT DEFAULT 'szeregowy SW',
        prison_service_minutes INTEGER DEFAULT 0,
        prison_service_seconds INTEGER DEFAULT 0,
        prison_pluses INTEGER DEFAULT 0,
        prison_minuses INTEGER DEFAULT 0,
        prison_last_reset_at TEXT,
        prison_duty_status TEXT DEFAULT 'off',
        prison_duty_started_at TEXT,
        prison_duty_last_tick_at TEXT,
        prison_duty_last_heartbeat_at TEXT,
        prison_duty_session_seconds INTEGER DEFAULT 0,
        prison_calls_reset_at TEXT,
        prm_rank TEXT DEFAULT 'Ratownik medyczny',
        prm_service_minutes INTEGER DEFAULT 0,
        prm_service_seconds INTEGER DEFAULT 0,
        prm_pluses INTEGER DEFAULT 0,
        prm_minuses INTEGER DEFAULT 0,
        prm_last_reset_at TEXT,
        prm_duty_status TEXT DEFAULT 'off',
        prm_duty_started_at TEXT,
        prm_duty_last_tick_at TEXT,
        prm_duty_last_heartbeat_at TEXT,
        prm_duty_session_seconds INTEGER DEFAULT 0,
        psp_rank TEXT DEFAULT 'Służba Przygotowawcza',
        psp_service_minutes INTEGER DEFAULT 0,
        psp_service_seconds INTEGER DEFAULT 0,
        psp_pluses INTEGER DEFAULT 0,
        psp_minuses INTEGER DEFAULT 0,
        psp_last_reset_at TEXT,
        psp_duty_status TEXT DEFAULT 'off',
        psp_duty_started_at TEXT,
        psp_duty_last_tick_at TEXT,
        psp_duty_last_heartbeat_at TEXT,
        psp_duty_session_seconds INTEGER DEFAULT 0,
        last_work TEXT,
        last_dorywcza TEXT,
        last_collect TEXT,
        last_proof_at TEXT,
        last_driving_license_at TEXT,
        nr_konta TEXT UNIQUE,
        gmail TEXT UNIQUE,
        inventory_json TEXT,
        safe_inventory_json TEXT,
        driving_license_json TEXT,
        blocked INTEGER DEFAULT 0,
        block_reason TEXT,
        created_at TEXT,
        submitted_at TEXT,
        reviewed_at TEXT,
        archived_at TEXT,
        reviewed_by_discord_id TEXT,
        reviewed_by_login TEXT,
        review_action TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user_id INTEGER NOT NULL,
        to_user_id INTEGER NOT NULL,
        from_account TEXT NOT NULL,
        to_account TEXT NOT NULL,
        sender_name TEXT NOT NULL,
        recipient_name TEXT NOT NULL,
        title TEXT NOT NULL,
        message TEXT,
        amount INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)


    cursor.execute("""
    CREATE TABLE IF NOT EXISTS crypto_holdings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        quantity REAL DEFAULT 0,
        total_cost REAL DEFAULT 0,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, symbol)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS crypto_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        side TEXT NOT NULL,
        quantity REAL NOT NULL,
        price REAL NOT NULL,
        amount_pln INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mail_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_user_id INTEGER,
        recipient_user_id INTEGER NOT NULL,
        sender_name TEXT NOT NULL,
        recipient_name TEXT NOT NULL,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        is_read INTEGER DEFAULT 0,
        is_system INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mail_blocks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        blocker_user_id INTEGER NOT NULL,
        blocked_user_id INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS social_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        channel TEXT NOT NULL DEFAULT 'darkweb',
        platform TEXT NOT NULL,
        sender_user_id INTEGER NOT NULL,
        recipient_user_id INTEGER NOT NULL,
        sender_label TEXT NOT NULL,
        recipient_label TEXT NOT NULL,
        body TEXT NOT NULL,
        image_url TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS document_archive (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        imie TEXT NOT NULL,
        nazwisko TEXT NOT NULL,
        login TEXT NOT NULL,
        decision TEXT NOT NULL,
        reason TEXT,
        decided_by_name TEXT NOT NULL,
        decided_by_discord_id TEXT NOT NULL,
        decided_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS driving_license_exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        imie TEXT NOT NULL,
        nazwisko TEXT NOT NULL,
        login TEXT NOT NULL,
        pesel TEXT NOT NULL,
        category TEXT NOT NULL,
        price INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft',
        questions_json TEXT NOT NULL,
        answers_json TEXT,
        reason TEXT,
        reviewed_by_name TEXT,
        reviewed_by_discord_id TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        submitted_at TEXT,
        reviewed_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        author_rank TEXT NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        sent_to_discord_at TEXT,
        sent_by_user_id INTEGER,
        sent_by_name TEXT,
        viewed_at TEXT,
        viewed_by_user_id INTEGER,
        viewed_by_name TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_rank TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        applicant_user_id INTEGER NOT NULL,
        applicant_name TEXT NOT NULL,
        applicant_login TEXT NOT NULL,
        applicant_pesel TEXT NOT NULL,
        department TEXT NOT NULL DEFAULT 'KPP',
        target_role TEXT,
        writing_seconds INTEGER DEFAULT 0,
        answers_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        reason TEXT,
        reviewed_by_user_id INTEGER,
        reviewed_by_name TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_service_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        officer_name TEXT NOT NULL,
        officer_login TEXT NOT NULL,
        officer_rank TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        worked_seconds INTEGER DEFAULT 0,
        worked_minutes INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS justice_service_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        employee_name TEXT NOT NULL,
        employee_login TEXT NOT NULL,
        employee_role TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        worked_seconds INTEGER DEFAULT 0,
        worked_minutes INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS psp_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS psp_service_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        employee_name TEXT NOT NULL,
        employee_login TEXT NOT NULL,
        employee_rank TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        worked_seconds INTEGER DEFAULT 0,
        worked_minutes INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        author_rank TEXT NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        viewed_at TEXT,
        viewed_by_user_id INTEGER,
        viewed_by_name TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_faction_account (
        id INTEGER PRIMARY KEY,
        balance INTEGER DEFAULT 100000,
        medykamenty INTEGER DEFAULT 0,
        inventory_json TEXT DEFAULT '{}',
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    INSERT OR IGNORE INTO prm_faction_account (id, balance, medykamenty, inventory_json, updated_at)
    VALUES (1, 100000, 0, '{}', CURRENT_TIMESTAMP)
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_bank_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entry_type TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        amount INTEGER NOT NULL,
        balance_after INTEGER NOT NULL,
        actor_user_id INTEGER,
        actor_name TEXT,
        actor_login TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_number TEXT UNIQUE NOT NULL,
        patient_user_id INTEGER NOT NULL,
        patient_name TEXT NOT NULL,
        patient_login TEXT NOT NULL,
        patient_pesel TEXT NOT NULL,
        issuer_user_id INTEGER NOT NULL,
        issuer_name TEXT NOT NULL,
        issuer_login TEXT NOT NULL,
        issuer_rank TEXT NOT NULL,
        reason_code TEXT NOT NULL,
        unit_cost INTEGER NOT NULL,
        total_amount INTEGER NOT NULL,
        payment_status TEXT DEFAULT 'zapłacony',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prm_service_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        employee_name TEXT NOT NULL,
        employee_login TEXT NOT NULL,
        employee_rank TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        worked_seconds INTEGER DEFAULT 0,
        worked_minutes INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prison_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prison_service_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        employee_name TEXT NOT NULL,
        employee_login TEXT NOT NULL,
        employee_rank TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        worked_seconds INTEGER DEFAULT 0,
        worked_minutes INTEGER DEFAULT 0
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS prison_calls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        requested_by_user_id INTEGER NOT NULL,
        requested_by_name TEXT NOT NULL,
        requested_by_login TEXT NOT NULL,
        requested_by_rank TEXT NOT NULL,
        accepted_by_user_id INTEGER,
        accepted_by_name TEXT,
        accepted_by_login TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        accepted_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS court_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        author_user_id INTEGER NOT NULL,
        author_name TEXT NOT NULL,
        author_login TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS lawyer_calls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        requested_by_user_id INTEGER NOT NULL,
        requested_by_name TEXT NOT NULL,
        requested_by_login TEXT NOT NULL,
        requested_by_rank TEXT NOT NULL,
        accepted_by_user_id INTEGER,
        accepted_by_name TEXT,
        accepted_by_login TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        accepted_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_mandates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        citizen_user_id INTEGER NOT NULL,
        citizen_name TEXT NOT NULL,
        citizen_login TEXT NOT NULL,
        citizen_pesel TEXT NOT NULL,
        officer_user_id INTEGER NOT NULL,
        officer_name TEXT NOT NULL,
        officer_login TEXT NOT NULL,
        officer_rank TEXT NOT NULL,
        amount INTEGER NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS police_charges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        citizen_user_id INTEGER NOT NULL,
        citizen_name TEXT NOT NULL,
        citizen_login TEXT NOT NULL,
        citizen_pesel TEXT NOT NULL,
        officer_user_id INTEGER NOT NULL,
        officer_name TEXT NOT NULL,
        officer_login TEXT NOT NULL,
        officer_rank TEXT NOT NULL,
        detention_time TEXT NOT NULL,
        fine_amount INTEGER DEFAULT 0,
        reason TEXT NOT NULL,
        confiscations TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS application_status (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        department TEXT UNIQUE NOT NULL,
        status TEXT NOT NULL DEFAULT 'OTWARTE'
    )
    """)

def backfill_users(cursor):
    cursor.execute("SELECT id, imie, nazwisko, saldo, praca, nr_konta, gmail, blocked, driving_license_json, praca_2, police_rank, police_service_minutes, police_points, police_pluses, police_minuses, police_service_seconds, police_duty_status, police_duty_session_seconds FROM user")
    rows = cursor.fetchall()
    existing_accounts = set()
    existing_gmails = set()

    for row in rows:
        if row[5]:
            existing_accounts.add(str(row[5]))
        if row[6]:
            existing_gmails.add(str(row[6]))

    for user_id, imie, nazwisko, saldo, praca, nr_konta, gmail, blocked, driving_license_json, praca_2, police_rank, police_service_minutes, police_points, police_pluses, police_minuses, police_service_seconds, police_duty_status, police_duty_session_seconds in rows:
        if not nr_konta:
            new_nr = make_account_number(existing_accounts)
            existing_accounts.add(new_nr)
            cursor.execute("UPDATE user SET nr_konta=? WHERE id=?", (new_nr, user_id))

        if not gmail:
            base = make_gmail(imie or "", nazwisko or "")
            candidate = base
            idx = 1
            while candidate in existing_gmails:
                candidate = base.replace("@gmail.com", f"{idx}@gmail.com")
                idx += 1
            existing_gmails.add(candidate)
            cursor.execute("UPDATE user SET gmail=? WHERE id=?", (candidate, user_id))

        if saldo is None:
            cursor.execute("UPDATE user SET saldo=10000 WHERE id=?", (user_id,))

        if not praca:
            cursor.execute("UPDATE user SET praca='Obywatel' WHERE id=?", (user_id,))

        is_police = praca in ('Policjant/ka', 'Komendant Policji') or praca_2 in ('Policjant/ka', 'Komendant Policji')
        if is_police and not police_rank:
            default_rank = 'Komendant' if praca == 'Komendant Policji' or praca_2 == 'Komendant Policji' else 'Posterunkowy'
            cursor.execute("UPDATE user SET police_rank=? WHERE id=?", (default_rank, user_id))

        if police_service_minutes is None:
            cursor.execute("UPDATE user SET police_service_minutes=0 WHERE id=?", (user_id,))
            police_service_minutes = 0

        if police_service_seconds is None or int(police_service_seconds or 0) == 0:
            cursor.execute("UPDATE user SET police_service_seconds=? WHERE id=?", (int(police_service_minutes or 0) * 60, user_id))

        if not police_duty_status:
            cursor.execute("UPDATE user SET police_duty_status='off' WHERE id=?", (user_id,))

        if police_duty_session_seconds is None:
            cursor.execute("UPDATE user SET police_duty_session_seconds=0 WHERE id=?", (user_id,))

        if police_pluses is None:
            cursor.execute("UPDATE user SET police_pluses=COALESCE(police_points, 0) WHERE id=?", (user_id,))

        if police_minuses is None:
            cursor.execute("UPDATE user SET police_minuses=0 WHERE id=?", (user_id,))

        if police_points is None:
            cursor.execute("UPDATE user SET police_points=COALESCE(police_pluses, 0) WHERE id=?", (user_id,))

        if police_pluses is None:
            cursor.execute("UPDATE user SET police_pluses=COALESCE(police_points, 0) WHERE id=?", (user_id,))

        if police_minuses is None:
            cursor.execute("UPDATE user SET police_minuses=0 WHERE id=?", (user_id,))

        if blocked is None:
            cursor.execute("UPDATE user SET blocked=0 WHERE id=?", (user_id,))

        if not driving_license_json:
            cursor.execute("UPDATE user SET driving_license_json='{""categories"": {}}' WHERE id=?", (user_id,))

def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    ensure_tables(cur)

    ensure_column(cur, "user", "nr_konta", "TEXT")
    ensure_column(cur, "user", "gmail", "TEXT")
    ensure_column(cur, "user", "inventory_json", "TEXT")
    ensure_column(cur, "user", "safe_inventory_json", "TEXT")
    ensure_column(cur, "user", "driving_license_json", "TEXT")
    ensure_column(cur, "user", "driving_license_json", "TEXT")
    ensure_column(cur, "user", "darkweb_nick", "TEXT")
    ensure_column(cur, "user", "twitter_handle", "TEXT")
    ensure_column(cur, "user", "instagram_avatar", "TEXT")
    ensure_column(cur, "user", "document_revoked", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "document_revoked_at", "TEXT")
    ensure_column(cur, "user", "blocked", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "block_reason", "TEXT")
    ensure_column(cur, "user", "created_at", "TEXT")
    ensure_column(cur, "user", "submitted_at", "TEXT")
    ensure_column(cur, "user", "reviewed_at", "TEXT")
    ensure_column(cur, "user", "archived_at", "TEXT")
    ensure_column(cur, "user", "reviewed_by_discord_id", "TEXT")
    ensure_column(cur, "user", "reviewed_by_login", "TEXT")
    ensure_column(cur, "user", "review_action", "TEXT")
    ensure_column(cur, "user", "praca_2", "TEXT DEFAULT 'Brak'")
    ensure_column(cur, "user", "police_rank", "TEXT DEFAULT 'Posterunkowy'")
    ensure_column(cur, "user", "police_service_minutes", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "police_points", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "police_pluses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "police_minuses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "police_last_reset_at", "TEXT")
    ensure_column(cur, "user", "police_service_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "police_duty_status", "TEXT DEFAULT 'off'")
    ensure_column(cur, "user", "police_duty_started_at", "TEXT")
    ensure_column(cur, "user", "police_duty_last_tick_at", "TEXT")
    ensure_column(cur, "user", "police_duty_last_heartbeat_at", "TEXT")
    ensure_column(cur, "user", "police_duty_session_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "justice_service_minutes", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "justice_service_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "justice_duty_status", "TEXT DEFAULT 'off'")
    ensure_column(cur, "user", "justice_duty_started_at", "TEXT")
    ensure_column(cur, "user", "justice_duty_last_tick_at", "TEXT")
    ensure_column(cur, "user", "justice_duty_last_heartbeat_at", "TEXT")
    ensure_column(cur, "user", "justice_duty_session_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "justice_last_reset_at", "TEXT")
    ensure_column(cur, "user", "lawyer_calls_reset_at", "TEXT")
    ensure_column(cur, "user", "prison_rank", "TEXT DEFAULT 'szeregowy SW'")
    ensure_column(cur, "user", "prison_service_minutes", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prison_service_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prison_pluses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prison_minuses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prison_last_reset_at", "TEXT")
    ensure_column(cur, "user", "prison_duty_status", "TEXT DEFAULT 'off'")
    ensure_column(cur, "user", "prison_duty_started_at", "TEXT")
    ensure_column(cur, "user", "prison_duty_last_tick_at", "TEXT")
    ensure_column(cur, "user", "prison_duty_last_heartbeat_at", "TEXT")
    ensure_column(cur, "user", "prison_duty_session_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prison_calls_reset_at", "TEXT")
    ensure_column(cur, "user", "prm_rank", "TEXT DEFAULT 'Ratownik medyczny'")
    ensure_column(cur, "user", "prm_service_minutes", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prm_service_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prm_pluses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prm_minuses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "prm_last_reset_at", "TEXT")
    ensure_column(cur, "user", "prm_duty_status", "TEXT DEFAULT 'off'")
    ensure_column(cur, "user", "prm_duty_started_at", "TEXT")
    ensure_column(cur, "user", "prm_duty_last_tick_at", "TEXT")
    ensure_column(cur, "user", "prm_duty_last_heartbeat_at", "TEXT")
    ensure_column(cur, "user", "prm_duty_session_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "psp_rank", "TEXT DEFAULT 'Służba Przygotowawcza'")
    ensure_column(cur, "user", "psp_service_minutes", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "psp_service_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "psp_pluses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "psp_minuses", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "psp_last_reset_at", "TEXT")
    ensure_column(cur, "user", "psp_duty_status", "TEXT DEFAULT 'off'")
    ensure_column(cur, "user", "psp_duty_started_at", "TEXT")
    ensure_column(cur, "user", "psp_duty_last_tick_at", "TEXT")
    ensure_column(cur, "user", "psp_duty_last_heartbeat_at", "TEXT")
    ensure_column(cur, "user", "psp_duty_session_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "user", "last_work", "TEXT")
    ensure_column(cur, "user", "last_dorywcza", "TEXT")
    ensure_column(cur, "user", "last_collect", "TEXT")
    ensure_column(cur, "user", "last_proof_at", "TEXT")
    ensure_column(cur, "user", "last_driving_license_at", "TEXT")

    ensure_column(cur, "police_reports", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_reports", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_reports", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_reports", "author_rank", "TEXT DEFAULT 'Posterunkowy'")
    ensure_column(cur, "police_reports", "title", "TEXT DEFAULT 'Raport służbowy'")
    ensure_column(cur, "police_reports", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "police_reports", "created_at", "TEXT")
    ensure_column(cur, "police_reports", "sent_to_discord_at", "TEXT")
    ensure_column(cur, "police_reports", "sent_by_user_id", "INTEGER")
    ensure_column(cur, "police_reports", "sent_by_name", "TEXT")
    ensure_column(cur, "police_reports", "viewed_at", "TEXT")
    ensure_column(cur, "police_reports", "viewed_by_user_id", "INTEGER")
    ensure_column(cur, "police_reports", "viewed_by_name", "TEXT")
    cur.execute("DELETE FROM police_reports WHERE datetime(created_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "police_announcements", "title", "TEXT DEFAULT 'Ogłoszenie policyjne'")
    ensure_column(cur, "police_announcements", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "police_announcements", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_announcements", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_announcements", "author_rank", "TEXT DEFAULT 'Komendant'")
    ensure_column(cur, "police_announcements", "created_at", "TEXT")

    ensure_column(cur, "police_service_sessions", "user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_service_sessions", "officer_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_service_sessions", "officer_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_service_sessions", "officer_rank", "TEXT DEFAULT 'Posterunkowy'")
    ensure_column(cur, "police_service_sessions", "started_at", "TEXT")
    ensure_column(cur, "police_service_sessions", "ended_at", "TEXT")
    ensure_column(cur, "police_service_sessions", "worked_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_service_sessions", "worked_minutes", "INTEGER DEFAULT 0")
    cur.execute("DELETE FROM police_service_sessions WHERE datetime(ended_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "justice_service_sessions", "user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "justice_service_sessions", "employee_name", "TEXT DEFAULT ''")
    ensure_column(cur, "justice_service_sessions", "employee_login", "TEXT DEFAULT ''")
    ensure_column(cur, "justice_service_sessions", "employee_role", "TEXT DEFAULT ''")
    ensure_column(cur, "justice_service_sessions", "started_at", "TEXT")
    ensure_column(cur, "justice_service_sessions", "ended_at", "TEXT")
    ensure_column(cur, "justice_service_sessions", "worked_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "justice_service_sessions", "worked_minutes", "INTEGER DEFAULT 0")
    cur.execute("DELETE FROM justice_service_sessions WHERE datetime(ended_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "lawyer_calls", "location", "TEXT DEFAULT ''")
    ensure_column(cur, "lawyer_calls", "status", "TEXT DEFAULT 'pending'")
    ensure_column(cur, "lawyer_calls", "requested_by_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "lawyer_calls", "requested_by_name", "TEXT DEFAULT ''")
    ensure_column(cur, "lawyer_calls", "requested_by_login", "TEXT DEFAULT ''")
    ensure_column(cur, "lawyer_calls", "requested_by_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "lawyer_calls", "accepted_by_user_id", "INTEGER")
    ensure_column(cur, "lawyer_calls", "accepted_by_name", "TEXT")
    ensure_column(cur, "lawyer_calls", "accepted_by_login", "TEXT")
    ensure_column(cur, "lawyer_calls", "created_at", "TEXT")
    ensure_column(cur, "lawyer_calls", "accepted_at", "TEXT")

    ensure_column(cur, "court_announcements", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "court_announcements", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "court_announcements", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "court_announcements", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "court_announcements", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_announcements", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_announcements", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_announcements", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "psp_announcements", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_announcements", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_announcements", "created_at", "TEXT")
    cur.execute("DELETE FROM psp_announcements WHERE datetime(created_at) < datetime('now', '-30 days')")

    ensure_column(cur, "psp_service_sessions", "user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "psp_service_sessions", "employee_name", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_service_sessions", "employee_login", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_service_sessions", "employee_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "psp_service_sessions", "started_at", "TEXT")
    ensure_column(cur, "psp_service_sessions", "ended_at", "TEXT")
    ensure_column(cur, "psp_service_sessions", "worked_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "psp_service_sessions", "worked_minutes", "INTEGER DEFAULT 0")
    cur.execute("DELETE FROM psp_service_sessions WHERE datetime(ended_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "prm_reports", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_reports", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_reports", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_reports", "author_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_reports", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_reports", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_reports", "created_at", "TEXT")
    ensure_column(cur, "prm_reports", "viewed_at", "TEXT")
    ensure_column(cur, "prm_reports", "viewed_by_user_id", "INTEGER")
    ensure_column(cur, "prm_reports", "viewed_by_name", "TEXT")
    cur.execute("DELETE FROM prm_reports WHERE datetime(created_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "prm_faction_account", "balance", "INTEGER DEFAULT 100000")
    ensure_column(cur, "prm_faction_account", "medykamenty", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_faction_account", "inventory_json", "TEXT DEFAULT '{}'")
    ensure_column(cur, "prm_faction_account", "updated_at", "TEXT")
    cur.execute("""
        INSERT OR IGNORE INTO prm_faction_account (id, balance, medykamenty, inventory_json, updated_at)
        VALUES (1, 100000, 0, '{}', CURRENT_TIMESTAMP)
    """)

    ensure_column(cur, "prm_bank_entries", "entry_type", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_bank_entries", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_bank_entries", "description", "TEXT")
    ensure_column(cur, "prm_bank_entries", "amount", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_bank_entries", "balance_after", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_bank_entries", "actor_user_id", "INTEGER")
    ensure_column(cur, "prm_bank_entries", "actor_name", "TEXT")
    ensure_column(cur, "prm_bank_entries", "actor_login", "TEXT")
    ensure_column(cur, "prm_bank_entries", "created_at", "TEXT")

    ensure_column(cur, "prm_invoices", "invoice_number", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "patient_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_invoices", "patient_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "patient_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "patient_pesel", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "issuer_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_invoices", "issuer_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "issuer_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "issuer_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "reason_code", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_invoices", "unit_cost", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_invoices", "total_amount", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_invoices", "payment_status", "TEXT DEFAULT 'zapłacony'")
    ensure_column(cur, "prm_invoices", "created_at", "TEXT")

    ensure_column(cur, "prm_announcements", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_announcements", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_announcements", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_announcements", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_announcements", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_announcements", "created_at", "TEXT")
    cur.execute("DELETE FROM prm_announcements WHERE datetime(created_at) < datetime('now', '-30 days')")

    ensure_column(cur, "prm_service_sessions", "user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_service_sessions", "employee_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_service_sessions", "employee_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_service_sessions", "employee_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "prm_service_sessions", "started_at", "TEXT")
    ensure_column(cur, "prm_service_sessions", "ended_at", "TEXT")
    ensure_column(cur, "prm_service_sessions", "worked_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "prm_service_sessions", "worked_minutes", "INTEGER DEFAULT 0")
    cur.execute("DELETE FROM prm_service_sessions WHERE datetime(ended_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "prison_announcements", "title", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_announcements", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_announcements", "author_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prison_announcements", "author_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_announcements", "author_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_announcements", "created_at", "TEXT")
    cur.execute("DELETE FROM prison_announcements WHERE datetime(created_at) < datetime('now', '-30 days')")

    ensure_column(cur, "prison_service_sessions", "user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prison_service_sessions", "employee_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_service_sessions", "employee_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_service_sessions", "employee_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_service_sessions", "started_at", "TEXT")
    ensure_column(cur, "prison_service_sessions", "ended_at", "TEXT")
    ensure_column(cur, "prison_service_sessions", "worked_seconds", "INTEGER DEFAULT 0")
    ensure_column(cur, "prison_service_sessions", "worked_minutes", "INTEGER DEFAULT 0")
    cur.execute("DELETE FROM prison_service_sessions WHERE datetime(ended_at) < datetime('now', '-24 hours')")

    ensure_column(cur, "prison_calls", "location", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_calls", "status", "TEXT DEFAULT 'pending'")
    ensure_column(cur, "prison_calls", "requested_by_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "prison_calls", "requested_by_name", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_calls", "requested_by_login", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_calls", "requested_by_rank", "TEXT DEFAULT ''")
    ensure_column(cur, "prison_calls", "accepted_by_user_id", "INTEGER")
    ensure_column(cur, "prison_calls", "accepted_by_name", "TEXT")
    ensure_column(cur, "prison_calls", "accepted_by_login", "TEXT")
    ensure_column(cur, "prison_calls", "created_at", "TEXT")
    ensure_column(cur, "prison_calls", "accepted_at", "TEXT")

    ensure_column(cur, "court_announcements", "created_at", "TEXT")
    cur.execute("DELETE FROM court_announcements WHERE datetime(created_at) < datetime('now', '-30 days')")

    ensure_column(cur, "police_applications", "target_role", "TEXT")
    ensure_column(cur, "police_applications", "writing_seconds", "INTEGER DEFAULT 0")

    ensure_column(cur, "police_mandates", "citizen_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_mandates", "citizen_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "citizen_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "citizen_pesel", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "officer_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_mandates", "officer_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "officer_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "officer_rank", "TEXT DEFAULT 'Posterunkowy'")
    ensure_column(cur, "police_mandates", "amount", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_mandates", "reason", "TEXT DEFAULT ''")
    ensure_column(cur, "police_mandates", "created_at", "TEXT")

    ensure_column(cur, "police_charges", "citizen_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_charges", "citizen_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "citizen_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "citizen_pesel", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "officer_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_charges", "officer_name", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "officer_login", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "officer_rank", "TEXT DEFAULT 'Posterunkowy'")
    ensure_column(cur, "police_charges", "detention_time", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "fine_amount", "INTEGER DEFAULT 0")
    ensure_column(cur, "police_charges", "reason", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "confiscations", "TEXT DEFAULT ''")
    ensure_column(cur, "police_charges", "created_at", "TEXT")

    ensure_column(cur, "social_messages", "channel", "TEXT NOT NULL DEFAULT 'darkweb'")
    ensure_column(cur, "social_messages", "platform", "TEXT DEFAULT 'darkweb'")
    ensure_column(cur, "social_messages", "sender_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "social_messages", "recipient_user_id", "INTEGER DEFAULT 0")
    ensure_column(cur, "social_messages", "sender_label", "TEXT DEFAULT ''")
    ensure_column(cur, "social_messages", "recipient_label", "TEXT DEFAULT ''")
    ensure_column(cur, "social_messages", "body", "TEXT DEFAULT ''")
    ensure_column(cur, "social_messages", "image_url", "TEXT")
    ensure_column(cur, "social_messages", "created_at", "TEXT")

    ensure_column(cur, "crypto_holdings", "quantity", "REAL DEFAULT 0")
    ensure_column(cur, "crypto_holdings", "total_cost", "REAL DEFAULT 0")
    ensure_column(cur, "crypto_holdings", "updated_at", "TEXT")
    ensure_column(cur, "crypto_trades", "price", "REAL DEFAULT 0")
    ensure_column(cur, "crypto_trades", "amount_pln", "INTEGER DEFAULT 0")


    application_statuses = [
        ("KPP", "OTWARTE"),
        ("SAD", "OTWARTE"),
        ("SW", "OTWARTE"),
        ("PRM", "OTWARTE"),
        ("PSP", "OTWARTE"),
        ("PD", "OTWARTE"),
        ("FIRMA", "OTWARTE"),
    ]
    cur.executemany(
        "INSERT OR IGNORE INTO application_status (department, status) VALUES (?, ?)",
        application_statuses,
    )

    # Upewnij się, że discord_id nie powtarza się w nowych bazach.
    cur.execute("SELECT discord_id, COUNT(*) FROM user WHERE discord_id IS NOT NULL AND discord_id != '' GROUP BY discord_id HAVING COUNT(*) > 1 LIMIT 1")
    duplicate_discord = cur.fetchone()
    if duplicate_discord:
        print(f"[WARN] W bazie istnieje już zduplikowany discord_id: {duplicate_discord[0]!r}. Najpierw usuń duplikaty, potem dodaj indeks UNIQUE.")
    else:
        try:
            cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_user_discord_id ON user(discord_id)")
        except sqlite3.OperationalError as exc:
            print(f"[WARN] Nie udało się utworzyć indeksu UNIQUE dla discord_id: {exc}")

    backfill_users(cur)
    cur.execute("DELETE FROM mail_messages WHERE datetime(created_at) < datetime('now', '-24 hours')")

    conn.commit()
    conn.close()

    print(f"[OK] Baza gotowa: {DB_PATH}")

if __name__ == "__main__":
    main()