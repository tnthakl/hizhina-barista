import json
import re
from pathlib import Path

PROTECTED_NAMES = set([])

def clean_name(s: str) -> str:
    if not isinstance(s, str):
        return s
    orig = s
    s = re.sub(r"\s+", " ", s).strip()
    if s in PROTECTED_NAMES:
        return s

    s = re.sub(r"([Тт]рюфел)н(ый|ая|ое|ые)", r"\1ьн\2", s)
    s = re.sub(r"(\d+\s*мл)\.", r"\1", s)
    s = re.sub(r"Тирамиссу", "Тирамису", s)
    s = re.sub(r"тирамиссу", "тирамису", s)
    s = re.sub(r"Звездное", "Звёздное", s)
    s = re.sub(r"Сендвич", "Сэндвич", s)
    s = re.sub(r"сендвич", "сэндвич", s)
    s = re.sub(r"Пинаколада", "Пина колада", s)
    s = re.sub(r"(\d+)\s*лет\b", r"\1 лет", s)
    s = re.sub(r"^Лимонад\s+350\s*мл\.?$", "Лимонад", s, flags=re.I)
    s = re.sub(r"\s+ветчина\s+сыр$", " ветчина-сыр", s, flags=re.I)

    if s.count('"') % 2 == 1:
        s = s + '"'
    if s.count("«") > s.count("»"):
        s = s + "»"

    def _quote_repl(m):
        inner = m.group(1).strip()
        if inner:
            inner = inner[0].upper() + inner[1:]
        return "«" + inner + "»"

    def _guil_repl(m):
        inner = m.group(1).strip()
        if inner:
            inner = inner[0].upper() + inner[1:]
        return "«" + inner + "»"

    s = re.sub(r'"([^"]+)"', _quote_repl, s)
    s = re.sub(r'«([^»]+)»', _guil_repl, s)
    if s == "Блинчик Сливочная вишня":
        s = "Блинчик «Сливочная вишня»"
    return re.sub(r"\s+", " ", s).strip() or orig

def clean_lbl(s: str) -> str:
    if not isinstance(s, str):
        return s
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(\d+)\s*(мл|гр|кг|г|л)\.?\b", r"\1 \2", s)
    s = re.sub(r"\s*•\s*", " • ", s)
    return re.sub(r"\s+", " ", s).strip()

def clean_desc(s: str) -> str:
    if not isinstance(s, str):
        return s
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace(" - ", " — ")
    if s.endswith("..."):
        s = s[:-3] + "…"
    return s

def normalize_file(path: Path = Path("menu.json")) -> tuple:
    raw = json.loads(path.read_text(encoding="utf-8"))
    cats = raw if isinstance(raw, list) else raw.get("categories") or raw.get("rows") or []
    changed = 0
    total = 0
    for cat in cats:
        if not isinstance(cat, dict):
            continue
        for it in cat.get("items") or []:
            if not isinstance(it, dict):
                continue
            total += 1
            if "name" in it and isinstance(it["name"], str):
                nn = clean_name(it["name"])
                if nn != it["name"]:
                    it["name"] = nn
                    changed += 1
            for dk in ("desc", "description"):
                if dk in it and isinstance(it[dk], str):
                    nd = clean_desc(it[dk])
                    if nd != it[dk]:
                        it[dk] = nd
                        changed += 1
            for v in it.get("vars") or []:
                if isinstance(v, dict) and isinstance(v.get("lbl"), str):
                    nl = clean_lbl(v["lbl"])
                    if nl != v["lbl"]:
                        v["lbl"] = nl
                        changed += 1
    NO_DISCOUNT_CAT_GUIDS = {
        "8b83d72f-f40a-437b-beac-1e8d979464a0",  # Авторское меню
        "df2ee421-54d1-40eb-9989-6e82b1bf6632",  # Летнее меню
        "ae10ef4a-4841-4618-a0ca-b3eff5c298d6",  # Кондитерка и съестное
        "febb25a5-bb0b-4d69-af5a-3adae413f93b",  # Прочее
    }
    NO_DISCOUNT_CAT_NAMES = {"авторское меню", "летнее меню", "кондитерка и съестное", "прочее"}
    for _cat in cats:
        if not isinstance(_cat, dict):
            continue
        _cg = str(_cat.get("guid") or _cat.get("id") or "").strip().lower()
        _cn = re.sub(r"\s+", " ", str(_cat.get("name") or "")).strip().lower()
        _allow = not (_cg in NO_DISCOUNT_CAT_GUIDS or _cn in NO_DISCOUNT_CAT_NAMES or "кондитерка" in _cn)
        for _it in _cat.get("items") or []:
            if not isinstance(_it, dict):
                continue
            if "disc" in _it and _it["disc"] != _allow:
                _it["disc"] = _allow
                changed += 1
            for _v in _it.get("vars") or []:
                if isinstance(_v, dict) and _v.get("disc") != _allow:
                    _v["disc"] = _allow
                    changed += 1
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return len(cats), total, changed

if __name__ == "__main__":
    c, t, ch = normalize_file()
    print(f"[OK] normalize_menu.py: разделов={c}, позиций={t}, исправлено полей={ch}")
