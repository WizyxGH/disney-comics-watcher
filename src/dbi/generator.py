import os
import re
from inducks_dbi.lines import format_entry, page_suffix

from src.config import SUPPORTED_COUNTRIES
from src.db import query_db
from src.dbi.utils import _format_date_for_dbi, _format_price_for_dbi, sort_dbi_file
from src.dbi.mappers import resolve_metadata

def _get_preindexed_metadata(issue_path: str) -> dict | None:
    from src.db import query_db
    try:
        cols = {c[1] for c in (query_db("PRAGMA table_info(inducks_issue)") or [])}
        if "title" not in cols:
            return None
    except Exception:
        return None
    clean_path = issue_path.strip()
    pub_code = clean_path.split(" ")[0] if " " in clean_path else clean_path
    num_part = clean_path.split(" ", 1)[1].strip() if " " in clean_path else ""
    no_space = clean_path.replace(" ", "")

    rows = query_db(
        "SELECT issuecode, title, size, pages, price, oldestdate, filledoldestdate, maintenanceteamcode "
        "FROM inducks_issue "
        "WHERE issuecode = ? OR issuecode = ? OR (publicationcode = ? AND issuenumber = ?)",
        (clean_path, no_space, pub_code, num_part)
    )
    if not rows:
        return None

    r = rows[0]
    matched_issuecode = r[0]
    existing = {
        "issuecode": matched_issuecode,
        "title": r[1] or "",
        "size": r[2] or "",
        "pages": r[3] or "",
        "price": r[4] or "",
        "oldestdate": r[5] or r[6] or "",
        "inx": r[7] or "",
        "isstrans": None,
        "cover_code": None,
        "cover_hero": None,
        "cover_title": None,
    }

    try:
        job_rows = query_db(
            "SELECT personcode, inxtransletcol FROM inducks_issuejob WHERE issuecode = ?",
            (matched_issuecode,)
        )
        for j_person, j_col in (job_rows or []):
            if j_col == 't' and j_person:
                existing["isstrans"] = j_person
            elif j_col == 'x' and j_person and not existing["inx"]:
                existing["inx"] = j_person
    except Exception:
        pass

    try:
        entry_rows = query_db(
            "SELECT entrycode, storyversioncode, position, title, reallytitle, printedhero "
            "FROM inducks_entry "
            "WHERE issuecode = ? AND (position = 'a' OR position = '' OR entrycode LIKE ?)",
            (matched_issuecode, f"{matched_issuecode}a")
        )
        if entry_rows:
            for er in entry_rows:
                pos = er[2]
                ecode = er[0]
                if pos == 'a' or ecode.endswith('a'):
                    existing["cover_code"] = er[1] or ""
                    existing["cover_title"] = er[3] or ""
                    existing["cover_hero"] = er[5] or ""
                    if existing["cover_code"] and not existing["cover_hero"]:
                        app_rows = query_db(
                            "SELECT charactercode FROM inducks_appearance WHERE storyversioncode = ? AND charactercode != '' LIMIT 1",
                            (existing["cover_code"],)
                        )
                        if app_rows:
                            existing["cover_hero"] = app_rows[0][0]
                    break
    except Exception:
        pass

    return existing


def _sanitize_bolderbast(text: str) -> str:
    if not text:
        return ""
    text = text.replace("–", "-").replace("—", "-")
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("…", "...")
    return text


def _inedit_cover_code(issue_path: str, dbi_issue_code: str) -> str:
    """Builds the standard Inducks cover storycode for an unpublished (inédit) cover
    (e.g. 'FC PM  598', 'IC TL 3701', 'GC MMB 650')."""
    if not issue_path or "/" not in issue_path:
        return "?"
    country, rest = issue_path.split("/", 1)
    m_pub = re.match(r"^([A-Za-z]+)", rest.strip()) if rest else None
    short = m_pub.group(1) if m_pub else (rest.split()[0] if rest else "")
    full_pub = f"{country}/{short}" if short else ""

    prefix = None
    if full_pub:
        try:
            rows = query_db(
                "SELECT DISTINCT substr(sv.storycode, 1, 2) "
                "FROM inducks_entry e "
                "JOIN inducks_storyversion sv ON e.storyversioncode = sv.storyversioncode "
                "JOIN inducks_issue i ON e.issuecode = i.issuecode "
                "WHERE i.publicationcode = ? AND e.position = 'a' "
                "AND length(sv.storycode) >= 3 AND substr(sv.storycode, 2, 2) = 'C '",
                (full_pub,),
            ) or []
            prefixes = [r[0] for r in rows if r and r[0]]
            if len(prefixes) == 1:
                prefix = prefixes[0]
        except Exception:
            pass

    if not prefix:
        prefix = {
            "fr": "FC", "it": "IC", "nl": "HC", "de": "DC",
            "br": "BC", "es": "EC", "gr": "GC", "pl": "PC", "tr": "TC",
        }.get(country.lower())

    if not prefix:
        return "?"

    return f"{prefix} {dbi_issue_code}"


