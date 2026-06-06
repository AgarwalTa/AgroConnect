from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime


# ------------------ APP SETUP ------------------

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///./agroconnect.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.secret_key = "agroconnect-secret"

db = SQLAlchemy(app)

# ------------------ MODELS ------------------

class Crop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    category = db.Column(db.String(50))
    season = db.Column(db.String(30))
    quantity = db.Column(db.Integer)
    price = db.Column(db.Float)
    farmer_id = db.Column(db.Integer)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    total_amount = db.Column(db.Float)
    status = db.Column(db.String(20), default="Placed")

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer)
    crop_id = db.Column(db.Integer)
    quantity = db.Column(db.Integer)
    price = db.Column(db.Float)



# ------------------ ROUTES ------------------
def get_cart():
    if "cart" not in session:
        session["cart"] = {}
    return session["cart"]

@app.route("/place-order", methods=["POST"])
def place_order():
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = session.get("cart")
    shipping = session.get("shipping")

    if not cart or not shipping:
        return redirect("/market")

    total = 0

    for crop_id, qty in cart.items():
        crop = Crop.query.get(int(crop_id))
        if not crop or crop.quantity < qty:
            return redirect("/cart")

        total += crop.price * qty

    order = Order(
        user_id=session["user_id"],
        total_amount=total
    )
    db.session.add(order)
    db.session.commit()

    for crop_id, qty in cart.items():
        crop = Crop.query.get(int(crop_id))

        order_item = OrderItem(
            order_id=order.id,
            crop_id=crop.id,
            quantity=qty,
            price=crop.price
        )

        crop.quantity -= qty

        db.session.add(order_item)

    db.session.commit()

    session.pop("cart", None)
    session.pop("shipping", None)

    return redirect("/order-success")

@app.route("/order-success")
def order_success():
    return render_template("order_success.html")


@app.route("/add-to-cart/<int:crop_id>", methods=["POST"])
def add_to_cart(crop_id):
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = get_cart()
    qty = int(request.form.get("quantity", 1))
    crop = Crop.query.get(crop_id)

    if not crop or qty > crop.quantity:
        return redirect("/market")

    crop_id = str(crop_id)

    cart[crop_id] = cart.get(crop_id, 0) + qty
    session["cart"] = cart

    return redirect("/cart")


@app.route("/cart")
def cart():
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = get_cart()
    cart_items = []
    total = 0

    for crop_id, qty in cart.items():
        crop = Crop.query.get(int(crop_id))
        if crop:
            subtotal = crop.price * qty
            total += subtotal
            cart_items.append({
                "crop": crop,
                "quantity": qty,
                "subtotal": subtotal
            })

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )

@app.route("/remove-from-cart/<int:crop_id>", methods=["POST"])
def remove_from_cart(crop_id):
    cart = get_cart()
    crop_id = str(crop_id)

    if crop_id in cart:
        cart.pop(crop_id)

    session["cart"] = cart
    return redirect("/cart")

@app.route("/clear-cart", methods=["POST"])
def clear_cart():
    session.pop("cart", None)
    return redirect("/cart")



@app.route("/shipping", methods=["GET", "POST"])
def shipping():
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = session.get("cart")
    if not cart:
        return redirect("/market")

    if request.method == "POST":
        session["shipping"] = {
            "name": request.form["name"],
            "phone": request.form["phone"],
            "address": request.form["address"],
            "city": request.form["city"],
            "pincode": request.form["pincode"]
        }

        return redirect("/review-order")  # next phase placeholder

    return render_template("shipping.html")
@app.route("/review-order")
def review_order():
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = session.get("cart")
    shipping = session.get("shipping")

    if not cart or not shipping:
        return redirect("/market")

    cart_items = []
    total = 0

    for crop_id, qty in cart.items():
        crop = Crop.query.get(int(crop_id))
        if crop:
            subtotal = crop.price * qty
            total += subtotal
            cart_items.append({
                "crop": crop,
                "quantity": qty,
                "subtotal": subtotal
            })

    return render_template(
        "review_order.html",
        cart_items=cart_items,
        shipping=shipping,
        total=total
    )


@app.route("/")
def landing():
    if session.get("role"):
        return redirect("/dashboard" if session["role"] == "farmer" else "/market")
    return render_template("home.html")

@app.route("/add-crop")
def add_crop_page():
    if session.get("role") != "farmer":
        return redirect("/login")

    crops = Crop.query.filter_by(farmer_id=session["user_id"]).all()

    month = datetime.now().month

    if month in [3, 4, 5, 6]:
        current_season = "summer"
    elif month in [7, 8, 9]:
        current_season = "monsoon"
    else:
        current_season = "winter"

    return render_template(
        "add_crop.html",
        crops=crops,
        current_season=current_season
    )


