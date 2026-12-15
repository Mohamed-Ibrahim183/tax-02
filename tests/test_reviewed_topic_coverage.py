"""Independent wording for every reviewed topic through the public chat and voice APIs."""
import json
from datetime import date
from pathlib import Path
from urllib.parse import urldefrag

import pytest

from app import asr, main, rag, tts
from app.embeddings import HashingEmbedder
from app.investment import reviewed_investment_answers
from app.llm_adapter import OpenAIAdapter
from app.migrate_eta_answers import migrate_eta_answers
from app.migrate_property_answers import migrate_property_answers, prepare_legacy_answer
from app.official import document_to_package, load_corpus, reviewed_corpus_package
from app.property_answers import PROPERTY_REVIEW_CATALOG
from app.reviewed_answers import AnswerTransition
from app.semantic_answers import _options, match_reviewed_answer
from app.store import Store
from app.tax_answers import ETA_REVIEWED_ANSWERS, _TRANSFER
from test_llm_voice import _call, wav_bytes


ROOT = Path(__file__).resolve().parents[1]
AUDIT_DATE = date(2026, 12, 14)
PARAPHRASES = json.loads((ROOT / "tests" / "fixtures" / "semantic_paraphrases.json").read_text(encoding="utf-8"))

# Each row gives a reviewed route, its primary or distinguishing citation, and independently
# phrased Egyptian Arabic, formal Arabic, and English questions, in that order.
CASES = (
    ("simplified-regime-sme", "eta-law-no-6-of-2025",
     "مين ينفع يدخل النظام المبسط بتاع الضرايب للمشاريع الصغيرة؟",
     "ما الحد الأقصى لحجم الأعمال للانتفاع بالنظام الضريبي المبسط؟",
     "Which small businesses can qualify for simplified taxation?"),
    ("eta-law-no-152-of-2026", "eta-law-no-152-of-2026",
     "لسه معايا لحد إمتى أقدم طلب تسوية نزاع ضريبي جديد؟",
     "متى ينتهي التقديم على طلبات إنهاء المنازعات الضريبية الجديدة؟",
     "How long do taxpayers have to submit a new tax dispute settlement application?"),
    ("vat-gazette-correction-149-2026", "eta-gazette-correction-149-150-151-of-2026#page=1",
     "الاستدراك بتاع قانون 149 لسنة 2026 غيّر إيه في المادة 28 مكرر؟",
     "ما التغيير الوارد في استدراك القانون رقم 149 لسنة 2026 بشأن المادة 28 مكرراً؟",
     "How was Article 28 bis of Law No. 149 of 2026 corrected in the Official Gazette?"),
    ("procedures-gazette-correction-150-2026", "eta-gazette-correction-149-150-151-of-2026#page=1",
     "الجريدة الرسمية صححت إيه في المادة 27 مكرر من قانون 150 لسنة 2026؟",
     "ما أثر استدراك القانون رقم 150 لسنة 2026 على نص المادة 27 مكرراً؟",
     "What wording changed in the correction to Article 27 bis of Law 150/2026?"),
    ("income-gazette-correction-151-2026", "eta-gazette-correction-149-150-151-of-2026#page=2",
     "في استدراك قانون 151 لسنة 2026، الفترات الضريبية في المادة 4 بتبدأ إمتى؟",
     "وفقاً للاستدراك، متى تبدأ الفترات الضريبية المشار إليها في المادة الرابعة من القانون رقم 151 لسنة 2026؟",
     "What start date does the corrigendum give for the tax periods under Article Four of Law 151/2026?"),
    ("eta-decree-450-2026-tax-dispute-form", "eta-decree-450-2026-tax-dispute-form#page=4",
     "منين أنزل استمارة تسوية نزاع مع مصلحة الضرايب؟",
     "أرغب في الحصول على نموذج طلب تسوية نزاع ضريبي.",
     "Can you send me the application template for settling a tax dispute?"),
    ("eta-decree-450-2026-customs-dispute-form", "eta-decree-450-2026-customs-dispute-form#page=3",
     "محتاج استمارة عشان أسوي نزاع جمركي.",
     "أين أجد استمارة إنهاء المنازعات الجمركية؟",
     "Please share the form for a customs dispute settlement application."),
    ("eta-law6-2025-form-1-10", "eta-law6-2025-form-1-10#page=253",
     "أجيب منين استمارة الاشتراك في نظام الضرايب المبسط؟",
     "ما الاستمارة المخصصة للتسجيل في نظام المحاسبة الضريبية المبسط؟",
     "Can you send me the enrollment form for the simplified tax scheme?"),
    ("eta-law6-2025-form-1-11", "eta-law6-2025-form-1-11#page=255",
     "أنزل منين الورق اللي أطلع بيه من النظام المبسط؟",
     "أين أجد استمارة العدول عن نظام المحاسبة المبسط؟",
     "Which form do I use to opt out of the simplified taxation system?"),
    ("eta-law6-2025-form-20", "eta-law6-2025-form-20#page=254",
     "هات لينك إقرار آخر السنة بتاع المحاسبة المبسطة.",
     "أين أجد استمارة الإقرار السنوي وفق المعاملة الضريبية المبسطة؟",
     "Please point me to the yearly declaration for the simplified tax system."),
    ("assessment", "real-estate-mof-guide",
     "العوايد السنوية على المباني بتتحسب على أساس إيه؟",
     "ما أساس احتساب الضريبة السنوية على العقارات المبنية؟",
     "How do they work out the annual assessment for tax on buildings?"),
    ("assessment_notice", "real-estate-mof-guide",
     "يعني إيه القيمة الإيجارية المقدرة في جواب العوايد اللي وصلني؟",
     "ما المقصود بالقيمة الإيجارية السنوية المقدّرة في إخطار الضريبة العقارية؟",
     "My property tax notice has an assessed rental value. What does that figure mean?"),
    ("principal_exemption", "real-estate-mof-guide",
     "شقتي اللي ساكن فيها ممكن تتعفى من العوايد؟",
     "أين أتحقق من شروط إعفاء المسكن الرئيسي من الضريبة العقارية؟",
     "Does the annual tax on buildings give an exemption for a primary residence?"),
    ("filing_extension", "real-estate-mof-deadline",
     "مدوا فترة تسليم إقرار العوايد بتاع 2026 لحد إمتى؟",
     "ما الموعد النهائي لإيداع إقرار الضريبة على العقارات المبنية عن عام 2026 بعد التمديد؟",
     "When is my 2026 declaration for the annual tax on buildings due after the extension?"),
    ("residential_form", "real-estate-rta-returns-b794c2ca2#page=1",
     "أجيب منين استمارة العوايد لوحدتي السكنية اللي في عمارة؟",
     "أين أجد استمارة الضريبة على العقارات المبنية لوحدة في بناء سكني؟",
     "Which annual property tax form do I need for a residential apartment?"),
    ("commercial_form", "real-estate-rta-returns-d21b0989a#page=1",
     "عايز استمارة العوايد لمحل موجود في مبنى تجاري لوحده.",
     "أي نموذج للضريبة العقارية يخص وحدة إدارية في مبنى مستقل؟",
     "Which annual tax declaration applies to a standalone commercial property?"),
    ("ownership_share", "real-estate-eta-transfer-hub-d47478f52#page=15",
     "أكتب إيه في خانة حصة المتصرف على منظومة بيع العقارات؟",
     "كيف أحدد حصة المتصرف في منظومة التصرفات العقارية الإلكترونية؟",
     "What goes in the seller’s share field in the property transfer portal?"),
    ("rental_notification", "real-estate-eta-rental-notify",
     "بأجّر الشقة مفروش. إزاي أبلّغ مأمورية الضرايب بتأجيرها؟",
     "كيف أبلغ مأمورية الضرائب عن تأجير العقار مفروشاً؟",
     "How should a landlord notify the tax office of a furnished letting?"),
    ("gazette", "real-estate-law-3-2026#page=3",
     "ألاقي فين نسخة الجريدة الرسمية لقانون 3 لسنة 2026 بتاع العوايد؟",
     "أين نُشر نص القانون رقم 3 لسنة 2026 بشأن الضريبة السنوية على العقارات المبنية؟",
     "Which Gazette issue printed Law No. 3 of 2026 on the annual tax on buildings?"),
    ("transfer_rate", "eta-law-no-151-of-2026#page=2",
     "هدفع نسبة قد إيه ضريبة لو بعت شقة؟",
     "ما سعر الضريبة المستحقة على بيع العقار ومتى يجب سدادها؟",
     "How much is the Egyptian tax on the sale of a flat, and when do I pay it?"),
    ("stamp-tax-types", "eta-law-no-111-of-1980#page=2",
     "قولي تفاصيل قانون ضريبة الدمغة",
     "ما المقصود بضريبة الدمغة وما أنواعها وفق القانون؟",
     "Could you give me an overview of Egypt's stamp duty law?"),
    ("stamp-tax-listed-securities", "eta-law-no-153-of-2026#page=1",
     "دمغة بيع الأسهم اللي في البورصة المصرية كام؟",
     "ما سعر ضريبة الدمغة على بيع الأوراق المالية المقيدة بالبورصة؟",
     "How much stamp duty is due when selling listed securities on the Egyptian Exchange?"),
    ("development-levy-establishment", "eta-law-no-147-of-1984#page=1",
     "إيه اللي قررته أول مادة في قانون 147 لسنة 1984 بتاع رسم التنمية؟",
     "ماذا أنشأت المادة الأولى من قانون رقم 147 لسنة 1984؟",
     "What levy did the first article of Law 147/1984 establish?"),
    ("development-levy-departure", "eta-law-no-148-of-2026#page=1",
     "كام رسم التنمية لما أسافر بره مصر؟",
     "ما قيمة رسم تنمية الموارد المالية عند مغادرة الأراضي المصرية؟",
     "What development fee applies when departing Egypt?"),
    ("development-levy-cement", "eta-law-no-148-of-2026#page=1",
     "رسم التنمية على طن الأسمنت كام؟",
     "ما مقدار رسم تنمية الموارد المالية على إنتاج الأسمنت؟",
     "What development levy is due per tonne of cement produced?"),
    ("vat-advertising-services", "eta-law-no-3-of-2022#page=11",
     "إيه ضريبة القيمة المضافة على خدمات الدعاية والإعلان؟",
     "كيف نظم القانون رقم 3 لسنة 2022 الضريبة على الخدمات الإعلانية؟",
     "What VAT did Law 3/2022 apply to advertising services?"),
    ("vat-simplified-supplier-registration", "eta-law-no-3-of-2022#page=2",
     "المادة 17 من قانون القيمة المضافة 67 لسنة 2016 بتقول إيه عن تسجيل الموردين؟",
     "ما ضوابط التسجيل المبسط للموردين الواردة في المادة رقم 17 من قانون رقم 67 لسنة 2016؟",
     "Who must use the simplified supplier registration under Article 17 of Law No. 67 of 2016?"),
    ("vat-imported-services", "eta-decree-no-24-of-2023#page=3",
     "قرار 24 لسنة 2023 بيقول إيه عن الخدمة اللي جاية من بره وبتستخدم في مصر؟",
     "كيف عرّف القرار رقم 24 لسنة 2023 الخدمات المستوردة المستخدمة في مصر؟",
     "How does Decree 24/2023 treat imported services used in Egypt?"),
    ("vat-e-liquid-2023", "eta-law-no-177-of-2023#page=3",
     "قانون 177 لسنة 2023 كان مقرر كام على سائل الفيب؟",
     "ما قيمة ضريبة الجدول على السائل الإلكتروني عند صدور القانون رقم 177 لسنة 2023؟",
     "What tax did Law 177 of 2023 set on e-liquid as enacted?"),
    ("vat-tobacco-2020", "eta-law-no-13-of-2020#page=3",
     "قانون 13 لسنة 2020 كان محدد كام للتبغ المسخن؟",
     "ما ضريبة الجدول التاريخية للتبغ المسخن بموجب القانون رقم 13 لسنة 2020؟",
     "What was the historic rate for heated tobacco under Law 13/2020?"),
    ("vat-tobacco-2017", "eta-law-no-208-of-2017#page=1",
     "القانون 208 لسنة 2017 كان حاطط كام ضريبة على التبغ؟",
     "ماذا قررت المادة الأولى من القانون رقم 208 لسنة 2017 بشأن التبغ؟",
     "What schedule rate did Law 208 of 2017 originally set for the tobacco item?"),
    ("vat-returns-2017", "eta-decree-no-329-of-2017#page=1",
     "ميعاد إقرار شهر أبريل كان إيه في قرار 329 لسنة 2017؟",
     "ما موعد تقديم إقرار أبريل بموجب القرار الوزاري رقم 329 لسنة 2017؟",
     "When was the April VAT return due under Ministerial Decree 329 of 2017?"),
    ("income-17", "real-estate-eta-income-hub-331b14c49#page=14",
     "في قانون ضريبة الدخل 91 لسنة 2005، المادة 17 بتحسب صافي الربح إزاي؟",
     "كيف تُحدد أرباح النشاط التجاري وفق المادة رقم 17 من قانون رقم 91 لسنة 2005؟",
     "How is net business profit measured under Article 17 of Income Tax Law No. 91 of 2005?"),
    ("income-18", "eta-law-no-151-of-2026#page=9",
     "إيه اللي حصل للمادة 18 من قانون 91 لسنة 2005 بعد التعديل؟",
     "هل بقيت القواعد السابقة للمادة رقم 18 من قانون الضريبة على الدخل رقم 91 لسنة 2005؟",
     "What became of Article 18 of Income Tax Law 91/2005 following the amendment?"),
    ("income-8", "eta-law-no-7-of-2024#page=1",
     "ألاقي فين شرايح المادة 8 من قانون 91 لسنة 2005؟",
     "أين نُشر جدول شرائح الضريبة للمادة رقم 8 من قانون رقم 91 لسنة 2005؟",
     "Where can I find the tax brackets under Article 8 of Law 91/2005?"),
    ("income-13", "eta-law-no-7-of-2024#page=2",
     "الإعفاء الشخصي بتاع المادة 13 من قانون 91 لسنة 2005 كام؟",
     "ما قيمة الإعفاء الشخصي المنصوص عليه في المادة رقم 13 من قانون رقم 91 لسنة 2005؟",
     "How much is the personal allowance under Article 13(1) of Law 91/2005?"),
    ("income-42-current", "eta-gazette-correction-149-150-151-of-2026#page=2",
     "المادة 42 من قانون 91 لسنة 2005 بتقول إيه على بيع الشقق بعد الاستدراك؟",
     "ما الحكم الوارد في المادة رقم 42 من قانون ضريبة الدخل رقم 91 لسنة 2005 بعد الاستدراك؟",
     "What is the corrected property sale provision in Article 42 of Law 91/2005?"),
    ("income-4-regulations", "real-estate-eta-income-hub-8faaedd97#page=4",
     "إيه معنى شغل تمهيدي في المادة 4 من قرار 991 لسنة 2005؟",
     "كيف تعرف المادة رقم 4 من القرار الوزاري رقم 991 لسنة 2005 العمل التمهيدي أو المساعد؟",
     "How does Article Four of Ministerial Decree 991/2005 define auxiliary activity?"),
    ("income-42-historical", "eta-law-no-158-of-2018#page=1",
     "المادة 42 وقت قانون 158 لسنة 2018 كانت بتقول إيه؟",
     "ما حكم التصرف العقاري في المادة 42 من قانون رقم 91 لسنة 2005 بصيغة القانون رقم 158 لسنة 2018؟",
     "What did the historical version of Article 42 in Law 158 of 2018 say?"),
    ("eta-law152-2020-form-25", "eta-law152-2020-form-25",
     "فين نموذج ٢٥ اللي كان بيتقدم للمشاريع الصغيرة؟",
     "أين أجد النموذج رقم 25 للإقرار السنوي للمشروعات الصغيرة وفق القانون رقم 152 لسنة 2020؟",
     "Can you find the historical annual tax return Form 25 for microenterprises?"),
    ("eta-law152-2020-form-waiver", "eta-law152-2020-form-waiver",
     "ألاقي فين استمارة التجاوز عن السنين اللي فاتت في قانون 152 لسنة 2020؟",
     "أطلب نموذج التجاوز عن المحاسبة الضريبية للسنوات السابقة وفق القانون رقم 152 لسنة 2020.",
     "Where is the prior years’ tax assessment waiver application under Law 152/2020?"),
    ("eta-law152-2020-form-msme-assessment", "eta-law152-2020-form-msme-assessment",
     "أنزل منين استمارة المحاسبة للمشروع الصغير في قانون 152 لسنة 2020؟",
     "أين أجد طلب المحاسبة الضريبية وفق القانون رقم 152 لسنة 2020 الخاص بتنمية المشروعات؟",
     "Can you send me the original tax assessment application under the MSME Development Law 152/2020?"),
    ("eta-law152-2020-form-income-assessment", "eta-law152-2020-form-income-assessment",
     "محتاج استمارة محاسبة المشروع الصغير بقانون ضريبة الدخل 91 لسنة 2005.",
     "أين نموذج طلب المحاسبة وفق قانون الضريبة على الدخل رقم 91 لسنة 2005 ضمن نماذج قانون رقم 152 لسنة 2020؟",
     "Where is the small business assessment form under regular income tax Law 91/2005?"),
    ("eta-law152-2020-form-capital-gains", "eta-law152-2020-form-capital-gains",
     "فين استمارة سداد ضريبة الأرباح الرأسمالية بتاعة قانون 152 لسنة 2020؟",
     "أين أجد نموذج أداء الضريبة على الأرباح الرأسمالية وفق القانون رقم 152 لسنة 2020؟",
     "Can you send me the capital gains tax payment form from the Law 152/2020 collection?"),
    ("eta-law152-2020-form-dividends", "eta-law152-2020-form-dividends",
     "فين ورقة سداد ضريبة توزيعات الأرباح في نماذج قانون 152 لسنة 2020؟",
     "أين أجد استمارة سداد الضريبة على توزيعات الأرباح طبقاً للقانون رقم 152 لسنة 2020؟",
     "Please share the dividend tax payment form in the Law 152/2020 collection."),
)


