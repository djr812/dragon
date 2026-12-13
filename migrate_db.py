import database

with database.get_connection() as conn:
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(grocery_items)")]
    if "image_path" not in cols:
        conn.execute("ALTER TABLE grocery_items ADD COLUMN image_path TEXT DEFAULT NULL")
        conn.commit()
        print("Added image_path column to grocery_items.")
    else:
        print("image_path column already exists.")
