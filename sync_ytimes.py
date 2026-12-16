import html
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TOKEN = os.environ.get("YTIMES_TOKEN", "").strip()
SHOP_GUID = os.environ.get("YTIMES_SHOP_GUID", "e98b1863-786a-4ca7-9f2a-05c7ba25c2b5").strip()
API_URL = f"https://api.ytimes.ru/ex/menu/item/list?shopGuid={SHOP_GUID}"

if not TOKEN:
    print("[ERR] Переменная YTIMES_TOKEN не задана.")
    sys.exit(1)

SEASON_WORDS = (
    "зимн", "новогод", "мандарин", "имбирн", "прянич",
    "хвойн", "глинтвейн", "елов", "рождеств", "снежн"
)


def norm_name(s: str) -> str:
    s = re.sub(r"[^a-zа-яё0-9]+", "", str(s or "").lower()); return re.sub(r"([а-яё])\1+", r"\1", s)


def clean_cat_name(name: str) -> str:
    s = re.sub(r"\s+", " ", str(name or "")).strip().rstrip(".")
    s = s.replace("сьестн", "съестн").replace("Сьестн", "Съестн")
    if s:
        s = s[0].upper() + s[1:]
    return s or "Меню"


def clean_desc(raw: str) -> str:
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"</li>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def load_index_metadata():
    p = Path("index.html")
    if not p.exists():
        return {}, {}
    src = p.read_text(encoding="utf-8")

    photo_dict = {}
    pm = re.search(r"\b(?:const|let|var)\s+PHOTO\s*=\s*\{(.*?)\};", src, re.DOTALL)
    if pm:
        for k, v in re.findall(r'(\w+)\s*:\s*["\']([^"\']+)["\']', pm.group(1)):
            photo_dict[k] = v

    by_guid = {}
    by_name = {}
    for chunk in re.split(r'(?=\bguid\s*:)', src):
        if "vars:" not in chunk and "vars :" not in chunk:
            continue
        gm = re.search(r'\bguid\s*:\s*["\']([^"\']+)["\']', chunk)
        nm = re.search(r'\bname\s*:\s*["\']([^"\']+)["\']', chunk)
        if not gm or not nm:
            continue
        guid, name = gm.group(1), nm.group(1)
        body = chunk.split("vars", 1)[0]
        meta = {}

        im = re.search(r'\bimg\s*:\s*(?:PHOTO\.(\w+)|["\']([^"\']+)["\'])', body)
        if im:
            p_key, p_raw = im.groups()
            resolved = photo_dict.get(p_key, "") if p_key else (p_raw or "")
            if resolved:
                meta["img"] = resolved

        tm = re.search(r'\btags\s*:\s*\[([^\]]*)\]', body)
        if tm:
            meta["tags"] = re.findall(r'["\']([^"\']+)["\']', tm.group(1))

        tsm = re.search(r'\btaste\s*:\s*\[([^\]]*)\]', body)
        if tsm:
            nums = [int(x.strip()) for x in tsm.group(1).split(",") if x.strip().isdigit()]
            if len(nums) == 3:
                meta["taste"] = nums

        idm = re.search(r'\bisDrink\s*:\s*(true|false)', body)
        if idm:
            meta["isDrink"] = (idm.group(1) == "true")

        dm = re.search(r'\bdesc\s*:\s*["\']([^"\']*)["\']', body)
        if dm and dm.group(1).strip():
            meta["desc"] = dm.group(1).strip()

        by_guid[guid] = meta
        by_name[norm_name(name)] = meta

    return by_guid, by_name