class AuditDate(date):
    @classmethod
    def today(cls):
        return AUDIT_DATE


def seed_missing_sources(store):
    """Supply narrow fixtures for sources held in the local index outside the checked-in corpus."""
    entries = [entry for pair in PROPERTY_REVIEW_CATALOG.values() for entry in pair]
    entries.extend(ETA_REVIEWED_ANSWERS)
    fixtures = {}
    for answer in entries:
        for entry in (answer, *answer.supporting_sources):
            fixture = fixtures.setdefault(entry.source_id, {
                "id": entry.source_id, "category": "real_estate_tax" if entry.source_id.startswith("real-estate-") else "",
                "url": urldefrag(entry.url).url, "title_ar": entry.reference_ar,
            })
            fixture.setdefault("excerpts", set()).update(entry.excerpts)
    for fixture in fixtures.values():
        if not store.get_package(fixture["id"]):
            store.upsert_package(document_to_package({**fixture, "text": "\n\n".join(sorted(fixture["excerpts"]))}))


@pytest.fixture(scope="module")
def audit_store():
    store = Store()
    load_corpus(store, ROOT / "data" / "official_corpus.json")
    seed_missing_sources(store)
    migrate_eta_answers(store)
    migrate_property_answers(store)
    yield store
    store._db.close()


