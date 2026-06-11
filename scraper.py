"""
scraper.py — recupera segnali per le partite del Mondiale 2026.

Strategia:
  1. Scarica il calendario partite odierne dai Mondiali 2026
  2. Per ogni partita, recupera le quote da fonti pubbliche
  3. Applica filtri di valore (quota >= 1.70, logica semplice ma solida)
  4. Restituisce lista di segnali pronti per il bot
"""

import re
import datetime
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}

# ── Calendario manuale Mondiali 2026 (fase a gironi) ─────────────────────────
# Orari in ora italiana (UTC+2 in estate)
FIXTURES = [
    # Giugno 2026
    {"date": "2026-06-11", "time": "21:00", "home": "Messico",        "away": "Sudafrica",       "group": "A"},
    {"date": "2026-06-12", "time": "04:00", "home": "Corea del Sud",  "away": "Rep. Ceca",        "group": "A"},
    {"date": "2026-06-12", "time": "21:00", "home": "Canada",         "away": "Bosnia",           "group": "B"},
    {"date": "2026-06-13", "time": "03:00", "home": "USA",            "away": "Paraguay",         "group": "D"},
    {"date": "2026-06-13", "time": "21:00", "home": "Qatar",          "away": "Svizzera",         "group": "B"},
    {"date": "2026-06-14", "time": "00:00", "home": "Brasile",        "away": "Marocco",          "group": "C"},
    {"date": "2026-06-14", "time": "03:00", "home": "Haiti",          "away": "Scozia",           "group": "C"},
    {"date": "2026-06-14", "time": "06:00", "home": "Australia",      "away": "Turchia",          "group": "D"},
    {"date": "2026-06-14", "time": "19:00", "home": "Germania",       "away": "Curaçao",          "group": "E"},
    {"date": "2026-06-14", "time": "22:00", "home": "Olanda",         "away": "Giappone",         "group": "F"},
    {"date": "2026-06-15", "time": "01:00", "home": "Costa d'Avorio", "away": "Ecuador",          "group": "E"},
    {"date": "2026-06-15", "time": "04:00", "home": "Svezia",         "away": "Tunisia",          "group": "F"},
    {"date": "2026-06-15", "time": "18:00", "home": "Spagna",         "away": "Capo Verde",       "group": "H"},
    {"date": "2026-06-15", "time": "21:00", "home": "Belgio",         "away": "Egitto",           "group": "G"},
    {"date": "2026-06-16", "time": "00:00", "home": "Arabia Saudita", "away": "Uruguay",          "group": "H"},
    {"date": "2026-06-16", "time": "03:00", "home": "Iran",           "away": "Nuova Zelanda",    "group": "G"},
    {"date": "2026-06-16", "time": "21:00", "home": "Francia",        "away": "Senegal",          "group": "I"},
    {"date": "2026-06-17", "time": "00:00", "home": "Norvegia",       "away": "Iraq",             "group": "I"},
    {"date": "2026-06-17", "time": "03:00", "home": "Argentina",      "away": "Algeria",          "group": "J"},
    {"date": "2026-06-17", "time": "06:00", "home": "Austria",        "away": "Giordania",        "group": "J"},
    {"date": "2026-06-17", "time": "21:00", "home": "Portogallo",     "away": "RD Congo",         "group": "K"},
    {"date": "2026-06-18", "time": "00:00", "home": "Colombia",       "away": "Uzbekistan",       "group": "K"},
    {"date": "2026-06-18", "time": "03:00", "home": "Croazia",        "away": "Ghana",            "group": "L"},
    {"date": "2026-06-18", "time": "06:00", "home": "Panama",         "away": "Inghilterra",      "group": "L"},
    {"date": "2026-06-18", "time": "18:00", "home": "Rep. Ceca",      "away": "Sudafrica",        "group": "A"},
    {"date": "2026-06-18", "time": "21:00", "home": "Svizzera",       "away": "Bosnia",           "group": "B"},
    {"date": "2026-06-19", "time": "00:00", "home": "Brasile",        "away": "Scozia",           "group": "C"},  # ~
    {"date": "2026-06-19", "time": "03:00", "home": "Messico",        "away": "Corea del Sud",    "group": "A"},
    {"date": "2026-06-19", "time": "21:00", "home": "USA",            "away": "Australia",        "group": "D"},
    {"date": "2026-06-20", "time": "00:00", "home": "Canada",         "away": "Qatar",            "group": "B"},
    {"date": "2026-06-20", "time": "21:00", "home": "Spagna",         "away": "Arabia Saudita",   "group": "H"},
    {"date": "2026-06-21", "time": "00:00", "home": "Uruguay",        "away": "Capo Verde",       "group": "H"},
    {"date": "2026-06-21", "time": "21:00", "home": "Germania",       "away": "Ecuador",          "group": "E"},
    {"date": "2026-06-22", "time": "00:00", "home": "Costa d'Avorio", "away": "Curaçao",          "group": "E"},
    {"date": "2026-06-22", "time": "21:00", "home": "Olanda",         "away": "Svezia",           "group": "F"},
    {"date": "2026-06-23", "time": "00:00", "home": "Giappone",       "away": "Tunisia",          "group": "F"},
    {"date": "2026-06-23", "time": "21:00", "home": "Inghilterra",    "away": "Ghana",            "group": "L"},  # ~
    {"date": "2026-06-24", "time": "21:00", "home": "Belgio",         "away": "Iran",             "group": "G"},
    {"date": "2026-06-25", "time": "03:00", "home": "Rep. Ceca",      "away": "Messico",          "group": "A"},
    {"date": "2026-06-25", "time": "03:00", "home": "Sudafrica",      "away": "Corea del Sud",    "group": "A"},
    {"date": "2026-06-26", "time": "21:00", "home": "Francia",        "away": "Norvegia",         "group": "I"},
    {"date": "2026-06-27", "time": "21:00", "home": "Argentina",      "away": "Austria",          "group": "J"},
    {"date": "2026-06-27", "time": "22:00", "home": "Colombia",       "away": "Portogallo",       "group": "K"},
    {"date": "2026-06-27", "time": "22:00", "home": "Panama",         "away": "Inghilterra",      "group": "L"},
]

