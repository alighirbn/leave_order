# -*- coding: utf-8 -*-
"""شهادة HTTPS محلية لصفحة الموبايل (طلب المستخدم 2026-11-27): مايك المتصفح بالموبايل يعمل على https فقط.
شهادة ذاتية التوقيع لعنوان الحاسبة على الواي فاي تُصنع أول مرة في certs/ (مستثنى من git ومن حزمة التثبيت)،
وتُجدَّد إذا تغيّر العنوان أو قارب انتهاؤها. الموبايل يحذّر مرة واحدة («الاتصال غير خاص» ← متقدم ← متابعة)."""
import ipaddress, json, socket, ssl
from datetime import datetime, timedelta, timezone

from core.paths import ROOT

CERTS = ROOT / "certs"
DAYS = 820                         # أقل من 825 (حد كروم/أبل لشهادات الخوادم)


def available():
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def _meta(folder):
    try:
        return json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def needs_new(ips, folder=None, now=None):
    folder = folder or CERTS
    m = _meta(folder)
    if not (folder / "cert.pem").exists() or not (folder / "key.pem").exists():
        return True
    if not set(ips) <= set(m.get("ips") or []):
        return True
    try:
        until = datetime.fromisoformat(m["until"])
    except (KeyError, ValueError):
        return True
    return until - (now or datetime.now(timezone.utc)) < timedelta(days=30)


def make_cert(ips, folder=None):
    """يصنع cert.pem وkey.pem (EC P-256) لعناوين ips + localhost واسم الحاسبة."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder = folder or CERTS
    folder.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Leave Order (local)")])
    now = datetime.now(timezone.utc)
    ips = sorted(set(ips) | {"127.0.0.1"})
    san = [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips] + [x509.DNSName("localhost")]
    host = socket.gethostname()
    if host and host.isascii():
        san.append(x509.DNSName(host.lower()))
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=DAYS))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    (folder / "key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                                       serialization.PrivateFormat.PKCS8,
                                                       serialization.NoEncryption()))
    (folder / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder / "meta.json").write_text(json.dumps({"ips": ips, "until": (now + timedelta(days=DAYS)).isoformat(),
                                                  "made": now.isoformat()}), encoding="utf-8")
    return folder / "cert.pem", folder / "key.pem"


def context(ips, folder=None):
    """ssl.SSLContext للخادم، أو None إذا المكتبة غير مثبتة. يصنع/يجدد الشهادة عند الحاجة."""
    if not available():
        return None
    folder = folder or CERTS
    ips = [ip for ip in ips if ip]
    if needs_new(ips, folder):
        make_cert(ips, folder)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    return ctx