@pytest.fixture(scope="module")
def audit_assistant(audit_store):
    return rag.Assistant(audit_store, embedder=HashingEmbedder(tokenizer=rag.tokenize))


@pytest.fixture
def audit_client(client, audit_store, audit_assistant, monkeypatch):
    monkeypatch.setattr(main, "store", audit_store)
    monkeypatch.setattr(main, "assistant", audit_assistant)
    monkeypatch.setattr(rag, "date", AuditDate)
    return client


def test_audit_includes_every_migrated_reviewed_topic(audit_store):
    topics = {topic for topic, *_ in CASES}
    assert set(PROPERTY_REVIEW_CATALOG) <= topics
    assert {entry.topic_id for entry in ETA_REVIEWED_ANSWERS} <= topics
    assert len(audit_store.reviewed_answer_list()) == len(PROPERTY_REVIEW_CATALOG) + len(ETA_REVIEWED_ANSWERS)


def check_transports(client, monkeypatch, question, lang, *, session_id=None):
    clip = wav_bytes(0.5)
    monkeypatch.setattr(asr, "transcribe_detailed", lambda *_: {
        "text": question, "language": lang, "duration": 0.5, "provider": "fixture", "model": "fixture",
    })
    monkeypatch.setattr(tts, "synthesize", lambda *_: {
        "engine": "fixture", "model": "fixture", "format": "wav", "audio": clip,
    })
    chat = client.post("/api/chat", json={"message": question, "session_id": session_id}).json()
    http = client.post("/api/voice/turn", files={"file": ("question.wav", clip, "audio/wav")},
                       data={"session_id": session_id} if session_id else None).json()
    events = _call(client, [clip], lang="auto", session_id=session_id)
    socket = next(event["response"] for event in events if event["type"] == "answer")
    for other in (http["response"], socket):
        for field in ("intent", "lang", "topic_id", "answer", "citations", "evidence"):
            assert other[field] == chat[field], (field, question)
    assert http["items"] and any(event["type"] == "audio" for event in events)
    assert chat["lang"] == lang
    return chat


