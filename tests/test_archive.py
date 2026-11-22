# -*- coding: utf-8 -*-
"""حذف الأرشيف = نقل إلى مجلد احتياطي: الكتاب وسطوره في السجلات الثلاثة (على مجلد مؤقت، لا يمس orders/)."""
import json, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core import archive

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1; print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

tmp = Path(tempfile.mkdtemp(prefix="leave_order_arch_"))
try:
    orders, backups = tmp / "orders", tmp / "backups"
    orders.mkdir()
    names = ["20261122_100000_sick_leave_أ.docx", "20261122_110000_ب.docx", "20261122_120000_assign_ج.docx"]
    for n in names: (orders / n).write_bytes(b"x")
    (orders / "archive_orders.csv").write_text("الوقت,النوع,الاسم,الملف\n" + f"t,sick_leave,أ,{names[0]}\n" + f"t,assign,ج,{names[2]}\n", encoding="utf-8-sig")
    (orders / "archive.csv").write_text("الوقت,الفئة,الاسم,المدرسة,الأيام,البداية,الملف\n" + f"t,teacher,ب,س,3,2026-11-22,{names[1]}\n", encoding="utf-8-sig")
    (orders / "archive.jsonl").write_text("".join(json.dumps({"file": n}, ensure_ascii=False) + "\n" for n in names), encoding="utf-8")

    n, dest, failed = archive.remove([names[0]], folder=orders, backups=backups)
    check("واحد: نُقل", (n, failed, (dest / names[0]).exists(), (orders / names[0]).exists()), (1, [], True, False))
    csv = (orders / "archive_orders.csv").read_text(encoding="utf-8-sig")
    check("واحد: سطره خرج من السجل والعنوان باقٍ", (names[0] in csv, names[2] in csv, csv.startswith("الوقت")), (False, True, True))
    check("واحد: سطره في المجلد الاحتياطي", names[0] in (dest / "archive_orders.csv").read_text(encoding="utf-8-sig"), True)
    check("واحد: jsonl", [json.loads(l)["file"] for l in (orders / "archive.jsonl").read_text(encoding="utf-8").splitlines()], names[1:])
    check("اسم غير موجود: لا شيء", archive.remove(["x.docx"], folder=orders, backups=backups)[:2], (0, None))

    n, dest, failed = archive.remove(None, folder=orders, backups=backups)
    check("الكل: نُقل الباقي", (n, sorted(p.name for p in dest.glob("*.docx"))), (2, sorted(names[1:])))
    check("الكل: الأرشيف فارغ", [p.name for p in orders.glob("*.docx")], [])
    check("الكل: السجلات فيها العنوان فقط", ((orders / "archive.csv").read_text(encoding="utf-8-sig").count("\n"),
                                             (orders / "archive.jsonl").read_text(encoding="utf-8")), (1, ""))
    check("الكل: الأرشيف الفارغ لا ينشئ مجلداً", archive.remove(None, folder=orders, backups=backups)[:2], (0, None))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"حذف الأرشيف: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
