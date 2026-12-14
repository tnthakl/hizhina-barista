import re
import sys
from pathlib import Path

p = Path("index.html")
html = p.read_text(encoding="utf-8")


def replace_div_block(src: str, class_name: str, replacement: str) -> str:
    m = re.search(rf'<div\b[^>]*\bclass="[^"]*\b{re.escape(class_name)}\b[^"]*"[^>]*>', src)
    if not m:
        raise RuntimeError(f"Не найден блок .{class_name}")
    start = m.start()
    pos = m.end()
    depth = 1
    tag_re = re.compile(r'<(/?)div\b[^>]*>', re.I)
    while depth > 0:
        tm = tag_re.search(src, pos)
        if not tm:
            raise RuntimeError(f"Не закрыт тег div для .{class_name}")
        if tm.group(1) == "/":
            depth -= 1
        else:
            depth += 1
        pos = tm.end()
    return src[:start] + replacement + src[pos:]


def replace_js_func(src: str, func_name: str, replacement: str) -> str:
    m = re.search(rf'\bfunction\s+{re.escape(func_name)}\s*\([^)]*\)\s*\{{', src)
    if not m:
        raise RuntimeError(f"Не найдена функция {func_name}()")
    start = m.start()
    i = src.find("{", m.start()) + 1
    n = len(src)
    depth = 1
    in_str = None
    esc = False
    in_line = False
    in_block = False
    while i < n and depth > 0:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line:
            if ch == "\n":
                in_line = False
        elif in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 1
        elif in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch == "/" and nxt == "/":
                in_line = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block = True
                i += 1
            elif ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
        i += 1
    if depth != 0:
        raise RuntimeError(f"Несбалансированные скобки в {func_name}()")
    return src[:start] + replacement + src[i:]


# 1. Заменяем верхний белый блок карты на чистый Код дня без упоминаний кассы и маркетплейсов
clean_paper = """<div class="barcode-paper" style="padding:18px 14px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:10px;font-weight:800;color:var(--muted);letter-spacing:0.6px;text-transform:uppercase;">
          <span>КОД ДНЯ</span>
          <span id="vipCodeDate" style="color:var(--caramel-dark);">--.--.----</span>
        </div>
        <div style="font-family:monospace;font-size:40px;font-weight:900;letter-spacing:8px;margin-top:8px;color:var(--ink);line-height:1.1;" id="vipLast4">----</div>
        <div style="font-family:monospace;font-size:12.5px;font-weight:700;letter-spacing:0.6px;margin-top:8px;color:var(--muted);" id="vipDigits">Укажите телефон в анкете ниже</div>
      </div>

      <div class="stamps-row" id="vipStamps"></div>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;font-size:12px;color:rgba(255,255,255,0.8);">
        <span id="vipStampText">0 из 9 чашек до подарка</span>
        <span id="vipLiveClock" style="font-family:monospace;font-weight:800;color:#E5B483;">--:--:--</span>
      </div>"""

html = replace_div_block(html, "barcode-paper", clean_paper)
html = replace_div_block(html, "hb-card-info", "")

# 2. Убираем упоминания YTimes из клиентского интерфейса (оставляем только в скрытом пульте владельца)
owner_marker = 'id="view-owner"'
idx_owner = html.find(owner_marker)
head_part = html[:idx_owner] if idx_owner != -1 else html
tail_part = html[idx_owner:] if idx_owner != -1 else ""

client_replacements = [
    ("Карта лояльности YTimes", "Карта гостя"),
    ("Анкета карты гостя (YTimes)", "Анкета карты гостя"),
    ("+7 (9XX) XXX-XX-XX (для карты YTimes)", "+7 (9XX) XXX-XX-XX"),
    ("КАССА YTIMES •", "ЗАКАЗ •"),
    ("прямо на кассу «Хижины Бариста»", "в кофейню «Хижина Бариста»"),
    ("бариста найдёт вашу карту по последним 4 цифрам номера прямо на кассе.", "укажите номер телефона — назовите код дня на кассе, чтобы копить чашки и получить 10-й напиток в подарок."),
]
for old_txt, new_txt in client_replacements:
    head_part = head_part.replace(old_txt, new_txt)

head_part = re.sub(r'\s*\(?YTimes\)?', '', head_part, flags=re.I)
html = head_part + tail_part

