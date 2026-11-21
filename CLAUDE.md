# مرجع المشروع: نظام الأوامر الإدارية والإجازات (leave_order)

نظام محلي (بدون إنترنت وبدون ذكاء صناعي في الفهم) يولّد **أوامر إدارية رسمية بصيغة Word (.docx)**
لقسم محو الأمية والتعليم المسرع (العراق). المستخدم يجيب على أسئلة متتالية **بالصوت أو بالكتابة أو بالويب**،
والنظام يفهم الإجابات بقواعد ثابتة + مطابقة تقريبية (rapidfuzz)، ثم يعرض معاينة، ثم يحفظ الملف.

- الفهم كله **قواعد وقوائم مغلقة** (لا LLM). التعرف على الكلام: faster-whisper محلياً (أو Google عبر كروم بالويب).
- كل النصوص والرسائل بالعربية. الأسماء/المدارس تُطابق مع `data.json`.
- المجلد مستودع **git محلي** (بدون remote). `.gitignore` يستثني: `data.json` و`*.xlsx` (بيانات الموظفين؛ نسخها في `backups/`)،
  `orders/`، `backups/`، `samples/`، `models/`، `__pycache__/`، وملفات Word المؤقتة. اعمل commit بعد كل تعديل ناجح الاختبارات.

---

## التشغيل

| الأمر | الوظيفة |
|---|---|
| `python webapp.py` | واجهة ويب محلية على `http://127.0.0.1:8000/` (الأكثر استعمالاً). `--port`، `--host`، `--no-browser`، `--model` (whisper)، `--no-whisper`، `--no-tts` |
| `python main.py` | النسخة الصوتية في الطرفية (مايك + whisper). `--model C:\whisper-small` (الافتراضي)، `--device N`، `--push` (Enter للتسجيل)، `--speak` (نطق الأسئلة)، `--echo`، `--thr`، `--piper path.onnx` |
| `python main.py --list-devices / --list-voices / --test-voice` | أدوات فحص الصوت |
| `python tools/import_staff.py "النجف جميع البيانات.xlsx" [--write]` | تحديث القاعدة من ملف بيانات المحافظة (بدون `--write` معاينة فقط). **يدمج** مع الحالية ويحافظ على التصحيحات اليدوية (انظر «الموظفون والاستيراد»)، مع نسخة في `backups/` |
| `python core/router.py` | يطبع نتائج الموجّه لجمل تجريبية |
| `python -m core.leave` / `python -m core.admin_orders` | يعيد بناء القوالب (`template_leave.docx` من `base.docx`، ثم `template_orders.docx` منه) — نادراً ما يلزم |

### الاختبارات — `python tests/run_all.py` يشغّلها كلها (شغّله بعد أي تعديل)
| الأمر | يفحص |
|---|---|
| `python tests/test_parsers.py` | المحلّلات بجمل ثابتة: التاريخ، المدة، الأرقام، أرقام الاختيار، أوامر التحكم، الفئة، الجنس، جهة الملاك، الأسماء، الموجّه. **آخر تشغيل: 174 حالة، 0 مشاكل**. أي خطأ فهم يُصلَّح: أضف جملته هنا |
| `python tests/test_people.py` | صفحة الموظفين (تعديل/إضافة/إعادة تسمية/حذف)، تسجيل `manual`، حفظ الحوار لا يمسح تعديل الويب، ودمج الاستيراد (26 فحصاً) |
| `python tests/test_edit_similar.py` | «تعديل حقل» من المعاينة (أوامر وإجازة، ومع تغيير الاسم والرجوع)، و«أمر مشابه» من `archive.jsonl` (36 فحصاً: ومنها الاعتماد التلقائي للملاك والتوقيع، والرجوع فوقهما، وتغيير الاسم يمسح «من مكان») |
| `python tests/test_place_order.py` | أرقام الأماكن ثابتة: المكان الجديد في الآخر، والترتيب يبقى بعد إعادة التحميل (على نسخة مؤقتة من fixture) |
| `python tests/test_all_clauses.py` | يولّد كل مقطع وكل زوج مسموح ويتأكد أنه لا تبقى رموز قالب. **آخر تشغيل 2026-11-18: 188 تركيبة، 0 مشاكل** |
| `python tests/test_question_order.py` | كل الأوامر ومتغيّراتها والإجازة الاعتيادية تسأل الاسم أولاً ثم (الجنس) ثم الوصف/الفئة. **آخر تشغيل: 28 حالة، 0 مشاكل** |
| `python tests/test_dialog.py` | حوار مكتوب (سيناريوهات) على بيانات ثابتة `tests/fixture_data.json`، ويكتب في مجلد مؤقت (لا يمس `orders/` ولا `data.json`) |

في الطرفية على ويندوز: استعمل `PYTHONIOENCODING=utf-8` عند تشغيل سكربتات تطبع عربي، وإلا تظهر رموز مشوّهة.

المكتبات (`requirements.txt`): faster-whisper, sounddevice, numpy, rapidfuzz, python-docx, docxtpl,
arabic-reshaper, python-bidi, pyttsx3, piper-tts, text2tashkeel, onnxruntime. الويب لا يحتاج مكتبات إضافية (http.server).

---

## الهيكلية

