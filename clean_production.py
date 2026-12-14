import re
import shutil
import sys
from pathlib import Path

p = Path("index.html")
shutil.copy2(p, "index.html.before_clean.bak")
html = p.read_text(encoding="utf-8")


def replace_js_func(src: str, func_name: str, replacement: str) -> str:
    m = re.search(rf'\bfunction\s+{re.escape(func_name)}\s*\([^)]*\)\s*\{{', src)
    if not m:
        raise RuntimeError(f"Не найдена функция {func_name}()")
    start = m.start()
    brace_pos = src.find("{", m.start())
    i = brace_pos + 1
    n = len(src)
    depth = 1
    in_str = None
    esc = False
    in_line_comment = False
    in_block_comment = False

    while i < n and depth > 0:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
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
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
        i += 1

    if depth != 0:
        raise RuntimeError(f"Несбалансированные скобки в функции {func_name}()")
    return src[:start] + replacement + src[i:]


# 1. Удаляем старые заплатки безопасности и CSP от прошлых запусков
for tag_id in ("hb-sec-style", "hb-clean-style"):
    html = re.sub(rf'<style id="{tag_id}">.*?</style>\s*', "", html, flags=re.DOTALL)
for tag_id in ("hb-sec-script", "hb-clean-script"):
    html = re.sub(rf'<script id="{tag_id}">.*?</script>\s*', "", html, flags=re.DOTALL)
html = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>\s*', "", html, flags=re.I)

# 2. Вырезаем штрих-код, фейковые штампы и кнопку "+ Тест штампа" из #view-card
card_block_pat = re.compile(
    r'<div class="barcode-paper">.*?onclick="testStamp\(\)".*?</div>',
    re.DOTALL
)
new_card_block = """<div class="barcode-paper" style="padding:18px 14px;">
        <div style="font-size:10px;font-weight:800;color:var(--muted);letter-spacing:0.7px;text-transform:uppercase;">НАЗОВИТЕ БАРИСТА ПОСЛЕДНИЕ 4 ЦИФРЫ НОМЕРА</div>
        <div style="font-family:monospace;font-size:38px;font-weight:900;letter-spacing:8px;margin-top:8px;color:var(--ink);line-height:1.1;" id="vipLast4">----</div>
        <div style="font-family:monospace;font-size:13px;font-weight:700;letter-spacing:1.2px;margin-top:6px;color:var(--muted);" id="vipDigits">Укажите номер телефона в анкете ниже</div>
      </div>

      <div class="hb-card-info">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11.5px;font-weight:800;color:#FFE099;">
          <span>● Учёт чашек прямо на кассе YTimes</span>
          <span id="vipLiveClock" style="font-family:monospace;">--:--:--</span>
        </div>
        <p style="margin:6px 0 0;font-size:11.5px;line-height:1.45;color:rgba(255,255,255,0.8);">
          Сканер и штрих-код не нужны — просто назовите бариста 4 цифры выше. Реальное число чашек хранится на кассе по вашему номеру телефона.
        </p>
      </div>"""

html, n_card = card_block_pat.subn(new_card_block, html, count=1)
if n_card != 1:
    sys.exit("[ERR] Не удалось найти блок штрих-кода / + Тест штампа в #view-card. Файл не изменён.")

# 3. Убираем стартовые 7 штампов из состояния S
html, n_stamps = re.subn(
    r'stamps\s*:\s*Number\(lsGetStr\("hb3_stamps10",\s*"\d+"\)\)\s*\|\|\s*0\s*,',
    'stamps: 0,',
    html,
    count=1
)
if n_stamps != 1:
    print("[WARN] Строка hb3_stamps10 уже была изменена или не найдена.")

# 4. Убираем надписи, вводящие в заблуждение до подключения API
html = html.replace("<small>Актуальный прайс с кассы YTimes</small>", "<small>Меню кофейни • Луначарского 1а</small>")
html = html.replace("90 позиций • OK", "Загрузка...")

# 5. Заменяем renderCard() (без рисования штрих-кода и фейковых штампов) и удаляем testStamp()
new_render_card = """function renderCard() {
  const rawDig = typeof normalizePhoneDigits === "function"
    ? normalizePhoneDigits(S.phone)
    : String(S.phone || "").replace(/\\D/g, "");
  const valid = Boolean(rawDig && rawDig.length === 11 && rawDig !== "79000000000");
  const l4 = valid ? rawDig.slice(-4) : "";

  const nameEl = document.getElementById("vipName");
  const perkT = document.getElementById("perkCardTitle");
  const perkS = document.getElementById("perkCardSub");
  const l4El = document.getElementById("vipLast4");
  const digEl = document.getElementById("vipDigits");

  if (nameEl) nameEl.textContent = S.guestName || "Гость Хижины";
  if (perkT) perkT.textContent = valid ? ("Карта •••• " + l4) : "Карта гостя";
  if (perkS) perkS.textContent = "10-й кофе бесплатно • по номеру";
  if (l4El) l4El.textContent = valid ? (l4.slice(0, 2) + " " + l4.slice(2)) : "----";
  if (digEl) {
    digEl.textContent = valid
      ? rawDig.replace(/(\\d)(\\d{3})(\\d{3})(\\d{2})(\\d{2})/, "+$1 ($2) $3-$4-$5")
      : "Укажите номер телефона в анкете ниже";
  }

  const nInp = document.getElementById("cardNameInp");
  const pInp = document.getElementById("cardPhoneInp");
  const bInp = document.getElementById("cardBdayInp");
  if (nInp && S.guestName) nInp.value = S.guestName;
  if (pInp && S.phone) pInp.value = S.phone;
  if (bInp && S.guestBday) bInp.value = S.guestBday;
}"""

