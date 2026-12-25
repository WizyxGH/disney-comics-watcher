"""
isv_search.py — Publication code and issue lookup for Inducks ISV.

Uses the local inducks.db / Inducks database tables.
Provides canonical series mappings and smart fuzzy lookup for new comic releases.
"""

import re
from collections import Counter
import unicodedata
from src.db import query_db

def _normalize(s: str) -> str:
    """Lowercase, strip accents, collapse whitespace and strip punctuation."""
    if not s:
        return ""
    s = s.lower().strip()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^\w\s]", " ", s)  # punctuation -> space
    s = re.sub(r"\s+", " ", s).strip()
    return s

# Leading articles carry no identity: "The Disney Afternoon Adventures" is the
# series a shop lists as "Disney Afternoon Adventures".
_LEADING_ARTICLES = re.compile(r"^(?:the|il|lo|la|le|les|der|die|das|el|los|las|het)\s+")

def _strip_article(s: str) -> str:
    return _LEADING_ARTICLES.sub("", s)

# Canonical mapping of known recurring publications monitored across countries.
# Keys are normalized (lowercase, unaccented, punctuation-stripped).
CANONICAL_SERIES: dict[str, dict[str, str]] = {
    "it": {
        "topolino holiday celebration": "it/TL",
        "topolino variant": "it/TL",
        "topolino": "it/TL",
        "disney big": "it/DBIG",
        "zio paperone": "it/ZP",
        "i grandi classici disney": "it/GCD",
        "grandi classici disney": "it/GCD",
        "grandi classici": "it/GCD",
        "disney mix speciale": "it/DMIX",
        "disney mix": "it/DMIX",
        "paperinik": "it/PPK",
        "paperino mese": "it/PM",
        "paperino": "it/PM",
        "disney compilation": "it/DHA",
        "disney happy": "it/DHA",
    },
    "de": {
        "micky maus comics": "de/MMC",
        "micky maus magazin": "de/MM",
        "micky maus": "de/MM",
        "lustiges taschenbuch europareise": "de/LTBER",
        "ltb europareise": "de/LTBER",
        "europareise": "de/LTBER",
        "lustiges taschenbuch phantomias collection": "de/LTBPC",
        "ltb phantomias collection": "de/LTBPC",
        "phantomias collection": "de/LTBPC",
        "lustiges taschenbuch ultimate phantomias": "de/LTBUP",
        "ltb ultimate phantomias": "de/LTBUP",
        "ultimate phantomias": "de/LTBUP",
        "lustiges taschenbuch classic edition": "de/LTBCE",
        "ltb classic edition": "de/LTBCE",
        "lustiges taschenbuch crime": "de/LTBCR",
        "ltb crime": "de/LTBCR",
        "lustiges taschenbuch premium plus": "de/LTBPRP",
        "ltb premium plus": "de/LTBPRP",
        "lustiges taschenbuch premium": "de/LTBPR",
        "ltb premium": "de/LTBPR",
        "lustiges taschenbuch abenteuer": "de/LTBAT",
        "ltb abenteuer": "de/LTBAT",
        "lustiges taschenbuch history": "de/LTBHI",
        "ltb history": "de/LTBHI",
        "lustiges taschenbuch galaxy": "de/LTBGA",
        "ltb galaxy": "de/LTBGA",
        "lustiges taschenbuch fantasy": "de/LTBFY",
        "ltb fantasy": "de/LTBFY",
        "lustiges taschenbuch enten edition": "de/LTBE",
        "ltb enten edition": "de/LTBE",
        "enten edition": "de/LTBE",
        "lustiges taschenbuch maus edition": "de/LTBM",
        "ltb maus edition": "de/LTBM",
        "maus edition": "de/LTBM",
        "lustiges taschenbuch sonderedition": "de/LTBSE",
        "ltb sonderedition": "de/LTBSE",
        "lustiges taschenbuch extra": "de/LTBX",
        "ltb extra": "de/LTBX",
        "lustiges taschenbuch young comics": "de/LTBYC",
        "ltb young comics": "de/LTBYC",
        "lustiges taschenbuch sonderband": "de/LTBSP",
        "ltb sonderband": "de/LTBSP",
        "lustiges taschenbuch sonderband weihnachten": "de/LTBSB",
        "lustiges taschenbuch weihnachtsgeschichten": "de/LTBSB",
        "lustiges taschenbuch weihnachten": "de/LTBSB",
        "ltb sonderband weihnachten": "de/LTBSB",
        "ltb weihnachten": "de/LTBSB",
        "weihnachten": "de/LTBSB",
        "frohes fest in entenhausen": "de/LTBSB",
        "weihnachten frohes fest in entenhausen": "de/LTBSB",
        "lustiges taschenbuch spezial": "de/LTBSP",
        "ltb spezial": "de/LTBSP",
        "lustiges taschenbuch sonderband freizeit": "de/LTBBA",
        "lustiges taschenbuch camping": "de/LTBBA",
        "ltb camping": "de/LTBBA",
        "lustiges taschenbuch sonderband winter": "de/LTBW",
        "ltb winter": "de/LTBW",
        "lustiges taschenbuch nikolaus": "de/LTBNL",
        "ltb nikolaus": "de/LTBNL",
        "nikolausgeschichten": "de/LTBNL",
        "nikolaus": "de/LTBNL",
        "lustiges taschenbuch sonderband ostern": "de/LTBOS",
        "ltb ostern": "de/LTBOS",
        "lustiges taschenbuch sonderband halloween": "de/LTBHA",
        "ltb halloween": "de/LTBHA",
        "lustiges taschenbuch sonderband sommer": "de/LTBSO",
        "ltb sommer": "de/LTBSO",
        "lustiges taschenbuch ducktales": "de/LTBDT",
        "ltb ducktales": "de/LTBDT",
        "lustiges taschenbuch english edition": "de/LTBENG",
        "ltb english edition": "de/LTBENG",
        "lustiges taschenbuch mini pocket": "de/LTBMP",
        "ltb mini pocket": "de/LTBMP",
        "lustiges taschenbuch": "de/LTB",
        "ltb": "de/LTB",
        "entenhausen edition dagobert": "de/EEDCB",
        "entenhausen edition donald": "de/EEDCB",
        "entenhausen edition": "de/EEDCB",
        "disney stitch": "de/DS",
        "donald duck & co": "de/DDCO",
        "donald duck sonderheft": "de/TGDD",
        "tollste geschichten von donald duck": "de/TGDD",
    },
    "gr": {
        "super miky": "gr/SMB",
        "σουπερ μικυ": "gr/SMB",
        "μικυ μαους": "gr/MM",
        "miky maoys": "gr/MM",
        "micky mouse": "gr/MM",
        "ντοναλντ": "gr/NTB",
        "ntonalnt": "gr/NTB",
        "donald": "gr/NTB",
        "κομιξ": "gr/KX",
        "komix": "gr/KX",
    },
    "us": {
        "talespin": "us/TS",
        "gargoyles": "us/GARD",
        "ducktales": "us/DTCD",
        "darkwing duck": "us/DWDD",
        "uncle scrooge": "us/US",
        "mickey mouse": "us/MM",
        "donald duck": "us/DD",
    },
    "br": {
        "graphic disney": "br/GRD",
        "colecao carl barks": "br/CCBD",
        "carl barks": "br/CCBD",
        "mickey apresenta": "br/MIC",
        "mickey": "br/MIC",
        "tio patinhas": "br/TP",
        "pato donald": "br/DON",
    },
    "bg": {
        "макрокомикс": "bg/MAC",
        "мики маус": "bg/MM",
        "доналд дак": "bg/DD",
    },
    "fr": {
        "les ages d'or de donald": "fr/AODD",
        "ages d'or de donald": "fr/AODD",
        "les ages d'or de mickey": "fr/AODM",
        "ages d'or de mickey": "fr/AODM",
        "les ages d'or de picsou": "fr/AODP",
        "ages d'or de picsou": "fr/AODP",
        "les ages d'or": "fr/AOD",
        "ages d'or": "fr/AOD",
        "la grande histoire de picsou": "fr/GHP",
        "la grande epopee de picsou": "fr/GHP",
        "les grands heros disney": "fr/GHD",
        "creations originales": "fr/DBG",
    },
    "eg": {
        "مجلة ميكي": "eg/MNM",
        "ميكي": "eg/MNM",
        "mickey": "eg/MNM",
        "miki": "eg/MNM",
        "ميكي جيب": "eg/MMP",
        "سوبر ميكي": "eg/SM",
        "مجلد ميكي": "eg/MNV",
        "أميرات": "eg/PN",
        "princess": "eg/PN",
    }
}