```
main.py              → core.voice.main  (نسخة صوتية/طرفية)
webapp.py            → core.web_server.main (واجهة ويب)
core/
  paths.py           كل المسارات (ROOT, TEMPLATES, OUTPUT=orders/, DATA_FILE, SETTINGS_FILE, SPEC_FILE, ...)
  constants.py       BACK/CANCEL, SAMPLE_RATE=16000, تلميحات whisper (HINT_*), سؤال النوع TYPE_Q
  arabic_io.py       P() طباعة عربية بالطرفية (reshape+bidi)، n2w/digits_to_words أرقام←كلمات للنطق
  data.py            load_data/save_data/update_data (قفل DATA_LOCK + قراءة أحدث نسخة + نسخة احتياطية)، place_rows/add_place، mark_manual
  people.py          صفحة الموظفين: search/places/save_person/delete_person، ودمج الاستيراد merge_import
  parsers.py         المحلّلات: norm(), Parsed, أوامر التحكم, الأرقام والمدة والتاريخ, الفئة, الجنس, NameIndex
  choices.py         nums()/pick_num()/menu_parser(): اختيار بالأرقام «1»، «١»، «الثاني»، «خمسة وعشرين»، «5+4»
  router.py          route(text): هل الطلب إجازة أم أوامر أخرى (وأيها)
  leave.py           الإجازة الاعتيادية: CATEGORIES, build_body(), render(), build_template()
  admin_orders.py    محرك الأوامر العام المبني على orders_spec.json: detect, needed_fields, build_order, render
  docx_tools.py      compact_blank_lines (الأمر بصفحة وحدة), duplicate_as_second_page / is_two_copies (النسختان)
  dialog.py          OrdersMixin: حوار الأوامر (اختيار النوع، الأسئلة، المعاينة، الحفظ، remember في data.json)
  assistant.py       Assistant(OrdersMixin): الحوار الأساسي + حوار الإجازة؛ الإدخال/الإخراج عبر say/listen/typed/emit_trace
  voice.py           VoiceAssistant(Assistant): مايك + faster-whisper + Speaker (Piper أو SAPI/pyttsx3)
  web_server.py      WebAssistant(Assistant) + Session (خيط لكل محادثة) + HTTP Handler
  print_word.ps1     الطباعة عبر Word COM (يستدعيه web_server)
web/                 index.html, app.js, styles.css (واجهة دردشة RTL، تعرّف كلام ونطق)، manage.js (لوحتا الموظفين والأرشيف)
templates/           base.docx (ملف ورد الأصلي), template_leave.docx, template_orders.docx (قوالب docxtpl)
models/              ar_JO-kareem-medium.onnx (صوت Piper عربي)
orders/              الملفات الناتجة + archive.csv (إجازات) + archive_orders.csv (أوامر) + archive.jsonl (إجابات كل أمر لـ «أمر مشابه»)
backups/             نسخ مؤرخة من data.json قبل كل تعديل
samples/             نماذج ورد حقيقية مرجعية (إجازات، انفكاك ومباشرة، تقاعد...) — ليست جزءاً من الكود
tests/               run_all.py, test_parsers.py, test_place_order.py, test_people.py, test_edit_similar.py, test_all_clauses.py, test_question_order.py, test_dialog.py, fixture_data.json
tools/               import_staff.py (استيراد xlsx بدون openpyxl — openpyxl غير مثبت)
```

### مبدأ التصميم الأهم
**منطق الحوار مكتوب مرة واحدة** في `Assistant` + `OrdersMixin`، وكل واجهة ترث وتستبدل فقط:
`say(text)`, `listen(hint, silence)`, `typed(prompt)`, `emit_trace(text)`, `confirm(q)`, `open_file(path)`
(والويب يستبدل أيضاً `preview`/`preview_o` ليرسل حدث معاينة منظّم، و`save`/`save_o` ليعلن رابط الملف).
أي تعديل على قواعد الفهم أو الأسئلة يُعمل في `assistant.py`/`dialog.py`/`parsers.py` فيصل لكل الواجهات.

---

## مسار الحوار

1. `Assistant.run()` → `choose_type()`: يعرض `TYPE_MENU` (1=اجازة اعتيادية ثم مقاطع spec بترتيبها) ويقبل رقماً أو
   أكثر للدمج (`7+6`، الأول هو الأساسي) أو نصاً حراً يمر على `router.route()`.
2. **إجازة** → `run_one()`: الأسئلة من `Assistant.active(A)`:
   `name → [gender] → category → staff → [place إن كانت الفئة تتطلبه] → days → start → [deputy, deputy_gender للمدير]`.
   الفئة تُخمَّن من بيانات الشخص المحفوظة (`assistant.guess_category`: المنصب ثم كلمات الوصف الوظيفي كاملة، و«منسب» = مكلف) وتُعرض للتأكيد؛ المعاون أو بلا وصف ← قائمة مرقمة.
   الاسم والمعاون يُبحث عنهما في القاعدة (`self.people.match`)، فالجنس والملاك ومدرسته المحفوظة تأتي منها (المدرسة تُقترح للتأكيد). مدرسة الإجازة تصير `place` المحفوظ للشخص.