def cache_image(image_link: str, item_guid: str, ctx: ssl.SSLContext) -> str:
    if not image_link or not isinstance(image_link, str):
        return ""
    url = image_link.strip()
    if not url.startswith("http"):
        return url

    parsed = urllib.parse.urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"

    safe_id = re.sub(r"[^a-zA-Z0-9]", "", item_guid or "") or re.sub(r"[^a-zA-Z0-9]", "", Path(parsed.path).stem)
    img_dir = Path("img")
    img_dir.mkdir(parents=True, exist_ok=True)
    local_path = img_dir / f"yt_{safe_id}{ext}"

    if local_path.exists() and local_path.stat().st_size > 0:
        return local_path.as_posix()

    req = urllib.request.Request(url, headers={"User-Agent": "HizhinaBaristaSync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            data = resp.read()
            if data:
                local_path.write_bytes(data)
                return local_path.as_posix()
    except Exception as e:
        print(f"[WARN] Не удалось скачать фото {url}: {e}")
    return url


def is_stopped(node: dict) -> bool:
    for k in ("isStop", "stopped", "inStop", "inStopList", "hidden", "isHidden", "deleted", "isDeleted", "archived"):
        if node.get(k) is True:
            return True
    if node.get("active") is False or node.get("isActive") is False or node.get("available") is False:
        return True
    return False


def build_variants(node: dict, is_good: bool):
    item_guid = str(node.get("guid") or "")
    if is_good:
        raw_p = node.get("price")
        if raw_p is None:
            return []
        price = int(round(float(raw_p)))
        if price <= 0:
            return []
        return [{
            "ml": 0,
            "lbl": "1 шт",
            "p": price,
            "disc": True,
            "inG": item_guid,
            "toG": item_guid,
        }]

    type_list = node.get("typeList") or []
    if not type_list:
        raw_p = node.get("price")
        if raw_p is not None and float(raw_p) > 0:
            return [{
                "ml": 0,
                "lbl": "Стандарт",
                "p": int(round(float(raw_p))),
                "disc": True,
                "inG": item_guid,
                "toG": item_guid,
            }]
        return []

    grouped = {}
    order = []
    for vr in type_list:
        if not isinstance(vr, dict) or is_stopped(vr):
            continue
        raw_p = vr.get("price")
        if raw_p is None:
            continue
        price = int(round(float(raw_p)))
        if price <= 0:
            continue

        lbl = str(vr.get("name") or "Стандарт").strip()
        key = lbl.lower()
        if key not in grouped:
            ml_match = re.search(r"(\d+)\s*мл", lbl, re.I)
            ml = int(ml_match.group(1)) if ml_match else 0
            grouped[key] = {
                "ml": ml,
                "lbl": lbl,
                "p": price,
                "disc": True,
                "inG": "",
                "toG": "",
            }
            order.append(key)

        v_guid = str(vr.get("guid") or item_guid)
        is_togo = vr.get("isTogo")
        if is_togo is False:
            grouped[key]["inG"] = v_guid
            grouped[key]["p"] = price
        elif is_togo is True:
            grouped[key]["toG"] = v_guid
            if not grouped[key]["inG"]:
                grouped[key]["p"] = price
        else:
            grouped[key]["inG"] = v_guid
            grouped[key]["toG"] = v_guid

    variants = []
    for key in order:
        v = grouped[key]
        if not v["inG"]:
            v["inG"] = v["toG"] or item_guid
        if not v["toG"]:
            v["toG"] = v["inG"] or item_guid
        variants.append(v)

    variants.sort(key=lambda x: (x["ml"], x["p"]))
    return variants


def collect_section_items(node: dict, cat_name: str, by_guid: dict, by_name: dict, ctx: ssl.SSLContext, out: list):
    if not isinstance(node, dict) or is_stopped(node):
        return

    for sub in sorted(node.get("categoryList") or [], key=lambda x: x.get("priority", 999999)):
        collect_section_items(sub, cat_name, by_guid, by_name, ctx, out)

    entries = []
    for it in sorted(node.get("itemList") or [], key=lambda x: x.get("priority", 999999)):
        entries.append((it, False))
    for gd in sorted(node.get("goodsList") or [], key=lambda x: x.get("priority", 999999)):
        entries.append((gd, True))

    for raw_item, is_good in entries:
        if not isinstance(raw_item, dict) or is_stopped(raw_item):
            continue
        guid = str(raw_item.get("guid") or "").strip()
        raw_name = re.sub(r"\s+", " ", str(raw_item.get("name") or "")).strip()
        if not guid or not raw_name:
            continue

        display_name = raw_name[0].upper() + raw_name[1:]
        variants = build_variants(raw_item, is_good=is_good)
        if not variants:
            continue

        meta = by_guid.get(guid) or by_name.get(norm_name(raw_name)) or {}

        cached_img = cache_image(raw_item.get("imageLink") or "", guid, ctx)
        img = cached_img or meta.get("img") or "img/cappuccino.webp"

        desc = clean_desc(raw_item.get("description") or "") or meta.get("desc") or ""

        tags = list(meta.get("tags") or [])
        low_check = f"{cat_name} {display_name}".lower()
        if any(w in low_check for w in SEASON_WORDS) and "NEWYEAR" not in tags:
            tags.append("NEWYEAR")

        is_drink = meta["isDrink"] if "isDrink" in meta else (not is_good)
        item_obj = {
            "guid": guid,
            "name": display_name,
            "img": img,
            "tags": tags,
            "isDrink": is_drink,
            "desc": desc,
            "vars": variants,
        }
        if "taste" in meta:
            item_obj["taste"] = meta["taste"]
        elif is_drink:
            item_obj["taste"] = [50, 50, 50]

        out.append(item_obj)


def main():
    ctx = ssl.create_default_context()
    req = urllib.request.Request(
        API_URL,
        headers={
            "Accept": "application/json",
            "Authorization": TOKEN,
            "User-Agent": "HizhinaBaristaSync/1.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="replace"))

    if not payload.get("success"):
        raise RuntimeError(f"Ошибка API YTimes: {payload.get('error')}")

    rows = sorted(payload.get("rows") or [], key=lambda x: x.get("priority", 999999))
    by_guid, by_name = load_index_metadata()

    categories = []
    for sec in rows:
        if not isinstance(sec, dict) or is_stopped(sec):
            continue
        c_guid = str(sec.get("guid") or "").strip()
        c_name = clean_cat_name(sec.get("name") or "")
        items = []
        collect_section_items(sec, c_name, by_guid, by_name, ctx, items)
        if items:
            categories.append({
                "guid": c_guid,
                "name": c_name,
                "items": items,
            })

    total_items = sum(len(c["items"]) for c in categories)
    if total_items == 0:
        raise RuntimeError("Выгрузка вернула 0 активных позиций — menu.json не перезаписан.")

    Path("menu.json").write_text(
        json.dumps(categories, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Синхронизировано разделов: {len(categories)}, активных позиций: {total_items}")
    for c in categories:
        print(f"  • {c['name']}: {len(c['items'])} поз.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERR] {exc}")
        sys.exit(1)