# Pre-normalized and sorted canonical entries for O(1) loop lookups
_SORTED_CANONICAL: dict[str, list[tuple[str, str]]] = {
    c: sorted([(_normalize(k), code) for k, code in mapping.items()], key=lambda x: len(x[0]), reverse=True)
    for c, mapping in CANONICAL_SERIES.items()
}

# Panini Italy URL SKU prefixes -> Inducks publication codes (checked against
# Inducks: "spev" is Disney Special Events, Zio Paperone / Grandi Classici /
# Paperinik are the Panini periods of those titles).
PANINI_SKU_MAP = {
    "1wtopo": "it/TL",
    "1wdbig": "it/DBIG",
    "1wzipa": "it/ZPP",
    "1wdmix": "it/DMIX",
    "1wspec": "it/SPD",
    "1wspev": "it/DSE",
    "1wgcd": "it/GCDN",
    "1wpk": "it/PPK",
    "1wpap": "it/PM",
    "1wdiha": "it/DHA",
}

# In-memory publication cache: {country: [(pub_code, norm_title, clean_title, issue_count)]}
_PUB_CACHE: dict[str, list[tuple[str, str, str, int]]] = {}
_CACHE_LOADED: set[str] = set()




def _extract_base_and_number(raw_title: str) -> tuple[str, str] | tuple[None, None]:
    """Extracts (base_title, issue_number) from a raw title string."""
    title = raw_title.strip()
    if not title:
        return None, None

    # Pattern 1: Title with separator and number e.g. "Nr. 106", "#148", "Band 4", "Volume 3".
    # The number may be followed by a subtitle after a colon: "Legacy #464: The Klondike Years".
    m = re.match(
        r"^(.*?)\s*(?:(?:(?<!\w)(?:Nr\.?|Band|Volume|Vol\.?|Tome)|#|- Band|Hors[- ]S[eé]rie)\s*)(\d[\d\-/]*)(?:[/\-]\d{4})?(?:[\s:;,.!?].*)?$",
        title,
        re.IGNORECASE,
    )
    if m:
        base, num = m.group(1).strip(), re.sub(r"[^\d\-/]", "", m.group(2))
        base = re.sub(r"[\s\-:]+$", "", base).strip()
        if base and num:
            return base, num

    # Pattern 2: Trailing number or month/year e.g. "Topolino 3700", "Disney Stitch 05/2026", "Disney Big 223"
    m2 = re.match(r"^(.*?)\s+(\d{1,4}(?:[/\-]\d{2,4})?)(?:\s.*)?$", title)
    if m2:
        base, num = m2.group(1).strip(), m2.group(2).strip()
        if base and num:
            return base, num

    return None, None


