"""Evidence-backed Treasury and securities lookups by transaction period."""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import replace
from datetime import date

from .models import FacilitationPackage
from .official import reviewed_corpus_package
from .tax_answers import ReviewedAnswer

_PAYMENT = "eta-treasury-payment-guide-2021"
_D55 = "eta-decree-no-55-of-2021"
_D428 = "eta-decree-no-428-of-2021"
_D610 = "eta-guide-for-decree-610-of-2020"
_L30 = "eta-law-no-30-of-2023"
_L151 = "eta-law-no-151-of-2026"
_L153 = "eta-law-no-153-of-2026"

_MARCH_2021 = date(2021, 3, 1)
_SEPT_2021 = date(2021, 9, 1)
_JUNE_2023 = date(2023, 6, 16)
_JULY_2026 = date(2026, 7, 29)


def _entry(topic, source, page, effective, ar_title, en_title, ar, en, excerpt):
    # Page URLs are resolved from the verified indexed package.
    return ReviewedAnswer(f"treasury-{topic}", source, f"#page={page}", ar_title, en_title, effective,
                          ar + " [1].", en + " [1].", (excerpt,), ())


_E_PAYMENT = _entry(
    "payment-decree", _D55, 2, _MARCH_2021, "المادة الأولى من القرار 55 لسنة 2021", "Decree 55/2021 Article One",
    "حدد القرار بدء استخدام منظومة الدفع الإلكتروني لوزارة المالية في 1 مارس 2021 لسداد الضريبة على عوائد أذون الخزانة، وذكر النموذجين 2 و3 للإقرار عن الضريبة المستقطعة على عوائد سندات وأذون الخزانة",
    "Decree 55/2021 set 1 March 2021 as the start of e-payment for tax on Treasury-bill yields and specifies forms 2 and 3 for reporting withholding on Treasury bill and bond yields",
    "وفق النموذجين (2) و(3)",
)
_RECEIPT = _entry(
    "receipt", _PAYMENT, 6, _MARCH_2021, "دليل السداد الإلكتروني، خطوة طباعة الإيصال", "ETA payment guide, printing the receipt",
    "في الدليل المنشور، تظهر إمكانية طباعة إيصال السداد بعد تأكيد العملية",
    "The published ETA guide shows that you can print the payment receipt after confirming the transaction",
    "بعد تأكيد عملية السداد يمكن طباعة إيصال السداد",
)
_PAYMENT_START = _entry(
    "payment-start", _PAYMENT, 1, _MARCH_2021, "دليل السداد الإلكتروني، بدء الاستعلام", "ETA payment guide, starting the tax inquiry",
    "يوضح الدليل بدء الإجراء من الاستعلام الضريبي داخل تحصيل المدفوعات الضريبية، ثم إدخال تفاصيل الاستعلام والضغط على إرسال",
    "The guide starts with Tax Inquiry under Tax Payment Collection, then entering and submitting the inquiry details",
    "اختيار استعلام ضريبي من خانة تحصيل المدفوعات الضريبية",
)
_YIELD = _entry(
    "bill-yield", _L30, 13, _JUNE_2023, "المادة 58، الفقرة الثانية، بصيغة القانون 30 لسنة 2023", "Article 58(2) as amended by Law 30/2023",
    "تخضع عوائد أذون الخزانة للضريبة بنسبة 20% دون خصم تكاليف. ويورد دافع العوائد الضريبة للمأمورية المختصة في اليوم التالي للخصم",
    "Treasury-bill yields are taxed at 20% without cost deductions. The payer remits the tax to the competent office on the day after withholding",
    "وتخضع عوائد أذون الخزانة، والعوائد المسددة",
)
_OLD_GAINS = _entry(
    "historical-gains", _D428, 29, _SEPT_2021, "دليل القرار 428 لسنة 2021، أرباح غير المقيمين من أذون الخزانة",
    "Decree 428/2021 guide, nonresident gains on Treasury bills",
    "عرض دليل 428 لسنة 2021 الأرباح الرأسمالية لغير المقيمين من التصرف في أذون الخزانة ضمن المعاملة الخاضعة للضريبة، مع مراعاة اتفاقية منع الازدواج الضريبي ذات الصلة. هذا وصف للمعاملة التي يعرضها الدليل في تلك الفترة",
    "The 2021 guide described nonresident capital gains on disposing of Treasury bills as taxable, subject to the applicable double-tax treaty. This describes the treatment set out in that historical guide",
    "يعرض الدليل التاريخي المعاملة الضريبية لأرباح غير المقيمين من التصرف في أذون الخزانة",
)
_REPEAL = _entry(
    "repeal-2023", _L30, 19, _JUNE_2023, "المادة التاسعة من القانون 30 لسنة 2023", "Article Nine of Law 30/2023",
    "ألغت المادة التاسعة من القانون 30 لسنة 2023 الفقرة الثانية من المادة الأولى من القانون 182 لسنة 2020 اعتبارًا من 16 يونيو 2023. تحديد معاملة عملية بعينها يتطلب معرفة نوع الورقة والإقامة الضريبية وتاريخ التصرف",
    "From 16 June 2023, Article Nine of Law 30/2023 repealed the second paragraph of Article One of Law 182/2020. Treatment of a particular transaction depends on the instrument, tax residence and disposal date",
    "القانون رقم ١٨٢ لسنة ٢٠٢٠",
)
_MID_GAINS = _entry(
    "disposal-2023", _L30, 7, _JUNE_2023,
    "المادة 46 مكررًا 3 (الفقرة الأولى) بصيغة القانون 30 لسنة 2023",
    "Article 46 bis 3 (first paragraph) as amended by Law 30/2023",
    "لتاريخ التصرف المذكور، ارجع إلى صيغة 2023 للمادة 46 مكررًا 3 التي تناولت الأرباح الرأسمالية من التصرف في الأوراق المالية أو الحصص. يلزم أيضًا مراجعة أحكام أذون الخزانة الخاصة والاتفاقية الضريبية ذات الصلة لتحديد المعاملة",
    "For the stated disposal date, see the 2023 version of Article 46 bis 3, which addressed capital gains on disposal of securities or company interests. The specific Treasury-bill rules and any applicable tax treaty also matter for determining liability",
    "عمليات مبادلة الأسهم التي تتم",
)
_NEW_GAINS = _entry(
    "nonresident-bills-2026", _L151, 3, _JULY_2026, "المادة 46 مكررًا 3 بصيغة القانون 151 لسنة 2026",
    "Article 46 bis 3 as amended by Law 151/2026",
    "من 29 يوليو 2026، لا تسري الضريبة الواردة في المادة 46 مكررًا 3 على الأرباح الرأسمالية التي يحققها غير المقيم من التصرف في أذون الخزانة. الحكم يخص أرباح التصرف في الأذون",
    "From 29 July 2026, the tax in Article 46 bis 3 does not apply to a nonresident’s capital gains on disposal of Treasury bills. This rule concerns disposal gains on bills",
    "الأرباح الرأسمالية التى يحققها غير المقيم من التصرف فى أذون الخزانة",
)
_OLD_FORM = _entry(
    "nonresident-form", _D610, 6, None, "دليل القرار 610 لسنة 2020، خطوات غير المقيمين", "Guide under Decree 610/2020, nonresident procedure",
    "يوضح دليل 610 لسنة 2020 تقديم نموذج غير المقيمين إلى مكتب الضريبة على عوائد الأوراق المالية وسداد الضريبة وتقديم مستندات التسوية عند الطلب",
    "The guide under Decree 610/2020 describes filing the nonresident form with the securities tax office, paying the tax and supplying settlement documents on request",
    "تقديم نموذج غير المقيمين إلى مكتب الضريبة على عوائد الأوراق المالية",
)
_NEW_UNLISTED = _entry(
    "nonresident-unlisted-2026", _L151, 3, _JULY_2026, "المادة 46 مكررًا 3 بصيغة القانون 151 لسنة 2026",
    "Article 46 bis 3 as amended by Law 151/2026",
    "من 29 يوليو 2026، يلتزم غير المقيم عند التصرف في أوراق مالية غير مقيدة أو حصص بالشركات بحساب وتوريد ضريبة الأرباح الرأسمالية خلال 60 يومًا من المعاملة، وفق إجراءات اللائحة التنفيذية",
    "From 29 July 2026, a nonresident disposing of unlisted securities or company interests must calculate and remit capital gains tax within 60 days of the transaction, under the implementing procedures",
    "من تاريخ المعاملة، وذلك وفق",
)
_LISTED_WAIVER = _entry(
    "listed-share-waiver", _L151, 9, _JULY_2026,
    "المادة الخامسة من القانون 151 لسنة 2026", "Article Five of Law 151/2026",
    "تقرر المادة الخامسة التجاوز عن ضريبة الأرباح الرأسمالية غير المسددة على التصرف في الأسهم المقيدة بالبورصة المصرية خلال الفترة من 16 يونيو 2023 حتى بدء العمل بالقانون 151 لسنة 2026، مع مراعاة المادة الرابعة من القانون 30 لسنة 2023",
    "Article Five waives unpaid capital gains tax on disposals of Egyptian Exchange-listed shares from 16 June 2023 until Law 151/2026 took effect, subject to Article Four of Law 30/2023",
    "خلال الفترة من ١٦ يونيو ٢٠٢٣ حتى تاريخ بدء العمل",
)
_OLD_STAMP = _entry(
    "historical-stamp", _D428, 38, _SEPT_2021, "دليل القرار 428 لسنة 2021، ضريبة الدمغة على معاملات الأوراق المالية",
    "Decree 428/2021 guide, stamp tax on securities transactions",
    "يوضح دليل 2021 أن ضريبة الدمغة لا تسري على عمليات البيع والشراء في ذات اليوم وفق المعاملة التي يعرضها لذلك الوقت",
    "The 2021 guide says stamp tax did not apply to same-day purchases and sales under the historical treatment it describes",
    "ولا على عمليات البيع والشراء في ذات اليوم",
)
_NEW_STAMP = _entry(
    "same-day-stamp-2026", _L153, 1, _JULY_2026, "المادة 83 مكررًا بصيغة القانون 153 لسنة 2026", "Article 83 bis as amended by Law 153/2026",
    "من 29 يوليو 2026، يبلغ سعر ضريبة الدمغة لعمليات شراء وبيع الأوراق المالية المقيدة في ذات اليوم 0.25 في الألف لكل من البائع والمشتري، مع مراعاة استثناءات المادة",
    "From 29 July 2026, covered same-day purchases and sales of listed securities are subject to stamp tax at 0.25 per thousand for each of the buyer and seller, subject to the provision’s exclusions",
    "و (٠,٢٥) فى الألف",
)