def _format_cover_line(info: dict, issue_path: str, dbi_issue_code: str, isslet_val: str) -> str:
    """Formats the Bolderbast cover entry line ('a') with cover code, credits, and [xapp:...] if inédit."""
    cover_ec = dbi_issue_code + "a"
    reprint_of = (info.get("cover_reprint_of") or "").strip()
    is_inedit_cover = not info.get("cover_code") or info.get("cover_code") == "?"
    if reprint_of and is_inedit_cover:
        storycode = "?"
    else:
        storycode = _inedit_cover_code(issue_path, dbi_issue_code) if is_inedit_cover else info["cover_code"]

    hero_val = info.get("cover_hero") or next(
        (c["code"] for c in info.get("characters", []) if c.get("code")), ""
    )
    writ_val = "FPt" if dbi_issue_code.startswith("JM ") else ""
    art_val = "FPt" if dbi_issue_code.startswith("JM ") else ""

    tags: dict[str, str] = {}
    if reprint_of:
        tags["re"] = reprint_of
    if is_inedit_cover:
        xapp_codes = [c["code"] for c in info.get("characters", []) if c.get("code")]
        if xapp_codes:
            tags["xapp"] = ",".join(xapp_codes)
    if isslet_val:
        tags["isslet"] = isslet_val

    entry: dict = {
        "entrycode": cover_ec,
        "storycode": storycode,
        "pages": "1",
        "pagel": "c",
        "writ": writ_val,
        "art": art_val,
        "hero": hero_val[:2],
        "title": info.get("cover_title") or ("CV" if cover_ec.endswith("a") else ""),
    }
    if tags:
        entry["tags"] = tags
    return format_entry(entry) + "\n"


def _format_story_lines(stories: list[dict], dbi_issue_code: str, pages_val, positions_known: bool) -> list[str]:
    """Formats the Bolderbast story entry lines for an issue."""
    total_pages = 0
    if pages_val:
        try:
            total_pages = int(str(pages_val).strip())
        except Exception:
            pass

    current_page = 5 if "LTB" in dbi_issue_code else 1
    lines = []
    for i, story in enumerate(stories, start=1):
        start_p = story.get("start_page")
        if start_p is not None:
            current_page = int(start_p)

        page_len_str = str(story.get("pages", "")).strip()
        if positions_known and (page_len_str.isdigit() or start_p is not None):
            story_ec = f"{dbi_issue_code}{page_suffix(current_page, max(total_pages, current_page))}"
            if page_len_str.isdigit():
                current_page += int(page_len_str)
        else:
            story_ec = f"{dbi_issue_code}{chr(97 + i)}"

        c_hero = next((c["code"] for c in (story.get("characters") or []) if c.get("code")), "")
        tags: dict[str, str] = {}
        if story.get("part"):
            tags["part"] = str(story["part"])
        if story.get("characters"):
            c_codes = [c["code"] for c in story["characters"] if c.get("code")]
            if c_codes:
                tags["xapp"] = ",".join(c_codes)

        entry: dict = {
            "entrycode": story_ec,
            "storycode": (story.get("story_code", "") or story.get("code", "")).strip() or "?",
            "pages": page_len_str,
            "pagel": str(story.get("pagel") or "")[:1],
            "plot": str(story.get("plot", ""))[:4],
            "writ": str(story.get("writ", ""))[:4],
            "art": str(story.get("art", ""))[:4],
            "ink": str(story.get("ink", ""))[:4],
            "hero": (story.get("hero") or c_hero)[:2],
            "title": _sanitize_bolderbast(story.get("title", "").strip()),
        }
        if tags:
            entry["tags"] = tags
        lines.append(format_entry(entry) + "\n")
    return lines