@pytest.fixture(params=("builtin", "editor-approved"))
def transfer_catalogue(request, monkeypatch):
    store = Store()
    for source in (_TRANSFER, *_TRANSFER.supporting_sources):
        store.upsert_package(reviewed_corpus_package(source.source_id))
    if request.param == "editor-approved":
        content = prepare_legacy_answer(store, _TRANSFER, _TRANSFER, _TRANSFER.questions)
        draft = store.save_reviewed_answer(content, "editor", "Editor")
        submitted = store.transition_reviewed_answer(
            draft["id"], AnswerTransition(revision=draft["revision"], action="submit"), "editor", "Editor",
        )
        store.transition_reviewed_answer(
            draft["id"], AnswerTransition(revision=submitted["revision"], action="approve"), "reviewer", "Reviewer",
        )
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", rag.Assistant(store, embedder=HashingEmbedder(tokenizer=rag.tokenize)))
    monkeypatch.setattr(rag, "date", AuditDate)
    yield store
    store._db.close()


@pytest.mark.parametrize(("lang", "question", "historical", "ambiguous"), [
    ("en", "What is the property transfer tax rate?", "Actually the sale was in 2024", "Actually the sale was in 2026"),
    ("ar", "كام ضريبة التصرفات العقارية؟", "البيع كان في ٢٠٢٤", "البيع كان في ٢٠٢٦"),
])
def test_both_catalogue_origins_check_transaction_applicability(
    client, transfer_catalogue, monkeypatch, lang, question, historical, ambiguous,
):
    supported = check_transports(client, monkeypatch, question, lang)
    assert supported["answered_by"] == "verified-source" and len(supported["citations"]) == 2
    unusable = check_transports(client, monkeypatch, historical, lang, session_id=supported["session_id"])
    assert unusable["intent"] == "unsupported_tax" and not unusable["citations"] and not unusable["evidence"]
    needs_date = check_transports(client, monkeypatch, ambiguous, lang, session_id=supported["session_id"])
    assert needs_date["intent"] == "needs_clarification" and not needs_date["citations"] and not needs_date["evidence"]