3. **أوامر** → `run_orders(ids)`: الحقول من `admin_orders.needed_fields(ids)`، و`active_o` يرتبها:
   الاسم ← (الجنس) ← الوصف، ثم **كل** الأسئلة المطلوبة والاختيارية معاً بترتيب `dialog.ORDER` الطبيعي (من ← إلى، الأيام ← `keep_place`، و`work_place` بعد كل التواريخ لأنه لسطر نسخة الإدارة فقط)، ثم `signer`.
   «أي الأيام؟» (`which_days`) لا يُسأل إلا بعد إدخال عدد أيام. الاختصاص (`_specialty`): لا يُسأل إذا الوصف فيه «اختصاص»، ويُقترح المحفوظ.
   المتغيّر يمكن أن يغيّر نص سؤال مكتوب (`questions`، مثل رقم الأمر الوزاري في قطع الخمس سنوات).
   **اعتماد تلقائي بلا سؤال** (`auto_answer` ← `Parsed.auto=True`، ويُطبع «← … (للتغيير: تعديل حقل)»): جهة الملاك المحفوظة مع الشخص (الأوامر والإجازة)،
   والتوقيع الافتراضي (`signer` = None). كلاهما يُسأل فعلاً من «تعديل حقل» (`self._editing`)، و«رجوع» يتخطاهما للسؤال الذي قبلهما (علم `back` في الحلقتين).
   الملاك يظهر في معاينة الويب للمراجعة.
4. كل سؤال عبر `ask(question, parser, hint)`: يلتقط أوامر التحكم أولاً (رجوع/إعادة/إلغاء)، ثم يمرر للمحلّل.
   حالات `Parsed.status`: `ok` | `confirm` (نعم/لا، ومع `fallback` = اعتماد ما كُتب كإدخال جديد) | `choose` (قائمة مرشحين) | `retry`.
5. نهاية الأسئلة → معاينة → `1) اعتماد  2) رجوع  3) إلغاء  4) تعديل حقل` (`dialog.preview_pick`، و`preview_menu` للطرفية/الصوت).
   الرجوع يعيد لآخر سؤال. «تعديل حقل» (`choose_edit` + `FIELD_LABELS`) يعرض الحقول المجابة مرقّمة، يسأل المختار فقط ثم يرجع للمعاينة
   (يُسأل أيضاً ما صار مطلوباً بسبب تغيير متغيّر؛ و«رجوع» أثناءه = المعاينة بلا تغيير). تغيير الاسم يمسح الحقول التابعة له (`PERSON_DEPENDENTS`، ومنها `from_place`/`work_place` لأنها تُقترح من مكانه) فتُسأل من جديد.
6. الحفظ: ملف في `orders/` باسم `YYYYMMDD_HHMMSS_[ids+]_الاسم.docx` + سطر في CSV الأرشيف + سطر في `archive.jsonl`
   (`dialog.log_answers`: كل الإجابات بقيمها، والتواريخ `{"__date": ...}`) + `remember()` يضيف الشخص/الجنس/الوصف/جهة الملاك/الاختصاص/المكان
   والأماكن الجديدة إلى `data.json` عبر `update_data` (يقرأ أحدث نسخة من القرص فلا يمسح تعديلات صفحة الموظفين)، ويسجّل الحقول المتغيّرة في `manual`.
7. **أمر مشابه**: `Assistant.run(similar=سجل)` ← `prefill_from` (الشخص يُحدَّث من القاعدة) ← `run_orders(ids, prefill)`/`run_one(prefill)`
   تذهب للمعاينة مباشرة ويُسأل فقط ما نقص. `run()` يستدعي `refresh_data()` قبل كل أمر فتظهر تعديلات صفحة الموظفين.

**الأسئلة بجنس صاحب الأمر**: نصوص `dialog.QUESTIONS` بصيغة `[مذكر/مؤنث]` وتُحسم بـ `dialog.gq(text, A)` (`female_in(A)`: جنس الشخص المحفوظ أو جواب سؤال الجنس؛ المذكر إذا بعد ما معروف). `voice.FIXED_PROMPTS` يجهّز الصيغتين. أي سؤال جديد فيه ضمير للشخص يُكتب بنفس الصيغة.

أوامر التحكم (`parsers.COMMANDS`): yes/no/repeat/back/skip/approve/cancel. الكلمات ≤ حرفين مطابقة تامة فقط،
والباقي تشابه ≥ 90 (كان 85 فصارت «الاء» = إلغاء و«كرار»/«سعيد» = إعادة)؛ الأخطاء الإملائية الشائعة تُضاف للقائمة صراحةً («الغا»، «اعاد»). الحقول الاختيارية تُتخطى بـ `0` أو «تخطي».
أرقام الكتب (`prev_ref`, `letter_ref`, `st_ref`) **تُكتب بلوحة المفاتيح دائماً** بصيغة `44113 في 20/10/2026`.

`place` المحفوظ مع الشخص يُقترح للتأكيد في سؤالي `work_place` و`from_place` (`dialog.SUGGEST_PLACE`)؛ عند الرفض يُسأل عادياً. إدخال `work_place` جديد يحدّث `place` للشخص.

---

## المحلّلات (`core/parsers.py` + `core/choices.py`)
- `norm()`: أرقام هندية←عربية، إزالة التشكيل والتطويل، إأآ←ا، ى←ي، ة←ه. **كل مقارنة تمر عليه**.
- `parse_date(text, today)`: «اليوم/غداً/بعد غد»، `20/10/2026`، «ثلاثة وعشرين أيلول»، «أول الشهر»، «آخر الشهر».
  بلا سنة: يختار السنة الأقرب (±6 أشهر) **أولاً** ثم يتحقق من اليوم ويحسب «آخر الشهر» عليها (حتى يُقبل 29 شباط للسنة الكبيسة القادمة). يرجع `day_name fmt_date`.