def _apply_preindexed_metadata(preindexed: dict | None, data: dict, info: dict, override_title: bool = False) -> None:
    """Merges pre-indexed Inducks metadata into `data` and `info`."""
    if not preindexed:
        return
    if preindexed.get("title"):
        if override_title or not data.get("name") or data["name"].rstrip("!") == preindexed["title"].rstrip("!"):
            data["name"] = preindexed["title"]
    if preindexed.get("price"):
        data["price"] = preindexed["price"]
    if preindexed.get("pages") and preindexed["pages"] not in ("", "0"):
        data["pages"] = preindexed["pages"]
        info["pages_estimated"] = False
    if preindexed.get("size") and not data.get("size"):
        data["size"] = preindexed["size"]
    if preindexed.get("isstrans"):
        data["isstrans"] = preindexed["isstrans"]
    if preindexed.get("oldestdate") and not data.get("date"):
        data["date"] = preindexed["oldestdate"]
    if preindexed.get("cover_code") and (not info.get("cover_code") or info.get("cover_code") == "?"):
        info["cover_code"] = preindexed["cover_code"]
    if preindexed.get("cover_hero") and not info.get("cover_hero"):
        info["cover_hero"] = preindexed["cover_hero"]
    if preindexed.get("cover_title") and not info.get("cover_title"):
        info["cover_title"] = preindexed["cover_title"]


def _detect_cover_chars_once(info: dict, cached: list[str] | None) -> list[str] | None:
    """Runs vision character detection on info['cover_url'] at most once per issue."""
    if cached is not None or info.get("characters") or info.get("_skip_vision") or not info.get("cover_url"):
        return cached
    try:
        from inducks_dbi.vision import detect_cover_characters
        from src.utils import fetch_image_bytes
        fetched = fetch_image_bytes(info["cover_url"], timeout=10)
        if fetched and fetched[0]:
            return detect_cover_characters(fetched[0]) or []
    except Exception as e:
        print(f"  [warn] Cover vision xapp failed: {e}")
    return cached


