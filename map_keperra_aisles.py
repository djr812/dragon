import sys
import database

FORCE = "--force" in sys.argv

# Based on Woolworths Keperra aisle directory card + Aisle 11 (Frozen/Dairy)
AISLE_MAP = {
    # Aisle 11 (Frozen, Dairy, Milk, Yoghurt, Cheese, Dips)
    "Cheer Light and Tasty Cheese Slices": "Aisle 11",
    "Eggs": "Aisle 11",
    "Fetta Cheese": "Aisle 11",
    "Frozen Peas": "Aisle 11",
    "Greek Yoghurt": "Aisle 11",
    "Hommus Dip": "Aisle 11",
    "Liddells Cream Cheese": "Aisle 11",
    "Liddells Pizza Cheese": "Aisle 11",
    "McCain Pub Style Extra Crispy Chips": "Aisle 11",
    "Milk": "Aisle 11",
    "Mozzarella Cheese": "Aisle 11",
    "Nuttelex": "Aisle 11",
    "Parmesan Cheese": "Aisle 11",
    "Tzatziki Dip": "Aisle 11",
    "Yoghurt": "Aisle 11",
    "Zymil Cream": "Aisle 11",
    "Zymil Low Fat Milk": "Aisle 11",

    # Aisle 10
    "3 x USBs": "Aisle 10",
    "AA Batteries": "Aisle 10",
    "AAA Batteries": "Aisle 10",
    "Lighters": "Aisle 10",
    "Mini Bin Bags (8–12L)": "Aisle 10",

    # Aisle 9
    "Napisan Gold Pro Vanish": "Aisle 9",
    "White King Toilet Gel": "Aisle 9",

    # Aisle 8
    "Colgate Triple Action": "Aisle 8",
    "Cotton Buds (Swisspers)": "Aisle 8",
    "Dental Floss": "Aisle 8",
    "Hair Heat Protectant": "Aisle 8",
    "Movicol": "Aisle 8",
    "Palmolive Green Bar Soap": "Aisle 8",
    "Palmolive Milk and Honey Soap": "Aisle 8",
    "Pantene Pro-V Sheer Volume": "Aisle 8",
    "Rexona Hypoallergenic Deodorant": "Aisle 8",
    "Shaving Foam": "Aisle 8",
    "U by Kotex Mini Slim Tampons (Green Label)": "Aisle 8",

    # Aisle 7
    "A4 Paper": "Aisle 7",
    "Clear Packing Tape": "Aisle 7",
    "Curash Wipes": "Aisle 7",
    "Party Balloons": "Aisle 7",
    "Slotted Spoon": "Aisle 7",

    # Aisle 6
    "Beef Stock (500ml)": "Aisle 6",
    "Canola Spray": "Aisle 6",
    "Chopped Peanuts": "Aisle 6",
    "Corn Flour": "Aisle 6",
    "Extra Large Ziplock Bags": "Aisle 6",
    "Garlic Powder": "Aisle 6",
    "Grapeseed Oil": "Aisle 6",
    "Gravox": "Aisle 6",
    "Gravy Pouch": "Aisle 6",
    "Italian Herbs": "Aisle 6",
    "Massel Chicken Stock Powder Tin": "Aisle 6",
    "Minced Garlic": "Aisle 6",
    "Nando's Peri Peri Rub": "Aisle 6",
    "Onion Powder": "Aisle 6",
    "Oven Bags": "Aisle 6",
    "Peppercorns": "Aisle 6",
    "Plain Flour": "Aisle 6",
    "Sandwich Bags": "Aisle 6",
    "Small Snack Sandwich Bags": "Aisle 6",
    "Sugar": "Aisle 6",
    "Table Salt": "Aisle 6",
    "Tinned Corn (Small)": "Aisle 6",
    "Tinned Tomatoes": "Aisle 6",
    "White Pepper": "Aisle 6",

    # Aisle 5
    "Arborio Rice": "Aisle 5",
    "Ayam Thai Red Curry Paste": "Aisle 5",
    "Beerenberg Creamy Parmesan Caesar Dressing": "Aisle 5",
    "Chang's Sesame Oil": "Aisle 5",
    "Cocominos Vegan Fysh Sauce": "Aisle 5",
    "Curried Sausages Mix": "Aisle 5",
    "Fajita Box": "Aisle 5",
    "Jasmine Rice": "Aisle 5",
    "Kikkoman Soy Sauce": "Aisle 5",
    "Lee Kum Kee Asian Hoisin Sauce": "Aisle 5",
    "Mustard": "Aisle 5",
    "Nando's Peri Peri Sauce": "Aisle 5",
    "Passata": "Aisle 5",
    "Penne Pasta": "Aisle 5",
    "Rice Cups": "Aisle 5",
    "Spaghetti": "Aisle 5",
    "Tomato Paste Pizza Flavour": "Aisle 5",
    "Tomato Sauce (2L)": "Aisle 5",
    "Whole Egg Mayo": "Aisle 5",
    "Worcestershire Sauce (Vegan)": "Aisle 5",

    # Aisle 4
    "Corn Chips": "Aisle 4",
    "Milky Sticks": "Aisle 4",
    "Popcorn": "Aisle 4",
    "Red Rippaz": "Aisle 4",
    "Salsa": "Aisle 4",
    "Simply Sea Salt and Cracked Pepper Chips": "Aisle 4",
    "Snack Size Plain Chips": "Aisle 4",
    "Sweet Treats": "Aisle 4",
    "Tronky's": "Aisle 4",

    # Aisle 3
    "Coke": "Aisle 3",
    "Water": "Aisle 3",

    # Aisle 2
    "Butternut Cookies": "Aisle 2",
    "Quik": "Aisle 2",
    "Smooth Peanut Butter": "Aisle 2",
    "Up and Go": "Aisle 2",

    # Aisle 1
    "Mini Pizza Bases": "Aisle 1",
    "Turkish Bread": "Aisle 1",
    "Weet-Bix": "Aisle 1",
}

lookup = {k.lower(): v for k, v in AISLE_MAP.items()}

with database.get_connection() as conn:
    rows = conn.execute(
        "SELECT id, item_name, store, aisle FROM grocery_items WHERE store = 'Woolworths'"
    ).fetchall()
    updated = 0
    skipped = 0
    unmatched = []
    for row in rows:
        target = lookup.get(row["item_name"].strip().lower())
        if not target:
            unmatched.append(row["item_name"])
            continue
        if row["aisle"] and row["aisle"] != "B/WALL" and not FORCE:
            skipped += 1
            continue
        conn.execute("UPDATE grocery_items SET aisle = ? WHERE id = ?", (target, row["id"]))
        updated += 1
    conn.commit()

print(f"Updated: {updated} | Kept existing: {skipped} | Left on category fallback: {len(unmatched)}")
