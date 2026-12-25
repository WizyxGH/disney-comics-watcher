import sys
sys.stdout.reconfigure(encoding='utf-8')
import html as html_lib
import json
import os
import time
from datetime import datetime
from src.config import (
    PARIS_TZ, GLENAT_KEY_PREFIX, FANTAGRAPHICS_KEY_PREFIX, MARVEL_KEY_PREFIX,
    DYNAMITE_KEY_PREFIX, EGMONT_DE_KEY_PREFIX, KATHIMERINI_KEY_PREFIX, PANINI_IT_KEY_PREFIX, GIUNTI_IT_KEY_PREFIX, PANINI_BR_KEY_PREFIX,
    NAHDET_MISR_EG_KEY_PREFIX, BG_KEY_PREFIX, HR_KEY_PREFIX, EE_KEY_PREFIX, LV_KEY_PREFIX,
    LT_KEY_PREFIX, PL_KEY_PREFIX, CZ_KEY_PREFIX, RS_KEY_PREFIX, SI_KEY_PREFIX, CN_KEY_PREFIX,
    DK_KEY_PREFIX, ES_KEY_PREFIX, FI_KEY_PREFIX, IS_KEY_PREFIX, NO_KEY_PREFIX, NL_KEY_PREFIX,
    UK_KEY_PREFIX, SE_KEY_PREFIX, PANINI_MX_KEY_PREFIX, TR_KEY_PREFIX, LTB_DE_KEY_PREFIX, PROVIDER_PUBLISHERS,
    NOTIFY_BACKENDS, DISCORD_WEBHOOK_URL, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
    HEALTH_ALERT_RUNS, EMPTY_RETRY_DELAY_S,
)
from src.health import has_history, update_provider_health
from src.utils import load_state, save_state, parse_date_fr, is_fully_indexed_in_inducks, is_bundle_or_gadget
from src.notifications import notify_magazine, notify_glenat_announce, notify_glenat_release, notify_international_comic, get_issue_path_from_info, send_admin

from src.scrapers.fr import discover_fr_kiosk, fetch_fr_kiosk_details, discover_glenat, fetch_glenat_details
from src.scrapers.us import discover_fantagraphics, discover_marvel, fetch_marvel_details, discover_dynamite, fetch_dynamite_details
from src.scrapers.de import discover_egmont_de, fetch_egmont_de_details, discover_lustiges_taschenbuch_de, fetch_lustiges_taschenbuch_de_details
from src.scrapers.gr import discover_kathimerini
from src.scrapers.it import discover_panini_it, fetch_panini_it_details, discover_giunti_it, fetch_giunti_it_details
from src.scrapers.br import discover_panini_br, fetch_panini_br_details
from src.scrapers.eg import discover_nahdet_misr_eg, fetch_nahdet_misr_eg_details
from src.scrapers.bg import discover_bg, fetch_bg_details
from src.scrapers.hr import discover_hr, fetch_hr_details
from src.scrapers.ee import discover_ee, fetch_ee_details
from src.scrapers.lv import discover_lv, fetch_lv_details
from src.scrapers.lt import discover_lt, fetch_lt_details
from src.scrapers.pl import discover_pl, fetch_pl_details
from src.scrapers.cz import discover_cz, fetch_cz_details
from src.scrapers.rs import discover_rs, fetch_rs_details
from src.scrapers.si import discover_si, fetch_si_details
from src.scrapers.cn import discover_cn, fetch_cn_details
from src.scrapers.dk import discover_dk, fetch_dk_details
from src.scrapers.es import discover_es, fetch_es_details
from src.scrapers.fi import discover_fi, fetch_fi_details
from src.scrapers.isl import discover_is, fetch_is_details
from src.scrapers.no import discover_no, fetch_no_details
from src.scrapers.nl import discover_nl, fetch_nl_details
from src.scrapers.uk import discover_uk, fetch_uk_details
from src.scrapers.se import discover_se, fetch_se_details
from src.scrapers.mx import discover_panini_mx, fetch_panini_mx_details
from src.scrapers.tr import discover_tr, fetch_tr_details