_BILL = re.compile(r"\b(?:treasury bills?|t bills?|اذون الخزانه)\b")
_TREASURY = re.compile(r"\b(?:treasury (?:bills?|bonds?)|t bills?|(?:اذون|سندات) (?:وسندات )?الخزانه)\b")
_GAINS = re.compile(r"\b(?:capital gains?|(?:ال)?ارباح الراسماليه|ارباح التصرف)\b")
_NONRESIDENT = re.compile(r"\b(?:non ?residents?|(?:ل|ال)?غير (?:ال)?مقيم(?:ين)?)\b")
_UNLISTED = re.compile(r"\b(?:unlisted|غير المقيده|غير مقيده)\b")
_PAY = re.compile(r"\b(?:pay(?:ment)?|withhold\w* forms?|forms? [23]|(?:ال)?سداد|(?:ال)?نموذجين|(?:ال)?تحصيل)\b")
_RECEIPT_TERMS = re.compile(r"\b(?:receipt|ايصال)\b")
_STAMP = re.compile(r"\b(?:stamp (?:tax|duty)|ضريبه الدمغه)\b")
_LISTED = re.compile(r"\b(?:listed|exchange|المقيده|البورصه)\b")
_SAME_DAY = re.compile(r"\b(?:same day|نفس اليوم|ذات اليوم)\b")
_CUTOFF_QUESTION = re.compile(r"\b(?:current|now|today|حاليا|الان|الحالي)\b")
_MONTHS = (
    ("january","يناير"),("february","فبراير"),("march","مارس"),("april","ابريل"),("may","مايو"),
    ("june","يونيو","يونيه"),("july","يوليو","يوليه"),("august","اغسطس"),("september","سبتمبر"),
    ("october","اكتوبر"),("november","نوفمبر"),("december","ديسمبر"),
)
_MONTH_NUMBER = {name:i for i,names in enumerate(_MONTHS,1) for name in names}
MONTH_NAMES_PATTERN = "|".join(_MONTH_NUMBER)


