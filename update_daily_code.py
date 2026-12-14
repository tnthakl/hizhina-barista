import re
import sys
from pathlib import Path

p = Path("index.html")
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
        raise RuntimeError(f"Несбалансированные скобки в {func_name}()")
    return src[:start] + replacement + src[i:]


# 1. Обновляем блок отображения кода в #view-card
old_paper = re.compile(
    r'<div class="barcode-paper"[^>]*>.*?</div>\s*<div class="hb-card-info">.*?</div>',
    re.DOTALL
)
new_paper = """<div class="barcode-paper" style="padding:18px 14px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:10px;font-weight:800;color:var(--muted);letter-spacing:0.6px;text-transform:uppercase;">
          <span>КОД ДНЯ ДЛЯ БАРИСТА</span>
          <span id="vipCodeDate" style="color:var(--caramel-dark);">--.--.----</span>
        </div>
        <div style="font-family:monospace;font-size:40px;font-weight:900;letter-spacing:8px;margin-top:8px;color:var(--ink);line-height:1.1;" id="vipLast4">----</div>
        <div style="font-family:monospace;font-size:12.5px;font-weight:700;letter-spacing:0.6px;margin-top:8px;color:var(--muted);" id="vipDigits">Укажите номер телефона в анкете ниже</div>
      </div>

      <div class="hb-card-info">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11.5px;font-weight:800;color:#FFE099;">
          <span>● Новый код каждые 24 ч</span>
          <span id="vipLiveClock" style="font-family:monospace;">--:--:--</span>
        </div>
        <div style="margin-top:4px;font-size:11px;font-weight:700;color:#D7B48A;" id="vipResetTimer">Смена кода в 00:00 МСК</div>
        <p style="margin:6px 0 0;font-size:11.5px;line-height:1.45;color:rgba(255,255,255,0.8);">
          Как на WB и Ozon: код обновляется каждый день и не совпадает с другими гостями. Учёт чашек ведётся на кассе YTimes.
        </p>
      </div>"""

html, n_rep = old_paper.subn(new_paper, html, count=1)
if n_rep != 1:
    sys.exit("[ERR] Не найден блок barcode-paper в #view-card.")

# 2. Обновляем функцию renderCard() под ежедневный 4-значный код
daily_render_card = """function getMskDailyInfo() {
  const now = new Date();
  const msk = new Date(now.getTime() + (now.getTimezoneOffset() + 180) * 60000);
  const y = msk.getFullYear();
  const m = String(msk.getMonth() + 1).padStart(2, "0");
  const d = String(msk.getDate()).padStart(2, "0");
  const secLeft = (23 - msk.getHours()) * 3600 + (59 - msk.getMinutes()) * 60 + (60 - msk.getSeconds());
  return { iso: `${y}-${m}-${d}`, ru: `${d}.${m}.${y}`, secLeft };
}

function calcDailyGuestCode(phoneDigits, isoDate) {
  const raw = `HB_DAILY|${phoneDigits}|${isoDate}|Unecha2026`;
  let h1 = 0x811c9dc5;
  let h2 = 0x1b873593;
  for (let i = 0; i < raw.length; i++) {
    const ch = raw.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 16777619);
    h2 = Math.imul(h2 ^ (ch + i), 2246822507);
  }
  const code = (((h1 ^ (h2 >>> 13)) >>> 0) % 9000) + 1000;
  return String(code);
}

function renderCard() {
  const rawDig = typeof normalizePhoneDigits === "function"
    ? normalizePhoneDigits(S.phone)
    : String(S.phone || "").replace(/\\D/g, "");
  const valid = Boolean(rawDig && rawDig.length === 11 && rawDig !== "79000000000");
  const day = getMskDailyInfo();
  const dailyCode = valid ? calcDailyGuestCode(rawDig, day.iso) : "";
  const l4 = valid ? rawDig.slice(-4) : "";

  const nameEl = document.getElementById("vipName");
  const perkT = document.getElementById("perkCardTitle");
  const perkS = document.getElementById("perkCardSub");
  const l4El = document.getElementById("vipLast4");
  const digEl = document.getElementById("vipDigits");
  const dateEl = document.getElementById("vipCodeDate");

  if (nameEl) nameEl.textContent = S.guestName || "Гость Хижины";
  if (dateEl) dateEl.textContent = day.ru;
  if (perkT) perkT.textContent = valid ? ("Код дня: " + dailyCode.slice(0, 2) + " " + dailyCode.slice(2)) : "Карта гостя";
  if (perkS) perkS.textContent = valid ? ("Карта •••• " + l4 + " • 10-й бесплатно") : "Код дня • 10-й кофе бесплатно";
  if (l4El) l4El.textContent = valid ? (dailyCode.slice(0, 2) + " " + dailyCode.slice(2)) : "----";
  if (digEl) {
    digEl.textContent = valid
      ? `Для поиска в YTimes: +7 (${rawDig.slice(1, 4)}) •••-${rawDig.slice(7, 9)}-${rawDig.slice(9, 11)}`
      : "Укажите номер телефона в анкете ниже";
  }

  const nInp = document.getElementById("cardNameInp");
  const pInp = document.getElementById("cardPhoneInp");
  const bInp = document.getElementById("cardBdayInp");
  if (nInp && S.guestName) nInp.value = S.guestName;
  if (pInp && S.phone) pInp.value = S.phone;
  if (bInp && S.guestBday) bInp.value = S.guestBday;
}"""

html = replace_js_func(html, "renderCard", daily_render_card)

# 3. Обновляем таймер в #hb-clean-script, чтобы код сам менялся в 00:00 МСК
old_clock = """    const clockEl = document.getElementById('vipLiveClock');
    if (clockEl) {
      const tick = () => { clockEl.textContent = new Date().toTimeString().slice(0, 8); };
      tick();
      setInterval(tick, 1000);
    }"""

new_clock = """    const clockEl = document.getElementById('vipLiveClock');
    const resetEl = document.getElementById('vipResetTimer');
    let lastMskIso = typeof getMskDailyInfo === 'function' ? getMskDailyInfo().iso : '';
    const tick = () => {
      if (clockEl) clockEl.textContent = new Date().toTimeString().slice(0, 8);
      if (typeof getMskDailyInfo === 'function') {
        const info = getMskDailyInfo();
        if (info.iso !== lastMskIso) {
          lastMskIso = info.iso;
          if (typeof window.renderCard === 'function') window.renderCard();
        }
        if (resetEl) {
          const hh = String(Math.floor(info.secLeft / 3600)).padStart(2, '0');
          const mm = String(Math.floor((info.secLeft % 3600) / 60)).padStart(2, '0');
          const ss = String(info.secLeft % 60).padStart(2, '0');
          resetEl.textContent = `Смена кода через ${hh}:${mm}:${ss}`;
        }
      }
    };
    tick();
    setInterval(tick, 1000);"""

assert old_clock in html, "Не найден блок таймера в #hb-clean-script"
html = html.replace(old_clock, new_clock, 1)

p.write_text(html, encoding="utf-8")
print("[OK] Ежедневный 4-значный код (как на WB и Ozon) успешно добавлен!")
