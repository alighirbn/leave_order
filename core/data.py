# -*- coding: utf-8 -*-
import json

from core.arabic_io import P
from core.paths import DATA_FILE


def load_data():
    if not DATA_FILE.exists():
        sample = {
            "people": [
                {"name": "زينب عبد الحسين ابراهيم", "gender": "f"},
                {"name": "امال مكي كاظم", "gender": "f"},
                {"name": "كرار إبراهيم حطاب", "gender": "m"},
                {"name": "اقبال حاكم يوسف", "gender": "f"},
                {"name": "عامر علي هاني", "gender": "m"},
            ],
            "schools": ["اعلام الدين للتعليم المسرع", "الشهب الثاقبة للتعليم المسرع"],
        }
        DATA_FILE.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
        P("أنشأت data.json بأسماء تجريبية. عدّله بأسماء المعلمين والمدارس الفعلية.")
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))