def transaction_period(key, instruments, today):
    """Return the plausible earliest and latest dates, leaving year-only cutoffs explicit."""
    if re.search(r"\b(?:before|prior to|قبل)\b", key):
        return None
    numeric = re.search(r"\b((?:19|20)\d\d) (\d{1,2}) (\d{1,2})\b", key)
    if numeric:
        try:
            day = date(*map(int, numeric.groups()))
        except ValueError:
            return None
        return day, day
    named = re.search(rf"\b(\d{{1,2}}) ({MONTH_NAMES_PATTERN}) ((?:19|20)\d\d)\b", key)
    if not named:
        named_en = re.search(rf"\b({MONTH_NAMES_PATTERN}) (\d{{1,2}}) ((?:19|20)\d\d)\b", key)
        parts = (named_en[2], named_en[1], named_en[3]) if named_en else None
    else:
        parts = named.groups()
    if parts:
        try:
            day = date(int(parts[2]), _MONTH_NUMBER[parts[1]], int(parts[0]))
        except ValueError:
            return None
        return day, day
    month = re.search(rf"\b({MONTH_NAMES_PATTERN}) ((?:19|20)\d\d)\b", key)
    if month:
        m, y = _MONTH_NUMBER[month[1]], int(month[2])
        return date(y,m,1),date(y,m,monthrange(y,m)[1])
    explicit = re.findall(r"\b(?:in|during|for|في|عام|الفتره|سنه) ((?:19|20)\d\d)\b", key)
    remaining = {int(y) for y in re.findall(r"\b(?:19|20)\d\d\b", key)}
    years = remaining - {y for _,_,y in instruments}
    years.update(int(y) for y in explicit)
    if len(years)==1:
        y=next(iter(years))
        return date(y,1,1),date(y,12,31)
    if years or re.search(r"\b(?:before|after|prior|قبل|بعد)\b", key):
        return None
    return today,today


