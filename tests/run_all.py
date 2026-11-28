# -*- coding: utf-8 -*-
"""يشغّل كل الاختبارات ويطبع النتيجة المختصرة لكل واحد. الاستعمال: python tests/run_all.py"""
import os, subprocess, sys
from pathlib import Path

TESTS = ["test_parsers.py", "test_all_clauses.py", "test_question_order.py", "test_place_order.py", "test_people.py", "test_edit_similar.py", "test_archive.py", "test_places_refs.py", "test_draft.py", "test_stats.py", "test_reconcile.py", "test_person_card.py", "test_photos.py", "test_photo_dialog.py", "test_greeting.py", "test_balance.py", "test_backup.py", "test_dialog.py"]
here = Path(__file__).resolve().parent
env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
failed = []
for t in TESTS:
    r = subprocess.run([sys.executable, str(here / t)], capture_output=True, text=True, encoding="utf-8", env=env)
    out = (r.stdout + r.stderr).strip().splitlines()
    ok = r.returncode == 0 and "Traceback" not in r.stdout + r.stderr
    print(f"{'✔' if ok else '✘'} {t}: {out[-1] if out else ''}")
    if not ok:
        failed.append(t)
        print("\n".join("    " + l for l in out[-20:]))
print("كل الاختبارات ناجحة." if not failed else f"فشل: {', '.join(failed)}")
sys.exit(1 if failed else 0)