- `parse_days`: 1..90 (وفي الأوامر `_days7` يحدها بـ 7 لأيام الأسبوع).
- `NameIndex.match`: المطابقة الحرفية فقط تُقبل بصمت؛ أي تشابه (WRatio ≥ 60) يُعرض للتأكيد أو الاختيار،
  وتحت 60 يُقترح كإدخال جديد.
- `choices.nums()`: أرقام الاختيار من القوائم. يفهم 0..19 والعشرات بالكلام («اثنين وثلاثين» ← 32، مهم لقائمة الأماكن الطويلة)،
  والآحاد تُجمع مع العشرات بعدها فقط؛ غير ذلك أرقام منفصلة للدمج («سبعة وستة» و`5+4` ← رقمان).
- `parse_category` يعطي الأولوية: employee > principal > assigned > teacher. الجذر الموجود حرفياً بالكلمة يُقدَّم على التشابه
  (كانت «مدرس» ← مدير لأن تشابهما 75).

---

## ملفات البيانات (JSON)

### `data.json` — قاعدة الأسماء والأماكن (تتغير تلقائياً)
```json
{"people": [{"name": "...", "gender": "m|f|", "staff": "literacy|general|contract|",
             "job_desc": "...", "place": {"name": "...", "kind": "مدرسة|مركز|..."},
             "specialty": "...", "position": "مدير|معاون (اختياري)"}],
 "schools": ["..."], "centers": ["..."],
 "other_places": ["..."], "other_places_rows": [{"name": "...", "kind": "قسم|ديوان|جهة"}],
 "place_order": ["... ترتيب قائمة الأماكن المرقّمة ..."]}
```
قائمة الأماكن المرقّمة في الحوار **ثابتة الترقيم**: ترتيبها محفوظ في `place_order` (قائمة أسماء)، وأي مكان جديد يُضاف في آخرها
(`dialog.init_orders` يرتّب، و`remember` يضيف). بدون `place_order` (بيانات قديمة أو بعد الاستيراد) يُهيّأ بالترتيب الافتراضي:
schools (مدرسة) ثم centers (مركز) ثم الأخرى، ويُحفظ مع أول حفظ. مكان موجود بالقوائم وغير موجود في `place_order` يظهر في الآخر.
**الاستيراد يعيد الترقيم** (بيانات جديدة بالكامل).

حقول إضافية: `manual` (قائمة الحقول المصحّحة يدوياً، و`added` = شخص أُضيف يدوياً)، `import_name` (الاسم الأصلي بالملف لمن أُعيدت تسميته)،
و`deleted_people` على مستوى الملف (محذوفون من صفحة الموظفين لا يرجعهم الاستيراد).

**مصدر البيانات الحالي**: `النجف جميع البيانات.xlsx` (ورقة «المراكز» للأماكن، و«المجمّع» للموظفين) عبر `tools/import_staff.py`.
آخر استيراد 2026-11-18: 442 شخص (247 مديرية عامة، 188 محو أمية، 8 عقود)، 33 مدرسة، 31 مركز
(البيانات التجريبية القديمة في `backups/data_20261118_170209_270845.json`).
- `gender` مخمَّن من الاسم الأول (قوائم FEMALE/MALE في السكربت)؛ الأسماء المشتركة (نور، صفاء، سلام، وسام، نبراس...) تبقى فارغة فتُسأل بالحوار.
- `staff`: انظر قسم «جهة الملاك» أدناه.
- `job_desc` بصيغة `[معلم/معلمة] [مكلف/مكلفة] في مدرسة (X)` ويُحسم بالجنس (`g()`) عند العرض والتوليد.
- أسماء الأماكن تُحفظ بدون البادئة «مدرسة/مركز» (النوع في `kind`)، وبإملاء الملف («لمحو الأمية» بالهمزة).

### `settings.json`
- مراجع تتغير بالتاريخ: `ministerial_orders`, `admin_orders`, `directors_general`, `dept_heads` (مدير القسم: احمد محمد الموسوي)،
  كل عنصر `{"from": "YYYY-MM-DD", "ref"|"name"}`. يُختار آخر مدخل `from <= تاريخ الإصدار` عبر `ref_by_date` / `ministerial_ref`.
  عند تغيّر أمر وزاري أو مدير عام: **أضف مدخلاً جديداً بتاريخ** ولا تحذف القديم.
- `academic_year_start_month` (=9).
- `dept_two_copies`: تفعيل النسختين لأوامر مدير القسم (انظر «الموقّع والنسختان»).
- `tts_speed`: سرعة قراءة Piper (حالياً 1.3؛ 1 عادي).

### `orders_spec.json` — تعريف الأوامر (بيانات فقط، المحرك واحد)
- **صيغة النص**: `[مذكر/مؤنث]` يُحسم بالجنس (`g()`); `<<...>>` مقطع اختياري يسقط إن نقص أحد حقوله; `{حقل}` من الإجابات.
- `basis` + `basis_order`: عبارات الاستناد (letter, law, admin_order, ministerial, prev_order, attach_prev, statement,
  free_basis, request, request_other, supervisor_note, request_margin, health, min_cut...). الاستناد يُؤخذ من **المقطع الأول** فقط.