_DB_TABLES: set[str] | None = None

def _get_db_tables() -> set[str]:
    global _DB_TABLES
    if _DB_TABLES is None:
        try:
            rows = query_db("SELECT name FROM sqlite_master WHERE type='table'")
            _DB_TABLES = {str(r[0]) for r in (rows or []) if r and r[0]}
        except Exception:
            _DB_TABLES = set()
    return _DB_TABLES

def _check_db_has_table(table_name: str) -> bool:
    return table_name in _get_db_tables()

_DB_ISSUE_COLS: set[str] | None = None

def _check_db_has_filledoldestdate() -> bool:
    global _DB_ISSUE_COLS
    if _DB_ISSUE_COLS is None:
        try:
            info = query_db("PRAGMA table_info(inducks_issue)")
            _DB_ISSUE_COLS = {str(r[1]) for r in (info or []) if r and len(r) > 1}
        except Exception:
            _DB_ISSUE_COLS = set()
    return "filledoldestdate" in _DB_ISSUE_COLS

_DB_HAS_ISSUESCOUNT: bool | None = None

def _check_db_has_issuescount() -> bool:
    global _DB_HAS_ISSUESCOUNT
    if _DB_HAS_ISSUESCOUNT is None:
        try:
            info = query_db("PRAGMA table_info(inducks_publication)")
            _DB_HAS_ISSUESCOUNT = any(row[1] == "issuescount" for row in (info or []))
        except Exception:
            _DB_HAS_ISSUESCOUNT = False
    return _DB_HAS_ISSUESCOUNT


def _load_country_pubs(country: str):
    """Loads publications, alternative names, and issue counts for a country into memory."""
    if country in _CACHE_LOADED:
        return
    _CACHE_LOADED.add(country)

    if _check_db_has_issuescount():
        rows = query_db(
            "SELECT publicationcode, title, issuescount "
            "FROM inducks_publication "
            "WHERE countrycode = ?",
            (country,)
        )
    else:
        rows = query_db(
            "SELECT p.publicationcode, p.title, COUNT(i.issuecode) "
            "FROM inducks_publication p "
            "LEFT JOIN inducks_issue i ON p.publicationcode = i.publicationcode "
            "WHERE p.countrycode = ? "
            "GROUP BY p.publicationcode, p.title",
            (country,)
        )
    if not rows:
        return

    # Load alternative publication names from inducks_publicationname if available
    alt_map: dict[str, list[str]] = {}
    if _check_db_has_table("inducks_publicationname"):
        try:
            alt_rows = query_db(
                "SELECT pn.publicationcode, pn.publicationname "
                "FROM inducks_publicationname pn "
                "JOIN inducks_publication p ON pn.publicationcode = p.publicationcode "
                "WHERE p.countrycode = ?",
                (country,)
            )
            for pub_code, alt_name in (alt_rows or []):
                if alt_name:
                    alt_map.setdefault(pub_code, []).append(alt_name)
        except Exception:
            pass

    _PUB_CACHE[country] = []
    for pub_code, title, count in rows:
        titles = [title] if title else []
        for alt in alt_map.get(pub_code, []):
            if alt not in titles:
                titles.append(alt)

        for t in titles:
            norm_title = _normalize(t)
            # Drop the parenthesised qualifier for base matching, before
            # _normalize turns the brackets into spaces: "Topolino (libretto)"
            # and "Μίκυ Μάους (Περίοδος Β')" share their base with the plain title.
            clean_title = _strip_article(_normalize(re.sub(r"\(.*?\)", "", t)))
            _PUB_CACHE[country].append((str(pub_code), norm_title, clean_title, int(count or 0)))


