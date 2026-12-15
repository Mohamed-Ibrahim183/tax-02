"""Source selection for reviewed provisions of the income tax law."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import FacilitationPackage
from .official import reviewed_corpus_package
from .tax_answers import ReviewedAnswer

INCOME_LAW = ("law", 91, 2005)
INCOME_REGULATIONS = ("decree", 991, 2005)
INCOME_LAW_ID = "real-estate-eta-income-hub-331b14c49"
INCOME_REGULATIONS_ID = "real-estate-eta-income-hub-8faaedd97"

_ARTICLE = re.compile(r"\b(?:article|(?:ال|لل|بال)?ماده) (?:رقم )?(\d+|four|الرابعه)(?! (?:مكرر\w*|bis|ter)\b)\b")
_ORIGINAL = re.compile(r"\b(?:original|as enacted|as issued|الاصلي|الاصليه|قبل التعديل|عند صدوره)\b")


@dataclass(frozen=True)
class IncomeProvision:
    source_id: str
    excerpt: str
    page: int
    title_ar: str
    title_en: str
    answer_ar: str
    answer_en: str

    def answer(self, package: FacilitationPackage | None) -> ReviewedAnswer | None:
        if not package:
            return None
        source = reviewed_corpus_package(self.source_id)
        if not source:
            return None
        return ReviewedAnswer(
            f"{package.id}-provision-page-{self.page}",
            source.id, f"{source.source_url}#page={self.page}",
            self.title_ar, self.title_en, None, self.answer_ar, self.answer_en, (self.excerpt,), (),
        )


_BASE_PROVISIONS = {
    "17": IncomeProvision(
        INCOME_LAW_ID, "ويتحدد صافي الربح على أساس قائمة الدخل المعدة وفقًا لمعايير المحاسبة المصرية", 14,
        "المادة 17 من قانون الضريبة على الدخل رقم 91 لسنة 2005", "Article 17 of Income Tax Law 91/2005",
        "تحدد المادة 17 أرباح النشاط التجاري والصناعي بعد خصم التكاليف واجبة الخصم. وتشمل الإيرادات أرباح بيع الأصول والتعويضات التي تحددها المادة، وأرباح التصفية خلال الفترة الضريبية. ويتحدد صافي الربح من قائمة الدخل المعدة وفقًا لمعايير المحاسبة المصرية [1].",
        "Article 17 calculates commercial and industrial profits after deductible costs. It includes specified asset-sale gains and compensation, as well as liquidation profits during the tax period. Net profit is determined from the income statement prepared under Egyptian Accounting Standards [1].",
    ),
    "18": IncomeProvision(
        "eta-law-no-151-of-2026", "الضريبية ٢٠٢٧ وما قبلها", 9,
        "المادة السادسة من القانون رقم 151 لسنة 2026 بشأن المادة 18 من قانون الضريبة على الدخل رقم 91 لسنة 2005",
        "Article Six of Law 151/2026 on Article 18 of Income Tax Law 91/2005",
        "ألغت المادة السادسة من القانون 151 لسنة 2026 المادة 18 من قانون الضريبة على الدخل، مع استمرار سريان القواعد والأسس والإجراءات الصادرة تنفيذًا لها على الفترة الضريبية 2027 وما قبلها [1].",
        "Article Six of Law 151/2026 repealed Article 18 of the Income Tax Law and preserves the rules, bases and procedures issued under it for the 2027 tax period and earlier [1].",
    ),
    "8": IncomeProvision(
        "eta-law-no-7-of-2024", "صافي الدخل لا يتجاوز 600,000", 1,
        "المادة 8 من قانون الضريبة على الدخل بصيغة القانون 7 لسنة 2024",
        "Article 8 of Income Tax Law 91/2005 as amended by Law 7/2024",
        "جدول شرائح المادة 8 موجود في الصفحة الأولى من القانون 7 لسنة 2024. تختلف الشرائح بحسب مجموع صافي الدخل السنوي. وتحدد المادة الثانية تاريخ التطبيق بحسب نوع الدخل [1].",
        "The Article 8 tax table is on page 1 of Law 7/2024. The bands depend on total annual net income. Article Two sets commencement by income type [1].",
    ),
    "13": IncomeProvision(
        "eta-law-no-7-of-2024", "مبلغ 20000 جنيه إعفاءً شخصيًا سنويًا للممول", 2,
        "المادة 13، البند 1، من قانون الضريبة على الدخل بصيغة القانون 7 لسنة 2024",
        "Article 13(1) of Income Tax Law 91/2005 as amended by Law 7/2024",
        "حدد القانون 7 لسنة 2024 الإعفاء الشخصي السنوي في المادة 13، البند 1، بمبلغ 20,000 جنيه. وتوضح المادة الثانية قواعد بدء التطبيق [1].",
        "Law 7/2024 sets the annual personal allowance in Article 13(1) at EGP 20,000. Article Two gives the commencement rules [1].",
    ),
    "42": IncomeProvision(
        "eta-gazette-correction-149-150-151-of-2026", "المادة المشار إليها هي (٤٢)", 2,
        "المادة 42 من قانون الضريبة على الدخل بعد استدراك القانون 151 لسنة 2026",
        "Article 42 of Income Tax Law 91/2005 after the Law 151/2026 Gazette correction",
        "أكد الاستدراك أن حكم ضريبة التصرفات العقارية المشار إليه هو المادة 42، وأن النص المصحح يحدد سعر الضريبة بنسبة 2.5% من إجمالي قيمة التصرف في العقارات المبنية المشمولة بالحكم [1].",
        "The Gazette correction identifies Article 42 as the property transfer provision. The corrected text specifies a 2.5% rate on the gross transfer value of built property covered by the provision [1].",
    ),
}

_REGULATIONS_ARTICLE_4 = IncomeProvision(
    INCOME_REGULATIONS_ID, "كل نشاط لا يساهم في تحقيق دخل يخضع للضريبة في مصر", 4,
    "المادة 4 من اللائحة التنفيذية لقانون الضريبة على الدخل",
    "Article 4 of Executive Decree 991/2005",
    "في نص اللائحة الصادرة بالقرار 991 لسنة 2005، تعرّف المادة 4 العمل التمهيدي أو المساعد بأنه نشاط لا يساهم في تحقيق دخل يخضع للضريبة في مصر [1].",
    "In the regulations issued by Decree 991/2005, Article 4 defines preparatory or auxiliary work as activity that does not contribute to generating income taxable in Egypt [1].",
)

_HISTORICAL_PROPERTY_TRANSFER = IncomeProvision(
    "eta-law-no-158-of-2018", "أو الأراضي للبناء عليها عدا القرى", 1,
    "المادة 42 من قانون الضريبة على الدخل بصيغة القانون 158 لسنة 2018",
    "Article 42 of Income Tax Law 91/2005 as amended by Law 158/2018",
    "في صيغة القانون 158 لسنة 2018، نصت المادة 42 على ضريبة بنسبة 2.5% من إجمالي قيمة التصرف المشمول بالحكم في العقارات المبنية أو الأراضي للبناء عليها، مع استثناء القرى. هذه صيغة تاريخية للمادة [1].",
    "In the version enacted by Law 158/2018, Article 42 set a 2.5% tax on the gross transfer value of covered built property or land for building, excluding villages. This is the historical provision [1].",
)


REVIEWED_INCOME_PROVISIONS = (*_BASE_PROVISIONS.values(), _REGULATIONS_ARTICLE_4, _HISTORICAL_PROPERTY_TRANSFER)


def income_provision(query: str, instruments: frozenset[tuple[str, int, int]]) -> IncomeProvision | None:
    articles = _ARTICLE.findall(query)
    if len(articles) != 1 or _ORIGINAL.search(query):
        return None
    article = "4" if articles[0] in {"four", "الرابعه"} else articles[0]
    if article == "13" and re.search(r"\b(?:13|clause|paragraph|البند|الفقره) (?:[2-9]|[1-9]\d+)\b", query):
        return None
    if INCOME_REGULATIONS in instruments and instruments <= {INCOME_LAW, INCOME_REGULATIONS}:
        return _REGULATIONS_ARTICLE_4 if article == "4" else None
    # An explicit historical tax year belongs with that year's instruments.
    years = {int(year) for year in re.findall(r"\b(?:19\d\d|20\d\d)\b", query)}
    property_2018 = ("law", 158, 2018)
    if (article == "42" and property_2018 in instruments
            and instruments <= {INCOME_LAW, property_2018} and years <= {2005, 2018}):
        return _HISTORICAL_PROPERTY_TRANSFER
    if INCOME_LAW not in instruments or years - {year for _, _, year in instruments}:
        return None
    provision = _BASE_PROVISIONS.get(article)
    if instruments == {INCOME_LAW}:
        return provision
    if article in {"8", "13"} and instruments == {INCOME_LAW, ("law", 7, 2024)}:
        return provision
    if article in {"18", "42"} and instruments == {INCOME_LAW, ("law", 151, 2026)}:
        return provision
    return None
