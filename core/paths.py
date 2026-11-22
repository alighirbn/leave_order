# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
OUTPUT = ROOT / "orders"
WEB = ROOT / "web"
MODELS = ROOT / "models"
BACKUPS = ROOT / "backups"
DATA_FILE = ROOT / "data.json"
SETTINGS_FILE = ROOT / "settings.json"
SPEC_FILE = ROOT / "orders_spec.json"
LEAVE_TEMPLATE = TEMPLATES / "template_leave.docx"
ORDERS_TEMPLATE = TEMPLATES / "template_orders.docx"
BASE_DOCX = TEMPLATES / "base.docx"
PIPER_DEFAULT = MODELS / "ar_JO-kareem-medium.onnx"
# موديل التعرف المحلي على الصوت: داخل مجلد النظام أولاً (فيكفي نسخ المجلد لحاسبة أخرى)، وإلا C:\whisper-small
WHISPER_DEFAULT = MODELS / "whisper-small" if (MODELS / "whisper-small" / "model.bin").exists() else Path(r"C:\whisper-small")