@pytest.mark.parametrize(("lang", "question"), [
    ("en", "What is the property transfer tax rate?"), ("ar", "كام ضريبة التصرفات العقارية؟"),
])
@pytest.mark.parametrize("failure", ["missing-passage", "moved-url", "expired-source", "future-support"])
def test_both_catalogue_origins_require_every_active_source(
    client, transfer_catalogue, monkeypatch, lang, question, failure,
):
    supported = check_transports(client, monkeypatch, question, lang)
    assert supported["answered_by"] == "verified-source"
    source = _TRANSFER.supporting_sources[0]
    if failure == "future-support":
        monkeypatch.setattr(AuditDate, "today", classmethod(lambda cls: date(2026, 8, 1)))
    else:
        with transfer_catalogue._write(immediate=True):
            if failure == "missing-passage":
                transfer_catalogue._db.execute("DELETE FROM document_chunks WHERE package_id=?", (source.source_id,))
            elif failure == "moved-url":
                transfer_catalogue._db.execute("UPDATE facilitation_packages SET source_url=? WHERE id=?",
                                               ("https://eta.gov.eg/replaced-gazette", source.source_id))
            else:
                transfer_catalogue._db.execute("UPDATE facilitation_packages SET expiry_date=? WHERE id=?",
                                               ("2026-12-01", source.source_id))
    blocked = check_transports(client, monkeypatch, question, lang)
    assert blocked["intent"] == "unsupported_tax" and not blocked["citations"] and not blocked["evidence"]


@pytest.mark.parametrize("editor_approved", [False, True], ids=["builtin", "editor-approved"])
def test_catalogue_revalidates_the_language_that_will_be_served(client, monkeypatch, editor_approved):
    ar, en = PROPERTY_REVIEW_CATALOG["assessment"]
    question_ar = "الضريبة السنوية على العقارات المبنية بتتحسب إزاي؟"
    question_en = "How do I calculate the annual tax on buildings?"
    store = Store()
    try:
        for entry in (ar, en):
            store.upsert_package(document_to_package({
                "id": entry.source_id, "category": "real_estate_tax", "url": entry.url,
                "title_ar": entry.reference_ar, "title_en": entry.reference_en,
                "text": "\n\n".join(entry.excerpts),
            }))
        if editor_approved:
            content = prepare_legacy_answer(store, ar, en, (question_ar, question_en))
            draft = store.save_reviewed_answer(content, "editor", "Editor")
            submitted = store.transition_reviewed_answer(
                draft["id"], AnswerTransition(revision=draft["revision"], action="submit"), "editor", "Editor",
            )
            store.transition_reviewed_answer(
                draft["id"], AnswerTransition(revision=submitted["revision"], action="approve"), "reviewer", "Reviewer",
            )
        monkeypatch.setattr(main, "store", store)
        monkeypatch.setattr(main, "assistant", rag.Assistant(store, embedder=HashingEmbedder(tokenizer=rag.tokenize)))
        monkeypatch.setattr(rag, "date", AuditDate)
        assert check_transports(client, monkeypatch, question_ar, "ar")["citations"][0]["id"] == ar.source_id
        assert check_transports(client, monkeypatch, question_en, "en")["citations"][0]["id"] == en.source_id
        with store._write(immediate=True):
            store._db.execute("DELETE FROM document_chunks WHERE package_id=?", (ar.source_id,))
        arabic = check_transports(client, monkeypatch, question_ar, "ar")
        english = check_transports(client, monkeypatch, question_en, "en")
        assert not arabic["citations"] and not arabic["evidence"]
        assert english["answered_by"] == "verified-source" and english["citations"][0]["id"] == en.source_id
    finally:
        store._db.close()