# 3. Обновляем renderCard(): возвращает сетку на 10 чашек (без теста) + реальный синхронизатор от YTimes
new_render_card = """function renderCard() {
  const rawDig = typeof normalizePhoneDigits === "function"
    ? normalizePhoneDigits(S.phone)
    : String(S.phone || "").replace(/\\D/g, "");
  const valid = Boolean(rawDig && rawDig.length === 11 && rawDig !== "79000000000");
  const day = typeof getMskDailyInfo === "function"
    ? getMskDailyInfo()
    : { iso: new Date().toISOString().slice(0, 10), ru: new Date().toLocaleDateString("ru-RU"), secLeft: 0 };
  const dailyCode = valid && typeof calcDailyGuestCode === "function"
    ? calcDailyGuestCode(rawDig, day.iso)
    : "";

  const nameEl = document.getElementById("vipName");
  const perkT = document.getElementById("perkCardTitle");
  const perkS = document.getElementById("perkCardSub");
  const l4El = document.getElementById("vipLast4");
  const digEl = document.getElementById("vipDigits");
  const dateEl = document.getElementById("vipCodeDate");
  const box = document.getElementById("vipStamps");
  const textEl = document.getElementById("vipStampText");

  const stamps = valid ? Math.max(0, Math.min(10, Math.floor(Number(S.stamps) || 0))) : 0;

  if (nameEl) nameEl.textContent = S.guestName || "Гость Хижины";
  if (dateEl) dateEl.textContent = day.ru;
  if (perkT) perkT.textContent = valid ? ("Код дня: " + dailyCode.slice(0, 2) + " " + dailyCode.slice(2)) : "Карта гостя";
  if (perkS) perkS.textContent = valid ? `${stamps} из 9 чашек до подарка` : "10-й кофе бесплатно";
  if (l4El) l4El.textContent = valid ? (dailyCode.slice(0, 2) + " " + dailyCode.slice(2)) : "----";
  if (digEl) {
    digEl.textContent = valid
      ? `+7 (${rawDig.slice(1, 4)}) •••-${rawDig.slice(7, 9)}-${rawDig.slice(9, 11)}`
      : "Укажите телефон в анкете ниже";
  }

  if (box) {
    box.innerHTML = "";
    for (let i = 1; i <= 10; i++) {
      const d = document.createElement("div");
      d.className = "stamp-dot" + (i === 10 ? " gift" : (i <= stamps ? " filled" : ""));
      d.textContent = i === 10 ? "FREE" : (i <= stamps ? "✓" : i);
      box.appendChild(d);
    }
  }

  if (textEl) {
    if (!valid) {
      textEl.textContent = "Укажите телефон ниже, чтобы копить чашки";
    } else if (stamps >= 9) {
      textEl.textContent = "10-й напиток в подарок доступен на кассе!";
    } else {
      const rem = 9 - stamps;
      const word = rem === 1 ? "чашка" : (rem >= 2 && rem <= 4 ? "чашки" : "чашек");
      textEl.textContent = `Осталось ${rem} ${word} до подарка`;
    }
  }

  const nInp = document.getElementById("cardNameInp");
  const pInp = document.getElementById("cardPhoneInp");
  const bInp = document.getElementById("cardBdayInp");
  if (nInp && S.guestName) nInp.value = S.guestName;
  if (pInp && S.phone) pInp.value = S.phone;
  if (bInp && S.guestBday) bInp.value = S.guestBday;
}

window.syncLoyaltyFromPOS = function(realStamps) {
  if (typeof S === "undefined") return;
  const n = Math.max(0, Math.min(10, Math.floor(Number(realStamps) || 0)));
  S.stamps = n;
  renderCard();
};"""

html = replace_js_func(html, "renderCard", new_render_card)

# 4. Проверяем отсутствие маркетплейсов и YTimes в видимой части клиента
visible_client = re.sub(r'<!--.*?-->', '', head_part, flags=re.DOTALL)
assert "WB" not in visible_client and "Ozon" not in visible_client, "Остались упоминания WB/Ozon!"
assert "ytimes" not in visible_client.lower(), "Остались упоминания YTimes в клиентской части!"
assert 'id="vipStamps"' in html, "Не найдена сетка vipStamps!"

p.write_text(html, encoding="utf-8")
print("[OK] Клиентский интерфейс очищен, сетка на 10 чашек возвращена без теста.")
