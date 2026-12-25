from functools import lru_cache
import os
import re
import json
import unicodedata
import requests
from datetime import datetime
from src.config import HEADERS, SEARCH_URL, STATE_FILE
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_MONTH_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("jan", "gen"),                    # 1
    ("feb", "fev"),                    # 2
    ("mar", "mär"),                    # 3
    ("apr", "abr", "avr"),             # 4
    ("may", "mag", "mai"),             # 5
    ("jun", "giu", "jui"),             # 6
    ("jul", "lug"),                    # 7
    ("aug", "ago", "aoû"),             # 8
    ("sep", "set"),                    # 9
    ("oct", "ott", "out", "okt"),      # 10
    ("nov",),                          # 11
    ("dec", "dic", "dez", "des", "déc"),  # 12
)


def parse_month_name(name: str) -> int | None:
    """Parses a localized month name or abbreviation (IT/PT/NO/FR/DE/ES/EN) into 1..12."""
    token = unicodedata.normalize("NFKC", str(name or "")).strip().rstrip(".").lower()
    if len(token) < 3:
        return None
    for idx, prefixes in enumerate(_MONTH_PREFIXES, start=1):
        if any(token.startswith(p) for p in prefixes):
            return idx
    return None


_BUNDLE_KEYWORDS_RE = re.compile(
    r"\b(?:"
    r"abbonamento|abonnement|abonemang|prenumeration|tilaus|assinatura|suscripci[oó]n|"
    r"cofanetto|coffret|sammelschuber|schuber|pacote|pakket|bundle|pack|kit|combo|"
    r"gift\s+box|box\s*set|collector(?:'s)?\s+box|lote|blister|"
    r"collezione\s+completa|cole[cç][aã]o\s+completa|collection\s+compl[eè]te|lot\s+de"
    r")\b",
    re.IGNORECASE,
)
_MULTI_ISSUE_RANGE_RE = re.compile(
    r"\b(?:vol\.|vols\.|volumes?|n\.|nr\.|tomes?|bd\.)\s*\d+\s*(?:,|e|y|et|und|and|al|ao|a|\+|&|-)\s*\d+\b",
    re.IGNORECASE,
)
_ISSUE_WITH_GADGET_RE = re.compile(r"\b\d+\s+(?:con|com|\+)\s+", re.IGNORECASE)


def is_bundle_or_gadget(title: str) -> bool:
    """Returns True for multi-issue packs, kits, subscriptions, or gadget bundles across countries."""
    if not title:
        return False
    if _BUNDLE_KEYWORDS_RE.search(title) or _MULTI_ISSUE_RANGE_RE.search(title):
        return True
    if not re.search(r"\bvariant\b", title, re.IGNORECASE) and _ISSUE_WITH_GADGET_RE.search(title):
        return True
    return False

_session = None

def get_session():
    """Returns a shared HTTP requests session with retries."""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(HEADERS)
        
        # Configure retries
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )
        adapter = HTTPAdapter(max_retries=retry)
        _session.mount("http://", adapter)
        _session.mount("https://", adapter)
        
        try:
            _session.get(SEARCH_URL, timeout=15)
        except requests.RequestException:
            pass
    return _session