@app.route("/pay", methods=["GET", "POST"])
def pay():
    if session.get("role") != "buyer":
        return redirect("/login")

    cart = session.get("cart")
    shipping = session.get("shipping")

    if not cart or not shipping:
        return redirect("/market")

    total = 0
    for crop_id, qty in cart.items():
        crop = Crop.query.get(int(crop_id))
        total += crop.price * qty

    if request.method == "POST":
        # Simulate payment success
        session["payment_status"] = "success"
        return redirect("/payment-success")

    return render_template("pay.html", total=total)

@app.route("/payment-success", methods=["GET", "POST"])
def payment_success():
    if session.get("payment_status") != "success":
        return redirect("/market")

    session.pop("payment_status", None)

    return render_template("payment_success.html")

@app.route("/receipt/<int:order_id>")
def receipt(order_id):
    if not session.get("user_id"):
        return redirect("/login")

    order = Order.query.get(order_id)
    if not order or order.user_id != session["user_id"]:
        return redirect("/market")

    items = OrderItem.query.filter_by(order_id=order.id).all()

    receipt_items = []
    for item in items:
        crop = Crop.query.get(item.crop_id)
        receipt_items.append({
            "name": crop.name if crop else "Unknown",
            "quantity": item.quantity,
            "price": item.price,
            "subtotal": item.quantity * item.price
        })

    return render_template(
        "receipt.html",
        order=order,
        items=receipt_items
    )



@app.route("/add", methods=["POST"])
def add_crop():
    if session.get("role") != "farmer":
        return redirect("/login")

    crop = Crop(
    name=request.form["name"],
    category=request.form["category"],
    season=request.form["season"],
    quantity=int(request.form["quantity"]),
    price=float(request.form["price"]),
    farmer_id=session["user_id"]
)


    db.session.add(crop)
    db.session.commit()

    return redirect("/add-crop")


@app.route("/dashboard")
def dashboard():
    if session.get("role") != "farmer":
        return redirect("/login")

    farmer_id = session["user_id"]

    crops = Crop.query.filter_by(farmer_id=farmer_id).all()

    # Inventory stats
    total_crops = len(crops)
    total_quantity = sum(c.quantity for c in crops)
    avg_price = round(
        sum(c.price for c in crops) / total_crops, 2
    ) if total_crops > 0 else 0

    low_stock = [c for c in crops if c.quantity <= 5]

    # Sales stats
    sales = (
        db.session.query(OrderItem)
        .join(Crop, OrderItem.crop_id == Crop.id)
        .filter(Crop.farmer_id == farmer_id)
        .all()
    )

    total_sales_qty = sum(item.quantity for item in sales)
    total_earnings = sum(item.quantity * item.price for item in sales)

    return render_template(
        "dashboard.html",
        crops=crops,
        total_crops=total_crops,
        total_quantity=total_quantity,
        avg_price=avg_price,
        total_sales_qty=total_sales_qty,
        total_earnings=total_earnings,
        low_stock=low_stock
    )

@app.route("/farmer-orders")
def farmer_orders():
    if session.get("role") != "farmer":
        return redirect("/login")

    farmer_id = session["user_id"]

    orders = (
        db.session.query(Order)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .join(Crop, OrderItem.crop_id == Crop.id)
        .filter(Crop.farmer_id == farmer_id)
        .distinct()
        .order_by(Order.id.desc())
        .all()
    )

    return render_template("farmer_orders.html", orders=orders)

@app.route("/update-order-status/<int:order_id>", methods=["POST"])
def update_order_status(order_id):
    if session.get("role") != "farmer":
        return redirect("/login")

    order = Order.query.get(order_id)
    if order:
        order.status = request.form["status"]
        db.session.commit()

    return redirect("/farmer-orders")


@app.route("/my-orders")
def my_orders():
    if session.get("role") != "buyer":
        return redirect("/login")

    orders = Order.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Order.id.desc()).all()

    order_data = []   # <-- MUST be a list

    for order in orders:
        order_items = OrderItem.query.filter_by(order_id=order.id).all()

        detailed_items = []   # <-- MUST be a list

        for oi in order_items:
            crop = Crop.query.get(oi.crop_id)

            detailed_items.append({
                "name": crop.name if crop else "Unknown",
                "quantity": oi.quantity,
                "price": oi.price,
                "subtotal": oi.quantity * oi.price
            })

        order_data.append({
    "order": order,
    "order_items": detailed_items
})


    return render_template("my_orders.html", order_data=order_data)