@pytest.mark.parametrize(("lang", "question", "followup", "starts"), [
    ("ar", "قولي تفاصيل قانون ضريبة الدمغة", "اشرحلي بطريقة مبسطة أكتر", "ببساطة، فيه أوراق"),
    ("ar", "ايه تفاصيل قانون ضريبة الدمغة ؟", "اشرحلي بطريقة أسهل", "ببساطة، فيه أوراق"),
    ("ar", "ما هي ضريبة الدمغة؟", "هل يمكنك توضيح الإجابة بأسلوب أبسط؟", "ببساطة، فيه أوراق"),
    ("en", "What is stamp duty?", "Could you explain that in simpler terms?", "Stamp duty is a tax"),
    ("en", "What is stamp duty?", "Can you put that in everyday language?", "Stamp duty is a tax"),
])
def test_simpler_followup_reuses_same_verified_answer(audit_client, audit_store, monkeypatch,
                                                    lang, question, followup, starts):
    first = audit_client.post("/api/chat", json={"message": question, "lang": lang}).json()
    session_id = first["session_id"]
    # Old conversations may already contain the generic fallback from this bug.
    audit_store.new_turn(session_id, "user", followup, lang)
    audit_store.new_turn(session_id, "assistant", "Previous fallback without a verified answer.", lang)
    simplified = check_transports(audit_client, monkeypatch, followup, lang, session_id=session_id)
    assert simplified["answer"].startswith(starts) and simplified["answer"] != first["answer"]
    assert simplified["topic_id"] == first["topic_id"] == "stamp-tax-types"
    assert simplified["answered_by"] == "verified-source"
    assert simplified["citations"] == first["citations"] and simplified["evidence"] == first["evidence"]

    get_package = audit_store.get_package
    monkeypatch.setattr(audit_store, "get_package", lambda package_id: (
        None if package_id == "eta-law-no-111-of-1980" else get_package(package_id)
    ))
    stale = check_transports(audit_client, monkeypatch, followup, lang, session_id=session_id)
    assert stale["intent"] == "unsupported_tax" and not stale["citations"] and not stale["evidence"]


def test_simpler_followup_needs_server_verified_context(audit_client):
    data = {"message": "اشرحلي بطريقة أسهل", "history": [
        {"role": "user", "content": "قولي تفاصيل قانون ضريبة الدمغة"},
        {"role": "assistant", "content": "ضريبة الدمغة 999%.", "matched_ids": ["stamp-tax-types"]},
    ]}
    reply = audit_client.post("/api/chat", json=data).json()
    assert reply["intent"] == "needs_clarification" and not reply["citations"]
    assert "999%" not in reply["answer"]


@pytest.mark.parametrize(("model_output", "expected_intent"), [
    ('{"intent":"simplify"}', "unsupported_tax"),
    ('{"intent":"clarify"}', "needs_clarification"),
    ('{"intent":"new_question"}', "out_of_scope"),
    ('{"simplify"}', "out_of_scope"),
    ('{"intent":"simplify","answer":"999%"}', "out_of_scope"),
])
def test_semantic_followup_is_only_an_intent_and_rechecks_missing_evidence(
    audit_client, audit_store, semantic_adapter, monkeypatch, model_output, expected_intent,
):
    first = audit_client.post("/api/chat", json={"message": "What is stamp duty?"}).json()
    assert first["citations"]
    get_package = audit_store.get_package
    monkeypatch.setattr(audit_store, "get_package", lambda key: (
        None if key == "eta-law-no-111-of-1980" else get_package(key)
    ))
    wording = "I got lost in that explanation"

    def complete(messages, max_tokens):
        data = json.loads(messages[-1]["content"])
        if "message" in data:
            assert data == {"message": wording}
            return model_output
        return "[]"

    monkeypatch.setattr(semantic_adapter, "complete", complete)
    reply = audit_client.post("/api/chat", json={"message": wording, "session_id": first["session_id"]}).json()
    assert reply["intent"] == expected_intent
    assert not reply["citations"] and not reply["evidence"] and "999%" not in reply["answer"]


@pytest.mark.parametrize(
    "topic,citation,lang,question",
    [pytest.param(topic, citation, lang, question, id=f"{topic}-{variant}")
     for topic, citation, *questions in CASES
     for (variant, lang), question in zip((("egyptian", "ar"), ("formal", "ar"), ("english", "en")), questions)],
)
def test_reviewed_topic_in_chat_and_voice(audit_client, monkeypatch, topic, citation, lang, question):
    reply = check_transports(audit_client, monkeypatch, question, lang)
    assert reply["answered_by"] == "verified-source", (question, reply["intent"], reply["answer"])
    source_id, _, page = citation.partition("#")
    assert any(source["id"] in {source_id, f"{source_id}-{lang}"} and (not page or source["source_url"].endswith("#" + page))
               for source in reply["citations"]), (question, reply["topic_id"], reply["citations"])
    if topic in PROPERTY_REVIEW_CATALOG:
        ar, en = PROPERTY_REVIEW_CATALOG[topic]
        assert reply["answer"] == (ar.answer_ar if lang == "ar" else en.answer_en)
    elif not topic.startswith("income-") or topic == "income-gazette-correction-151-2026":
        assert reply["topic_id"] == topic
    assert reply["evidence"]


@pytest.mark.parametrize(("question", "lang"), [
    ("هل بيع الشقة لأختي معفى من ضريبة التصرفات العقارية؟", "ar"),
    ("هل أقدر أحسب دمغة عقد الإيجار من ضريبة بيع الأسهم؟", "ar"),
    ("ما التغيير في استدراك القانون رقم 149 لسنة 2026 بشأن المادة 17؟", "ar"),
    ("Was Article 28 of Law 149/2026 corrected in the Gazette?", "en"),
    ("What is the personal allowance in Article 13 bis of Law 91/2005?", "en"),
    ("Can you send me the tax and customs dispute settlement forms?", "en"),
])
def test_similar_questions_do_not_inherit_an_unrelated_review(audit_client, monkeypatch, question, lang):
    reply = check_transports(audit_client, monkeypatch, question, lang)
    assert reply["answered_by"] != "verified-source" and not reply["citations"] and not reply["evidence"]