_PUBLISHER_STOPWORDS = frozenset({
    "comics", "editore", "editions", "edition", "publishing", "publisher",
    "entertainment", "media", "group", "presse", "verlag", "books",
    "italia", "france", "deutschland", "usa", "inc", "ltd", "gmbh", "sas", "srl",
})


def _publisher_tokens(publisher: str | None) -> list[str]:
    if not publisher:
        return []
    return [
        w for w in _normalize(publisher).split()
        if len(w) >= 3 and w not in _PUBLISHER_STOPWORDS
    ]


def _pick_publication(pub_codes: list[str], num: str | None, country: str = "", publisher: str | None = None) -> str:
    """Among publications sharing a title, the one an issue number belongs to.

    Inducks splits a relaunched magazine into periods with the same title
    (gr/MM until 2013, then gr/MMB), so the title alone is ambiguous:
      - a YYYY-MM number goes to the series numbered that way (bg/MAC, not bg/MA);
      - otherwise a series still running wins over a dead one, "running" being
        judged against the newest of them, so a stale dump does not matter;
      - when publisher is known and matches a publication's title qualifier
        (e.g. "(Panini)"), that publication is preferred;
      - then the series whose last number is closest to the issue's.
    """
    pub_codes = list(dict.fromkeys(pub_codes))
    if len(pub_codes) == 1:
        return pub_codes[0]
    stats = {p: _pub_stats(p) for p in pub_codes}

    if num and re.match(r"^\d{4}-\d{2}$", num):
        dated = [p for p in pub_codes if stats[p]["year_month"]]
        if dated:
            pub_codes = dated

    pub_tokens = _publisher_tokens(publisher)
    pub_matched: set[str] = set()
    if pub_tokens and country:
        for p, norm_t, _, _ in _PUB_CACHE.get(country, []):
            if p in pub_codes and any(_contains_words(norm_t, tok) for tok in pub_tokens):
                pub_matched.add(p)

    years = [stats[p]["last_year"] for p in pub_codes if stats[p]["last_year"]]
    newest = max(years) if years else 0

    def key(p):
        st = stats[p]
        running = bool(newest) and st["last_year"] >= newest - _RUNNING_YEARS
        distance = abs(int(num) - st["max_num"]) if num and num.isdigit() and st["max_num"] else float("inf")
        return (not running, p not in pub_matched, distance, -st["count"])

    return min(pub_codes, key=key)


# A series whose last issue is this many years older than its newest homonym's
# has stopped: it is the previous period of the same magazine.
_RUNNING_YEARS = 2

_STATS_CACHE: dict[str, dict] = {}

def _pub_stats(pub_code: str) -> dict:
    """Highest numeric issue, year of the last dated issue, issue count, and
    whether the series is numbered YYYY-MM."""
    if pub_code in _STATS_CACHE:
        return _STATS_CACHE[pub_code]
    st = {"max_num": 0, "last_year": 0, "count": 0, "year_month": False}
    rows = query_db(
        "SELECT MAX(CASE WHEN issuenumber GLOB '[0-9]*' THEN CAST(issuenumber AS INTEGER) END), "
        "COUNT(*), MAX(CASE WHEN issuenumber GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]' THEN 1 ELSE 0 END) "
        "FROM inducks_issue WHERE publicationcode = ?",
        (pub_code,)
    )
    if rows:
        st["max_num"] = int(rows[0][0] or 0)
        st["count"] = int(rows[0][1] or 0)
        st["year_month"] = bool(rows[0][2])
    if _check_db_has_filledoldestdate():
        try:
            # '9999-12-31' stands for an unknown date in Inducks.
            rows = query_db(
                "SELECT MAX(filledoldestdate) FROM inducks_issue "
                "WHERE publicationcode = ? AND filledoldestdate < '9999'",
                (pub_code,)
            )
            if rows and rows[0][0]:
                st["last_year"] = int(str(rows[0][0])[:4])
        except Exception:
            pass
    _STATS_CACHE[pub_code] = st
    return st


