# -*- coding: utf-8 -*-
"""طباعة عربية في الطرفية، وتحويل الأرقام إلى كلمات للنطق."""
import re

try:
    from arabic_reshaper import reshape
    from bidi.algorithm import get_display

    def P(s=""):
        print(get_display(reshape(s), base_dir="R"))
except ImportError:
    def P(s=""):
        print(s)


_ONES = [
    "صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
    "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر",
    "ثمانية عشر", "تسعة عشر",
]
_TENS = {2: "عشرون", 3: "ثلاثون", 4: "أربعون", 5: "خمسون", 6: "ستون", 7: "سبعون", 8: "ثمانون", 9: "تسعون"}
_HUND = {
    1: "مئة", 2: "مئتان", 3: "ثلاثمئة", 4: "أربعمئة", 5: "خمسمئة",
    6: "ستمئة", 7: "سبعمئة", 8: "ثمانمئة", 9: "تسعمئة",
}


def n2w(n):
    """رقم ← كلمات عربية (حتى 9999) حتى ينطقها الصوت صحيحاً."""
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, u = divmod(n, 10)
        return (_ONES[u] + " و" if u else "") + _TENS[t]
    if n < 1000:
        h, r = divmod(n, 100)
        return _HUND[h] + (" و" + n2w(r) if r else "")
    if n < 10000:
        th, r = divmod(n, 1000)
        w = "ألف" if th == 1 else "ألفان" if th == 2 else _ONES[th] + " آلاف"
        return w + (" و" + n2w(r) if r else "")
    return str(n)


def digits_to_words(text):
    return re.sub(r"\d+", lambda m: n2w(int(m.group())), text)