- `followup_preamble`: ديباجة الانفكاك/المباشرة (بناءً على الأمر المرقم...).
- `exec` + `exec_rank`: عبارة التنفيذ؛ عند الدمج يؤخذ الأعلى رتبة.
- `signers`: dept (مدير القسم، الاسم `DEPT_BY_DATE` من settings/dept_heads)، dg (المدير العام، الاسم `DG_BY_DATE`)، dg_acting (ء. المدير العام).
- `copies` + `copies_order`: «نسخة منه إلى»؛ `AUTO_ADMINS` تصبح إدارة المدرسة/المركز/كليهما حسب أنواع الأماكن، و`AUTO_STAFF` حسب جهة الملاك (`staff_copies`).
- `fields`: أسئلة الحقول وأنواعها.
- `clauses`: كل نوع أمر. المفاتيح: `title, kind (order|followup), aliases, basis, exec, signer, copies, text, ask, ask_opt, defaults`،
  واختيارياً `solo` (لا يُدمج)، `variant_field` + `variants` (متغيّرات)، `subject`، `signer_by_days`.

**قواعد المحرك**: لا يُدمج `order` مع `followup`. `note` يُضاف لآخر فقرة فقط. الحقول المشتقة (`DERIVED`) لا تُسأل:
`who, who_named, who_nisab, who_prev, days_text, person, admin_ref, min_ref`. إن كان استناد `request` موجوداً
يصبح `who` = «الموما اليه اعلاه». `prev_for` يُفعّل إذا كان الأمر السابق «إجازة».
`_admins`: مكانان مختلفان من نفس النوع ← «إدارة المدارس/المراكز»؛ يرجع None (فلا تُطبع نسخة الإدارة) إذا لم يوجد مكان نوعه مدرسة أو مركز.

**إضافة نوع أمر جديد = إضافة clause في `orders_spec.json` فقط** (+ سؤال في `dialog.QUESTIONS` إن كان الحقل جديداً،
وإضافته إلى `dialog.ORDER`)، ثم تشغيل الاختبارات.

---

## المقاطع الحالية

| id | العنوان | kind |
|---|---|---|
| assign | تكليف | order |
| assign_manager | تكليف بالوكالة (مدير) | order |
| confirm_assign | تثبيت تكليف | order |
| complete_quota | اكمال نصاب | order |
| change_place | تغيير جهة تكليف | order |
| relieve_acting | اعفاء | order |
| transfer | نقل | order |
| contract_post | تنسيب (عقد) | order |
| cancel_assign | الغاء تكليف | order |
| release | انفكاك | followup |
| start | مباشرة | followup |
| appoint, secondment, loan, extend_assign | تعيين/انتداب/إعارة/تمديد تكليف | order |
| sick_leave | إجازة مرضية (`solo`) | order |
| cut_leave | قطع إجازة (متغيّرات حسب نوع الإجازة) | order |
| release_start | انفكاك ومباشرة (4 متغيّرات، `solo`) | followup |

### انفكاك ومباشرة (`release_start`) — من نماذج `samples/انفكاك ومباشرة/*`
متغيّر حسب `after` (القائمة: 1 بعد التكليف، 2 بعد تغيير جهة التكليف، 3 بعد إنهاء تكليف، 4 بعد إجازة مرضية):
- `assign` / `change_place` / `end_assign` (نفس الصيغة؛ المضمون من `defaults.prev_content` ولا يُسأل: تكليف / تغيير جهة تكليف / انهاء تكليف):
  «المتضمن ({prev_content}) السيد (…) …» + «انفك… من {from_place}» + «باشر… في {to_place}»؛
  نسخة المديرية العامة هنا «قسم التعليم العام والملاك» (`staff_copies` بالمتغيّر) + «لاتخاذ ما يلزم» (`literacy_action`).
  `moves_to: to_place` ← بعد الحفظ يصير مكان المباشرة هو `place` المحفوظ للشخص، ويتحدث `job_desc` بـ `dialog.moved_job_desc`
  (يستبدل المكان المنفك منه — بأقواس أو بدونها — وإلا آخر «مدرسة/مركز (…)» في الوصف؛ بلا مكان يبقى كما هو).
- `sick` (بعد إجازة مرضية): «المتضمن (إجازة مرضية)<< مدتها …>> للسيدة (…)» + انفك/باشر بدون أماكن؛
  نسخة المديرية العامة «الموارد البشرية» + «مع الأوليات» (`literacy_ref`)؛ مكان الدوام اختياري لسطر الإدارة.

المتغيّر يدعم أيضاً: `preamble` (بدل `followup_preamble`)، `text` كقائمة (كل عنصر فقرة)، `copies`، `staff_copies`، `moves_to`.
مقطعا `release` و`start` المنفصلان باقيان للحالات العامة؛ «انفكاك ومباشرة» نصاً يذهب إلى `release_start`.

