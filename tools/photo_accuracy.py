# -*- coding: utf-8 -*-
"""ملخص دقة قراءة صور الأوليات (طلب المستخدم 2026-11-28): لكل حقل أُجيب من الصورة، كم مرة قُبل كما هو وكم مرة صُحّح،
مع أمثلة التصحيح. المصدر logs/photo_accuracy.csv (يكتبه الحوار عند حفظ كل أمر من صورة).
الاستعمال: python tools/photo_accuracy.py [مسار الملف]"""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import photos as PH


def report(path=None, examples=3):
    stats = PH.accuracy(path)
    if not stats:
        return "لا توجد قراءات مسجّلة بعد (logs/photo_accuracy.csv يُكتب عند حفظ أمر من صورة الكتاب)."
    lines = [f"{'الحقل':<22} {'المرات':>6} {'قُبل':>5} {'صُحّح':>6} {'الدقة':>6}"]
    total = ok = 0
    for k, s in sorted(stats.items(), key=lambda kv: (kv[1]["ok"] / kv[1]["n"], -kv[1]["n"])):   # الأضعف أولاً
        total += s["n"]; ok += s["ok"]
        lines.append(f"{s['label']:<22} {s['n']:>6} {s['ok']:>5} {s['n'] - s['ok']:>6} {100 * s['ok'] // s['n']:>5}%")
        for photo, final in s["fixes"][-examples:]:
            lines.append(f"    الصورة: {photo}  ←  صار: {final or '(فارغ)'}")
    lines.append(f"{'المجموع':<22} {total:>6} {ok:>5} {total - ok:>6} {100 * ok // total:>5}%")
    return "\n".join(lines)


if __name__ == "__main__":
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    print(report(sys.argv[1] if len(sys.argv) > 1 else None))
