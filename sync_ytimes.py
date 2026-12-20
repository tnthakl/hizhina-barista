import hashlib
import html
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TOKEN = os.environ.get("YTIMES_TOKEN", "").strip()
SHOP_GUID = os.environ.get("YTIMES_SHOP_GUID", "e98b1863-786a-4ca7-9f2a-05c7ba25c2b5").strip()
if not re.fullmatch(r"[0-9a-fA-F-]{8,64}", SHOP_GUID):
    print("[ERR] Некорректный формат YTIMES_SHOP_GUID.")
    sys.exit(1)
API_URL = f"https://api.ytimes.ru/ex/menu/item/list?shopGuid={urllib.parse.quote(SHOP_GUID, safe='-')}"
MAX_IMG_BYTES = 5 * 1024 * 1024
MAX_JSON_BYTES = 10 * 1024 * 1024

if not TOKEN:
    print("[ERR] Переменная YTIMES_TOKEN не задана.")
    sys.exit(1)

SEASON_WORDS = (
    "зимн", "новогод", "мандарин в шоколаде", "имбирн", "прянич",
    "хвойн", "глинтвейн", "елов", "рождеств", "снежн"
)


def norm_name(s: str) -> str:
    s = str(s or "").lower().replace("ё", "е").replace("э", "е")
    s = re.sub(r"[^a-zа-я0-9]+", "", s)
    return re.sub(r"([а-я])\1+", r"\1", s)


def clean_item_name(raw: str) -> str:
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    if len(s) >= 2 and s[0] in ('"«„“' + "'") and s[-1] in ('"»”“' + "'") and '"' not in s[1:-1]:
        s = s[1:-1].strip()
    tea_match = re.match(r'^["\'«„“]?чай["\'»”“]?\s+["\'«„“]?(.*?)["\'»”“]?$', s, re.IGNORECASE)
    if tea_match:
        sub = re.sub(r'^["\'«„“]+|["\'»”“]+$', "", tea_match.group(1)).strip()
        if sub:
            sub = sub[0].upper() + sub[1:]
            return f'Чай "{sub}"'
    if s:
        s = s[0].upper() + s[1:]
    return s