### الإجازة المرضية (`sick_leave`) — من نماذج `samples/اجازات واحالات/*مرضية*`
الاستناد `health` (كتاب دائرة الصحة + المستشفى + الرقم). المدة `leave_days` (1..90) ونصها `leave_days_text`:
(يوم واحد)/(يومين)/(n ايام) حتى 10/(n يوم) فوق 10.
النسخ: سطر جهة الملاك (`AUTO_STAFF`) ثم دائماً «قسم محو الأمية/ شعبة الشؤون الادارية... لاتخاذ ما يلزم»
+ إدارة المدرسة/المركز (إن أُدخل `work_place`) + الملفة.

### قطع الإجازة (`cut_leave`) — من نماذج `samples/اجازات واحالات/*قطع*`
مقطع واحد بـ **متغيّرات** حسب `leave_type` (`variant_field` + `variants` في spec، و`admin_orders.variant()`):
regular (استناد الأمر الوزاري، مدير القسم)، sick (مدير القسم)، maternity و iddah (كتاب وزارة التربية ث/11324، مكتب المدير العام،
وسطر الإدارة «اعلامنا بالمباشرة»)، five_years، unpaid_year؛ وأي نوع حر يُكتب يصبح «إجازة {النوع}».
- المتغيّر يحدد: `title`/`phrase` (← `variant_title`/`variant_phrase` المشتقة)، `basis`، `signer`، `copies_extra`، `admins_start`.
- عنوان الأمر من `subject` في المقطع (`قطع {variant_title}`). اختياري: المدة «البالغة»، تاريخ المباشرة، مكان الدوام.
- المتغيّر يمكن أن يحمل `text` و`ask_opt` خاصين. مثال five_years (يوقّعه مدير القسم): استناد `min_cut` =
  «بناءً على الامر الوزاري المرقم ({letter_ref}) المتضمن قطع إجازة (خمس سنوات) {who_for}» ونص «على ان تكون المباشرة في بداية العام الدراسي».
- لذلك `needed_fields(ids, ans=...)` تأخذ الإجابات، و`run_orders` يعيد حساب الأسئلة في كل خطوة للمقاطع ذات `variant_field`.

الموجّه: إذا وُجد انفكاك/مباشرة في الجملة تُحذف بقية المقاطع («مباشرة بعد قطع الاجازة» ← start فقط).

---

## الموظفون والاستيراد (`core/people.py`)
- **صفحة الموظفين** في الويب: بحث (كل الكلمات في الاسم/الوصف/المكان/الاختصاص)، تعديل كل الحقول، إضافة، إعادة تسمية، حذف.
  كل تعديل يمر على `update_data` (قفل + أحدث نسخة + نسخة احتياطية) ويسجّل الحقل في `manual`. المكان الجديد يُضاف لآخر قائمة الأماكن.
- **الاستيراد** (`merge_import`): الحقول في `manual` تُؤخذ من القاعدة الحالية، الاسم المعدّل يبقى (مطابقة بـ `import_name`)،
  المضافون يدوياً يبقون، المحذوفون لا يرجعون، الأماكن غير الموجودة بالملف تبقى، وترتيب الأماكن القديم كما هو والجديد في الآخر.
- التصحيحات التي سبقت تسجيل `manual` (4 أشخاص: مها جاسم محمد عبد الله، علي عمران موسى، اسراء مهند فيصل، سارة محمد ساجت) عُلّمت يدوياً في 2026-11-18 بمقارنة القاعدة بالإكسل.

## جهة الملاك (`staff`) ونسخة «منه إلى»
القاعدة (من المستخدم، ومطابقة للنماذج):

| القيمة | المعنى | السطر المضاف في «نسخة منه إلى» |
|---|---|---|
| `contract` | موظف عقد | «قسم التعليم العام والملاك / العقود» |
| `general` | ملاك المديرية العامة (مكلف في القسم أو المدارس أو المراكز) | «قسم الموارد البشرية» |
| `literacy` | ملاك قسم محو الامية | لا شيء إضافي |

تُطبَّق على: الإجازة المرضية، الإجازة الاعتيادية (`leave.copies_for` + `STAFF_COPY`)، `release` و`start` (مفتاح `staff` في ask وcopies)،
و`release_start` (بنص خاص لكل متغيّر عبر `staff_copies`).

**كيف تُحدَّد** (بالترتيب):
1. **الاستيراد** (`tools/import_staff.py`): المنصب «عقود» أو اسم ينتهي بملاحظة «عقد» ← contract (يُفحص أولاً)؛
   نوع الملاك «تكليف/تنسيب/نقل داخلي» ← general؛ «ملاك محو الأمية» ← literacy.
2. **التخمين** إن لم تكن محفوظة: من الوصف الوظيفي `dialog.guess_staff` (عقد/عقود ← contract، مديرية ← general، ملاك قسم/ملاك محو/قسمنا ← literacy)؛
   وفي الإجازة الاعتيادية افتراضي حسب الفئة `leave.STAFF_DEFAULT` (teacher/principal ← literacy، assigned/employee ← general).
3. **المحفوظ يُعتمد بلا سؤال** (طلب المستخدم 2026-11-22؛ يُغيَّر من «تعديل حقل»). المخمَّن فقط يُعرض للتأكيد (`dialog.ask_staff`):
   «جهة الملاك: … هل هذا صحيح؟» وإلا قائمة من 3 (`parse_staff` يقبل الكلام أيضاً).
   القيمة المصحّحة تُحفظ مع الشخص عند الاعتماد.

سامبل «مروة مؤيد» (ملاك محو أمية وبيه سطر الموارد البشرية) **غلط** حسب المستخدم — لا يُعتمد.

