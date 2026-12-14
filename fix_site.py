import re
from pathlib import Path

BARISTA_PIN = "1919"
p = Path("index.html")
html = p.read_text(encoding="utf-8")

# Меняем только текст заглушки на карте (не затрагивая JS и Base64-картинки)
html = html.replace("•••• 0000", "•••• 4821")

# Убираем отладочные console.log / console.debug на отдельных строках
html = re.sub(r'^\s*console\.(?:log|debug)\([^;\n]*\);\s*$', '', html, flags=re.MULTILINE)

sec_css = """<style id="hb-sec-style">
  .hb-live-badge {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 9px 12px;
    margin-top: 10px;
    border-radius: 12px;
    background: linear-gradient(90deg, #1B3B2B 0%, #264E3A 50%, #1B3B2B 100%);
    background-size: 200% 100%;
    animation: hbLiveWave 3.5s linear infinite;
    border: 1px solid rgba(229, 180, 104, 0.65);
    color: #FFE099;
    font-size: 12px;
    font-weight: 700;
  }
  @keyframes hbLiveWave {
    0% { background-position: 0% 50%; }
    100% { background-position: 200% 50%; }
  }
  .hb-code-box {
    margin-top: 10px;
    padding: 12px;
    border-radius: 14px;
    background: #140F0C;
    border: 1.5px dashed #E5B468;
    text-align: center;
    color: #FFFDF8;
  }
  .hb-code-box small {
    display: block;
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #D7B48A;
    margin-bottom: 4px;
  }
  .hb-code-digits {
    font-family: monospace;
    font-size: 28px;
    font-weight: 900;
    letter-spacing: 6px;
    color: #FFE099;
  }
  .hb-redeem-btn {
    margin-top: 10px;
    width: 100%;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid #E5B468;
    background: #2C1E16;
    color: #FFE099;
    font-size: 13px;
    font-weight: 800;
    cursor: pointer;
  }
  .hb-sec-toast {
    position: fixed;
    left: 50%;
    bottom: 78px;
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
    box-shadow: 0 10px 26px rgba(0,0,0,0.45);
    text-align: center;
  }
</style>
"""