def load_state():
    """Loads the state dictionary from the state JSON file."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "rb") as f:
                return json.loads(f.read())
        except Exception:
            pass
    return {}

def save_state(state):
    """Saves the state dictionary to the state JSON file."""
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def format_price_fr(prix_str: str | None) -> str | None:
    """Standardizes the price format in French (e.g., '4,9 €' -> '4,90 €')."""
    if not prix_str:
        return None
    prix_str = prix_str.strip()
    clean_str = re.sub(r'(?i)\s*e?ur\s*$', '', prix_str)
    clean_str = re.sub(r'\s*€\s*$', '', clean_str).strip()
    
    m = re.search(r'(\d+)[,.](\d+)', clean_str)
    if m:
        euros = m.group(1)
        dec = m.group(2)
        if len(dec) == 1:
            dec += "0"
        elif len(dec) > 2:
            dec = dec[:2]
        return f"{euros},{dec} €"
    
    if re.match(r'^\d+$', clean_str):
        return f"{clean_str} €"
        
    return prix_str

def parse_date_fr(s):
    """DD/MM/YYYY or YYYY-MM-DD -> date object, or None if invalid."""
    if not s:
        return None
    s = str(s).strip()
    try:
        if "-" in s:
            y, m, d = s.split("-")
            return datetime(int(y), int(m), int(d)).date()
        elif "." in s:
            d, m, y = s.split(".")
            return datetime(int(y), int(m), int(d)).date()
        else:
            d, m, y = s.split("/")
            return datetime(int(y), int(m), int(d)).date()
    except (ValueError, AttributeError):
        return None

def truncate_summary(text: str, max_len: int = 400) -> str:
    """Cleanly truncates the summary to avoid cutting a word in half."""
    if not text or len(text) <= max_len:
        return text or ""
    truncated = text[:max_len]
    last_space = truncated.rfind(' ')
    if last_space > 0:
        truncated = truncated[:last_space]
    return truncated.strip() + "…"

def _query_inducks_issue(issue_code: str, select_col: str = "fullyindexed") -> list | None:
    """Queries inducks_issue by normalized issuecode, falling back to the first part of double issues."""
    if not issue_code:
        return None
    try:
        from src.db import query_db
        clean_code = issue_code.replace(" ", "").lower()
        order = " ORDER BY fullyindexed DESC" if select_col == "fullyindexed" else " LIMIT 1"
        sql = f"SELECT {select_col} FROM inducks_issue WHERE LOWER(REPLACE(issuecode, ' ', '')) IN (?, ?, ?){order}"
        res = query_db(sql, (clean_code, f"{clean_code}a", f"{clean_code}1"))
        if res:
            return res
        if '-' in clean_code:
            first_part = clean_code.split('-')[0]
            res = query_db(sql, (first_part, f"{first_part}a", f"{first_part}1"))
            if res:
                return res
    except Exception as e:
        print(f"  [warn] Failed to query DB for {issue_code}: {e}")
    return None


@lru_cache(maxsize=2048)
def is_fully_indexed_in_inducks(issue_code: str) -> bool:
    """Check if an issue is fully indexed in Inducks."""
    res = _query_inducks_issue(issue_code, "fullyindexed")
    return bool(res and res[0][0] == 'Y')

def cover_filename(issue_code: str, country: str) -> str:
    """Name of an issue's cover in covers/, without extension: 'it_pm_0557a_001'.
    Spacing does not matter ('PM 557', 'PM  557' and 'DBIG223' / 'DBIG 223'
    name the same file), so a code respaced as Inducks spaces it keeps its cover."""
    if "/" in issue_code:
        prefix, rest = issue_code.split("/", 1)
        if prefix.strip().lower() == country.strip().lower():
            issue_code = rest
    if issue_code.lower().startswith(f"{country.strip().lower()}_"):
        issue_code = issue_code[len(country.strip()) + 1:]
    m = re.match(r'^([a-zA-Z]+)(?:[\s_]+(.*)|(\d+[A-Za-z]?))$', issue_code)
    if m:
        pub_code = m.group(1).lower()
        number = re.sub(r'[^a-zA-Z0-9]', '_', m.group(2) if m.group(2) is not None else m.group(3)).lower()
        safe_code = number.zfill(4) if pub_code == country else f"{pub_code}_{number.zfill(4)}"
    else:
        safe_code = re.sub(r'[^a-zA-Z0-9]', '_', issue_code).lower()
    return f"{country}_{safe_code}a_001"


@lru_cache(maxsize=2048)
def does_issue_exist_in_inducks(issue_code: str) -> bool:
    """Check if an issue exists in Inducks."""
    return bool(_query_inducks_issue(issue_code, "1"))


@lru_cache(maxsize=256)
def fetch_image_bytes(url: str, timeout: int = 15) -> tuple[bytes, str] | None:
    """Downloads an image once per process and caches (bytes, content_type)."""
    if not url:
        return None
    try:
        r = get_session().get(url, timeout=timeout)
        if not r.ok:
            return None
        ct = r.headers.get("content-type", "")
        if ct and not ct.startswith("image/"):
            return None
        return r.content, ct or "image/jpeg"
    except Exception:
        return None