RAW_PHOTO_MAP = {
    "Капучино": "img/cappuccino.webp",
    "Латте": "img/latte.webp",
    "Какао": "img/cocoa.webp",
    "Эспрессо": "img/espresso.webp",
    "Лимонад 350 мл.": "img/lemonade.webp",
    "Горячий шоколад": "img/hot_chocolate.webp",
    "Бэбичино": "img/babyccino.webp",
    "Американо": "img/americano.webp",
    "Раф": "img/raf_classic.webp",
    "Мокачино": "img/mochaccino.webp",
    "Матча латте": "img/matcha_latte.webp",
    "Свежесваренный кофе (фильтр)": "img/filter_coffee.webp",
    "Флет Уайт": "img/flatwhite.webp",
    'Чай "клюква-апельсин-корица"': "img/tea_cranberry.webp",
    'Чай "бергамот"': "img/tea_earlgrey.webp",
    'Чай "Манговый улун"': "img/tea_mango_ool.webp",
    'Чай "мандарин-базилик"': "img/tea_mandarin.webp",
    'Чай "Молочный улун"': "img/tea_milk_oolong.webp",
    'Чай "Пуэр 5лет"': "img/tea_puer.webp",
    'Чай "Рудольф"': "img/tea_rudolf.webp",
    'Чай "Сенча"': "img/tea_sencha.webp",
    'Чай "Таёжный сбор"': "img/tea_taiga.webp",
    'Чай "Фруктовый"': "img/tea_fruit.webp",
    'Чай "Цейлонский"': "img/tea_ceylon.webp",
    'Чай "Чабрец"': "img/tea_thyme.webp",
    'Чай "Лемонграсс-имбирь"': "img/tea_lemongrass.webp",
    'Чай "Облепиха-лимон-имбирь"': "img/tea_seabuck.webp",
    'Чай "Бергамот-ежевика"': "img/tea_berg_berry.webp",
    'Чай "Пинаколада"': "img/tea_pinacolada.webp",
    "Смузи": "img/smoothie.webp",
    "Апельсиновый фреш": "img/fresh_orange.webp",
    "Морковно-яблочный фреш": "img/fresh_carrot.webp",
    "Вайт мокачино": "img/white_mocha.webp",
    "Бамбл": "img/bumble.webp",
    "Раф с халвой": "img/raf_halva.webp",
    "Арахисовый раф": "img/raf_peanut.webp",
    "Кокосовый раф": "img/raf_coconut.webp",
    "Банановый раф": "img/raf_banana.webp",
    "Миндальный раф": "img/raf_almond.webp",
    "Как Паша любит": "img/pasha_special_v2.webp",
    "Кофе-тюр": "img/coffee_tur.webp",
    "Медовик трюфелный": "img/medovik_truffle_real.jpg",
    "Медовик трюфельный": "img/medovik_truffle_real.jpg",
    "Прага": "img/praga_cake_real.jpg",
    "Пицца": "img/mini_pizza_real.jpg",
    "Запеканка творожная": "img/zapekanka_real.jpg",
    "Кекс Лимонный": "img/keks_lemon_real.jpg",
    "Звездное с дом. кремом": "img/star_cream_real.jpg",
    'Блинчик "Жульен"': "img/blinchik_julien_real.jpg",
    "Сендвич ветчина сыр": "img/sandwich_ham.webp",
    "Сендвич с тунцом": "img/sandwich_tuna.webp",
    "Сюрприз с дом. кремом": "img/surprise_cream_real.jpg",
    "Тирамиссу домашний": "img/tiramisu.webp",
    "Альтернативное молоко": "img/alt_milk_real.jpg",
    "Шоколадка": "img/chocolate_mini.webp",
    "Сироп": "img/syrup_real.jpg",
    "Батончик протеиновый": "img/protein_bar.webp",
    "Маршмеллоу": "img/marshmallow_real.jpg",
    "Дрип кофе": "img/drip_coffee.webp",
    "Медовые зерновые плитки": "img/honey_tiles.webp",
    "Кофе": "img/beans_1kg.webp",
    "Рождественский латте": "img/christmas_latte_card_v2.jpg",
    "Мандарин в шоколаде": "img/mandarin_chocolate_card.jpg",
    'Какао "клюква в шоколаде"': "img/cocoa_cranberry_card.jpg",
    'Глинтвейн "зимний вечер"': "img/mulled_wine_winter_card.jpg",
    "Блинчик Сливочная вишня": "img/blinchik_cherry_real.jpg",
    "Рулет малина": "img/roll_raspberry_real.jpg",
    "Торт Трюфель": "img/truffle_cake_real.jpg",
}
EXACT_PHOTO_MAP = {norm_name(k): v for k, v in RAW_PHOTO_MAP.items()}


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
    for _ in range(3):
        unesc = html.unescape(s)
        if unesc == s:
            break
        s = unesc
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"</li>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("<", "").replace(">", "")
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
        for k, v in re.findall(r'["\']?(\w+)["\']?\s*:\s*["\']([^"\']+)["\']', pm.group(1)):
            photo_dict[k] = v

    by_guid = {}
    by_name = {}
    for vm in re.finditer(r"\bvars\s*:\s*\[", src):
        start = src.rfind("{", max(0, vm.start() - 1200), vm.start())
        end = src.find("]", vm.end())
        if start == -1 or end == -1:
            continue
        block = src[start:end + 1]

        nm = re.search(r'\bname\s*:\s*["\']([^"\']+)["\']', block)
        if not nm:
            continue
        name = nm.group(1)
        meta = {}

        im = re.search(r'\bimg\s*:\s*(?:PHOTO\.(\w+)|PHOTO\[["\'](\w+)["\']\]|["\']([^"\']+)["\'])', block)
        if im:
            p_dot, p_brk, p_raw = im.groups()
            key = p_dot or p_brk
            resolved = photo_dict.get(key, "") if key else (p_raw or "")
            if resolved:
                meta["img"] = resolved

        tm = re.search(r"\btags\s*:\s*\[([^\]]*)\]", block)
        if tm:
            meta["tags"] = re.findall(r'["\']([^"\']+)["\']', tm.group(1))

        tsm = re.search(r"\btaste\s*:\s*\[([^\]]*)\]", block)
        if tsm:
            nums = [int(x.strip()) for x in tsm.group(1).split(",") if x.strip().isdigit()]
            if len(nums) == 3:
                meta["taste"] = nums

        idm = re.search(r"\bisDrink\s*:\s*(true|false)", block)
        if idm:
            meta["isDrink"] = (idm.group(1) == "true")

        dm = re.search(r'\bdesc\s*:\s*["\']([^"\']*)["\']', block)
        if dm and dm.group(1).strip():
            meta["desc"] = dm.group(1).strip()

        by_name[norm_name(name)] = meta
        for g in re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", block, re.I):
            by_guid[g.lower()] = meta

    return by_guid, by_name


def is_safe_https_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    port = parsed.port or 443
    if port != 443:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


def detect_image_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


