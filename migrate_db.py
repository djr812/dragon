import re
import database

STORE_PATTERNS = [
    (re.compile(r"\s*\(coles\)\s*", re.IGNORECASE), "Coles"),
    (re.compile(r"\s*\(aldi\)\s*", re.IGNORECASE), "Aldi"),
    (re.compile(r"\s*\(big\s*w\)\s*", re.IGNORECASE), "Big W"),
    (re.compile(r"\s*\(woolworths|woolies\)\s*", re.IGNORECASE), "Woolworths"),
]

with database.get_connection() as conn:
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(grocery_items)")]

    if "image_path" not in cols:
        conn.execute("ALTER TABLE grocery_items ADD COLUMN image_path TEXT DEFAULT NULL")
        print("Added image_path column.")
    if "store" not in cols:
        conn.execute("ALTER TABLE grocery_items ADD COLUMN store TEXT NOT NULL DEFAULT 'Any'")
        print("Added store column.")
    if "aisle" not in cols:
        conn.execute("ALTER TABLE grocery_items ADD COLUMN aisle TEXT DEFAULT NULL")
        print("Added aisle column.")
    if "checked_at" not in cols:
        conn.execute("ALTER TABLE grocery_items ADD COLUMN checked_at TEXT DEFAULT NULL")
        print("Added checked_at column.")

    rows = conn.execute("SELECT id, item_name, store FROM grocery_items").fetchall()
    tagged = 0
    for row in rows:
        if row["store"] != "Any":
            continue
        name = row["item_name"]
        for pattern, store_name in STORE_PATTERNS:
            if pattern.search(name):
                cleaned = pattern.sub(" ", name).strip()
                conn.execute(
                    "UPDATE grocery_items SET item_name = ?, store = ? WHERE id = ?",
                    (cleaned, store_name, row["id"]),
                )
                tagged += 1
                break

    conn.commit()
    print(f"Migration complete. Auto-tagged {tagged} items from name.")