# A release older than this is catch-up, not news: it only happens when a
# scraper starts exposing dates, gets repaired, or a site was down for a while.
# The state still moves to "released", just without announcing it.
STALE_RELEASE_DAYS = 14


def _release_date(book: dict):
    """Release date of a book, whatever field its scraper fills."""
    if book.get("pub_date"):
        return book["pub_date"]
    # Kiosk magazines carry their on-sale date as date_mise_en_vente.
    return parse_date_fr(book.get("date") or book.get("date_mise_en_vente"))


def _process_provider_books(
    state: dict, 
    first_run: bool, 
    provider_name: str, 
    key_prefix: str, 
    books: list, 
    country: str,
    default_status: str = "announced",
    fetch_details_func = None,
    is_glenat: bool = False
) -> int:
    notif_count = 0
    print(f"[{provider_name}] Processing {len(books)} comic(s)...")
    today = datetime.now(PARIS_TZ).date()

    # A provider with nothing in the state yet (new, or repaired after being
    # broken) is seeded silently, like a global first run: otherwise its whole
    # current catalogue would be announced at once.
    if books and not any(k.startswith(key_prefix) for k in state):
        print(f"  [{provider_name}] No history yet: recording its catalogue silently.")
        first_run = True

    for book in books:
        try:
            if is_bundle_or_gadget(book.get("title", "")):
                continue
            book_id = book.get("id") or book.get("sku") or book.get("ean")
            if not book_id: continue

            key = f"{key_prefix}{book_id}"
            if PROVIDER_PUBLISHERS.get(key_prefix):
                book.setdefault("publisher", PROVIDER_PUBLISHERS[key_prefix])
            current = state.get(key)

            pub_date = _release_date(book)
            is_released = book.get("released", False)
            if pub_date and pub_date <= today:
                is_released = True
            if default_status == "released":
                is_released = True

            target_status = "released" if is_released else "announced"

            if current is None or (current == "announced" and target_status == "released"):
                is_indexed = False
                # Identify path and check indexing to skip heavy fetching
                issue_path = get_issue_path_from_info(book, country)
                if issue_path and issue_path != "unknown":
                    if book.get("url") and str(book["url"]).startswith("http"):
                        _record_issue_url(issue_path, str(book["url"]))
                    is_indexed = is_fully_indexed_in_inducks(issue_path)

                if fetch_details_func and not is_indexed:
                    book.update(fetch_details_func(book["url"]))

                if current is None and target_status == "released":
                    # A new item that is already out is news for providers listing releases,
                    # OR if it carries a recent release date (within STALE_RELEASE_DAYS).
                    # Otherwise it is old backlog.
                    released_on = _release_date(book)
                    is_recent = bool(released_on and 0 <= (today - released_on).days <= STALE_RELEASE_DAYS)
                    silent = first_run or (default_status != "released" and not is_recent)
                else:
                    silent = first_run

                # Whichever way an item reaches "released", one that has been out
                # for weeks is catch-up (new scraper field, repaired filter...):
                # record it without announcing it. The date is re-read because
                # fetch_details_func may just have filled it in.
                released_on = _release_date(book)
                if (not silent and target_status == "released" and released_on
                        and (today - released_on).days > STALE_RELEASE_DAYS):
                    silent = True
                    print(f"  [{provider_name}-RELEASE-STALE] {book.get('title')} "
                          f"(out since {released_on}, not announced)")

                event_str = "RELEASE" if target_status == "released" else "ANNOUNCE"
                if silent:
                    print(f"  [{provider_name}-{event_str}-SILENT] {book.get('title')}")
                else:
                    print(f"  [{provider_name}-{event_str}] {book.get('title')}")
                    if is_glenat:
                        if target_status == "released":
                            notify_glenat_release(book, state=state)
                        else:
                            notify_glenat_announce(book, state=state)
                    elif country == "fr_kiosk":
                        notify_magazine(book, releve_date=book.get("releve_date"))
                    else:
                        notify_international_comic(book, state=state, country=country, event_type="release" if target_status == "released" else "announce")
                    notif_count += 1

                state[key] = target_status

        except Exception as e:
            print(f"  [error] Failed to process book {book.get('title')}: {e}")

    return notif_count