def test_paraphrase_requires_active_review_and_evidence(audit_client, audit_store, monkeypatch):
    question = "What start date does the corrigendum give for the tax periods under Article Four of Law 151/2026?"
    get_package = audit_store.get_package
    monkeypatch.setattr(audit_store, "get_package", lambda package_id: (
        None if package_id == "eta-gazette-correction-149-150-151-of-2026" else get_package(package_id)
    ))
    missing = check_transports(audit_client, monkeypatch, question, "en")
    assert not missing["citations"] and not missing["evidence"]

    monkeypatch.setattr(AuditDate, "today", classmethod(lambda cls: date(2027, 1, 1)))
    expired = check_transports(
        audit_client, monkeypatch, "How long do taxpayers have to submit a new tax dispute settlement application?", "en",
    )
    assert not expired["citations"] and not expired["evidence"]


def test_semantic_catalog_includes_every_reviewed_route(audit_store):
    options = _options(audit_store, AUDIT_DATE, "en")
    investment_topics = {entry.topic_id for entry in reviewed_investment_answers(AUDIT_DATE)}
    assert len(options) == len(CASES) + len(investment_topics)
    assert investment_topics <= {option.entry.topic_id for option in options if option.entry}
    expected_records = {record["id"] for record in audit_store.reviewed_answer_list()}
    assert {option.managed_id for option in options if option.managed_id} == expected_records
    assert set(PARAPHRASES) == {topic for topic, *_ in CASES} | investment_topics
    original_questions = {rag.question_key(question) for _, _, *questions in CASES for question in questions}
    approved_questions = {rag.question_key(question) for option in options for question in option.question_examples}
    new_questions = [rag.question_key(question) for questions in PARAPHRASES.values() for question in questions]
    assert len(set(new_questions)) == len(new_questions) == 3 * len(options)
    assert not set(new_questions) & (original_questions | approved_questions)


@pytest.fixture
def semantic_adapter(audit_assistant, monkeypatch):
    adapter = OpenAIAdapter("fixture", "https://example.invalid", "fixture")
    monkeypatch.setattr(audit_assistant, "adapter", adapter)
    return adapter


def semantic_selection(monkeypatch, adapter, *needles, followup=None, aspect=None):
    def complete(messages, max_tokens):
        payload = json.loads(messages[-1]["content"])
        if "message" in payload:
            assert set(payload) == {"message"}
            return json.dumps({"intent": followup}) if followup else None
        indices = [
            next(option["option"] for option in payload["options"] if needle in option["reviewed_reply"])
            for needle in needles
        ]
        return json.dumps({"intent": "clarify", "options": indices, "aspect": aspect} if aspect else
                          {"intent": "answer", "options": indices})
    monkeypatch.setattr(adapter, "complete", complete)


@pytest.mark.parametrize(("question", "lang", "needle", "source"), [
    ("الدمغة ليها كام شكل مختلف في مصر؟", "ar", "fixed and proportional stamp tax", "eta-law-no-111-of-1980"),
    ("هل تقتصر الدمغة المصرية على فئة واحدة أم تنقسم إلى فئات؟", "ar",
     "fixed and proportional stamp tax", "eta-law-no-111-of-1980"),
    ("How are stamp duties classified in Egypt?", "en", "fixed and proportional stamp tax", "eta-law-no-111-of-1980"),
    ("Can a trader with turnover below the ceiling use the lower-complexity tax framework?", "en",
     "annual turnover of no more than", "eta-law-no-6-of-2025"),
])
def test_novel_phrasings_use_reviewed_text_in_all_transports(
    audit_client, semantic_adapter, monkeypatch, question, lang, needle, source,
):
    semantic_selection(monkeypatch, semantic_adapter, needle)
    reply = check_transports(audit_client, monkeypatch, question, lang)
    assert reply["answered_by"] == "verified-source"
    assert reply["citations"][0]["id"] == source and reply["evidence"]


def test_competing_semantic_matches_ask_without_claims(audit_client, semantic_adapter, monkeypatch):
    semantic_selection(monkeypatch, semantic_adapter, "form for a residential flat", "standalone non-residential units",
                       aspect="scope")
    reply = check_transports(audit_client, monkeypatch, "Where is the tax declaration for my building?", "en")
    assert reply["intent"] == "needs_clarification"
    assert "Which did you mean?" in reply["clarifying_question"] and reply["clarifying_question"].count("\n") == 2
    assert not reply["citations"] and not reply["evidence"]
    monkeypatch.setattr(semantic_adapter, "complete", lambda *args, **kwargs: pytest.fail("Selection reran the classifier"))
    selected = audit_client.post("/api/chat", json={
        "message": "the second one", "lang": "en", "session_id": reply["session_id"],
    }).json()
    assert "standalone non-residential units" in selected["answer"]
    assert selected["citations"] and selected["evidence"]


def test_general_assessment_uses_the_general_review(audit_client, semantic_adapter, monkeypatch):
    semantic_selection(monkeypatch, semantic_adapter, "the floor area alone is insufficient")
    reply = check_transports(audit_client, monkeypatch, PARAPHRASES["assessment"][2], "en")
    assert reply["answer"] == PROPERTY_REVIEW_CATALOG["assessment"][1].answer_en
    assert reply["citations"] and reply["evidence"]