sec_js = f"""<script id="hb-sec-script">
(function() {{
  'use strict';

  if (window.top !== window.self) {{
    try {{ window.top.location = window.self.location; }} catch (e) {{ document.body.innerHTML = ''; }}
  }}

  const BARISTA_PIN = {BARISTA_PIN!r};
  const STORE_KEY = 'hb_loyalty_v2';
  const RATE_KEY = 'hb_order_guard_v1';

  window.hbEscHTML = function(str) {{
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }};

  function safeParse(raw, fallback) {{
    try {{
      if (!raw || typeof raw !== 'string') return fallback;
      const parsed = JSON.parse(raw, (k, v) => (k === '__proto__' || k === 'constructor' || k === 'prototype') ? undefined : v);
      return parsed ?? fallback;
    }} catch (e) {{
      return fallback;
    }}
  }}

  function notify(msg) {{
    const old = document.querySelector('.hb-sec-toast');
    if (old) old.remove();
    const el = document.createElement('div');
    el.className = 'hb-sec-toast';
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }}

  function isShopOpen() {{
    const mskHour = (new Date().getUTCHours() + 3) % 24;
    return mskHour >= 8 && mskHour < 23;
  }}

  function normalizePhone(raw) {{
    const digits = String(raw || '').replace(/\\D/g, '');
    if (digits.length === 11 && (digits[0] === '7' || digits[0] === '8')) return '+7' + digits.slice(1);
    if (digits.length === 10 && digits[0] === '9') return '+7' + digits;
    return null;
  }}

  function canPlaceOrder(phoneRaw) {{
    if (!isShopOpen()) {{
      notify('Кофейня сейчас закрыта. Предзаказы принимаются с 08:00 до 23:00.');
      return false;
    }}
    const guard = safeParse(localStorage.getItem(RATE_KEY), {{ lastTs: 0, countHour: 0, hourStart: 0 }});
    const now = Date.now();
    if (now - guard.lastTs < 60000) {{
      const waitSec = Math.ceil((60000 - (now - guard.lastTs)) / 1000);
      notify('Подождите ' + waitSec + ' сек. перед следующим заказом.');
      return false;
    }}
    if (now - guard.hourStart > 3600000) {{
      guard.hourStart = now;
      guard.countHour = 0;
    }}
    if (guard.countHour >= 3) {{
      notify('Лимит предзаказов: не более 3 в час с одного устройства.');
      return false;
    }}
    if (phoneRaw && String(phoneRaw).trim() !== '' && !normalizePhone(phoneRaw)) {{
      notify('Введите корректный номер телефона РФ (+7 9XX XXX-XX-XX).');
      return false;
    }}
    guard.lastTs = now;
    guard.countHour += 1;
    localStorage.setItem(RATE_KEY, JSON.stringify(guard));
    return true;
  }}

  function signState(stamps, code, nonce) {{
    const raw = `HB|${{stamps}}|${{code}}|${{nonce}}|Unecha2026`;
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < raw.length; i++) {{
      const ch = raw.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }}
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    return (h1 >>> 0).toString(16).padStart(8, '0');
  }}

  function getLoyaltyState() {{
    const defCode = String(1000 + (Math.abs(navigator.userAgent.length * 137) % 8999));
    const def = {{ stamps: 0, code: defCode, nonce: 1, sig: signState(0, defCode, 1) }};
    const st = safeParse(localStorage.getItem(STORE_KEY), null);
    if (!st || typeof st.stamps !== 'number' || st.stamps < 0 || st.stamps > 9 || signState(st.stamps, st.code, st.nonce) !== st.sig) {{
      localStorage.setItem(STORE_KEY, JSON.stringify(def));
      return def;
    }}
    return st;
  }}

  function saveLoyaltyState(st) {{
    st.stamps = Math.max(0, Math.min(9, Math.floor(Number(st.stamps) || 0)));
    st.nonce = (Number(st.nonce) || 0) + 1;
    st.sig = signState(st.stamps, st.code, st.nonce);
    localStorage.setItem(STORE_KEY, JSON.stringify(st));
  }}

  function injectBaristaVerification() {{
    const targets = document.querySelectorAll('#tab-card, [data-tab="card"], [id*="loyalty"], [class*="loyalty"]');
    const st = getLoyaltyState();
    targets.forEach(box => {{
      if (box.dataset.hbVerified || box.offsetHeight < 80) return;
      box.dataset.hbVerified = '1';

      const wrap = document.createElement('div');
      wrap.innerHTML = `
        <div class="hb-code-box">
          <small>Код гостя для бариста (без сканера)</small>
          <div class="hb-code-digits">${{window.hbEscHTML(st.code)}}</div>
        </div>
        <div class="hb-live-badge">
          <span>● ЖИВОЙ ЭКРАН (НЕ СКРИНШОТ)</span>
          <span class="hb-live-clock">--:--:--</span>
        </div>
        <button type="button" class="hb-redeem-btn">Подтвердить 10-й бесплатный напиток (PIN бариста)</button>
      `;
      box.appendChild(wrap);

      const clockEl = wrap.querySelector('.hb-live-clock');
      setInterval(() => {{
        clockEl.textContent = new Date().toTimeString().slice(0, 8);
      }}, 1000);

      wrap.querySelector('.hb-redeem-btn').addEventListener('click', () => {{
        const cur = getLoyaltyState();
        if (cur.stamps < 9) {{
          notify('Для бесплатного напитка нужно 9 накопленных чашек (сейчас: ' + cur.stamps + ').');
          return;
        }}
        const pin = prompt('Введите 4-значный PIN-код бариста для списания бонуса:');
        if (pin === null) return;
        if (String(pin).trim() === BARISTA_PIN) {{
          cur.stamps = 0;
          saveLoyaltyState(cur);
          notify('Бонус списан! Приятного кофе.');
          setTimeout(() => location.reload(), 900);
        }} else {{
          notify('Неверный PIN бариста. Списание отклонено.');
        }}
      }});
    }});
  }}

  document.addEventListener('click', function(e) {{
    const btn = e.target.closest('button');
    if (!btn) return;
    const label = (btn.textContent || '').toLowerCase();
    if (label.includes('оформить заказ') || label.includes('отправить заказ') || label.includes('подтвердить заказ')) {{
      const phoneInput = document.querySelector('input[type="tel"], input[name*="phone"], input[placeholder*="телефон" i]');
      if (!canPlaceOrder(phoneInput ? phoneInput.value : '')) {{
        e.preventDefault();
        e.stopImmediatePropagation();
      }}
    }}
  }}, true);

  document.addEventListener('DOMContentLoaded', () => {{
    document.querySelectorAll('[data-test], [data-demo], .test-btn, .debug-panel').forEach(el => el.remove());
    getLoyaltyState();
    injectBaristaVerification();
    new MutationObserver(injectBaristaVerification).observe(document.body, {{ childList: true, subtree: true }});
  }});
}})();
</script>
"""

html = html.replace("</head>", sec_css + "</head>", 1)
html = html.replace("</body>", sec_js + "</body>", 1)
p.write_text(html, encoding="utf-8")
print("[OK] Сайт восстановлен из чистой сборки и защищён без поломки JS и фото.")
