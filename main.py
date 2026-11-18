# -*- coding: utf-8 -*-
"""نظام أمر الإجازة بالصوت: سؤال ← جواب بالمايك ← تأكيد (نعم/لا) ← السؤال التالي.

التشغيل:
    python main.py --model C:\\whisper-small
    python main.py --list-devices
    python main.py --device 1
    python main.py --list-voices
    python main.py --push
    python main.py --speak
"""
from core.voice import main

if __name__ == "__main__":
    main()