@app.route("/market")
def market():
    if session.get("role") != "buyer":
        return redirect("/login")

    search = request.args.get("search")
    category = request.args.get("category")
    sort = request.args.get("sort")

    query = Crop.query.filter(Crop.quantity > 0)

    if search:
        query = query.filter(Crop.name.ilike(f"%{search}%"))

    if category:
        query = query.filter(Crop.category == category)

    if sort == "price_asc":
        query = query.order_by(Crop.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Crop.price.desc())
    elif sort == "qty_desc":
        query = query.order_by(Crop.quantity.desc())

    crops = query.all()

    return render_template("market.html", crops=crops)

def cart_count():
    cart = session.get("cart", {})
    return sum(cart.values())

@app.context_processor
def inject_cart_count():
    return dict(cart_count=cart_count())

@app.route("/add-to-wishlist/<int:crop_id>", methods=["POST"])
def add_to_wishlist(crop_id):
    if session.get("role") != "buyer":
        return redirect("/login")

    wishlist = get_wishlist()

    if crop_id not in wishlist:
        wishlist.append(crop_id)

    session["wishlist"] = wishlist
    return redirect("/market")

@app.route("/remove-from-wishlist/<int:crop_id>", methods=["POST"])
def remove_from_wishlist(crop_id):
    wishlist = get_wishlist()

    if crop_id in wishlist:
        wishlist.remove(crop_id)

    session["wishlist"] = wishlist
    return redirect("/wishlist")

@app.route("/wishlist")
def wishlist():
    if session.get("role") != "buyer":
        return redirect("/login")

    wishlist_ids = get_wishlist()
    crops = Crop.query.filter(Crop.id.in_(wishlist_ids)).all()

    return render_template("wishlist.html", crops=crops)


def get_wishlist():
    if "wishlist" not in session:
        session["wishlist"] = []
    return session["wishlist"]




@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role"):
        return redirect("/dashboard" if session["role"] == "farmer" else "/market")

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password, password):
            session["user_id"] = user.id
            session["role"] = user.role
            return redirect("/dashboard" if user.role == "farmer" else "/market")

        return redirect("/login")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("role"):
        return redirect("/dashboard" if session["role"] == "farmer" else "/market")

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        role = request.form["role"]

        if User.query.filter_by(username=username).first():
            return redirect("/login")

        hashed_pw = generate_password_hash(password)

        user = User(
            username=username,
            password=hashed_pw,
            role=role
        )
        db.session.add(user)
        db.session.commit()

        session["user_id"] = user.id
        session["role"] = user.role

        return redirect("/dashboard" if role == "farmer" else "/market")

    return render_template("register.html")

@app.route("/farmer-sales")
def farmer_sales():
    if session.get("role") != "farmer":
        return redirect("/login")

    farmer_id = session["user_id"]

    # Join OrderItem -> Crop
    sales = (
        db.session.query(OrderItem, Crop)
        .join(Crop, OrderItem.crop_id == Crop.id)
        .filter(Crop.farmer_id == farmer_id)
        .all()
    )

    sales_data = []
    total_earnings = 0

    for order_item, crop in sales:
        subtotal = order_item.quantity * order_item.price
        total_earnings += subtotal

        sales_data.append({
            "crop_name": crop.name,
            "quantity": order_item.quantity,
            "price": order_item.price,
            "subtotal": subtotal
        })

    return render_template(
        "farmer_sales.html",
        sales_data=sales_data,
        total_earnings=total_earnings
    )
@app.route("/buyer/dashboard")
def buyer_dashboard():
    return render_template("buyer_dashboard.html")


def get_language():
    return session.get("lang", "en")


@app.route("/set-language/<lang>")
def set_language(lang):
    if lang not in ["en", "hi", "mr"]:
        lang = "en"
    session["lang"] = lang
    return redirect(request.referrer or "/")

