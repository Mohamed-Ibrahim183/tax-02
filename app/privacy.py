"""PII guard aligned with Egypt's Personal Data Protection Law No. 151 of 2020.

Detects and masks 14-digit Egyptian National IDs and 9-digit Tax Registration
Numbers (TRN) *before* any processing, retrieval, analytics or logging.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# 14-digit Egyptian National ID: century digit (2 or 3) + 13 digits.
_NID = re.compile(r"(?<!\d)[23]\d{13}(?!\d)")
# 9-digit Tax Registration Number, optionally grouped as 123-456-789 / 123 456 789.
_TRN = re.compile(r"(?<!\d)\d{3}[-\s]?\d{3}[-\s]?\d{3}(?!\d)")
_MOBILE = re.compile(r"(?<!\d)(?:\+20[ -]?|0020[ -]?|0)1[0125](?:[ -]?\d){8}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")

NID_MASK = "[NATIONAL_ID_REDACTED]"
TRN_MASK = "[TAX_REG_NO_REDACTED]"

REMINDER_AR = (
    "تنبيه الخصوصية: تم إخفاء بيانات شخصية (رقم قومي أو رقم تسجيل ضريبي) من رسالتك ولم تُعالج أو تُخزَّن. "
    "يرجى عدم إرسال بيانات شخصية أو ضريبية سرية؛ يلتزم المساعد بقانون حماية البيانات الشخصية رقم 151 لسنة 2020 "
    "وبسرية البيانات الضريبية."
)
REMINDER_EN = (
    "Privacy reminder: personal data (National ID / Tax Registration Number) was detected and masked; "
    "it was not processed or stored. Please do not share personal or confidential tax data. "
    "This assistant follows Egypt's Personal Data Protection Law No. 151 of 2020 and tax-data confidentiality."
)


@dataclass
class PIIResult:
    text: str
    detected: bool = False
    types: list[str] = field(default_factory=list)
    count: int = 0
    reminder_ar: str = ""
    reminder_en: str = ""

    def as_dict(self) -> dict:
        return {
            "detected": self.detected,
            "types": self.types,
            "count": self.count,
            "reminder_ar": self.reminder_ar,
            "reminder_en": self.reminder_en,
        }


def mask_pii(text: str) -> PIIResult:
    """Return the text with national IDs / TRNs masked plus a bilingual reminder."""
    if not text:
        return PIIResult(text="")
    normalized = text.translate(_AR_DIGITS)
    types: list[str] = []
    count = 0

    def _sub(pattern: re.Pattern, mask: str, label: str, src: str) -> str:
        nonlocal count
        found = pattern.findall(src)
        if found:
            count += len(found)
            if label not in types:
                types.append(label)
        return pattern.sub(mask, src)

    # National IDs first so a 14-digit number is never partially read as a TRN.
    normalized = _sub(_NID, NID_MASK, "national_id", normalized)
    normalized = _sub(_TRN, TRN_MASK, "tax_registration_number", normalized)
    detected = count > 0
    return PIIResult(
        text=normalized,
        detected=detected,
        types=types,
        count=count,
        reminder_ar=REMINDER_AR if detected else "",
        reminder_en=REMINDER_EN if detected else "",
    )


def redact_ticket_text(text: str) -> str:
    """Keep contact details and taxpayer identifiers out of queue records."""
    # Strip complete numbers before the shorter taxpayer-number pattern can split them.
    without_contact = _MOBILE.sub("[PHONE_REDACTED]", _EMAIL.sub("[EMAIL_REDACTED]", text.translate(_AR_DIGITS)))
    return mask_pii(without_contact).text
