import re, shutil
from pathlib import Path

STOP_GUIDS = {
    "287e5894-2abc-4e01-87a0-90b7b13cc86a",
    "d72298b2-504f-4b9d-834d-fb8154ef8d35",
    "1354ff96-2067-4d26-8a94-cd74051055eb",
    "618b3e7b-006e-4bff-bdd1-69f40b09cb61",
    "3238f861-1675-4611-8797-f5ff8b783c22",
    "671e6f08-3af9-46e4-9d11-5fc78302a52e",
    "30e7aa36-4e4f-417a-a88b-b49e2a71db90",
    "9bc149d2-be9f-49fa-a237-8fb9cdc83476",
    "25f91431-7bcc-44ef-a98a-5ed66d51740f",
    "dc091d6c-a4b5-43fd-affc-0163db9d43a6",
    "7560fc3d-02c2-4067-a7da-28d193b4db0d",
    "44958858-a541-48b0-8b4a-20d01d958e09",
    "2dbdb04f-fd6e-4e3f-a67c-e37233188c79",
}

p = Path("index.html")
shutil.copy2(p, "index.html.bak")
html = p.read_text(encoding="utf-8")

# 1. Эспрессо -> 36 мл
html = re.sub(
    r'(guid\s*:\s*["\']b0044158-2c76-4b1c-bc1d-8cbdb8c03cfd["\'][^}]*?ml\s*:\s*)\d+(\s*,\s*lbl\s*:\s*["\'])\d+\s*мл(["\'])',
    r"\g<1>36\g<2>36 мл\g<3>", html, flags=re.DOTALL
)

# 2. Кофе-тюр -> рецепт из питчера с фрешем
html = re.sub(
    r'(guid\s*:\s*["\']2c6a4ae2-c7c6-4fa1-a500-5bcac5f8cd54["\'][^}]*?desc\s*:\s*["\'])[^"\']*(["\'])',
    r"\g<1>Двойной эспрессо со свежевыжатым апельсиновым фрешем, подогретые и взбитые вместе в питчере.\g<2>",
    html, flags=re.DOTALL
)

# 3. Корректируем подписи карточек разделов
html = html.replace('"Мороженое и коктейли"', '"Коктейли и гляссе"')
html = html.replace(", Фраппе</p>", "</p>").replace("Смотреть 15 поз.", "Смотреть 10 поз.")

# 4. Вырезаем стоп-позиции и раздел «Осень в хижине»
out, removed, i, n = [], [], 0, len(html)
while i < n:
    if html[i] == "{":
        depth, j, in_str, esc = 1, i + 1, None, False
        while j < n and depth > 0:
            ch = html[j]
            if esc: esc = False
            elif ch == "\\": esc = True
            elif in_str:
                if ch == in_str: in_str = None
            elif ch in ('"', "'", "`"): in_str = ch
            elif ch == "{": depth += 1
            elif ch == "}": depth -= 1
            j += 1
        block = html[i:j]
        gm = re.search(r'guid\s*:\s*["\']([^"\']+)["\']', block)
        nm = re.search(r'name\s*:\s*["\']([^"\']+)["\']', block)
        if gm and nm and gm.group(1) in STOP_GUIDS:
            removed.append(nm.group(1))
            while j < n and html[j] in " \t\r\n": j += 1
            if j < n and html[j] == ",": j += 1
            else:
                while out and out[-1] in " \t\r\n": out.pop()
                if out and out[-1] == ",": out.pop()
            i = j
            continue
    out.append(html[i])
    i += 1

html = "".join(out)
cnt = len(re.findall(r"vars\s*:\s*\[", html))
if cnt > 0:
    html = re.sub(r'(<div class="fs-stat"><strong>)\d+\+?(</strong><span>позиций в меню</span></div>)', rf"\g<1>{cnt}\g<2>", html)

p.write_text(html, encoding="utf-8")
print(f"Готово! Удалено: {len(removed)} ({', '.join(removed)}). Активных позиций: {cnt}")
