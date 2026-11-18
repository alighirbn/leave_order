# -*- coding: utf-8 -*-
"""أرقام الاختيار: 1 أو ١ أو «واحد» أو «الثاني»، ويقبل عدة أرقام «5 و 4» أو «5+4»."""
import re
from core.parsers import Parsed, norm, retry, _DIG

_W = {"صفر": 0, "واحد": 1, "واحده": 1, "اول": 1, "الاول": 1, "اثنين": 2, "اثنان": 2, "اثنتين": 2, "ثنين": 2,
      "ثاني": 2, "الثاني": 2, "ثلاثه": 3, "ثلاث": 3, "ثالث": 3, "الثالث": 3, "اربعه": 4, "اربع": 4, "رابع": 4,
      "الرابع": 4, "خمسه": 5, "خمس": 5, "خامس": 5, "الخامس": 5, "سته": 6, "ست": 6, "سادس": 6, "السادس": 6,
      "سبعه": 7, "سبع": 7, "سابع": 7, "السابع": 7, "ثمانيه": 8, "ثماني": 8, "ثامن": 8, "الثامن": 8,
      "تسعه": 9, "تسع": 9, "تاسع": 9, "التاسع": 9, "عشره": 10, "عشر": 10, "عاشر": 10, "العاشر": 10,
      "احد عشر": 11, "اثنا عشر": 12, "اثني عشر": 12}
_TEENS = {"احد عشر": 11, "اثنا عشر": 12, "اثني عشر": 12, "ثلاثه عشر": 13, "اربعه عشر": 14, "خمسه عشر": 15,
          "سته عشر": 16, "سبعه عشر": 17, "ثمانيه عشر": 18, "تسعه عشر": 19}
_PFX = {"رقم", "الرقم", "خيار", "الخيار"}
# العشرات: «خمسة وعشرين» ← 25 (الآحاد قبل العشرات تُجمع معها، بينما «سبعة وستة» تبقى رقمين للدمج)
_TENS = {"عشرين": 20, "عشرون": 20, "العشرين": 20, "ثلاثين": 30, "ثلاثون": 30, "الثلاثين": 30,
         "اربعين": 40, "اربعون": 40, "الاربعين": 40, "خمسين": 50, "خمسون": 50, "الخمسين": 50,
         "ستين": 60, "ستون": 60, "الستين": 60, "سبعين": 70, "سبعون": 70, "السبعين": 70,
         "ثمانين": 80, "ثمانون": 80, "الثمانين": 80, "تسعين": 90, "تسعون": 90, "التسعين": 90}


def nums(text):
    """كل الأرقام في الجملة بالترتيب، أو None إذا فيها كلام غير رقمي."""
    t = norm((text or "").translate(_DIG))
    t = re.sub(r"[+,،.\-/]", " ", t)
    for k, v in _TEENS.items():
        t = t.replace(k, str(v))
    out, unit = [], False          # unit: آخر رقم آحاد منطوق (1..9) يمكن أن تُضاف له العشرات
    for tok in t.split():
        if tok in _PFX:
            continue
        if not (tok.isdigit() or tok in _W or tok in _TENS):
            tok = re.sub(r"^و", "", tok)          # «وثلاثة» ← «ثلاثة»، و«و» وحدها تسقط
        if tok == "":
            continue
        if tok in _TENS:
            if unit: out[-1] += _TENS[tok]
            else: out.append(_TENS[tok])
            unit = False
            continue
        if tok.isdigit(): out.append(int(tok)); unit = False
        elif tok in _W: out.append(_W[tok]); unit = 1 <= _W[tok] <= 9
        else: return None
    return out or None


def pick_num(text, n):
    """رقم واحد بين 1 و n، وإلا None."""
    v = nums(text)
    return v[0] if v and len(v) == 1 and 1 <= v[0] <= n else None


def menu_parser(options, fallback=None, skip=False, skip_label="تخطي"):
    """options=[(نص, قيمة)]. الرقم أولاً، ثم fallback للنص. skip: الرقم 0 = تخطي."""
    def p(text):
        v = nums(text)
        if skip and v == [0]:
            return Parsed("ok", None, skip_label)
        if v and len(v) == 1 and 1 <= v[0] <= len(options):
            lab, val = options[v[0] - 1]
            return Parsed("ok", val, lab)
        if fallback:
            return fallback(text)
        return retry(f"اختر رقماً من 1 إلى {len(options)}.")
    return p
