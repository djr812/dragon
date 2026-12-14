import database

# Format: (item_name, category, store, aisle, quantity, is_checked)
NEW_ITEMS = [
    ("Bread", "Bakery", "Woolworths", "Aisle 1", "1", 1),
    ("Chicken Breast", "Meat & Deli", "Woolworths", None, "1", 1),
    ("Green Dried Split Peas", "Pantry", "Woolworths", "Aisle 5", "1", 1),
    ("Ham Hocks", "Meat & Deli", "Woolworths", None, "1", 1),
    ("Tinned Pineapple", "Pantry", "Woolworths", "Aisle 6", "1", 1),
]

with database.get_connection() as conn:
    existing = {
        row["item_name"].strip().lower()
        for row in conn.execute("SELECT item_name FROM grocery_items")
    }
    added = 0
    for name, category, store, aisle, qty, checked in NEW_ITEMS:
        if name.lower() not in existing:
            conn.execute(
                """
                INSERT INTO grocery_items (item_name, category, store, aisle, quantity, is_checked)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, category, store, aisle, qty, checked),
            )
            added += 1
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM grocery_items").fetchone()[0]

print(f"Added {added} new items ({len(NEW_ITEMS) - added} skipped). Total items in DB: {total}")
