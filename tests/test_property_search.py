from dataclasses import replace

import pytest

from app.models import FacilitationPackage
from app.property_search import matches_property_source, property_source


@pytest.mark.parametrize(("query", "language", "filename"), [
    ("Where is the declaration PDF for a residential unit?", "en", "Residential.pdf"),
    ("فين النموذج لمبنى إداري مستقل، مش عمارة سكنية؟", "ar", "Commercial.pdf"),
    ("فين نموذج الإقرار لمحل في عمارة سكنية؟", "ar", "Residential.pdf"),
    ("I need the annual property tax form for a factory", "en", "Industrial.pdf"),
])
def test_property_form_selection(query, language, filename):
    assert property_source(query, language) == ("rta.gov.eg", f"/sites/default/files/2022-03/{filename}")


@pytest.mark.parametrize(("query", "language"), [
    ("What is property tax?", "en"),
    ("Where is the income tax return for rental income from my residential unit?", "en"),
    ("فين الإقرار السنوي للنظام الضريبي المبسط لمحل في عمارة سكنية؟", "ar"),
    ("What is the property tax filing deadline for 2027?", "en"),
    ("هل اتغير ميعاد تقديم طلب التصالح في الضرايب العقارية؟", "ar"),
])
def test_other_questions_keep_hybrid_ranking(query, language):
    assert property_source(query, language) is None


def test_official_source_requires_matching_host_and_path():
    source = property_source("Where is the declaration form for a residential flat?", "en")
    package = FacilitationPackage(
        id="residential-return",
        title_ar="إقرار وحدة سكنية",
        title_en="",
        category="real_estate_tax",
        source="official",
        source_url="https://www.rta.gov.eg/sites/default/files/2022-03/Residential.pdf#page=1",
        source_reference_ar="مصلحة الضرائب العقارية",
        source_reference_en="Real Estate Tax Authority",
        effective_date="",
        expiry_date=None,
        summary_ar="",
        summary_en="",
        details_ar="",
        details_en="",
    )
    assert matches_property_source(package, source)
    assert not matches_property_source(replace(package, source="custom"), source)
    assert not matches_property_source(replace(package, source_url="https://rta.gov.eg.example/Residential.pdf"), source)