def is_safe_local_img(path_str: str) -> bool:
    if not path_str or not isinstance(path_str, str):
        return False
    if any(ch in path_str for ch in ("?", "#", "\\", "\x00")):
        return False
    p = Path(path_str)
    if p.is_absolute() or p.suffix.lower() not in (".webp", ".jpg", ".jpeg", ".png"):
        return False
    try:
        base = Path("img").resolve()
        resolved = p.resolve()
        resolved.relative_to(base)
        return resolved.is_file() and resolved.stat().st_size > 0
    except Exception:
        return False


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        hops = getattr(req, "_safe_hops", 0)
        if hops >= 2:
            raise urllib.error.HTTPError(newurl, code, "Too many redirects", headers, fp)
        target = urllib.parse.urljoin(req.full_url, newurl)
        if not is_safe_https_url(target):
            raise urllib.error.HTTPError(target, 403, "Blocked unsafe redirect", headers, fp)
        new_req = super().redirect_request(req, fp, code, msg, headers, target)
        if new_req is not None:
            new_req._safe_hops = hops + 1
        return new_req


def cache_image(image_link: str, item_guid: str, ctx: ssl.SSLContext) -> str:
    if not image_link or not isinstance(image_link, str):
        return ""
    url = image_link.strip()
    if not is_safe_https_url(url):
        return ""

    safe_id = re.sub(r"[^a-zA-Z0-9]", "", item_guid or "")[:48]
    if not safe_id:
        safe_id = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    img_dir = Path("img")
    img_dir.mkdir(parents=True, exist_ok=True)

    for cand_ext in (".webp", ".jpg", ".png"):
        cand = img_dir / f"yt_{safe_id}{cand_ext}"
        if cand.exists() and cand.stat().st_size > 500:
            return cand.as_posix()

    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        SafeRedirectHandler(),
    )
    req = urllib.request.Request(url, headers={"User-Agent": "HizhinaBaristaSync/1.0"})
    try:
        with opener.open(req, timeout=15) as resp:
            data = resp.read(MAX_IMG_BYTES + 1)
            if not data or len(data) <= 500 or len(data) > MAX_IMG_BYTES:
                return ""
            ext = detect_image_ext(data)
            if not ext:
                return ""
            local_path = img_dir / f"yt_{safe_id}{ext}"
            tmp_path = local_path.with_suffix(ext + ".tmp")
            tmp_path.write_bytes(data)
            tmp_path.replace(local_path)
            return local_path.as_posix()
    except Exception:
        return ""


def is_stopped(node: dict) -> bool:
    for k in ("isStop", "stopped", "inStop", "inStopList", "hidden", "isHidden", "deleted", "isDeleted", "archived"):
        if node.get(k) is True:
            return True
    if node.get("active") is False or node.get("isActive") is False or node.get("available") is False:
        return True
    return False


def parse_price(raw_p) -> int:
    if raw_p is None or isinstance(raw_p, bool):
        return 0
    try:
        p = int(round(float(str(raw_p).strip().replace(",", "."))))
        return p if p > 0 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def build_variants(node: dict, is_good: bool):
    item_guid = str(node.get("guid") or "")
    if is_good:
        price = parse_price(node.get("price"))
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
        price = parse_price(node.get("price"))
        if price > 0:
            return [{
                "ml": 0,
                "lbl": "Стандарт",
                "p": price,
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
        price = parse_price(vr.get("price"))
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

        display_name = clean_item_name(raw_name)
        variants = build_variants(raw_item, is_good=is_good)
        if not variants:
            continue

        n_key = norm_name(display_name)
        meta = by_guid.get(guid.lower()) or by_name.get(n_key) or {}
        if not meta:
            for vr in variants:
                meta = by_guid.get(vr["inG"].lower()) or by_guid.get(vr["toG"].lower()) or {}
                if meta:
                    break

        local_hd = EXACT_PHOTO_MAP.get(n_key) or meta.get("img") or ""
        if is_safe_local_img(local_hd):
            img = local_hd
        else:
            cached_img = cache_image(raw_item.get("imageLink") or "", guid, ctx)
            img = cached_img or "img/cappuccino.webp"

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
        raw_bytes = resp.read(MAX_JSON_BYTES + 1)
        if len(raw_bytes) > MAX_JSON_BYTES:
            raise RuntimeError("Ответ API YTimes превысил лимит размера.")
        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))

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

    out_path = Path("menu.json")
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(categories, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(out_path)
    print(f"[OK] Синхронизировано разделов: {len(categories)}, активных позиций: {total_items}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERR] {exc}")
        sys.exit(1)
