"""Import the remaining previously reviewed ETA answers into the Data Editor."""

from .migrate_property_answers import prepare_legacy_answer, run_migration
from .reviewed_answers import MANAGED_ETA_PREFIX
from .tax_answers import ETA_REVIEWED_ANSWERS


def migrate_eta_answers(store) -> list[str]:
    items = []
    for entry in ETA_REVIEWED_ANSWERS:
        answer_id = MANAGED_ETA_PREFIX + entry.topic_id
        if store.reviewed_answer_is_managed(answer_id):
            continue
        content = prepare_legacy_answer(store, entry, entry, entry.questions)
        items.append((answer_id, entry, content))
    return store.import_reviewed_answers(items)


if __name__ == "__main__":
    run_migration(migrate_eta_answers)