---

## الموقّع والنسختان وطول الصفحة

**الموقّع** (الإجازة المرضية والاعتيادية): 5 أيام فما دون مدير القسم، وأكثر المدير العام.
- الاعتيادية: `leave.signer_for` + `DEPT_MAX_DAYS`، والقالب `template_leave.docx` فيه `{{ signer_name }}`/`{{ signer_title }}` (P[10]/P[11]).
- المرضية: `signer_by_days` في المقطع (`admin_orders.default_signer`)، وسؤال التوقيع يعرض الافتراضي ويمكن تغييره.

**نسختان لأوامر مدير القسم** (`dept_two_copies`): كل أمر يوقّعه مدير القسم يُكرَّر محتواه في صفحة ثانية
(`docx_tools.duplicate_as_second_page`، `pageBreakBefore` على أول فقرة من النسخة الثانية)، ويُطبع «صفحتان لكل ورقة»
فتطلع النسختان على A4 واحدة وكل نسخة بترويستها (الترويسة في رأس الصفحة).
يُطبَّق في `admin_orders.render` (حسب `signer_title`) وفي `leave.render` (المدة ≤ `DEPT_MAX_DAYS`). أوامر المدير العام نسخة واحدة.

**الأمر بصفحة وحدة**: قالب الأوامر موروث من الإجازة وفيه 7 أسطر فارغة قبل التوقيع و6 قبل «نسخة منه» (كان الانفكاك والمباشرة ينزل لصفحتين).
`admin_orders.render` يستدعي `docx_tools.compact_blank_lines(keeps=blank_lines_for(ctx))`: عدد الأسطر الفارغة يُحسب من طول النص
(نموذج معايَر بالوورد: سطر الجسم 0.7 سم/78 حرف، سطر النسخ 0.5 سم/140 حرف، السطر الفارغ 1 سم، بحد أقصى 7 و6).
فُحص على 52 أمراً (كل الأنواع × قصير/طويل): كلها صفحة وحدة.
للفحص: `print_word.ps1 -DryRun` يرجع `OK|عدد_الصفحات|الطابعة` بدون طباعة؛ ولرؤية الصفحة: تصدير PDF بالوورد ثم PyMuPDF (مثبّت في scratchpad فقط).

---

## الإجازة الاعتيادية (`core/leave.py`)
منفصلة عن محرك spec، نصها مبني في `build_body()`. الفئات `CATEGORIES`:
`teacher` (معلم مدرسة), `assigned` (معلم مكلف — يضيف «اقسام محو الامية» للمرجع), `principal` (مدير — يتطلب معاوناً),
`employee` (موظف في المديرية — بلا مكان وبلا رصيد سنوي). النسخ من `copies_for(category, staff)`.

---

## واجهة الويب (`core/web_server.py` + `web/`)

### الأساس و API
- جلسة واحدة عامة (`MANAGER`)؛ الحوار يعمل في خيط، والمتصفح يعمل long-poll.
- `GET /api/events?since=N` (أحداث: say, await, preview, file, error, end)، `POST /api/input {text}`،
  `POST /api/session` (محادثة جديدة)، `GET /api/history`، `GET /api/file/<name>.docx`، `POST /api/open {name}` (يفتح في Word عبر os.startfile)،
  `POST /api/print {name}`، `POST /api/transcribe`، `GET /api/voice`، `POST /api/tts {text}`.
- `GET /api/people?q=&limit=`، `GET /api/places`، `POST /api/people/save {original, person}`، `POST /api/people/delete {name}`،
  `GET /api/archive?q=&from=&to=` (كل الأوامر مع `similar` إن كانت إجاباته محفوظة)، `POST /api/session {similar: اسم الملف}` (أمر مشابه).
- لوحتا «الموظفون» و«الأرشيف» (`web/manage.js`، أزرار تحت «أمر جديد»)، والرابط `/#people` أو `/#archive` يفتحهما مباشرة. `app.js` يعرّض `window.App`.
- `pretty_file` يقرأ نوع الأمر من اسم الملف بأطول معرّف أولاً (كان `release_start` يظهر «انفكاك» واسم الشخص «start …»).
- الخيارات المرقمة التي يطبعها `emit_trace` بصيغة `1) نعم  2) لا` تُحوّل تلقائياً لأزرار (`parse_options`).

### الطباعة
`POST /api/print` يطبع على **الطابعة الافتراضية** عبر Word (`core/print_word.ps1`، PowerShell + COM، Word 2010 مثبت):
إذا الملف بنسختين (`docx_tools.is_two_copies`) يطبع «صفحتان لكل ورقة» (`PrintZoomColumn=2, PrintZoomRow=1`)، وإلا طباعة عادية.
`-DryRun` للفحص بدون طباعة، و`-ToFile x.prn` يطبع لملف بدل الورق. زر «طباعة» في بطاقة الحفظ وأيقونة طابعة في السجل.
مزالق COM مع Word 2010 من PowerShell: `PrintOut` بوسائط مسمّاة عبر `InvokeMember` (تمرير `[Type]::Missing` يعطي «The number must be between -32765 and 32767»)،
و`Close`/`Quit` تحتاج `[ref]` وإلا يبقى WINWORD مخفي معلّق.
**لا تختبر بطباعة فعلية بدون إذن المستخدم.**

