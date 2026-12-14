from dataclasses import replace

from app import main
from app.embeddings import HashingEmbedder
from app.official import document_to_package
from app.rag import Assistant, tokenize
from app.store import Store


def test_library_counts_active_sources_and_keeps_passages_admin_only(client, monkeypatch):
    store = Store(":memory:")
    guide_url = "https://eta.gov.eg/library/guide.pdf"
    guide = document_to_package({
        "id": "guide", "title_ar": "الدليل الضريبي", "text": "هذا دليل ضريبي رسمي",
        "url": guide_url, "pages": 40,
    })
    form = replace(guide, id="form", source_url=guide_url + "#page=20",
                   document_type="form", source_pages=None,
                   details_ar="\n".join(f"حقل بيانات النموذج رقم {n}" for n in range(12)),
                   details_en="Official form details")
    web = replace(guide, id="web", source_url="https://eta.gov.eg/library/faq", source_pages=None)
    video = replace(guide, id="video", source_url="https://www.youtube.com/watch?v=sample",
                    source_pages=None, source_coverage="publisher-description")
    draft = replace(form, id="draft-form", source="custom", source_url="https://eta.gov.eg/draft.pdf")
    store.create_knowledge(draft, draft=True)
    for package in (guide, form, web, video):
        store.upsert_package(package)
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "assistant", Assistant(store, embedder=HashingEmbedder(tokenizer=tokenize)))
    monkeypatch.setenv("ADMIN_TOKEN", "source-editor-test")
    headers = {"X-Role-Token": "source-editor-test"}
    assert client.get("/api/knowledge?workflow=true").status_code == 401
    response = client.get("/api/knowledge?workflow=true", headers=headers).json()
    inventory = response["inventory"]
    assert inventory["sources"] == 4 and inventory["passages"] == 16
    assert inventory["pdf_files"] == 1 and inventory["pdf_pages"] == 40
    assert inventory["web_pages"] == 1 and inventory["videos"] == 1 and inventory["forms"] == 1
    assert inventory["video_coverage"] == {"publisher-description": 1}
    entries = {row["id"]: row for row in response["entries"]}
    assert entries["form"]["resource"]["filename"] == "guide.pdf"
    assert entries["form"]["source_url"] == guide_url + "#page=20"
    assert entries["form"]["resource"]["citation_page"] == 20
    assert entries["draft-form"]["search"]["status"] == "inactive"

    assert client.get("/api/knowledge/form/passages").status_code == 401
    assert client.get("/api/knowledge/draft-form/passages", headers=headers).status_code == 404
    passages = client.get("/api/knowledge/form/passages?language=ar&page=2", headers=headers).json()
    assert passages["count"] == 12 and passages["languages"] == {"ar": 12, "en": 1}
    assert [p["position"] for p in passages["passages"]] == [10, 11]
    assert all("embedding" not in p for p in passages["passages"])