def treasury_answer(key: str, instruments: frozenset[tuple[str,int,int]], today: date,
                    *, transaction_window: tuple[date, date] | None = None) -> ReviewedAnswer | None:
    if instruments - {("law",91,2005),("law",111,1980),("law",182,2020),("law",199,2020),
                      ("law",30,2023),("law",151,2026),("law",153,2026),
                      ("decree",55,2021),("decree",428,2021),("decree",610,2020)}:
        return None
    period = transaction_window or transaction_period(key,instruments,today)
    if period is None:
        return None
    start,end=period
    historical_428=transaction_window is None and ("decree",428,2021) in instruments and not _CUTOFF_QUESTION.search(key) and start==today
    old_610=transaction_window is None and ("decree",610,2020) in instruments and not _CUTOFF_QUESTION.search(key) and start==today
    if _TREASURY.search(key) and _RECEIPT_TERMS.search(key) and start>=_MARCH_2021:
        entry=_RECEIPT
    elif (("decree",55,2021) in instruments or _TREASURY.search(key)) and _PAY.search(key) and not _GAINS.search(key):
        if start<_MARCH_2021: return None
        entry=_PAYMENT_START if re.search(r"\b(?:guide|inquiry|دليل|استعلام)\b", key) else _E_PAYMENT
    elif _STAMP.search(key) and _SAME_DAY.search(key):
        if end.year in {2021,2022} or historical_428:
            entry=_OLD_STAMP
        elif start>=_JULY_2026 and _LISTED.search(key) and not _UNLISTED.search(key):
            entry=_NEW_STAMP
        else:
            return None
    elif _NONRESIDENT.search(key) and _UNLISTED.search(key) and (_GAINS.search(key) or re.search(r"\b(?:form|نموذج|deadline|مهله)\b",key)):
        if old_610 or end<_JUNE_2023:
            entry=_OLD_FORM
        elif start>=_JULY_2026:
            entry=_NEW_UNLISTED
        else:
            return None
    elif _TREASURY.search(key) and (("law",182,2020) in instruments or re.search(r"\b(?:repeal\w*|الغاء|الغت)\b",key)):
        if start<_JUNE_2023: return None
        entry=_REPEAL
    elif _BILL.search(key) and _NONRESIDENT.search(key) and _GAINS.search(key):
        if historical_428 or (start>=_SEPT_2021 and end<_JUNE_2023):
            entry=_OLD_GAINS
        elif start>=_JULY_2026:
            entry=_NEW_GAINS
        elif start>=_JUNE_2023 and end<_JULY_2026:
            entry=_MID_GAINS
        else:
            return None
    elif _BILL.search(key) and not _GAINS.search(key) and re.search(r"\b(?:yield\w*|interest|عوائد|العوائد)\b",key):
        if start<_JUNE_2023: return None
        entry=_YIELD
    elif _LISTED.search(key) and not _UNLISTED.search(key) and _GAINS.search(key) and re.search(
        r"\b(?:waiv\w*|unpaid|التجاوز|غير المسدده|الماده الخامسه|article five|article 5)\b", key,
    ):
        if not (("law",151,2026) in instruments or _JUNE_2023<=start<=end<_JULY_2026):
            return None
        entry=_LISTED_WAIVER
    else:
        return None
    return entry if entry.applies(today) else None


def treasury_citation(entry: ReviewedAnswer, package: FacilitationPackage | None) -> ReviewedAnswer | None:
    if not package:
        return None
    source = reviewed_corpus_package(entry.source_id)
    return replace(entry, url=source.source_url + entry.url) if source else None


def treasury_period_needs_date(key: str, instruments: frozenset[tuple[str, int, int]], today: date) -> bool:
    applies_to_query = (_STAMP.search(key) and _SAME_DAY.search(key)) or (
        _GAINS.search(key) and _NONRESIDENT.search(key) and (_BILL.search(key) or _UNLISTED.search(key))
    )
    if not applies_to_query or not (period := transaction_period(key, instruments, today)):
        return False
    start, end = period
    return start < _JULY_2026 <= end