translations = {
    "en": {
        # Navigation
        "home": "Home",
        "market": "Market",
        "cart": "Cart",
        "wishlist": "Wishlist",
        "my_orders": "My Orders",
        "dashboard": "Dashboard",
        "add_crop": "Add Crop",
        "logout": "Logout",
        "login": "Login",
        "language": "Language",

        # Market
        "search_crop": "Search crop...",
        "all_categories": "All Categories",
        "sort_by": "Sort By",
        "apply": "Apply",
        "clear_filters": "Clear",
        "price": "Price",
        "available": "Available",
        "add_to_cart": "Add to Cart",
        "no_crops": "No crops found",

        # Cart / Orders
        "shipping": "Shipping Details",
        "review_order": "Review Order",
        "place_order": "Place Order",
        "total": "Total",
        "quantity": "Quantity",
        "status": "Status",
        "placed": "Placed",
        "shipped": "Shipped",
        "delivered": "Delivered",
        "remove": "Remove",
        "clear_cart": "Clear Cart",

        "payment": "Payment",
        "total_amount": "Total Amount",
        "select_payment_method": "Select Payment Method:",
        "payment_simulated": "UPI / Card / Netbanking (Simulated)",
        "confirm_payment": "Confirm Payment",
        "back": "Back",
        "order_success": "Order Placed Successfully!",
        "order_success_msg": "Your order has been placed and will be shipped soon 🚚",
        "view_orders": "View My Orders",
        "payment_success": "Payment Successful",
        "payment_success_msg": "Your payment was completed successfully.",
        "place_order": "Place Order",
        "order_receipt": "Order Receipt",
        "order_id": "Order ID",
        "total_paid": "Total Paid",
        "items": "Items",
        "thank_you": "Thank you for shopping with",
        "print_save": "Print / Save",
        "create_account": "Create Account",
        "register_subtitle": "Join AgroConnect and start trading directly.",
        "username": "Username",
        "password": "Password",
        "role": "Role",
        "farmer": "Farmer",
        "buyer": "Buyer",
        "already_account": "Already have an account?",
        "review_order": "Review Your Order",
        "items": "Items",
        "quantity": "Quantity",
        "shipping": "Shipping Details",
        "edit_shipping": "Edit Shipping",
        "total": "Total",
        "pay_now": "Pay Now",
        "shipping": "Shipping Details",
        "full_name": "Full Name",
        "phone": "Phone Number",
        "full_address": "Full Address",
        "city": "City",
        "pincode": "Pincode",
        "continue": "Continue",
        "back_to_cart": "Back to Cart",
        "wishlist": "My Wishlist",
        "category": "Category",
        "price": "Price",
        "add_to_cart": "Add to Cart",
        "remove": "Remove",
        "empty_wishlist": "Your wishlist is empty 💔",
        "browse_crops": "Browse crops",
        "welcome_back": "Welcome Back",
        "login_subtitle": "Login to manage crops, orders, and connections.",
        "enter": "Enter",
        "new_here": "New here?",
        "hero_tagline": "Connecting farmers and buyers through trust, transparency, and technology.",
        "for_farmers": "For Farmers",
        "for_buyers": "For Buyers",
        "for_everyone": "For Everyone",
        "hero_farmer_point": "List crops, manage inventory, reach buyers directly.",
        "hero_buyer_point": "Browse fresh produce and place reliable orders.",
        "hero_everyone_point": "Transparent, local, dependable trade.",
        "hero_trust": "Built for farmers • Designed for reliability • Simple to use",

        "how_it_works": "How AgroConnect Works",
        "step_register": "Register",
        "step_register_desc": "Create an account as a farmer or buyer in a few simple steps.",
        "step_connect": "Connect",
        "step_connect_desc": "Farmers list crops, buyers explore fresh produce directly.",
        "step_trade": "Trade",
        "step_trade_desc": "Transparent orders, local sourcing, and reliable transactions.",

        "farmer_benefit_1": "List crops easily",
        "farmer_benefit_2": "Manage inventory",
        "farmer_benefit_3": "Reach local buyers",
        "buyer_benefit_1": "Browse fresh produce",
        "buyer_benefit_2": "Place reliable orders",
        "buyer_benefit_3": "Support local farms",

        "market_preview": "Fresh From the Market",
        "vegetables": "Vegetables",
        "fruits": "Fruits",
        "grains": "Grains",
        "explore_market": "Explore Market",
        "sales_earnings": "Sales & Earnings",
        "total_earnings": "Total Earnings",
        "crop": "Crop",
        "quantity_sold": "Quantity Sold",
        "subtotal": "Subtotal",
        "no_sales": "No sales yet.",
        "orders_from_buyers": "Orders from Buyers",
        "order_id": "Order ID",
        "update": "Update",
        "placed": "Placed",
        "shipped": "Shipped",
        "delivered": "Delivered",
        "no_orders": "No orders yet.",
        "farmer_dashboard": "Farmer Dashboard",
        "total_crops": "Total Crops",
        "total_stock": "Total Stock",
        "total_sold": "Total Sold",
        "total_earnings": "Total Earnings",
        "crop_inventory": "Crop Inventory",
        "name": "Name",
        "category": "Category",
        "season": "Season",
        "stock": "Stock",
        "price": "Price",
        "low_stock_alerts": "Low Stock Alerts",
        "only_left": "only",
        "left": "left",
        "cart": "Your Cart",
        "summary": "Order Summary",
        "clear_cart": "Empty Cart",
        "proceed_shipping": "Proceed to Shipping",
        "continue_shopping": "Continue Shopping",
        "empty_cart": "Your cart is empty.",
        "browse_market": "Go to Market",
        "add_crop": "Add Crop",
        "crop_name": "Crop name",
        "select_category": "Select Category",
        "select_season": "Select Season",
        "summer": "Summer",
        "winter": "Winter",
        "monsoon": "Monsoon",
        "all_seasons": "All Seasons",
        "crop_list": "Crop List",
        "suitable_season": "Suitable season",
        "not_ideal_season": "Not ideal for current season",
        "no_crops": "No crops added yet.",
        "orders": "Orders",
        "register": "Register",


    },

    "hi": {
        "home": "होम",
        "market": "बाज़ार",
        "cart": "कार्ट",
        "wishlist": "इच्छा सूची",
        "my_orders": "मेरे ऑर्डर",
        "dashboard": "डैशबोर्ड",
        "add_crop": "फसल जोड़ें",
        "logout": "लॉग आउट",
        "login": "लॉग इन",
        "language": "भाषा",

        "search_crop": "फसल खोजें...",
        "all_categories": "सभी श्रेणियाँ",
        "sort_by": "क्रमबद्ध करें",
        "apply": "लागू करें",
        "clear_filters": "हटाएँ",
        "price": "कीमत",
        "available": "उपलब्ध",
        "add_to_cart": "कार्ट में डालें",
        "no_crops": "कोई फसल नहीं मिली",

        "shipping": "डिलीवरी विवरण",
        "review_order": "ऑर्डर समीक्षा",
        "place_order": "ऑर्डर करें",
        "total": "कुल",
        "quantity": "मात्रा",
        "status": "स्थिति",
        "placed": "ऑर्डर किया गया",
        "shipped": "भेज दिया गया",
        "delivered": "डिलीवर हो गया",
        "remove": "हटाएँ",
        "clear_cart": "कार्ट खाली करें",
        "payment": "भुगतान",
        "total_amount": "कुल राशि",
        "select_payment_method": "भुगतान का तरीका चुनें:",
        "payment_simulated": "UPI / कार्ड / नेट बैंकिंग (डेमो)",
        "confirm_payment": "भुगतान की पुष्टि करें",
        "back": "वापस",
        "order_success": "ऑर्डर सफलतापूर्वक किया गया!",
        "order_success_msg": "आपका ऑर्डर दर्ज हो गया है और जल्द ही भेज दिया जाएगा 🚚",
        "view_orders": "मेरे ऑर्डर देखें",
        "payment_success": "भुगतान सफल",
        "payment_success_msg": "आपका भुगतान सफलतापूर्वक पूरा हो गया है।",
        "place_order": "ऑर्डर करें",
        "order_receipt": "ऑर्डर रसीद",
        "order_id": "ऑर्डर आईडी",
        "total_paid": "कुल भुगतान",
        "items": "सामान",
        "thank_you": "खरीदारी के लिए धन्यवाद",
        "print_save": "प्रिंट / सेव करें",
        "create_account": "खाता बनाएं",
        "register_subtitle": "AgroConnect से जुड़ें और सीधे व्यापार शुरू करें।",
        "username": "उपयोगकर्ता नाम",
        "password": "पासवर्ड",
        "role": "भूमिका",
        "farmer": "किसान",
        "buyer": "खरीदार",
        "already_account": "पहले से खाता है?",
        "review_order": "ऑर्डर की समीक्षा करें",
        "items": "सामान",
        "quantity": "मात्रा",
        "shipping": "डिलीवरी विवरण",
        "edit_shipping": "डिलीवरी संपादित करें",
        "total": "कुल",
        "pay_now": "भुगतान करें",
        "shipping": "डिलीवरी विवरण",
        "full_name": "पूरा नाम",
        "phone": "फोन नंबर",
        "full_address": "पूरा पता",
        "city": "शहर",
        "pincode": "पिन कोड",
        "continue": "जारी रखें",
        "back_to_cart": "कार्ट पर वापस जाएँ",
        "wishlist": "इच्छा सूची",
        "category": "श्रेणी",
        "price": "कीमत",
        "add_to_cart": "कार्ट में जोड़ें",
        "remove": "हटाएँ",
        "empty_wishlist": "आपकी इच्छा सूची खाली है 💔",
        "browse_crops": "फसलें देखें",
        "welcome_back": "वापसी पर स्वागत है",
        "login_subtitle": "फसलें, ऑर्डर और कनेक्शन प्रबंधित करने के लिए लॉगिन करें।",
        "enter": "प्रवेश करें",
        "new_here": "नए हैं?",
        "hero_tagline": "विश्वास, पारदर्शिता और तकनीक के माध्यम से किसानों और खरीदारों को जोड़ना।",
        "for_farmers": "किसानों के लिए",
        "for_buyers": "खरीदारों के लिए",
        "for_everyone": "सभी के लिए",
        "hero_farmer_point": "फसल सूचीबद्ध करें, स्टॉक प्रबंधित करें, सीधे खरीदारों तक पहुँचें।",
        "hero_buyer_point": "ताज़ी उपज देखें और भरोसेमंद ऑर्डर करें।",
        "hero_everyone_point": "पारदर्शी, स्थानीय और भरोसेमंद व्यापार।",
        "hero_trust": "किसानों के लिए बनाया गया • भरोसे के लिए डिज़ाइन किया गया • उपयोग में आसान",

        "how_it_works": "AgroConnect कैसे काम करता है",
        "step_register": "रजिस्टर करें",
        "step_register_desc": "कुछ आसान चरणों में किसान या खरीदार के रूप में खाता बनाएं।",
        "step_connect": "जुड़ें",
        "step_connect_desc": "किसान फसल सूचीबद्ध करते हैं, खरीदार ताज़ी उपज देखते हैं।",
        "step_trade": "व्यापार करें",
        "step_trade_desc": "पारदर्शी ऑर्डर, स्थानीय सोर्सिंग और भरोसेमंद लेनदेन।",

        "farmer_benefit_1": "आसानी से फसल सूचीबद्ध करें",
        "farmer_benefit_2": "इन्वेंट्री प्रबंधित करें",
        "farmer_benefit_3": "स्थानीय खरीदारों तक पहुँचें",
        "buyer_benefit_1": "ताज़ी उपज देखें",
        "buyer_benefit_2": "भरोसेमंद ऑर्डर करें",
        "buyer_benefit_3": "स्थानीय किसानों का समर्थन करें",

        "market_preview": "बाज़ार से ताज़ा",
        "vegetables": "सब्ज़ियाँ",
        "fruits": "फल",
        "grains": "अनाज",
        "explore_market": "बाज़ार देखें",
        "sales_earnings": "बिक्री और कमाई",
        "total_earnings": "कुल कमाई",
        "crop": "फसल",
        "quantity_sold": "बेची गई मात्रा",
        "subtotal": "उप-योग",
        "no_sales": "अभी तक कोई बिक्री नहीं हुई है।",
        "orders_from_buyers": "खरीदारों से ऑर्डर",
        "order_id": "ऑर्डर आईडी",
        "update": "अपडेट करें",
        "placed": "ऑर्डर किया गया",
        "shipped": "भेज दिया गया",
        "delivered": "डिलीवर हो गया",
        "no_orders": "अभी तक कोई ऑर्डर नहीं है।",
        "farmer_dashboard": "किसान डैशबोर्ड",
        "total_crops": "कुल फसलें",
        "total_stock": "कुल स्टॉक",
        "total_sold": "कुल बिक्री",
        "total_earnings": "कुल कमाई",
        "crop_inventory": "फसल सूची",
        "name": "नाम",
        "category": "श्रेणी",
        "season": "मौसम",
        "stock": "स्टॉक",
        "price": "कीमत",
        "low_stock_alerts": "कम स्टॉक चेतावनी",
        "only_left": "सिर्फ",
        "left": "शेष",
        "cart": "आपकी कार्ट",
        "summary": "ऑर्डर सारांश",
        "clear_cart": "कार्ट खाली करें",
        "proceed_shipping": "डिलीवरी पर जाएँ",
        "continue_shopping": "खरीदारी जारी रखें",
        "empty_cart": "आपकी कार्ट खाली है।",
        "browse_market": "बाज़ार जाएँ",
        # Add Crop / Seasons
        "add_crop": "फसल जोड़ें",
        "crop_name": "फसल का नाम",
        "select_category": "श्रेणी चुनें",
        "select_season": "मौसम चुनें",
        "summer": "गर्मी",
        "winter": "सर्दी",
        "monsoon": "मानसून",
        "all_seasons": "सभी मौसम",

        # Crop list & status
        "crop_list": "फसलों की सूची",
        "suitable_season": "उपयुक्त मौसम",
        "not_ideal_season": "वर्तमान मौसम के लिए उपयुक्त नहीं",
        "no_crops": "अभी तक कोई फसल नहीं जोड़ी गई है",

        # Common reuse (if not already present)
        "quantity": "मात्रा",
        "price": "कीमत",
        "orders": "ऑर्डर",
        "register": "रजिस्टर करें",


    },

    "mr": {
        "home": "मुख्यपृष्ठ",
        "market": "बाजार",
        "cart": "कार्ट",
        "wishlist": "इच्छा यादी",
        "my_orders": "माझे ऑर्डर",
        "dashboard": "डॅशबोर्ड",
        "add_crop": "पीक जोडा",
        "logout": "लॉगआउट",
        "login": "लॉगिन",
        "language": "भाषा",

        "search_crop": "पीक शोधा...",
        "all_categories": "सर्व प्रकार",
        "sort_by": "क्रम लावा",
        "apply": "लागू करा",
        "clear_filters": "काढा",
        "price": "किंमत",
        "available": "उपलब्ध",
        "add_to_cart": "कार्टमध्ये टाका",
        "no_crops": "पीक सापडले नाही",

        "shipping": "वितरण माहिती",
        "review_order": "ऑर्डर तपशील",
        "place_order": "ऑर्डर द्या",
        "total": "एकूण",
        "quantity": "प्रमाण",
        "status": "स्थिती",
        "placed": "नोंदवले",
        "shipped": "पाठवले",
        "delivered": "पोहोचले",
        "remove": "काढा",
        "clear_cart": "कार्ट रिकामी करा",
        "payment": "पेमेंट",
        "total_amount": "एकूण रक्कम",
        "select_payment_method": "पेमेंट पद्धत निवडा:",
        "payment_simulated": "UPI / कार्ड / नेट बँकिंग (डेमो)",
        "confirm_payment": "पेमेंट निश्चित करा",
        "back": "मागे",
        "order_success": "ऑर्डर यशस्वीरित्या नोंदवला!",
        "order_success_msg": "तुमचा ऑर्डर नोंदवला गेला आहे आणि लवकरच पाठवला जाईल 🚚",
        "view_orders": "माझे ऑर्डर पाहा",
        "payment_success": "पेमेंट यशस्वी",
        "payment_success_msg": "तुमचे पेमेंट यशस्वीपणे पूर्ण झाले आहे.",
        "place_order": "ऑर्डर द्या",
        "order_receipt": "ऑर्डर पावती",
        "order_id": "ऑर्डर आयडी",
        "total_paid": "एकूण भरलेली रक्कम",
        "items": "सामग्री",
        "thank_you": "खरेदी केल्याबद्दल धन्यवाद",
        "print_save": "प्रिंट / सेव्ह करा",
        "create_account": "खाते तयार करा",
        "register_subtitle": "AgroConnect मध्ये सामील व्हा आणि थेट व्यवहार सुरू करा.",
        "username": "वापरकर्तानाव",
        "password": "पासवर्ड",
        "role": "भूमिका",
        "farmer": "शेतकरी",
        "buyer": "खरेदीदार",
        "already_account": "आधीच खाते आहे?",
        "review_order": "ऑर्डर तपासा",
        "items": "सामग्री",
        "quantity": "प्रमाण",
        "shipping": "वितरण माहिती",
        "edit_shipping": "वितरण बदला",
        "total": "एकूण",
        "pay_now": "पेमेंट करा",
        "shipping": "वितरण माहिती",
        "full_name": "पूर्ण नाव",
        "phone": "फोन नंबर",
        "full_address": "पूर्ण पत्ता",
        "city": "शहर",
        "pincode": "पिनकोड",
        "continue": "पुढे जा",
        "back_to_cart": "कार्टवर परत जा",
        "wishlist": "इच्छा यादी",
        "category": "प्रकार",
        "price": "किंमत",
        "add_to_cart": "कार्टमध्ये टाका",
        "remove": "काढा",
        "empty_wishlist": "तुमची इच्छा यादी रिकामी आहे 💔",
        "browse_crops": "पीक पहा",
        "welcome_back": "पुन्हा स्वागत आहे",
        "login_subtitle": "पीक, ऑर्डर आणि कनेक्शन व्यवस्थापित करण्यासाठी लॉगिन करा.",
        "enter": "प्रवेश करा",
        "new_here": "नवीन आहात?",
        "hero_tagline": "विश्वास, पारदर्शकता आणि तंत्रज्ञानाच्या माध्यमातून शेतकरी आणि खरेदीदारांना जोडणारे.",
        "for_farmers": "शेतकऱ्यांसाठी",
        "for_buyers": "खरेदीदारांसाठी",
        "for_everyone": "सर्वांसाठी",
        "hero_farmer_point": "पीक नोंदवा, साठा व्यवस्थापित करा, थेट खरेदीदारांपर्यंत पोहोचा.",
        "hero_buyer_point": "ताजी उत्पादने पहा आणि विश्वासार्ह ऑर्डर द्या.",
        "hero_everyone_point": "पारदर्शक, स्थानिक आणि विश्वासार्ह व्यवहार.",
        "hero_trust": "शेतकऱ्यांसाठी तयार केलेले • विश्वासासाठी डिझाइन केलेले • वापरण्यास सोपे",

        "how_it_works": "AgroConnect कसे कार्य करते",
        "step_register": "नोंदणी करा",
        "step_register_desc": "काही सोप्या टप्प्यांत शेतकरी किंवा खरेदीदार म्हणून खाते तयार करा.",
        "step_connect": "जोडा",
        "step_connect_desc": "शेतकरी पीक नोंदवतात, खरेदीदार ताजी उत्पादने पाहतात.",
        "step_trade": "व्यवहार करा",
        "step_trade_desc": "पारदर्शक ऑर्डर, स्थानिक सोर्सिंग आणि विश्वासार्ह व्यवहार.",

        "farmer_benefit_1": "पीक सहज नोंदवा",
        "farmer_benefit_2": "साठा व्यवस्थापित करा",
        "farmer_benefit_3": "स्थानिक खरेदीदारांपर्यंत पोहोचा",
        "buyer_benefit_1": "ताजी उत्पादने पहा",
        "buyer_benefit_2": "विश्वासार्ह ऑर्डर द्या",
        "buyer_benefit_3": "स्थानिक शेतकऱ्यांना पाठिंबा द्या",

        "market_preview": "बाजारातून ताजे",
        "vegetables": "भाज्या",
        "fruits": "फळे",
        "grains": "धान्य",
        "explore_market": "बाजार पहा",
        "sales_earnings": "विक्री आणि कमाई",
        "total_earnings": "एकूण कमाई",
        "crop": "पीक",
        "quantity_sold": "विकलेले प्रमाण",
        "subtotal": "उपएकूण",
        "no_sales": "अजून कोणतीही विक्री झालेली नाही.",
        "orders_from_buyers": "खरेदीदारांकडून ऑर्डर",
        "order_id": "ऑर्डर आयडी",
        "update": "अपडेट करा",
        "placed": "नोंदवले",
        "shipped": "पाठवले",
        "delivered": "पोहोचले",
        "no_orders": "अजून कोणतेही ऑर्डर नाहीत.",
        "farmer_dashboard": "शेतकरी डॅशबोर्ड",
        "total_crops": "एकूण पिके",
        "total_stock": "एकूण साठा",
        "total_sold": "एकूण विक्री",
        "total_earnings": "एकूण कमाई",
        "crop_inventory": "पीक साठा",
        "name": "नाव",
        "category": "प्रकार",
        "season": "हंगाम",
        "stock": "साठा",
        "price": "किंमत",
        "low_stock_alerts": "कमी साठा सूचना",
        "only_left": "फक्त",
        "left": "शिल्लक",
        "cart": "तुमची कार्ट",
        "summary": "ऑर्डर सारांश",
        "clear_cart": "कार्ट रिकामी करा",
        "proceed_shipping": "वितरणाकडे जा",
        "continue_shopping": "खरेदी सुरू ठेवा",
        "empty_cart": "तुमची कार्ट रिकामी आहे.",
        "browse_market": "बाजार पहा",  
        # Add Crop / Seasons
        "add_crop": "पीक जोडा",
        "crop_name": "पीकाचे नाव",
        "select_category": "प्रकार निवडा",
        "select_season": "हंगाम निवडा",
        "summer": "उन्हाळा",
        "winter": "हिवाळा",
        "monsoon": "पावसाळा",
        "all_seasons": "सर्व हंगाम",

        # Crop list & status
        "crop_list": "पीक यादी",
        "suitable_season": "योग्य हंगाम",
        "not_ideal_season": "सध्याच्या हंगामासाठी योग्य नाही",
        "no_crops": "अजून कोणतेही पीक जोडलेले नाही",

        # Common reuse
        "quantity": "प्रमाण",
        "orders": "ऑर्डर",
        "register": "नोंदणी करा",

        "price": "किंमत",
  }
}



@app.context_processor
def inject_globals():
    lang = session.get("lang", "en")
    return {
        "t": translations.get(lang, translations["en"]),
        "current_lang": lang
    }




# ------------------ RUN ------------------

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