def generate_dbi_skeleton(info: dict, publication_type: str, overrides: dict | None = None) -> str | None:
    overrides = overrides or {}
    try:
        data = resolve_metadata(info, publication_type, overrides)
        issue_path = data["issue_path"]

        preindexed = _get_preindexed_metadata(issue_path)
        _apply_preindexed_metadata(preindexed, data, info, override_title=False)

        if publication_type in ("de", "gr"):
            try:
                info["issue_path"] = issue_path
                if publication_type == "de":
                    from src.dbi.ltb_enricher import enrich_ltb_metadata
                    info = enrich_ltb_metadata(info)
                    if info.get("name"):
                        data["name"] = info["name"]
                else:
                    from src.dbi.gr_enricher import enrich_gr_metadata
                    info = enrich_gr_metadata(info)
                for key in ("date", "pages", "price"):
                    if info.get(key):
                        data[key] = info[key]
                if info.get("stories"):
                    from src.dbi.story_rules import apply_story_rules
                    info["stories"] = apply_story_rules(info["stories"])
            except Exception as e:
                label = "LTB" if publication_type == "de" else "Greek comic"
                print(f"  [warn] Failed to enrich {label}: {e}")

        if info.get("stories"):
            # Global story resolution across all countries: original-title match and first-page dHash.
            try:
                from src.dbi.story_rules import find_story_codes, resolve_stories_by_title
                resolve_stories_by_title(info["stories"])
                find_story_codes(info["stories"], issue_path)
            except Exception as e:
                print(f"  [warn] Story rules failed: {e}")

        detected_cover_chars: list[str] | None = None
        if not info.get("cover_code") and info.get("cover_url"):
            # Detect cover characters once when vision is enabled so cover lookup can use them
            # to disambiguate candidates, and reuse them for xapp if the cover remains inédit.
            detected_cover_chars = _detect_cover_chars_once(info, detected_cover_chars)
            # Check shared-story covers (dHash + character filter) and global cover embedding index.
            from src.dbi.story_rules import find_cover_code, find_cover_reprint_entry
            info["cover_code"] = find_cover_code(
                info["cover_url"], info.get("stories") or [], issue_path, cover_chars=detected_cover_chars
            )
            if not info.get("cover_code") and not info.get("cover_reprint_of"):
                re_entry = find_cover_reprint_entry(info["cover_url"], info.get("stories") or [], issue_path)
                if re_entry:
                    info["cover_reprint_of"] = re_entry

        # If the cover is still unpublished (inédit), attach xapp characters detected via vision
        if not info.get("cover_code") or info.get("cover_code") == "?":
            detected_cover_chars = _detect_cover_chars_once(info, detected_cover_chars)
            if detected_cover_chars and not info.get("characters"):
                info["characters"] = [{"code": c} for c in detected_cover_chars]

        _apply_preindexed_metadata(preindexed, data, info, override_title=True)

        name = _sanitize_bolderbast(data["name"])
        prix_raw = data["price"]
        date_raw = data["date"]
        pages_val = data["pages"]
        size_val = data["size"]
        isstrans = data["isstrans"]
        ean_val = data["ean"]

        issdate = _format_date_for_dbi(date_raw)
        if preindexed and preindexed.get("price"):
            price = preindexed["price"]
        else:
            price = _format_price_for_dbi(prix_raw)

        os.makedirs("issues", exist_ok=True)
        dbi_path = os.path.join("issues", f"{publication_type}.dbi" if publication_type in SUPPORTED_COUNTRIES and publication_type != "fr" else "fr.dbi")

        dbi_issue_code = issue_path
        for country in SUPPORTED_COUNTRIES:
            prefix = f"{country}/"
            if dbi_issue_code.startswith(prefix):
                dbi_issue_code = dbi_issue_code[3:]
                break

        # An issue code needs a number: "BIG" or "fr/UNK" alone would be an
        # entry for a whole publication, which no reviewer can place. "UNK_<id>"
        # carries the shop's product id, not an issue number: same thing.
        if not re.search(r"\d", dbi_issue_code) or dbi_issue_code.startswith("UNK"):
            print(f"  [DBI] Skipped: no Inducks issue found for {info.get('title')!r} ({issue_path})")
            return None

        isslet_val = None
        if dbi_issue_code.startswith("JM "):
            if not pages_val: pages_val = 116
            isslet_val = "B.L.A.C.K Studio"

        fields = []
        if issdate: fields.append(f"[issdate:{issdate}]")
        if price: fields.append(f"[price:{price}]")
        # A page count worked out from the last story is a lower bound, not the issue's count.
        if pages_val and not info.get("pages_estimated"): fields.append(f"[pages:{pages_val}]")
        if size_val: fields.append(f"[size:{size_val}]")
        if ean_val: fields.append(f"[EAN {ean_val}]")

        
        fields.append("[inx:-]")
        if isstrans: fields.append(f"[isstrans:{isstrans}]")

        # Bolderbast DBI spec: position 1..12 is issue code or '->          ' with [entrycode:xx]
        if len(dbi_issue_code) <= 12:
            issue_code_field = dbi_issue_code.ljust(12)
        else:
            issue_code_field = "->          "
            fields.append(f"[entrycode:{dbi_issue_code}]")

        fields_str = " ".join(fields)
        title_part = f"{name} {fields_str}".strip()

        # Bolderbast DBI spec: 'h' must be exactly on position 14
        h3_line = f"{issue_code_field} h3 {title_part}\n"
        cover_line = _format_cover_line(info, issue_path, dbi_issue_code, isslet_val)

        body_parts = [h3_line, cover_line]
        stories = info.get("stories", [])
        if stories:
            body_parts.extend(_format_story_lines(
                stories,
                dbi_issue_code,
                pages_val,
                positions_known=not info.get("page_positions_unknown"),
            ))

        content = "".join(body_parts)
        with open(dbi_path, "a", encoding="utf-8") as f:
            f.write(content)
        print(f"  [DBI] Entry added to {dbi_path} ({issue_path})")
        sort_dbi_file(dbi_path)
        return content

    except Exception as e:
        print(f"  [warn] Unable to generate DBI skeleton: {e}")
        return None