html = replace_js_func(html, "renderCard", new_render_card)
html = replace_js_func(html, "testStamp", "")

# 6. Убираем console.log / console.debug
html = re.sub(r'^\s*console\.(?:log|debug)\([^;\n]*\);\s*$', '', html, flags=re.MULTILINE)

# 7. Чистые стили (правка 4 плиток на мобильном + инфо-блок карты) и реальный модуль защиты
clean_css = """<style id="hb-clean-style">
  .hb-card-info {
    margin-top: 14px;
    padding: 12px 13px;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(229, 180, 104, 0.4);
  }
  .hb-sec-toast {
    position: fixed;
    left: 50%;
    bottom: 82px;
    transform: translateX(-50%);
    z-index: 9999;
    max-width: 92vw;
    background: #140F0C;
    color: #FFE099;
    border: 1px solid #E5B468;
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 12.5px;
    font-weight: 700;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.45);
    text-align: center;
  }
  @media (max-width: 759px) {
    .perks-strip {
      display: grid !important;
      grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
      gap: 10px !important;
    }
    .perk-card {
      flex-direction: column !important;
      align-items: flex-start !important;
      gap: 8px !important;
      padding: 12px !important;
      min-width: 0 !important;
    }
    .perk-card > div:last-child {
      width: 100% !important;
      min-width: 0 !important;
    }
    .perk-card strong,
    .perk-card span {
      white-space: normal !important;
      overflow: visible !important;
      text-overflow: clip !important;
      line-height: 1.3 !important;
    }
  }
</style>
"""

