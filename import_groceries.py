import database

# Format: (item_name, category, quantity, is_checked)
# is_checked: 0 = active (need to buy), 1 = checked (regular staple)
ITEMS = [
    # Produce (19)
    ("Avocado", "Produce", "1", 0),
    ("Beetroot", "Produce", "1", 0),
    ("Broccoli", "Produce", "1", 0),
    ("Broccolini", "Produce", "1", 1),
    ("Capsicum", "Produce", "2", 0),
    ("Carrots", "Produce", "1", 0),
    ("Cherry Tomatoes", "Produce", "1", 0),
    ("Cos Lettuce", "Produce", "1", 1),
    ("Cucumber", "Produce", "1", 0),
    ("Flat Leaf Parsley", "Produce", "1", 1),
    ("Leek", "Produce", "1", 1),
    ("Mushrooms", "Produce", "1", 1),
    ("Onions", "Produce", "1", 0),
    ("Potatoes", "Produce", "1", 1),
    ("Red Onion", "Produce", "1", 0),
    ("Strawberries", "Produce", "1", 1),
    ("Sweet Potato", "Produce", "1", 1),
    ("Tomatoes", "Produce", "1", 1),
    ("Zucchini", "Produce", "1", 1),

    # Meat & Deli (10)
    ("Bacon", "Meat & Deli", "1", 1),
    ("Beef Cheeks", "Meat & Deli", "1", 1),
    ("Beef Mince", "Meat & Deli", "1", 1),
    ("Beef Roast", "Meat & Deli", "1", 1),
    ("Ham", "Meat & Deli", "1", 0),
    ("Lamb Mince", "Meat & Deli", "1", 1),
    ("Rump", "Meat & Deli", "1", 1),
    ("Salami", "Meat & Deli", "1", 0),
    ("Sausages", "Meat & Deli", "1", 1),
    ("Sirloin Steak", "Meat & Deli", "1", 0),

    # Dairy & Chilled (15)
    ("Cheer Light and Tasty Cheese Slices", "Dairy & Chilled", "1", 1),
    ("Eggs", "Dairy & Chilled", "1", 1),
    ("Fetta Cheese", "Dairy & Chilled", "1", 0),
    ("Greek Yoghurt", "Dairy & Chilled", "1", 1),
    ("Hommus Dip", "Dairy & Chilled", "1", 1),
    ("Liddells Cream Cheese", "Dairy & Chilled", "1", 1),
    ("Liddells Pizza Cheese", "Dairy & Chilled", "1", 0),
    ("Milk", "Dairy & Chilled", "1", 0),
    ("Mozzarella Cheese", "Dairy & Chilled", "1", 1),
    ("Nuttelex", "Dairy & Chilled", "1", 1),
    ("Parmesan Cheese", "Dairy & Chilled", "1", 1),
    ("Tzatziki Dip", "Dairy & Chilled", "1", 1),
    ("Yoghurt", "Dairy & Chilled", "1", 0),
    ("Zymil Cream", "Dairy & Chilled", "1", 1),
    ("Zymil Low Fat Milk", "Dairy & Chilled", "1", 1),

    # Bakery (2)
    ("Mini Pizza Bases", "Bakery", "1", 0),
    ("Turkish Bread", "Bakery", "1", 1),

    # Frozen (2)
    ("Frozen Peas", "Frozen", "1", 0),
    ("McCain Pub Style Extra Crispy Chips", "Frozen", "1", 1),

    # Pantry (42)
    ("Arborio Rice", "Pantry", "1", 1),
    ("Ayam Thai Red Curry Paste", "Pantry", "1", 1),
    ("Beef Stock (500ml)", "Pantry", "1", 1),
    ("Beerenberg Creamy Parmesan Caesar Dressing", "Pantry", "1", 1),
    ("Canola Spray", "Pantry", "1", 1),
    ("Chang's Sesame Oil", "Pantry", "1", 1),
    ("Chopped Peanuts", "Pantry", "1", 1),
    ("Cocominos Vegan Fysh Sauce", "Pantry", "1", 1),
    ("Corn Flour", "Pantry", "1", 1),
    ("Curried Sausages Mix", "Pantry", "1", 1),
    ("Fajita Box", "Pantry", "1", 0),
    ("Garlic Powder", "Pantry", "1", 1),
    ("Grapeseed Oil", "Pantry", "1", 1),
    ("Gravox", "Pantry", "1", 1),
    ("Gravy Pouch", "Pantry", "1", 1),
    ("Italian Herbs", "Pantry", "1", 1),
    ("Jasmine Rice", "Pantry", "1", 1),
    ("Kikkoman Soy Sauce", "Pantry", "1", 1),
    ("Lee Kum Kee Asian Hoisin Sauce", "Pantry", "1", 1),
    ("Massel Chicken Stock Powder Tin", "Pantry", "1", 1),
    ("Minced Garlic", "Pantry", "1", 1),
    ("Mustard", "Pantry", "1", 1),
    ("Nando's Peri Peri Rub", "Pantry", "1", 1),
    ("Nando's Peri Peri Sauce", "Pantry", "1", 1),
    ("Onion Powder", "Pantry", "1", 1),
    ("Passata", "Pantry", "1", 1),
    ("Penne Pasta", "Pantry", "1", 1),
    ("Peppercorns", "Pantry", "1", 1),
    ("Plain Flour", "Pantry", "1", 1),
    ("Rice Cups", "Pantry", "1", 1),
    ("Salsa", "Pantry", "1", 1),
    ("Smooth Peanut Butter", "Pantry", "1", 1),
    ("Spaghetti", "Pantry", "1", 0),
    ("Sugar", "Pantry", "1", 1),
    ("Table Salt", "Pantry", "1", 1),
    ("Tinned Corn (Small)", "Pantry", "1", 1),
    ("Tinned Tomatoes", "Pantry", "1", 1),
    ("Tomato Paste Pizza Flavour", "Pantry", "1", 1),
    ("Tomato Sauce (2L)", "Pantry", "1", 1),
    ("White Pepper", "Pantry", "1", 1),
    ("Whole Egg Mayo", "Pantry", "1", 1),
    ("Worcestershire Sauce (Vegan)", "Pantry", "1", 1),

    # Breakfast, Snacks & Drinks (17)
    ("Butternut Cookies", "Breakfast, Snacks & Drinks", "1", 0),
    ("Cheekies", "Breakfast, Snacks & Drinks", "1", 0),
    ("Coke", "Breakfast, Snacks & Drinks", "1", 0),
    ("Corn Chips", "Breakfast, Snacks & Drinks", "1", 1),
    ("Milky Sticks", "Breakfast, Snacks & Drinks", "1", 1),
    ("Popcorn", "Breakfast, Snacks & Drinks", "1", 1),
    ("Quik", "Breakfast, Snacks & Drinks", "1", 1),
    ("Red Rippaz", "Breakfast, Snacks & Drinks", "1", 1),
    ("Red Wine", "Breakfast, Snacks & Drinks", "1", 1),
    ("Simply Sea Salt and Cracked Pepper Chips", "Breakfast, Snacks & Drinks", "1", 1),
    ("Snack Size Plain Chips", "Breakfast, Snacks & Drinks", "1", 1),
    ("Sweet Treats", "Breakfast, Snacks & Drinks", "1", 1),
    ("Tronky's", "Breakfast, Snacks & Drinks", "1", 0),
    ("Up and Go", "Breakfast, Snacks & Drinks", "1", 1),
    ("Urban Coffee Culture Caramel Syrup (Coles)", "Breakfast, Snacks & Drinks", "1", 1),
    ("Water", "Breakfast, Snacks & Drinks", "1", 1),
    ("Weet-Bix", "Breakfast, Snacks & Drinks", "1", 1),

    # Household & Cleaning (21)
    ("3 x USBs", "Household & Cleaning", "1", 1),
    ("A4 Paper", "Household & Cleaning", "1", 1),
    ("AA Batteries", "Household & Cleaning", "1", 1),
    ("AAA Batteries", "Household & Cleaning", "1", 1),
    ("Bin Bags (Aldi)", "Household & Cleaning", "1", 0),
    ("BioZet Washing Powder (Big W)", "Household & Cleaning", "1", 1),
    ("Clear Packing Tape", "Household & Cleaning", "1", 1),
    ("Dishwasher Tablets (Aldi)", "Household & Cleaning", "1", 0),
    ("Disposable Gloves (Coles)", "Household & Cleaning", "1", 1),
    ("Extra Large Ziplock Bags", "Household & Cleaning", "1", 1),
    ("Lighters", "Household & Cleaning", "1", 1),
    ("Mini Bin Bags (8–12L)", "Household & Cleaning", "1", 1),
    ("Napisan Gold Pro Vanish", "Household & Cleaning", "1", 1),
    ("Oven Bags", "Household & Cleaning", "1", 1),
    ("Party Balloons", "Household & Cleaning", "1", 1),
    ("Pink Stuff Spray (Coles)", "Household & Cleaning", "1", 1),
    ("Sandwich Bags", "Household & Cleaning", "1", 0),
    ("Slotted Spoon", "Household & Cleaning", "1", 0),
    ("Small Snack Sandwich Bags", "Household & Cleaning", "1", 1),
    ("White King Toilet Gel", "Household & Cleaning", "1", 1),
    ("Yellow Wipes (Coles)", "Household & Cleaning", "1", 1),

    # Personal Care & Pharmacy (13)
    ("Colgate Triple Action", "Personal Care & Pharmacy", "1", 1),
    ("Cotton Buds (Swisspers)", "Personal Care & Pharmacy", "1", 1),
    ("Curash Wipes", "Personal Care & Pharmacy", "1", 1),
    ("Dental Floss", "Personal Care & Pharmacy", "1", 1),
    ("Hair Heat Protectant", "Personal Care & Pharmacy", "1", 1),
    ("Movicol", "Personal Care & Pharmacy", "1", 1),
    ("Palmolive Green Bar Soap", "Personal Care & Pharmacy", "1", 1),
    ("Palmolive Milk and Honey Soap", "Personal Care & Pharmacy", "1", 1),
    ("Pantene Pro-V Sheer Volume", "Personal Care & Pharmacy", "1", 1),
    ("Rexona Hypoallergenic Deodorant", "Personal Care & Pharmacy", "1", 1),
    ("Shaving Foam", "Personal Care & Pharmacy", "1", 1),
    ("Thankyou Soap (Coles)", "Personal Care & Pharmacy", "1", 0),
    ("U by Kotex Mini Slim Tampons (Green Label)", "Personal Care & Pharmacy", "1", 1),
]

with database.get_connection() as conn:
    existing = {
        row["item_name"].strip().lower()
        for row in conn.execute("SELECT item_name FROM grocery_items")
    }
    added = 0
    for name, category, qty, checked in ITEMS:
        if name.lower() not in existing:
            conn.execute(
                "INSERT INTO grocery_items (item_name, category, quantity, is_checked) VALUES (?, ?, ?, ?)",
                (name, category, qty, checked),
            )
            added += 1
    conn.commit()

print(f"Imported {added} new items ({len(ITEMS) - added} skipped as duplicates).")