def _same_title_family(pub_code: str, country: str) -> list[str]:
    """The publication plus every other one of the country sharing its base title."""
    _load_country_pubs(country)
    pubs = _PUB_CACHE.get(country, [])
    bases = {clean for code, _, clean, _ in pubs if code == pub_code and clean}
    return [pub_code] + [code for code, _, clean, _ in pubs if clean in bases and code != pub_code]


def _resolve_canonical(pub_code: str, country: str, num: str) -> str:
    """A curated publication code, unless it has stopped while a homonym runs on,
    or the issue number belongs to another period of the same title.

    The curated table is trusted while its series is alive: a title like
    "topolino" also names a dozen reprint series that must not compete. Once
    the series is dead (gr/MM ended in 2013), the magazine lives on under
    another period code (gr/MMB), chosen among the homonyms by number.
    """
    family = _same_title_family(pub_code, country)
    if len(family) == 1:
        return pub_code
    stats = _pub_stats(pub_code)

    # If the number is ancient for this curated series, but another series in the
    # family fits it closely, this series cannot be the right one.
    if num.isdigit() and stats["max_num"] and int(num) < stats["max_num"] - _LOOSE_MATCH_BACKLOG:
        picked = _pick_publication(family, num)
        if picked != pub_code:
            return picked

    years = [st["last_year"] for p in family for st in [_pub_stats(p)] if st["last_year"]]
    if years and stats["last_year"]:
        if stats["last_year"] >= max(years) - _RUNNING_YEARS:
            return pub_code
        # Dead in the dump, but the number follows its last one: the dump is
        # simply behind on this series.
        if num.isdigit() and stats["max_num"] < int(num) <= stats["max_num"] + _CONTINUATION_GAP:
            return pub_code
        return _pick_publication(family, num)

    return _pick_publication(family, num)


# How far past a series' last known number an issue still continues it.
_CONTINUATION_GAP = 5
# How far below a series' last number a loosely matched title may still sit
# (a dump ahead of the shop, a late reprint): further back, it is another book.
_LOOSE_MATCH_BACKLOG = 20


def _not_an_old_number(pub_code: str, num: str) -> bool:
    """False when a loosely matched title would land on an issue the series
    printed long ago: a new release is near the series' last number."""
    return not num.isdigit() or int(num) >= _pub_stats(pub_code)["max_num"] - _LOOSE_MATCH_BACKLOG


def _contains_words(haystack: str, needle: str) -> bool:
    """True when needle appears in haystack as whole words ("io" is not in "topolino")."""
    return bool(needle) and f" {needle} " in f" {haystack} "


_NEWEST_CACHE: dict[str, int] = {}

def _country_newest_year(country: str) -> int:
    """Year of the newest dated issue of a country: "now" as far as the dump knows."""
    if country not in _NEWEST_CACHE:
        year = 0
        if _check_db_has_filledoldestdate():
            try:
                rows = query_db(
                    "SELECT MAX(filledoldestdate) FROM inducks_issue "
                    "WHERE issuecode LIKE ? AND filledoldestdate < '9999'",
                    (f"{country}/%",)
                )
                if rows and rows[0][0]:
                    year = int(str(rows[0][0])[:4])
            except Exception:
                pass
        _NEWEST_CACHE[country] = year
    return _NEWEST_CACHE[country]


def search_publication_code(
    raw_title: str,
    country: str,
    page_url: str | None = None,
    cover_url: str | None = None,
    publisher: str | None = None
) -> str | None:
    """
    Main entry point: given a raw title and country code, returns the full
    Inducks issue path (e.g. 'it/TL 3700', 'de/MMC 106', 'gr/SMB 134').
    A variant cover gets its own issue code, as on Inducks ('it/DSE 58B').
    """
    if not raw_title:
        return None
    path = _search_issue_path(raw_title, country, page_url, publisher=publisher)
    if path and _is_old_issue(path, country):
        # Another magazine already holds this code: Inducks lists the issue
        # years back ("Paperinik 119" is not it/PK 119 of 2003). Two magazines
        # never share a code, so an unknown beats a wrong one.
        return None
    if path and _is_variant(raw_title, page_url):
        path = _variant_path(path)
    return path