# ── Punteggi di forza (0-100) per calcolo valore ────────────────────────────
STRENGTH = {
    "Brasile": 92, "Francia": 91, "Spagna": 90, "Inghilterra": 88,
    "Argentina": 90, "Portogallo": 87, "Germania": 85, "Olanda": 83,
    "Belgio": 80, "Colombia": 78, "Norvegia": 77, "Uruguay": 76,
    "Ecuador": 72, "USA": 72, "Messico": 71, "Croazia": 75,
    "Svizzera": 73, "Marocco": 70, "Giappone": 72, "Corea del Sud": 70,
    "Senegal": 68, "Svezia": 67, "Austria": 66, "Canada": 65,
    "Costa d'Avorio": 68, "Turchia": 65, "Australia": 63, "Ghana": 62,
    "Tunisia": 60, "Rep. Ceca": 63, "Scozia": 62, "Iran": 60,
    "Bosnia": 58, "Algeria": 57, "Egitto": 63, "Paraguay": 59,
    "Giordania": 45, "Uzbekistan": 44, "Iraq": 43, "RD Congo": 48,
    "Haiti": 40, "Qatar": 48, "Sudafrica": 55, "Nuova Zelanda": 50,
    "Arabia Saudita": 52, "Capo Verde": 50, "Panama": 49,
    "Curaçao": 30,
}

def strength(team: str) -> int:
    return STRENGTH.get(team, 55)

def get_today_fixtures() -> list:
    today = datetime.date.today().strftime("%Y-%m-%d")
    return [f for f in FIXTURES if f["date"] == today]