_URLS_FILE = "urls.json"


def _record_issue_url(issue_path: str, url: str) -> None:
    try:
        data = {}
        if os.path.exists(_URLS_FILE):
            with open(_URLS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        key = " ".join(str(issue_path).split())
        if key and data.get(key) != url:
            data[key] = url
            with open(_URLS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def check_delivery_config():
    """Aborts unless every enabled backend can actually deliver.

    State is committed per item regardless of whether the notification went
    out, so a run with a misconfigured backend would mark new releases as seen
    and lose them for good. Failing loudly here is the only safe option.
    """
    problems = []
    if "discord" in NOTIFY_BACKENDS and not DISCORD_WEBHOOK_URL:
        problems.append("discord enabled but DISCORD_WEBHOOK_URL is empty")
    if "telegram" in NOTIFY_BACKENDS and not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        problems.append("telegram enabled but TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID is empty")
    if not NOTIFY_BACKENDS:
        problems.append("NOTIFY_BACKENDS is empty: nothing would be delivered")

    if problems:
        for p in problems:
            print(f"  [FATAL] {p}")
        sys.exit(
            "Aborting before any scraping: releases would be marked as seen "
            "without ever being announced."
        )


def main():
    check_delivery_config()
    state = load_state()
    first_run = not state

    notif_count = 0

    PROVIDERS = [
        ("Kiosque FR", "fr_kiosk:", discover_fr_kiosk, "fr_kiosk", "released", fetch_fr_kiosk_details, False),
        ("Glénat", GLENAT_KEY_PREFIX, discover_glenat, "fr", "announced", fetch_glenat_details, True),
        ("Fantagraphics", FANTAGRAPHICS_KEY_PREFIX, discover_fantagraphics, "us", "announced", None, False),
        ("Marvel", MARVEL_KEY_PREFIX, discover_marvel, "us", "announced", fetch_marvel_details, False),
        ("Dynamite", DYNAMITE_KEY_PREFIX, discover_dynamite, "us", "announced", fetch_dynamite_details, False),
        ("Egmont DE", EGMONT_DE_KEY_PREFIX, discover_egmont_de, "de", "released", fetch_egmont_de_details, False),
        ("LTB DE", LTB_DE_KEY_PREFIX, discover_lustiges_taschenbuch_de, "de", "released", fetch_lustiges_taschenbuch_de_details, False),
        ("Kathimerini GR", KATHIMERINI_KEY_PREFIX, discover_kathimerini, "gr", "announced", None, False),
        ("Panini IT", PANINI_IT_KEY_PREFIX, discover_panini_it, "it", "announced", fetch_panini_it_details, False),
        ("Giunti IT", GIUNTI_IT_KEY_PREFIX, discover_giunti_it, "it", "released", fetch_giunti_it_details, False),
        ("Panini BR", PANINI_BR_KEY_PREFIX, discover_panini_br, "br", "announced", fetch_panini_br_details, False),
        ("Nahdet Misr EG", NAHDET_MISR_EG_KEY_PREFIX, discover_nahdet_misr_eg, "eg", "released", fetch_nahdet_misr_eg_details, False),
        ("BG", BG_KEY_PREFIX, discover_bg, "bg", "announced", fetch_bg_details, False),
        ("HR", HR_KEY_PREFIX, discover_hr, "hr", "released", fetch_hr_details, False),
        ("EE", EE_KEY_PREFIX, discover_ee, "ee", "announced", fetch_ee_details, False),
        ("LV", LV_KEY_PREFIX, discover_lv, "lv", "announced", fetch_lv_details, False),
        ("LT", LT_KEY_PREFIX, discover_lt, "lt", "released", fetch_lt_details, False),
        ("PL", PL_KEY_PREFIX, discover_pl, "pl", "announced", fetch_pl_details, False),
        ("CZ", CZ_KEY_PREFIX, discover_cz, "cz", "announced", fetch_cz_details, False),
        ("RS", RS_KEY_PREFIX, discover_rs, "rs", "released", fetch_rs_details, False),
        ("SI", SI_KEY_PREFIX, discover_si, "si", "announced", fetch_si_details, False),
        ("CN", CN_KEY_PREFIX, discover_cn, "cn", "announced", fetch_cn_details, False),
        ("DK", DK_KEY_PREFIX, discover_dk, "dk", "announced", fetch_dk_details, False),
        ("ES", ES_KEY_PREFIX, discover_es, "es", "announced", fetch_es_details, False),
        ("FI", FI_KEY_PREFIX, discover_fi, "fi", "released", fetch_fi_details, False),
        ("Edda IS", IS_KEY_PREFIX, discover_is, "is", "released", fetch_is_details, False),
        ("NO", NO_KEY_PREFIX, discover_no, "no", "announced", fetch_no_details, False),
        ("NL", NL_KEY_PREFIX, discover_nl, "nl", "announced", fetch_nl_details, False),
        ("UK", UK_KEY_PREFIX, discover_uk, "uk", "announced", fetch_uk_details, False),
        ("SE", SE_KEY_PREFIX, discover_se, "se", "released", fetch_se_details, False),
        ("Panini MX", PANINI_MX_KEY_PREFIX, discover_panini_mx, "mx", "announced", fetch_panini_mx_details, False),
        ("Beta Kids TR", TR_KEY_PREFIX, discover_tr, "tr", "released", fetch_tr_details, False),
    ]
    
    import concurrent.futures
    print("[Global] Starting parallel discovery for providers...")
    discovered_books = {}
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(PROVIDERS)) as executor:
        future_to_provider = {
            executor.submit(func): (name, prefix, country, default_status, fetch_details, is_glenat)
            for name, prefix, func, country, default_status, fetch_details, is_glenat in PROVIDERS
        }
        for future in concurrent.futures.as_completed(future_to_provider):
            provider_info = future_to_provider[future]
            name = provider_info[0]
            try:
                books = future.result()
                discovered_books[name] = books
            except Exception as e:
                print(f"  [error] discover_{name.lower()}: {e}")
                discovered_books[name] = []

    # A source that has delivered before and comes back empty gets a second
    # chance: Panini IT and ES return an empty list about one run in three,
    # which otherwise delays their news by an hour.
    for name, prefix, func, *_ in PROVIDERS:
        if not discovered_books.get(name) and has_history(state, prefix):
            time.sleep(EMPTY_RETRY_DELAY_S)
            try:
                discovered_books[name] = func()
                print(f"  [{name}] Empty discovery retried: {len(discovered_books[name])} item(s).")
            except Exception as e:
                print(f"  [error] discover_{name.lower()} (retry): {e}")

    for name, prefix, *_ in PROVIDERS:
        alert = update_provider_health(state, name, prefix, len(discovered_books.get(name, [])),
                                       alert_after=HEALTH_ALERT_RUNS)
        if alert:
            print(f"  [health] {alert}")
            if not first_run:
                send_admin(html_lib.escape(alert, quote=False))

    for name, prefix, func, country, default_status, fetch_details, is_glenat in PROVIDERS:
        books = discovered_books.get(name, [])
        notif_count += _process_provider_books(
            state=state, 
            first_run=first_run, 
            provider_name=name, 
            key_prefix=prefix, 
            books=books, 
            country=country,
            default_status=default_status,
            fetch_details_func=fetch_details,
            is_glenat=is_glenat
        )

    save_state(state)

    if first_run:
        print(f"[init] State initialized with {len(state)} entry(ies). Ready for the next run!")
    else:
        print(f"[done] {notif_count} notification(s) sent via {', '.join(sorted(NOTIFY_BACKENDS))}.")

    import glob
    from src.dbi.cleanup import cleanup_indexed_issues, cleanup_existing_covers
    cleanup_indexed_issues(glob.glob("issues/*.dbi"))
    cleanup_existing_covers("covers")

if __name__ == "__main__":
    main()