def _is_old_issue(path: str, country: str) -> bool:
    """True when Inducks lists this issue, dated years before the newest one
    of the country: a new release cannot be it."""
    if _check_db_has_filledoldestdate():
        rows = query_db(
            "SELECT MAX(filledoldestdate) FROM inducks_issue "
            "WHERE REPLACE(issuecode, ' ', '') = ? AND filledoldestdate < '9999'",
            (path.replace(" ", ""),)
        )
        date = rows[0][0] if rows else None
        newest = _country_newest_year(country)
        if bool(date and newest) and int(str(date)[:4]) < newest - _RUNNING_YEARS:
            return True

    # When dates are unavailable, check if the issue code already exists in Inducks
    # and its number is far behind the publication's max_num (i.e. an old issue).
    parts = path.strip().split("/", 1)
    if len(parts) == 2:
        tokens = parts[1].split()
        if len(tokens) >= 2 and tokens[-1].isdigit():
            pub_code = f"{parts[0]}/{tokens[0]}"
            num_part = tokens[-1]
            if not _not_an_old_number(pub_code, num_part):
                from src.utils import does_issue_exist_in_inducks
                if does_issue_exist_in_inducks(path):
                    return True

    return False


_CODES_CACHE: dict[str, list[tuple[str, str]]] = {}

def issue_code(pub_code: str, num: str) -> str:
    """The Inducks code of an issue, spaced as Inducks spaces it ('it/PM  557',
    'it/TL 3700', 'uk/MF1993-32'): the dump's own code when it lists the
    issue, otherwise the spacing the publication uses for numbers that long.
    A single space is wrong for most series, and issue.php finds nothing."""
    pub_code = pub_code.rstrip()
    if pub_code not in _CODES_CACHE:
        _CODES_CACHE[pub_code] = [
            (str(c), str(n)) for c, n in (query_db(
                "SELECT issuecode, issuenumber FROM inducks_issue WHERE publicationcode = ?",
                (pub_code,)) or [])
        ]
    codes = _CODES_CACHE[pub_code]
    if num.isdigit() and not any(len(n) > 1 and n.startswith("0") for _, n in codes):
        # A shop's "Tome 04" is issue 4 where Inducks numbers without zeros.
        num = str(int(num))
    for code, number in codes:
        if number.upper() == num.upper():
            return code
    # Separator Inducks puts before a number of each length (the usual one:
    # a few issues of a series are spaced otherwise).
    counts: dict[int, Counter] = {}
    for code, number in codes:
        sep = code[len(pub_code):len(code) - len(number)]
        if code.startswith(pub_code) and code.endswith(number) and not sep.strip():
            counts.setdefault(len(number), Counter())[sep] += 1
    seps = {length: c.most_common(1)[0][0] for length, c in counts.items()}
    if len(num) in seps:
        return f"{pub_code}{seps[len(num)]}{num}"
    if seps:
        # Numbers are right-aligned on a fixed width: a longer one eats the spaces.
        length, sep = max(seps.items(), key=lambda kv: kv[0])
        width = len(pub_code) + len(sep) + length
        pad = max(width - len(pub_code) - len(num), 0)
        return f"{pub_code}{' ' * pad}{num}"
    # No other issue to copy: Inducks' usual width, ten characters.
    return f"{pub_code}{' ' * max(_CODE_WIDTH - len(pub_code) - len(num), 1)}{num}"


_CODE_WIDTH = 10


# Panini product codes end with the issue number, then a format tag; a
# variant repeats the tag with a trailing "v" (1wspev062sp / 1wspev062spv,
# 1wtopo3702 / 1wtopo3702v).
_PANINI_VARIANT_SKU = re.compile(r"-1w[a-z]+\d+[a-z]*v-[a-z]{2}\d+\.html")

def _is_variant(raw_title: str, page_url: str | None) -> bool:
    if re.search(r"\bvariant\b", raw_title, re.IGNORECASE):
        return True
    if re.search(r"\b\d+\s+(?:con|com)\s+", raw_title, re.IGNORECASE):
        return False
    return bool(page_url and _PANINI_VARIANT_SKU.search(page_url.lower()))


def _variant_path(path: str) -> str:
    """'it/DSE 62' -> 'it/DSE 62B': the first letter after those Inducks
    already gives that number's variants (58B, 58C, 58D -> 58E)."""
    pub_code, _, num = path.rpartition(" ")
    pub_code = pub_code.rstrip()
    if not num.isdigit():
        return path
    taken = {
        str(r[0]) for r in (query_db(
            "SELECT issuenumber FROM inducks_issue WHERE publicationcode = ? AND issuenumber GLOB ?",
            (pub_code, f"{num}[A-Z]"),
        ) or [])
    }
    for letter in "BCDEFGHIJKLMNOPQRSTUVWXYZ":
        if f"{num}{letter}" not in taken:
            return issue_code(pub_code, f"{num}{letter}")
    return path