clean_js = """<script id="hb-clean-script">
(function() {
  'use strict';

  // 1. Анти-кликджекинг (запрет открытия в чужом iframe)
  if (window.top !== window.self) {
    try { window.top.location = window.self.location; } catch (e) { document.body.innerHTML = ''; }
  }

  // 2. Чистим старые тестовые/фейковые ключи штампов из браузера
  try {
    localStorage.removeItem('hb3_stamps10');
    localStorage.removeItem('hb_loyalty_v2');
  } catch (e) {}

  function showNotice(msg) {
    if (typeof window.toast === 'function') {
      window.toast(msg);
      return;
    }
    const old = document.querySelector('.hb-sec-toast');
    if (old) old.remove();
    const el = document.createElement('div');
    el.className = 'hb-sec-toast';
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  function sanitizeText(str, maxLen) {
    return String(str ?? '')
      .replace(/[<>]/g, '')
      .replace(/\\s+/g, ' ')
      .trim()
      .slice(0, maxLen || 140);
  }

  function validRuPhone(raw) {
    const d = String(raw || '').replace(/\\D/g, '');
    if (d.length === 11 && (d[0] === '7' || d[0] === '8') && d[1] === '9') return '7' + d.slice(1);
    if (d.length === 10 && d[0] === '9') return '7' + d;
    return null;
  }

  function isShopOpenMsk() {
    const now = new Date();
    const msk = new Date(now.getTime() + (now.getTimezoneOffset() + 180) * 60000);
    const h = msk.getHours();
    const day = msk.getDay(); // 0=Вс, 6=Сб
    const closeH = (day === 0 || day === 6) ? 23 : 22;
    return { open: h >= 8 && h < closeH, closeH };
  }

  function deepFreeze(obj) {
    if (!obj || typeof obj !== 'object' || Object.isFrozen(obj)) return obj;
    Object.freeze(obj);
    Object.keys(obj).forEach(k => deepFreeze(obj[k]));
    return obj;
  }

  // 3. Проверка и пересчёт корзины по эталонному MENU (защита от подмены цен в localStorage/консоли)
  function validateCartIntegrity() {
    if (typeof S === 'undefined' || !Array.isArray(S.cart) || typeof MENU === 'undefined') return true;
    const byGuid = new Map();
    MENU.forEach(cat => (cat.items || []).forEach(it => byGuid.set(it.guid, it)));

    const cleanCart = [];
    for (const row of S.cart) {
      const qty = Math.floor(Number(row && row.qty));
      if (!row || !Number.isFinite(qty) || qty < 1) continue;
      const realItem = row.guid ? byGuid.get(row.guid) : null;
      if (realItem) {
        const realVar = (realItem.vars || []).find(v => v.lbl === row.vol) || realItem.vars[0];
        if (!realVar) continue;
        row.qty = Math.min(qty, 15);
        if (typeof row.baseP === 'number') row.baseP = realVar.p;
        if (typeof row.p === 'number' && row.p < realVar.p) row.p = realVar.p;
      } else {
        row.qty = Math.min(qty, 15);
      }
      cleanCart.push(row);
    }
    S.cart = cleanCart;
    return cleanCart.length > 0;
  }

  // 4. Защита оформления заказа (рабочее время, телефон, анти-спам, санитайзинг)
  const RATE_KEY = 'hb_rate_guard_v2';
  const origSubmit = window.submitOrder;
  if (typeof origSubmit === 'function') {
    window.submitOrder = function() {
      if (!validateCartIntegrity()) {
        showNotice('Корзина пуста или содержит устаревшие позиции.');
        return;
      }

      const st = isShopOpenMsk();
      if (!st.open) {
        showNotice('Кофейня сейчас закрыта. Предзаказы принимаются с 08:00 до ' + st.closeH + ':00.');
        return;
      }

      const phoneInp = document.getElementById('mcPhone');
      const phoneVal = (phoneInp && phoneInp.value) || (typeof S !== 'undefined' ? S.phone : '');
      if (!validRuPhone(phoneVal)) {
        showNotice('Укажите корректный номер телефона РФ (+7 9XX XXX-XX-XX).');
        if (phoneInp) phoneInp.focus();
        return;
      }

      const noteInp = document.getElementById('mcNote');
      if (noteInp) noteInp.value = sanitizeText(noteInp.value, 140);

      let guard = { lastTs: 0, countHour: 0, hourStart: 0 };
      try {
        const raw = localStorage.getItem(RATE_KEY);
        if (raw) guard = JSON.parse(raw) || guard;
      } catch (e) {}

      const now = Date.now();
      if (now - guard.lastTs < 60000) {
        const wait = Math.ceil((60000 - (now - guard.lastTs)) / 1000);
        showNotice('Подождите ' + wait + ' сек. перед следующим заказом.');
        return;
      }
      if (now - guard.hourStart > 3600000) {
        guard.hourStart = now;
        guard.countHour = 0;
      }
      if (guard.countHour >= 3) {
        showNotice('Лимит предзаказов: не более 3 заказов в час с одного устройства.');
        return;
      }

      guard.lastTs = now;
      guard.countHour += 1;
      try { localStorage.setItem(RATE_KEY, JSON.stringify(guard)); } catch (e) {}

      return origSubmit.apply(this, arguments);
    };
  }

  // 5. Санитайзинг анкеты карты и реальный счётчик позиций
  document.addEventListener('DOMContentLoaded', () => {
    try {
      if (typeof MENU !== 'undefined') {
        deepFreeze(MENU);
        const total = MENU.reduce((acc, c) => acc + ((c.items && c.items.length) || 0), 0);
        const cntEl = document.getElementById('ownItemsCount');
        if (cntEl) cntEl.textContent = total + ' позиций • каталог';
      }
      if (typeof CONFIG !== 'undefined') deepFreeze(CONFIG);
    } catch (e) {}

    const nameInp = document.getElementById('cardNameInp');
    if (nameInp) {
      nameInp.addEventListener('change', () => {
        nameInp.value = sanitizeText(nameInp.value, 40);
      });
    }

    const clockEl = document.getElementById('vipLiveClock');
    if (clockEl) {
      const tick = () => { clockEl.textContent = new Date().toTimeString().slice(0, 8); };
      tick();
      setInterval(tick, 1000);
    }

    if (typeof window.renderCard === 'function') window.renderCard();
  });
})();
</script>
"""

html = html.replace("</head>", clean_css + "</head>", 1)
html = html.replace("</body>", clean_js + "</body>", 1)

# 8. Автопроверка перед записью
checks = {
    "testStamp": html.count("testStamp"),
    "Тест штампа": html.count("Тест штампа"),
    "barcodeCvs": html.count("barcodeCvs"),
    "BARISTA_PIN": html.count("BARISTA_PIN"),
    "hb3_stamps10": html.count("hb3_stamps10"),
}
print("Проверка очистки:", checks)
assert checks["testStamp"] == 0, "Остались упоминания testStamp!"
assert checks["Тест штампа"] == 0, "Осталась кнопка Тест штампа!"
assert checks["barcodeCvs"] == 0, "Остался штрих-код barcodeCvs!"
assert checks["BARISTA_PIN"] == 0, "Остался открытый BARISTA_PIN!"

p.write_text(html, encoding="utf-8")
print("[OK] index.html полностью очищен, защищён и проверен.")
