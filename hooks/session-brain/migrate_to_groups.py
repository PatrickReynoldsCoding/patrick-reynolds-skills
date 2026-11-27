"""One-off: moves every session's page to the grouped layout (27 Nov 2026).

- To check items become a "Check" group in Juggling.
- Juggling items "Finished: …" (finished background jobs) move to Results, without the prefix.
- Open Juggling items get queue positions in their current order.
"""

import glob
import os

from brain_store import CHECK_GROUP, OPEN, SESSION_NOTES_FOLDER, new_item, now_iso, open_group, update_brain

FINISHED_PREFIX = "Finished: "


def migrate(brain):
    check_items = [item for item in brain["items"] if item["section"] == "check"]
    if any(item["status"] == OPEN for item in check_items):
        group = open_group(brain, "juggling", CHECK_GROUP)
        if group is None:
            group = new_item("juggling", CHECK_GROUP, [], added_by="claude", is_group=True)
            brain["items"].append(group)
        for item in check_items:
            if item["status"] == OPEN:
                item["parent"] = group["id"]
    for item in check_items:
        item["section"] = "juggling"
        if item.get("section_before_done") == "check":
            item["section_before_done"] = "juggling"
    for item in brain["items"]:
        if item["section"] == "juggling" and item["text"].startswith(FINISHED_PREFIX):
            item["section"], item["text"], item["updated"] = "results", item["text"][len(FINISHED_PREFIX):], now_iso()
    queue = [item for item in brain["items"] if item["section"] == "juggling" and not item.get("parent") and item["status"] == OPEN]
    for position, item in enumerate(sorted(queue, key=lambda item: item["created"]), start=1):
        item.setdefault("position", position)


if __name__ == "__main__":
    for path in glob.glob(os.path.join(SESSION_NOTES_FOLDER, "*.brain.json")):
        session_id = os.path.basename(path)[: -len(".brain.json")]
        update_brain(session_id, migrate)
        print("migrated", session_id[:8])