def _search_issue_path(raw_title: str, country: str, page_url: str | None, publisher: str | None = None) -> str | None:
    # 1. Italian Panini URL SKU identification
    if page_url and country == "it":
        url_lower = page_url.lower()
        for sku_prefix, pub_code in PANINI_SKU_MAP.items():
            if sku_prefix in url_lower:
                # First try to find explicit SKU number (e.g. 1wspec113 -> 113)
                m_sku = re.search(re.escape(sku_prefix) + r"(\d+)", url_lower)
                # Next try to find issue number from title
                m_num = re.search(r"\b(\d{1,4})\b", raw_title)
                num = m_num.group(1) if m_num else (m_sku.group(1) if m_sku else None)
                # A publication code without an issue number is not an issue:
                # better an unknown than a DBI entry for "TL".
                if not num:
                    return None
                num = str(int(num))
                # Inducks numbers Panini's extra issues after the regular one
                # they follow, as the product code does: 1wdmix041sp3 is
                # Disney Mix 41SP3, whatever number the shop title shows.
                m_extra = re.search(re.escape(sku_prefix) + r"(\d+)sp(\d+)", url_lower)
                if m_extra:
                    num = f"{int(m_extra.group(1))}SP{m_extra.group(2)}"
                return issue_code(_resolve_canonical(pub_code, country, num), num)

    # 1b. German LTB URL identification
    if page_url and country == "de" and "lustiges-taschenbuch.de" in page_url:
        from src.config import LTB_URL_PATTERNS
        for pub_code, pattern in LTB_URL_PATTERNS.items():
            pattern_regex = re.escape(pattern).replace(r"\{num\}", r"(\d+)")
            m_ltb = re.search(pattern_regex, page_url, re.IGNORECASE)
            if m_ltb:
                num = str(int(m_ltb.group(1)))
                return issue_code(pub_code, num)

    base, num = _extract_base_and_number(raw_title)
    if not num:
        # Same reason: a title without a number cannot name an issue, and a
        # loose match on it only finds noise ("io" -> it/BIG).
        return None
    norm_base = _normalize(base or "")

    # Normalize dates e.g. 05/2026 -> 2026-05, or 10/26 -> 2026-10
    m_date = re.match(r"^(\d{1,2})/(\d{4})$", num)
    if m_date:
        mm, yyyy = m_date.groups()
        num = f"{yyyy}-{mm.zfill(2)}"
    else:
        m_date2 = re.match(r"^(\d{1,2})/(\d{2})$", num)
        if m_date2:
            issue_part, yy = m_date2.groups()
            num = f"20{yy}-{issue_part.zfill(2)}"

    # 1c. Publisher-specific canonical overrides (Marvel in the US, etc.)
    is_marvel = bool(publisher and "marvel" in publisher.lower())
    if is_marvel and country == "us":
        if "mightiest duck" in norm_base or "earth" in norm_base:
            return issue_code("us/USEMD", num)
        if "infinity dime" in norm_base:
            return issue_code("us/USID", num)
        if "what if" in norm_base:
            return issue_code("us/WIF", num)
        if "seekers of the weird" in norm_base:
            return issue_code("us/DKM1", num)
        if "figment 2" in norm_base:
            return issue_code("us/DKM4", num)
        if "figment" in norm_base:
            return issue_code("us/DKM2", num)
        if "big thunder mountain" in norm_base:
            return issue_code("us/DKM3", num)
        if "haunted mansion" in norm_base:
            return issue_code("us/DKM5", num)
        if "enchanted tiki room" in norm_base:
            return issue_code("us/DKM6", num)
        if "gargoyles" in norm_base:
            return issue_code("us/GAR", num)
        if "uncle scrooge" in norm_base:
            # Marvel's Uncle Scrooge title -> map to Marvel publication, never legacy us/US
            return issue_code("us/USEMD", num)

    # 2. Canonical mapping, exact match first (e.g. "topolino" -> it/TL). It
    # names a magazine, not one period of it: the period is chosen by number.
    for norm_key, pub_code in _SORTED_CANONICAL.get(country, []):
        if is_marvel and pub_code in ("us/US", "us/DD", "us/MM"):
            continue
        if norm_base == norm_key:
            return issue_code(_resolve_canonical(pub_code, country, num), num)

    # 3. Database search, matching whole words only, ranked by relevance.
    _load_country_pubs(country)
    pubs = _PUB_CACHE.get(country, [])
    if pubs:
        # Book titles stack series and subtitle ("Donald Duck: Duck Avenger
        # Strikes Again: Disney Masters Vol. 8"): the segment right before the
        # number names the series, so it is tried before the whole title.
        segments = [s for s in re.split(r"\s*(?::|\s-\s)\s*", base or "") if s.strip()]
        segment_term = _strip_article(_normalize(segments[-1])) if len(segments) > 1 else ""
        search_terms = [segment_term, _strip_article(norm_base)]
        # Also try expanding German abbreviations e.g. "ltb ..." -> "lustiges taschenbuch ..."
        if country == "de" and (norm_base.startswith("ltb ") or norm_base.startswith("ltb-")):
            search_terms.append(re.sub(r"^ltb[\s\-]+", "lustiges taschenbuch ", norm_base))

        best_score, best_tied = 0, []
        newest = _country_newest_year(country)
        pub_tokens = _publisher_tokens(publisher)
        for term in dict.fromkeys(t for t in search_terms if t):
            term_words = set(term.split())
            scores: dict[str, int] = {}
            for pub_code, norm_title, clean_title, count in pubs:
                if not clean_title:
                    continue
                if term == norm_title:
                    score = 100
                elif term == clean_title:
                    score = 90
                elif len(term_words) >= 2 and term_words <= set(norm_title.split()):
                    score = 80
                elif clean_title.startswith(term + " "):
                    score = 75
                elif term.startswith(clean_title + " "):
                    score = 70
                elif _contains_words(term, clean_title) or _contains_words(clean_title, term):
                    score = 40
                else:
                    continue
                if pub_tokens and any(_contains_words(norm_title, tok) for tok in pub_tokens):
                    score += 15
                scores[pub_code] = max(score, scores.get(pub_code, 0))
            if term == segment_term and max(scores.values(), default=0) < 90:
                # A lone segment is only trusted as an exact series name: a
                # loose hit on "Das Magazin" means nothing.
                continue
            if scores:
                # Never pick a series that already printed this number long ago (even on
                # an exact title match like 1957 it/AT #28 vs 2026 it/ATP #28).
                had_exact = max(scores.values()) >= 100
                scores = {p: sc for p, sc in scores.items() if _not_an_old_number(p, num)}
                if had_exact:
                    # If an exact title match was rejected as an old issue, don't
                    # fall back to a shorter-prefix or loose match (< 75) on another series,
                    # nor to canonical word fallback.
                    scores = {p: sc for p, sc in scores.items() if sc >= 75}
                    if not scores:
                        return None
            if scores and newest:
                # A match to a series that stopped years ago must not beat a
                # running series (e.g. dead it/ATN score 100 vs running it/ATP score 90),
                # and a loose match (< 100) must never land on a dead series.
                running_scores = {
                    p: sc for p, sc in scores.items()
                    if _pub_stats(p)["last_year"] >= newest - _RUNNING_YEARS
                }
                if running_scores or max(scores.values()) < 100:
                    scores = running_scores
            if scores and max(scores.values()) > best_score:
                best_score = max(scores.values())
                # Homonyms (periods of one magazine) tie: the number decides.
                best_tied = [p for p, sc in scores.items() if sc == best_score]
            if best_score >= 100:
                break

        if best_tied:
            return issue_code(_pick_publication(best_tied, num, country=country, publisher=publisher), num)

    # 4. Fallback canonical word match (for subtitles: e.g. "Topolino - La grande sfida"),
    # as loose as the matches above, so held to the same number check.
    for norm_key, pub_code in _SORTED_CANONICAL.get(country, []):
        if is_marvel and pub_code in ("us/US", "us/DD", "us/MM"):
            continue
        if _contains_words(norm_base, norm_key):
            pub = _resolve_canonical(pub_code, country, num)
            return issue_code(pub, num) if _not_an_old_number(pub, num) else None

    return None


def lookup_issue_code(pub_code: str, issue_number: str) -> str | None:
    """Returns the exact Inducks issue code if present in the database."""
    rows = query_db(
        "SELECT issuecode FROM inducks_issue WHERE publicationcode = ? AND issuenumber = ?",
        (pub_code, issue_number),
    )
    if rows:
        return str(rows[0][0])
    return None


def get_latest_inducks_issue_number(publication_code: str) -> int:
    """Returns the highest numeric issue number for a publication code from the DB."""
    rows = query_db(
        "SELECT MAX(CAST(issuenumber AS INTEGER)) FROM inducks_issue WHERE publicationcode = ? AND issuenumber GLOB '[0-9]*'",
        (publication_code,)
    )
    if rows and rows[0][0] is not None:
        return int(rows[0][0])
    return 0


def _find_issue_by_title(raw_title: str, country: str) -> str | None:
    """Preserved for compatibility."""
    return search_publication_code(raw_title, country)
