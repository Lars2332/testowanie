from __future__ import annotations

import os
import random
import uuid
import re
import unicodedata
import logging
import math
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Iterable, Optional

import requests
import json
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import case, inspect, text, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# -----------------------------------------------------------------------------
# KONFIGURACJA SYSTEMOWA I LOGOWANIE
# -----------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cieszyn_rp.db"

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "super_tajny_klucz_cieszyn_rp_v2")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH.as_posix()}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"check_same_thread": False}}
db = SQLAlchemy(app)

def utc_now() -> datetime:
    """Zwraca naiwny czas UTC zgodny z kolumnami DateTime w SQLite, bez deprecated datetime.utcnow()."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "Rb2cw8sLR0Fi9wzcLWj3kcSC8lJfDNmvik6772q/M0I=")
ADMIN_DISCORD_IDS = {
    "1003437926308384858",
    "1114177353258631198",
    "1297095228972597335",
}

APPLICATION_STATUS_DEFINITIONS = [
    {"department": "KPP", "label": "KPP", "subtitle": "Komenda Powiatowa Policji", "logo": "KPP.jpg"},
    {"department": "SAD", "label": "SĄD", "subtitle": "Sąd / Adwokatura / Prokuratura", "logo": "SAD.jpg"},
    {"department": "SW", "label": "SW", "subtitle": "Służba Więzienna", "logo": "SW.jpg"},
    {"department": "PRM", "label": "PRM", "subtitle": "Pogotowie Ratunkowe", "logo": "PRM.jpg"},
    {"department": "PSP", "label": "PSP", "subtitle": "Państwowa Straż Pożarna", "logo": "PSP.jpg"},
    {"department": "PD", "label": "PD", "subtitle": "Pomoc Drogowa", "logo": "PD.jpg"},
    {"department": "FIRMA", "label": "FIRMA", "subtitle": "Firma", "logo": "FIRMA.jpg"},
]
APPLICATION_STATUS_DEPARTMENTS = [item["department"] for item in APPLICATION_STATUS_DEFINITIONS]

BOT_API_URL = os.getenv("BOT_API_URL", "http://127.0.0.1:5001")
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
PROOF_CHANNEL_ID = os.getenv("PROOF_CHANNEL_ID", "1512552117385297940")
POLICE_REPORT_CHANNEL_ID = os.getenv("POLICE_REPORT_CHANNEL_ID", "1512173305287802921")
POLICE_COMPANY_GMAIL = os.getenv("POLICE_COMPANY_GMAIL", "kppcieszyn@gmail.com")

ITEM_CATALOG = {
    "baseball": {"name": "Baseball", "emoji": "⚾", "category": "Sport"},
    "dron": {"name": "Dron", "emoji": "🚁", "category": "Technika"},
    "sejf": {"name": "Sejf", "emoji": "🗄️", "category": "Specjalne"},
    "lmt_l129a1": {"name": "LMT-L129A1", "emoji": "🎯", "category": "Broń"},
    "skorpion": {"name": "Skorpion", "emoji": "🎯", "category": "Broń"},
    "tec_9": {"name": "TEC-9", "emoji": "🎯", "category": "Broń"},
    "desert_eagle": {"name": "Desert Eagle", "emoji": "🎯", "category": "Broń"},
    "colt_m1911": {"name": "Colt M1911", "emoji": "🎯", "category": "Broń"},
    "beretta_m9": {"name": "BERETTA M9", "emoji": "🎯", "category": "Broń"},
    "worek": {"name": "Worek", "emoji": "👜", "category": "Magazyn"},
    "radio": {"name": "Radio", "emoji": "📻", "category": "Łączność"},
    "apteczka": {"name": "Apteczka", "emoji": "🩹", "category": "Medycyna"},
    "adrenalina": {"name": "Adrenalina", "emoji": "💉", "category": "Medycyna"},
    "bandaze": {"name": "Bandaże", "emoji": "🩹", "category": "Medycyna"},
    "kajdanki": {"name": "Kajdanki", "emoji": "⛓️", "category": "Ochrona"},
    "lina": {"name": "Lina", "emoji": "🪢", "category": "Narzędzie"},
    "noz": {"name": "Nóż", "emoji": "🔪", "category": "Narzędzie"},
}

USABLE_ITEMS = {"apteczka", "adrenalina", "bandaze", "sejf"}

PRM_MEDICAL_ITEMS = {
    "bandaze": {"name": "Bandaże", "emoji": "🩹", "category": "Medycyna", "unit_price": 150},
    "apteczka": {"name": "Apteczka", "emoji": "🚑", "category": "Medycyna", "unit_price": 450},
    "adrenalina": {"name": "Adrenalina", "emoji": "💉", "category": "Medycyna", "unit_price": 800},
    "bandaz_elastyczny": {"name": "Bandaż elastyczny", "emoji": "🩹", "category": "Medycyna", "unit_price": 200},
    "opatrunek_jalowy": {"name": "Opatrunek jałowy", "emoji": "🩹", "category": "Medycyna", "unit_price": 100},
    "plaster_z_opatrunkiem": {"name": "Plaster z opatrunkiem", "emoji": "🩹", "category": "Medycyna", "unit_price": 50},
    "zestaw_do_szycia_ran": {"name": "Zestaw do szycia ran", "emoji": "🧵", "category": "Medycyna", "unit_price": 600},
    "opaska_uciskowa": {"name": "Opaska uciskowa", "emoji": "🩸", "category": "Medycyna", "unit_price": 250},
    "srodek_przeciwbolowy": {"name": "Środek przeciwbólowy", "emoji": "💊", "category": "Medycyna", "unit_price": 300},
    "morfina": {"name": "Morfina", "emoji": "💉", "category": "Medycyna", "unit_price": 1200},
    "tabletki_przeciwzapalne": {"name": "Tabletki przeciwzapalne", "emoji": "💊", "category": "Medycyna", "unit_price": 250},
    "wegiel_aktywny": {"name": "Węgiel aktywny", "emoji": "💊", "category": "Medycyna", "unit_price": 150},
    "defibrylator": {"name": "Defibrylator", "emoji": "⚡", "category": "Medycyna", "unit_price": 2500},
    "nosze_skladane": {"name": "Nosze składane", "emoji": "🛏️", "category": "Medycyna", "unit_price": 1500},
    "plyn_infuzyjny": {"name": "Płyn infuzyjny", "emoji": "🧴", "category": "Medycyna", "unit_price": 500},
    "saszetka_z_krwia": {"name": "Saszetka z krwią", "emoji": "🩸", "category": "Medycyna", "unit_price": 900},
    "szyna": {"name": "Zestaw do stabilizacji złamań (Szyna)", "emoji": "🦴", "category": "Medycyna", "unit_price": 700},
    "maska_tlenowa_z_butla": {"name": "Maska tlenowa z butlą", "emoji": "🫁", "category": "Medycyna", "unit_price": 1000},
    "koc_termiczny": {"name": "Koc termiczny (folia NRC)", "emoji": "🟨", "category": "Medycyna", "unit_price": 100},
    "zestaw_do_plukania_oczu": {"name": "Zestaw do płukania oczu", "emoji": "👁️", "category": "Medycyna", "unit_price": 200},
    "zestaw_do_oczyszczania_drog_oddechowych": {"name": "Zestaw do oczyszczania dróg oddechowych", "emoji": "🫁", "category": "Medycyna", "unit_price": 1100},
    "radiometr": {"name": "Radiometr", "emoji": "☢️", "category": "Medycyna", "unit_price": 2000},
}

for _item_key, _item_data in PRM_MEDICAL_ITEMS.items():
    ITEM_CATALOG[_item_key] = {
        "name": _item_data["name"],
        "emoji": _item_data["emoji"],
        "category": _item_data["category"],
    }
USABLE_ITEMS.update(PRM_MEDICAL_ITEMS.keys())


SOCIAL_PLATFORMS = {"darkweb", "twitter"}
SOCIAL_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg"}
SOCIAL_IMAGE_DIR = BASE_DIR / "static" / "uploads" / "social"
SOCIAL_IMAGE_DIR.mkdir(parents=True, exist_ok=True)

ZAROBKI_PRACA = {
    "Obywatel": 0, "Policjant/ka": 6000, "Komendant Policji": 8000,
    "Pogotowie Ratunkowe": 6000, "Prezes Szpitala": 8000,
    "Straż Pożarna": 6000, "Generał Brygadier": 8000,
    "Pomoc Drogowa": 5000, "Szef Pomocy Drogowej": 8000,
    "Adwokat": 7000, "Prokurator": 8000, "Sędzia": 8000,
    "Prezes Sądu Rejonowego": 8000, "Prezydent Miasta Cieszyn": 8000,
    "Służba więzienna": 4500, "Naczelnik więzienny": 6500,
    "Egzaminator Szkoły jazdy": 4000,
    "Firma": 5000, "Brak": 0
}

DRIVING_LICENSE_DATA = {
    "B": {
        "label": "Kat. B",
        "price": 4500,
        "code": "B",
        "questions": [
            "W jakiej odległości przed przejazdem kolejowym należy ustawić znak ostrzegawczy 'przejazd kolejowy z zaporami' (G-3)?",
            "Czy kierującemu pojazdem wolno wyprzedzać na przejściu dla pieszych?",
            "Jaka jest dopuszczalna prędkość samochodu osobowego na autostradzie w Polsce?",
            "Co oznacza sygnał żółty nadawany przez sygnalizator świetlny?",
            "Kto ma pierwszeństwo na skrzyżowaniu równorzędnym, jeśli znaki nie określają inaczej?",
            "W jakich godzinach w obszarze zabudowanym obowiązuje ograniczenie prędkości do 50 km/h?",
            "Jaki dokument jest wymagany, aby legalnie prowadzić samochód osobowy?",
            "Co oznacza znak zakazu 'B-2' (zakaz wjazdu)?",
            "Czy używanie świateł mijania jest obowiązkowe w dzień w czasie normalnej przejrzystości powietrza?",
            "Jak należy zachować się podczas zbliżania się do skrzyżowania z ruchem okrężnym?",
        ],
    },
    "A": {
        "label": "Kat. A",
        "price": 4000,
        "code": "A",
        "questions": [
            "Jaka jest minimalna głębokość bieżnika opony w motocyklu dopuszczona do ruchu w Polsce?",
            "W jaki sposób należy prawidłowo wchodzić w zakręt motocyklem przy większej prędkości?",
            "Co oznacza znak 'zakaz wjazdu motocykli' (B-4)?",
            "Jaka jest główna przyczyna 'shimmy' (trzepotania kierownicy) w motocyklu?",
            "Czy kierującemu motocyklem wolno przewozić osobę w stanie nietrzeźwości?",
            "W jakim celu stosuje się ABS w motocyklu?",
            "Jaką funkcję pełni kask motocyklowy?",
            "Na czym polega zasada 'jazdy w martwym polu'?",
            "Co należy sprawdzić przed każdą dłuższą trasą motocyklową?",
            "Czym jest 'pozycja motocyklowa' w kontekście bezpieczeństwa?",
        ],
    },
    "C": {
        "label": "Kat. C",
        "price": 8500,
        "code": "C",
        "questions": [
            "Jaka jest dopuszczalna masa całkowita pojazdu w kategorii C?",
            "W przypadku zespołu pojazdów o masie całkowitej powyżej 3,5 tony, jakiej długości może być zestaw (z wyłączeniem autobusów)?",
            "Co to jest 'tacho' w pojeździe ciężarowym?",
            "Z jaką maksymalną prędkością może poruszać się pojazd ciężarowy o dopuszczalnej masie całkowitej powyżej 3,5 t na autostradzie w Polsce?",
            "Czym jest 'martwe pole' w samochodzie ciężarowym?",
            "Na czym polega zasada 'hamowania silnikiem' w ciężarówce?",
            "Który znak zakazu jest szczególnie istotny dla kierowców pojazdów ciężarowych?",
            "Jak należy zabezpieczyć ładunek w samochodzie ciężarowym?",
            "Do czego służy układ ABS w ciężarówce?",
            "Czy kierowca kategorii C może holować przyczepę lekką?",
        ],
    },
}

def is_examiner_job(value: str | None) -> bool:
    return "egzaminator" in normalize_text(value or "")

def normalize_license_payload(raw):
    if raw in (None, "", []):
        return {"categories": {}}
    try:
        payload = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(payload, dict) and isinstance(payload.get("categories"), dict):
            return {"categories": payload["categories"]}
        if isinstance(payload, dict) and isinstance(payload.get("categories"), list):
            return {"categories": {cat: {} for cat in payload["categories"]}}
        if isinstance(payload, list):
            return {"categories": {cat: {} for cat in payload}}
    except Exception:
        pass
    return {"categories": {}}

def dump_license_payload(payload) -> str:
    normalized = normalize_license_payload(payload)
    return json.dumps(normalized, ensure_ascii=False)

def get_user_license_categories(user: User) -> set[str]:
    payload = normalize_license_payload(getattr(user, "driving_license_json", None))
    return {str(cat).upper() for cat in payload.get("categories", {}).keys()}

def update_user_license_category(user: User, category: str, issuer_name: str) -> None:
    payload = normalize_license_payload(getattr(user, "driving_license_json", None))
    categories = payload.setdefault("categories", {})
    categories[category] = {
        "issued_at": utc_now().isoformat(timespec="minutes"),
        "issuer": issuer_name,
    }
    user.driving_license_json = dump_license_payload(payload)

def get_driving_license_questions(category: str) -> list[str]:
    return DRIVING_LICENSE_DATA.get((category or "").upper(), {}).get("questions", [])

def serialize_driving_exam(exam) -> dict:
    try:
        questions = json.loads(exam.questions_json or "[]")
    except Exception:
        questions = []
    try:
        answers = json.loads(exam.answers_json or "[]")
    except Exception:
        answers = []

    return {
        "id": exam.id,
        "user_id": exam.user_id,
        "imie": exam.imie,
        "nazwisko": exam.nazwisko,
        "login": exam.login,
        "pesel": exam.pesel,
        "category": exam.category,
        "category_label": DRIVING_LICENSE_DATA.get(exam.category, {}).get("label", f"Kat. {exam.category}"),
        "price": exam.price,
        "status": exam.status,
        "questions": questions,
        "answers": answers,
        "reason": exam.reason,
        "reviewed_by_name": exam.reviewed_by_name,
        "reviewed_by_discord_id": exam.reviewed_by_discord_id,
        "created_at": exam.created_at.strftime("%Y-%m-%d %H:%M") if getattr(exam, "created_at", None) else None,
        "submitted_at": exam.submitted_at.strftime("%Y-%m-%d %H:%M") if getattr(exam, "submitted_at", None) else None,
        "reviewed_at": exam.reviewed_at.strftime("%Y-%m-%d %H:%M") if getattr(exam, "reviewed_at", None) else None,
    }
# -----------------------------------------------------------------------------
# MODELE BAZY DANYCH
# -----------------------------------------------------------------------------
class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(50), unique=True, nullable=False)
    haslo = db.Column(db.String(255), nullable=False)
    imie = db.Column(db.String(50), nullable=False)
    nazwisko = db.Column(db.String(50), nullable=False)
    plec = db.Column(db.String(10), nullable=False)
    discord_id = db.Column(db.String(50), unique=True, nullable=False)
    data_urodzenia = db.Column(db.String(20), nullable=False)
    wzrost = db.Column(db.Integer, nullable=False)
    narodowosc = db.Column(db.String(50), default="Polska")
    nick_roblox = db.Column(db.String(50), nullable=False)
    pesel = db.Column(db.String(11), unique=True, nullable=False)
    status = db.Column(db.String(20), default="pending")
    odrzucenie_powod = db.Column(db.String(250), nullable=True)

    saldo = db.Column(db.Integer, default=10000)
    praca = db.Column(db.String(50), default="Obywatel")
    praca_2 = db.Column(db.String(50), default="Brak")
    police_rank = db.Column(db.String(60), default="Posterunkowy")
    police_service_minutes = db.Column(db.Integer, default=0)
    police_pluses = db.Column(db.Integer, default=0)
    police_minuses = db.Column(db.Integer, default=0)
    police_last_reset_at = db.Column(db.DateTime, nullable=True)
    police_service_seconds = db.Column(db.Integer, default=0)
    police_duty_status = db.Column(db.String(20), default="off")
    police_duty_started_at = db.Column(db.DateTime, nullable=True)
    police_duty_last_tick_at = db.Column(db.DateTime, nullable=True)
    police_duty_last_heartbeat_at = db.Column(db.DateTime, nullable=True)
    police_duty_session_seconds = db.Column(db.Integer, default=0)
    justice_service_minutes = db.Column(db.Integer, default=0)
    justice_service_seconds = db.Column(db.Integer, default=0)
    justice_duty_status = db.Column(db.String(20), default="off")
    justice_duty_started_at = db.Column(db.DateTime, nullable=True)
    justice_duty_last_tick_at = db.Column(db.DateTime, nullable=True)
    justice_duty_last_heartbeat_at = db.Column(db.DateTime, nullable=True)
    justice_duty_session_seconds = db.Column(db.Integer, default=0)
    justice_last_reset_at = db.Column(db.DateTime, nullable=True)
    lawyer_calls_reset_at = db.Column(db.DateTime, nullable=True)
    prison_rank = db.Column(db.String(80), default="szeregowy SW")
    prison_service_minutes = db.Column(db.Integer, default=0)
    prison_service_seconds = db.Column(db.Integer, default=0)
    prison_pluses = db.Column(db.Integer, default=0)
    prison_minuses = db.Column(db.Integer, default=0)
    prison_last_reset_at = db.Column(db.DateTime, nullable=True)
    prison_duty_status = db.Column(db.String(20), default="off")
    prison_duty_started_at = db.Column(db.DateTime, nullable=True)
    prison_duty_last_tick_at = db.Column(db.DateTime, nullable=True)
    prison_duty_last_heartbeat_at = db.Column(db.DateTime, nullable=True)
    prison_duty_session_seconds = db.Column(db.Integer, default=0)
    prison_calls_reset_at = db.Column(db.DateTime, nullable=True)
    prm_rank = db.Column(db.String(80), default="Ratownik medyczny")
    prm_service_minutes = db.Column(db.Integer, default=0)
    prm_service_seconds = db.Column(db.Integer, default=0)
    prm_pluses = db.Column(db.Integer, default=0)
    prm_minuses = db.Column(db.Integer, default=0)
    prm_last_reset_at = db.Column(db.DateTime, nullable=True)
    prm_duty_status = db.Column(db.String(20), default="off")
    prm_duty_started_at = db.Column(db.DateTime, nullable=True)
    prm_duty_last_tick_at = db.Column(db.DateTime, nullable=True)
    prm_duty_last_heartbeat_at = db.Column(db.DateTime, nullable=True)
    prm_duty_session_seconds = db.Column(db.Integer, default=0)
    psp_rank = db.Column(db.String(80), default="Służba Przygotowawcza")
    psp_service_minutes = db.Column(db.Integer, default=0)
    psp_service_seconds = db.Column(db.Integer, default=0)
    psp_pluses = db.Column(db.Integer, default=0)
    psp_minuses = db.Column(db.Integer, default=0)
    psp_last_reset_at = db.Column(db.DateTime, nullable=True)
    psp_duty_status = db.Column(db.String(20), default="off")
    psp_duty_started_at = db.Column(db.DateTime, nullable=True)
    psp_duty_last_tick_at = db.Column(db.DateTime, nullable=True)
    psp_duty_last_heartbeat_at = db.Column(db.DateTime, nullable=True)
    psp_duty_session_seconds = db.Column(db.Integer, default=0)
    last_work = db.Column(db.DateTime, nullable=True)
    last_dorywcza = db.Column(db.DateTime, nullable=True)
    last_collect = db.Column(db.DateTime, nullable=True)
    last_proof_at = db.Column(db.DateTime, nullable=True)
    last_driving_license_at = db.Column(db.DateTime, nullable=True)

    nr_konta = db.Column(db.String(6), unique=True, nullable=True)
    gmail = db.Column(db.String(120), unique=True, nullable=True)
    darkweb_nick = db.Column(db.String(60), unique=True, nullable=True)
    twitter_handle = db.Column(db.String(60), unique=True, nullable=True)
    instagram_avatar = db.Column(db.String(255), nullable=True)
    inventory_json = db.Column(db.Text, default=lambda: json.dumps([None] * EMPTY_INVENTORY_SIZE, ensure_ascii=False))
    safe_inventory_json = db.Column(db.Text, nullable=True)
    driving_license_json = db.Column(db.Text, nullable=True)
    document_revoked = db.Column(db.Boolean, default=False)
    document_revoked_at = db.Column(db.DateTime, nullable=True)
    blocked = db.Column(db.Boolean, default=False)
    block_reason = db.Column(db.String(250), nullable=True)

    created_at = db.Column(db.DateTime, default=utc_now)
    submitted_at = db.Column(db.DateTime, nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    archived_at = db.Column(db.DateTime, nullable=True)
    reviewed_by_discord_id = db.Column(db.String(50), nullable=True)
    reviewed_by_login = db.Column(db.String(50), nullable=True)
    review_action = db.Column(db.String(20), nullable=True)

    def full_name(self) -> str:
        return f"{self.imie} {self.nazwisko}"

class Transaction(db.Model):
    __tablename__ = "transactions"
    id = db.Column(db.Integer, primary_key=True)
    from_user_id = db.Column(db.Integer, nullable=False)
    to_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    from_account = db.Column(db.String(20), nullable=False)
    to_account = db.Column(db.String(20), nullable=False)
    sender_name = db.Column(db.String(120), nullable=False)
    recipient_name = db.Column(db.String(120), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=True)
    amount = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)

class CryptoHolding(db.Model):
    __tablename__ = "crypto_holdings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    symbol = db.Column(db.String(10), nullable=False)
    quantity = db.Column(db.Float, default=0.0)
    total_cost = db.Column(db.Float, default=0.0)
    updated_at = db.Column(db.DateTime, default=utc_now)


class CryptoTrade(db.Model):
    __tablename__ = "crypto_trades"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    symbol = db.Column(db.String(10), nullable=False)
    side = db.Column(db.String(10), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    price = db.Column(db.Float, nullable=False)
    amount_pln = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class MailMessage(db.Model):
    __tablename__ = "mail_messages"
    id = db.Column(db.Integer, primary_key=True)
    sender_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    recipient_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sender_name = db.Column(db.String(120), nullable=False)
    recipient_name = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    is_system = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utc_now)

class MailBlock(db.Model):
    __tablename__ = "mail_blocks"
    id = db.Column(db.Integer, primary_key=True)
    blocker_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    blocked_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)

class SocialMessage(db.Model):
    __tablename__ = "social_messages"
    id = db.Column(db.Integer, primary_key=True)
    channel = db.Column(db.String(20), nullable=False, default="darkweb")
    platform = db.Column(db.String(20), nullable=False)
    sender_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    recipient_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sender_label = db.Column(db.String(120), nullable=False)
    recipient_label = db.Column(db.String(120), nullable=False)
    body = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

class DocumentArchive(db.Model):
    __tablename__ = "document_archive"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    imie = db.Column(db.String(50), nullable=False)
    nazwisko = db.Column(db.String(50), nullable=False)
    login = db.Column(db.String(50), nullable=False)
    decision = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.String(250), nullable=True)
    decided_by_name = db.Column(db.String(120), nullable=False)
    decided_by_discord_id = db.Column(db.String(50), nullable=False)
    decided_at = db.Column(db.DateTime, default=utc_now)

class DrivingLicenseExam(db.Model):
    __tablename__ = "driving_license_exams"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    imie = db.Column(db.String(50), nullable=False)
    nazwisko = db.Column(db.String(50), nullable=False)
    login = db.Column(db.String(50), nullable=False)
    pesel = db.Column(db.String(11), nullable=False)
    category = db.Column(db.String(2), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="draft")
    questions_json = db.Column(db.Text, nullable=False)
    answers_json = db.Column(db.Text, nullable=True)
    reason = db.Column(db.String(250), nullable=True)
    reviewed_by_name = db.Column(db.String(120), nullable=True)
    reviewed_by_discord_id = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)
    submitted_at = db.Column(db.DateTime, nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)


class PrmReport(db.Model):
    __tablename__ = "prm_reports"

    id = db.Column(db.Integer, primary_key=True)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    author_rank = db.Column(db.String(80), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)
    viewed_at = db.Column(db.DateTime, nullable=True)
    viewed_by_user_id = db.Column(db.Integer, nullable=True)
    viewed_by_name = db.Column(db.String(120), nullable=True)


class PoliceReport(db.Model):
    __tablename__ = "police_reports"

    id = db.Column(db.Integer, primary_key=True)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    author_rank = db.Column(db.String(60), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)
    sent_to_discord_at = db.Column(db.DateTime, nullable=True)
    sent_by_user_id = db.Column(db.Integer, nullable=True)
    sent_by_name = db.Column(db.String(120), nullable=True)
    viewed_at = db.Column(db.DateTime, nullable=True)
    viewed_by_user_id = db.Column(db.Integer, nullable=True)
    viewed_by_name = db.Column(db.String(120), nullable=True)


class PspAnnouncement(db.Model):
    __tablename__ = "psp_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PrmAnnouncement(db.Model):
    __tablename__ = "prm_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PoliceAnnouncement(db.Model):
    __tablename__ = "police_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_rank = db.Column(db.String(60), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PoliceApplication(db.Model):
    __tablename__ = "police_applications"

    id = db.Column(db.Integer, primary_key=True)
    applicant_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    applicant_name = db.Column(db.String(120), nullable=False)
    applicant_login = db.Column(db.String(50), nullable=False)
    applicant_pesel = db.Column(db.String(11), nullable=False)
    department = db.Column(db.String(20), nullable=False, default="KPP")
    target_role = db.Column(db.String(60), nullable=True)
    writing_seconds = db.Column(db.Integer, default=0)
    answers_json = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), nullable=False, default="pending")
    reason = db.Column(db.String(500), nullable=True)
    reviewed_by_user_id = db.Column(db.Integer, nullable=True)
    reviewed_by_name = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)
    reviewed_at = db.Column(db.DateTime, nullable=True)


class PrmFactionAccount(db.Model):
    __tablename__ = "prm_faction_account"

    id = db.Column(db.Integer, primary_key=True)
    balance = db.Column(db.Integer, default=100000)
    medykamenty = db.Column(db.Integer, default=0)
    inventory_json = db.Column(db.Text, default=lambda: json.dumps({}, ensure_ascii=False))
    updated_at = db.Column(db.DateTime, default=utc_now)


class PrmBankEntry(db.Model):
    __tablename__ = "prm_bank_entries"

    id = db.Column(db.Integer, primary_key=True)
    entry_type = db.Column(db.String(20), nullable=False)  # income / expense
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=True)
    amount = db.Column(db.Integer, nullable=False)
    balance_after = db.Column(db.Integer, nullable=False)
    actor_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    actor_name = db.Column(db.String(120), nullable=True)
    actor_login = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)


class PrmInvoice(db.Model):
    __tablename__ = "prm_invoices"

    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(40), unique=True, nullable=False)
    patient_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    patient_name = db.Column(db.String(120), nullable=False)
    patient_login = db.Column(db.String(50), nullable=False)
    patient_pesel = db.Column(db.String(11), nullable=False)
    issuer_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    issuer_name = db.Column(db.String(120), nullable=False)
    issuer_login = db.Column(db.String(50), nullable=False)
    issuer_rank = db.Column(db.String(80), nullable=False)
    reason_code = db.Column(db.String(240), nullable=False)
    unit_cost = db.Column(db.Integer, nullable=False)
    total_amount = db.Column(db.Integer, nullable=False)
    payment_status = db.Column(db.String(30), default="zapłacony")
    created_at = db.Column(db.DateTime, default=utc_now)


class PspServiceSession(db.Model):
    __tablename__ = "psp_service_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    employee_name = db.Column(db.String(120), nullable=False)
    employee_login = db.Column(db.String(50), nullable=False)
    employee_rank = db.Column(db.String(80), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=False)
    worked_seconds = db.Column(db.Integer, default=0)
    worked_minutes = db.Column(db.Integer, default=0)


class PrmServiceSession(db.Model):
    __tablename__ = "prm_service_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    employee_name = db.Column(db.String(120), nullable=False)
    employee_login = db.Column(db.String(50), nullable=False)
    employee_rank = db.Column(db.String(80), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=False)
    worked_seconds = db.Column(db.Integer, default=0)
    worked_minutes = db.Column(db.Integer, default=0)


class PoliceServiceSession(db.Model):
    __tablename__ = "police_service_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    officer_name = db.Column(db.String(120), nullable=False)
    officer_login = db.Column(db.String(50), nullable=False)
    officer_rank = db.Column(db.String(60), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=False)
    worked_seconds = db.Column(db.Integer, default=0)
    worked_minutes = db.Column(db.Integer, default=0)


class JusticeServiceSession(db.Model):
    __tablename__ = "justice_service_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    employee_name = db.Column(db.String(120), nullable=False)
    employee_login = db.Column(db.String(50), nullable=False)
    employee_role = db.Column(db.String(60), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=False)
    worked_seconds = db.Column(db.Integer, default=0)
    worked_minutes = db.Column(db.Integer, default=0)


class PrisonServiceSession(db.Model):
    __tablename__ = "prison_service_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    employee_name = db.Column(db.String(120), nullable=False)
    employee_login = db.Column(db.String(50), nullable=False)
    employee_rank = db.Column(db.String(80), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime, nullable=False)
    worked_seconds = db.Column(db.Integer, default=0)
    worked_minutes = db.Column(db.Integer, default=0)


class PrisonCall(db.Model):
    __tablename__ = "prison_calls"

    id = db.Column(db.Integer, primary_key=True)
    location = db.Column(db.String(160), nullable=False)
    status = db.Column(db.String(30), default="pending")
    requested_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    requested_by_name = db.Column(db.String(120), nullable=False)
    requested_by_login = db.Column(db.String(50), nullable=False)
    requested_by_rank = db.Column(db.String(60), nullable=False)
    accepted_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    accepted_by_name = db.Column(db.String(120), nullable=True)
    accepted_by_login = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)
    accepted_at = db.Column(db.DateTime, nullable=True)


class LawyerCall(db.Model):
    __tablename__ = "lawyer_calls"

    id = db.Column(db.Integer, primary_key=True)
    location = db.Column(db.String(160), nullable=False)
    status = db.Column(db.String(30), default="pending")
    requested_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    requested_by_name = db.Column(db.String(120), nullable=False)
    requested_by_login = db.Column(db.String(50), nullable=False)
    requested_by_rank = db.Column(db.String(60), nullable=False)
    accepted_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    accepted_by_name = db.Column(db.String(120), nullable=True)
    accepted_by_login = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)
    accepted_at = db.Column(db.DateTime, nullable=True)


class CourtAnnouncement(db.Model):
    __tablename__ = "court_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PrisonAnnouncement(db.Model):
    __tablename__ = "prison_announcements"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    author_name = db.Column(db.String(120), nullable=False)
    author_login = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PoliceMandate(db.Model):
    __tablename__ = "police_mandates"

    id = db.Column(db.Integer, primary_key=True)
    citizen_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    citizen_name = db.Column(db.String(120), nullable=False)
    citizen_login = db.Column(db.String(50), nullable=False)
    citizen_pesel = db.Column(db.String(11), nullable=False)
    officer_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    officer_name = db.Column(db.String(120), nullable=False)
    officer_login = db.Column(db.String(50), nullable=False)
    officer_rank = db.Column(db.String(60), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now)


class PoliceCharge(db.Model):
    __tablename__ = "police_charges"

    id = db.Column(db.Integer, primary_key=True)
    citizen_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    citizen_name = db.Column(db.String(120), nullable=False)
    citizen_login = db.Column(db.String(50), nullable=False)
    citizen_pesel = db.Column(db.String(11), nullable=False)
    officer_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    officer_name = db.Column(db.String(120), nullable=False)
    officer_login = db.Column(db.String(50), nullable=False)
    officer_rank = db.Column(db.String(60), nullable=False)
    detention_time = db.Column(db.String(80), nullable=False)
    fine_amount = db.Column(db.Integer, default=0)
    reason = db.Column(db.Text, nullable=False)
    confiscations = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=utc_now)

class ApplicationStatus(db.Model):
    __tablename__ = "application_status"

    id = db.Column(db.Integer, primary_key=True)
    department = db.Column(db.String(50), unique=True, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="OTWARTE")

class SafeUser:
    login = ""
    haslo = ""
    imie = ""
    nazwisko = ""
    plec = "M"
    discord_id = ""
    data_urodzenia = ""
    wzrost = 0
    narodowosc = "Polska"
    nick_roblox = ""
    pesel = ""
    status = ""
    odrzucenie_powod = ""
    saldo = 0
    praca = "Obywatel"
    praca_2 = "Brak"
    police_rank = "Posterunkowy"
    police_service_minutes = 0
    police_pluses = 0
    police_minuses = 0
    police_last_reset_at = None
    police_service_seconds = 0
    police_duty_status = "off"
    police_duty_started_at = None
    police_duty_last_tick_at = None
    police_duty_last_heartbeat_at = None
    police_duty_session_seconds = 0
    justice_service_minutes = 0
    justice_service_seconds = 0
    justice_duty_status = "off"
    justice_duty_started_at = None
    justice_duty_last_tick_at = None
    justice_duty_last_heartbeat_at = None
    justice_duty_session_seconds = 0
    justice_last_reset_at = None
    lawyer_calls_reset_at = None
    prison_rank = "szeregowy SW"
    prison_service_minutes = 0
    prison_service_seconds = 0
    prison_pluses = 0
    prison_minuses = 0
    prison_last_reset_at = None
    prison_duty_status = "off"
    prison_duty_started_at = None
    prison_duty_last_tick_at = None
    prison_duty_last_heartbeat_at = None
    prison_duty_session_seconds = 0
    prison_calls_reset_at = None
    prm_rank = "Ratownik medyczny"
    prm_service_minutes = 0
    prm_service_seconds = 0
    prm_pluses = 0
    prm_minuses = 0
    prm_last_reset_at = None
    prm_duty_status = "off"
    prm_duty_started_at = None
    prm_duty_last_tick_at = None
    prm_duty_last_heartbeat_at = None
    prm_duty_session_seconds = 0
    psp_rank = "Służba Przygotowawcza"
    psp_service_minutes = 0
    psp_service_seconds = 0
    psp_pluses = 0
    psp_minuses = 0
    psp_last_reset_at = None
    psp_duty_status = "off"
    psp_duty_started_at = None
    psp_duty_last_tick_at = None
    psp_duty_last_heartbeat_at = None
    psp_duty_session_seconds = 0
    nr_konta = ""
    gmail = ""
    inventory_json = ""
    blocked = False
    block_reason = ""
    def __bool__(self):
        return False

EMPTY_USER = SafeUser()

# -----------------------------------------------------------------------------
# LOGIKA BIZNESOWA I FUNKCJE POMOCNICZE
# -----------------------------------------------------------------------------
def normalize_text(value: str) -> str:
    value = (value or "").strip().lower()
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return "".join(ch for ch in value if ch.isalnum())

def generate_unique_pesel(data_ur: str, plec: str) -> str:
    try:
        year, month, day = data_ur.split("-")
        year2 = year[2:]
        if int(year) >= 2000:
            month = str(int(month) + 20).zfill(2)
        base = f"{year2}{month}{day}"
    except Exception:
        base = "".join(str(random.randint(0, 9)) for _ in range(6))

    random_part = "".join(str(random.randint(0, 9)) for _ in range(3))
    gender_digit = str(random.choice([1, 3, 5, 7, 9]) if plec == "M" else random.choice([0, 2, 4, 6, 8]))
    control = str(random.randint(0, 9))
    return f"{base}{random_part}{gender_digit}{control}"[:11]

def generate_unique_account_number() -> str:
    existing = {u.nr_konta for u in User.query.with_entities(User.nr_konta).filter(User.nr_konta.isnot(None)).all()}
    while True:
        number = f"{random.randint(100000, 999999)}"
        if number not in existing:
            return number

def generate_unique_gmail(imie: str, nazwisko: str) -> str:
    base = f"{normalize_text(imie)}{normalize_text(nazwisko)}"
    if not base:
        base = f"user{random.randint(1000, 9999)}"
    existing = {g for (g,) in db.session.query(User.gmail).filter(User.gmail.isnot(None)).all()}
    candidate = f"{base}@gmail.com"
    i = 1
    while candidate in existing:
        candidate = f"{base}{i}@gmail.com"
        i += 1
    return candidate

def send_discord_dm(discord_id: str, title: str, description: str, color: int = 3447003) -> None:
    if not discord_id:
        return
    try:
        payload = {"discord_id": str(discord_id), "message": f"**{title}**\n\n{description}", "color": color}
        requests.post(f"{BOT_API_URL}/send_dm", json=payload, timeout=2)
    except Exception as e:
        logger.warning(f"Nie udało się wysłać DM na Discord: {e}")

def send_discord_channel_embed(
    channel_id: str,
    title: str,
    description: str,
    color: int = 3447003,
    image_url: str | None = None,
    thumbnail_url: str | None = None,
    fields: list[dict] | None = None,
) -> None:
    embed = {
        "title": title,
        "description": description,
        "color": color,
    }
    if image_url:
        embed["image"] = {"url": image_url}
    if thumbnail_url:
        embed["thumbnail"] = {"url": thumbnail_url}
    if fields:
        embed["fields"] = fields

    payload = {"channel_id": str(channel_id), "embed": embed}
    try:
        requests.post(f"{BOT_API_URL}/send_channel_embed", json=payload, timeout=3)
    except Exception as e:
        logger.warning(f"Nie udało się wysłać embeda kanałowego przez bot API: {e}")

    if DISCORD_WEBHOOK_URL:
        try:
            requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=3)
        except Exception as e:
            logger.warning(f"Nie udało się wysłać embeda przez webhook: {e}")


def notify_driving_license_channel(applicant: User, exam, action: str, reviewer_name: str, reason: str | None = None) -> None:
    category_label = DRIVING_LICENSE_DATA.get(exam.category, {}).get("label", f"Kat. {exam.category}")
    title = f"Prawo jazdy kat. {exam.category} — {action}"
    description = (
        f"**Obywatel:** {applicant.full_name()} (@{applicant.login})\n"
        f"**PESEL:** {applicant.pesel}\n"
        f"**Egzaminator:** {reviewer_name}\n"
        f"**Kategoria:** {category_label}"
    )
    fields = [
        {"name": "Login", "value": applicant.login, "inline": True},
        {"name": "Kategoria", "value": exam.category_label, "inline": True},
        {"name": "Decyzja", "value": action, "inline": True},
    ]
    if reason:
        fields.append({"name": "Powód", "value": reason[:1000], "inline": False})
    send_discord_channel_embed(
        PROOF_CHANNEL_ID,
        title,
        description,
        color=3066993 if action.lower() == "zaakceptowane" else 15158332,
        fields=fields,
    )

def format_money(value: int) -> str:
    try:
        return f"{int(value):,}".replace(",", " ")
    except Exception:
        return str(value)


def format_social_timestamp(dt) -> str:
    try:
        if not dt:
            return "-"
        now = utc_now()
        delta = now - dt
        minutes = int(delta.total_seconds() // 60)
        if minutes < 60:
            return f"{max(1, minutes)}m"
        hours = int(delta.total_seconds() // 3600)
        if hours < 24:
            return f"{hours}h"
        return dt.strftime("%d.%m %H:%M")
    except Exception:
        return "-"



EMPTY_INVENTORY_SIZE = 15
SAFE_INVENTORY_SIZE = 5

def empty_inventory_slots() -> list[str | None]:
    return [None] * EMPTY_INVENTORY_SIZE

def empty_safe_slots() -> list[str | None]:
    return [None] * SAFE_INVENTORY_SIZE

def load_inventory_slots(raw_inventory) -> list[str | None]:
    slots = empty_inventory_slots()
    if raw_inventory in (None, "", []):
        return slots
    try:
        payload = json.loads(raw_inventory) if isinstance(raw_inventory, str) else raw_inventory
        if isinstance(payload, list):
            for idx, item_key in enumerate(payload[:EMPTY_INVENTORY_SIZE]):
                if item_key in ITEM_CATALOG:
                    slots[idx] = item_key
    except Exception:
        return slots
    return slots

def load_safe_slots(raw_safe_inventory):
    if raw_safe_inventory in (None, "", []):
        return None
    slots = empty_safe_slots()
    try:
        payload = json.loads(raw_safe_inventory) if isinstance(raw_safe_inventory, str) else raw_safe_inventory
        if isinstance(payload, list):
            for idx, item_key in enumerate(payload[:SAFE_INVENTORY_SIZE]):
                if item_key in ITEM_CATALOG:
                    slots[idx] = item_key
    except Exception:
        return slots
    return slots

def dump_inventory_slots(slots) -> str:
    normalized = [item_key if item_key in ITEM_CATALOG else None for item_key in list(slots)[:EMPTY_INVENTORY_SIZE]]
    if len(normalized) < EMPTY_INVENTORY_SIZE:
        normalized.extend([None] * (EMPTY_INVENTORY_SIZE - len(normalized)))
    return json.dumps(normalized, ensure_ascii=False)

def dump_safe_slots(slots) -> str:
    normalized = [item_key if item_key in ITEM_CATALOG else None for item_key in list(slots)[:SAFE_INVENTORY_SIZE]]
    if len(normalized) < SAFE_INVENTORY_SIZE:
        normalized.extend([None] * (SAFE_INVENTORY_SIZE - len(normalized)))
    return json.dumps(normalized, ensure_ascii=False)

def build_inventory_state(raw_inventory):
    state = []
    for idx, item_key in enumerate(load_inventory_slots(raw_inventory), start=1):
        if item_key:
            item = dict(ITEM_CATALOG[item_key])
            item["key"] = item_key
            item["slot"] = idx
            state.append(item)
        else:
            state.append(None)
    return state

def build_safe_state(raw_safe_inventory):
    raw_slots = load_safe_slots(raw_safe_inventory)
    if raw_slots is None:
        return None
    state = []
    for idx, item_key in enumerate(raw_slots, start=1):
        if item_key:
            item = dict(ITEM_CATALOG[item_key])
            item["key"] = item_key
            item["slot"] = idx
            state.append(item)
        else:
            state.append(None)
    return state

def owned_inventory_items(raw_inventory):
    return [slot for slot in build_inventory_state(raw_inventory) if slot]

def first_free_inventory_slot(slots):
    for idx, item_key in enumerate(slots):
        if not item_key:
            return idx
    return None

def add_item_to_inventory_slots(slots, item_key, quantity=1):
    added = 0
    for _ in range(max(1, int(quantity or 1))):
        free_idx = first_free_inventory_slot(slots)
        if free_idx is None:
            break
        slots[free_idx] = item_key
        added += 1
    return added

def remove_item_from_inventory_slots(slots, item_key):
    for idx, current in enumerate(slots):
        if current == item_key:
            slots[idx] = None
            return True
    return False

def inventory_label(item_key: str) -> str:
    return ITEM_CATALOG.get(item_key, {}).get("name", item_key)

def inventory_emoji(item_key: str) -> str:
    return ITEM_CATALOG.get(item_key, {}).get("emoji", "📦")


def can_use_item(item_key: str) -> bool:
    return item_key in USABLE_ITEMS


def remove_item_at_slot(slots, slot_index: int):
    if 0 <= slot_index < len(slots):
        item_key = slots[slot_index]
        slots[slot_index] = None
        return item_key
    return None

def get_gender_photo_filename(plec: str) -> str:
    return "userm.jpg" if (plec or "").strip().upper().startswith("M") else "userk.jpg"

def generate_unique_darkweb_nick(requested: str | None = None) -> str:
    prefixes = ["cipher", "vanta", "noctis", "ghost", "nyx", "shade", "raven", "ghostline", "morph", "void"]
    existing = {
        str(g).strip().lower()
        for (g,) in db.session.query(User.darkweb_nick).filter(User.darkweb_nick.isnot(None)).all()
        if g
    }

    requested = (requested or "").strip().lower()
    if requested and requested not in existing:
        return requested[:60]

    while True:
        candidate = f"{random.choice(prefixes)}{random.randint(1000, 9999)}"
        if candidate not in existing:
            return candidate

def sanitize_custom_label(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())[:60]

def social_image_allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in SOCIAL_IMAGE_EXTENSIONS

def save_social_image_upload(file_storage, platform: str) -> str:
    if not file_storage or not getattr(file_storage, "filename", ""):
        raise ValueError("Brak pliku.")
    if not social_image_allowed(file_storage.filename):
        raise ValueError("Dozwolone są tylko pliki PNG lub JPG.")

    original_name = secure_filename(file_storage.filename)
    ext = original_name.rsplit(".", 1)[1].lower() if "." in original_name else "jpg"
    unique_name = f"{platform}_{uuid.uuid4().hex}.{ext}"
    target_path = SOCIAL_IMAGE_DIR / unique_name
    file_storage.save(target_path)
    return url_for("static", filename=f"uploads/social/{unique_name}")
def cleanup_expired_mail_messages() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = MailMessage.query.filter(MailMessage.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić wiadomości Gmail starszych niż 24h: {e}")
        return 0


def get_user_mail(user: User):
    cleanup_expired_mail_messages()
    inbox = MailMessage.query.filter_by(recipient_user_id=user.id).order_by(MailMessage.created_at.desc()).all()
    sent = MailMessage.query.filter_by(sender_user_id=user.id).order_by(MailMessage.created_at.desc()).all()
    blocked_ids = {b.blocked_user_id for b in MailBlock.query.filter_by(blocker_user_id=user.id).all()}
    return inbox, sent, blocked_ids

def create_system_mail(recipient: User, subject: str, body: str, is_system: bool = True, sender_name="Główny Urząd Miasta Cieszyn") -> None:
    msg = MailMessage(
        sender_user_id=None, recipient_user_id=recipient.id,
        sender_name=sender_name, recipient_name=recipient.full_name(),
        subject=subject, body=body, is_read=False, is_system=is_system
    )
    db.session.add(msg)
    send_discord_dm(recipient.discord_id, "Wiadomość z Urzędu", f"Otrzymałeś nową wiadomość w systemie CieszynRP.\n\nTemat: {subject}", 3066993)


# -----------------------------------------------------------------------------
# SYMULOWANY RYNEK KRYPTO — TELEFON
# -----------------------------------------------------------------------------
CRYPTO_ASSETS = {
    "BTC": {
        "symbol": "BTC",
        "name": "Bitcoin",
        "tier": "Najdroższe",
        "emoji": "₿",
        "base_price": 356000.0,
        "volatility": 0.018,
        "wave_speed": 0.115,
        "noise": 0.009,
        "accent": "Złoto cyfrowe rynku — największa cena i spokojniejsze ruchy.",
    },
    "ETH": {
        "symbol": "ETH",
        "name": "Ethereum",
        "tier": "Średnie",
        "emoji": "Ξ",
        "base_price": 15800.0,
        "volatility": 0.026,
        "wave_speed": 0.155,
        "noise": 0.013,
        "accent": "Średnia półka cenowa — większe wahania niż BTC.",
    },
    "ADA": {
        "symbol": "ADA",
        "name": "Cardano",
        "tier": "Tanie",
        "emoji": "₳",
        "base_price": 2.65,
        "volatility": 0.052,
        "wave_speed": 0.235,
        "noise": 0.024,
        "accent": "Tania moneta — mała cena jednostkowa, ale największa zmienność.",
    },
}


def get_crypto_bucket() -> int:
    """Każdy bucket to pełna minuta. Ceny zmieniają się co 60 sekund."""
    return int(datetime.now(timezone.utc).timestamp() // 60)


def crypto_price_at(symbol: str, bucket: int) -> float:
    asset = CRYPTO_ASSETS.get((symbol or "").upper(), CRYPTO_ASSETS["BTC"])
    seed = sum(ord(ch) for ch in asset["symbol"]) * 17
    base = float(asset["base_price"])
    volatility = float(asset["volatility"])
    speed = float(asset["wave_speed"])
    noise_power = float(asset["noise"])

    # Trzy składniki: powolna fala trendu, krótsze wahanie i deterministyczny szum minutowy.
    slow_wave = math.sin((bucket + seed) * speed) * volatility
    fast_wave = math.sin((bucket + seed * 3) * (speed * 2.7)) * (volatility * 0.45)
    rng = random.Random(f"cieszynrp:{asset['symbol']}:{bucket}")
    minute_noise = rng.uniform(-noise_power, noise_power)

    # Mały cykl dzienny sprawia, że rynek „żyje”, ale nie odlatuje w kosmos.
    daily_wave = math.sin((bucket % 1440) / 1440 * math.tau + seed) * (volatility * 0.35)

    price = base * (1 + slow_wave + fast_wave + minute_noise + daily_wave)
    return max(0.01, round(price, 2 if price >= 10 else 4))


def crypto_history(symbol: str, points: int = 60) -> list[dict]:
    symbol = (symbol or "BTC").upper()
    if symbol not in CRYPTO_ASSETS:
        symbol = "BTC"

    current_bucket = get_crypto_bucket()
    history = []
    for bucket in range(current_bucket - points + 1, current_bucket + 1):
        dt = datetime.fromtimestamp(bucket * 60, tz=timezone.utc)
        history.append({
            "time": dt.strftime("%H:%M"),
            "bucket": bucket,
            "price": crypto_price_at(symbol, bucket),
        })
    return history


def crypto_asset_snapshot(symbol: str) -> dict:
    symbol = (symbol or "BTC").upper()
    asset = CRYPTO_ASSETS.get(symbol, CRYPTO_ASSETS["BTC"])
    current_bucket = get_crypto_bucket()
    current_price = crypto_price_at(symbol, current_bucket)
    previous_price = crypto_price_at(symbol, current_bucket - 1)
    first_hour_price = crypto_price_at(symbol, current_bucket - 59)
    change_1m = current_price - previous_price
    change_1h = current_price - first_hour_price
    change_1h_percent = (change_1h / first_hour_price * 100) if first_hour_price else 0

    return {
        "symbol": asset["symbol"],
        "name": asset["name"],
        "tier": asset["tier"],
        "emoji": asset["emoji"],
        "accent": asset["accent"],
        "price": current_price,
        "previous_price": previous_price,
        "change_1m": round(change_1m, 4),
        "change_1h": round(change_1h, 4),
        "change_1h_percent": round(change_1h_percent, 2),
    }


def crypto_market_payload(selected_symbol: str = "BTC") -> dict:
    selected_symbol = (selected_symbol or "BTC").upper()
    if selected_symbol not in CRYPTO_ASSETS:
        selected_symbol = "BTC"

    now_utc = datetime.now(timezone.utc)
    next_update_seconds = 60 - int(now_utc.timestamp()) % 60
    assets = [crypto_asset_snapshot(symbol) for symbol in ("BTC", "ETH", "ADA")]

    return {
        "selected": selected_symbol,
        "assets": assets,
        "history": crypto_history(selected_symbol, points=60),
        "updated_at": now_utc.strftime("%H:%M:%S"),
        "next_update_seconds": next_update_seconds,
        "currency": "PLN",
        "market_note": "Symulowany rynek CieszynRP. Ceny są generowane po stronie serwera i zmieniają się raz na 60 sekund.",
    }


def get_crypto_holding(user_id: int, symbol: str, *, create: bool = False) -> CryptoHolding | None:
    symbol = (symbol or "").upper()
    if symbol not in CRYPTO_ASSETS:
        return None
    holding = CryptoHolding.query.filter_by(user_id=user_id, symbol=symbol).first()
    if not holding and create:
        holding = CryptoHolding(user_id=user_id, symbol=symbol, quantity=0.0, total_cost=0.0, updated_at=utc_now())
        db.session.add(holding)
        db.session.flush()
    return holding


def get_user_crypto_holdings(user_id: int) -> list[CryptoHolding]:
    return CryptoHolding.query.filter_by(user_id=user_id).all()

def purge_old_crypto_trades(user_id: int | None = None) -> None:
    cutoff = utc_now() - timedelta(hours=1)
    query = CryptoTrade.query.filter(CryptoTrade.created_at.isnot(None), CryptoTrade.created_at < cutoff)
    if user_id is not None:
        query = query.filter_by(user_id=user_id)
    deleted = query.delete(synchronize_session=False)
    if deleted:
        db.session.commit()



def cleanup_old_crypto_trades(user_id: int | None = None) -> int:
    cutoff = utc_now() - timedelta(hours=1)
    query = CryptoTrade.query.filter(CryptoTrade.created_at < cutoff)
    if user_id is not None:
        query = query.filter(CryptoTrade.user_id == user_id)
    deleted = query.delete(synchronize_session=False)
    return int(deleted or 0)


def crypto_portfolio_payload(user: User) -> dict:
    purge_old_crypto_trades(user.id)

    holdings_by_symbol = {holding.symbol: holding for holding in get_user_crypto_holdings(user.id)}
    rows = []
    total_value = 0.0
    total_cost = 0.0

    for symbol in ("BTC", "ETH", "ADA"):
        asset = CRYPTO_ASSETS[symbol]
        holding = holdings_by_symbol.get(symbol)
        quantity = float(getattr(holding, "quantity", 0.0) or 0.0)
        cost = float(getattr(holding, "total_cost", 0.0) or 0.0)
        price = crypto_price_at(symbol, get_crypto_bucket())
        value = quantity * price
        pnl = value - cost
        pnl_percent = (pnl / cost * 100) if cost > 0 else 0.0
        avg_price = (cost / quantity) if quantity > 0 else 0.0
        total_value += value
        total_cost += cost
        rows.append({
            "symbol": symbol,
            "name": asset["name"],
            "emoji": asset["emoji"],
            "quantity": round(quantity, 8),
            "avg_price": round(avg_price, 4),
            "cost": round(cost, 2),
            "value": round(value, 2),
            "pnl": round(pnl, 2),
            "pnl_percent": round(pnl_percent, 2),
        })

    total_pnl = total_value - total_cost
    total_pnl_percent = (total_pnl / total_cost * 100) if total_cost > 0 else 0.0
    cutoff = utc_now() - timedelta(hours=1)
    recent_trades = CryptoTrade.query.filter(
        CryptoTrade.user_id == user.id,
        CryptoTrade.created_at >= cutoff,
    ).order_by(CryptoTrade.created_at.desc()).limit(8).all()
    return {
        "holdings": rows,
        "total_value": round(total_value, 2),
        "total_cost": round(total_cost, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_percent": round(total_pnl_percent, 2),
        "saldo": int(user.saldo or 0),
        "trades": [
            {
                "symbol": trade.symbol,
                "side": trade.side,
                "quantity": round(float(trade.quantity or 0), 8),
                "price": round(float(trade.price or 0), 4),
                "amount_pln": int(trade.amount_pln or 0),
                "created_at": trade.created_at.strftime("%Y-%m-%d %H:%M") if trade.created_at else "-",
            }
            for trade in recent_trades
        ],
    }


POLICE_JOBS = {"Policjant/ka", "Komendant Policji"}
POLICE_RANKS = [
    "Obywatel",
    "Posterunkowy",
    "Starszy posterunkowy",
    "Sierżant",
    "Starszy sierżant",
    "Sierżant sztabowy",
    "Młodszy aspirant",
    "Aspirant",
    "Starszy aspirant",
    "Aspirant sztabowy",
    "Podkomisarz",
    "Komisarz",
    "Nadkomisarz",
    "Podinspektor",
    "Młodszy inspektor",
    "Inspektor",
    "Nadinspektor",
    "Generalny inspektor",
    "Zastępca komendanta",
    "Komendant",
]
POLICE_RANK_ALIASES = {
    normalize_text("Komendant Policji"): "Komendant",
    normalize_text("komendant policji"): "Komendant",
}
for _rank in POLICE_RANKS:
    POLICE_RANK_ALIASES[normalize_text(_rank)] = _rank

# Jeżeli funkcjonariusz zamknie stronę, licznik służby zatrzyma się automatycznie
# po przekroczeniu tego czasu bez heartbeatów z przeglądarki.
POLICE_DUTY_HEARTBEAT_SECONDS = 75


PRISON_RANKS = [
    "Obywatel",
    "szeregowy SW",
    "starszy szeregowy SW",
    "kapral SW",
    "starszy kapral SW",
    "plutonowy SW",
    "sierżant SW",
    "starszy sierżant SW",
    "sierżant sztabowy SW",
    "starszy sierżant sztabowy SW",
    "młodszy chorąży SW",
    "chorąży SW",
    "starszy chorąży SW",
    "podporucznik SW",
    "porucznik SW",
    "kapitan SW",
    "major SW",
    "podpułkownik SW",
    "pułkownik SW",
    "Zastępca Naczelnika SW",
    "Naczelnik SW",
]

PRISON_RANK_ALIASES = {}
for _rank in PRISON_RANKS:
    PRISON_RANK_ALIASES[normalize_text(_rank)] = _rank

PRISON_JOB_ALIASES = {
    normalize_text("Funkcjonariusz Służby Więziennej"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Funkcjonariusz Sluzby Wieziennej"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Funkcjonariusz więzienia"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Funkcjonariusz wiezienia"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Pracownik więzienia"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Pracownik wiezienia"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Służba Więzienna"): "Funkcjonariusz Służby Więziennej",
    normalize_text("Sluzba Wiezienna"): "Funkcjonariusz Służby Więziennej",
    normalize_text("SW"): "Funkcjonariusz Służby Więziennej",

    # Szef frakcji — celowo dużo aliasów, bo w panelu prac można wpisać różne nazwy.
    normalize_text("Naczelnik Służby Więziennej"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik Sluzby Wieziennej"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik Służby Wieziennej"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik Sluzby Więziennej"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik więzienia"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik wiezienia"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik więzienny"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik wiezienny"): "Naczelnik Służby Więziennej",
    normalize_text("Naczelnik SW"): "Naczelnik Służby Więziennej",
}
PRISON_JOBS = {"Funkcjonariusz Służby Więziennej", "Naczelnik Służby Więziennej"}


def normalize_prison_job(value: str | None) -> str:
    normalized = normalize_text(value or "")
    direct = PRISON_JOB_ALIASES.get(normalized)
    if direct:
        return direct

    # Awaryjne rozpoznanie, żeby panel nie znikał po wpisaniu np.
    # "Naczelnik wiezienia", "naczelnik więzienia", "naczelnik sluzby wieziennej".
    if "naczelnik" in normalized and (
        "sw" in normalized
        or "wiezien" in normalized
        or "wieziennej" in normalized
        or "sluzbywieziennej" in normalized
    ):
        return "Naczelnik Służby Więziennej"

    if (
        "funkcjonariusz" in normalized
        and ("wiezien" in normalized or "wieziennej" in normalized or "sw" in normalized)
    ):
        return "Funkcjonariusz Służby Więziennej"

    return ""


def is_prison_job(value: str | None) -> bool:
    return bool(normalize_prison_job(value))


def is_prison_chief(user: User | SafeUser | None) -> bool:
    if not user:
        return False

    # Panel zarządzania SW ma się pokazywać wyłącznie wtedy, gdy PRACA albo PRACA 2
    # jest wpisana jako Naczelnik więzienia / Naczelnik SW / Naczelnik Służby Więziennej.
    # Sam stopień "Naczelnik SW" nie daje już dostępu, bo stopnie są aktami,
    # a uprawnienie ma wynikać z faktycznej pracy.
    return (
        normalize_prison_job(getattr(user, "praca", None)) == "Naczelnik Służby Więziennej"
        or normalize_prison_job(getattr(user, "praca_2", None)) == "Naczelnik Służby Więziennej"
    )


def normalize_prison_rank(rank: str | None, *, fallback_chief: bool = False) -> str:
    normalized = PRISON_RANK_ALIASES.get(normalize_text(rank or ""))
    if normalized:
        return normalized
    return "Naczelnik SW" if fallback_chief else "szeregowy SW"


def get_prison_rank(employee: User | SafeUser) -> str:
    return normalize_prison_rank(getattr(employee, "prison_rank", None), fallback_chief=is_prison_chief(employee))


def get_prison_rank_index(employee: User | SafeUser) -> int:
    try:
        return PRISON_RANKS.index(get_prison_rank(employee))
    except ValueError:
        return 1


def set_prison_rank(employee: User, rank: str) -> str:
    employee.prison_rank = normalize_prison_rank(rank, fallback_chief=False)
    return employee.prison_rank


def get_prison_employees() -> list[User]:
    candidates = User.query.filter(User.status == "approved").all()
    employees = [employee for employee in candidates if is_prison_job(employee.praca) or is_prison_job(employee.praca_2)]
    return sorted(
        employees,
        key=lambda employee: (
            -get_prison_rank_index(employee),
            (employee.nazwisko or "").lower(),
            (employee.imie or "").lower(),
        ),
    )


def get_prison_service_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        seconds = getattr(employee, "prison_service_seconds", None)
        if seconds is None:
            seconds = int(getattr(employee, "prison_service_minutes", 0) or 0) * 60
        return max(0, int(seconds or 0))
    except Exception:
        return 0


def sync_prison_service_minutes(employee: User | SafeUser) -> None:
    seconds = get_prison_service_seconds(employee)
    if hasattr(employee, "prison_service_seconds"):
        employee.prison_service_seconds = seconds
    if hasattr(employee, "prison_service_minutes"):
        employee.prison_service_minutes = seconds // 60


def get_total_prison_service_seconds(employees: list[User]) -> int:
    return sum(get_prison_service_seconds(employee) for employee in employees or [])


def get_prison_pluses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "prison_pluses", 0) or 0)))
    except Exception:
        return 0


def get_prison_minuses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "prison_minuses", 0) or 0)))
    except Exception:
        return 0


def get_prison_duty_session_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        return max(0, int(getattr(employee, "prison_duty_session_seconds", 0) or 0))
    except Exception:
        return 0


def get_prison_duty_status_label(status: str | None) -> str:
    status = (status or "off").lower()
    if status == "active":
        return "Na służbie"
    if status == "paused":
        return "Pauza"
    return "Poza służbą"


def is_prison_on_duty(employee: User | SafeUser | None) -> bool:
    if not employee:
        return False
    if (getattr(employee, "prison_duty_status", None) or "off") != "active":
        return False
    last_heartbeat = getattr(employee, "prison_duty_last_heartbeat_at", None)
    if not last_heartbeat:
        return False
    try:
        return (utc_now() - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS
    except Exception:
        return False


def refresh_prison_duty(employee: User, *, online_ping: bool = False) -> None:
    if not employee or not (is_prison_job(getattr(employee, "praca", None)) or is_prison_job(getattr(employee, "praca_2", None))):
        return

    now = utc_now()
    status = (getattr(employee, "prison_duty_status", None) or "off").lower()
    if status not in {"off", "active", "paused"}:
        employee.prison_duty_status = "off"
        status = "off"

    service_seconds = get_prison_service_seconds(employee)
    session_seconds = get_prison_duty_session_seconds(employee)

    if status == "active":
        last_heartbeat = getattr(employee, "prison_duty_last_heartbeat_at", None)
        last_tick = getattr(employee, "prison_duty_last_tick_at", None) or getattr(employee, "prison_duty_started_at", None) or now

        if last_heartbeat and (now - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS:
            elapsed = max(0, int((now - last_tick).total_seconds()))
            if elapsed:
                service_seconds += elapsed
                session_seconds += elapsed
            employee.prison_duty_last_tick_at = now
        elif online_ping and last_heartbeat is None:
            employee.prison_duty_last_tick_at = now
        else:
            employee.prison_duty_status = "paused"
            employee.prison_duty_last_tick_at = now

    if online_ping:
        employee.prison_duty_last_heartbeat_at = now

    employee.prison_service_seconds = max(0, int(service_seconds))
    employee.prison_service_minutes = employee.prison_service_seconds // 60
    employee.prison_duty_session_seconds = max(0, int(session_seconds))


def refresh_prison_duty_many(employees: list[User]) -> None:
    changed = False
    for employee in employees or []:
        before = (
            getattr(employee, "prison_duty_status", None),
            getattr(employee, "prison_service_seconds", None),
            getattr(employee, "prison_duty_session_seconds", None),
        )
        refresh_prison_duty(employee)
        after = (
            getattr(employee, "prison_duty_status", None),
            getattr(employee, "prison_service_seconds", None),
            getattr(employee, "prison_duty_session_seconds", None),
        )
        if before != after:
            changed = True
    if changed:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć służby SW: {e}")


def get_prison_on_duty_count(employees: list[User]) -> int:
    return sum(1 for employee in employees or [] if is_prison_on_duty(employee))


def get_active_prison_employees() -> list[User]:
    employees = get_prison_employees()
    if employees:
        refresh_prison_duty_many(employees)
    return [employee for employee in employees if is_prison_on_duty(employee)]


def get_pending_prison_calls() -> list[PrisonCall]:
    return PrisonCall.query.filter_by(status="pending").order_by(PrisonCall.created_at.desc()).all()


def get_pending_prison_calls_count() -> int:
    return PrisonCall.query.filter_by(status="pending").count()


def get_prison_accepted_calls_count(employee: User | SafeUser | None) -> int:
    if not employee or not getattr(employee, "id", None):
        return 0
    query = PrisonCall.query.filter(
        PrisonCall.status == "accepted",
        PrisonCall.accepted_by_user_id == employee.id,
    )
    reset_at = getattr(employee, "prison_calls_reset_at", None)
    if reset_at:
        query = query.filter(PrisonCall.accepted_at >= reset_at)
    return int(query.count() or 0)


def cleanup_expired_prison_service_sessions() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PrisonServiceSession.query.filter(PrisonServiceSession.ended_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii służb SW: {e}")
        return 0


def get_prison_service_history(user: User, limit: int = 50) -> list[PrisonServiceSession]:
    cleanup_expired_prison_service_sessions()
    return PrisonServiceSession.query.filter_by(user_id=user.id).order_by(PrisonServiceSession.ended_at.desc()).limit(limit).all()


PRM_RANKS = [
    "Obywatel",
    "Ratownik medyczny",
    "Starszy ratownik medyczny",
    "Młodszy specjalista PRM",
    "Specjalista PRM",
    "Starszy specjalista PRM",
    "Koordynator PRM",
    "Zastępca Prezesa szpitala",
    "Prezes szpitala",
]

PRM_RANK_ALIASES = {normalize_text(rank): rank for rank in PRM_RANKS}

PRM_JOB_ALIASES = {
    normalize_text("Ratownik medyczny"): "Ratownik medyczny",
    normalize_text("Ratownik"): "Ratownik medyczny",
    normalize_text("PRM"): "Ratownik medyczny",
    normalize_text("Pogotowie Ratunkowe"): "Ratownik medyczny",
    normalize_text("Pogotowie"): "Ratownik medyczny",
    normalize_text("Prezes szpitala"): "Prezes szpitala",
    normalize_text("Prezes Szpitala"): "Prezes szpitala",
    normalize_text("Dyrektor szpitala"): "Prezes szpitala",
    normalize_text("Prezes PRM"): "Prezes szpitala",
}
PRM_JOBS = {"Ratownik medyczny", "Prezes szpitala"}


def normalize_prm_job(value: str | None) -> str:
    normalized = normalize_text(value or "")
    direct = PRM_JOB_ALIASES.get(normalized)
    if direct:
        return direct
    if "prezes" in normalized and ("szpital" in normalized or "prm" in normalized or "pogotow" in normalized):
        return "Prezes szpitala"
    if "dyrektor" in normalized and "szpital" in normalized:
        return "Prezes szpitala"
    if "ratownik" in normalized or "pogotow" in normalized or normalized == "prm":
        return "Ratownik medyczny"
    return ""


def is_prm_job(value: str | None) -> bool:
    return bool(normalize_prm_job(value))


def is_prm_chief(user: User | SafeUser | None) -> bool:
    if not user:
        return False
    return normalize_prm_job(getattr(user, "praca", None)) == "Prezes szpitala" or normalize_prm_job(getattr(user, "praca_2", None)) == "Prezes szpitala"


def normalize_prm_rank(rank: str | None, *, fallback_chief: bool = False) -> str:
    normalized = PRM_RANK_ALIASES.get(normalize_text(rank or ""))
    if normalized:
        return normalized
    return "Prezes szpitala" if fallback_chief else "Ratownik medyczny"


def get_prm_rank(employee: User | SafeUser) -> str:
    return normalize_prm_rank(getattr(employee, "prm_rank", None), fallback_chief=is_prm_chief(employee))


def get_prm_rank_index(employee: User | SafeUser) -> int:
    try:
        return PRM_RANKS.index(get_prm_rank(employee))
    except ValueError:
        return 1


def set_prm_rank(employee: User, rank: str) -> str:
    employee.prm_rank = normalize_prm_rank(rank, fallback_chief=False)
    return employee.prm_rank


def get_prm_employees() -> list[User]:
    candidates = User.query.filter(User.status == "approved").all()
    employees = [employee for employee in candidates if is_prm_job(employee.praca) or is_prm_job(employee.praca_2)]
    return sorted(employees, key=lambda employee: (-get_prm_rank_index(employee), (employee.nazwisko or "").lower(), (employee.imie or "").lower()))


def get_prm_service_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        seconds = getattr(employee, "prm_service_seconds", None)
        if seconds is None:
            seconds = int(getattr(employee, "prm_service_minutes", 0) or 0) * 60
        return max(0, int(seconds or 0))
    except Exception:
        return 0


def sync_prm_service_minutes(employee: User | SafeUser) -> None:
    seconds = get_prm_service_seconds(employee)
    if hasattr(employee, "prm_service_seconds"):
        employee.prm_service_seconds = seconds
    if hasattr(employee, "prm_service_minutes"):
        employee.prm_service_minutes = seconds // 60


def get_total_prm_service_seconds(employees: list[User]) -> int:
    return sum(get_prm_service_seconds(employee) for employee in employees or [])


def get_prm_pluses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "prm_pluses", 0) or 0)))
    except Exception:
        return 0


def get_prm_minuses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "prm_minuses", 0) or 0)))
    except Exception:
        return 0


def fire_prm_employee(employee: User) -> None:
    if is_prm_job(getattr(employee, "praca", None)):
        employee.praca = "Obywatel"
    if is_prm_job(getattr(employee, "praca_2", None)):
        employee.praca_2 = "Brak"
    employee.prm_rank = "Obywatel"


def promote_prm_employee(employee: User) -> tuple[str, str, bool]:
    current_rank = get_prm_rank(employee)
    current_index = PRM_RANKS.index(current_rank)
    if current_index >= len(PRM_RANKS) - 1:
        set_prm_rank(employee, current_rank)
        return current_rank, current_rank, False
    new_rank = PRM_RANKS[current_index + 1]
    set_prm_rank(employee, new_rank)
    return current_rank, new_rank, True


def degrade_prm_employee(employee: User) -> tuple[str, str, bool, bool]:
    current_rank = get_prm_rank(employee)
    current_index = PRM_RANKS.index(current_rank)
    if current_index <= 0:
        set_prm_rank(employee, "Obywatel")
        return current_rank, "Obywatel", False, current_rank == "Obywatel"

    new_rank = PRM_RANKS[current_index - 1]
    set_prm_rank(employee, new_rank)
    fired = new_rank == "Obywatel"
    if fired:
        fire_prm_employee(employee)
    return current_rank, new_rank, True, fired


def get_prm_duty_session_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        return max(0, int(getattr(employee, "prm_duty_session_seconds", 0) or 0))
    except Exception:
        return 0


def get_prm_duty_status_label(status: str | None) -> str:
    status = (status or "off").lower()
    if status == "active":
        return "Na służbie"
    if status == "paused":
        return "Pauza"
    return "Poza służbą"


def is_prm_on_duty(employee: User | SafeUser | None) -> bool:
    if not employee:
        return False
    if (getattr(employee, "prm_duty_status", None) or "off") != "active":
        return False
    last_heartbeat = getattr(employee, "prm_duty_last_heartbeat_at", None)
    if not last_heartbeat:
        return False
    try:
        return (utc_now() - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS
    except Exception:
        return False


def refresh_prm_duty(employee: User, *, online_ping: bool = False) -> None:
    if not employee or not (is_prm_job(getattr(employee, "praca", None)) or is_prm_job(getattr(employee, "praca_2", None))):
        return

    now = utc_now()
    status = (getattr(employee, "prm_duty_status", None) or "off").lower()
    if status not in {"off", "active", "paused"}:
        employee.prm_duty_status = "off"
        status = "off"

    service_seconds = get_prm_service_seconds(employee)
    session_seconds = get_prm_duty_session_seconds(employee)

    if status == "active":
        last_heartbeat = getattr(employee, "prm_duty_last_heartbeat_at", None)
        last_tick = getattr(employee, "prm_duty_last_tick_at", None) or getattr(employee, "prm_duty_started_at", None) or now
        if last_heartbeat and (now - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS:
            elapsed = max(0, int((now - last_tick).total_seconds()))
            if elapsed:
                service_seconds += elapsed
                session_seconds += elapsed
            employee.prm_duty_last_tick_at = now
        elif online_ping and last_heartbeat is None:
            employee.prm_duty_last_tick_at = now
        else:
            employee.prm_duty_status = "paused"
            employee.prm_duty_last_tick_at = now

    if online_ping:
        employee.prm_duty_last_heartbeat_at = now

    employee.prm_service_seconds = max(0, int(service_seconds))
    employee.prm_service_minutes = employee.prm_service_seconds // 60
    employee.prm_duty_session_seconds = max(0, int(session_seconds))


def refresh_prm_duty_many(employees: list[User]) -> None:
    changed = False
    for employee in employees or []:
        before = (getattr(employee, "prm_duty_status", None), getattr(employee, "prm_service_seconds", None), getattr(employee, "prm_duty_session_seconds", None))
        refresh_prm_duty(employee)
        after = (getattr(employee, "prm_duty_status", None), getattr(employee, "prm_service_seconds", None), getattr(employee, "prm_duty_session_seconds", None))
        if before != after:
            changed = True
    if changed:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć służby PRM: {e}")


def get_prm_on_duty_count(employees: list[User]) -> int:
    return sum(1 for employee in employees or [] if is_prm_on_duty(employee))


def cleanup_expired_prm_reports() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PrmReport.query.filter(PrmReport.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się usunąć starych raportów PRM: {e}")
        return 0


def get_prm_reports(limit: int = 200) -> list[PrmReport]:
    cleanup_expired_prm_reports()
    return PrmReport.query.order_by(PrmReport.created_at.desc()).limit(limit).all()


def mark_prm_reports_seen(viewer: User) -> int:
    cleanup_expired_prm_reports()
    try:
        reports = PrmReport.query.filter(PrmReport.viewed_at.is_(None)).all()
        now = utc_now()
        for report in reports:
            report.viewed_at = now
            report.viewed_by_user_id = viewer.id
            report.viewed_by_name = viewer.full_name()
        if reports:
            db.session.commit()
        return len(reports)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się oznaczyć raportów PRM jako odczytane: {e}")
        return 0


def cleanup_expired_prm_announcements() -> int:
    cutoff = utc_now() - timedelta(days=30)
    try:
        deleted = PrmAnnouncement.query.filter(PrmAnnouncement.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić ogłoszeń PRM: {e}")
        return 0


def get_prm_announcements(limit: int = 100) -> list[PrmAnnouncement]:
    cleanup_expired_prm_announcements()
    return PrmAnnouncement.query.order_by(PrmAnnouncement.created_at.desc()).limit(limit).all()


def cleanup_expired_prm_service_sessions() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PrmServiceSession.query.filter(PrmServiceSession.ended_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii służb PRM: {e}")
        return 0


def get_prm_service_history(user: User, limit: int = 50) -> list[PrmServiceSession]:
    cleanup_expired_prm_service_sessions()
    return PrmServiceSession.query.filter_by(user_id=user.id).order_by(PrmServiceSession.ended_at.desc()).limit(limit).all()


PSP_RANKS = [
    "Służba Przygotowawcza",
    "Strażak",
    "Starszy Strażak",
    "Sekcyjny",
    "Starszy Sekcyjny",
    "Młodszy Ogniomistrz",
    "Ogniomistrz",
    "Starszy Ogniomistrz",
    "Młodszy Aspirant",
    "Aspirant",
    "Starszy Aspirant",
    "Aspirant Sztabowy",
    "Młodszy Kapitan",
    "Kapitan",
    "Starszy Kapitan",
    "Młodszy Brygadier",
    "Brygadier",
    "Starszy Brygadier",
    "Nadbrygadier",
    "Członek Zarządu",
    "Zastępca Dowódcy JRG",
    "Dowódca JRG",
    "Rzecznik Prasowy",
    "Zastępca Komendanta",
    "Komendant Powiatowy Straży",
]

PSP_RANK_ALIASES = {normalize_text(rank): rank for rank in PSP_RANKS}
PSP_RANK_ALIASES[normalize_text("Komendant Powiatowy")] = "Komendant Powiatowy Straży"
PSP_RANK_ALIASES[normalize_text("Komendat Powiatowy Straży")] = "Komendant Powiatowy Straży"
PSP_RANK_ALIASES[normalize_text("Generał brygadier")] = "Komendant Powiatowy Straży"
PSP_RANK_ALIASES[normalize_text("General brygadier")] = "Komendant Powiatowy Straży"

PSP_JOB_ALIASES = {
    normalize_text("Strażak"): "Strażak PSP",
    normalize_text("Strazak"): "Strażak PSP",
    normalize_text("Straż Pożarna"): "Strażak PSP",
    normalize_text("Straz Pozarna"): "Strażak PSP",
    normalize_text("PSP"): "Strażak PSP",
    normalize_text("Państwowa Straż Pożarna"): "Strażak PSP",
    normalize_text("Panstwowa Straz Pozarna"): "Strażak PSP",
    normalize_text("Strażak PSP"): "Strażak PSP",
    normalize_text("Strazak PSP"): "Strażak PSP",
    normalize_text("Komendant Powiatowy Straży"): "Komendant Powiatowy Straży",
    normalize_text("Komendat Powiatowy Straży"): "Komendant Powiatowy Straży",
    normalize_text("Komendant Powiatowy Strazy"): "Komendant Powiatowy Straży",
    normalize_text("Komendant Powiatowy PSP"): "Komendant Powiatowy Straży",
    normalize_text("Komendant PSP"): "Komendant Powiatowy Straży",
    normalize_text("Komendant Powiatowy"): "Komendant Powiatowy Straży",
    normalize_text("Generał brygadier"): "Komendant Powiatowy Straży",
    normalize_text("General brygadier"): "Komendant Powiatowy Straży",
}
PSP_JOBS = {"Strażak PSP", "Komendant Powiatowy Straży"}


def normalize_psp_job(value: str | None) -> str:
    normalized = normalize_text(value or "")
    direct = PSP_JOB_ALIASES.get(normalized)
    if direct:
        return direct
    if "komendant" in normalized and ("psp" in normalized or "straz" in normalized or "powiat" in normalized):
        return "Komendant Powiatowy Straży"
    if "generalbrygadier" in normalized or "generalbrygadier" in normalized:
        return "Komendant Powiatowy Straży"
    if "straz" in normalized or normalized == "psp":
        return "Strażak PSP"
    return ""


def is_psp_job(value: str | None) -> bool:
    return bool(normalize_psp_job(value))


def is_psp_chief(user: User | SafeUser | None) -> bool:
    if not user:
        return False
    return normalize_psp_job(getattr(user, "praca", None)) == "Komendant Powiatowy Straży" or normalize_psp_job(getattr(user, "praca_2", None)) == "Komendant Powiatowy Straży"


def normalize_psp_rank(rank: str | None, *, fallback_chief: bool = False) -> str:
    normalized = PSP_RANK_ALIASES.get(normalize_text(rank or ""))
    if normalized:
        return normalized
    return "Komendant Powiatowy Straży" if fallback_chief else "Służba Przygotowawcza"


def get_psp_rank(employee: User | SafeUser) -> str:
    return normalize_psp_rank(getattr(employee, "psp_rank", None), fallback_chief=is_psp_chief(employee))


def get_psp_rank_index(employee: User | SafeUser) -> int:
    try:
        return PSP_RANKS.index(get_psp_rank(employee))
    except ValueError:
        return 0


def set_psp_rank(employee: User, rank: str) -> str:
    employee.psp_rank = normalize_psp_rank(rank, fallback_chief=False)
    return employee.psp_rank


def get_psp_employees() -> list[User]:
    candidates = User.query.filter(User.status == "approved").all()
    employees = [employee for employee in candidates if is_psp_job(employee.praca) or is_psp_job(employee.praca_2)]
    return sorted(employees, key=lambda employee: (-get_psp_rank_index(employee), (employee.nazwisko or "").lower(), (employee.imie or "").lower()))


def get_psp_service_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        seconds = getattr(employee, "psp_service_seconds", None)
        if seconds is None:
            seconds = int(getattr(employee, "psp_service_minutes", 0) or 0) * 60
        return max(0, int(seconds or 0))
    except Exception:
        return 0


def sync_psp_service_minutes(employee: User | SafeUser) -> None:
    seconds = get_psp_service_seconds(employee)
    if hasattr(employee, "psp_service_seconds"):
        employee.psp_service_seconds = seconds
    if hasattr(employee, "psp_service_minutes"):
        employee.psp_service_minutes = seconds // 60


def get_total_psp_service_seconds(employees: list[User]) -> int:
    return sum(get_psp_service_seconds(employee) for employee in employees or [])


def get_psp_pluses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "psp_pluses", 0) or 0)))
    except Exception:
        return 0


def get_psp_minuses(employee: User | SafeUser) -> int:
    try:
        return max(0, min(5, int(getattr(employee, "psp_minuses", 0) or 0)))
    except Exception:
        return 0


def fire_psp_employee(employee: User) -> None:
    if is_psp_job(getattr(employee, "praca", None)):
        employee.praca = "Obywatel"
    if is_psp_job(getattr(employee, "praca_2", None)):
        employee.praca_2 = "Brak"
    employee.psp_rank = "Służba Przygotowawcza"


def promote_psp_employee(employee: User) -> tuple[str, str, bool]:
    current_rank = get_psp_rank(employee)
    current_index = PSP_RANKS.index(current_rank)
    if current_index >= len(PSP_RANKS) - 1:
        set_psp_rank(employee, current_rank)
        return current_rank, current_rank, False
    new_rank = PSP_RANKS[current_index + 1]
    set_psp_rank(employee, new_rank)
    return current_rank, new_rank, True


def degrade_psp_employee(employee: User) -> tuple[str, str, bool, bool]:
    current_rank = get_psp_rank(employee)
    current_index = PSP_RANKS.index(current_rank)
    if current_index <= 0:
        set_psp_rank(employee, "Służba Przygotowawcza")
        return current_rank, "Służba Przygotowawcza", False, False

    new_rank = PSP_RANKS[current_index - 1]
    set_psp_rank(employee, new_rank)
    return current_rank, new_rank, True, False


def get_psp_duty_session_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        return max(0, int(getattr(employee, "psp_duty_session_seconds", 0) or 0))
    except Exception:
        return 0


def get_psp_duty_status_label(status: str | None) -> str:
    status = (status or "off").lower()
    if status == "active":
        return "Na służbie"
    if status == "paused":
        return "Pauza"
    return "Poza służbą"


def is_psp_on_duty(employee: User | SafeUser | None) -> bool:
    if not employee:
        return False
    if (getattr(employee, "psp_duty_status", None) or "off") != "active":
        return False
    last_heartbeat = getattr(employee, "psp_duty_last_heartbeat_at", None)
    if not last_heartbeat:
        return False
    try:
        return (utc_now() - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS
    except Exception:
        return False


def refresh_psp_duty(employee: User, *, online_ping: bool = False) -> None:
    if not employee or not (is_psp_job(getattr(employee, "praca", None)) or is_psp_job(getattr(employee, "praca_2", None))):
        return

    now = utc_now()
    status = (getattr(employee, "psp_duty_status", None) or "off").lower()
    if status not in {"off", "active", "paused"}:
        employee.psp_duty_status = "off"
        status = "off"

    service_seconds = get_psp_service_seconds(employee)
    session_seconds = get_psp_duty_session_seconds(employee)

    if status == "active":
        last_heartbeat = getattr(employee, "psp_duty_last_heartbeat_at", None)
        last_tick = getattr(employee, "psp_duty_last_tick_at", None) or getattr(employee, "psp_duty_started_at", None) or now
        if last_heartbeat and (now - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS:
            elapsed = max(0, int((now - last_tick).total_seconds()))
            if elapsed:
                service_seconds += elapsed
                session_seconds += elapsed
            employee.psp_duty_last_tick_at = now
        elif online_ping and last_heartbeat is None:
            employee.psp_duty_last_tick_at = now
        else:
            employee.psp_duty_status = "paused"
            employee.psp_duty_last_tick_at = now

    if online_ping:
        employee.psp_duty_last_heartbeat_at = now

    employee.psp_service_seconds = max(0, int(service_seconds))
    employee.psp_service_minutes = employee.psp_service_seconds // 60
    employee.psp_duty_session_seconds = max(0, int(session_seconds))


def refresh_psp_duty_many(employees: list[User]) -> None:
    changed = False
    for employee in employees or []:
        before = (getattr(employee, "psp_duty_status", None), getattr(employee, "psp_service_seconds", None), getattr(employee, "psp_duty_session_seconds", None))
        refresh_psp_duty(employee)
        after = (getattr(employee, "psp_duty_status", None), getattr(employee, "psp_service_seconds", None), getattr(employee, "psp_duty_session_seconds", None))
        if before != after:
            changed = True
    if changed:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć służby PSP: {e}")


def get_psp_on_duty_count(employees: list[User]) -> int:
    return sum(1 for employee in employees or [] if is_psp_on_duty(employee))


def cleanup_expired_psp_announcements() -> int:
    cutoff = utc_now() - timedelta(days=30)
    try:
        deleted = PspAnnouncement.query.filter(PspAnnouncement.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić ogłoszeń PSP: {e}")
        return 0


def get_psp_announcements(limit: int = 100) -> list[PspAnnouncement]:
    cleanup_expired_psp_announcements()
    return PspAnnouncement.query.order_by(PspAnnouncement.created_at.desc()).limit(limit).all()


def cleanup_expired_psp_service_sessions() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PspServiceSession.query.filter(PspServiceSession.ended_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii służb PSP: {e}")
        return 0


def get_psp_service_history(user: User, limit: int = 50) -> list[PspServiceSession]:
    cleanup_expired_psp_service_sessions()
    return PspServiceSession.query.filter_by(user_id=user.id).order_by(PspServiceSession.ended_at.desc()).limit(limit).all()


def get_pending_prm_applications() -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(department="PRM", status="pending").order_by(PoliceApplication.created_at.asc()).all()


def get_prm_application_archive(limit: int = 100) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter(
        PoliceApplication.department == "PRM",
        PoliceApplication.status.in_(["approved", "rejected"]),
    ).order_by(PoliceApplication.reviewed_at.desc().nullslast(), PoliceApplication.created_at.desc()).limit(limit).all()


def user_has_pending_prm_application(user: User) -> bool:
    return PoliceApplication.query.filter_by(applicant_user_id=user.id, department="PRM", status="pending").first() is not None


def grant_prm_job_after_acceptance(applicant: User) -> None:
    if is_prm_job(applicant.praca) or is_prm_job(applicant.praca_2):
        if not getattr(applicant, "prm_rank", None) or get_prm_rank(applicant) == "Obywatel":
            applicant.prm_rank = "Ratownik medyczny"
        return

    if applicant.praca in ("Obywatel", "Brak", None, ""):
        applicant.praca = "Ratownik medyczny"
    elif applicant.praca_2 in ("Obywatel", "Brak", None, ""):
        applicant.praca_2 = "Ratownik medyczny"
    else:
        applicant.praca_2 = "Ratownik medyczny"

    applicant.prm_rank = "Ratownik medyczny"


PRM_WHOLESALE_ITEMS = {
    key: {
        "label": data["name"],
        "unit_price": int(data["unit_price"]),
        "description": f"{data['name']} — medyczny przedmiot PRM możliwy do użycia po przekazaniu do ekwipunku.",
        "emoji": data["emoji"],
    }
    for key, data in PRM_MEDICAL_ITEMS.items()
}

def empty_prm_inventory() -> dict:
    return {key: 0 for key in PRM_WHOLESALE_ITEMS.keys()}


def load_prm_inventory(account: PrmFactionAccount | None) -> dict:
    stock = empty_prm_inventory()
    if not account:
        return stock

    try:
        raw = json.loads(account.inventory_json or "{}")
        if isinstance(raw, dict):
            for key in stock.keys():
                stock[key] = max(0, int(raw.get(key, 0) or 0))
    except Exception:
        pass

    # Migracja ze starego pola medykamenty z v40, żeby nic nie zniknęło po aktualizacji.
    try:
        legacy = int(getattr(account, "medykamenty", 0) or 0)
        if legacy > 0 and sum(stock.values()) == 0:
            stock["bandaze"] = legacy
    except Exception:
        pass

    return stock


def save_prm_inventory(account: PrmFactionAccount, stock: dict) -> None:
    normalized = empty_prm_inventory()
    for key in normalized.keys():
        try:
            normalized[key] = max(0, int(stock.get(key, 0) or 0))
        except Exception:
            normalized[key] = 0
    account.inventory_json = json.dumps(normalized, ensure_ascii=False)
    account.medykamenty = sum(normalized.values())
    account.updated_at = utc_now()


def get_prm_faction_account() -> PrmFactionAccount:
    account = PrmFactionAccount.query.get(1)
    if not account:
        account = PrmFactionAccount(
            id=1,
            balance=100000,
            medykamenty=0,
            inventory_json=json.dumps(empty_prm_inventory(), ensure_ascii=False),
            updated_at=utc_now(),
        )
        db.session.add(account)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            account = PrmFactionAccount.query.get(1)
            if not account:
                raise

    if not getattr(account, "inventory_json", None):
        save_prm_inventory(account, empty_prm_inventory())
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

    return account


def get_prm_stock_rows(account: PrmFactionAccount | None = None) -> list[dict]:
    account = account or get_prm_faction_account()
    stock = load_prm_inventory(account)
    rows = []
    for key, item in PRM_WHOLESALE_ITEMS.items():
        rows.append({
            "key": key,
            "label": item["label"],
            "emoji": item.get("emoji", "💊"),
            "unit_price": int(item["unit_price"]),
            "description": item.get("description", ""),
            "stock": int(stock.get(key, 0) or 0),
        })
    return rows


def get_prm_wholesale_items() -> list[dict]:
    return get_prm_stock_rows()


def add_prm_bank_entry(
    entry_type: str,
    title: str,
    amount: int,
    balance_after: int,
    actor: User | None = None,
    description: str | None = None,
) -> PrmBankEntry:
    entry = PrmBankEntry(
        entry_type=(entry_type or "").strip().lower(),
        title=(title or "").strip()[:180],
        description=(description or "").strip() if description else None,
        amount=int(amount or 0),
        balance_after=int(balance_after or 0),
        actor_user_id=getattr(actor, "id", None),
        actor_name=actor.full_name() if actor else None,
        actor_login=getattr(actor, "login", None),
        created_at=utc_now(),
    )
    db.session.add(entry)
    return entry


def get_prm_bank_history(limit: int = 120) -> list[PrmBankEntry]:
    return PrmBankEntry.query.order_by(PrmBankEntry.created_at.desc()).limit(limit).all()


def generate_prm_invoice_number() -> str:
    year = utc_now().year
    prefix = f"PR-{year}-"
    count = PrmInvoice.query.filter(PrmInvoice.invoice_number.like(f"{prefix}%")).count() + 1
    number = f"{prefix}{count:03d}"
    while PrmInvoice.query.filter_by(invoice_number=number).first():
        count += 1
        number = f"{prefix}{count:03d}"
    return number


def get_prm_invoices_for_user(user: User | None, limit: int = 200) -> list[PrmInvoice]:
    if not user:
        return []
    return PrmInvoice.query.filter_by(patient_user_id=user.id).order_by(PrmInvoice.created_at.desc()).limit(limit).all()


def get_prm_invoices_total(invoices: list[PrmInvoice]) -> int:
    return sum(int(invoice.total_amount or 0) for invoice in invoices or [])


def build_prm_invoice_mail(invoice: PrmInvoice) -> str:
    created = invoice.created_at.strftime("%Y-%m-%d %H:%M") if invoice.created_at else "-"
    return f"""FAKTURA MEDYCZNA PRM

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Numer faktury: {invoice.invoice_number}
Data i godzina: {created}
Status płatności: {invoice.payment_status.upper()}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Wystawiający:
{invoice.issuer_name}
Stopień/funkcja: {invoice.issuer_rank}
Login: @{invoice.issuer_login}

Odbiorca / pacjent:
{invoice.patient_name}
PESEL: {invoice.patient_pesel}
Login: @{invoice.patient_login}

Kod wezwania / powód:
{invoice.reason_code}

Koszt jednostkowy:
{format_money(invoice.unit_cost)} PLN

Suma do zapłaty:
{format_money(invoice.total_amount)} PLN

Płatność została pobrana automatycznie z konta bankowego pacjenta i zaksięgowana na koncie PRM.

Pogotowie Ratunkowe CieszynRP
"""


def fire_prison_employee(employee: User) -> None:
    if is_prison_job(getattr(employee, "praca", None)):
        employee.praca = "Obywatel"
    if is_prison_job(getattr(employee, "praca_2", None)):
        employee.praca_2 = "Brak"
    employee.prison_rank = "Obywatel"


def promote_prison_employee(employee: User) -> tuple[str, str, bool]:
    current_rank = get_prison_rank(employee)
    current_index = PRISON_RANKS.index(current_rank)
    if current_index >= len(PRISON_RANKS) - 1:
        set_prison_rank(employee, current_rank)
        return current_rank, current_rank, False
    new_rank = PRISON_RANKS[current_index + 1]
    set_prison_rank(employee, new_rank)
    return current_rank, new_rank, True


def degrade_prison_employee(employee: User) -> tuple[str, str, bool, bool]:
    current_rank = get_prison_rank(employee)
    current_index = PRISON_RANKS.index(current_rank)
    if current_index <= 0:
        set_prison_rank(employee, "Obywatel")
        return current_rank, "Obywatel", False, current_rank == "Obywatel"

    new_rank = PRISON_RANKS[current_index - 1]
    set_prison_rank(employee, new_rank)
    fired = new_rank == "Obywatel"
    if fired:
        fire_prison_employee(employee)
    return current_rank, new_rank, True, fired



JUSTICE_CANONICAL_JOBS = {
    "Adwokat",
    "Prokurator",
    "Sędzia",
    "Prezes Sądu Rejonowego",
}
JUSTICE_EMPLOYEE_JOBS = {"Adwokat", "Prokurator", "Sędzia"}
JUSTICE_ROLE_LABELS = {
    "Prezes Sądu Rejonowego": "PREZES SĄDU",
    "Sędzia": "SĘDZIA",
    "Prokurator": "PROKURATOR",
    "Adwokat": "ADWOKAT",
}
JUSTICE_ROLE_PRIORITY = {
    "Sędzia": 0,
    "Prokurator": 1,
    "Adwokat": 2,
}
JUSTICE_ROLE_ALIASES = {
    normalize_text("Adwokat"): "Adwokat",
    normalize_text("Adwokat/ka"): "Adwokat",
    normalize_text("Adwokatka"): "Adwokat",
    normalize_text("Prokurator"): "Prokurator",
    normalize_text("Prokuratorka"): "Prokurator",
    normalize_text("Sędzia"): "Sędzia",
    normalize_text("Sedzia"): "Sędzia",
    normalize_text("Prezes Sądu Rejonowego"): "Prezes Sądu Rejonowego",
    normalize_text("Prezes Sądu"): "Prezes Sądu Rejonowego",
    normalize_text("Prezes Sadu Rejonowego"): "Prezes Sądu Rejonowego",
    normalize_text("Prezes Sadu"): "Prezes Sądu Rejonowego",
}
JUSTICE_JOBS = set(JUSTICE_CANONICAL_JOBS)


def normalize_justice_job(value: str | None) -> str:
    return JUSTICE_ROLE_ALIASES.get(normalize_text(value or ""), "")


def is_justice_job(value: str | None) -> bool:
    return bool(normalize_justice_job(value))


def is_justice_employee_job(value: str | None) -> bool:
    return normalize_justice_job(value) in JUSTICE_EMPLOYEE_JOBS


def is_court_president(user: User | SafeUser | None) -> bool:
    if not user:
        return False
    return normalize_justice_job(getattr(user, "praca", None)) == "Prezes Sądu Rejonowego" or normalize_justice_job(getattr(user, "praca_2", None)) == "Prezes Sądu Rejonowego"


def get_justice_role(user: User | SafeUser | None) -> str:
    if not user:
        return "Brak"
    for value in (getattr(user, "praca", None), getattr(user, "praca_2", None)):
        normalized = normalize_justice_job(value)
        if normalized:
            return normalized
    return "Brak"


def get_justice_employee_role(user: User | SafeUser | None) -> str:
    """Rola do listy pracowników zarządu.

    Jeżeli Prezes Sądu ma drugą pracę jako Adwokat/Prokurator/Sędzia,
    na liście pracowników trafia do odpowiedniej grupy pracowniczej,
    a nie wypada poza SĘDZIA / PROKURATORZY / ADWOKACI.
    """
    if not user:
        return "Brak"
    for value in (getattr(user, "praca", None), getattr(user, "praca_2", None)):
        normalized = normalize_justice_job(value)
        if normalized in JUSTICE_EMPLOYEE_JOBS:
            return normalized
    return "Brak"


def get_justice_role_label(user: User | SafeUser | None) -> str:
    return JUSTICE_ROLE_LABELS.get(get_justice_role(user), get_justice_role(user))


def get_justice_employee_role_label(user: User | SafeUser | None) -> str:
    employee_role = get_justice_employee_role(user)
    return JUSTICE_ROLE_LABELS.get(employee_role, employee_role)


def get_justice_role_priority(user: User | SafeUser | None) -> int:
    return JUSTICE_ROLE_PRIORITY.get(get_justice_employee_role(user), 99)


def get_justice_employees() -> list[User]:
    # Nie polegamy tylko na SQL .in_(), bo prace mogły mieć warianty nazw
    # typu "Adwokat/ka" albo "Prezes Sądu". Filtrujemy normalizatorem w Pythonie.
    candidates = User.query.filter(User.status == "approved").all()
    employees = [
        employee for employee in candidates
        if is_justice_employee_job(getattr(employee, "praca", None)) or is_justice_employee_job(getattr(employee, "praca_2", None))
    ]
    return sorted(
        employees,
        key=lambda employee: (
            get_justice_role_priority(employee),
            (employee.nazwisko or "").lower(),
            (employee.imie or "").lower(),
        ),
    )


def get_justice_service_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        seconds = getattr(employee, "justice_service_seconds", None)
        if seconds is None:
            seconds = int(getattr(employee, "justice_service_minutes", 0) or 0) * 60
        return max(0, int(seconds or 0))
    except Exception:
        return 0


def sync_justice_service_minutes(employee: User | SafeUser) -> None:
    seconds = get_justice_service_seconds(employee)
    if hasattr(employee, "justice_service_seconds"):
        employee.justice_service_seconds = seconds
    if hasattr(employee, "justice_service_minutes"):
        employee.justice_service_minutes = seconds // 60


def get_justice_duty_session_seconds(employee: User | SafeUser | None) -> int:
    if not employee:
        return 0
    try:
        return max(0, int(getattr(employee, "justice_duty_session_seconds", 0) or 0))
    except Exception:
        return 0


def get_justice_duty_status_label(status: str | None) -> str:
    status = (status or "off").lower()
    if status == "active":
        return "Na służbie"
    if status == "paused":
        return "Pauza"
    return "Poza służbą"


def is_justice_on_duty(employee: User | SafeUser | None) -> bool:
    if not employee:
        return False
    if (getattr(employee, "justice_duty_status", None) or "off") != "active":
        return False
    last_heartbeat = getattr(employee, "justice_duty_last_heartbeat_at", None)
    if not last_heartbeat:
        return False
    try:
        return (utc_now() - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS
    except Exception:
        return False


def refresh_justice_duty(employee: User, *, online_ping: bool = False) -> None:
    if not employee or not (is_justice_job(getattr(employee, "praca", None)) or is_justice_job(getattr(employee, "praca_2", None))):
        return

    now = utc_now()
    status = (getattr(employee, "justice_duty_status", None) or "off").lower()
    if status not in {"off", "active", "paused"}:
        employee.justice_duty_status = "off"
        status = "off"

    service_seconds = get_justice_service_seconds(employee)
    session_seconds = get_justice_duty_session_seconds(employee)

    if status == "active":
        last_heartbeat = getattr(employee, "justice_duty_last_heartbeat_at", None)
        last_tick = getattr(employee, "justice_duty_last_tick_at", None) or getattr(employee, "justice_duty_started_at", None) or now

        if last_heartbeat and (now - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS:
            elapsed = max(0, int((now - last_tick).total_seconds()))
            if elapsed:
                service_seconds += elapsed
                session_seconds += elapsed
            employee.justice_duty_last_tick_at = now
        elif online_ping and last_heartbeat is None:
            employee.justice_duty_last_tick_at = now
        else:
            employee.justice_duty_status = "paused"
            employee.justice_duty_last_tick_at = now

    if online_ping:
        employee.justice_duty_last_heartbeat_at = now

    employee.justice_service_seconds = max(0, int(service_seconds))
    employee.justice_service_minutes = employee.justice_service_seconds // 60
    employee.justice_duty_session_seconds = max(0, int(session_seconds))


def refresh_justice_duty_many(employees: list[User]) -> None:
    changed = False
    for employee in employees or []:
        before = (
            getattr(employee, "justice_duty_status", None),
            getattr(employee, "justice_service_seconds", None),
            getattr(employee, "justice_duty_session_seconds", None),
        )
        refresh_justice_duty(employee)
        after = (
            getattr(employee, "justice_duty_status", None),
            getattr(employee, "justice_service_seconds", None),
            getattr(employee, "justice_duty_session_seconds", None),
        )
        if before != after:
            changed = True
    if changed:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć służby Sądu/Adwokatury: {e}")


def get_justice_on_duty_count(employees: list[User]) -> int:
    return sum(1 for employee in employees or [] if is_justice_on_duty(employee))


def get_total_justice_service_seconds(employees: list[User]) -> int:
    return sum(get_justice_service_seconds(employee) for employee in employees or [])


def get_total_justice_service_minutes(employees: list[User]) -> int:
    return get_total_justice_service_seconds(employees) // 60


def cleanup_expired_justice_service_sessions() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = JusticeServiceSession.query.filter(JusticeServiceSession.ended_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii służb Sądu/Adwokatury: {e}")
        return 0


def get_justice_service_history(user: User, limit: int = 50) -> list[JusticeServiceSession]:
    cleanup_expired_justice_service_sessions()
    return JusticeServiceSession.query.filter_by(user_id=user.id).order_by(JusticeServiceSession.ended_at.desc()).limit(limit).all()


def get_justice_groups(employees: list[User]) -> dict[str, list[User]]:
    return {
        "SĘDZIA": [employee for employee in employees if get_justice_employee_role(employee) == "Sędzia"],
        "PROKURATORZY": [employee for employee in employees if get_justice_employee_role(employee) == "Prokurator"],
        "ADWOKACI": [employee for employee in employees if get_justice_employee_role(employee) == "Adwokat"],
    }


def get_active_lawyers() -> list[User]:
    lawyers = [employee for employee in get_justice_employees() if get_justice_employee_role(employee) == "Adwokat"]
    if lawyers:
        refresh_justice_duty_many(lawyers)
    return [lawyer for lawyer in lawyers if is_justice_on_duty(lawyer)]


def get_pending_lawyer_calls() -> list[LawyerCall]:
    return LawyerCall.query.filter_by(status="pending").order_by(LawyerCall.created_at.desc()).all()


def get_pending_lawyer_calls_count() -> int:
    return LawyerCall.query.filter_by(status="pending").count()


def user_is_lawyer(user: User | SafeUser | None) -> bool:
    return get_justice_employee_role(user) == "Adwokat"


def user_can_receive_lawyer_calls(user: User | SafeUser | None) -> bool:
    """Wezwania widzi Adwokat.

    Jeżeli ktoś ma dwie prace, np. Sędzia + Adwokat, to zakładka Wezwania ma być
    dostępna wyłącznie w kategorii pracy Adwokata, a nie w kategorii Sędziego.
    """
    if not user:
        return False
    roles = {
        normalize_justice_job(getattr(user, "praca", None)),
        normalize_justice_job(getattr(user, "praca_2", None)),
    }
    return "Adwokat" in roles


def cleanup_expired_court_announcements() -> int:
    cutoff = utc_now() - timedelta(days=30)
    try:
        deleted = CourtAnnouncement.query.filter(CourtAnnouncement.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić ogłoszeń Sądu: {e}")
        return 0


def get_court_announcements(limit: int = 50) -> list[CourtAnnouncement]:
    cleanup_expired_court_announcements()
    return CourtAnnouncement.query.order_by(CourtAnnouncement.created_at.desc()).limit(limit).all()


def cleanup_expired_prison_announcements() -> int:
    cutoff = utc_now() - timedelta(days=30)
    try:
        deleted = PrisonAnnouncement.query.filter(PrisonAnnouncement.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić ogłoszeń SW: {e}")
        return 0


def get_prison_announcements(limit: int = 50) -> list[PrisonAnnouncement]:
    cleanup_expired_prison_announcements()
    return PrisonAnnouncement.query.order_by(PrisonAnnouncement.created_at.desc()).limit(limit).all()


def get_lawyer_accepted_calls_count(lawyer: User | SafeUser | None) -> int:
    if not lawyer or not getattr(lawyer, "id", None):
        return 0
    query = LawyerCall.query.filter(
        LawyerCall.status == "accepted",
        LawyerCall.accepted_by_user_id == lawyer.id,
    )
    reset_at = getattr(lawyer, "lawyer_calls_reset_at", None)
    if reset_at:
        query = query.filter(LawyerCall.accepted_at >= reset_at)
    return int(query.count() or 0)


def get_justice_records_users() -> list[User]:
    # Akta pokazują tylko osoby aktualnie zatrudnione w Sądzie/Adwokaturze.
    return get_justice_employees()


def assign_justice_role(target: User, role: str) -> None:
    role = normalize_justice_job(role)
    if role not in JUSTICE_EMPLOYEE_JOBS:
        raise ValueError("Nieprawidłowa rola Sądu/Adwokatury.")

    if is_justice_employee_job(target.praca):
        target.praca = role
    elif is_justice_employee_job(target.praca_2):
        target.praca_2 = role
    elif target.praca in ("", "Brak", "Obywatel", None):
        target.praca = role
    elif target.praca_2 in ("", "Brak", "Obywatel", None):
        target.praca_2 = role
    else:
        target.praca_2 = role


def remove_justice_employee_role(target: User) -> None:
    if is_justice_employee_job(target.praca):
        target.praca = "Obywatel"
    if is_justice_employee_job(target.praca_2):
        target.praca_2 = "Brak"
    target.justice_duty_status = "off"
    target.justice_duty_started_at = None
    target.justice_duty_last_tick_at = None
    target.justice_duty_last_heartbeat_at = None
    target.justice_duty_session_seconds = 0



KPP_APPLICATION_QUESTIONS = [
    "Dlaczego zdecydowałeś/aś się kandydować do służby w Policji właśnie w Cieszynie?",
    "Jakie cechy charakteru uważasz za swoje największe atuty w pracy pod presją czasu?",
    "Jak zareagowałbyś/reagowałabyś na agresję słowną ze strony osoby legitymowanej, która jest w wyraźnym zdenerwowaniu?",
    "Służba w Policji to nie tylko patrole, to także praca administracyjna. Jak podchodzisz do konieczności wypełniania dokumentacji w sposób skrupulatny?",
    "Opisz sytuację, w której musiałbyś/musiałabyś dokonać wyboru między lojalnością wobec zespołu a przestrzeganiem ścisłych procedur. Jak byś postąpił/a?",
    "Jak radzisz sobie ze stresem po trudnej służbie?",
    "Co zrobisz, jeśli zauważysz nieprawidłowe zachowanie u innego funkcjonariusza, które uderza w etykę zawodową?",
    "Jak postrzegasz rolę Policji w relacji z mieszkańcami Cieszyna?",
    "Jak reagujesz na krytykę swoich działań, nawet jeśli uważasz, że Twoje intencje były dobre?",
    "Dlaczego uważasz, że poradzisz sobie w sytuacjach wymagających użycia środków przymusu bezpośredniego?",
]


COURT_APPLICATION_QUESTIONS = {
    "Adwokat": [
        "Dlaczego zdecydował(a) się Pan/Pani na karierę w zawodzie adwokata i dlaczego aplikuje Pan/Pani akurat do naszej kancelarii?",
        "Jakie dziedziny prawa uważa Pan/Pani za swoją najmocniejszą stronę? W jakich rodzajach spraw (np. karne, cywilne, gospodarcze) czuje się Pan/Pani najlepiej i dlaczego?",
        "Proszę opisać najtrudniejszą sprawę lub najtrudniejszy problem prawny, nad którym Pan/Pani do tej pory pracował(a). Jakie wyzwania się z nim wiązały i jak Pan/Pani sobie z nimi poradził(a)?",
        "Jak radzi sobie Pan/Pani z trudnym, bardzo emocjonalnym klientem lub takim, który ma nierealistyczne oczekiwania co do ostatecznego wyniku sprawy?",
        "Proszę opisać sytuację ze swojej praktyki, w której musiał(a) Pan/Pani zmierzyć się z dylematem etycznym. W jaki sposób został on przez Pana/Panią rozwiązany?",
        "Praca adwokata często wymaga prowadzenia kilkunastu lub kilkudziesięciu spraw jednocześnie. Jak organizuje Pan/Pani swój czas pracy, aby nie przegapić ważnych terminów procesowych?",
        "W jaki sposób radzi sobie Pan/Pani ze stresem i presją czasu, na przykład gdy na dzień przed rozprawą pojawiają się nowe, niespodziewane dowody w sprawie?",
        "Jak ocenia Pan/Pani swoje umiejętności negocjacyjne? Proszę podać przykład sytuacji, w której udało się Panu/Pani wynegocjować dla klienta korzystną ugodę przedsądową.",
        "Prawo i orzecznictwo nieustannie się zmieniają. W jaki sposób dba Pan/Pani o aktualizację swojej wiedzy prawniczej na co dzień?",
        "Gdzie widzi Pan/Pani siebie i swoją karierę zawodową za 3 do 5 lat? Czy dąży Pan/Pani bardziej do pracy indywidualnej, budowy własnej praktyki, czy bycia partnerem w większej strukturze?",
    ],
    "Prokurator": [
        "Dlaczego wybrał(a) Pan/Pani zawód oskarżyciela publicznego, a nie na przykład pracę sędziego czy adwokata? Co Pana/Pani zdaniem jest najważniejszą misją prokuratora?",
        "Zgodnie z zasadą obiektywizmu, prokurator ma obowiązek badać okoliczności przemawiające zarówno na niekorzyść, jak i na korzyść podejrzanego. Jak w praktyce dba Pan/Pani o zachowanie tej równowagi, szczególnie gdy presja na szybkie oskarżenie jest duża?",
        "Praca prokuratora to często konieczność podejmowania natychmiastowych decyzji na miejscu zdarzenia (np. o zatrzymaniu, przeszukaniu, zabezpieczeniu dowodów). Jak radzi sobie Pan/Pani z decyzyjnością w warunkach stresu i niepełnych informacji?",
        "Prowadzenie lub nadzorowanie śledztw i dochodzeń wymaga ścisłej współpracy z policją i innymi służbami. Jak buduje Pan/Pani profesjonalne relacje z funkcjonariuszami i jak radzi sobie w sytuacji ewentualnej różnicy zdań co do kierunku postępowania?",
        "Kontakt ze zbrodnią, ofiarami przestępstw, a nierzadko z drastycznymi materiałami dowodowymi (np. z sekcji zwłok) to chleb powszedni w tej pracy. Jak radzi sobie Pan/Pani z obciążeniem emocjonalnym i jak zapobiega wypaleniu zawodowemu?",
        "Sala rozpraw to miejsce starcia oskarżyciela z obrońcą. Jak ocenia Pan/Pani swoje umiejętności retoryczne i argumentacyjne? Jak reaguje Pan/Pani na niespodziewane zwroty akcji podczas procesu?",
        "Proszę opisać najtrudniejszą lub najbardziej skomplikowaną pod względem dowodowym sprawę karną, z którą miał(a) Pan/Pani do czynienia (np. podczas aplikacji lub asesury). Jakie kroki Pan/Pani podjął/podjęła, aby ją rozwikłać?",
        "Sprawy karne często budzą duże zainteresowanie mediów. Jak zachował(by) się Pan/Pani w sytuacji, gdy opinia publiczna domaga się natychmiastowego aresztowania, a materiał dowodowy w Pana/Pani ocenie na to nie pozwala?",
        "Prokurator referent ma często w swoim referacie od kilkudziesięciu do nawet ponad stu spraw jednocześnie. Jak organizuje Pan/Pani swoją pracę, aby zapewnić sprawność postępowań i unikać przewlekłości?",
        "Czy spotkał(a) się Pan/Pani w swojej dotychczasowej praktyce z poleceniem służbowym lub sugestią przełożonego, z którą nie zgadzał(a) się Pan/Pani merytorycznie lub etycznie? Jak się Pan/Pani w takiej sytuacji zachował(a)?",
    ],
    "Sędzia": [
        "Dlaczego zdecydował(a) się Pan/Pani na wybór akurat sędziowskiej ścieżki kariery, rezygnując z ról procesowych, takich jak adwokat czy prokurator? Co dla Pana/Pani oznacza pojęcie etosu sędziego?",
        "Sędzia musi być wolny od jakichkolwiek nacisków zewnętrznych i wewnętrznych uprzedzeń. Jak w praktyce rozumie Pan/Pani zasadę niezawisłości sędziowskiej i jak zamierza Pan/Pani dbać o swoją bezstronność w codziennej pracy?",
        "Jakimi kryteriami kieruje się Pan/Pani przy ocenie wiarygodności sprzecznych ze sobą dowodów (np. rozbieżnych zeznań świadków), aby uniknąć arbitralności i subiektywizmu?",
        "Sędzia przewodniczy rozprawie i dba o powagę sądu. Jak zareagował(by) Pan/Pani w sytuacji, gdy strony procesu (np. pełnomocnicy lub oskarżony) zachowują się wobec siebie lub sądu agresywnie, lekceważąco lub celowo przedłużają postępowanie?",
        "Wyobraź sobie sytuację, w której sprawa przydzielona do Pana/Pani referatu dotyczy osoby, z którą łączyły Pana/Panią luźne relacje towarzyskie wiele lat temu. Jakie kroki Pan/Pani podejmie, mając na uwadze instytucję wyłączenia sędziego?",
        "Jak poradził(by) Pan/Pani sobie z wydaniem wyroku w sprawie, która budzi ogromne emocje społeczne i medialne, wiedząc, że merytorycznie uzasadnione orzeczenie spotka się z bardzo ostrą krytyką opinii publicznej?",
        "Sędziowie mierzą się dziś z ogromnym wpływem spraw. Jak organizuje Pan/Pani swoją pracę (w tym pisanie uzasadnień wyroków w ustawowych terminach), aby nie dopuścić do przewlekłości postępowania?",
        "Co zrobi Pan/Pani w sytuacji, gdy litera prawa prowadzi w konkretnej sprawie do rozstrzygnięcia, które w Pana/Pani osobistym odczuciu jest niesprawiedliwe społecznie lub moralnie? Jaką rolę przypisuje Pan/Pani zasadom współżycia społecznego?",
        "Ustne motywy wyroku są kluczowym elementem ogłoszenia orzeczenia, często słuchanym przez osoby bez wykształcenia prawniczego. W jaki sposób dba Pan/Pani o to, aby Pana/Pani argumentacja była zrozumiała dla przeciętnego obywatela, a jednocześnie poprawna dogmatycznie?",
        "Proszę opisać sytuację ze swojej dotychczasowej praktyki (np. z czasów aplikacji lub asystentury), w której analiza przepisów i orzecznictwa była wyjątkowo skomplikowana. Jak doszedł Pan/Pani do ostatecznego wniosku prawnego?",
    ],
}


SW_APPLICATION_QUESTIONS = [
    "Dlaczego zdecydował(a) się Pan/Pani na złożenie dokumentów właśnie do Służby Więziennej, a nie do Policji czy Wojska Polskiego? Co Pana/Pani zdaniem jest najtrudniejsze w tej formacji?",
    "Służba Więzienna to formacja zhierarchizowana, gdzie kluczowe jest wykonywanie rozkazów. Jak radzi sobie Pan/Pani z podporządkowaniem się decyzjom przełożonych, nawet jeśli prywatnie ma Pan/Pani inne zdanie na dany temat?",
    "Zakład karny to środowisko podwyższonego ryzyka (możliwość agresji, buntu, samouszkodzeń osadzonych). Jak zachowuje się Pan/Pani w sytuacji nagłego, skrajnego stresu? Proszę podać przykład z życia, kiedy musiał(a) Pan/Pani szybko opanować emocje.",
    "Osadzeni potrafią być bardzo dobrymi psychologami i często próbują manipulować funkcjonariuszami, np. wzbudzając litość albo szukając drobnych przysług. Jak zamierza Pan/Pani stawiać granice, by nie dać się zmanipulować?",
    "W tej pracy trzeba łączyć bezwzględne przestrzeganie regulaminu z ludzkim podejściem. Gdzie dla Pana/Pani kończy się regulaminowa surowość, a zaczyna niepotrzebne spoufalanie się z więźniem?",
    "W Służbie Więziennej bezpieczeństwo zależy od Twojego partnera ze zmiany. Co oznacza dla Pana/Pani bycie lojalnym członkiem zespołu i jak reagować, gdy zauważy Pan/Pani, że inny funkcjonariusz zaniedbuje swoje obowiązki?",
    "Funkcjonariusze bywają narażeni na próby korupcji lub wniesienia kontrabandy. Co zrobił(by) Pan/Pani, gdyby osadzony zaoferował Panu/Pani dużą korzyść majątkową w zamian za drobną, z pozoru niegroźną przysługę?",
    "Wyobraź sobie sytuację, w której między osadzonymi w celi dochodzi do ostrej kłótni, która zaraz przerodzi się w bójkę. Jakie kroki podejmie Pan/Pani w pierwszej kolejności, mając na uwadze procedury bezpieczeństwa?",
    "Codzienny kontakt z osobami pozbawionymi wolności, często zdemoralizowanymi, bywa wycieńczający psychicznie. W jaki sposób dba Pan/Pani o swoją higienę psychiczną po pracy? Jak zamierza Pan/Pani oddzielać życie zawodowe od prywatnego?",
    "Czy orientuje się Pan/Pani, jakie są podstawowe obowiązki funkcjonariusza na najniższym stanowisku i w jakich ostatecznych sytuacjach ustawa pozwala na użycie środków przymusu bezpośredniego?",
]


PRM_APPLICATION_QUESTIONS = [
    "Praca w ratownictwie medycznym wiąże się z ogromnym obciążeniem psychicznym i fizycznym. Dlaczego wybrał(a) Pan/Pani właśnie ten zawód i co sprawia, że chce Pan/Pani w nim pozostać mimo wysokiego ryzyka wypalenia zawodowego?",
    "Opisz sytuację, w której musiał(a) Pan/Pani podejmować decyzję o życiu lub śmierci w ułamku sekundy. Jak udało się Panu/Pani zachować spokój i co było najtrudniejsze w tym procesie?",
    "W ZRM hierarchia jest płynna – w zależności od sytuacji, liderem może być ratownik lub lekarz. Jak odnajduje się Pan/Pani w pracy zespołowej i jak reaguje, gdy ma Pan/Pani inne zdanie niż reszta zespołu podczas akcji ratunkowej?",
    "Jak radzi sobie Pan/Pani z agresywnym pacjentem, osobą pod wpływem alkoholu/środków odurzających lub z silnie zdesperowaną rodziną, która utrudnia działania ratunkowe?",
    "Medycyna ratunkowa opiera się na ściśle określonych algorytmach, np. ALS, BLS. Czy kiedykolwiek zdecydował(a) się Pan/Pani na odstąpienie od protokołu? Jeśli tak, to w jakich okolicznościach i dlaczego?",
    "Każdemu zdarza się błąd. Czy spotkał(a) się Pan/Pani z sytuacją, w której popełnił(a) Pan/Pani pomyłkę w trakcie działań? Jak Pan/Pani na to zareagował(a) i co zrobił(a), aby zabezpieczyć pacjenta?",
    "Jak zarządza Pan/Pani czasem po zakończeniu akcji, podczas wypełniania dokumentacji medycznej, aby zachować najwyższą dokładność mimo zmęczenia po ciężkim dyżurze?",
    "Jak podchodzi Pan/Pani do dylematów etycznych, np. gdy musi Pan/Pani odstąpić od uporczywej terapii lub podjąć decyzję o zaprzestaniu resuscytacji w obliczu roszczeniowej postawy bliskich pacjenta?",
    "Kontakt z cierpieniem, śmiercią, w tym dzieci, jest nieunikniony. W jaki sposób „zamyka” Pan/Pani drzwi za sobą po dyżurze, aby nie przenosić stresu na życie prywatne?",
    "Medycyna ratunkowa zmienia się bardzo dynamicznie. W jaki sposób śledzi Pan/Pani najnowsze wytyczne, np. ERC, i podnosi swoje kwalifikacje zawodowe?",
]


def is_police_job(value: str | None) -> bool:
    return (value or "").strip() in POLICE_JOBS


def is_police_commander(user: User | SafeUser | None) -> bool:
    if not user:
        return False
    return (getattr(user, "praca", None) == "Komendant Policji" or getattr(user, "praca_2", None) == "Komendant Policji")


def normalize_police_rank(rank: str | None, *, fallback_commander: bool = False) -> str:
    normalized = POLICE_RANK_ALIASES.get(normalize_text(rank or ""))
    if normalized:
        return normalized
    return "Komendant" if fallback_commander else "Posterunkowy"


def get_police_employees() -> list[User]:
    officers = User.query.filter(
        User.status == "approved",
        or_(
            User.praca.in_(list(POLICE_JOBS)),
            User.praca_2.in_(list(POLICE_JOBS)),
        ),
    ).all()

    # Najwyższy stopień ma być najwyżej na liście pracowników.
    # Przy takim sortowaniu Komendant/Zastępca Komendanta pojawią się nad niższymi stopniami.
    return sorted(
        officers,
        key=lambda officer: (
            -get_police_rank_index(officer),
            (officer.nazwisko or "").lower(),
            (officer.imie or "").lower(),
        ),
    )


def get_police_rank(officer: User) -> str:
    return normalize_police_rank(getattr(officer, "police_rank", None), fallback_commander=is_police_commander(officer))


def get_police_rank_index(officer: User) -> int:
    return POLICE_RANKS.index(get_police_rank(officer))


def set_police_rank(officer: User, rank: str) -> str:
    officer.police_rank = normalize_police_rank(rank, fallback_commander=False)
    return officer.police_rank


def format_service_minutes(minutes: int | None) -> str:
    try:
        total = max(0, int(minutes or 0))
    except Exception:
        total = 0
    hours, mins = divmod(total, 60)
    return f"{hours:02d}:{mins:02d}"


def format_service_seconds(seconds: int | None) -> str:
    try:
        total = max(0, int(seconds or 0))
    except Exception:
        total = 0
    hours, rest = divmod(total, 3600)
    mins, secs = divmod(rest, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def get_police_service_seconds(officer: User | SafeUser | None) -> int:
    if not officer:
        return 0
    try:
        seconds = getattr(officer, "police_service_seconds", None)
        if seconds is None:
            seconds = int(getattr(officer, "police_service_minutes", 0) or 0) * 60
        return max(0, int(seconds or 0))
    except Exception:
        return 0


def sync_police_service_minutes(officer: User | SafeUser) -> None:
    seconds = get_police_service_seconds(officer)
    if hasattr(officer, "police_service_seconds"):
        officer.police_service_seconds = seconds
    if hasattr(officer, "police_service_minutes"):
        officer.police_service_minutes = seconds // 60


def get_police_duty_session_seconds(officer: User | SafeUser | None) -> int:
    if not officer:
        return 0
    try:
        return max(0, int(getattr(officer, "police_duty_session_seconds", 0) or 0))
    except Exception:
        return 0


def get_total_police_service_minutes(officers: list[User]) -> int:
    return get_total_police_service_seconds(officers) // 60


def get_total_police_service_seconds(officers: list[User]) -> int:
    total = 0
    for officer in officers or []:
        total += get_police_service_seconds(officer)
    return total


def get_police_pluses(officer: User) -> int:
    raw_value = getattr(officer, "police_pluses", None)
    if raw_value is None:
        raw_value = getattr(officer, "police_points", 0)
    try:
        return max(0, min(5, int(raw_value or 0)))
    except Exception:
        return 0


def get_police_minuses(officer: User) -> int:
    try:
        return max(0, min(5, int(getattr(officer, "police_minuses", 0) or 0)))
    except Exception:
        return 0


def sync_police_legacy_points(officer: User) -> None:
    officer.police_points = get_police_pluses(officer)


def fire_police_officer(officer: User) -> None:
    if is_police_job(getattr(officer, "praca", None)):
        officer.praca = "Obywatel"
    if is_police_job(getattr(officer, "praca_2", None)):
        officer.praca_2 = "Brak"
    officer.police_rank = "Obywatel"


def promote_police_officer(officer: User) -> tuple[str, str, bool]:
    current_rank = get_police_rank(officer)
    current_index = POLICE_RANKS.index(current_rank)
    if current_index >= len(POLICE_RANKS) - 1:
        set_police_rank(officer, current_rank)
        return current_rank, current_rank, False
    new_rank = POLICE_RANKS[current_index + 1]
    set_police_rank(officer, new_rank)
    return current_rank, new_rank, True


def degrade_police_officer(officer: User) -> tuple[str, str, bool, bool]:
    current_rank = get_police_rank(officer)
    current_index = POLICE_RANKS.index(current_rank)
    if current_index <= 0:
        set_police_rank(officer, "Obywatel")
        return current_rank, "Obywatel", False, current_rank == "Obywatel"

    new_rank = POLICE_RANKS[current_index - 1]
    set_police_rank(officer, new_rank)
    fired = new_rank == "Obywatel"
    if fired:
        fire_police_officer(officer)
    return current_rank, new_rank, True, fired


def get_application_status_items() -> list[dict]:
    rows = {
        (row.department or "").upper(): (row.status or "OTWARTE").upper()
        for row in ApplicationStatus.query.order_by(ApplicationStatus.id.asc()).all()
    }
    items = []
    for item in APPLICATION_STATUS_DEFINITIONS:
        department = item["department"].upper()
        items.append({
            **item,
            "status": rows.get(department, "OTWARTE"),
        })
    return items


def is_application_department_open(department: str) -> bool:
    department = (department or "").upper().strip()
    row = ApplicationStatus.query.filter_by(department=department).first()
    if not row:
        return True
    return (row.status or "OTWARTE").upper() == "OTWARTE"

def get_driving_license_catalog() -> dict[str, dict]:
    return {
        code: {
            "label": meta["label"],
            "price": meta["price"],
            "code": code,
            "questions": meta["questions"],
        }
        for code, meta in DRIVING_LICENSE_DATA.items()
    }

def get_user_driving_license_draft(user_id: int):
    return DrivingLicenseExam.query.filter(
        DrivingLicenseExam.user_id == user_id,
        DrivingLicenseExam.status.in_(["draft", "pending_review"]),
    ).order_by(DrivingLicenseExam.created_at.desc()).first()

def get_examiner_queue():
    return DrivingLicenseExam.query.filter(
        DrivingLicenseExam.status == "pending_review"
    ).order_by(DrivingLicenseExam.created_at.asc()).all()

def get_examiner_archive():
    return DrivingLicenseExam.query.filter(
        DrivingLicenseExam.status.in_(["approved", "rejected"])
    ).order_by(DrivingLicenseExam.reviewed_at.desc().nullslast(), DrivingLicenseExam.created_at.desc()).limit(200).all()


def cleanup_expired_police_reports() -> int:
    """Usuwa raporty starsze niż 24 godziny i zwraca liczbę usuniętych wpisów."""
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PoliceReport.query.filter(PoliceReport.created_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się usunąć starych raportów Policji: {e}")
        return 0


def get_police_reports(limit: int = 200) -> list[PoliceReport]:
    cleanup_expired_police_reports()
    return PoliceReport.query.order_by(PoliceReport.created_at.desc()).limit(limit).all()


def get_unseen_police_reports_count() -> int:
    cleanup_expired_police_reports()
    try:
        return int(PoliceReport.query.filter(PoliceReport.viewed_at.is_(None)).count())
    except Exception as e:
        logger.warning(f"Nie udało się policzyć nowych raportów Policji: {e}")
        return 0


def mark_police_reports_seen(viewer: User) -> int:
    cleanup_expired_police_reports()
    try:
        reports = PoliceReport.query.filter(PoliceReport.viewed_at.is_(None)).all()
        now = utc_now()
        for report in reports:
            report.viewed_at = now
            report.viewed_by_user_id = viewer.id
            report.viewed_by_name = viewer.full_name()
        if reports:
            db.session.commit()
        return len(reports)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się oznaczyć raportów Policji jako odczytane: {e}")
        return 0


def get_police_application_archive(limit: int = 200) -> list[DocumentArchive]:
    return DocumentArchive.query.filter_by(decision="approved").order_by(DocumentArchive.decided_at.desc()).limit(limit).all()


def cleanup_expired_police_service_sessions() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PoliceServiceSession.query.filter(PoliceServiceSession.ended_at < cutoff).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii służb Policji: {e}")
        return 0


def get_police_service_history(user: User, limit: int = 50) -> list[PoliceServiceSession]:
    cleanup_expired_police_service_sessions()
    return PoliceServiceSession.query.filter_by(user_id=user.id).order_by(PoliceServiceSession.ended_at.desc()).limit(limit).all()


def get_police_announcements(limit: int = 100) -> list[PoliceAnnouncement]:
    return PoliceAnnouncement.query.order_by(PoliceAnnouncement.created_at.desc()).limit(limit).all()


def cleanup_expired_police_applications() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = PoliceApplication.query.filter(
            PoliceApplication.status.in_(["approved", "rejected"]),
            PoliceApplication.reviewed_at.isnot(None),
            PoliceApplication.reviewed_at < cutoff,
        ).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić archiwum podań KPP: {e}")
        return 0


def cleanup_expired_document_archive() -> int:
    cutoff = utc_now() - timedelta(hours=24)
    try:
        deleted = DocumentArchive.query.filter(
            DocumentArchive.decision == "approved",
            DocumentArchive.decided_at < cutoff,
        ).delete(synchronize_session=False)
        if deleted:
            db.session.commit()
        return int(deleted or 0)
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić archiwum zaakceptowanych dowodów: {e}")
        return 0


def get_kpp_application_answers(application: PoliceApplication | None) -> list[dict]:
    if not application:
        return []
    try:
        data = json.loads(application.answers_json or "[]")
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def get_user_kpp_applications(user: User, limit: int = 20) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(applicant_user_id=user.id).order_by(PoliceApplication.created_at.desc()).limit(limit).all()


def get_pending_kpp_applications() -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(department="KPP", status="pending").order_by(PoliceApplication.created_at.asc()).all()


def get_kpp_application_archive(limit: int = 100) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter(
        PoliceApplication.department == "KPP",
        PoliceApplication.status.in_(["approved", "rejected"]),
    ).order_by(PoliceApplication.reviewed_at.desc().nullslast(), PoliceApplication.created_at.desc()).limit(limit).all()


def user_has_pending_kpp_application(user: User) -> bool:
    return PoliceApplication.query.filter_by(applicant_user_id=user.id, department="KPP", status="pending").first() is not None


def calculate_application_writing_seconds(started_ms_value: str | None, client_seconds_value: str | None = None) -> int:
    """Zwraca czas pisania podania w sekundach.

    Najpierw bierzemy gotowe sekundy wysłane przez formularz, bo to jest
    najpewniejsze przy różnych strefach czasu i odświeżeniach JS. Jeżeli ich
    nie ma, liczymy po timestampie rozpoczęcia.
    """
    try:
        client_seconds = int(float(client_seconds_value or 0))
        if client_seconds > 0:
            return min(max(0, client_seconds), 24 * 60 * 60)
    except Exception:
        pass

    try:
        started_ms = int(float(started_ms_value or 0))
        if started_ms <= 0:
            return 0
        now_ms = int(utc_now().timestamp() * 1000)
        seconds = max(0, (now_ms - started_ms) // 1000)
        return min(int(seconds), 24 * 60 * 60)
    except Exception:
        return 0


def user_has_pending_court_application(user: User) -> bool:
    return PoliceApplication.query.filter_by(applicant_user_id=user.id, department="SAD", status="pending").first() is not None


def get_user_court_applications(user: User, limit: int = 20) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(applicant_user_id=user.id, department="SAD").order_by(PoliceApplication.created_at.desc()).limit(limit).all()


def get_pending_court_applications() -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(department="SAD", status="pending").order_by(PoliceApplication.created_at.asc()).all()


def get_court_application_archive(limit: int = 100) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter(
        PoliceApplication.department == "SAD",
        PoliceApplication.status.in_(["approved", "rejected"]),
    ).order_by(PoliceApplication.reviewed_at.desc().nullslast(), PoliceApplication.created_at.desc()).limit(limit).all()


def grant_justice_job_after_acceptance(applicant: User, role: str) -> None:
    assign_justice_role(applicant, role)


def user_has_pending_sw_application(user: User) -> bool:
    return PoliceApplication.query.filter_by(applicant_user_id=user.id, department="SW", status="pending").first() is not None


def get_pending_sw_applications() -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter_by(department="SW", status="pending").order_by(PoliceApplication.created_at.asc()).all()


def get_sw_application_archive(limit: int = 100) -> list[PoliceApplication]:
    cleanup_expired_police_applications()
    return PoliceApplication.query.filter(
        PoliceApplication.department == "SW",
        PoliceApplication.status.in_(["approved", "rejected"]),
    ).order_by(PoliceApplication.reviewed_at.desc().nullslast(), PoliceApplication.created_at.desc()).limit(limit).all()


def grant_prison_job_after_acceptance(applicant: User) -> None:
    if is_prison_job(applicant.praca) or is_prison_job(applicant.praca_2):
        if not getattr(applicant, "prison_rank", None) or get_prison_rank(applicant) == "Obywatel":
            applicant.prison_rank = "szeregowy SW"
        return

    if applicant.praca in ("Obywatel", "Brak", None, ""):
        applicant.praca = "Funkcjonariusz Służby Więziennej"
    elif applicant.praca_2 in ("Obywatel", "Brak", None, ""):
        applicant.praca_2 = "Funkcjonariusz Służby Więziennej"
    else:
        applicant.praca_2 = "Funkcjonariusz Służby Więziennej"

    applicant.prison_rank = "szeregowy SW"


def grant_police_job_after_acceptance(applicant: User) -> None:
    if is_police_job(applicant.praca) or is_police_job(applicant.praca_2):
        return
    if applicant.praca in ("Obywatel", "Brak", None, ""):
        applicant.praca = "Policjant/ka"
    elif applicant.praca_2 in ("Obywatel", "Brak", None, ""):
        applicant.praca_2 = "Policjant/ka"
    set_police_rank(applicant, "Posterunkowy")


def normalize_pesel_query(value: str | None) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())[:11]


def get_police_mandates_for_user(citizen: User | None, limit: int = 200) -> list[PoliceMandate]:
    if not citizen:
        return []
    return PoliceMandate.query.filter_by(citizen_user_id=citizen.id).order_by(PoliceMandate.created_at.desc()).limit(limit).all()


def get_police_mandates_by_pesel(pesel: str, limit: int = 200) -> list[PoliceMandate]:
    normalized = normalize_pesel_query(pesel)
    if not normalized:
        return []
    return PoliceMandate.query.filter_by(citizen_pesel=normalized).order_by(PoliceMandate.created_at.desc()).limit(limit).all()


def get_police_mandates_total(mandates: list[PoliceMandate]) -> int:
    total = 0
    for mandate in mandates or []:
        try:
            total += int(mandate.amount or 0)
        except Exception:
            pass
    return total


def get_police_charges_for_user(citizen: User | None, limit: int = 200) -> list[PoliceCharge]:
    if not citizen:
        return []
    return PoliceCharge.query.filter_by(citizen_user_id=citizen.id).order_by(PoliceCharge.created_at.desc()).limit(limit).all()


def get_police_charges_by_pesel(pesel: str, limit: int = 200) -> list[PoliceCharge]:
    normalized = normalize_pesel_query(pesel)
    if not normalized:
        return []
    return PoliceCharge.query.filter_by(citizen_pesel=normalized).order_by(PoliceCharge.created_at.desc()).limit(limit).all()


def get_police_charges_total(charges: list[PoliceCharge]) -> int:
    total = 0
    for charge in charges or []:
        try:
            total += int(charge.fine_amount or 0)
        except Exception:
            pass
    return total


def format_confiscations(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return "Brak"
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            labels = []
            for item in data:
                if isinstance(item, dict):
                    label = str(item.get("label") or "").strip()
                    if label:
                        labels.append(label)
                else:
                    label = str(item).strip()
                    if label:
                        labels.append(label)
            return ", ".join(labels) or "Brak"
    except Exception:
        pass
    return raw


def get_confiscation_options(citizen: User | SafeUser | None) -> list[dict]:
    """Zwraca konkretne rzeczy, które można skonfiskować obywatelowi.

    Ekwipunek jest zdejmowany ze slotów. Prawo jazdy A/B/C jest traktowane
    jak item do wyboru, mimo że nie jest zwykłym przedmiotem w inventory_json.
    Dowodu osobistego nie można konfiskować.
    """
    if not citizen:
        return []

    options: list[dict] = []

    # Przedmioty z ekwipunku — maksymalnie 15 slotów.
    try:
        for idx, item_key in enumerate(load_inventory_slots(getattr(citizen, "inventory_json", None)), start=1):
            if item_key:
                item = ITEM_CATALOG.get(item_key, {})
                options.append({
                    "key": f"inv:{idx}",
                    "type": "inventory",
                    "slot": idx,
                    "item_key": item_key,
                    "label": f"Slot {idx}: {item.get('emoji', '📦')} {item.get('name', item_key)}",
                    "category": item.get("category", "Przedmiot"),
                })
    except Exception:
        pass

    # Prawo jazdy A/B/C — liczy się jak item do konfiskaty, ale nie jest w ekwipunku.
    try:
        for category in sorted(get_user_license_categories(citizen)):
            category = str(category).upper()
            if category in DRIVING_LICENSE_DATA:
                options.append({
                    "key": f"license:{category}",
                    "type": "license",
                    "slot": None,
                    "item_key": f"driving_license_{category.lower()}",
                    "label": f"Prawo jazdy kat. {category}",
                    "category": "Licencja",
                })
    except Exception:
        pass

    return options


def apply_confiscations(citizen: User, selected_keys: list[str]) -> list[dict]:
    """Usuwa wybrane rzeczy z ekwipunku/dokumentów/licencji i zwraca zapis do kartoteki."""
    selected_unique = []
    for key in selected_keys:
        key = (key or "").strip()
        if key and key not in selected_unique:
            selected_unique.append(key)

    if len(selected_unique) > 15:
        raise ValueError("Można skonfiskować maksymalnie 15 pozycji jednocześnie.")

    options_by_key = {option["key"]: option for option in get_confiscation_options(citizen)}
    invalid = [key for key in selected_unique if key not in options_by_key]
    if invalid:
        raise ValueError("Wybrano nieprawidłową albo już niedostępną pozycję do konfiskaty.")

    confiscated: list[dict] = []
    inventory_slots = load_inventory_slots(getattr(citizen, "inventory_json", None))
    license_payload = normalize_license_payload(getattr(citizen, "driving_license_json", None))
    license_categories = license_payload.setdefault("categories", {})

    for key in selected_unique:
        option = options_by_key[key]
        option_type = option.get("type")

        if option_type == "inventory":
            slot = int(option["slot"]) - 1
            if slot < 0 or slot >= len(inventory_slots) or not inventory_slots[slot]:
                raise ValueError("Wybrany przedmiot z ekwipunku nie jest już dostępny.")
            removed_key = inventory_slots[slot]
            item = ITEM_CATALOG.get(removed_key, {})
            label = f"Slot {slot + 1}: {item.get('emoji', '📦')} {item.get('name', removed_key)}"
            inventory_slots[slot] = None
            confiscated.append({
                "type": "inventory",
                "slot": slot + 1,
                "item_key": removed_key,
                "label": label,
                "category": item.get("category", "Przedmiot"),
            })

        elif option_type == "license":
            category = str(option.get("item_key", "")).replace("driving_license_", "").upper()
            actual_key = next((key for key in list(license_categories.keys()) if str(key).upper() == category), None)
            if actual_key is None:
                raise ValueError("Wybrana kategoria prawa jazdy nie jest już dostępna.")
            license_categories.pop(actual_key, None)
            confiscated.append({
                "type": "license",
                "item_key": f"driving_license_{category.lower()}",
                "label": f"Prawo jazdy kat. {category}",
                "category": "Licencja",
            })

    citizen.inventory_json = dump_inventory_slots(inventory_slots)
    citizen.driving_license_json = dump_license_payload(license_payload)
    return confiscated


def is_police_on_duty(officer: User | SafeUser | None) -> bool:
    if not officer:
        return False
    if (getattr(officer, "police_duty_status", None) or "off") != "active":
        return False
    last_heartbeat = getattr(officer, "police_duty_last_heartbeat_at", None)
    if not last_heartbeat:
        return False
    try:
        return (utc_now() - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS
    except Exception:
        return False


def refresh_police_duty(officer: User, *, online_ping: bool = False) -> None:
    """Naliczaj służbę tylko wtedy, gdy przeglądarka wysyła heartbeat.

    Gdy heartbeat przestaje przychodzić, służba automatycznie przechodzi w pauzę
    bez doliczania czasu nieobecności na stronie.
    """
    if not officer or not (is_police_job(getattr(officer, "praca", None)) or is_police_job(getattr(officer, "praca_2", None))):
        return

    now = utc_now()
    status = (getattr(officer, "police_duty_status", None) or "off").lower()
    if status not in {"off", "active", "paused"}:
        officer.police_duty_status = "off"
        status = "off"

    service_seconds = get_police_service_seconds(officer)
    session_seconds = get_police_duty_session_seconds(officer)

    if status == "active":
        last_heartbeat = getattr(officer, "police_duty_last_heartbeat_at", None)
        last_tick = getattr(officer, "police_duty_last_tick_at", None) or getattr(officer, "police_duty_started_at", None) or now

        if last_heartbeat and (now - last_heartbeat).total_seconds() <= POLICE_DUTY_HEARTBEAT_SECONDS:
            elapsed = max(0, int((now - last_tick).total_seconds()))
            if elapsed:
                service_seconds += elapsed
                session_seconds += elapsed
            officer.police_duty_last_tick_at = now
        elif online_ping and last_heartbeat is None:
            officer.police_duty_last_tick_at = now
        else:
            officer.police_duty_status = "paused"
            officer.police_duty_last_tick_at = now

    if online_ping:
        officer.police_duty_last_heartbeat_at = now

    officer.police_service_seconds = max(0, int(service_seconds))
    officer.police_service_minutes = officer.police_service_seconds // 60
    officer.police_duty_session_seconds = max(0, int(session_seconds))


def refresh_police_duty_many(officers: list[User]) -> None:
    changed = False
    for officer in officers or []:
        before = (
            getattr(officer, "police_duty_status", None),
            getattr(officer, "police_service_seconds", None),
            getattr(officer, "police_duty_session_seconds", None),
        )
        refresh_police_duty(officer)
        after = (
            getattr(officer, "police_duty_status", None),
            getattr(officer, "police_service_seconds", None),
            getattr(officer, "police_duty_session_seconds", None),
        )
        if before != after:
            changed = True
    if changed:
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć statusów służby Policji: {e}")


def get_police_on_duty_count(officers: list[User]) -> int:
    return sum(1 for officer in officers or [] if is_police_on_duty(officer))


def get_police_duty_status_label(status: str | None) -> str:
    status = (status or "off").lower()
    if status == "active":
        return "Na służbie"
    if status == "paused":
        return "Pauza"
    return "Poza służbą"


def split_discord_message(text_value: str, limit: int = 1800) -> list[str]:
    text_value = (text_value or "").strip()
    if not text_value:
        return ["Brak treści raportu."]
    chunks: list[str] = []
    while len(text_value) > limit:
        split_at = text_value.rfind("\n", 0, limit)
        if split_at < 300:
            split_at = text_value.rfind(" ", 0, limit)
        if split_at < 300:
            split_at = limit
        chunks.append(text_value[:split_at].strip())
        text_value = text_value[split_at:].strip()
    chunks.append(text_value)
    return chunks


def send_police_report_to_discord(report: PoliceReport, sent_by: User) -> bool:
    """Wysyła pełny raport przez lokalne API bota Discord.

    Najpierw próbuje wysłać zwykłą wiadomość kanałową. Jeżeli bot nie ma takiego
    endpointu, używa istniejącego endpointu embedów. Długie raporty dzieli na
    części, żeby Discord nie ucinał treści.
    """
    created = report.created_at.strftime("%Y-%m-%d %H:%M") if getattr(report, "created_at", None) else "-"
    full_message = (
        "**Raport służbowy KPP**\n"
        f"**Autor:** {report.author_name} (@{report.author_login})\n"
        f"**Stopień:** {report.author_rank}\n"
        f"**Data:** {created}\n"
        f"**Tytuł:** {report.title}\n"
        f"**Wysłane przez:** {sent_by.full_name()}\n\n"
        f"{report.body}"
    )
    chunks = split_discord_message(full_message)
    all_sent = True

    for index, chunk in enumerate(chunks, start=1):
        suffix = f" część {index}/{len(chunks)}" if len(chunks) > 1 else ""
        message_payload = {
            "channel_id": str(POLICE_REPORT_CHANNEL_ID),
            "message": chunk,
        }
        try:
            response = requests.post(f"{BOT_API_URL}/send_channel_message", json=message_payload, timeout=5)
            response.raise_for_status()
            continue
        except Exception as e:
            logger.warning(f"Bot API /send_channel_message niedostępne dla raportu #{report.id}: {e}")

        embed_payload = {
            "channel_id": str(POLICE_REPORT_CHANNEL_ID),
            "embed": {
                "title": f"Raport służbowy KPP{suffix}",
                "description": chunk[:4090],
                "color": 3447003,
            },
        }
        try:
            response = requests.post(f"{BOT_API_URL}/send_channel_embed", json=embed_payload, timeout=5)
            response.raise_for_status()
        except Exception as e:
            logger.warning(f"Nie udało się wysłać raportu #{report.id} na Discord: {e}")
            all_sent = False

    return all_sent

def ensure_schema() -> None:
    db.create_all()
    inspector = inspect(db.engine)

    try:
        db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS idx_user_discord_id ON user(discord_id)"))
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się utworzyć unikalnego indeksu dla discord_id: {e}")

    def add_missing_columns(table_name: str, required_columns: dict[str, str]) -> None:
        if table_name not in inspector.get_table_names():
            return
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        for col_name, col_def in required_columns.items():
            if col_name not in existing_cols:
                db.session.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))

    add_missing_columns("user", {
        "nr_konta": "TEXT", "gmail": "TEXT", "darkweb_nick": "TEXT", "twitter_handle": "TEXT", "instagram_avatar": "TEXT",
        "document_revoked": "BOOLEAN DEFAULT 0", "document_revoked_at": "DATETIME", "inventory_json": "TEXT", "safe_inventory_json": "TEXT", "driving_license_json": "TEXT", "blocked": "BOOLEAN DEFAULT 0",
        "block_reason": "TEXT", "created_at": "DATETIME", "submitted_at": "DATETIME",
        "reviewed_at": "DATETIME", "archived_at": "DATETIME", "reviewed_by_discord_id": "TEXT",
        "reviewed_by_login": "TEXT", "review_action": "TEXT", "saldo": "INTEGER DEFAULT 10000",
        "praca": "TEXT DEFAULT 'Obywatel'", "praca_2": "TEXT DEFAULT 'Brak'",
        "police_rank": "TEXT DEFAULT 'Posterunkowy'", "police_service_minutes": "INTEGER DEFAULT 0",
        "police_points": "INTEGER DEFAULT 0", "police_pluses": "INTEGER DEFAULT 0", "police_minuses": "INTEGER DEFAULT 0", "police_last_reset_at": "DATETIME",
        "police_service_seconds": "INTEGER DEFAULT 0", "police_duty_status": "TEXT DEFAULT 'off'",
        "police_duty_started_at": "DATETIME", "police_duty_last_tick_at": "DATETIME",
        "police_duty_last_heartbeat_at": "DATETIME", "police_duty_session_seconds": "INTEGER DEFAULT 0",
        "last_work": "DATETIME", "last_dorywcza": "DATETIME", "last_collect": "DATETIME", "last_proof_at": "DATETIME",
        "odrzucenie_powod": "TEXT", "status": "TEXT DEFAULT 'pending'", "narodowosc": "TEXT DEFAULT 'Polska'"
    })

    db.session.execute(text("""
        UPDATE user
        SET police_rank = CASE
            WHEN praca = 'Komendant Policji' OR praca_2 = 'Komendant Policji' THEN 'Komendant'
            ELSE 'Posterunkowy'
        END
        WHERE (praca IN ('Policjant/ka', 'Komendant Policji') OR praca_2 IN ('Policjant/ka', 'Komendant Policji'))
          AND (police_rank IS NULL OR TRIM(police_rank) = '' OR police_rank = 'Komendant Policji')
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_service_minutes = 0
        WHERE police_service_minutes IS NULL
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_points = 0
        WHERE police_points IS NULL
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_pluses = COALESCE(police_pluses, police_points, 0)
        WHERE police_pluses IS NULL
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_minuses = 0
        WHERE police_minuses IS NULL
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_service_seconds = COALESCE(police_service_minutes, 0) * 60
        WHERE police_service_seconds IS NULL OR police_service_seconds = 0
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_duty_status = 'off'
        WHERE police_duty_status IS NULL OR TRIM(police_duty_status) = ''
    """))
    db.session.execute(text("""
        UPDATE user
        SET police_duty_session_seconds = 0
        WHERE police_duty_session_seconds IS NULL
    """))

    if "driving_license_exams" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE driving_license_exams (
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
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                submitted_at DATETIME,
                reviewed_at DATETIME
            )
        """))

    if "police_reports" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_user_id INTEGER NOT NULL,
                author_name TEXT NOT NULL,
                author_login TEXT NOT NULL,
                author_rank TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                sent_to_discord_at DATETIME,
                sent_by_user_id INTEGER,
                sent_by_name TEXT,
                viewed_at DATETIME,
                viewed_by_user_id INTEGER,
                viewed_by_name TEXT
            )
        """))

    add_missing_columns("police_reports", {
        "author_user_id": "INTEGER DEFAULT 0",
        "author_name": "TEXT DEFAULT ''",
        "author_login": "TEXT DEFAULT ''",
        "author_rank": "TEXT DEFAULT 'Posterunkowy'",
        "title": "TEXT DEFAULT 'Raport służbowy'",
        "body": "TEXT DEFAULT ''",
        "created_at": "DATETIME",
        "sent_to_discord_at": "DATETIME",
        "sent_by_user_id": "INTEGER",
        "sent_by_name": "TEXT",
        "viewed_at": "DATETIME",
        "viewed_by_user_id": "INTEGER",
        "viewed_by_name": "TEXT",
    })

    db.session.execute(text("DELETE FROM police_reports WHERE created_at < :cutoff"), {"cutoff": utc_now() - timedelta(hours=24)})

    if "police_announcements" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                author_user_id INTEGER NOT NULL,
                author_name TEXT NOT NULL,
                author_rank TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))

    add_missing_columns("police_announcements", {
        "title": "TEXT DEFAULT 'Ogłoszenie policyjne'",
        "body": "TEXT DEFAULT ''",
        "author_user_id": "INTEGER DEFAULT 0",
        "author_name": "TEXT DEFAULT ''",
        "author_rank": "TEXT DEFAULT 'Komendant'",
        "created_at": "DATETIME",
    })

    if "police_applications" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                applicant_user_id INTEGER NOT NULL,
                applicant_name TEXT NOT NULL,
                applicant_login TEXT NOT NULL,
                applicant_pesel TEXT NOT NULL,
                department TEXT NOT NULL DEFAULT 'KPP',
                answers_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reason TEXT,
                reviewed_by_user_id INTEGER,
                reviewed_by_name TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                reviewed_at DATETIME
            )
        """))

    add_missing_columns("police_applications", {
        "applicant_user_id": "INTEGER DEFAULT 0",
        "applicant_name": "TEXT DEFAULT ''",
        "applicant_login": "TEXT DEFAULT ''",
        "applicant_pesel": "TEXT DEFAULT ''",
        "department": "TEXT DEFAULT 'KPP'",
        "answers_json": "TEXT DEFAULT '[]'",
        "status": "TEXT DEFAULT 'pending'",
        "reason": "TEXT",
        "reviewed_by_user_id": "INTEGER",
        "reviewed_by_name": "TEXT",
        "created_at": "DATETIME",
        "reviewed_at": "DATETIME",
    })
    db.session.execute(text("""
        DELETE FROM police_applications
        WHERE status IN ('approved', 'rejected') AND reviewed_at IS NOT NULL AND reviewed_at < :cutoff
    """), {"cutoff": utc_now() - timedelta(hours=24)})


    if "police_service_sessions" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_service_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                officer_name TEXT NOT NULL,
                officer_login TEXT NOT NULL,
                officer_rank TEXT NOT NULL,
                started_at DATETIME NOT NULL,
                ended_at DATETIME NOT NULL,
                worked_seconds INTEGER DEFAULT 0,
                worked_minutes INTEGER DEFAULT 0
            )
        """))

    add_missing_columns("police_service_sessions", {
        "user_id": "INTEGER DEFAULT 0",
        "officer_name": "TEXT DEFAULT ''",
        "officer_login": "TEXT DEFAULT ''",
        "officer_rank": "TEXT DEFAULT 'Posterunkowy'",
        "started_at": "DATETIME",
        "ended_at": "DATETIME",
        "worked_seconds": "INTEGER DEFAULT 0",
        "worked_minutes": "INTEGER DEFAULT 0",
    })
    db.session.execute(text("DELETE FROM police_service_sessions WHERE ended_at < :cutoff"), {"cutoff": utc_now() - timedelta(hours=24)})

    if "police_mandates" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_mandates (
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
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))

    add_missing_columns("police_mandates", {
        "citizen_user_id": "INTEGER DEFAULT 0",
        "citizen_name": "TEXT DEFAULT ''",
        "citizen_login": "TEXT DEFAULT ''",
        "citizen_pesel": "TEXT DEFAULT ''",
        "officer_user_id": "INTEGER DEFAULT 0",
        "officer_name": "TEXT DEFAULT ''",
        "officer_login": "TEXT DEFAULT ''",
        "officer_rank": "TEXT DEFAULT 'Posterunkowy'",
        "amount": "INTEGER DEFAULT 0",
        "reason": "TEXT DEFAULT ''",
        "created_at": "DATETIME",
    })

    if "police_charges" not in inspector.get_table_names():
        db.session.execute(text("""
            CREATE TABLE police_charges (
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
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))

    add_missing_columns("police_charges", {
        "citizen_user_id": "INTEGER DEFAULT 0",
        "citizen_name": "TEXT DEFAULT ''",
        "citizen_login": "TEXT DEFAULT ''",
        "citizen_pesel": "TEXT DEFAULT ''",
        "officer_user_id": "INTEGER DEFAULT 0",
        "officer_name": "TEXT DEFAULT ''",
        "officer_login": "TEXT DEFAULT ''",
        "officer_rank": "TEXT DEFAULT 'Posterunkowy'",
        "detention_time": "TEXT DEFAULT ''",
        "fine_amount": "INTEGER DEFAULT 0",
        "reason": "TEXT DEFAULT ''",
        "confiscations": "TEXT DEFAULT ''",
        "created_at": "DATETIME",
    })

    db.session.execute(text("""
        DELETE FROM document_archive
        WHERE decision = 'approved' AND decided_at < :cutoff
    """), {"cutoff": utc_now() - timedelta(hours=24)})

    # Migracja wsteczna dla wiadomości social, żeby nie wywalało przy starszej bazie.
    add_missing_columns("social_messages", {
        "channel": "TEXT NOT NULL DEFAULT 'darkweb'",
        "platform": "TEXT DEFAULT 'darkweb'",
        "sender_user_id": "INTEGER DEFAULT 0",
        "recipient_user_id": "INTEGER DEFAULT 0",
        "sender_label": "TEXT DEFAULT ''",
        "recipient_label": "TEXT DEFAULT ''",
        "body": "TEXT DEFAULT ''",
        "image_url": "TEXT",
        "created_at": "DATETIME",
    })

    db.session.commit()

    default_statuses = {item["department"]: "OTWARTE" for item in APPLICATION_STATUS_DEFINITIONS}
    for department, status in default_statuses.items():
        db.session.execute(
            text(
                "INSERT OR IGNORE INTO application_status (department, status) VALUES (:department, :status)"
            ),
            {"department": department, "status": status},
        )
    db.session.commit()

# -----------------------------------------------------------------------------
# DEKORATORY I MIDDLEWARE
# -----------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Musisz być zalogowany, aby uzyskać dostęp.", "warning")
            return redirect(url_for("login"))
        user = db.session.get(User, session["user_id"])
        if not user:
            session.pop("user_id", None)
            return redirect(url_for("login"))
        if getattr(user, "document_revoked", False) or getattr(user, "status", "") == "revoked":
            session.pop("user_id", None)
            flash("Twój dokument został usunięty przez zarząd.", "danger")
            return redirect(url_for("login"))
        return f(user, *args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged"):
            flash("Odmowa dostępu. Strefa tylko dla zarządu.", "danger")
            return redirect(url_for("admin"))
        return f(*args, **kwargs)
    return decorated_function

# -----------------------------------------------------------------------------
# KONTROLERY OBYWATELA
# -----------------------------------------------------------------------------

@app.route("/api/crypto/market")
@login_required
def crypto_market_api(user):
    symbol = (request.args.get("symbol") or "BTC").upper()
    try:
        deleted = cleanup_old_crypto_trades(user.id)
        if deleted:
            db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się wyczyścić historii krypto użytkownika {user.id}: {e}")
    payload = crypto_market_payload(symbol)
    payload["portfolio"] = crypto_portfolio_payload(user)
    return jsonify(payload)


@app.route("/telefon/krypto/kup", methods=["POST"])
@login_required
def crypto_buy(user):
    purge_old_crypto_trades(user.id)
    symbol = (request.form.get("symbol") or "BTC").upper()
    amount_raw = (request.form.get("amount_pln") or "").strip()

    if symbol not in CRYPTO_ASSETS:
        flash("Wybrano nieprawidłową kryptowalutę.", "danger")
        return redirect(url_for("index", tab="crypto"))

    try:
        amount_pln = int(float(amount_raw.replace(",", ".")))
    except Exception:
        amount_pln = 0

    if amount_pln <= 0:
        flash("Podaj kwotę zakupu większą od 0 PLN.", "danger")
        return redirect(url_for("index", tab="crypto"))

    if int(user.saldo or 0) < amount_pln:
        flash("Nie masz wystarczających środków na zakup krypto.", "danger")
        return redirect(url_for("index", tab="crypto"))

    price = crypto_price_at(symbol, get_crypto_bucket())
    quantity = amount_pln / price
    holding = get_crypto_holding(user.id, symbol, create=True)

    try:
        user.saldo = int(user.saldo or 0) - amount_pln
        holding.quantity = float(holding.quantity or 0.0) + quantity
        holding.total_cost = float(holding.total_cost or 0.0) + amount_pln
        holding.updated_at = utc_now()

        db.session.add(CryptoTrade(
            user_id=user.id,
            symbol=symbol,
            side="BUY",
            quantity=quantity,
            price=price,
            amount_pln=amount_pln,
            created_at=utc_now(),
        ))
        db.session.add(Transaction(
            from_user_id=user.id,
            to_user_id=0,
            from_account=user.nr_konta or "BRAK",
            to_account="CRYPTO-GIEŁDA",
            sender_name=user.full_name(),
            recipient_name="Giełda Krypto CieszynRP",
            title=f"Zakup krypto {symbol}",
            message=f"Zakup {quantity:.8f} {symbol} po kursie {price:.4f} PLN",
            amount=amount_pln,
        ))
        db.session.commit()
        flash(f"Kupiono {quantity:.8f} {symbol} za {amount_pln} PLN.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zakupu krypto {symbol} przez {user.login}: {e}")
        flash("Nie udało się kupić krypto.", "danger")

    return redirect(url_for("index", tab="crypto"))


@app.route("/telefon/krypto/sprzedaj", methods=["POST"])
@login_required
def crypto_sell(user):
    purge_old_crypto_trades(user.id)
    symbol = (request.form.get("symbol") or "BTC").upper()
    quantity_raw = (request.form.get("quantity") or "").strip().replace(",", ".")

    if symbol not in CRYPTO_ASSETS:
        flash("Wybrano nieprawidłową kryptowalutę.", "danger")
        return redirect(url_for("index", tab="crypto"))

    try:
        quantity = float(quantity_raw)
    except Exception:
        quantity = 0.0

    if quantity <= 0:
        flash("Podaj ilość krypto większą od 0.", "danger")
        return redirect(url_for("index", tab="crypto"))

    holding = get_crypto_holding(user.id, symbol, create=False)
    if not holding or float(holding.quantity or 0.0) + 1e-12 < quantity:
        flash("Nie masz wystarczającej ilości tej kryptowaluty.", "danger")
        return redirect(url_for("index", tab="crypto"))

    price = crypto_price_at(symbol, get_crypto_bucket())
    gross_value = quantity * price
    amount_pln = max(1, int(round(gross_value)))

    try:
        current_quantity = float(holding.quantity or 0.0)
        current_cost = float(holding.total_cost or 0.0)
        sold_ratio = min(1.0, quantity / current_quantity) if current_quantity > 0 else 1.0

        holding.quantity = max(0.0, current_quantity - quantity)
        holding.total_cost = max(0.0, current_cost * (1.0 - sold_ratio))
        if holding.quantity < 0.00000001:
            holding.quantity = 0.0
            holding.total_cost = 0.0
        holding.updated_at = utc_now()

        user.saldo = int(user.saldo or 0) + amount_pln

        db.session.add(CryptoTrade(
            user_id=user.id,
            symbol=symbol,
            side="SELL",
            quantity=quantity,
            price=price,
            amount_pln=amount_pln,
            created_at=utc_now(),
        ))
        db.session.add(Transaction(
            from_user_id=0,
            to_user_id=user.id,
            from_account="CRYPTO-GIEŁDA",
            to_account=user.nr_konta or "BRAK",
            sender_name="Giełda Krypto CieszynRP",
            recipient_name=user.full_name(),
            title=f"Sprzedaż krypto {symbol}",
            message=f"Sprzedaż {quantity:.8f} {symbol} po kursie {price:.4f} PLN",
            amount=amount_pln,
        ))
        db.session.commit()
        flash(f"Sprzedano {quantity:.8f} {symbol} za {amount_pln} PLN.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd sprzedaży krypto {symbol} przez {user.login}: {e}")
        flash("Nie udało się sprzedać krypto.", "danger")

    return redirect(url_for("index", tab="crypto"))


@app.route("/")
@login_required
def index(user):
    ensure_social_identity(user)
    active_tab = request.args.get("tab", "konto")
    is_commander = is_police_commander(user)
    if is_commander and active_tab == "frakcja-raporty":
        mark_police_reports_seen(user)
    if is_prm_chief(user) and active_tab == "prm-raporty":
        mark_prm_reports_seen(user)

    inbox, sent, blocked_ids = get_user_mail(user)
    transactions = Transaction.query.filter(
        (Transaction.from_user_id == user.id) | (Transaction.to_user_id == user.id)
    ).order_by(Transaction.created_at.desc()).limit(50).all()
    darkweb_messages = get_social_messages("darkweb")
    twitter_messages = get_social_messages("twitter")

    # POPRAWKA NR 4: Wybór TOP 10 użytkowników o najwyższym saldzie (tylko zatwierdzeni obywatele)
    top_richest = User.query.filter_by(status="approved").order_by(User.saldo.desc()).limit(10).all()
    inventory_slots = load_inventory_slots(user.inventory_json)
    safe_slots = load_safe_slots(user.safe_inventory_json)

    has_police_job_value = is_police_job(user.praca) or is_police_job(user.praca_2)
    has_justice_job_value = is_justice_job(user.praca) or is_justice_job(user.praca_2)
    has_prison_job_value = is_prison_job(user.praca) or is_prison_job(user.praca_2)
    has_prm_job_value = is_prm_job(user.praca) or is_prm_job(user.praca_2)
    has_psp_job_value = is_psp_job(user.praca) or is_psp_job(user.praca_2)
    is_court_boss = is_court_president(user)
    is_prison_boss = is_prison_chief(user)
    is_prm_boss = is_prm_chief(user)
    is_psp_boss = is_psp_chief(user)

    if has_police_job_value:
        refresh_police_duty(user)
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć Twojej służby Policji: {e}")

    if has_justice_job_value:
        refresh_justice_duty(user)
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć Twojej służby Sądu/Adwokatury: {e}")

    police_employees = get_police_employees() if is_commander else []
    if police_employees:
        refresh_police_duty_many(police_employees)

    justice_employees = get_justice_employees() if is_court_boss else []
    if justice_employees:
        refresh_justice_duty_many(justice_employees)

    prison_employees = get_prison_employees() if is_prison_boss else []
    if prison_employees:
        refresh_prison_duty_many(prison_employees)

    active_prison_employees = get_active_prison_employees() if has_police_job_value else []
    pending_prison_calls = get_pending_prison_calls() if has_prison_job_value else []
    pending_prison_calls_count = get_pending_prison_calls_count()

    if has_prison_job_value:
        refresh_prison_duty(user)
    prison_duty_status = getattr(user, "prison_duty_status", "off") or "off"
    prison_duty_current_seconds = get_prison_duty_session_seconds(user)
    prison_total_service_seconds = get_prison_service_seconds(user)
    prison_service_history = get_prison_service_history(user) if has_prison_job_value else []

    prm_employees = get_prm_employees() if is_prm_boss else []
    if prm_employees:
        refresh_prm_duty_many(prm_employees)

    if has_prm_job_value:
        refresh_prm_duty(user)
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć Twojej służby PRM: {e}")

    prm_duty_status = getattr(user, "prm_duty_status", "off") or "off"
    prm_duty_current_seconds = get_prm_duty_session_seconds(user)
    prm_total_service_seconds = get_prm_service_seconds(user)
    prm_service_history = get_prm_service_history(user) if has_prm_job_value else []

    psp_employees = get_psp_employees() if is_psp_boss else []
    if psp_employees:
        refresh_psp_duty_many(psp_employees)

    if has_psp_job_value:
        refresh_psp_duty(user)
        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Nie udało się odświeżyć Twojej służby PSP: {e}")

    psp_duty_status = getattr(user, "psp_duty_status", "off") or "off"
    psp_duty_current_seconds = get_psp_duty_session_seconds(user)
    psp_total_service_seconds = get_psp_service_seconds(user)
    psp_service_history = get_psp_service_history(user) if has_psp_job_value else []

    police_reports = get_police_reports() if is_commander else []
    police_announcements = get_police_announcements() if has_police_job_value else []
    police_service_history = get_police_service_history(user) if has_police_job_value else []
    justice_service_history = get_justice_service_history(user) if has_justice_job_value else []
    court_announcements = get_court_announcements() if (has_justice_job_value or is_court_boss) else []
    prison_announcements = get_prison_announcements() if (has_prison_job_value or is_prison_boss) else []
    prm_announcements = get_prm_announcements() if has_prm_job_value else []
    prm_reports = get_prm_reports() if is_prm_boss else []
    psp_announcements = get_psp_announcements() if has_psp_job_value else []
    prm_account = get_prm_faction_account() if (has_prm_job_value or is_prm_boss) else None
    pending_prm_applications = get_pending_prm_applications() if is_prm_boss else []
    archived_prm_applications = get_prm_application_archive() if is_prm_boss else []

    prm_medical_card_pesel_query = normalize_pesel_query(request.args.get("prm_karta_pesel")) if has_prm_job_value else ""
    prm_medical_card_user = User.query.filter_by(pesel=prm_medical_card_pesel_query).first() if prm_medical_card_pesel_query else None
    prm_medical_card_invoices = get_prm_invoices_for_user(prm_medical_card_user) if prm_medical_card_user else []

    justice_records_users = get_justice_records_users() if is_court_boss else []
    active_lawyers = get_active_lawyers() if has_police_job_value else []
    pending_lawyer_calls = get_pending_lawyer_calls() if user_can_receive_lawyer_calls(user) else []
    pending_lawyer_calls_count = get_pending_lawyer_calls_count()

    # Kartoteka obywatela w URZĘDZIE zawsze pokazuje historię mandatów i zarzutów zalogowanej osoby.
    urzad_mandates = get_police_mandates_for_user(user)
    urzad_charges = get_police_charges_for_user(user)
    urzad_sentences_count = len(urzad_charges)

    kartoteka_pesel_query = normalize_pesel_query(request.args.get("kartoteka_pesel")) if has_police_job_value else ""
    kartoteka_user = User.query.filter_by(pesel=kartoteka_pesel_query).first() if kartoteka_pesel_query else None
    kartoteka_mandates = get_police_mandates_for_user(kartoteka_user) if kartoteka_user else []
    kartoteka_charges = get_police_charges_for_user(kartoteka_user) if kartoteka_user else []
    kartoteka_sentences_count = len(kartoteka_charges)

    justice_kartoteka_pesel_query = normalize_pesel_query(request.args.get("sad_kartoteka_pesel")) if has_justice_job_value else ""
    justice_kartoteka_user = User.query.filter_by(pesel=justice_kartoteka_pesel_query).first() if justice_kartoteka_pesel_query else None
    justice_kartoteka_mandates = get_police_mandates_for_user(justice_kartoteka_user) if justice_kartoteka_user else []
    justice_kartoteka_charges = get_police_charges_for_user(justice_kartoteka_user) if justice_kartoteka_user else []
    justice_kartoteka_sentences_count = len(justice_kartoteka_charges)

    prison_kartoteka_pesel_query = normalize_pesel_query(request.args.get("sw_kartoteka_pesel")) if has_prison_job_value else ""
    prison_kartoteka_user = User.query.filter_by(pesel=prison_kartoteka_pesel_query).first() if prison_kartoteka_pesel_query else None
    prison_kartoteka_mandates = get_police_mandates_for_user(prison_kartoteka_user) if prison_kartoteka_user else []
    prison_kartoteka_charges = get_police_charges_for_user(prison_kartoteka_user) if prison_kartoteka_user else []
    prison_kartoteka_sentences_count = len(prison_kartoteka_charges)

    mandate_pesel_query = normalize_pesel_query(request.args.get("mandat_pesel")) if has_police_job_value else ""
    mandate_citizen = User.query.filter_by(pesel=mandate_pesel_query).first() if mandate_pesel_query else None
    charge_pesel_query = normalize_pesel_query(request.args.get("zarzut_pesel")) if has_police_job_value else ""
    charge_citizen = User.query.filter_by(pesel=charge_pesel_query).first() if charge_pesel_query else None
    user_kpp_applications = get_user_kpp_applications(user)
    user_court_applications = get_user_court_applications(user)
    pending_kpp_applications = get_pending_kpp_applications() if is_commander else []
    archived_kpp_applications = get_kpp_application_archive() if is_commander else []
    pending_court_applications = get_pending_court_applications() if is_court_boss else []
    archived_court_applications = get_court_application_archive() if is_court_boss else []
    pending_sw_applications = get_pending_sw_applications() if is_prison_boss else []
    archived_sw_applications = get_sw_application_archive() if is_prison_boss else []

    return render_template(
        "index.html", view="index", user=user, mail_inbox=inbox, transactions=transactions,
        top_richest=top_richest, lista_prac=list(ZAROBKI_PRACA.keys()),
        active_tab=active_tab, format_money=format_money,
        gender_photo_filename=get_gender_photo_filename,
        darkweb_messages=darkweb_messages,
        twitter_messages=twitter_messages,
        darkweb_nick=user.darkweb_nick,
        twitter_label=get_twitter_label(user),
        proof_channel_id=PROOF_CHANNEL_ID,
        admin_discord_ids=ADMIN_DISCORD_IDS,
        format_social_timestamp=format_social_timestamp,
        item_catalog=ITEM_CATALOG,
        inventory_state=build_inventory_state(user.inventory_json),
        safe_inventory_state=build_safe_state(user.safe_inventory_json),
        safe_unlocked=safe_slots is not None,
        owned_items=owned_inventory_items(user.inventory_json),
        usable_item_keys=USABLE_ITEMS,
        safe_target_slots=[idx + 1 for idx, item in enumerate(safe_slots or []) if item is None],
        inventory_target_slots=[idx + 1 for idx, item in enumerate(inventory_slots) if item is None],
        has_work=user.praca not in ("Obywatel", "Brak") or user.praca_2 not in ("Obywatel", "Brak"),
        has_examiner_work=is_examiner_job(user.praca) or is_examiner_job(user.praca_2),
        has_work_board=False,
        has_police_management=is_commander,
        has_police_job=has_police_job_value,
        has_justice_job=has_justice_job_value,
        has_justice_management=is_court_boss,
        has_prison_job=has_prison_job_value,
        has_prison_management=is_prison_boss,
        has_prm_job=has_prm_job_value,
        has_prm_management=is_prm_boss,
        has_psp_job=has_psp_job_value,
        has_psp_management=is_psp_boss,
        job1_has_real_work=user.praca not in ("Obywatel", "Brak"),
        job2_has_real_work=user.praca_2 not in ("Obywatel", "Brak"),
        job2_menu_label="PRACA 2" if user.praca not in ("Obywatel", "Brak") else "PRACA",
        job1_is_police=is_police_job(user.praca),
        job2_is_police=is_police_job(user.praca_2),
        job1_is_justice=is_justice_job(user.praca) or normalize_justice_job(user.praca) == "Prezes Sądu Rejonowego",
        job2_is_justice=is_justice_job(user.praca_2) or normalize_justice_job(user.praca_2) == "Prezes Sądu Rejonowego",
        job1_is_lawyer=normalize_justice_job(user.praca) == "Adwokat",
        job2_is_lawyer=normalize_justice_job(user.praca_2) == "Adwokat",
        job1_is_judge=normalize_justice_job(user.praca) == "Sędzia",
        job2_is_judge=normalize_justice_job(user.praca_2) == "Sędzia",
        job1_is_prosecutor=normalize_justice_job(user.praca) == "Prokurator",
        job2_is_prosecutor=normalize_justice_job(user.praca_2) == "Prokurator",
        job1_is_examiner=is_examiner_job(user.praca),
        job2_is_examiner=is_examiner_job(user.praca_2),
        job1_is_prison=is_prison_job(user.praca),
        job2_is_prison=is_prison_job(user.praca_2),
        job1_is_prm=is_prm_job(user.praca),
        job2_is_prm=is_prm_job(user.praca_2),
        job1_is_psp=is_psp_job(user.praca),
        job2_is_psp=is_psp_job(user.praca_2),
        police_reports=police_reports,
        police_unread_reports_count=get_unseen_police_reports_count() if is_commander else 0,
        police_report_channel_id=POLICE_REPORT_CHANNEL_ID,
        police_company_gmail=POLICE_COMPANY_GMAIL,
        police_application_archive=get_police_application_archive() if is_commander else [],
        police_employees=police_employees,
        total_police_service_minutes=get_total_police_service_minutes(police_employees) if is_commander else 0,
        total_police_service_seconds=get_total_police_service_seconds(police_employees) if is_commander else 0,
        police_on_duty_count=get_police_on_duty_count(police_employees) if is_commander else 0,
        police_announcements=police_announcements,
        police_service_history=police_service_history,
        justice_employees=justice_employees,
        justice_groups=get_justice_groups(justice_employees) if is_court_boss else {},
        total_justice_service_minutes=get_total_justice_service_minutes(justice_employees) if is_court_boss else 0,
        total_justice_service_seconds=get_total_justice_service_seconds(justice_employees) if is_court_boss else 0,
        justice_on_duty_count=get_justice_on_duty_count(justice_employees) if is_court_boss else 0,
        justice_service_history=justice_service_history,
        prison_employees=prison_employees,
        total_prison_service_seconds=get_total_prison_service_seconds(prison_employees) if is_prison_boss else 0,
        prison_on_duty_count=get_prison_on_duty_count(prison_employees) if is_prison_boss else 0,
        active_prison_employees=active_prison_employees,
        active_prison_employees_count=len(active_prison_employees),
        pending_prison_calls=pending_prison_calls,
        pending_prison_calls_count=pending_prison_calls_count,
        prison_duty_status=prison_duty_status,
        prison_duty_status_label=get_prison_duty_status_label(prison_duty_status),
        prison_duty_current_seconds=prison_duty_current_seconds,
        prison_total_service_seconds=prison_total_service_seconds,
        prison_service_history=prison_service_history,
        prm_employees=prm_employees,
        total_prm_service_seconds=get_total_prm_service_seconds(prm_employees) if is_prm_boss else 0,
        prm_on_duty_count=get_prm_on_duty_count(prm_employees) if is_prm_boss else 0,
        prm_reports=prm_reports,
        prm_announcements=prm_announcements,
        prm_account=prm_account,
        prm_bank_history=get_prm_bank_history() if prm_account else [],
        prm_stock_rows=get_prm_stock_rows(prm_account) if prm_account else [],
        prm_wholesale_items=get_prm_wholesale_items(),
        prm_medical_card_pesel_query=prm_medical_card_pesel_query,
        prm_medical_card_user=prm_medical_card_user,
        prm_medical_card_invoices=prm_medical_card_invoices,
        prm_medical_card_invoices_total=get_prm_invoices_total(prm_medical_card_invoices),
        next_prm_invoice_number=generate_prm_invoice_number() if has_prm_job_value else "",
        prm_duty_status=prm_duty_status,
        prm_duty_status_label=get_prm_duty_status_label(prm_duty_status),
        prm_duty_current_seconds=prm_duty_current_seconds,
        prm_total_service_seconds=prm_total_service_seconds,
        prm_service_history=prm_service_history,
        pending_prm_applications=pending_prm_applications,
        archived_prm_applications=archived_prm_applications,
        psp_employees=psp_employees,
        total_psp_service_seconds=get_total_psp_service_seconds(psp_employees) if is_psp_boss else 0,
        psp_on_duty_count=get_psp_on_duty_count(psp_employees) if is_psp_boss else 0,
        psp_announcements=psp_announcements,
        psp_duty_status=psp_duty_status,
        psp_duty_status_label=get_psp_duty_status_label(psp_duty_status),
        psp_duty_current_seconds=psp_duty_current_seconds,
        psp_total_service_seconds=psp_total_service_seconds,
        psp_service_history=psp_service_history,
        court_announcements=court_announcements,
        prison_announcements=prison_announcements,
        justice_records_users=justice_records_users,
        active_lawyers=active_lawyers,
        active_lawyers_count=len(active_lawyers),
        pending_lawyer_calls=pending_lawyer_calls,
        pending_lawyer_calls_count=pending_lawyer_calls_count,
        user_is_lawyer=user_is_lawyer(user),
        show_lawyer_calls=user_can_receive_lawyer_calls(user),
        get_lawyer_accepted_calls_count=get_lawyer_accepted_calls_count,
        urzad_mandates=urzad_mandates,
        urzad_charges=urzad_charges,
        urzad_mandates_total=get_police_mandates_total(urzad_mandates),
        urzad_charges_total=get_police_charges_total(urzad_charges),
        urzad_sentences_count=urzad_sentences_count,
        kartoteka_pesel_query=kartoteka_pesel_query,
        kartoteka_user=kartoteka_user,
        kartoteka_mandates=kartoteka_mandates,
        kartoteka_charges=kartoteka_charges,
        kartoteka_mandates_total=get_police_mandates_total(kartoteka_mandates),
        kartoteka_charges_total=get_police_charges_total(kartoteka_charges),
        kartoteka_sentences_count=kartoteka_sentences_count,
        justice_kartoteka_pesel_query=justice_kartoteka_pesel_query,
        justice_kartoteka_user=justice_kartoteka_user,
        justice_kartoteka_mandates=justice_kartoteka_mandates,
        justice_kartoteka_charges=justice_kartoteka_charges,
        justice_kartoteka_mandates_total=get_police_mandates_total(justice_kartoteka_mandates),
        justice_kartoteka_charges_total=get_police_charges_total(justice_kartoteka_charges),
        justice_kartoteka_sentences_count=justice_kartoteka_sentences_count,
        prison_kartoteka_pesel_query=prison_kartoteka_pesel_query,
        prison_kartoteka_user=prison_kartoteka_user,
        prison_kartoteka_mandates=prison_kartoteka_mandates,
        prison_kartoteka_charges=prison_kartoteka_charges,
        prison_kartoteka_mandates_total=get_police_mandates_total(prison_kartoteka_mandates),
        prison_kartoteka_charges_total=get_police_charges_total(prison_kartoteka_charges),
        prison_kartoteka_sentences_count=prison_kartoteka_sentences_count,
        mandate_pesel_query=mandate_pesel_query,
        mandate_citizen=mandate_citizen,
        charge_pesel_query=charge_pesel_query,
        charge_citizen=charge_citizen,
        charge_confiscation_options=get_confiscation_options(charge_citizen) if charge_citizen else [],
        format_confiscations=format_confiscations,
        police_duty_status=(user.police_duty_status or "off") if has_police_job_value else "off",
        police_duty_status_label=get_police_duty_status_label(user.police_duty_status if has_police_job_value else "off"),
        police_duty_current_seconds=get_police_duty_session_seconds(user) if has_police_job_value else 0,
        police_total_service_seconds=get_police_service_seconds(user) if has_police_job_value else 0,
        get_police_rank=get_police_rank,
        format_service_minutes=format_service_minutes,
        format_service_seconds=format_service_seconds,
        get_police_service_seconds=get_police_service_seconds,
        is_police_on_duty=is_police_on_duty,
        get_police_duty_status_label=get_police_duty_status_label,
        justice_duty_status=(user.justice_duty_status or "off") if has_justice_job_value else "off",
        justice_duty_status_label=get_justice_duty_status_label(user.justice_duty_status if has_justice_job_value else "off"),
        justice_duty_current_seconds=get_justice_duty_session_seconds(user) if has_justice_job_value else 0,
        justice_total_service_seconds=get_justice_service_seconds(user) if has_justice_job_value else 0,
        get_justice_role_label=get_justice_role_label,
        get_justice_employee_role_label=get_justice_employee_role_label,
        get_justice_employee_role=get_justice_employee_role,
        get_justice_service_seconds=get_justice_service_seconds,
        is_justice_on_duty=is_justice_on_duty,
        get_justice_duty_status_label=get_justice_duty_status_label,
        get_prison_rank=get_prison_rank,
        get_prison_service_seconds=get_prison_service_seconds,
        get_prison_pluses=get_prison_pluses,
        get_prison_minuses=get_prison_minuses,
        get_prison_duty_status_label=get_prison_duty_status_label,
        is_prison_on_duty=is_prison_on_duty,
        get_prison_accepted_calls_count=get_prison_accepted_calls_count,
        prison_ranks=PRISON_RANKS,
        get_prm_rank=get_prm_rank,
        get_prm_service_seconds=get_prm_service_seconds,
        get_prm_duty_status_label=get_prm_duty_status_label,
        is_prm_on_duty=is_prm_on_duty,
        get_prm_pluses=get_prm_pluses,
        get_prm_minuses=get_prm_minuses,
        prm_ranks=PRM_RANKS,
        get_psp_rank=get_psp_rank,
        get_psp_service_seconds=get_psp_service_seconds,
        get_psp_duty_status_label=get_psp_duty_status_label,
        is_psp_on_duty=is_psp_on_duty,
        get_psp_pluses=get_psp_pluses,
        get_psp_minuses=get_psp_minuses,
        psp_ranks=PSP_RANKS,
        get_police_pluses=get_police_pluses,
        get_police_minuses=get_police_minuses,
        driving_license_catalog=get_driving_license_catalog(),
        driving_license_state=normalize_license_payload(user.driving_license_json),
        driving_license_photo_url=url_for('static', filename='userm.jpg') if str(user.plec or '').upper().startswith('M') else url_for('static', filename='userk.jpg'),
        owned_license_categories=sorted(get_user_license_categories(user)),
        active_driving_exam=get_user_driving_license_draft(user.id),
        active_driving_exam_questions=get_driving_license_questions(get_user_driving_license_draft(user.id).category) if get_user_driving_license_draft(user.id) else [],
        driving_license_queue=[serialize_driving_exam(exam) for exam in get_examiner_queue()] if (is_examiner_job(user.praca) or is_examiner_job(user.praca_2)) else [],
        driving_license_archive=[serialize_driving_exam(exam) for exam in get_examiner_archive()] if (is_examiner_job(user.praca) or is_examiner_job(user.praca_2)) else [],
        application_status_items=get_application_status_items(),
        kpp_application_questions=KPP_APPLICATION_QUESTIONS,
        court_application_questions=COURT_APPLICATION_QUESTIONS,
        sw_application_questions=SW_APPLICATION_QUESTIONS,
        prm_application_questions=PRM_APPLICATION_QUESTIONS,
        user_kpp_applications=user_kpp_applications,
        user_court_applications=user_court_applications,
        user_has_pending_kpp_application=user_has_pending_kpp_application(user),
        user_has_pending_court_application=user_has_pending_court_application(user),
        user_has_pending_sw_application=user_has_pending_sw_application(user),
        user_has_pending_prm_application=user_has_pending_prm_application(user),
        pending_kpp_applications=pending_kpp_applications,
        pending_court_applications=pending_court_applications,
        pending_sw_applications=pending_sw_applications,
        archived_kpp_applications=archived_kpp_applications,
        archived_court_applications=archived_court_applications,
        archived_sw_applications=archived_sw_applications,
        get_kpp_application_answers=get_kpp_application_answers,
    )

@app.route("/podania/kpp/wyslij", methods=["POST"])
@login_required
def submit_kpp_application(user):
    # Formularz KPP jest dostępny dla obywateli. Nie blokujemy policjantów technicznie,
    # ale jedna osoba może mieć tylko jedno aktywne podanie oczekujące.
    kpp_status = ApplicationStatus.query.filter_by(department="KPP").first()
    if kpp_status and (kpp_status.status or "").upper() != "OTWARTE":
        flash("Podania do KPP są aktualnie zamknięte.", "warning")
        return redirect(url_for("index", tab="podania-lista"))

    if user_has_pending_kpp_application(user):
        flash("Masz już jedno oczekujące podanie do KPP.", "warning")
        return redirect(url_for("index", tab="podania-lista"))

    answers = []
    for idx, question in enumerate(KPP_APPLICATION_QUESTIONS, start=1):
        answer = (request.form.get(f"answer_{idx}") or "").strip()
        if not answer:
            flash(f"Uzupełnij odpowiedź na pytanie {idx}.", "danger")
            return redirect(url_for("index", tab="podania-lista"))
        answers.append({"question": question, "answer": answer})

    try:
        application = PoliceApplication(
            applicant_user_id=user.id,
            applicant_name=user.full_name(),
            applicant_login=user.login,
            applicant_pesel=user.pesel,
            department="KPP",
            target_role="Policjant/ka",
            writing_seconds=calculate_application_writing_seconds(request.form.get("writing_started_at_ms"), request.form.get("writing_seconds_client")),
            answers_json=json.dumps(answers, ensure_ascii=False),
            status="pending",
            created_at=utc_now(),
        )
        db.session.add(application)
        db.session.commit()
        flash("Podanie do KPP zostało wysłane. Poczekaj na decyzję Komendanta.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania podania KPP przez {user.login}: {e}")
        flash("Nie udało się wysłać podania do KPP.", "danger")
    return redirect(url_for("index", tab="podania-lista"))


@app.route("/frakcja/podania/kpp/<int:application_id>/decyzja", methods=["POST"])
@login_required
def review_kpp_application(user, application_id: int):
    if not is_police_commander(user):
        flash("Tylko Komendant Policji może rozpatrywać podania KPP.", "danger")
        return redirect(url_for("index"))

    application = db.session.get(PoliceApplication, application_id)
    if not application or application.department != "KPP":
        flash("Nie znaleziono podania KPP.", "danger")
        return redirect(url_for("index", tab="frakcja-podania"))

    if application.status != "pending":
        flash("To podanie zostało już rozpatrzone.", "warning")
        return redirect(url_for("index", tab="frakcja-archiwum-podan"))

    action = (request.form.get("action") or "").strip()
    reason = (request.form.get("reason") or "").strip()

    if action not in {"accept", "reject"}:
        flash("Nieznana decyzja.", "danger")
        return redirect(url_for("index", tab="frakcja-podania"))

    if action == "reject" and not reason:
        flash("Przy odrzuceniu podania musisz podać powód.", "danger")
        return redirect(url_for("index", tab="frakcja-podania"))

    applicant = db.session.get(User, application.applicant_user_id)
    try:
        application.status = "approved" if action == "accept" else "rejected"
        application.reason = reason if reason else None
        application.reviewed_by_user_id = user.id
        application.reviewed_by_name = user.full_name()
        application.reviewed_at = utc_now()

        if applicant:
            if action == "accept":
                grant_police_job_after_acceptance(applicant)
                mail_subject = "Podanie KPP — zaakceptowane"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Komendy Powiatowej Policji w Cieszynie zostało zaakceptowane.\n"
                    f"Decyzję podjął/a: {user.full_name()} ({get_police_rank(user)}).\n\n"
                    f"Jeżeli nie widzisz jeszcze zmian w pracy, skontaktuj się z Komendantem.\n\n"
                    f"KPP Cieszyn"
                )
            else:
                mail_subject = "Podanie KPP — odrzucone"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Komendy Powiatowej Policji w Cieszynie zostało odrzucone.\n"
                    f"Powód: {reason}\n\n"
                    f"Decyzję podjął/a: {user.full_name()} ({get_police_rank(user)}).\n\n"
                    f"KPP Cieszyn"
                )

            create_system_mail(
                applicant,
                mail_subject,
                mail_body,
                is_system=False,
                sender_name=f"KPP Cieszyn <{POLICE_COMPANY_GMAIL}>",
            )

        db.session.commit()
        flash("Podanie zostało zaakceptowane i przeniesione do archiwum." if action == "accept" else "Podanie zostało odrzucone i przeniesione do archiwum.", "success")
        return redirect(url_for("index", tab="frakcja-archiwum-podan"))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd rozpatrywania podania KPP #{application_id}: {e}")
        flash("Nie udało się rozpatrzyć podania KPP.", "danger")
        return redirect(url_for("index", tab="frakcja-podania"))




@app.route("/podania/sad/wyslij", methods=["POST"])
@login_required
def submit_court_application(user):
    if not is_application_department_open("SAD"):
        flash("Podania do Sądu są aktualnie zamknięte.", "warning")
        return redirect(url_for("index", tab="podania-status"))

    if user_has_pending_court_application(user):
        flash("Masz już jedno oczekujące podanie do Sądu/Adwokatury.", "warning")
        return redirect(url_for("index", tab="podania-lista"))

    target_role = normalize_justice_job(request.form.get("target_role"))
    if target_role not in {"Adwokat", "Prokurator", "Sędzia"}:
        flash("Wybierz poprawny typ podania: Adwokat, Prokurator albo Sędzia.", "danger")
        return redirect(url_for("index", tab="podania-lista"))

    questions = COURT_APPLICATION_QUESTIONS.get(target_role, [])
    answers = []
    for idx, question in enumerate(questions, start=1):
        answer = (request.form.get(f"answer_{idx}") or "").strip()
        if not answer:
            flash(f"Uzupełnij odpowiedź na pytanie {idx}.", "danger")
            return redirect(url_for("index", tab="podania-lista"))
        answers.append({"question": question, "answer": answer})

    try:
        application = PoliceApplication(
            applicant_user_id=user.id,
            applicant_name=user.full_name(),
            applicant_login=user.login,
            applicant_pesel=user.pesel,
            department="SAD",
            target_role=target_role,
            writing_seconds=calculate_application_writing_seconds(request.form.get("writing_started_at_ms"), request.form.get("writing_seconds_client")),
            answers_json=json.dumps(answers, ensure_ascii=False),
            status="pending",
            created_at=utc_now(),
        )
        db.session.add(application)
        db.session.commit()
        flash(f"Podanie do Sądu/Adwokatury na funkcję {target_role} zostało wysłane. Poczekaj na decyzję Prezesa Sądu.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania podania Sądu przez {user.login}: {e}")
        flash("Nie udało się wysłać podania do Sądu/Adwokatury.", "danger")

    return redirect(url_for("index", tab="podania-lista"))


@app.route("/frakcja/podania/sad/<int:application_id>/decyzja", methods=["POST"])
@login_required
def review_court_application(user, application_id: int):
    if not is_court_president(user):
        flash("Tylko Prezes Sądu może rozpatrywać podania Sądu/Adwokatury.", "danger")
        return redirect(url_for("index"))

    application = db.session.get(PoliceApplication, application_id)
    if not application or application.department != "SAD":
        flash("Nie znaleziono podania Sądu/Adwokatury.", "danger")
        return redirect(url_for("index", tab="sad-podania"))

    if application.status != "pending":
        flash("To podanie zostało już rozpatrzone.", "warning")
        return redirect(url_for("index", tab="sad-archiwum-podan"))

    action = (request.form.get("action") or "").strip()
    reason = (request.form.get("reason") or "").strip()

    if action not in {"accept", "reject"}:
        flash("Nieznana decyzja.", "danger")
        return redirect(url_for("index", tab="sad-podania"))

    if action == "reject" and not reason:
        flash("Przy odrzuceniu podania musisz podać powód.", "danger")
        return redirect(url_for("index", tab="sad-podania"))

    target_role = normalize_justice_job(application.target_role)
    if target_role not in {"Adwokat", "Prokurator", "Sędzia"}:
        flash("Podanie ma nieprawidłową funkcję docelową.", "danger")
        return redirect(url_for("index", tab="sad-podania"))

    applicant = db.session.get(User, application.applicant_user_id)
    try:
        application.status = "approved" if action == "accept" else "rejected"
        application.reason = reason if reason else None
        application.reviewed_by_user_id = user.id
        application.reviewed_by_name = user.full_name()
        application.reviewed_at = utc_now()

        if applicant:
            if action == "accept":
                grant_justice_job_after_acceptance(applicant, target_role)
                mail_subject = f"Podanie do Sądu — zaakceptowane ({target_role})"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Sądu/Adwokatury na funkcję {target_role} zostało zaakceptowane.\n"
                    f"Decyzję podjął/a: {user.full_name()}.\n\n"
                    f"Sąd CieszynRP"
                )
            else:
                mail_subject = f"Podanie do Sądu — odrzucone ({target_role})"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Sądu/Adwokatury na funkcję {target_role} zostało odrzucone.\n"
                    f"Powód: {reason}\n\n"
                    f"Decyzję podjął/a: {user.full_name()}.\n\n"
                    f"Sąd CieszynRP"
                )

            create_system_mail(
                applicant,
                mail_subject,
                mail_body,
                is_system=False,
                sender_name="Sąd Cieszyn <sad@cieszynrp.local>",
            )

        db.session.commit()
        flash("Podanie Sądu zostało zaakceptowane i przeniesione do archiwum." if action == "accept" else "Podanie Sądu zostało odrzucone i przeniesione do archiwum.", "success")
        return redirect(url_for("index", tab="sad-archiwum-podan"))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd rozpatrywania podania Sądu #{application_id}: {e}")
        flash("Nie udało się rozpatrzyć podania Sądu/Adwokatury.", "danger")
        return redirect(url_for("index", tab="sad-podania"))




@app.route("/podania/sw/wyslij", methods=["POST"])
@login_required
def submit_sw_application(user):
    if not is_application_department_open("SW"):
        flash("Podania do Służby Więziennej są aktualnie zamknięte.", "warning")
        return redirect(url_for("index", tab="podania-status"))

    if user_has_pending_sw_application(user):
        flash("Masz już jedno oczekujące podanie do Służby Więziennej.", "warning")
        return redirect(url_for("index", tab="podania-lista"))

    answers = []
    for idx, question in enumerate(SW_APPLICATION_QUESTIONS, start=1):
        answer = (request.form.get(f"answer_{idx}") or "").strip()
        if not answer:
            flash(f"Uzupełnij odpowiedź na pytanie {idx}.", "danger")
            return redirect(url_for("index", tab="podania-lista"))
        answers.append({"question": question, "answer": answer})

    try:
        application = PoliceApplication(
            applicant_user_id=user.id,
            applicant_name=user.full_name(),
            applicant_login=user.login,
            applicant_pesel=user.pesel,
            department="SW",
            target_role="Funkcjonariusz Służby Więziennej",
            writing_seconds=calculate_application_writing_seconds(request.form.get("writing_started_at_ms"), request.form.get("writing_seconds_client")),
            answers_json=json.dumps(answers, ensure_ascii=False),
            status="pending",
            created_at=utc_now(),
        )
        db.session.add(application)
        db.session.commit()
        flash("Podanie do Służby Więziennej zostało wysłane. Poczekaj na decyzję Naczelnika SW.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania podania SW przez {user.login}: {e}")
        flash("Nie udało się wysłać podania do Służby Więziennej.", "danger")

    return redirect(url_for("index", tab="podania-lista"))


@app.route("/frakcja/sw/podania/<int:application_id>/decyzja", methods=["POST"])
@login_required
def review_sw_application(user, application_id: int):
    if not is_prison_chief(user):
        flash("Tylko Naczelnik Służby Więziennej może rozpatrywać podania SW.", "danger")
        return redirect(url_for("index"))

    application = db.session.get(PoliceApplication, application_id)
    if not application or application.department != "SW":
        flash("Nie znaleziono podania do Służby Więziennej.", "danger")
        return redirect(url_for("index", tab="sw-podania"))

    if application.status != "pending":
        flash("To podanie zostało już rozpatrzone.", "warning")
        return redirect(url_for("index", tab="sw-archiwum-podan"))

    action = (request.form.get("action") or "").strip()
    reason = (request.form.get("reason") or "").strip()

    if action not in {"accept", "reject"}:
        flash("Nieznana decyzja.", "danger")
        return redirect(url_for("index", tab="sw-podania"))

    if action == "reject" and not reason:
        flash("Przy odrzuceniu podania musisz podać powód.", "danger")
        return redirect(url_for("index", tab="sw-podania"))

    applicant = db.session.get(User, application.applicant_user_id)
    try:
        application.status = "approved" if action == "accept" else "rejected"
        application.reason = reason if reason else None
        application.reviewed_by_user_id = user.id
        application.reviewed_by_name = user.full_name()
        application.reviewed_at = utc_now()

        if applicant:
            if action == "accept":
                grant_prison_job_after_acceptance(applicant)
                mail_subject = "Podanie do Służby Więziennej — zaakceptowane"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Służby Więziennej zostało zaakceptowane.\n"
                    f"Nadano funkcję: Funkcjonariusz Służby Więziennej.\n"
                    f"Stopień początkowy: szeregowy SW.\n"
                    f"Decyzję podjął/a: {user.full_name()}.\n\n"
                    f"Służba Więzienna CieszynRP"
                )
            else:
                mail_subject = "Podanie do Służby Więziennej — odrzucone"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\n\n"
                    f"Twoje podanie do Służby Więziennej zostało odrzucone.\n"
                    f"Powód: {reason}\n\n"
                    f"Decyzję podjął/a: {user.full_name()}.\n\n"
                    f"Służba Więzienna CieszynRP"
                )

            create_system_mail(
                applicant,
                mail_subject,
                mail_body,
                is_system=False,
                sender_name="Służba Więzienna <sw@cieszynrp.local>",
            )

        db.session.commit()
        flash("Podanie SW zostało zaakceptowane i przeniesione do archiwum." if action == "accept" else "Podanie SW zostało odrzucone i przeniesione do archiwum.", "success")
        return redirect(url_for("index", tab="sw-archiwum-podan"))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd rozpatrywania podania SW #{application_id}: {e}")
        flash("Nie udało się rozpatrzyć podania SW.", "danger")
        return redirect(url_for("index", tab="sw-podania"))




@app.route("/podania/prm/wyslij", methods=["POST"])
@login_required
def submit_prm_application(user):
    if not is_application_department_open("PRM"):
        flash("Podania do PRM są aktualnie zamknięte.", "warning")
        return redirect(url_for("index", tab="podania-status"))

    if user_has_pending_prm_application(user):
        flash("Masz już jedno oczekujące podanie do PRM.", "warning")
        return redirect(url_for("index", tab="podania-lista"))

    answers = []
    for idx, question in enumerate(PRM_APPLICATION_QUESTIONS, start=1):
        answer = (request.form.get(f"answer_{idx}") or "").strip()
        if not answer:
            flash(f"Uzupełnij odpowiedź na pytanie {idx}.", "danger")
            return redirect(url_for("index", tab="podania-lista"))
        answers.append({"question": question, "answer": answer})

    try:
        application = PoliceApplication(
            applicant_user_id=user.id,
            applicant_name=user.full_name(),
            applicant_login=user.login,
            applicant_pesel=user.pesel,
            department="PRM",
            target_role="Ratownik medyczny",
            writing_seconds=calculate_application_writing_seconds(request.form.get("writing_started_at_ms"), request.form.get("writing_seconds_client")),
            answers_json=json.dumps(answers, ensure_ascii=False),
            status="pending",
            created_at=utc_now(),
        )
        db.session.add(application)
        db.session.commit()
        flash("Podanie do PRM zostało wysłane. Poczekaj na decyzję Prezesa szpitala.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania podania PRM przez {user.login}: {e}")
        flash("Nie udało się wysłać podania do PRM.", "danger")

    return redirect(url_for("index", tab="podania-lista"))


@app.route("/frakcja/prm/podania/<int:application_id>/decyzja", methods=["POST"])
@login_required
def review_prm_application(user, application_id: int):
    if not is_prm_chief(user):
        flash("Tylko Prezes szpitala może rozpatrywać podania PRM.", "danger")
        return redirect(url_for("index"))

    application = db.session.get(PoliceApplication, application_id)
    if not application or application.department != "PRM":
        flash("Nie znaleziono podania do PRM.", "danger")
        return redirect(url_for("index", tab="prm-podania"))

    if application.status != "pending":
        flash("To podanie zostało już rozpatrzone.", "warning")
        return redirect(url_for("index", tab="prm-archiwum-podan"))

    action = (request.form.get("action") or "").strip()
    reason = (request.form.get("reason") or "").strip()

    if action not in {"accept", "reject"}:
        flash("Nieznana decyzja.", "danger")
        return redirect(url_for("index", tab="prm-podania"))

    if action == "reject" and not reason:
        flash("Przy odrzuceniu podania musisz podać powód.", "danger")
        return redirect(url_for("index", tab="prm-podania"))

    applicant = db.session.get(User, application.applicant_user_id)
    try:
        application.status = "approved" if action == "accept" else "rejected"
        application.reason = reason if reason else None
        application.reviewed_by_user_id = user.id
        application.reviewed_by_name = user.full_name()
        application.reviewed_at = utc_now()

        if applicant:
            if action == "accept":
                grant_prm_job_after_acceptance(applicant)
                mail_subject = "Podanie do PRM — zaakceptowane"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\\n\\n"
                    f"Twoje podanie do Pogotowia Ratunkowego zostało zaakceptowane.\\n"
                    f"Nadano funkcję: Ratownik medyczny.\\n"
                    f"Stopień początkowy: Ratownik medyczny.\\n"
                    f"Decyzję podjął/a: {user.full_name()}.\\n\\n"
                    f"Pogotowie Ratunkowe CieszynRP"
                )
            else:
                mail_subject = "Podanie do PRM — odrzucone"
                mail_body = (
                    f"Szanowny/a {applicant.full_name()},\\n\\n"
                    f"Twoje podanie do Pogotowia Ratunkowego zostało odrzucone.\\n"
                    f"Powód: {reason}\\n\\n"
                    f"Decyzję podjął/a: {user.full_name()}.\\n\\n"
                    f"Pogotowie Ratunkowe CieszynRP"
                )

            create_system_mail(
                applicant,
                mail_subject,
                mail_body,
                is_system=False,
                sender_name="Pogotowie Ratunkowe PRM <prm@cieszynrp.local>",
            )

        db.session.commit()
        flash("Podanie PRM zostało zaakceptowane i przeniesione do archiwum." if action == "accept" else "Podanie PRM zostało odrzucone i przeniesione do archiwum.", "success")
        return redirect(url_for("index", tab="prm-archiwum-podan"))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd rozpatrywania podania PRM #{application_id}: {e}")
        flash("Nie udało się rozpatrzyć podania PRM.", "danger")
        return redirect(url_for("index", tab="prm-podania"))


@app.route("/praca/prm/ogloszenie/dodaj", methods=["POST"])
@login_required
def prm_create_announcement(user):
    if not is_prm_chief(user):
        flash("Tylko Prezes szpitala może dodawać ogłoszenia PRM.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()
    if not title or not body:
        flash("Uzupełnij tytuł i treść ogłoszenia PRM.", "danger")
        return redirect(url_for("index", tab="praca-prm-ogloszenia"))

    try:
        announcement = PrmAnnouncement(
            title=title[:160],
            body=body,
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            created_at=utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        cleanup_expired_prm_announcements()
        flash("Ogłoszenie PRM zostało dodane. Usunie się automatycznie po 30 dniach.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania ogłoszenia PRM: {e}")
        flash("Nie udało się dodać ogłoszenia PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-ogloszenia"))


@app.route("/praca/prm/raport/dodaj", methods=["POST"])
@login_required
def prm_create_report(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Raport PRM może napisać tylko ratownik medyczny / PRM.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()
    if not title or not body:
        flash("Uzupełnij tytuł i treść raportu PRM.", "danger")
        return redirect(url_for("index", tab="praca-prm-raport"))

    try:
        report = PrmReport(
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            author_rank=get_prm_rank(user),
            title=title[:160],
            body=body,
            created_at=utc_now(),
        )
        db.session.add(report)
        db.session.commit()
        cleanup_expired_prm_reports()
        flash("Raport PRM został zapisany i będzie widoczny dla Prezesa szpitala przez 24 godziny.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zapisu raportu PRM: {e}")
        flash("Nie udało się zapisać raportu PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-raport"))


@app.route("/praca/prm/sluzba/start", methods=["POST"])
@login_required
def prm_service_start(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Służba PRM jest dostępna tylko dla Pogotowia Ratunkowego.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prm_duty(user, online_ping=True)
        now = utc_now()
        if (user.prm_duty_status or "off") == "off":
            user.prm_duty_started_at = now
            user.prm_duty_session_seconds = 0
        user.prm_duty_status = "active"
        user.prm_duty_last_tick_at = now
        user.prm_duty_last_heartbeat_at = now
        sync_prm_service_minutes(user)
        db.session.commit()
        flash("Służba PRM rozpoczęta. Licznik działa tylko, gdy jesteś na stronie.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu służby PRM: {e}")
        flash("Nie udało się rozpocząć służby PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-sluzba"))


@app.route("/praca/prm/sluzba/stop", methods=["POST"])
@login_required
def prm_service_pause(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Służba PRM jest dostępna tylko dla Pogotowia Ratunkowego.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prm_duty(user, online_ping=True)
        user.prm_duty_status = "paused"
        user.prm_duty_last_tick_at = utc_now()
        sync_prm_service_minutes(user)
        db.session.commit()
        flash("Służba PRM została zatrzymana na pauzie. Czas pauzy nie wlicza się do pracy.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd pauzy służby PRM: {e}")
        flash("Nie udało się zatrzymać służby PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-sluzba"))


@app.route("/praca/prm/sluzba/koniec", methods=["POST"])
@login_required
def prm_service_end(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Służba PRM jest dostępna tylko dla Pogotowia Ratunkowego.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prm_duty(user, online_ping=True)
        now = utc_now()
        worked_seconds = get_prm_duty_session_seconds(user)
        started_at = user.prm_duty_started_at or now
        if worked_seconds > 0:
            db.session.add(PrmServiceSession(
                user_id=user.id,
                employee_name=user.full_name(),
                employee_login=user.login,
                employee_rank=get_prm_rank(user),
                started_at=started_at,
                ended_at=now,
                worked_seconds=worked_seconds,
                worked_minutes=worked_seconds // 60,
            ))
        user.prm_duty_status = "off"
        user.prm_duty_started_at = None
        user.prm_duty_last_tick_at = None
        user.prm_duty_last_heartbeat_at = None
        user.prm_duty_session_seconds = 0
        sync_prm_service_minutes(user)
        db.session.commit()
        cleanup_expired_prm_service_sessions()
        flash("Służba PRM zakończona i zapisana w historii z ostatnich 24 godzin.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd końca służby PRM: {e}")
        flash("Nie udało się zakończyć służby PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-sluzba"))


@app.route("/praca/prm/sluzba/heartbeat", methods=["POST"])
@login_required
def prm_service_heartbeat(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    try:
        refresh_prm_duty(user, online_ping=True)
        sync_prm_service_minutes(user)
        db.session.commit()
        return jsonify({
            "success": True,
            "status": user.prm_duty_status or "off",
            "status_label": get_prm_duty_status_label(user.prm_duty_status),
            "session_seconds": get_prm_duty_session_seconds(user),
            "total_seconds": get_prm_service_seconds(user),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Heartbeat służby PRM nie powiódł się: {e}")
        return jsonify({"success": False, "message": "Błąd heartbeat."}), 500


@app.route("/frakcja/prm/reset-hours/<int:employee_id>", methods=["POST"])
@login_required
def prm_reset_hours(user, employee_id: int):
    if not is_prm_chief(user):
        flash("Tylko Prezes szpitala może resetować godziny PRM.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_prm_job(employee.praca) or is_prm_job(employee.praca_2)):
        flash("Nie znaleziono pracownika PRM.", "danger")
        return redirect(url_for("index", tab="prm-pracownicy"))

    try:
        refresh_prm_duty(employee)
        now = utc_now()
        employee.prm_service_seconds = 0
        employee.prm_service_minutes = 0
        employee.prm_duty_session_seconds = 0
        employee.prm_last_reset_at = now
        if (employee.prm_duty_status or "off") in {"active", "paused"}:
            employee.prm_duty_started_at = now
            employee.prm_duty_last_tick_at = now
        db.session.commit()
        flash(f"Zresetowano godziny PRM: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetowania godzin PRM {employee_id}: {e}")
        flash("Nie udało się zresetować godzin PRM.", "danger")

    return redirect(url_for("index", tab="prm-pracownicy"))


@app.route("/frakcja/prm/akta/<int:employee_id>", methods=["POST"])
@login_required
def prm_manage_records(user, employee_id: int):
    if not is_prm_chief(user):
        flash("Tylko Prezes szpitala może zarządzać aktami PRM.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_prm_job(employee.praca) or is_prm_job(employee.praca_2)):
        flash("Nie znaleziono pracownika PRM.", "danger")
        return redirect(url_for("index", tab="prm-akta"))

    action = (request.form.get("action") or "").strip().lower()

    try:
        employee.prm_pluses = get_prm_pluses(employee)
        employee.prm_minuses = get_prm_minuses(employee)

        if action == "plus":
            current_pluses = get_prm_pluses(employee)
            if current_pluses >= 4:
                employee.prm_pluses = 0
                old_rank, new_rank, changed = promote_prm_employee(employee)
                flash(f"{employee.full_name()} zdobył 5 plusów. Awans: {old_rank} → {new_rank}.", "success" if changed else "warning")
            else:
                employee.prm_pluses = current_pluses + 1
                flash(f"Dodano plus dla {employee.full_name()}. Aktualnie: {employee.prm_pluses}/5.", "success")

        elif action == "minus":
            employee.prm_minuses = min(5, get_prm_minuses(employee) + 1)
            flash(f"Dodano minus dla {employee.full_name()}. Aktualnie: {employee.prm_minuses}/5.", "warning")

        elif action == "promote":
            old_rank, new_rank, changed = promote_prm_employee(employee)
            flash(f"Awansowano {employee.full_name()} z {old_rank} na {new_rank}." if changed else f"{employee.full_name()} ma już najwyższy stopień.", "success" if changed else "warning")

        elif action == "demote":
            old_rank, new_rank, changed, fired = degrade_prm_employee(employee)
            if fired:
                flash(f"{employee.full_name()} został zdegradowany do Obywatela i zwolniony z PRM.", "danger")
            elif changed:
                flash(f"Zdegradowano {employee.full_name()} z {old_rank} na {new_rank}.", "warning")
            else:
                flash(f"{employee.full_name()} ma już najniższy stopień.", "warning")

        elif action == "set_rank":
            rank = request.form.get("rank") or ""
            old_rank = get_prm_rank(employee)
            new_rank = set_prm_rank(employee, rank)
            if new_rank == "Obywatel":
                fire_prm_employee(employee)
                flash(f"{employee.full_name()} ustawiony na Obywatel i zwolniony z PRM.", "danger")
            else:
                flash(f"Zmieniono stopień {employee.full_name()}: {old_rank} → {new_rank}.", "success")
        else:
            flash("Nieznana akcja w aktach PRM.", "danger")

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zarządzania aktami PRM #{employee_id}: {e}")
        flash("Nie udało się wykonać akcji w aktach PRM.", "danger")

    return redirect(url_for("index", tab="prm-akta"))





@app.route("/frakcja/prm/hurtownia/kup", methods=["POST"])
@login_required
def prm_wholesale_buy(user):
    if not is_prm_chief(user):
        flash("Tylko Prezes szpitala może kupować w hurtowni PRM.", "danger")
        return redirect(url_for("index"))

    item_key = (request.form.get("item_key") or "").strip()
    quantity_raw = request.form.get("quantity") or "0"
    item = PRM_WHOLESALE_ITEMS.get(item_key)

    try:
        quantity = int(quantity_raw)
    except Exception:
        quantity = 0

    if not item or quantity <= 0:
        flash("Wybierz poprawny medykament i ilość.", "danger")
        return redirect(url_for("index", tab="prm-hurtownia"))

    total_cost = int(item["unit_price"]) * quantity
    account = get_prm_faction_account()

    # Konto PRM nie może spaść do 0 ani poniżej.
    if int(account.balance or 0) - total_cost <= 0:
        flash("Konto bankowe PRM nie może spaść do 0 ani poniżej. Zakup odrzucony.", "danger")
        return redirect(url_for("index", tab="prm-hurtownia"))

    try:
        stock = load_prm_inventory(account)
        stock[item_key] = int(stock.get(item_key, 0) or 0) + quantity
        account.balance = int(account.balance or 0) - total_cost
        save_prm_inventory(account, stock)
        add_prm_bank_entry(
            "expense",
            f"Zakup w hurtowni: {item['label']}",
            total_cost,
            account.balance,
            actor=user,
            description=f"Ilość: {quantity} szt. Cena jednostkowa: {format_money(item['unit_price'])} PLN.",
        )
        db.session.commit()
        flash(f"Zakupiono {quantity} × {item['label']} za {format_money(total_cost)} PLN. Magazyn PRM zaktualizował się u wszystkich.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zakupu w hurtowni PRM: {e}")
        flash("Nie udało się wykonać zakupu w hurtowni PRM.", "danger")

    return redirect(url_for("index", tab="prm-hurtownia"))


@app.route("/praca/prm/magazyn/przekaz", methods=["POST"])
@login_required
def prm_transfer_medical_item(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Tylko pracownik PRM może przekazywać medykamenty z magazynu.", "danger")
        return redirect(url_for("index"))

    item_key = (request.form.get("item_key") or "").strip()
    bank_code = (request.form.get("bank_code") or "").strip()
    quantity_raw = request.form.get("quantity") or "0"

    try:
        quantity = int(quantity_raw)
    except Exception:
        quantity = 0

    item = PRM_WHOLESALE_ITEMS.get(item_key)
    recipient = User.query.filter_by(nr_konta=bank_code).first() if bank_code else None

    if not item:
        flash("Wybierz poprawny medykament.", "danger")
        return redirect(url_for("index", tab="praca-prm-magazyn"))

    if quantity <= 0:
        flash("Ilość musi być większa od 0.", "danger")
        return redirect(url_for("index", tab="praca-prm-magazyn"))

    if not recipient:
        flash("Nie znaleziono osoby o podanym kodzie bankowym.", "danger")
        return redirect(url_for("index", tab="praca-prm-magazyn"))

    account = get_prm_faction_account()

    try:
        stock = load_prm_inventory(account)
        available = int(stock.get(item_key, 0) or 0)
        if available < quantity:
            flash(f"W magazynie nie ma wystarczającej ilości: {item['label']}. Dostępne: {available}.", "danger")
            return redirect(url_for("index", tab="praca-prm-magazyn"))

        slots = load_inventory_slots(recipient.inventory_json)
        added = add_item_to_inventory_slots(slots, item_key, quantity)

        if added <= 0:
            flash("Ekwipunek odbiorcy jest pełny. Nie przekazano przedmiotu.", "danger")
            return redirect(url_for("index", tab="praca-prm-magazyn"))

        stock[item_key] = available - added
        save_prm_inventory(account, stock)
        recipient.inventory_json = dump_inventory_slots(slots)

        db.session.commit()
        flash(f"Przekazano {added} × {item['label']} do ekwipunku osoby {recipient.full_name()} po kodzie bankowym {bank_code}. Przedmiot jest medyczny i można go używać z ekwipunku.", "success")

        if added < quantity:
            flash(f"Przekazano tylko {added}/{quantity}, bo ekwipunek odbiorcy nie miał więcej wolnych slotów.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przekazywania medykamentu PRM: {e}")
        flash("Nie udało się przekazać medykamentu do ekwipunku.", "danger")

    return redirect(url_for("index", tab="praca-prm-magazyn"))


@app.route("/praca/prm/faktura/wystaw", methods=["POST"])
@login_required
def prm_create_invoice(user):
    if not (is_prm_job(user.praca) or is_prm_job(user.praca_2)):
        flash("Fakturę PRM może wystawić tylko pracownik Pogotowia Ratunkowego.", "danger")
        return redirect(url_for("index"))

    pesel = normalize_pesel_query(request.form.get("patient_pesel"))
    reason_code = (request.form.get("reason_code") or "").strip()
    unit_cost_raw = (request.form.get("unit_cost") or "0").strip()

    patient = User.query.filter_by(pesel=pesel).first() if pesel else None
    if not patient:
        flash("Nie znaleziono pacjenta o podanym numerze PESEL.", "danger")
        return redirect(url_for("index", tab="praca-prm-faktura"))

    try:
        unit_cost = int(unit_cost_raw)
    except Exception:
        unit_cost = 0

    if unit_cost <= 0:
        flash("Koszt jednostkowy musi być większy od 0.", "danger")
        return redirect(url_for("index", tab="praca-prm-faktura"))

    if not reason_code:
        flash("Wpisz kod wezwania / powód faktury.", "danger")
        return redirect(url_for("index", tab="praca-prm-faktura"))

    account = get_prm_faction_account()
    invoice_number = generate_prm_invoice_number()

    try:
        total_amount = unit_cost
        patient.saldo = int(patient.saldo or 0) - total_amount
        account.balance = int(account.balance or 0) + total_amount
        account.updated_at = utc_now()

        invoice = PrmInvoice(
            invoice_number=invoice_number,
            patient_user_id=patient.id,
            patient_name=patient.full_name(),
            patient_login=patient.login,
            patient_pesel=patient.pesel,
            issuer_user_id=user.id,
            issuer_name=user.full_name(),
            issuer_login=user.login,
            issuer_rank=get_prm_rank(user),
            reason_code=reason_code[:240],
            unit_cost=unit_cost,
            total_amount=total_amount,
            payment_status="zapłacony",
            created_at=utc_now(),
        )
        db.session.add(invoice)
        db.session.flush()

        add_prm_bank_entry(
            "income",
            f"Faktura medyczna {invoice.invoice_number}",
            total_amount,
            account.balance,
            actor=user,
            description=f"Pacjent: {patient.full_name()} · PESEL {patient.pesel}. Kod wezwania/powód: {reason_code[:240]}.",
        )

        create_system_mail(
            patient,
            f"Faktura PRM {invoice.invoice_number}",
            build_prm_invoice_mail(invoice),
            is_system=False,
            sender_name="Pogotowie Ratunkowe PRM <prm@cieszynrp.local>",
        )

        db.session.commit()
        flash(f"Wystawiono fakturę {invoice.invoice_number}. Pobrano {format_money(total_amount)} PLN i zaksięgowano na koncie PRM.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wystawiania faktury PRM: {e}")
        flash("Nie udało się wystawić faktury PRM.", "danger")

    return redirect(url_for("index", tab="praca-prm-faktura"))





@app.route("/praca/psp/ogloszenie/dodaj", methods=["POST"])
@login_required
def psp_create_announcement(user):
    if not is_psp_chief(user):
        flash("Tylko Komendant Powiatowy Straży może dodawać ogłoszenia PSP.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()
    if not title or not body:
        flash("Uzupełnij tytuł i treść ogłoszenia PSP.", "danger")
        return redirect(url_for("index", tab="praca-psp-ogloszenia"))

    try:
        announcement = PspAnnouncement(
            title=title[:160],
            body=body,
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            created_at=utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        cleanup_expired_psp_announcements()
        flash("Ogłoszenie PSP zostało dodane. Usunie się automatycznie po 30 dniach.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania ogłoszenia PSP: {e}")
        flash("Nie udało się dodać ogłoszenia PSP.", "danger")

    return redirect(url_for("index", tab="praca-psp-ogloszenia"))


@app.route("/praca/psp/sluzba/start", methods=["POST"])
@login_required
def psp_service_start(user):
    if not (is_psp_job(user.praca) or is_psp_job(user.praca_2)):
        flash("Służba PSP jest dostępna tylko dla Straży Pożarnej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_psp_duty(user, online_ping=True)
        now = utc_now()
        if (user.psp_duty_status or "off") == "off":
            user.psp_duty_started_at = now
            user.psp_duty_session_seconds = 0
        user.psp_duty_status = "active"
        user.psp_duty_last_tick_at = now
        user.psp_duty_last_heartbeat_at = now
        sync_psp_service_minutes(user)
        db.session.commit()
        flash("Służba PSP rozpoczęta. Licznik działa tylko, gdy jesteś na stronie.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu służby PSP: {e}")
        flash("Nie udało się rozpocząć służby PSP.", "danger")

    return redirect(url_for("index", tab="praca-psp-sluzba"))


@app.route("/praca/psp/sluzba/stop", methods=["POST"])
@login_required
def psp_service_pause(user):
    if not (is_psp_job(user.praca) or is_psp_job(user.praca_2)):
        flash("Służba PSP jest dostępna tylko dla Straży Pożarnej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_psp_duty(user, online_ping=True)
        user.psp_duty_status = "paused"
        user.psp_duty_last_tick_at = utc_now()
        sync_psp_service_minutes(user)
        db.session.commit()
        flash("Służba PSP została zatrzymana na pauzie. Czas pauzy nie wlicza się do pracy.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd pauzy służby PSP: {e}")
        flash("Nie udało się zatrzymać służby PSP.", "danger")

    return redirect(url_for("index", tab="praca-psp-sluzba"))


@app.route("/praca/psp/sluzba/koniec", methods=["POST"])
@login_required
def psp_service_end(user):
    if not (is_psp_job(user.praca) or is_psp_job(user.praca_2)):
        flash("Służba PSP jest dostępna tylko dla Straży Pożarnej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_psp_duty(user, online_ping=True)
        now = utc_now()
        worked_seconds = get_psp_duty_session_seconds(user)
        started_at = user.psp_duty_started_at or now
        if worked_seconds > 0:
            db.session.add(PspServiceSession(
                user_id=user.id,
                employee_name=user.full_name(),
                employee_login=user.login,
                employee_rank=get_psp_rank(user),
                started_at=started_at,
                ended_at=now,
                worked_seconds=worked_seconds,
                worked_minutes=worked_seconds // 60,
            ))
        user.psp_duty_status = "off"
        user.psp_duty_started_at = None
        user.psp_duty_last_tick_at = None
        user.psp_duty_last_heartbeat_at = None
        user.psp_duty_session_seconds = 0
        sync_psp_service_minutes(user)
        db.session.commit()
        cleanup_expired_psp_service_sessions()
        flash("Służba PSP zakończona i zapisana w historii z ostatnich 24 godzin.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd końca służby PSP: {e}")
        flash("Nie udało się zakończyć służby PSP.", "danger")

    return redirect(url_for("index", tab="praca-psp-sluzba"))


@app.route("/praca/psp/sluzba/heartbeat", methods=["POST"])
@login_required
def psp_service_heartbeat(user):
    if not (is_psp_job(user.praca) or is_psp_job(user.praca_2)):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    try:
        refresh_psp_duty(user, online_ping=True)
        sync_psp_service_minutes(user)
        db.session.commit()
        return jsonify({
            "success": True,
            "status": user.psp_duty_status or "off",
            "status_label": get_psp_duty_status_label(user.psp_duty_status),
            "session_seconds": get_psp_duty_session_seconds(user),
            "total_seconds": get_psp_service_seconds(user),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Heartbeat służby PSP nie powiódł się: {e}")
        return jsonify({"success": False, "message": "Błąd heartbeat."}), 500


@app.route("/frakcja/psp/reset-hours/<int:employee_id>", methods=["POST"])
@login_required
def psp_reset_hours(user, employee_id: int):
    if not is_psp_chief(user):
        flash("Tylko Komendant Powiatowy Straży może resetować godziny PSP.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_psp_job(employee.praca) or is_psp_job(employee.praca_2)):
        flash("Nie znaleziono pracownika PSP.", "danger")
        return redirect(url_for("index", tab="psp-pracownicy"))

    try:
        refresh_psp_duty(employee)
        now = utc_now()
        employee.psp_service_seconds = 0
        employee.psp_service_minutes = 0
        employee.psp_duty_session_seconds = 0
        employee.psp_last_reset_at = now
        if (employee.psp_duty_status or "off") in {"active", "paused"}:
            employee.psp_duty_started_at = now
            employee.psp_duty_last_tick_at = now
        db.session.commit()
        flash(f"Zresetowano godziny PSP: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetowania godzin PSP {employee_id}: {e}")
        flash("Nie udało się zresetować godzin PSP.", "danger")

    return redirect(url_for("index", tab="psp-pracownicy"))


@app.route("/frakcja/psp/akta/<int:employee_id>", methods=["POST"])
@login_required
def psp_manage_records(user, employee_id: int):
    if not is_psp_chief(user):
        flash("Tylko Komendant Powiatowy Straży może zarządzać aktami PSP.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_psp_job(employee.praca) or is_psp_job(employee.praca_2)):
        flash("Nie znaleziono pracownika PSP.", "danger")
        return redirect(url_for("index", tab="psp-akta"))

    action = (request.form.get("action") or "").strip().lower()

    try:
        employee.psp_pluses = get_psp_pluses(employee)
        employee.psp_minuses = get_psp_minuses(employee)

        if action == "plus":
            current_pluses = get_psp_pluses(employee)
            if current_pluses >= 4:
                employee.psp_pluses = 0
                old_rank, new_rank, changed = promote_psp_employee(employee)
                flash(f"{employee.full_name()} zdobył 5 plusów. Awans: {old_rank} → {new_rank}.", "success" if changed else "warning")
            else:
                employee.psp_pluses = current_pluses + 1
                flash(f"Dodano plus dla {employee.full_name()}. Aktualnie: {employee.psp_pluses}/5.", "success")

        elif action == "minus":
            employee.psp_minuses = min(5, get_psp_minuses(employee) + 1)
            flash(f"Dodano minus dla {employee.full_name()}. Aktualnie: {employee.psp_minuses}/5.", "warning")

        elif action == "promote":
            old_rank, new_rank, changed = promote_psp_employee(employee)
            flash(f"Awansowano {employee.full_name()} z {old_rank} na {new_rank}." if changed else f"{employee.full_name()} ma już najwyższy stopień.", "success" if changed else "warning")

        elif action == "demote":
            old_rank, new_rank, changed, _ = degrade_psp_employee(employee)
            flash(f"Zdegradowano {employee.full_name()} z {old_rank} na {new_rank}." if changed else f"{employee.full_name()} ma już najniższy stopień.", "warning")

        elif action == "set_rank":
            rank = request.form.get("rank") or ""
            old_rank = get_psp_rank(employee)
            new_rank = set_psp_rank(employee, rank)
            flash(f"Zmieniono stopień {employee.full_name()}: {old_rank} → {new_rank}.", "success")
        else:
            flash("Nieznana akcja w aktach PSP.", "danger")

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zarządzania aktami PSP #{employee_id}: {e}")
        flash("Nie udało się wykonać akcji w aktach PSP.", "danger")

    return redirect(url_for("index", tab="psp-akta"))




@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))
        
    if request.method == "POST":
        login_value = (request.form.get("login") or "").strip()
        password = request.form.get("haslo") or ""
        user = User.query.filter_by(login=login_value).first()
        
        if user and (check_password_hash(user.haslo, password) or user.haslo == password):
            session["user_id"] = user.id
            logger.info(f"Obywatel zalogowany: {user.login}")
            return redirect(url_for("index"))
            
        logger.warning(f"Nieudana próba logowania na konto: {login_value}")
        flash("Niepoprawny login lub hasło!", "danger")
    return render_template("index.html", view="login", user=EMPTY_USER, gender_photo_filename=get_gender_photo_filename)

def _capture_register_form() -> None:
    session["register_form"] = {
        "login": (request.form.get("login") or "").strip(),
        "imie": (request.form.get("imie") or "").strip(),
        "nazwisko": (request.form.get("nazwisko") or "").strip(),
        "plec": (request.form.get("plec") or "M").strip() or "M",
        "data_urodzenia": (request.form.get("data_urodzenia") or "").strip(),
        "wzrost": (request.form.get("wzrost") or "").strip(),
        "discord_id": (request.form.get("discord_id") or "").strip(),
        "nick_roblox": (request.form.get("nick_roblox") or "").strip(),
        "darkweb_nick": (request.form.get("darkweb_nick") or "").strip(),
    }


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        login_value = (request.form.get("login") or "").strip()
        discord_id = (request.form.get("discord_id") or "").strip()
        nick_roblox = (request.form.get("nick_roblox") or "").strip()

        if User.query.filter_by(login=login_value).first():
            _capture_register_form()
            flash("Ten login jest już zajęty!", "danger")
            return redirect(url_for("register"))

        if not discord_id:
            _capture_register_form()
            flash("Discord ID jest wymagany!", "danger")
            return redirect(url_for("register"))

        if User.query.filter_by(discord_id=discord_id).first():
            _capture_register_form()
            flash("Ten Discord ID jest już użyty. Każde konto może mieć tylko jeden unikalny Discord ID.", "danger")
            return redirect(url_for("register"))

        if User.query.filter(db.func.lower(User.nick_roblox) == nick_roblox.lower()).first():
            _capture_register_form()
            flash("Ten nick Roblox jest już zajęty. Wybierz inny przy tworzeniu konta.", "danger")
            return redirect(url_for("register"))

        try:
            imie = (request.form.get("imie") or "").strip()
            nazwisko = (request.form.get("nazwisko") or "").strip()
            plec = request.form.get("plec") or "M"
            data_urodzenia = request.form.get("data_urodzenia") or ""
            wzrost = abs(int(request.form.get("wzrost") or 0))
            darkweb_requested = sanitize_custom_label(request.form.get("darkweb_nick") or "").lower()
            existing_darkweb = {
                str(g).strip().lower()
                for (g,) in db.session.query(User.darkweb_nick).filter(User.darkweb_nick.isnot(None)).all()
                if g
            }
            if darkweb_requested and darkweb_requested in existing_darkweb:
                _capture_register_form()
                flash("Ten nick DarkWEB jest już zajęty. Wybierz inny przy tworzeniu konta.", "danger")
                return redirect(url_for("register"))

            haslo = request.form.get("haslo") or ""
            hashed_password = generate_password_hash(haslo)

            account_number = generate_unique_account_number()
            gmail = generate_unique_gmail(imie, nazwisko)
            pesel = generate_unique_pesel(data_urodzenia, plec)
            darkweb_nick = darkweb_requested if darkweb_requested else generate_unique_darkweb_nick()

            user = User(
                login=login_value, haslo=hashed_password, imie=imie, nazwisko=nazwisko, 
                plec=plec, discord_id=discord_id, data_urodzenia=data_urodzenia,
                wzrost=wzrost, nick_roblox=nick_roblox, pesel=pesel, status="pending", 
                saldo=10000, praca="Obywatel", praca_2="Brak", nr_konta=account_number, gmail=gmail,
                inventory_json=json.dumps([None] * EMPTY_INVENTORY_SIZE, ensure_ascii=False),
                driving_license_json=json.dumps({"categories": {}}, ensure_ascii=False),
                darkweb_nick=darkweb_nick
            )
            db.session.add(user)
            db.session.commit()
            session.pop("register_form", None)
            logger.info(f"Złożono nowy wniosek: {user.login} ({user.full_name()})")
            flash("Wniosek przesłany do weryfikacji.", "success")
            return redirect(url_for("login"))
        except IntegrityError:
            db.session.rollback()
            _capture_register_form()
            flash("Błąd bazy danych. Spróbuj ponownie.", "danger")

    register_form = session.get("register_form", {})
    return render_template("index.html", view="register", user=EMPTY_USER, gender_photo_filename=get_gender_photo_filename, register_form=register_form)

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect(url_for("login"))

# -----------------------------------------------------------------------------
# KONTROLERY BANKU I POCZTY
# -----------------------------------------------------------------------------
@app.route("/bank/<akcja>", methods=["POST"])
@login_required
def bank_akcja(user, akcja: str):
    now = utc_now()

    try:
        if akcja == "work":
            if user.last_work and now - user.last_work < timedelta(hours=24):
                flash("Praca dostępna za jakiś czas.", "warning")
            else:
                amount = random.randint(500, 900)
                user.saldo += amount
                user.last_work = now
                tx = Transaction(from_user_id=0, to_user_id=user.id, from_account="SYSTEM", to_account=user.nr_konta, sender_name="Urząd Pracy", recipient_name=user.full_name(), title="Praca Podstawowa", amount=amount)
                db.session.add(tx)
                flash(f"Zarobiono {format_money(amount)} PLN.", "success")

        elif akcja == "dorywcza":
            if user.last_dorywcza and now - user.last_dorywcza < timedelta(hours=12):
                flash("Praca dorywcza dostępna za jakiś czas.", "warning")
            else:
                amount = random.randint(199, 499)
                user.saldo += amount
                user.last_dorywcza = now
                tx = Transaction(from_user_id=0, to_user_id=user.id, from_account="SYSTEM", to_account=user.nr_konta, sender_name="Zlecenia", recipient_name=user.full_name(), title="Praca Dorywcza", amount=amount)
                db.session.add(tx)
                flash(f"Zarobiono {format_money(amount)} PLN.", "success")

        elif akcja == "collect":
            if user.last_collect and now - user.last_collect < timedelta(hours=24):
                flash("Pensja dostępna za jakiś czas.", "warning")
            else:
                amount = ZAROBKI_PRACA.get(user.praca, 0)
                amount_2 = ZAROBKI_PRACA.get(user.praca_2, 0)
                total = amount + amount_2
                if total <= 0:
                    flash("Brak pensji do odebrania.", "warning")
                else:
                    user.saldo += total
                    user.last_collect = now
                    tx = Transaction(from_user_id=0, to_user_id=user.id, from_account="SYSTEM", to_account=user.nr_konta, sender_name="Główny Urząd", recipient_name=user.full_name(), title="Wypłata Obywatelska", amount=total)
                    db.session.add(tx)
                    flash(f"Odebrano pensję w kwocie: {format_money(total)} PLN.", "success")
        
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd transakcji bankowej dla {user.id}: {e}")
        flash("Wystąpił błąd podczas transakcji.", "danger")

    return redirect(url_for("index", tab="bank"))

@app.route("/bank/transfer", methods=["POST"])
@login_required
def bank_transfer(user):
    to_account = (request.form.get("to_account") or "").strip()
    amount = int(request.form.get("amount") or 0)
    title = (request.form.get("title") or "").strip() or "Przelew standardowy"

    if len(to_account) != 6 or not to_account.isdigit():
        flash("Błędny format numeru konta.", "danger")
        return redirect(url_for("index", tab="bank"))
        
    if user.nr_konta == to_account or user.saldo < amount or amount <= 0:
        flash("Nie możesz wykonać tego przelewu (brak środków lub zły odbiorca).", "danger")
        return redirect(url_for("index", tab="bank"))

    recipient = User.query.filter_by(nr_konta=to_account).first()
    if not recipient:
        flash("Konto odbiorcy nie istnieje.", "danger")
        return redirect(url_for("index", tab="bank"))

    try:
        user.saldo -= amount
        recipient.saldo += amount
        tx = Transaction(from_user_id=user.id, to_user_id=recipient.id, from_account=user.nr_konta, to_account=recipient.nr_konta, sender_name=user.full_name(), recipient_name=recipient.full_name(), title=title, amount=amount)
        db.session.add(tx)
        db.session.commit()
        send_discord_dm(recipient.discord_id, "Wpływ na konto", f"Otrzymano {format_money(amount)} PLN od {user.full_name()}.", 3066993)
        flash("Przelew udany.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Krytyczny błąd przelewu {user.id} -> {recipient.id}: {e}")
        flash("System napotkał problem przy przetwarzaniu przelewu.", "danger")

    return redirect(url_for("index", tab="bank"))

@app.route("/inventory/transfer", methods=["POST"])
@login_required
def inventory_transfer(user):
    to_account = (request.form.get("to_account") or "").strip()
    item_key = (request.form.get("item_key") or "").strip()

    if len(to_account) != 6 or not to_account.isdigit():
        flash("Błędny format numeru konta.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    if item_key not in ITEM_CATALOG:
        flash("Nieznany przedmiot.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    recipient = User.query.filter_by(nr_konta=to_account).first()
    if not recipient:
        flash("Konto odbiorcy nie istnieje.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    if recipient.id == user.id:
        flash("Nie możesz przekazać przedmiotu sam sobie.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    sender_slots = load_inventory_slots(user.inventory_json)
    if item_key not in sender_slots:
        flash("Nie masz tego przedmiotu w ekwipunku.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    recipient_slots = load_inventory_slots(recipient.inventory_json)
    free_idx = first_free_inventory_slot(recipient_slots)
    if free_idx is None:
        flash("Ekwipunek odbiorcy jest pełny.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    try:
        if not remove_item_from_inventory_slots(sender_slots, item_key):
            flash("Nie udało się znaleźć przedmiotu w ekwipunku.", "danger")
            return redirect(url_for("index", tab="ekwipunek"))

        recipient_slots[free_idx] = item_key
        user.inventory_json = dump_inventory_slots(sender_slots)
        recipient.inventory_json = dump_inventory_slots(recipient_slots)

        item_name = inventory_label(item_key)
        db.session.add(MailMessage(
            sender_user_id=user.id,
            recipient_user_id=recipient.id,
            sender_name=user.full_name(),
            recipient_name=recipient.full_name(),
            subject="Przekazanie przedmiotu",
            body=(
                f"Otrzymano przedmiot: {item_name}.\n"
                f"Nadawca: {user.full_name()}.\n"
                f"Numer konta nadawcy: {user.nr_konta}.\n"
                f"Numer konta odbiorcy: {recipient.nr_konta}."
            ),
            is_read=False,
            is_system=True,
        ))
        db.session.commit()
        send_discord_dm(recipient.discord_id, "Nowy przedmiot", f"Otrzymano {item_name} od {user.full_name()}.", 3447003)
        flash(f"Przekazano przedmiot: {item_name}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przekazywania przedmiotu {user.id} -> {recipient.id}: {e}")
        flash("Wystąpił błąd podczas przekazywania przedmiotu.", "danger")

    return redirect(url_for("index", tab="ekwipunek"))

@app.route("/inventory/use", methods=["POST"])
@login_required
def inventory_use(user):
    slot_index = int(request.form.get("slot_index") or 0)
    slots = load_inventory_slots(user.inventory_json)
    if slot_index < 1 or slot_index > EMPTY_INVENTORY_SIZE:
        flash("Nieprawidłowy slot.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    idx = slot_index - 1
    item_key = slots[idx]
    if not item_key:
        flash("Ten slot jest pusty.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if item_key == "sejf":
        if user.safe_inventory_json not in (None, ""):
            flash("Masz już odblokowany sejf.", "warning")
            return redirect(url_for("index", tab="ekwipunek"))
        try:
            slots[idx] = None
            user.inventory_json = dump_inventory_slots(slots)
            user.safe_inventory_json = dump_safe_slots(empty_safe_slots())
            db.session.commit()
            flash("Odblokowano sejf. Pojawiła się nowa kategoria z 5 slotami.", "success")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Błąd odblokowania sejfu przez {user.id}: {e}")
            flash("Nie udało się użyć sejfu.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    if not can_use_item(item_key):
        flash("Tego przedmiotu nie można użyć.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    try:
        used_name = inventory_label(item_key)
        slots[idx] = None
        user.inventory_json = dump_inventory_slots(slots)
        db.session.commit()
        flash(f"Użyto przedmiotu: {used_name}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd używania przedmiotu przez {user.id}: {e}")
        flash("Nie udało się użyć przedmiotu.", "danger")

    return redirect(url_for("index", tab="ekwipunek"))


@app.route("/inventory/discard", methods=["POST"])
@login_required
def inventory_discard(user):
    slot_index = int(request.form.get("slot_index") or 0)
    slots = load_inventory_slots(user.inventory_json)
    if slot_index < 1 or slot_index > EMPTY_INVENTORY_SIZE:
        flash("Nieprawidłowy slot.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    idx = slot_index - 1
    item_key = slots[idx]
    if not item_key:
        flash("Ten slot jest pusty.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    try:
        removed_name = inventory_label(item_key)
        slots[idx] = None
        user.inventory_json = dump_inventory_slots(slots)
        db.session.commit()
        flash(f"Wyrzucono przedmiot: {removed_name}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wyrzucania przedmiotu przez {user.id}: {e}")
        flash("Nie udało się wyrzucić przedmiotu.", "danger")

    return redirect(url_for("index", tab="ekwipunek"))



@app.route("/inventory/move_to_safe", methods=["POST"])
@login_required
def inventory_move_to_safe(user):
    slot_index = int(request.form.get("slot_index") or 0)
    target_slot = request.form.get("target_slot")
    slots = load_inventory_slots(user.inventory_json)
    safe_slots = load_safe_slots(user.safe_inventory_json)
    if safe_slots is None:
        flash("Najpierw użyj przedmiotu Sejf, aby odblokować skrytkę.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if slot_index < 1 or slot_index > EMPTY_INVENTORY_SIZE:
        flash("Nieprawidłowy slot źródłowy.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    source_idx = slot_index - 1
    item_key = slots[source_idx]
    if not item_key:
        flash("Ten slot jest pusty.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if item_key == "sejf":
        flash("Sejf służy do odblokowania skrytki, nie do przenoszenia.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if target_slot:
        try:
            target_slot = int(target_slot)
        except (TypeError, ValueError):
            target_slot = 0
    else:
        target_slot = 0

    if 1 <= target_slot <= SAFE_INVENTORY_SIZE:
        dest_idx = target_slot - 1
        if safe_slots[dest_idx] is not None:
            flash(f"Sejf slot {target_slot} jest zajęty.", "danger")
            return redirect(url_for("index", tab="ekwipunek"))
    else:
        dest_idx = first_free_inventory_slot(safe_slots)
        if dest_idx is None:
            flash("Sejf jest pełny.", "danger")
            return redirect(url_for("index", tab="ekwipunek"))
        target_slot = dest_idx + 1

    try:
        slots[source_idx] = None
        safe_slots[dest_idx] = item_key
        user.inventory_json = dump_inventory_slots(slots)
        user.safe_inventory_json = dump_safe_slots(safe_slots)
        db.session.commit()
        flash(f"Schowano do sejfu (slot {target_slot}): {inventory_label(item_key)}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przenoszenia do sejfu przez {user.id}: {e}")
        flash("Nie udało się przenieść przedmiotu do sejfu.", "danger")

    return redirect(url_for("index", tab="ekwipunek"))


@app.route("/inventory/move_from_safe", methods=["POST"])
@login_required
def inventory_move_from_safe(user):
    slot_index = int(request.form.get("slot_index") or 0)
    target_slot = request.form.get("target_slot")
    slots = load_inventory_slots(user.inventory_json)
    safe_slots = load_safe_slots(user.safe_inventory_json)
    if safe_slots is None:
        flash("Najpierw użyj przedmiotu Sejf, aby odblokować skrytkę.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if slot_index < 1 or slot_index > SAFE_INVENTORY_SIZE:
        flash("Nieprawidłowy slot źródłowy.", "danger")
        return redirect(url_for("index", tab="ekwipunek"))

    source_idx = slot_index - 1
    item_key = safe_slots[source_idx]
    if not item_key:
        flash("Ten slot jest pusty.", "warning")
        return redirect(url_for("index", tab="ekwipunek"))

    if target_slot:
        try:
            target_slot = int(target_slot)
        except (TypeError, ValueError):
            target_slot = 0
    else:
        target_slot = 0

    if 1 <= target_slot <= EMPTY_INVENTORY_SIZE:
        dest_idx = target_slot - 1
        if slots[dest_idx] is not None:
            flash(f"Ekwipunek slot {target_slot} jest zajęty.", "danger")
            return redirect(url_for("index", tab="ekwipunek"))
    else:
        dest_idx = first_free_inventory_slot(slots)
        if dest_idx is None:
            flash("Ekwipunek jest pełny.", "danger")
            return redirect(url_for("index", tab="ekwipunek"))
        target_slot = dest_idx + 1

    try:
        safe_slots[source_idx] = None
        slots[dest_idx] = item_key
        user.inventory_json = dump_inventory_slots(slots)
        user.safe_inventory_json = dump_safe_slots(safe_slots)
        db.session.commit()
        flash(f"Wyjęto z sejfu do ekwipunku (slot {target_slot}): {inventory_label(item_key)}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przenoszenia z sejfu przez {user.id}: {e}")
        flash("Nie udało się przenieść przedmiotu z sejfu.", "danger")

    return redirect(url_for("index", tab="ekwipunek"))
@app.route("/mail/send", methods=["POST"])
@login_required
def mail_send(user):
    recipient_gmail = (request.form.get("recipient_gmail") or "").strip().lower()
    subject = (request.form.get("subject") or "").strip()
    body = (request.form.get("body") or "").strip()

    recipient = User.query.filter_by(gmail=recipient_gmail).first()
    if not recipient or recipient.id == user.id:
        flash("Niewłaściwy e-mail odbiorcy.", "danger")
        return redirect(url_for("index", tab="gmail"))

    try:
        msg = MailMessage(sender_user_id=user.id, recipient_user_id=recipient.id, sender_name=user.full_name(), recipient_name=recipient.full_name(), subject=subject, body=body)
        db.session.add(msg)
        db.session.commit()
        send_discord_dm(recipient.discord_id, "Nowa Wiadomość (CieszynRP)", f"Od: {user.gmail}\nTemat: {subject}", 3447003)
        flash("Wiadomość wysłana.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania e-mail: {e}")
        flash("Błąd wysyłania e-maila.", "danger")
        
    return redirect(url_for("index", tab="gmail"))

@app.route("/mail/delete/<int:message_id>", methods=["POST"])
@login_required
def mail_delete(user, message_id: int):
    msg = db.session.get(MailMessage, message_id)
    if msg and msg.recipient_user_id == user.id:
        try:
            db.session.delete(msg)
            db.session.commit()
            flash("E-mail usunięty pomyślnie.", "success")
        except Exception:
            db.session.rollback()
    return redirect(url_for("index", tab="gmail"))



def ensure_social_identity(user: User) -> None:
    changed = False
    current_nick = sanitize_custom_label(user.darkweb_nick or "").lower()
    if not current_nick:
        user.darkweb_nick = generate_unique_darkweb_nick()
        changed = True
    else:
        duplicate = (
            User.query.filter(
                db.func.lower(User.darkweb_nick) == current_nick,
                User.id != user.id,
            ).first()
        )
        if duplicate:
            user.darkweb_nick = generate_unique_darkweb_nick(current_nick)
            changed = True
        elif user.darkweb_nick != current_nick:
            user.darkweb_nick = current_nick
            changed = True
    if changed:
        db.session.commit()

def get_social_label(user: User, platform: str) -> str:
    platform = platform.lower()
    if platform == "darkweb":
        return user.darkweb_nick or user.full_name()
    if platform == "twitter":
        return user.twitter_handle or user.full_name()
    return user.full_name()


def get_twitter_label(user: User) -> str:
    return user.twitter_handle or user.full_name()

def get_social_messages(platform: str):
    try:
        return SocialMessage.query.filter(
            SocialMessage.platform == platform
        ).order_by(SocialMessage.created_at.desc()).all()
    except Exception as e:
        logger.error(f"Błąd odczytu wiadomości {platform}: {e}")
        return []

def build_proof_embed(user: User, decided_by: str = "System CieszynRP") -> dict:

    photo_url = url_for("static", filename=get_gender_photo_filename(user.plec), _external=True)
    return {
        "title": "🪪 Dowód osobisty",
        "description": "✅ Zweryfikowany podgląd dokumentu obywatela CieszynRP.",
        "color": 3447003,
        "thumbnail": {"url": photo_url},
        "footer": {"text": f"Sprawdził: {decided_by}"},
        "fields": [
            {"name": "👤 Imię", "value": user.imie, "inline": True},
            {"name": "👤 Nazwisko", "value": user.nazwisko, "inline": True},
            {"name": "🆔 PESEL", "value": user.pesel, "inline": True},
            {"name": "🌍 Narodowość", "value": user.narodowosc, "inline": True},
            {"name": "📅 Data ur.", "value": user.data_urodzenia, "inline": True},
            {"name": "📏 Wzrost", "value": f"{user.wzrost} cm", "inline": True},
            {"name": "💬 Discord ID", "value": user.discord_id, "inline": True},
        ],
    }

def send_proof_to_channel(user: User, decided_by: str = "System CieszynRP") -> None:
    payload = {
        "channel_id": str(PROOF_CHANNEL_ID),
        "embed": build_proof_embed(user, decided_by=decided_by),
    }
    try:
        response = requests.post(f"{BOT_API_URL}/send_channel_embed", json=payload, timeout=3)
        response.raise_for_status()
    except Exception as e:
        logger.warning(f"Nie udało się wysłać dowodu do kanału: {e}")
        raise



def build_driving_license_embed(user: User, decided_by: str = "System CieszynRP") -> dict:
    photo_url = url_for("static", filename=get_gender_photo_filename(user.plec), _external=True)
    payload = normalize_license_payload(getattr(user, "driving_license_json", None))
    categories = payload.get("categories", {})
    category_codes = sorted(categories.keys())

    categories_text = ", ".join(category_codes) if category_codes else "Brak wydanych kategorii."

    return {
        "title": "🪪 Prawo jazdy",
        "description": "✅ Podgląd wydanego prawa jazdy obywatela CieszynRP.",
        "color": 3447003,
        "thumbnail": {"url": photo_url},
        "footer": {"text": f"Sprawdził: {decided_by}"},
        "fields": [
            {"name": "👤 Imię i nazwisko", "value": user.full_name(), "inline": True},
            {"name": "🆔 PESEL", "value": user.pesel, "inline": True},
            {"name": "📃 Zdane kategorie", "value": categories_text[:1024], "inline": False},
        ],
    }


def send_driving_license_to_channel(user: User, decided_by: str = "System CieszynRP") -> None:
    payload = {
        "channel_id": str(PROOF_CHANNEL_ID),
        "embed": build_driving_license_embed(user, decided_by=decided_by),
    }
    try:
        response = requests.post(f"{BOT_API_URL}/send_channel_embed", json=payload, timeout=3)
        response.raise_for_status()
    except Exception as e:
        logger.warning(f"Nie udało się wysłać prawa jazdy do kanału: {e}")
        raise


@app.route("/urzad/prawo-jazdy/start", methods=["POST"])
@login_required
def driving_license_start(user):
    category = (request.form.get("category") or "").strip().upper()
    if category not in DRIVING_LICENSE_DATA:
        flash("Nieznana kategoria prawa jazdy.", "danger")
        return redirect(url_for("index", tab="urzad-prawo-jazdy"))

    if category in get_user_license_categories(user):
        flash("Ta kategoria jest już wpisana na prawie jazdy.", "warning")
        return redirect(url_for("index", tab="urzad-prawo-jazdy"))

    existing_exam = DrivingLicenseExam.query.filter(
        DrivingLicenseExam.user_id == user.id,
        DrivingLicenseExam.category == category,
        DrivingLicenseExam.status.in_(["draft", "pending_review"]),
    ).order_by(DrivingLicenseExam.created_at.desc()).first()
    if existing_exam:
        flash("Ten egzamin jest już w toku.", "warning")
        return redirect(url_for("index", tab="urzad-prawo-jazdy", exam_id=existing_exam.id))

    price = DRIVING_LICENSE_DATA[category]["price"]
    if user.saldo < price:
        flash("Brakuje środków na opłatę egzaminacyjną.", "danger")
        return redirect(url_for("index", tab="urzad-prawo-jazdy"))

    try:
        user.saldo -= price
        exam = DrivingLicenseExam(
            user_id=user.id,
            imie=user.imie,
            nazwisko=user.nazwisko,
            login=user.login,
            pesel=user.pesel,
            category=category,
            price=price,
            status="draft",
            questions_json=json.dumps(DRIVING_LICENSE_DATA[category]["questions"], ensure_ascii=False),
        )
        db.session.add(exam)
        db.session.add(Transaction(
            from_user_id=user.id,
            to_user_id=user.id,
            from_account=user.nr_konta,
            to_account="URZAD",
            sender_name=user.full_name(),
            recipient_name="Urząd Miasta",
            title=f"Prawo jazdy kat. {category}",
            message=f"Opłata za egzamin prawa jazdy kat. {category}",
            amount=price,
        ))
        db.session.commit()
        flash(f"Opłata {format_money(price)} PLN pobrana. Wypełnij test i wyślij go do egzaminatora.", "success")
        return redirect(url_for("index", tab="urzad-prawo-jazdy", exam_id=exam.id))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu egzaminu kat. {category} dla {user.id}: {e}")
        flash("Nie udało się rozpocząć egzaminu.", "danger")
        return redirect(url_for("index", tab="urzad-prawo-jazdy"))

@app.route("/urzad/prawo-jazdy/submit/<int:exam_id>", methods=["POST"])
@login_required
def driving_license_submit(user, exam_id: int):
    exam = db.session.get(DrivingLicenseExam, exam_id)
    if not exam or exam.user_id != user.id:
        flash("Nie znaleziono egzaminu.", "danger")
        return redirect(url_for("index", tab="urzad-prawo-jazdy"))
    if exam.status != "draft":
        flash("Ten egzamin został już wysłany.", "warning")
        return redirect(url_for("index", tab="urzad-prawo-jazdy", exam_id=exam.id))

    questions = get_driving_license_questions(exam.category)
    answers = []
    for idx, question in enumerate(questions, start=1):
        answer = (request.form.get(f"answer_{idx}") or "").strip()
        answers.append({"question": question, "answer": answer})

    try:
        exam.answers_json = json.dumps(answers, ensure_ascii=False)
        exam.status = "pending_review"
        exam.submitted_at = utc_now()
        db.session.commit()

        create_system_mail(
            user,
            f"Prawo jazdy kat. {exam.category} - przesłane",
            f"Twoje odpowiedzi zostały wysłane do egzaminatora. Kategoria: {exam.category}.",
            sender_name="Szkoła Jazdy"
        )
        examiners = User.query.filter(
            or_(
                db.func.lower(db.func.coalesce(User.praca, "")).like("%egzaminator%"),
                db.func.lower(db.func.coalesce(User.praca_2, "")).like("%egzaminator%"),
            )
        ).all()
        for examiner in examiners:
            send_discord_dm(
                examiner.discord_id,
                "Nowy egzamin prawa jazdy",
                f"{user.full_name()} ({user.login}) wysłał egzamin kategorii {exam.category} do sprawdzenia.",
                15844367,
            )
        flash("Egzamin został wysłany do egzaminatora.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłki egzaminu {exam_id}: {e}")
        flash("Nie udało się wysłać egzaminu.", "danger")

    return redirect(url_for("index", tab="urzad-prawo-jazdy", exam_id=exam.id))

@app.route("/egzaminy/<int:exam_id>/decision", methods=["POST"])
@login_required
def driving_license_decision(user, exam_id: int):
    if not is_examiner_job(user.praca) and not is_examiner_job(user.praca_2):
        flash("Brak uprawnień do obsługi egzaminów.", "danger")
        return redirect(url_for("index"))

    exam = db.session.get(DrivingLicenseExam, exam_id)
    if not exam:
        flash("Nie znaleziono egzaminu.", "danger")
        return redirect(url_for("index", tab="egzaminy"))

    action = (request.form.get("akcja") or "").strip().lower()
    reason = (request.form.get("powod") or "").strip()

    if exam.status != "pending_review":
        flash("Ten egzamin nie oczekuje już na decyzję.", "warning")
        return redirect(url_for("index", tab="egzaminy"))

    try:
        applicant = db.session.get(User, exam.user_id)
        if not applicant:
            flash("Nie znaleziono użytkownika egzaminu.", "danger")
            return redirect(url_for("index", tab="egzaminy"))

        exam.reviewed_by_name = user.full_name()
        exam.reviewed_by_discord_id = user.discord_id
        exam.reviewed_at = utc_now()

        if action == "akceptuj":
            exam.status = "approved"
            exam.reason = None
            update_user_license_category(applicant, exam.category, user.full_name())
            create_system_mail(
                applicant,
                f"Prawo jazdy kat. {exam.category} - zaakceptowane",
                f"Gratulacje! Egzamin kategorii {exam.category} został zaakceptowany.\n\nTwoje prawo jazdy zostało wydane przez: {user.full_name()}.\nKategoria: {exam.category}",
                sender_name="Szkoła Jazdy"
            )
        elif action == "odrzuc":
            exam.status = "rejected"
            exam.reason = reason or "Brak podanego powodu."
            create_system_mail(
                applicant,
                f"Prawo jazdy kat. {exam.category} - odrzucone",
                f"Niestety egzamin kategorii {exam.category} został odrzucony.\n\nPowód: {exam.reason}",
                sender_name="Szkoła Jazdy"
            )
        else:
            flash("Nieznana decyzja.", "danger")
            return redirect(url_for("index", tab="egzaminy"))

        db.session.commit()
        channel_action = "zaakceptowane" if action == "akceptuj" else "odrzucone"
        try:
            notify_driving_license_channel(
                applicant,
                exam,
                channel_action,
                user.full_name(),
                reason=exam.reason if action == "odrzuc" else None,
            )
        except Exception as e:
            logger.warning(f"Nie udało się wysłać informacji o prawie jazdy na Discord: {e}")
        flash("Decyzja została zapisana.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd decyzji egzaminu {exam_id}: {e}")
        flash("Nie udało się zapisać decyzji.", "danger")

    return redirect(url_for("index", tab="egzaminy"))

@app.route("/social/send/<platform>", methods=["POST"])
@login_required
def social_send(user, platform: str):
    platform = (platform or "").lower()
    if platform not in SOCIAL_PLATFORMS:
        flash("Nieznana platforma.", "danger")
        return redirect(url_for("index"))

    body = (request.form.get("body") or "").strip()

    if not body:
        flash("Wiadomość nie może być pusta.", "warning")
        return redirect(url_for("index", tab=platform))

    ensure_social_identity(user)

    sender_label = get_social_label(user, platform)

    try:
        msg = SocialMessage(
            channel=platform,
            platform=platform,
            sender_user_id=user.id,
            recipient_user_id=0,
            sender_label=sender_label,
            recipient_label="Publiczne forum",
            body=body,
            image_url=None,
        )
        db.session.add(msg)
        db.session.commit()
        flash("Wpis wysłany.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania wiadomości {platform}: {e}")
        flash("Nie udało się wysłać wpisu.", "danger")

    return redirect(url_for("index", tab=platform))

@app.route("/social/delete/<platform>/<int:message_id>", methods=["POST"])
@login_required
def social_delete(user, platform: str, message_id: int):
    platform = (platform or "").lower()
    msg = db.session.get(SocialMessage, message_id)
    if not msg or msg.platform != platform:
        return redirect(url_for("index", tab=platform or "konto"))

    if platform in {"darkweb", "twitter"}:
        code = (request.form.get("kod") or "").strip()
        if code != ADMIN_TOKEN:
            flash("Nieprawidłowy kod usuwania.", "danger")
            return redirect(url_for("index", tab=platform))

    try:
        db.session.delete(msg)
        db.session.commit()
        flash("Wiadomość usunięta.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd usuwania wiadomości {platform}: {e}")
        flash("Nie udało się usunąć wiadomości.", "danger")

    return redirect(url_for("index", tab=platform))


@app.route("/praca/policja/ogloszenia/add", methods=["POST"])
@login_required
def police_add_announcement(user):
    if not is_police_commander(user):
        flash("Tylko Komendant Policji może dodawać ogłoszenia policyjne.", "danger")
        return redirect(url_for("index", tab="praca-ogloszenia-policyjne"))

    title = (request.form.get("title") or "Ogłoszenie policyjne").strip()[:160]
    body = (request.form.get("body") or "").strip()
    if not body:
        flash("Treść ogłoszenia nie może być pusta.", "danger")
        return redirect(url_for("index", tab="praca-ogloszenia-policyjne"))

    try:
        announcement = PoliceAnnouncement(
            title=title or "Ogłoszenie policyjne",
            body=body,
            author_user_id=user.id,
            author_name=user.full_name(),
            author_rank=get_police_rank(user),
            created_at=utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        flash("Ogłoszenie policyjne zostało dodane.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania ogłoszenia policyjnego: {e}")
        flash("Nie udało się dodać ogłoszenia policyjnego.", "danger")

    return redirect(url_for("index", tab="praca-ogloszenia-policyjne"))


@app.route("/praca/policja/sluzba/start", methods=["POST"])
@login_required
def police_service_start(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Policji.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_police_duty(user, online_ping=True)
        now = utc_now()
        if (user.police_duty_status or "off") == "off":
            user.police_duty_started_at = now
            user.police_duty_session_seconds = 0
        user.police_duty_status = "active"
        user.police_duty_last_tick_at = now
        user.police_duty_last_heartbeat_at = now
        sync_police_service_minutes(user)
        db.session.commit()
        flash("Służba rozpoczęta. Licznik działa tylko, gdy jesteś na stronie.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu służby Policji: {e}")
        flash("Nie udało się rozpocząć służby.", "danger")

    return redirect(url_for("index", tab="praca-sluzba"))


@app.route("/praca/policja/sluzba/stop", methods=["POST"])
@login_required
def police_service_pause(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Policji.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_police_duty(user, online_ping=True)
        user.police_duty_status = "paused"
        user.police_duty_last_tick_at = utc_now()
        sync_police_service_minutes(user)
        db.session.commit()
        flash("Służba została zatrzymana na pauzie. Czas pauzy nie wlicza się do pracy.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd pauzy służby Policji: {e}")
        flash("Nie udało się zatrzymać służby.", "danger")

    return redirect(url_for("index", tab="praca-sluzba"))


@app.route("/praca/policja/sluzba/koniec", methods=["POST"])
@login_required
def police_service_end(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Policji.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_police_duty(user, online_ping=True)
        now = utc_now()
        worked_seconds = get_police_duty_session_seconds(user)
        started_at = user.police_duty_started_at or now
        if worked_seconds > 0:
            db.session.add(PoliceServiceSession(
                user_id=user.id,
                officer_name=user.full_name(),
                officer_login=user.login,
                officer_rank=get_police_rank(user),
                started_at=started_at,
                ended_at=now,
                worked_seconds=worked_seconds,
                worked_minutes=worked_seconds // 60,
            ))
        user.police_duty_status = "off"
        user.police_duty_started_at = None
        user.police_duty_last_tick_at = None
        user.police_duty_last_heartbeat_at = None
        user.police_duty_session_seconds = 0
        sync_police_service_minutes(user)
        db.session.commit()
        cleanup_expired_police_service_sessions()
        flash("Służba zakończona i zapisana w historii z ostatnich 24 godzin.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd końca służby Policji: {e}")
        flash("Nie udało się zakończyć służby.", "danger")

    return redirect(url_for("index", tab="praca-sluzba"))


@app.route("/praca/policja/sluzba/heartbeat", methods=["POST"])
@login_required
def police_service_heartbeat(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    try:
        refresh_police_duty(user, online_ping=True)
        sync_police_service_minutes(user)
        db.session.commit()
        return jsonify({
            "success": True,
            "status": user.police_duty_status or "off",
            "status_label": get_police_duty_status_label(user.police_duty_status),
            "session_seconds": get_police_duty_session_seconds(user),
            "total_seconds": get_police_service_seconds(user),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Heartbeat służby Policji nie powiódł się: {e}")
        return jsonify({"success": False, "message": "Błąd heartbeat."}), 500


@app.route("/frakcja/policja/pracownicy/status", methods=["GET"])
@login_required
def police_employees_status(user):
    if not is_police_commander(user):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403

    try:
        employees = get_police_employees()
        refresh_police_duty_many(employees)
        employees_payload = []
        for officer in employees:
            employees_payload.append({
                "id": officer.id,
                "login": officer.login,
                "name": officer.full_name(),
                "rank": get_police_rank(officer),
                "status": officer.police_duty_status or "off",
                "status_label": get_police_duty_status_label(officer.police_duty_status),
                "on_duty": is_police_on_duty(officer),
                "service_seconds": get_police_service_seconds(officer),
                "service_minutes": get_police_service_seconds(officer) // 60,
            })

        return jsonify({
            "success": True,
            "employees": employees_payload,
            "on_duty_count": get_police_on_duty_count(employees),
            "total_seconds": get_total_police_service_seconds(employees),
            "total_minutes": get_total_police_service_minutes(employees),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się pobrać statusu pracowników Policji: {e}")
        return jsonify({"success": False, "message": "Błąd odświeżania pracowników."}), 500



@app.route("/praca/sad/sluzba/start", methods=["POST"])
@login_required
def justice_service_start(user):
    if not (is_justice_job(user.praca) or is_justice_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Adwokata, Prokuratora, Sędziego i Prezesa Sądu.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_justice_duty(user, online_ping=True)
        now = utc_now()
        if (user.justice_duty_status or "off") == "off":
            user.justice_duty_started_at = now
            user.justice_duty_session_seconds = 0
        user.justice_duty_status = "active"
        user.justice_duty_last_tick_at = now
        user.justice_duty_last_heartbeat_at = now
        sync_justice_service_minutes(user)
        db.session.commit()
        flash("Służba rozpoczęta. Licznik działa tylko, gdy jesteś na stronie.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu służby Sądu/Adwokatury: {e}")
        flash("Nie udało się rozpocząć służby.", "danger")

    return redirect(url_for("index", tab="praca-sad-sluzba"))


@app.route("/praca/sad/sluzba/stop", methods=["POST"])
@login_required
def justice_service_pause(user):
    if not (is_justice_job(user.praca) or is_justice_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Adwokata, Prokuratora, Sędziego i Prezesa Sądu.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_justice_duty(user, online_ping=True)
        user.justice_duty_status = "paused"
        user.justice_duty_last_tick_at = utc_now()
        sync_justice_service_minutes(user)
        db.session.commit()
        flash("Służba została zatrzymana na pauzie. Czas pauzy nie wlicza się do pracy.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd pauzy służby Sądu/Adwokatury: {e}")
        flash("Nie udało się zatrzymać służby.", "danger")

    return redirect(url_for("index", tab="praca-sad-sluzba"))


@app.route("/praca/sad/sluzba/koniec", methods=["POST"])
@login_required
def justice_service_end(user):
    if not (is_justice_job(user.praca) or is_justice_job(user.praca_2)):
        flash("Służba jest dostępna tylko dla Adwokata, Prokuratora, Sędziego i Prezesa Sądu.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_justice_duty(user, online_ping=True)
        now = utc_now()
        worked_seconds = get_justice_duty_session_seconds(user)
        started_at = user.justice_duty_started_at or now
        if worked_seconds > 0:
            db.session.add(JusticeServiceSession(
                user_id=user.id,
                employee_name=user.full_name(),
                employee_login=user.login,
                employee_role=get_justice_role_label(user),
                started_at=started_at,
                ended_at=now,
                worked_seconds=worked_seconds,
                worked_minutes=worked_seconds // 60,
            ))
        user.justice_duty_status = "off"
        user.justice_duty_started_at = None
        user.justice_duty_last_tick_at = None
        user.justice_duty_last_heartbeat_at = None
        user.justice_duty_session_seconds = 0
        sync_justice_service_minutes(user)
        db.session.commit()
        cleanup_expired_justice_service_sessions()
        flash("Służba zakończona i zapisana w historii z ostatnich 24 godzin.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd końca służby Sądu/Adwokatury: {e}")
        flash("Nie udało się zakończyć służby.", "danger")

    return redirect(url_for("index", tab="praca-sad-sluzba"))


@app.route("/praca/sad/sluzba/heartbeat", methods=["POST"])
@login_required
def justice_service_heartbeat(user):
    if not (is_justice_job(user.praca) or is_justice_job(user.praca_2)):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    try:
        refresh_justice_duty(user, online_ping=True)
        sync_justice_service_minutes(user)
        db.session.commit()
        return jsonify({
            "success": True,
            "status": user.justice_duty_status or "off",
            "status_label": get_justice_duty_status_label(user.justice_duty_status),
            "session_seconds": get_justice_duty_session_seconds(user),
            "total_seconds": get_justice_service_seconds(user),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Heartbeat służby Sądu/Adwokatury nie powiódł się: {e}")
        return jsonify({"success": False, "message": "Błąd heartbeat."}), 500


@app.route("/frakcja/sad/pracownicy/status", methods=["GET"])
@login_required
def justice_employees_status(user):
    if not is_court_president(user):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403

    try:
        employees = get_justice_employees()
        refresh_justice_duty_many(employees)
        employees_payload = []
        for employee in employees:
            employees_payload.append({
                "id": employee.id,
                "login": employee.login,
                "name": employee.full_name(),
                "role": get_justice_employee_role_label(employee),
                "status": employee.justice_duty_status or "off",
                "status_label": get_justice_duty_status_label(employee.justice_duty_status),
                "on_duty": is_justice_on_duty(employee),
                "service_seconds": get_justice_service_seconds(employee),
                "service_minutes": get_justice_service_seconds(employee) // 60,
            })

        return jsonify({
            "success": True,
            "employees": employees_payload,
            "on_duty_count": get_justice_on_duty_count(employees),
            "total_seconds": get_total_justice_service_seconds(employees),
            "total_minutes": get_total_justice_service_minutes(employees),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Nie udało się pobrać statusu pracowników Sądu/Adwokatury: {e}")
        return jsonify({"success": False, "message": "Błąd odświeżania pracowników."}), 500


@app.route("/frakcja/sad/reset-hours/<int:employee_id>", methods=["POST"])
@login_required
def justice_reset_hours(user, employee_id: int):
    if not is_court_president(user):
        flash("Brak uprawnień. Sekcja zarządzania frakcją jest tylko dla Prezesa Sądu.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_justice_employee_job(employee.praca) or is_justice_employee_job(employee.praca_2)):
        flash("Nie znaleziono pracownika Sądu/Adwokatury do zresetowania godzin.", "danger")
        return redirect(url_for("index", tab="sad-pracownicy"))

    try:
        refresh_justice_duty(employee)
        now = utc_now()
        employee.justice_service_seconds = 0
        employee.justice_service_minutes = 0
        employee.justice_duty_session_seconds = 0
        employee.justice_last_reset_at = now
        if (employee.justice_duty_status or "off") in {"active", "paused"}:
            employee.justice_duty_started_at = now
            employee.justice_duty_last_tick_at = now
            employee.justice_duty_last_heartbeat_at = now if employee.justice_duty_status == "active" else employee.justice_duty_last_heartbeat_at
        db.session.commit()
        flash(f"Zresetowano godziny służby: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetowania godzin pracownika Sądu/Adwokatury {employee_id}: {e}")
        flash("Nie udało się zresetować godzin pracownika.", "danger")

    return redirect(url_for("index", tab="sad-pracownicy"))






@app.route("/praca/sw/ogloszenie/dodaj", methods=["POST"])
@login_required
def prison_create_announcement(user):
    if not is_prison_chief(user):
        flash("Tylko Naczelnik SW może dodawać ogłoszenia SW.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()

    if not title or not body:
        flash("Uzupełnij tytuł i treść ogłoszenia SW.", "danger")
        return redirect(url_for("index", tab="praca-sw-ogloszenia"))

    try:
        announcement = PrisonAnnouncement(
            title=title[:160],
            body=body,
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            created_at=utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        cleanup_expired_prison_announcements()
        flash("Ogłoszenie SW zostało dodane. Usunie się automatycznie po 30 dniach.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania ogłoszenia SW: {e}")
        flash("Nie udało się dodać ogłoszenia SW.", "danger")

    return redirect(url_for("index", tab="praca-sw-ogloszenia"))


@app.route("/praca/sw/sluzba/start", methods=["POST"])
@login_required
def prison_service_start(user):
    if not (is_prison_job(user.praca) or is_prison_job(user.praca_2)):
        flash("Służba SW jest dostępna tylko dla Służby Więziennej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prison_duty(user, online_ping=True)
        now = utc_now()
        if (user.prison_duty_status or "off") == "off":
            user.prison_duty_started_at = now
            user.prison_duty_session_seconds = 0
        user.prison_duty_status = "active"
        user.prison_duty_last_tick_at = now
        user.prison_duty_last_heartbeat_at = now
        sync_prison_service_minutes(user)
        db.session.commit()
        flash("Służba SW rozpoczęta. Licznik działa tylko, gdy jesteś na stronie.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd startu służby SW: {e}")
        flash("Nie udało się rozpocząć służby SW.", "danger")

    return redirect(url_for("index", tab="praca-sw-sluzba"))


@app.route("/praca/sw/sluzba/stop", methods=["POST"])
@login_required
def prison_service_pause(user):
    if not (is_prison_job(user.praca) or is_prison_job(user.praca_2)):
        flash("Służba SW jest dostępna tylko dla Służby Więziennej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prison_duty(user, online_ping=True)
        user.prison_duty_status = "paused"
        user.prison_duty_last_tick_at = utc_now()
        sync_prison_service_minutes(user)
        db.session.commit()
        flash("Służba SW została zatrzymana na pauzie. Czas pauzy nie wlicza się do pracy.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd pauzy służby SW: {e}")
        flash("Nie udało się zatrzymać służby SW.", "danger")

    return redirect(url_for("index", tab="praca-sw-sluzba"))


@app.route("/praca/sw/sluzba/koniec", methods=["POST"])
@login_required
def prison_service_end(user):
    if not (is_prison_job(user.praca) or is_prison_job(user.praca_2)):
        flash("Służba SW jest dostępna tylko dla Służby Więziennej.", "danger")
        return redirect(url_for("index"))

    try:
        refresh_prison_duty(user, online_ping=True)
        now = utc_now()
        worked_seconds = get_prison_duty_session_seconds(user)
        started_at = user.prison_duty_started_at or now
        if worked_seconds > 0:
            db.session.add(PrisonServiceSession(
                user_id=user.id,
                employee_name=user.full_name(),
                employee_login=user.login,
                employee_rank=get_prison_rank(user),
                started_at=started_at,
                ended_at=now,
                worked_seconds=worked_seconds,
                worked_minutes=worked_seconds // 60,
            ))
        user.prison_duty_status = "off"
        user.prison_duty_started_at = None
        user.prison_duty_last_tick_at = None
        user.prison_duty_last_heartbeat_at = None
        user.prison_duty_session_seconds = 0
        sync_prison_service_minutes(user)
        db.session.commit()
        cleanup_expired_prison_service_sessions()
        flash("Służba SW zakończona i zapisana w historii z ostatnich 24 godzin.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd końca służby SW: {e}")
        flash("Nie udało się zakończyć służby SW.", "danger")

    return redirect(url_for("index", tab="praca-sw-sluzba"))


@app.route("/praca/sw/sluzba/heartbeat", methods=["POST"])
@login_required
def prison_service_heartbeat(user):
    if not (is_prison_job(user.praca) or is_prison_job(user.praca_2)):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    try:
        refresh_prison_duty(user, online_ping=True)
        sync_prison_service_minutes(user)
        db.session.commit()
        return jsonify({
            "success": True,
            "status": user.prison_duty_status or "off",
            "status_label": get_prison_duty_status_label(user.prison_duty_status),
            "session_seconds": get_prison_duty_session_seconds(user),
            "total_seconds": get_prison_service_seconds(user),
        })
    except Exception as e:
        db.session.rollback()
        logger.warning(f"Heartbeat służby SW nie powiódł się: {e}")
        return jsonify({"success": False, "message": "Błąd heartbeat."}), 500


@app.route("/praca/policja/wezwij-sw", methods=["POST"])
@login_required
def police_call_prison(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Służbę Więzienną może wezwać tylko funkcjonariusz Policji.", "danger")
        return redirect(url_for("index"))

    location = (request.form.get("location") or "").strip()
    if not location:
        flash("Wpisz miejsce wezwania SW, np. Komisariat.", "danger")
        return redirect(url_for("index", tab="praca-wezwij-sw"))

    active_sw = get_active_prison_employees()
    if not active_sw:
        flash("Nie ma aktualnie aktywnych funkcjonariuszy SW na służbie.", "warning")
        return redirect(url_for("index", tab="praca-wezwij-sw"))

    try:
        call = PrisonCall(
            location=location[:160],
            status="pending",
            requested_by_user_id=user.id,
            requested_by_name=user.full_name(),
            requested_by_login=user.login,
            requested_by_rank=get_police_rank(user),
            created_at=utc_now(),
        )
        db.session.add(call)
        db.session.commit()
        flash(f"Wezwanie SW wysłane. Aktywni funkcjonariusze SW zobaczą miejsce: {location[:160]}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd tworzenia wezwania SW: {e}")
        flash("Nie udało się wysłać wezwania SW.", "danger")

    return redirect(url_for("index", tab="praca-wezwij-sw"))


@app.route("/praca/sw/wezwanie/<int:call_id>/przyjmij", methods=["POST"])
@login_required
def prison_accept_call(user, call_id: int):
    if not (is_prison_job(user.praca) or is_prison_job(user.praca_2)):
        flash("Wezwania SW może przyjmować tylko Służba Więzienna.", "danger")
        return redirect(url_for("index"))

    call = db.session.get(PrisonCall, call_id)
    if not call or call.status != "pending":
        flash("To wezwanie SW nie jest już aktywne.", "warning")
        return redirect(url_for("index", tab="praca-sw-wezwania"))

    try:
        call.status = "accepted"
        call.accepted_by_user_id = user.id
        call.accepted_by_name = user.full_name()
        call.accepted_by_login = user.login
        call.accepted_at = utc_now()
        db.session.commit()
        flash(f"Przyjęto wezwanie SW do miejsca: {call.location}. Wezwanie zniknęło z listy aktywnych.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przyjmowania wezwania SW #{call_id}: {e}")
        flash("Nie udało się przyjąć wezwania SW.", "danger")

    return redirect(url_for("index", tab="praca-sw-wezwania"))


@app.route("/frakcja/sw/pracownik/<int:employee_id>/reset-wezwania", methods=["POST"])
@login_required
def prison_reset_calls(user, employee_id: int):
    if not is_prison_chief(user):
        flash("Tylko Naczelnik SW może resetować liczbę przyjętych wezwań.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_prison_job(employee.praca) or is_prison_job(employee.praca_2)):
        flash("Nie znaleziono pracownika SW.", "danger")
        return redirect(url_for("index", tab="sw-pracownicy"))

    try:
        employee.prison_calls_reset_at = utc_now()
        db.session.commit()
        flash(f"Zresetowano licznik przyjętych wezwań SW: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetu liczby wezwań SW {employee_id}: {e}")
        flash("Nie udało się zresetować liczby wezwań SW.", "danger")

    return redirect(url_for("index", tab="sw-pracownicy"))



@app.route("/frakcja/sw/reset-hours/<int:employee_id>", methods=["POST"])
@login_required
def prison_reset_hours(user, employee_id: int):
    if not is_prison_chief(user):
        flash("Brak uprawnień. Sekcja zarządzania Służbą Więzienną jest tylko dla Naczelnika SW.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_prison_job(employee.praca) or is_prison_job(employee.praca_2)):
        flash("Nie znaleziono pracownika Służby Więziennej.", "danger")
        return redirect(url_for("index", tab="sw-pracownicy"))

    try:
        refresh_prison_duty(employee)
        now = utc_now()
        employee.prison_service_seconds = 0
        employee.prison_service_minutes = 0
        employee.prison_duty_session_seconds = 0
        employee.prison_last_reset_at = now
        if (employee.prison_duty_status or "off") in {"active", "paused"}:
            employee.prison_duty_started_at = now
            employee.prison_duty_last_tick_at = now
            employee.prison_duty_last_heartbeat_at = now if employee.prison_duty_status == "active" else employee.prison_duty_last_heartbeat_at
        db.session.commit()
        flash(f"Zresetowano godziny służby: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetowania godzin SW {employee_id}: {e}")
        flash("Nie udało się zresetować godzin pracownika SW.", "danger")

    return redirect(url_for("index", tab="sw-pracownicy"))


@app.route("/frakcja/sw/akta/<int:employee_id>", methods=["POST"])
@login_required
def prison_manage_records(user, employee_id: int):
    if not is_prison_chief(user):
        flash("Brak uprawnień do zarządzania aktami Służby Więziennej.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or not (is_prison_job(employee.praca) or is_prison_job(employee.praca_2)):
        flash("Nie znaleziono pracownika Służby Więziennej.", "danger")
        return redirect(url_for("index", tab="sw-akta"))

    action = (request.form.get("action") or "").strip().lower()

    try:
        employee.prison_pluses = get_prison_pluses(employee)
        employee.prison_minuses = get_prison_minuses(employee)

        if action == "plus":
            current_pluses = get_prison_pluses(employee)
            if current_pluses >= 4:
                employee.prison_pluses = 0
                old_rank, new_rank, changed = promote_prison_employee(employee)
                if changed:
                    flash(f"{employee.full_name()} zdobył 5 plusów. Plusy wyzerowane, awans: {old_rank} → {new_rank}.", "success")
                else:
                    flash(f"{employee.full_name()} ma już najwyższy stopień: {new_rank}. Plusy wyzerowane.", "warning")
            else:
                employee.prison_pluses = current_pluses + 1
                flash(f"Dodano plus dla {employee.full_name()}. Aktualnie: {employee.prison_pluses}/5.", "success")

        elif action == "minus":
            employee.prison_minuses = min(5, get_prison_minuses(employee) + 1)
            flash(f"Dodano minus dla {employee.full_name()}. Aktualnie: {employee.prison_minuses}/5.", "warning")

        elif action == "promote":
            old_rank, new_rank, changed = promote_prison_employee(employee)
            if changed:
                flash(f"Awansowano {employee.full_name()} z {old_rank} na {new_rank}.", "success")
            else:
                flash(f"{employee.full_name()} ma już najwyższy stopień: {new_rank}.", "warning")

        elif action == "demote":
            old_rank, new_rank, changed, fired = degrade_prison_employee(employee)
            if fired:
                flash(f"{employee.full_name()} został zdegradowany do Obywatela i zwolniony ze Służby Więziennej.", "danger")
            elif changed:
                flash(f"Zdegradowano {employee.full_name()} z {old_rank} na {new_rank}.", "warning")
            else:
                flash(f"{employee.full_name()} ma już najniższy stopień.", "warning")

        elif action == "set_rank":
            rank = request.form.get("rank") or ""
            old_rank = get_prison_rank(employee)
            new_rank = set_prison_rank(employee, rank)
            if new_rank == "Obywatel":
                fire_prison_employee(employee)
                flash(f"{employee.full_name()} ustawiony na Obywatel i zwolniony ze Służby Więziennej.", "danger")
            else:
                flash(f"Zmieniono stopień {employee.full_name()}: {old_rank} → {new_rank}.", "success")
        else:
            flash("Nieznana akcja w aktach SW.", "danger")

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zarządzania aktami SW #{employee_id}: {e}")
        flash("Nie udało się wykonać akcji w aktach SW.", "danger")

    return redirect(url_for("index", tab="sw-akta"))



@app.route("/frakcja/policja/reset-hours/<int:employee_id>", methods=["POST"])
@login_required
def police_reset_hours(user, employee_id: int):
    if not is_police_commander(user):
        flash("Brak uprawnień. Sekcja zarządzania frakcją jest tylko dla Komendanta Policji.", "danger")
        return redirect(url_for("index"))

    officer = db.session.get(User, employee_id)
    if not officer or not (is_police_job(officer.praca) or is_police_job(officer.praca_2)):
        flash("Nie znaleziono policjanta do zresetowania godzin.", "danger")
        return redirect(url_for("index", tab="frakcja-pracownicy"))

    try:
        refresh_police_duty(officer)
        now = utc_now()
        officer.police_service_seconds = 0
        officer.police_service_minutes = 0
        officer.police_duty_session_seconds = 0
        officer.police_last_reset_at = now
        if (officer.police_duty_status or "off") in {"active", "paused"}:
            officer.police_duty_started_at = now
            officer.police_duty_last_tick_at = now
            officer.police_duty_last_heartbeat_at = now if officer.police_duty_status == "active" else officer.police_duty_last_heartbeat_at
        db.session.commit()
        flash(f"Zresetowano godziny służby: {officer.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetowania godzin policjanta {employee_id}: {e}")
        flash("Nie udało się zresetować godzin pracownika.", "danger")

    return redirect(url_for("index", tab="frakcja-pracownicy"))


@app.route("/frakcja/policja/akta/<int:employee_id>", methods=["POST"])
@login_required
def police_manage_records(user, employee_id: int):
    if not is_police_commander(user):
        flash("Brak uprawnień do zarządzania aktami funkcjonariuszy.", "danger")
        return redirect(url_for("index"))

    officer = db.session.get(User, employee_id)
    if not officer or not (is_police_job(officer.praca) or is_police_job(officer.praca_2)):
        flash("Nie znaleziono funkcjonariusza Policji.", "danger")
        return redirect(url_for("index", tab="frakcja-akta"))

    action = (request.form.get("action") or request.args.get("action") or "").strip().lower()

    try:
        officer.police_pluses = get_police_pluses(officer)
        officer.police_minuses = get_police_minuses(officer)

        if action == "plus":
            current_pluses = get_police_pluses(officer)
            if current_pluses >= 4:
                officer.police_pluses = 0
                old_rank, new_rank, changed = promote_police_officer(officer)
                sync_police_legacy_points(officer)
                if changed:
                    flash(f"{officer.full_name()} zdobył 5 plusów. Plusy zostały wyzerowane, a pracownik awansował z '{old_rank}' na '{new_rank}'.", "success")
                else:
                    flash(f"{officer.full_name()} zdobył 5 plusów. Licznik został wyzerowany, ale pracownik ma już najwyższy stopień '{new_rank}'.", "warning")
            else:
                officer.police_pluses = current_pluses + 1
                sync_police_legacy_points(officer)
                flash(f"Dodano plus dla {officer.full_name()}. Aktualnie: {officer.police_pluses}/5.", "success")

        elif action == "minus":
            officer.police_minuses = min(5, get_police_minuses(officer) + 1)
            flash(f"Dodano minus dla {officer.full_name()}. Aktualnie: {officer.police_minuses}/5.", "warning")

        elif action == "promote":
            old_rank, new_rank, changed = promote_police_officer(officer)
            sync_police_legacy_points(officer)
            if changed:
                flash(f"Awansowano {officer.full_name()} z '{old_rank}' na '{new_rank}'.", "success")
            else:
                flash(f"{officer.full_name()} ma już najwyższy stopień: '{new_rank}'.", "warning")

        elif action == "demote":
            old_rank, new_rank, changed, fired = degrade_police_officer(officer)
            sync_police_legacy_points(officer)
            if fired:
                flash(f"{officer.full_name()} został zdegradowany do stopnia 'Obywatel' i automatycznie zwolniony z Policji.", "danger")
            elif changed:
                flash(f"Zdegradowano {officer.full_name()} z '{old_rank}' na '{new_rank}'.", "warning")
            else:
                flash(f"{officer.full_name()} ma już najniższy stopień: '{new_rank}'.", "warning")
        else:
            flash("Nieznana akcja w aktach funkcjonariusza.", "danger")
            return redirect(url_for("index", tab="frakcja-akta"))

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zarządzania aktami policjanta {employee_id}: {e}")
        flash("Nie udało się zaktualizować akt pracownika.", "danger")

    return redirect(url_for("index", tab="frakcja-akta"))

# Alias zgodności: stary template mógł używać endpointu "police_manage_record".
# Dzięki temu url_for('police_manage_record', ...) nie wywali panelu 500,
# nawet jeśli ktoś ma jeszcze starszy fragment HTML.
app.add_url_rule(
    "/frakcja/policja/akta/<int:employee_id>",
    endpoint="police_manage_record",
    view_func=police_manage_records,
    methods=["POST"],
)


@app.route("/frakcja/policja/raporty/oznacz-odczytane", methods=["POST"])
@login_required
def police_mark_reports_seen(user):
    if not is_police_commander(user):
        return jsonify({"success": False, "message": "Brak uprawnień."}), 403
    marked = mark_police_reports_seen(user)
    return jsonify({"success": True, "marked": marked})


@app.route("/frakcja/policja/gmail/send", methods=["POST"])
@login_required
def police_company_mail_send(user):
    if not is_police_commander(user):
        flash("Brak uprawnień do poczty firmowej KPP.", "danger")
        return redirect(url_for("index"))

    recipient_gmail = (request.form.get("recipient_gmail") or "").strip().lower()
    subject = (request.form.get("subject") or "").strip()
    body = (request.form.get("body") or "").strip()

    recipient = User.query.filter_by(gmail=recipient_gmail).first()
    if not recipient:
        flash("Nie znaleziono odbiorcy o podanym adresie Gmail.", "danger")
        return redirect(url_for("index", tab="frakcja-gmail-firmowy"))

    if not subject or not body:
        flash("Uzupełnij temat i treść wiadomości firmowej.", "danger")
        return redirect(url_for("index", tab="frakcja-gmail-firmowy"))

    try:
        msg = MailMessage(
            sender_user_id=user.id,
            recipient_user_id=recipient.id,
            sender_name=f"KPP Cieszyn <{POLICE_COMPANY_GMAIL}>",
            recipient_name=recipient.full_name(),
            subject=subject[:200],
            body=body,
            is_system=False,
        )
        db.session.add(msg)
        db.session.commit()
        send_discord_dm(
            recipient.discord_id,
            "Nowa wiadomość służbowa KPP",
            f"Od: {POLICE_COMPANY_GMAIL}\nTemat: {subject[:200]}",
            3447003,
        )
        flash(f"Wiadomość firmowa została wysłana z adresu {POLICE_COMPANY_GMAIL}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłania poczty firmowej KPP: {e}")
        flash("Nie udało się wysłać wiadomości firmowej KPP.", "danger")

    return redirect(url_for("index", tab="frakcja-gmail-firmowy"))




@app.route("/praca/sad/ogloszenie/dodaj", methods=["POST"])
@login_required
def court_create_announcement(user):
    if not is_court_president(user):
        flash("Tylko Prezes Sądu może dodawać ogłoszenia Sądu.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()

    if not title or not body:
        flash("Uzupełnij tytuł i treść ogłoszenia Sądu.", "danger")
        return redirect(url_for("index", tab="praca-sad-ogloszenia"))

    try:
        announcement = CourtAnnouncement(
            title=title[:160],
            body=body,
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            created_at=utc_now(),
        )
        db.session.add(announcement)
        db.session.commit()
        cleanup_expired_court_announcements()
        flash("Ogłoszenie Sądu zostało dodane. Usunie się automatycznie po 30 dniach.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania ogłoszenia Sądu: {e}")
        flash("Nie udało się dodać ogłoszenia Sądu.", "danger")

    return redirect(url_for("index", tab="praca-sad-ogloszenia"))


@app.route("/frakcja/sad/adwokat/<int:employee_id>/reset-wezwania", methods=["POST"])
@login_required
def justice_reset_lawyer_calls(user, employee_id: int):
    if not is_court_president(user):
        flash("Tylko Prezes Sądu może resetować liczbę przyjętych wezwań.", "danger")
        return redirect(url_for("index"))

    employee = db.session.get(User, employee_id)
    if not employee or get_justice_employee_role(employee) != "Adwokat":
        flash("Nie znaleziono adwokata do zresetowania wezwań.", "danger")
        return redirect(url_for("index", tab="sad-pracownicy"))

    try:
        employee.lawyer_calls_reset_at = utc_now()
        db.session.commit()
        flash(f"Zresetowano licznik przyjętych wezwań adwokata: {employee.full_name()}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd resetu liczby wezwań adwokata {employee_id}: {e}")
        flash("Nie udało się zresetować liczby wezwań.", "danger")

    return redirect(url_for("index", tab="sad-pracownicy"))


@app.route("/frakcja/sad/akta/<int:employee_id>", methods=["POST"])
@login_required
def justice_manage_record(user, employee_id: int):
    if not is_court_president(user):
        flash("Tylko Prezes Sądu ma dostęp do akt.", "danger")
        return redirect(url_for("index"))

    target = db.session.get(User, employee_id)
    if not target or target.status != "approved" or get_justice_employee_role(target) not in JUSTICE_EMPLOYEE_JOBS:
        flash("W aktach są widoczne tylko osoby aktualnie zatrudnione w Sądzie/Adwokaturze.", "danger")
        return redirect(url_for("index", tab="sad-akta"))

    reason = (request.form.get("reason") or "").strip()
    if not reason:
        flash("Podaj powód zwolnienia.", "danger")
        return redirect(url_for("index", tab="sad-akta"))

    try:
        old_role = get_justice_employee_role_label(target)
        remove_justice_employee_role(target)

        mail_body = (
            f"Szanowny/a {target.full_name()},\n\n"
            f"Prezes Sądu zwolnił Cię z frakcji Sądu/Adwokatury.\n\n"
            f"Dotychczasowa funkcja: {old_role}\n"
            f"Powód zwolnienia: {reason}\n\n"
            f"Wiadomość systemowa Sądu CieszynRP."
        )
        db.session.add(MailMessage(
            sender_user_id=user.id,
            recipient_user_id=target.id,
            sender_name=f"Sąd Cieszyn <system@cieszynrp.local>",
            recipient_name=target.full_name(),
            subject="Zwolnienie z Sądu/Adwokatury",
            body=mail_body,
            is_read=False,
            is_system=True,
        ))
        db.session.commit()
        flash(f"Zwolniono {target.full_name()} z Sądu/Adwokatury. Powód został zapisany w wiadomości do pracownika.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zwalniania z akt Sądu dla user_id={employee_id}: {e}")
        flash("Nie udało się zwolnić pracownika z akt.", "danger")

    return redirect(url_for("index", tab="sad-akta"))


@app.route("/praca/policja/wezwij-adwokata", methods=["POST"])
@login_required
def police_call_lawyer(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Adwokata może wezwać tylko funkcjonariusz Policji.", "danger")
        return redirect(url_for("index"))

    location = (request.form.get("location") or "").strip()
    if not location:
        flash("Wpisz miejsce wezwania, np. Komisariat.", "danger")
        return redirect(url_for("index", tab="praca-wezwij-adwokata"))

    active_lawyers_now = get_active_lawyers()
    if not active_lawyers_now:
        flash("Nie ma aktualnie aktywnych adwokatów na służbie.", "warning")
        return redirect(url_for("index", tab="praca-wezwij-adwokata"))

    try:
        call = LawyerCall(
            location=location[:160],
            status="pending",
            requested_by_user_id=user.id,
            requested_by_name=user.full_name(),
            requested_by_login=user.login,
            requested_by_rank=get_police_rank(user),
            created_at=utc_now(),
        )
        db.session.add(call)
        db.session.commit()
        flash(f"Wezwanie adwokata wysłane. Aktywni adwokaci zobaczą miejsce: {location[:160]}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd tworzenia wezwania adwokata: {e}")
        flash("Nie udało się wysłać wezwania adwokata.", "danger")

    return redirect(url_for("index", tab="praca-wezwij-adwokata"))


@app.route("/praca/adwokat/wezwanie/<int:call_id>/przyjmij", methods=["POST"])
@login_required
def lawyer_accept_call(user, call_id: int):
    if not user_can_receive_lawyer_calls(user):
        flash("Wezwania może przyjmować tylko Adwokat. Sędzia nie ma dostępu do wezwań adwokackich.", "danger")
        return redirect(url_for("index"))

    call = db.session.get(LawyerCall, call_id)
    if not call or call.status != "pending":
        flash("To wezwanie nie jest już aktywne.", "warning")
        return redirect(url_for("index", tab="praca-adwokat-wezwania"))

    try:
        call.status = "accepted"
        call.accepted_by_user_id = user.id
        call.accepted_by_name = user.full_name()
        call.accepted_by_login = user.login
        call.accepted_at = utc_now()
        db.session.commit()
        flash(f"Przyjęto wezwanie do miejsca: {call.location}. Wezwanie zniknęło z listy aktywnych.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przyjmowania wezwania adwokata #{call_id}: {e}")
        flash("Nie udało się przyjąć wezwania.", "danger")

    return redirect(url_for("index", tab="praca-adwokat-wezwania"))



@app.route("/praca/policja/mandat/dodaj", methods=["POST"])
@login_required
def police_issue_mandate(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Mandaty mogą wystawiać tylko funkcjonariusze Policji.", "danger")
        return redirect(url_for("index"))

    pesel = normalize_pesel_query(request.form.get("pesel"))
    amount_raw = (request.form.get("amount") or "").strip()
    reason = (request.form.get("reason") or "").strip()

    if not pesel or len(pesel) != 11:
        flash("Wpisz poprawny numer PESEL osoby karanej.", "danger")
        return redirect(url_for("index", tab="praca-mandat", mandat_pesel=pesel))

    citizen = User.query.filter_by(pesel=pesel).first()
    if not citizen:
        flash("Nie znaleziono obywatela o podanym numerze PESEL.", "danger")
        return redirect(url_for("index", tab="praca-mandat", mandat_pesel=pesel))

    try:
        amount = int(amount_raw)
    except Exception:
        amount = 0

    if amount <= 0:
        flash("Kwota mandatu musi być większa od 0 PLN.", "danger")
        return redirect(url_for("index", tab="praca-mandat", mandat_pesel=pesel))

    if not reason:
        flash("Podaj powód mandatu.", "danger")
        return redirect(url_for("index", tab="praca-mandat", mandat_pesel=pesel))

    officer_rank = get_police_rank(user)
    try:
        mandate = PoliceMandate(
            citizen_user_id=citizen.id,
            citizen_name=citizen.full_name(),
            citizen_login=citizen.login,
            citizen_pesel=citizen.pesel,
            officer_user_id=user.id,
            officer_name=user.full_name(),
            officer_login=user.login,
            officer_rank=officer_rank,
            amount=amount,
            reason=reason,
        )
        db.session.add(mandate)
        db.session.flush()

        citizen.saldo = int(citizen.saldo or 0) - amount

        tx = Transaction(
            from_user_id=citizen.id,
            to_user_id=0,
            from_account=citizen.nr_konta or "BRAK",
            to_account="KPP-CIESZYN",
            sender_name=citizen.full_name(),
            recipient_name="Komisariat Policji w Cieszynie",
            title=f"Mandat KPP #{mandate.id}",
            message=reason,
            amount=amount,
        )
        db.session.add(tx)

        mail_body = (
            f"Szanowny/a {citizen.full_name()},\n\n"
            f"Komisariat Policji w Cieszynie wystawił mandat.\n\n"
            f"Numer mandatu: #{mandate.id}\n"
            f"Data i godzina: {mandate.created_at.strftime('%Y-%m-%d %H:%M') if mandate.created_at else utc_now().strftime('%Y-%m-%d %H:%M')}\n"
            f"Funkcjonariusz: {user.full_name()} ({officer_rank})\n"
            f"Kwota: {amount} PLN\n"
            f"Powód: {reason}\n\n"
            f"Kwota została pobrana z Twojego konta bankowego na konto Komisariatu. "
            f"Saldo może zejść poniżej 0 PLN.\n\n"
            f"KPP Cieszyn"
        )
        db.session.add(MailMessage(
            sender_user_id=user.id,
            recipient_user_id=citizen.id,
            sender_name=f"KPP Cieszyn <{POLICE_COMPANY_GMAIL}>",
            recipient_name=citizen.full_name(),
            subject=f"Mandat KPP Cieszyn #{mandate.id}",
            body=mail_body,
            is_read=False,
            is_system=False,
        ))

        db.session.commit()
        send_discord_dm(
            citizen.discord_id,
            "Mandat KPP Cieszyn",
            f"Otrzymałeś mandat w systemie CieszynRP.\nKwota: {amount} PLN\nPowód: {reason}",
            16776960,
        )
        flash(f"Mandat #{mandate.id} wystawiony. Pobrano {amount} PLN od {citizen.full_name()} i zapisano wpis w kartotece.", "success")
        return redirect(url_for("index", tab="praca-kartoteka", kartoteka_pesel=pesel))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wystawiania mandatu dla PESEL {pesel}: {e}")
        flash("Nie udało się wystawić mandatu.", "danger")
        return redirect(url_for("index", tab="praca-mandat", mandat_pesel=pesel))



@app.route("/praca/policja/zarzut/dodaj", methods=["POST"])
@login_required
def police_issue_charge(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Zarzuty mogą wystawiać tylko funkcjonariusze Policji.", "danger")
        return redirect(url_for("index"))

    pesel = normalize_pesel_query(request.form.get("pesel"))
    detention_months_raw = (request.form.get("detention_months") or request.form.get("detention_time") or "").strip()
    fine_raw = (request.form.get("fine_amount") or "0").strip()
    reason = (request.form.get("reason") or "").strip()
    selected_confiscations = request.form.getlist("confiscations")

    if not pesel or len(pesel) != 11:
        flash("Wpisz poprawny numer PESEL osoby zatrzymanej.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    citizen = User.query.filter_by(pesel=pesel).first()
    if not citizen:
        flash("Nie znaleziono obywatela o podanym numerze PESEL.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    try:
        detention_months = int(detention_months_raw)
    except Exception:
        detention_months = 0

    if detention_months <= 0:
        flash("Podaj czas pobytu w miesiącach. Wartość musi być większa od 0.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    try:
        fine_amount = int(fine_raw)
    except Exception:
        fine_amount = -1

    if fine_amount < 0:
        flash("Kara grzywny nie może być ujemna. Wpisz 0, jeśli środki nie mają być pobrane.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    if not reason:
        flash("Podaj powód zatrzymania.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    if len(selected_confiscations) > 15:
        flash("Możesz skonfiskować maksymalnie 15 pozycji jednocześnie.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))

    officer_rank = get_police_rank(user)
    detention_time = f"{detention_months} mies."
    try:
        confiscated_items = apply_confiscations(citizen, selected_confiscations)

        charge = PoliceCharge(
            citizen_user_id=citizen.id,
            citizen_name=citizen.full_name(),
            citizen_login=citizen.login,
            citizen_pesel=citizen.pesel,
            officer_user_id=user.id,
            officer_name=user.full_name(),
            officer_login=user.login,
            officer_rank=officer_rank,
            detention_time=detention_time,
            fine_amount=fine_amount,
            reason=reason,
            confiscations=json.dumps(confiscated_items, ensure_ascii=False),
        )
        db.session.add(charge)
        db.session.flush()

        if fine_amount > 0:
            citizen.saldo = int(citizen.saldo or 0) - fine_amount
            db.session.add(Transaction(
                from_user_id=citizen.id,
                to_user_id=0,
                from_account=citizen.nr_konta or "BRAK",
                to_account="KPP-CIESZYN",
                sender_name=citizen.full_name(),
                recipient_name="Komisariat Policji w Cieszynie",
                title=f"Grzywna KPP #{charge.id}",
                message=reason,
                amount=fine_amount,
            ))

            mail_body = (
                f"Szanowny/a {citizen.full_name()},\n\n"
                f"Komisariat Policji w Cieszynie wystawił zarzut oraz karę grzywny.\n\n"
                f"Numer wpisu: #{charge.id}\n"
                f"Data i godzina: {charge.created_at.strftime('%Y-%m-%d %H:%M') if charge.created_at else utc_now().strftime('%Y-%m-%d %H:%M')}\n"
                f"Funkcjonariusz: {user.full_name()} ({officer_rank})\n"
                f"Czas pobytu: {detention_time}\n"
                f"Kara grzywny: {fine_amount} PLN\n"
                f"Konfiskata: {format_confiscations(charge.confiscations)}\n"
                f"Powód zatrzymania: {reason}\n\n"
                f"Kwota została pobrana z Twojego konta bankowego na konto Komisariatu. "
                f"Saldo może zejść poniżej 0 PLN.\n\n"
                f"KPP Cieszyn"
            )
            db.session.add(MailMessage(
                sender_user_id=user.id,
                recipient_user_id=citizen.id,
                sender_name=f"KPP Cieszyn <{POLICE_COMPANY_GMAIL}>",
                recipient_name=citizen.full_name(),
                subject=f"Zarzut i grzywna KPP Cieszyn #{charge.id}",
                body=mail_body,
                is_read=False,
                is_system=False,
            ))

        db.session.commit()

        if fine_amount > 0:
            send_discord_dm(
                citizen.discord_id,
                "Zarzut KPP Cieszyn",
                f"W systemie CieszynRP zapisano zarzut i karę grzywny.\nKwota: {fine_amount} PLN\nPowód: {reason}",
                16776960,
            )
            flash(f"Zarzut #{charge.id} zapisany. Pobrano grzywnę {fine_amount} PLN od {citizen.full_name()} i wysłano maila.", "success")
        else:
            flash(f"Zarzut #{charge.id} zapisany bez pobierania środków, ponieważ kara grzywny wynosi 0 PLN.", "success")
        return redirect(url_for("index", tab="praca-kartoteka", kartoteka_pesel=pesel))
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wystawiania zarzutu dla PESEL {pesel}: {e}")
        flash("Nie udało się wystawić zarzutu.", "danger")
        return redirect(url_for("index", tab="praca-zarzut", zarzut_pesel=pesel))


@app.route("/frakcja/policja/raporty/nowy", methods=["POST"])
@login_required
def police_create_report(user):
    if not (is_police_job(user.praca) or is_police_job(user.praca_2)):
        flash("Raporty służbowe mogą pisać tylko funkcjonariusze Policji.", "danger")
        return redirect(url_for("index"))

    title = (request.form.get("title") or "Raport służbowy").strip()
    body = (request.form.get("body") or "").strip()
    if len(title) > 160:
        title = title[:160]
    if not body:
        flash("Treść raportu nie może być pusta.", "danger")
        return redirect(url_for("index", tab="raport-sluzbowy"))

    try:
        report = PoliceReport(
            author_user_id=user.id,
            author_name=user.full_name(),
            author_login=user.login,
            author_rank=get_police_rank(user),
            title=title or "Raport służbowy",
            body=body,
            created_at=utc_now(),
        )
        db.session.add(report)
        db.session.commit()
        flash("Raport służbowy został zapisany i będzie widoczny dla Komendanta przez 24 godziny.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zapisu raportu Policji: {e}")
        flash("Nie udało się zapisać raportu służbowego.", "danger")

    return redirect(url_for("index", tab="raport-sluzbowy"))


@app.route("/frakcja/policja/raporty/<int:report_id>/discord", methods=["POST"])
@login_required
def police_send_report_discord(user, report_id: int):
    if not is_police_commander(user):
        flash("Brak uprawnień do wysyłania raportów na Discord.", "danger")
        return redirect(url_for("index"))

    cleanup_expired_police_reports()
    report = db.session.get(PoliceReport, report_id)
    if not report:
        flash("Raport nie istnieje albo został automatycznie usunięty po 24 godzinach.", "warning")
        return redirect(url_for("index", tab="frakcja-raporty"))

    sent = send_police_report_to_discord(report, user)
    if sent:
        try:
            report.sent_to_discord_at = utc_now()
            report.sent_by_user_id = user.id
            report.sent_by_name = user.full_name()
            db.session.commit()
            flash(f"Raport wysłano przez bota na kanał Discord <#{POLICE_REPORT_CHANNEL_ID}>.", "success")
        except Exception as e:
            db.session.rollback()
            logger.warning(f"Raport wysłany, ale nie udało się zapisać statusu wysyłki: {e}")
            flash(f"Raport wysłano na Discord, ale nie udało się zapisać statusu w bazie.", "warning")
    else:
        flash("Nie udało się wysłać raportu przez bota. Sprawdź BOT_API_URL i endpoint bota.", "danger")

    return redirect(url_for("index", tab="frakcja-raporty"))

@app.route("/proof/show", methods=["POST"])


@login_required
def show_proof(user):
    now = utc_now()
    back_url = request.referrer or url_for("index", tab="dowod")
    if user.last_proof_at and now - user.last_proof_at < timedelta(minutes=3):
        flash("Dowód można wysłać raz na 3 minuty.", "warning")
        return redirect(back_url)

    try:
        send_proof_to_channel(user, decided_by=user.full_name())
        user.last_proof_at = now
        db.session.commit()
        flash("Dowód wysłany na kanał zarządu.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłki dowodu: {e}")
        flash("Nie udało się wysłać dowodu.", "danger")
    return redirect(back_url)

@app.route("/driving-license/show", methods=["POST"])
@login_required
def show_driving_license(user):
    now = utc_now()
    back_url = request.referrer or url_for("index", tab="urzad-prawo-jazdy")
    if not get_user_license_categories(user):
        flash("Najpierw zdobądź choć jedną kategorię prawa jazdy.", "warning")
        return redirect(back_url)
    if user.last_driving_license_at and now - user.last_driving_license_at < timedelta(minutes=3):
        flash("Prawo jazdy można wysłać raz na 3 minuty.", "warning")
        return redirect(back_url)

    try:
        send_driving_license_to_channel(user, decided_by=user.full_name())
        user.last_driving_license_at = now
        db.session.commit()
        flash("Prawo jazdy wysłane.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd wysyłki prawa jazdy: {e}")
        flash("Nie udało się wysłać prawa jazdy.", "danger")
    return redirect(back_url)

@app.route("/application-status/toggle", methods=["POST"])
def toggle_application_status():
    department = (request.form.get("department") or "").strip().upper()
    password = request.form.get("password") or ""

    if password != ADMIN_TOKEN:
        return {"success": False, "message": "Nieprawidłowe hasło."}, 403

    if department not in APPLICATION_STATUS_DEPARTMENTS:
        return {"success": False, "message": "Nieznany status."}, 400

    row = ApplicationStatus.query.filter_by(department=department).first()
    if not row:
        row = ApplicationStatus(department=department, status="OTWARTE")
        db.session.add(row)
        db.session.flush()

    current = (row.status or "OTWARTE").upper()
    row.status = "ZAMKNIĘTE" if current == "OTWARTE" else "OTWARTE"

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd przełączania statusu {department}: {e}")
        return {"success": False, "message": "Nie udało się zapisać statusu."}, 500

    return {"success": True, "department": department, "status": row.status}

# -----------------------------------------------------------------------------
# KONTROLERY ZARZĄDU / ADMINISTRACJI
# -----------------------------------------------------------------------------
@app.route("/admin", methods=["GET"])
def admin():
    if session.get("admin_logged"): 
        return redirect(url_for("admin_dashboard"))
    return render_template("index.html", view="admin_login", user=EMPTY_USER, gender_photo_filename=get_gender_photo_filename)

@app.route("/admin/login", methods=["POST"])
def admin_login():
    discord_id = (request.form.get("discord_id") or "").strip()
    if discord_id in ADMIN_DISCORD_IDS and request.form.get("kod") == ADMIN_TOKEN:
        session["admin_logged"] = True
        session["admin_discord_id"] = discord_id
        session["admin_name"] = "Zarządca"
        logger.info(f"Zalogowano do panelu admina (Discord ID: {discord_id})")
        return redirect(url_for("admin_dashboard"))
        
    flash("Odmowa dostępu. Błędny klucz lub brak autoryzacji w systemie.", "danger")
    return redirect(url_for("admin"))

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged", None)
    session.pop("admin_discord_id", None)
    session.pop("admin_name", None)
    return redirect(url_for("admin"))

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    cleanup_expired_document_archive()
    search_login = request.args.get("q", "").strip()
    edit_user = User.query.filter_by(login=search_login).first() if search_login else None
    oczekujacy = User.query.filter_by(status="pending").all()
    
    # POPRAWKA NR 5: Łączymy DocumentArchive z User, aby pobrać pełne dane konta do podglądu przez żółte oko
    archiwum = db.session.query(DocumentArchive, User).join(User, DocumentArchive.user_id == User.id).order_by(DocumentArchive.decided_at.desc()).limit(100).all()
    
    return render_template(
        "index.html", view="admin_dashboard", user=EMPTY_USER, 
        oczekujacy=oczekujacy, archiwum=archiwum, edit_user=edit_user, 
        lista_prac=list(ZAROBKI_PRACA.keys()), gender_photo_filename=get_gender_photo_filename,
        item_catalog=ITEM_CATALOG,
        edit_inventory_state=build_inventory_state(edit_user.inventory_json) if edit_user else [],
        usable_item_keys=USABLE_ITEMS,
        driving_license_archive=[serialize_driving_exam(exam) for exam in DrivingLicenseExam.query.filter(
            DrivingLicenseExam.status.in_(["approved", "rejected"])
        ).order_by(DrivingLicenseExam.reviewed_at.desc().nullslast(), DrivingLicenseExam.created_at.desc()).limit(100).all()],
        driving_license_queue=[serialize_driving_exam(exam) for exam in DrivingLicenseExam.query.filter_by(status="pending_review").order_by(DrivingLicenseExam.created_at.asc()).all()]
    )

@app.route("/admin/search_user", methods=["POST"])
@admin_required
def admin_search_user():
    q = (request.form.get("szukany_login") or "").strip()
    return redirect(url_for("admin_dashboard", q=q))

@app.route("/admin/update_user", methods=["POST"])
@admin_required
def admin_update_user():
    target_login = request.form.get("target_login")
    user = User.query.filter_by(login=target_login).first()
    
    if user:
        try:
            login_value = (request.form.get("login") or "").strip()
            if login_value and login_value != user.login:
                duplicate_login = User.query.filter(User.login == login_value, User.id != user.id).first()
                if duplicate_login:
                    flash("Taki login jest już zajęty.", "danger")
                    return redirect(url_for("admin_dashboard", q=user.login))
                user.login = login_value

            if request.form.get("haslo"):
                user.haslo = generate_password_hash(request.form.get("haslo"))

            for field in ("imie", "nazwisko", "plec", "data_urodzenia", "narodowosc"):
                value = (request.form.get(field) or "").strip()
                if value:
                    if field == "nick_roblox":
                        duplicate_nick = User.query.filter(
                            db.func.lower(User.nick_roblox) == value.lower(),
                            User.id != user.id
                        ).first()
                        if duplicate_nick:
                            flash("Taki nick Roblox jest już zajęty.", "danger")
                            return redirect(url_for("admin_dashboard", q=user.login))
                    setattr(user, field, value)

            wzrost = (request.form.get("wzrost") or "").strip()
            if wzrost:
                user.wzrost = int(wzrost)

            nr_konta = (request.form.get("nr_konta") or "").strip()
            if nr_konta:
                if len(nr_konta) != 6 or not nr_konta.isdigit():
                    flash("Numer konta musi mieć dokładnie 6 cyfr.", "danger")
                    return redirect(url_for("admin_dashboard", q=user.login))
                duplicate_nr = User.query.filter(User.nr_konta == nr_konta, User.id != user.id).first()
                if duplicate_nr:
                    flash("Taki numer konta jest już zajęty.", "danger")
                    return redirect(url_for("admin_dashboard", q=user.login))
                user.nr_konta = nr_konta

            gmail = (request.form.get("gmail") or "").strip().lower()
            if gmail:
                duplicate_gmail = User.query.filter(User.gmail == gmail, User.id != user.id).first()
                if duplicate_gmail:
                    flash("Taki e-mail jest już zajęty.", "danger")
                    return redirect(url_for("admin_dashboard", q=user.login))
                user.gmail = gmail

            if request.form.get("darkweb_nick"):
                darkweb_requested = sanitize_custom_label(request.form.get("darkweb_nick") or "")
                user.darkweb_nick = generate_unique_darkweb_nick(darkweb_requested)
            if request.form.get("twitter_handle"):
                twitter_requested = sanitize_custom_label(request.form.get("twitter_handle") or "")
                duplicate = User.query.filter(User.twitter_handle == twitter_requested, User.id != user.id).first()
                if duplicate:
                    flash("Taki pseudonim Twitter jest już zajęty.", "danger")
                    return redirect(url_for("admin_dashboard", q=user.login))
                user.twitter_handle = twitter_requested
            if request.form.get("praca"): user.praca = request.form.get("praca")
            if request.form.get("praca_2"): user.praca_2 = request.form.get("praca_2")
            if request.form.get("saldo"): user.saldo = int(request.form.get("saldo"))
            if request.form.get("status"): user.status = request.form.get("status")
            
            db.session.commit()
            logger.info(f"Admin nadpisał dane użytkownika: {user.login}")
            flash(f"Konto {user.login} zaktualizowane poprawnie.", "success")
        except Exception as e:
            db.session.rollback()
            flash("Błąd modyfikacji.", "danger")
            logger.error(f"Błąd przy aktualizacji konta {target_login}: {e}")
            
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/give_item", methods=["POST"])
@admin_required
def admin_give_item():
    target_login = (request.form.get("target_login") or "").strip()
    item_key = (request.form.get("item_key") or "").strip()
    quantity = max(1, int(request.form.get("quantity") or 1))

    user = User.query.filter_by(login=target_login).first()
    if not user:
        flash("Nie znaleziono obywatela.", "danger")
        return redirect(url_for("admin_dashboard"))

    if item_key not in ITEM_CATALOG:
        flash("Nieznany przedmiot.", "danger")
        return redirect(url_for("admin_dashboard", q=user.login))

    slots = load_inventory_slots(user.inventory_json)
    added = add_item_to_inventory_slots(slots, item_key, quantity=quantity)
    if added <= 0:
        flash("Ekwipunek jest pełny.", "danger")
        return redirect(url_for("admin_dashboard", q=user.login))

    try:
        user.inventory_json = dump_inventory_slots(slots)
        item_name = inventory_label(item_key)
        db.session.add(MailMessage(
            sender_user_id=None,
            recipient_user_id=user.id,
            sender_name="Zarząd",
            recipient_name=user.full_name(),
            subject="Nowy przedmiot w ekwipunku",
            body=f"Otrzymano przedmiot: {item_name}. Liczba dodanych sztuk: {added}.",
            is_read=False,
            is_system=True,
        ))
        db.session.commit()
        send_discord_dm(user.discord_id, "Nowy przedmiot", f"Zarząd dodał do Twojego ekwipunku: {item_name} x{added}.", 3066993)
        flash(f"Dodano przedmiot: {item_name} x{added}.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd dodawania przedmiotu przez admina dla {user.login}: {e}")
        flash("Nie udało się dodać przedmiotu.", "danger")

    return redirect(url_for("admin_dashboard", q=user.login))

@app.route("/admin/decision/<int:user_id>", methods=["POST"])
@admin_required
def admin_decision(user_id: int):
    user = db.session.get(User, user_id)
    if not user: 
        return redirect(url_for("admin_dashboard"))
        
    action = request.form.get("akcja")
    admin_name = session.get("admin_name", "Zarząd")
    admin_discord = session.get("admin_discord_id", "Unknown")

    try:
        if action == "akceptuj":
            user.status = "approved"
            entry = DocumentArchive(
                user_id=user.id, imie=user.imie, nazwisko=user.nazwisko, login=user.login,
                decision="approved", reason=None, decided_by_name=admin_name, 
                decided_by_discord_id=admin_discord, decided_at=utc_now()
            )
            db.session.add(entry)
            create_system_mail(user, "Witaj w CieszynRP!", f"Szanowny Obywatelu,\n\nZ radością witamy Cię w naszym mieście! Twój wniosek o dowód osobisty został rozpatrzony pozytywnie.\n\nTwój numer konta: {user.nr_konta}\nTwój adres e-mail: {user.gmail}\n\nPrezydent Miasta Cieszyn")
            flash("Zaakceptowano wniosek.", "success")
            
        elif action == "odrzuc":
            user.status = "rejected"
            user.odrzucenie_powod = request.form.get("powod")
            entry = DocumentArchive(
                user_id=user.id, imie=user.imie, nazwisko=user.nazwisko, login=user.login,
                decision="rejected", reason=user.odrzucenie_powod, decided_by_name=admin_name, 
                decided_by_discord_id=admin_discord, decided_at=utc_now()
            )
            db.session.add(entry)
            flash("Odrzucono wniosek.", "success")
            
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd zatwierdzania podania {user.id}: {e}")
        flash("Napotkano błąd bazy danych przy archiwizacji decyzji.", "danger")
        
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/send_proof/<int:user_id>", methods=["POST"])
@admin_required
def admin_send_proof(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return redirect(url_for("admin_dashboard"))
    back_url = request.referrer or url_for("admin_dashboard", q=user.login)
    try:
        send_proof_to_channel(user, decided_by=session.get("admin_name", "Zarząd"))
        flash("Dowód wysłany na kanał zarządu.", "success")
    except Exception as e:
        logger.error(f"Błąd wysyłki dowodu przez admina: {e}")
        flash("Nie udało się wysłać dowodu.", "danger")
    return redirect(back_url)

@app.route("/admin/delete_document/<int:user_id>", methods=["POST"])
@admin_required
def admin_delete_document(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return redirect(url_for("admin_dashboard"))

    try:
        user.status = "revoked"
        user.document_revoked = True
        user.document_revoked_at = utc_now()
        entry = DocumentArchive(
            user_id=user.id,
            imie=user.imie,
            nazwisko=user.nazwisko,
            login=user.login,
            decision="deleted",
            reason="Dowód usunięty przez zarząd",
            decided_by_name=session.get("admin_name", "Zarząd"),
            decided_by_discord_id=session.get("admin_discord_id", "Unknown"),
            decided_at=utc_now(),
        )
        db.session.add(entry)
        db.session.commit()
        flash("Dowód został usunięty.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Błąd usuwania dowodu {user_id}: {e}")
        flash("Nie udało się usunąć dowodu.", "danger")
    return redirect(url_for("admin_dashboard", q=user.login))

def bootstrap_database():
    with app.app_context():
        ensure_schema()
        logger.info("Baza danych zsynchronizowana poprawnie.")

bootstrap_database()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