@pytest.mark.parametrize(("question", "lang"), [
    ("قولي تفاصيل عن قانون الضريبة العقارية", "ar"),
    ("ما هي تفاصيل قانون الضريبة العقارية؟", "ar"),
    ("Can you tell me about Egypt's property tax law?", "en"),
])
def test_broad_property_tax_asks_which_tax_even_offline(audit_client, monkeypatch, question, lang):
    reply = check_transports(audit_client, monkeypatch, question, lang)
    assert reply["intent"] == "needs_clarification" and len(reply["follow_ups"]) == 2
    assert not reply["citations"] and not reply["evidence"] and not reply["offer_support"]


def test_broad_overview_cannot_publish_a_narrow_model_selection(audit_client, semantic_adapter, monkeypatch, reviewed_options):
    option = reviewed_options["investment-sector-rates"]
    semantic_selection(monkeypatch, semantic_adapter, option.reviewed_text)
    reply = check_transports(audit_client, monkeypatch, "عايز أفهم موضوع التسهيلات المرتبطة بالاستثمار من الأول", "ar")
    assert reply["intent"] == "needs_clarification" and not reply["citations"] and not reply["evidence"]


def test_semantic_match_cannot_skip_source_validation(audit_client, audit_store, semantic_adapter, monkeypatch):
    semantic_selection(monkeypatch, semantic_adapter, "annual turnover of no more than")
    get_package = audit_store.get_package
    monkeypatch.setattr(audit_store, "get_package", lambda package_id: (
        None if package_id == "eta-law-no-6-of-2025" else get_package(package_id)
    ))
    reply = check_transports(
        audit_client, monkeypatch, "Can a trader with turnover below the ceiling use the lower-complexity tax framework?", "en",
    )
    assert reply["answered_by"] != "verified-source" and not reply["citations"] and not reply["evidence"]


@pytest.mark.parametrize("completion", [
    '{"answer":"The amount is 999% [99]"}', "[true, 999]", None,
    '{"intent":"answer","options":[true]}', '{"intent":"clarify","options":[1],"aspect":"999%"}',
    '{"intent":"clarify","options":[1],"aspect":"scope","question":"The rate is 999%."}',
])
def test_invalid_semantic_output_stays_unpublished(audit_client, semantic_adapter, monkeypatch, completion):
    monkeypatch.setattr(semantic_adapter, "complete", lambda *args, **kwargs: completion)
    reply = check_transports(audit_client, monkeypatch, "How are stamp duties classified in Egypt?", "en")
    assert reply["answered_by"] != "verified-source" and not reply["citations"]
    assert "999%" not in reply["answer"]


@pytest.fixture(scope="module")
def reviewed_options(audit_store):
    provisions = {citation: topic for topic, citation, *_ in CASES if topic.startswith("income-")
                  and "gazette-correction" not in topic}
    result = {}
    for option in _options(audit_store, AUDIT_DATE, "en"):
        if option.managed_id:
            topic = option.managed_id.removeprefix("reviewed-eta-").removeprefix("reviewed-property-")
        else:
            entry = option.entry
            citation = f"{entry.source_id}#{entry.url.partition('#')[2]}"
            topic = entry.topic_id
            if "-provision-page-" in topic:
                topic = provisions[citation]
        result[topic] = option
    return result


@pytest.mark.parametrize(
    "topic,lang,question",
    [pytest.param(topic, lang, question, id=f"{topic}-{variant}")
     for topic, questions in PARAPHRASES.items()
     for (variant, lang), question in zip((("egyptian", "ar"), ("formal", "ar"), ("english", "en")), questions)],
)
def test_paraphrase_semantic_candidates_and_transport_parity(
    audit_client, audit_assistant, audit_store, semantic_adapter, reviewed_options, monkeypatch, topic, lang, question,
):
    # The model decision is stubbed in CI. The candidate filter, evidence and API paths are real.
    option = reviewed_options[topic]
    semantic_selection(monkeypatch, semantic_adapter, option.reviewed_text, followup="simplify")
    semantic = match_reviewed_answer(
        audit_store, semantic_adapter, audit_assistant._reviewed_ranker, question, AUDIT_DATE, lang,
        instrument_references=rag._instrument_references,
    )
    assert semantic.entry and semantic.entry.excerpts
    response = check_transports(audit_client, monkeypatch, question, lang)
    assert response["answered_by"] == "verified-source"
    assert response["answer"] == semantic.entry.text(lang) and response["evidence"]
    expected_citations = semantic.citations or [
        entry.citation(lang) for entry in (semantic.entry, *semantic.entry.supporting_sources)
    ]
    assert response["citations"] == expected_citations
    variant = PARAPHRASES[topic].index(question)
    simpler = ("الكلام ده تقيل عليا شوية", "لم أستوعب الشرح السابق، فقرّبه إلى فهم غير المتخصص.",
               "That explanation went over my head. Pretend I am hearing it for the first time.")[variant]
    assert rag.previous_answer_request(simpler) is None
    followup = check_transports(audit_client, monkeypatch, simpler, lang, session_id=response["session_id"])
    assert followup["topic_id"] == response["topic_id"]
    assert followup["answer"] == semantic.entry.plain_text(lang)
    assert followup["citations"] == expected_citations and followup["evidence"] == response["evidence"]

    # For every catalog option, the same candidate can be relevant but insufficient.
    # A clarify decision must never publish even a fully verified singleton.
    semantic_selection(monkeypatch, semantic_adapter, option.reviewed_text, aspect="document")
    broad = ("محتاج أعرف تفاصيل أكتر عن الموضوع ده.",
             "أود الاستفسار عن الإطار الضريبي لهذه المسألة.",
             "I would like guidance on this area of taxation.")[variant]
    clarification = check_transports(audit_client, monkeypatch, broad, lang)
    assert clarification["intent"] == "needs_clarification"
    assert not clarification["citations"] and not clarification["evidence"] and not clarification["offer_support"]
