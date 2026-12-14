import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOKEN = os.environ.get("YTIMES_TOKEN", "").strip()
if not TOKEN:
    print("[ERR] Переменная YTIMES_TOKEN не задана.")
    sys.exit(1)

ENDPOINTS = [
    ("https://api.ytimes.ru/ex/v1/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://api.ytimes.ru/api/v1/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://api.ytimes.ru/v1/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://api.ytimes.ru/api/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://ytimes.ru/api/v1/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://ytimes.ru/api/menu", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://api.ytimes.ru/ex/v1/nomenclature", {"Authorization": f"Bearer {TOKEN}"}),
    ("https://api.ytimes.ru/api/v1/nomenclature", {"Authorization": f"Bearer {TOKEN}"}),
    (f"https://api.ytimes.ru/api/menu?token={TOKEN}", {}),
    (f"https://ytimes.ru/api/menu?token={TOKEN}", {}),
]

NY_WORDS = (
    "новогод", "мандарин", "имбирн", "прянич", "хвойн",
    "глинтвейн", "елов", "зимн", "рождеств", "снежн"
)


def norm_name(s: str) -> str:
    return re.sub(r"[^a-zа-яё0-9]+", "", str(s or "").lower())


def load_local_photo_maps():
    p = Path("index.html")
    if not p.exists():
        return {}, {}
    html = p.read_text(encoding="utf-8")

    photo_dict = {}
    pm = re.search(r'\b(?:const|let|var)\s+PHOTO\s*=\s*\{(.*?)\};', html, re.DOTALL)
    if pm:
        for k, v in re.findall(r'(\w+)\s*:\s*["\']([^"\']+)["\']', pm.group(1)):
            photo_dict[k] = v

    by_guid = {}
    by_name = {}
    for m in re.finditer(
        r'guid\s*:\s*["\']([^"\']+)["\'][^}]*?name\s*:\s*["\']([^"\']+)["\'][^}]*?img\s*:\s*(?:PHOTO\.(\w+)|["\']([^"\']+)["\'])',
        html,
        re.DOTALL
    ):
        guid, name, p_key, p_raw = m.groups()
        resolved = photo_dict.get(p_key, "") if p_key else (p_raw or "")
        if resolved:
            by_guid[guid] = resolved
            by_name[norm_name(name)] = resolved
    return by_guid, by_name


def fetch_ytimes_payload():
    ctx = ssl.create_default_context()
    last_err = None
    for url, extra_headers in ENDPOINTS:
        headers = {
            "Accept": "application/json",
            "User-Agent": "HizhinaBaristaSync/1.0",
            **extra_headers,
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                safe_url = url.split("?")[0]
                print(f"[OK] Получен ответ от {safe_url} (HTTP {resp.status})")
                return data
        except urllib.error.HTTPError as e:
            safe_url = url.split("?")[0]
            body = e.read().decode("utf-8", errors="replace")[:160]
            last_err = f"HTTP {e.code} на {safe_url}: {body}"
        except Exception as e:
            safe_url = url.split("?")[0]
            last_err = f"{type(e).__name__} на {safe_url}: {e}"
    raise RuntimeError(last_err or "Ни один endpoint YTimes не ответил")


def is_stopped(obj: dict) -> bool:
    for k in ("isStop", "stopped", "inStop", "inStopList", "hidden", "isHidden", "deleted", "isDeleted", "archived"):
        if obj.get(k) is True:
            return True
    if obj.get("active") is False or obj.get("isActive") is False or obj.get("available") is False:
        return True
    return False


def extract_categories(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("categories", "menu", "groups", "sections", "items", "result", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                nested = extract_categories(val)
                if nested:
                    return nested
    return []


def map_menu(payload, by_guid, by_name):
    raw_cats = extract_categories(payload)
    if not raw_cats:
        keys = list(payload.keys()) if isinstance(payload, dict) else type(payload).__name__
        raise ValueError(f"Не найдены категории в ответе YTimes. Ключи ответа: {keys}")

    # Если YTimes вернул плоский список товаров с полем category / groupName
    if raw_cats and isinstance(raw_cats[0], dict) and "items" not in raw_cats[0] and "products" not in raw_cats[0] and "goods" not in raw_cats[0]:
        grouped = {}
        for row in raw_cats:
            c_name = row.get("categoryName") or row.get("groupName") or row.get("category") or "Меню"
            c_guid = row.get("categoryGuid") or row.get("groupId") or f"cat-{norm_name(c_name)}"
            grouped.setdefault(c_guid, {"guid": str(c_guid), "name": str(c_name), "items": []})["items"].append(row)
        raw_cats = list(grouped.values())

    mapped_cats = []
    for cat in raw_cats:
        if not isinstance(cat, dict) or is_stopped(cat):
            continue
        c_guid = str(cat.get("guid") or cat.get("id") or cat.get("uuid") or norm_name(cat.get("name", "cat")))
        c_name = str(cat.get("name") or cat.get("title") or "Раздел").strip()
        raw_items = cat.get("items") or cat.get("products") or cat.get("goods") or cat.get("dishes") or []

        items_out = []
        for it in raw_items:
            if not isinstance(it, dict) or is_stopped(it):
                continue
            i_guid = str(it.get("guid") or it.get("id") or it.get("uuid") or "")
            i_name = str(it.get("name") or it.get("title") or "").strip()
            if not i_name:
                continue

            desc = str(it.get("desc") or it.get("description") or it.get("composition") or "").strip()

            # Фото: приоритет у загруженного в YTimes фото (например, десертов), иначе — локальное фото кофейни
            remote_img = ""
            for img_key in ("imageUrl", "image_url", "image", "img", "photo", "picture", "thumbnail"):
                v = it.get(img_key)
                if isinstance(v, str) and v.strip():
                    remote_img = v.strip()
                    break
                if isinstance(v, dict) and v.get("url"):
                    remote_img = str(v["url"]).strip()
                    break
            img = remote_img or by_guid.get(i_guid) or by_name.get(norm_name(i_name)) or "img/logo_fallback.webp"

            # Варианты объёма и цены
            raw_vars = it.get("vars") or it.get("variants") or it.get("sizes") or it.get("modifications") or []
            vars_out = []
            if isinstance(raw_vars, list) and raw_vars:
                for vr in raw_vars:
                    if not isinstance(vr, dict) or is_stopped(vr):
                        continue
                    price = vr.get("p") if vr.get("p") is not None else (vr.get("price") or vr.get("cost") or 0)
                    price = int(round(float(price)))
                    if price <= 0:
                        continue
                    ml = int(vr.get("ml") or vr.get("volume") or vr.get("weight") or 0)
                    lbl = str(vr.get("lbl") or vr.get("name") or vr.get("title") or (f"{ml} мл" if ml > 0 else "Порция")).strip()
                    in_g = str(vr.get("inG") or vr.get("guid") or vr.get("id") or i_guid)
                    to_g = str(vr.get("toG") or in_g)
                    vars_out.append({
                        "ml": ml,
                        "lbl": lbl,
                        "p": price,
                        "disc": bool(vr.get("disc", True)),
                        "inG": in_g,
                        "toG": to_g,
                    })
            else:
                price = it.get("price") if it.get("price") is not None else (it.get("p") or it.get("cost") or 0)
                price = int(round(float(price)))
                if price > 0:
                    ml = int(it.get("ml") or it.get("volume") or it.get("weight") or 0)
                    lbl = f"{ml} мл" if ml > 0 else "Порция"
                    vars_out.append({
                        "ml": ml,
                        "lbl": lbl,
                        "p": price,
                        "disc": True,
                        "inG": i_guid,
                        "toG": i_guid,
                    })

            if not vars_out:
                continue

            tags = list(it.get("tags") or [])
            low_full = f"{c_name} {i_name}".lower()
            if any(w in low_full for w in NY_WORDS) and "NEWYEAR" not in tags:
                tags.append("NEWYEAR")

            items_out.append({
                "guid": i_guid or f"item-{norm_name(i_name)}",
                "name": i_name,
                "img": img,
                "tags": tags,
                "desc": desc,
                "vars": vars_out,
            })

        if items_out:
            mapped_cats.append({
                "guid": c_guid,
                "name": c_name,
                "items": items_out,
            })

    # Новогоднее меню поднимаем на первое место витрины
    mapped_cats.sort(key=lambda c: 0 if any(w in c["name"].lower() for w in NY_WORDS) else 1)
    return mapped_cats


def main():
    by_guid, by_name = load_local_photo_maps()
    payload = fetch_ytimes_payload()
    categories = map_menu(payload, by_guid, by_name)
    total_items = sum(len(c["items"]) for c in categories)
    if total_items == 0:
        raise RuntimeError("Выгрузка пуста (0 активных позиций) — текущий menu.json сохранён без изменений.")

    Path("menu.json").write_text(json.dumps(categories, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Синхронизировано разделов: {len(categories)}, активных позиций: {total_items}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[WARN] Синхронизация не завершена: {exc}")
        sys.exit(1)
