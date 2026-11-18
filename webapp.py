# -*- coding: utf-8 -*-
"""واجهة ويب محلية لنظام الأوامر والإجازات.

التشغيل:
    python webapp.py
    python webapp.py --port 8080 --no-browser
"""
from core.web_server import main

if __name__ == "__main__":
    main()