### التعرف على الكلام
- **الأولوية (طلب المستخدم):** بوجود الإنترنت تعرّف Google عبر كروم (`ar-IQ`، يكتب أثناء الكلام، أدق للعربي)؛ بدونه أو عند خطأ
  `network`/`service-not-allowed` ← whisper المحلي تلقائياً (`googleDown` حتى يرجع حدث `online`). الحالة تظهر «(Google)» أو «(محلي)».
- **whisper المحلي**: المتصفح يسجّل (MediaRecorder + كشف سكوت 1.2ث) ويرسل webm إلى `POST /api/transcribe`، والخادم يحوّله بـ `Transcriber`
  (`--model`، الافتراضي `C:\whisper-small`، يُحمَّل بالخلفية عند التشغيل؛ `--no-whisper` لتعطيله). تلميح السؤال الحالي (`Session.hint`) يُمرَّر كـ initial_prompt.
  فك الصوت بـ `web_server.decode_audio` (av مباشرة) لأن `faster_whisper.decode_audio` لا يتوافق مع av 19.
  الإعدادات: `beam_size=1`، `without_timestamps`، `condition_on_previous_text=False`، 6 خيوط. medium أدق قليلاً لكنه أبطأ 4 مرات على هذا المعالج (i7-13620H، بدون NVIDIA) — غير مستعمل.
- **المايك التلقائي** (`scheduleAutoMic`): Google يسلّم النص النهائي قبل ما تنسد جلسته، فالسؤال الجاي ممكن يوصل والجلسة بعدها مفتوحة ← ينتظر ويعيد المحاولة (لا يستسلم)،
  والجلسة تُسد فوراً عند النص النهائي، والنتائج المتأخرة تُتجاهل (كانت ترجع النص للخانة فيعتبرها كتابة يدوية). إرسال نص Google بعد 0.1 ث.

### القراءة الصوتية (Piper)
- اختيار المستخدم: صوت «كريم» المحلي، لا أصوات أونلاين. `POST /api/tts` ← WAV من `Narrator` (يلف `voice.Speaker` مع تشكيل text2tashkeel). `--no-tts` لتعطيله.
  صوت المتصفح احتياط فقط (ويندوز هنا ما بيه أي صوت عربي، فقط Zira الإنجليزي).
- **القراءة جملةً جملة** (`web_server.split_sentences` = `splitSentences` في app.js: بعد ؟ ! : أو نقطة تنهي كلمة، و«م.م.» ما تتقطع):
  الجملة الأولى تُقرأ فوراً والتالية تتولّد أثناءها. التجهيز المسبق بالجمل (`FIXED_PROMPTS` + بدايات الأسئلة المتغيرة مثل «وصفها المحفوظ:»)،
  ويتوقف مؤقتاً ما دام اكو طلب حي (`Speaker.live`). سجل `[tts]` بنافذة الخادم يبين زمن كل جملة.
  **أي جملة ثابتة جديدة تُضاف لـ `voice.FIXED_PROMPTS`.**
- السرعة: `tts_speed` ← `Speaker.syn_config()` يمرر `length_scale = 1/speed`. التغيير يحتاج إعادة تشغيل الخادم (الصوت مخزّن مؤقتاً).
- كروم يمنع تشغيل الصوت قبل أي نقرة بالصفحة: يظهر تنبيه «اضغط أي مكان…» بدل السكوت.

---

## ملاحظات / مزالق
- `leave.py` و`admin_orders.py` يقرآن `settings.json`/`orders_spec.json` **عند الاستيراد**؛ أي تعديل في الكود أو الإعدادات يحتاج إعادة تشغيل الخادم.
- سطر اسم الموقّع (P[10] بالأصل) كان سطراً فارغاً بخط 1 نقطة (`sz=2`) فالاسم كان مخفياً؛ صار ينسخ تنسيق سطر العنوان (P[11]) في القالبين وفي `leave.build_template`. أي حقل جديد يوضع في فقرة فارغة: افحص `w:sz` لتشغيله.
- القوالب تعتمد على أرقام فقرات ثابتة في `base.docx` (مثلاً P[3], P[12], P[20]) — تعديل ملف الورد الأصلي قد يكسر `build_template`.
- `test_dialog.py` يعتمد على ترقيم الأماكن في `tests/fixture_data.json` وعلى ترتيب المقاطع؛ إذا تغيّر ترتيب المقاطع حدّث السيناريوهات.
- فهرس الأسماء (`init_orders`) يحمل `position` أيضاً (كان ناقصاً فلم يكن `guess_category` يعرف المدير من منصبه).
- لقطة شاشة للواجهة بدون نقر: كروم `--headless=new --timeout=3000 --screenshot=... "http://127.0.0.1:PORT/#people"`
  (`--virtual-time-budget` يعلّق بسبب long-poll). حقل التاريخ يظهر مقلوب الحروف في كروم بدون واجهة (لم يُتحقق منه في كروم العادي).
- `samples/` فيها ملفات Word مؤقتة (`~$*.docx`, `~WRL*.tmp`) تُتجاهل.
- مشكلة مايك سابقة: كان مكتوماً بويندوز (Muted=True). الفحص: تسجيل بـ sounddevice — peak ≈ 0.00003 يعني مكتوم، وصوت الغرفة الطبيعي ≈ 0.01–0.03.
