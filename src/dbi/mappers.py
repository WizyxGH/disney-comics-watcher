import re
from inducks_dbi.accents import plain as _plain
from src.config import SUPPORTED_COUNTRIES
from src.dbi.isv_search import search_publication_code, _find_issue_by_title, issue_code

def _build_metadata(issue_path: str | None, name: str, info: dict, ean: str | None = None) -> dict:
    return {
        "issue_path": issue_path,
        "name": name,
        "price": info.get("price") or info.get("prix"),
        "date": info.get("date") or info.get("date_mise_en_vente"),
        "pages": info.get("pages"),
        "size": info.get("size"),
        "isstrans": info.get("isstrans"),
        "ean": ean
    }

def resolve_comic_metadata(info: dict, country_code: str) -> dict:
    """
    Mappeur universel de métadonnées pour les comics internationaux.
    S'appuie directement sur le moteur de recherche Inducks générique.
    """
    title = info.get("title", f"{country_code.upper()} Comic")
    book_id = str(info.get("id") or info.get("sku") or "UNK")
    clean_id = book_id.split('/')[-1]

    page_url = info.get("url")
    cover_url = info.get("cover_url") or info.get("image")
    publisher = info.get("publisher") or info.get("editeur") or info.get("editor")

    # A scraper whose source gives the Inducks code says so; the rest are searched.
    issue_path = info.get("issue_path") or search_publication_code(title, country_code, page_url=page_url, cover_url=cover_url, publisher=publisher)

    if not issue_path:
        # Repli générique d'identification inconnue
        issue_path = f"{country_code}/UNK_{clean_id[-6:]}"

    return _build_metadata(issue_path, title, info)

def resolve_magazine_metadata(info: dict, overrides: dict) -> dict:
    """Mappeur pour les magazines kiosque français."""
    codif   = info.get("codif", "")
    ov      = overrides.get(codif, {})
    inducks = ov.get("inducks")
    numero  = str(info.get("numero") or "").strip()
    name    = ov.get("name") or info.get("site_name") or info.get("titre") or info.get("title") or codif
    
    issue_path = build_inducks_path(inducks, numero) if inducks and numero else None
    if not issue_path:
        raw_title = info.get("titre") or info.get("title") or name
        issue_path = search_publication_code(
            raw_title,
            "fr",
            page_url=info.get("url"),
            cover_url=info.get("cover_url") or info.get("image")
        )

    if not issue_path:
        issue_path = "fr/UNK"

    return _build_metadata(issue_path, name, info)

def resolve_glenat_metadata(info: dict) -> dict:
    title = info.get("title", "Album Disney")
    ean_val = info.get("ean", "")
    issue_path = _build_glenat_inducks_path(
        title,
        ean=ean_val,
        collection_label=info.get("collection_label"),
        serie_label=info.get("serie_label"),
        tome_num=info.get("numero_de_tome")
    )
    return _build_metadata(issue_path, title, info, ean=ean_val)

def build_inducks_path(inducks, numero: str) -> str | None:
    if not inducks or not numero:
        return None
    try:
        numero = str(numero).strip()
        if "-" in numero:
            parts = [p.strip() for p in numero.split("-")]
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                p1, p2 = parts[0], parts[1]
                if len(p1) == len(p2) and len(p1) >= 3 and p1[:-2] == p2[:-2]:
                    num_str = f"{p1}-{p2[-2:]}"
                else:
                    num_str = f"{p1}-{p2}"
            else:
                num_str = numero
        else:
            num_str = numero

        first_part = numero.split("-")[0].strip()
        digits = "".join(filter(str.isdigit, first_part))
        if not digits:
            return None
        n = int(digits)

        if isinstance(inducks, str):
            return issue_code(f"fr/{inducks}", num_str)
        elif len(inducks) == 2:
            code, width = inducks
            return f"fr/{code}{str(n).rjust(width)}"
        elif len(inducks) == 3:
            code, width, suffix = inducks
            return f"fr/{code} {suffix}{num_str}"
        else:
            return None
    except Exception:
        return None

def _build_glenat_inducks_path(title: str, ean: str | None = None, collection_label: str | None = None, serie_label: str | None = None, tome_num: int | None = None) -> str:
    title_lower = title.lower() if title else ""
    def clean_str(s):
        return _plain((s or "").replace("’", "'").replace("‘", "'"))

    title_clean = clean_str(title)
    coll_clean = clean_str(collection_label)
    serie_clean = clean_str(serie_label)

    if tome_num is not None:
        try:
            tome_num = int(tome_num)
        except (ValueError, TypeError):
            tome_num = None

    if tome_num is None:
        tome_match = re.search(r'(?:tome|t\.)\s*(\d+)', title_lower)
        tome_num = int(tome_match.group(1)) if tome_match else None

    path = None
    if "creations originales" in coll_clean or "creations originales" in serie_clean:
        path = f"fr/DBG{str(tome_num).rjust(4)}" if tome_num is not None else "fr/DBG"
    elif any(k in title_clean for k in ("grande histoire de picsou", "grande epopee de picsou")) or "grande histoire de picsou" in serie_clean:
        path = f"fr/GHP{str(tome_num).rjust(4)}" if tome_num is not None else "fr/GHP"
    elif any(k in title_clean for k in ("ages d'or", "age d'or")) or "ages d'or" in coll_clean or "ages d'or" in serie_clean:
        if "donald" in title_clean or "donald" in serie_clean:
            path = f"fr/AODD{str(tome_num).rjust(3)}" if tome_num is not None else "fr/AODD"
        elif "mickey" in title_clean or "mickey" in serie_clean:
            path = f"fr/AODM{str(tome_num).rjust(3)}" if tome_num is not None else "fr/AODM"
        elif "picsou" in title_clean or "picsou" in serie_clean:
            path = f"fr/AODP{str(tome_num).rjust(3)}" if tome_num is not None else "fr/AODP"
        else:
            path = f"fr/AOD{str(tome_num).rjust(4)}" if tome_num is not None else "fr/AOD"
    elif "les grands heros" in coll_clean or "les grands heros" in serie_clean or "les grands heros" in title_clean:
        path = f"fr/GHD{str(tome_num).rjust(4)}" if tome_num is not None else "fr/GHD"

    if path and re.match(r'^fr/[A-Z]+$', path):
        found = _find_issue_by_title(title, "fr")
        if found:
            return found

    if path:
        return path

    return "fr/UNK"

def resolve_metadata(info: dict, publication_type: str, overrides: dict | None = None) -> dict:
    """Dispatches metadata resolution to the magazine, Glénat, or country comic mapper."""
    if publication_type in ("magazine", "fr_kiosk"):
        return resolve_magazine_metadata(info, overrides or {})
    if publication_type in SUPPORTED_COUNTRIES:
        return resolve_comic_metadata(info, publication_type)
    return resolve_glenat_metadata(info)