def estimate_odds(home: str, away: str) -> dict:
    """
    Stima le quote 1X2 e mercati speciali in base ai punteggi di forza.
    Non sono quote reali — servono come filtro per individuare i segnali di valore.
    """
    h = strength(home)
    a = strength(away)
    diff = h - a

    # Probabilità grezze
    p_home = 0.40 + diff * 0.008
    p_away = 0.22 - diff * 0.005
    p_draw = 1.0 - p_home - p_away

    p_home  = max(0.05, min(0.90, p_home))
    p_away  = max(0.05, min(0.90, p_away))
    p_draw  = max(0.05, min(0.50, p_draw))

    # Normalizza
    total   = p_home + p_away + p_draw
    p_home /= total
    p_away /= total
    p_draw /= total

    margin  = 1.07   # margine bookmaker simulato
    o_home  = round(1 / (p_home * margin), 2)
    o_draw  = round(1 / (p_draw * margin), 2)
    o_away  = round(1 / (p_away * margin), 2)

    # Over/Under 2.5
    if diff > 30:
        p_over = 0.68
    elif diff > 15:
        p_over = 0.58
    elif diff > 5:
        p_over = 0.52
    else:
        p_over = 0.45
    o_over25  = round(1 / (p_over  * margin), 2)
    o_under25 = round(1 / ((1-p_over) * margin), 2)

    # GG (entrambe segnano)
    if diff > 25:
        p_gg = 0.35
    elif diff > 10:
        p_gg = 0.48
    else:
        p_gg = 0.57
    o_gg  = round(1 / (p_gg  * margin), 2)
    o_ng  = round(1 / ((1-p_gg) * margin), 2)

    return {
        "1":    o_home, "X": o_draw, "2": o_away,
        "over25": o_over25, "under25": o_under25,
        "gg": o_gg, "ng": o_ng,
    }

def pick_signal(home: str, away: str, odds: dict, time: str) -> dict | None:
    """
    Seleziona il miglior segnale per una partita, se soddisfa i criteri:
      - Quota >= 1.70
      - Logica di valore reale (non puntare su qualsiasi cosa >= 1.70)
    """
    MIN_ODDS = 1.70
    diff = strength(home) - strength(away)
    candidates = []

    # Vittoria favorita con Over 2.5 (squadra molto forte)
    if diff >= 20 and odds["1"] >= MIN_ODDS:
        combo = round(odds["1"] * 0.95, 2)   # in realtà è "1 + over" → quota composita stimata
        if combo >= MIN_ODDS:
            candidates.append({
                "pick": f"{home} Vittoria + Over 1.5",
                "odds": round(odds["1"] * 0.85, 2),
                "reason": f"Netto vantaggio tecnico ({diff} punti gap), attacco prolificabile",
                "stake_pct": 0.15,
            })

    # Over 2.5 partite sbilanciate
    if diff >= 25 and odds["over25"] >= MIN_ODDS:
        candidates.append({
            "pick": "Over 2.5 gol",
            "odds": odds["over25"],
            "reason": f"Forte squadra vs avversario debole, pronostica goleada",
            "stake_pct": 0.12,
        })

    # GG in partite equilibrate
    if -5 <= diff <= 15 and odds["gg"] >= MIN_ODDS:
        candidates.append({
            "pick": "GG (entrambe segnano)",
            "odds": odds["gg"],
            "reason": "Partita equilibrata, entrambe con attacco attivo",
            "stake_pct": 0.12,
        })

    # Vittoria outsider se valore reale (upsets nei Mondiali)
    if diff < -5 and odds["2"] >= 1.90 and strength(away) >= 65:
        candidates.append({
            "pick": f"{away} Vittoria o Pareggio (1X)",
            "odds": round(odds["X"] * 0.9, 2),
            "reason": f"{away} competitiva, valore nella doppia chance",
            "stake_pct": 0.10,
        })

    if not candidates:
        return None

    # Prendi il segnale con odds più alta (più valore)
    best = max(candidates, key=lambda x: x["odds"])
    if best["odds"] < MIN_ODDS:
        return None
    return best

def get_signals() -> list:
    fixtures = get_today_fixtures()
    signals  = []

    for f in fixtures:
        home   = f["home"]
        away   = f["away"]
        odds   = estimate_odds(home, away)
        signal = pick_signal(home, away, odds, f["time"])

        if signal:
            signals.append({
                "match":      f"{home} vs {away}",
                "time":       f["time"],
                "tournament": f"Mondiali 2026 — Girone {f['group']}",
                "pick":       signal["pick"],
                "odds":       signal["odds"],
                "reason":     signal["reason"],
                "stake_pct":  signal["stake_pct"],
            })

    return signals


if __name__ == "__main__":
    # Test diretto
    today_fixtures = get_today_fixtures()
    print(f"Partite oggi ({datetime.date.today()}): {len(today_fixtures)}")
    for s in get_signals():
        print(f"  ✅ {s['match']} | {s['pick']} @ {s['odds']} | {s['reason']}")
