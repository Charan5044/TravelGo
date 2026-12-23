"""
TravelGo - Cloud-Based Travel Booking Platform
Team: Pathbreakers

Single-file Flask backend supporting two seamless modes:
  1. local mode (default): Persistent JSON files in ./data/ and local notification logs.
  2. aws mode            : Amazon DynamoDB (4 tables) + Amazon SNS notifications via EC2 IAM Role.

No AWS access keys or secret keys are hardcoded anywhere in this file.
"""

from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from functools import wraps
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
from urllib.parse import urlparse
import uuid

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

# Load environment variables from .env (if present)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Optional AWS SDK import (required only when APP_MODE=aws)
try:
    import boto3
    from boto3.dynamodb.conditions import Attr
    from botocore.exceptions import BotoCoreError, ClientError

    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    Attr = None
    BotoCoreError = Exception
    ClientError = Exception


# ==============================================================================
# 1. PATHS & APPLICATION CONFIGURATION
# ==============================================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

USERS_FILE = DATA_DIR / "users.json"
TRIPS_FILE = DATA_DIR / "trips.json"
HOTELS_FILE = DATA_DIR / "hotels.json"
BOOKINGS_FILE = DATA_DIR / "bookings.json"
NOTIFICATIONS_LOG = DATA_DIR / "notifications.log"
SECRET_KEY_FILE = DATA_DIR / ".secret_key"

APP_MODE = os.environ.get("APP_MODE", "local").strip().lower()
if APP_MODE not in ("local", "aws"):
    APP_MODE = "local"

AWS_REGION = os.environ.get("AWS_REGION", "ap-south-1").strip()
DYNAMODB_USERS_TABLE = os.environ.get("DYNAMODB_USERS_TABLE", "TravelGoUsers").strip()
DYNAMODB_TRIPS_TABLE = os.environ.get("DYNAMODB_TRIPS_TABLE", "TravelGoTrips").strip()
DYNAMODB_HOTELS_TABLE = os.environ.get("DYNAMODB_HOTELS_TABLE", "TravelGoHotels").strip()
DYNAMODB_BOOKINGS_TABLE = os.environ.get("DYNAMODB_BOOKINGS_TABLE", "TravelGoBookings").strip()
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "").strip()

TAX_RATE = 0.05  # 5% demo GST/service tax applied on server side
BUS_SEAT_ROWS = ["A", "B", "C", "D"]
BUS_SEATS_PER_ROW = 6
ALL_BUS_SEATS = [f"{row}{num}" for row in BUS_SEAT_ROWS for num in range(1, BUS_SEATS_PER_ROW + 1)]

CATEGORY_META = {
    "bus": {
        "name": "Buses",
        "singular": "Bus",
        "theme": "red",
        "icon": "bi-bus-front-fill",
        "prefix": "BUS",
        "endpoint": "buses",
    },
    "flight": {
        "name": "Flights",
        "singular": "Flight",
        "theme": "blue",
        "icon": "bi-airplane-fill",
        "prefix": "FLT",
        "endpoint": "flights",
    },
    "train": {
        "name": "Trains",
        "singular": "Train",
        "theme": "green",
        "icon": "bi-train-front-fill",
        "prefix": "TRN",
        "endpoint": "trains",
    },
    "hotel": {
        "name": "Hotels",
        "singular": "Hotel",
        "theme": "purple",
        "icon": "bi-buildings-fill",
        "prefix": "HTL",
        "endpoint": "hotels",
    },
}

FEATURED_DESTINATIONS = [
    {
        "city": "Goa",
        "tagline": "Sunlit beaches, coastal cafés & vibrant nightlife",
        "starting_price": 1999,
        "image": "images/dest-goa.svg",
        "badge": "Beach Escape",
    },
    {
        "city": "Jaipur",
        "tagline": "Royal palaces, sandstone forts & colorful bazaars",
        "starting_price": 649,
        "image": "images/dest-jaipur.svg",
        "badge": "Heritage",
    },
    {
        "city": "Manali",
        "tagline": "Snow-capped peaks, pine valleys & mountain air",
        "starting_price": 1299,
        "image": "images/dest-manali.svg",
        "badge": "Hill Station",
    },
    {
        "city": "Kochi",
        "tagline": "Tranquil backwaters, palm groves & spice markets",
        "starting_price": 1199,
        "image": "images/dest-kerala.svg",
        "badge": "Backwaters",
    },
]

_file_lock = threading.Lock()


def _load_or_create_secret_key() -> str:
    """Use SECRET_KEY from environment, or persist a random local key across restarts."""
    env_secret = os.environ.get("SECRET_KEY", "").strip()
    if env_secret:
        return env_secret

    if APP_MODE == "aws":
        print(
            "[WARNING] SECRET_KEY is not set in environment. "
            "Set a strong SECRET_KEY in production on EC2!",
            file=sys.stderr,
        )

    if SECRET_KEY_FILE.exists():
        stored = SECRET_KEY_FILE.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_hex(32)
    SECRET_KEY_FILE.write_text(generated, encoding="utf-8")
    return generated


app = Flask(__name__)
app.config["SECRET_KEY"] = _load_or_create_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SESSION_COOKIE_SECURE", "false").strip().lower() == "true"
)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)


# ==============================================================================
# 2. LOCAL PERSISTENT JSON STORAGE HELPERS
# ==============================================================================

def _read_json(path: Path, default):
    """Safely read a JSON file from disk."""
    with _file_lock:
        if not path.exists():
            return default
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            return default


def _write_json(path: Path, payload) -> None:
    """Atomically write JSON data to disk so files stay valid even on interruption."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with _file_lock:
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        tmp_path.replace(path)


def _ensure_local_files() -> None:
    """Create empty runtime JSON files if they do not exist yet."""
    if not USERS_FILE.exists():
        _write_json(USERS_FILE, {})
    if not BOOKINGS_FILE.exists():
        _write_json(BOOKINGS_FILE, [])
    if not TRIPS_FILE.exists():
        _write_json(TRIPS_FILE, [])
    if not HOTELS_FILE.exists():
        _write_json(HOTELS_FILE, [])


_ensure_local_files()


# ==============================================================================
# 3. AWS DYNAMODB & SNS HELPERS (USED WHEN APP_MODE=aws)
# ==============================================================================

_aws_clients = {"dynamodb": None, "sns": None}


def _to_dynamo(value):
    """Convert Python floats recursively to Decimal for DynamoDB compatibility."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(item) for item in value]
    return value


def _from_dynamo(value):
    """Convert DynamoDB Decimals back to int/float for JSON & template rendering."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(item) for item in value]
    return value


def _get_dynamodb():
    if not BOTO3_AVAILABLE:
        raise RuntimeError("boto3 is not installed. Run: pip install boto3")
    if _aws_clients["dynamodb"] is None:
        # Uses EC2 IAM Role / Instance Profile or standard AWS credential chain.
        _aws_clients["dynamodb"] = boto3.resource("dynamodb", region_name=AWS_REGION)
    return _aws_clients["dynamodb"]


def _get_sns():
    if not BOTO3_AVAILABLE:
        raise RuntimeError("boto3 is not installed. Run: pip install boto3")
    if _aws_clients["sns"] is None:
        _aws_clients["sns"] = boto3.client("sns", region_name=AWS_REGION)
    return _aws_clients["sns"]


def _dynamo_scan_all(table, filter_expr=None) -> list:
    """Scan all pages of a DynamoDB table cleanly."""
    items = []
    kwargs = {}
    if filter_expr is not None:
        kwargs["FilterExpression"] = filter_expr
    response = table.scan(**kwargs)
    items.extend(response.get("Items", []))
    while "LastEvaluatedKey" in response:
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        response = table.scan(**kwargs)
        items.extend(response.get("Items", []))
    return _from_dynamo(items)


# ==============================================================================
# 4. UNIFIED DATA ACCESS LAYER (SWITCHES BETWEEN LOCAL & AWS AUTOMATICALLY)
# ==============================================================================

def get_user_by_email(email: str):
    email = email.strip().lower()
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_USERS_TABLE)
        res = table.get_item(Key={"email": email})
        item = res.get("Item")
        return _from_dynamo(item) if item else None
    users = _read_json(USERS_FILE, {})
    return users.get(email)


def create_user(full_name: str, email: str, phone: str, password: str) -> dict:
    email = email.strip().lower()
    user_record = {
        "user_id": f"USR-{uuid.uuid4().hex[:8].upper()}",
        "full_name": full_name.strip(),
        "email": email,
        "phone": phone.strip(),
        "password_hash": generate_password_hash(password),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_USERS_TABLE)
        # Conditional write guarantees duplicate email prevention even under concurrency
        table.put_item(
            Item=_to_dynamo(user_record),
            ConditionExpression="attribute_not_exists(email)",
        )
        return user_record

    users = _read_json(USERS_FILE, {})
    if email in users:
        raise ValueError("An account with this email already exists.")
    users[email] = user_record
    _write_json(USERS_FILE, users)
    return user_record


def get_all_trips(category: str | None = None) -> list:
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_TRIPS_TABLE)
        if category:
            trips = _dynamo_scan_all(table, Attr("category").eq(category))
        else:
            trips = _dynamo_scan_all(table)
    else:
        trips = _read_json(TRIPS_FILE, [])
        if category:
            trips = [t for t in trips if t.get("category") == category]
    return trips


def get_trip_by_id(trip_id: str):
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_TRIPS_TABLE)
        res = table.get_item(Key={"trip_id": trip_id})
        item = res.get("Item")
        return _from_dynamo(item) if item else None
    trips = _read_json(TRIPS_FILE, [])
    return next((t for t in trips if t.get("trip_id") == trip_id), None)


def get_all_hotels() -> list:
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_HOTELS_TABLE)
        return _dynamo_scan_all(table)
    return _read_json(HOTELS_FILE, [])


def get_hotel_by_id(hotel_id: str):
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_HOTELS_TABLE)
        res = table.get_item(Key={"hotel_id": hotel_id})
        item = res.get("Item")
        return _from_dynamo(item) if item else None
    hotels = _read_json(HOTELS_FILE, [])
    return next((h for h in hotels if h.get("hotel_id") == hotel_id), None)


def get_all_bookings() -> list:
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_BOOKINGS_TABLE)
        return _dynamo_scan_all(table)
    return _read_json(BOOKINGS_FILE, [])


def get_bookings_for_user(email: str) -> list:
    email = email.strip().lower()
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_BOOKINGS_TABLE)
        bookings = _dynamo_scan_all(table, Attr("user_email").eq(email))
    else:
        bookings = [
            b for b in _read_json(BOOKINGS_FILE, []) if b.get("user_email", "").lower() == email
        ]
    bookings.sort(key=lambda b: b.get("booking_date", ""), reverse=True)
    return bookings


def get_booking_by_id(booking_id: str):
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_BOOKINGS_TABLE)
        res = table.get_item(Key={"booking_id": booking_id})
        item = res.get("Item")
        return _from_dynamo(item) if item else None
    bookings = _read_json(BOOKINGS_FILE, [])
    return next((b for b in bookings if b.get("booking_id") == booking_id), None)


def save_booking(booking: dict) -> dict:
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_BOOKINGS_TABLE)
        table.put_item(Item=_to_dynamo(booking))
        return booking
    bookings = _read_json(BOOKINGS_FILE, [])
    bookings.append(booking)
    _write_json(BOOKINGS_FILE, bookings)
    return booking


def update_booking_status(booking_id: str, new_status: str, notification_status: str) -> dict | None:
    cancelled_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if APP_MODE == "aws":
        table = _get_dynamodb().Table(DYNAMODB_BOOKINGS_TABLE)
        res = table.update_item(
            Key={"booking_id": booking_id},
            UpdateExpression="SET #s = :status, cancelled_at = :cat, cancel_notification_status = :ns",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":status": new_status,
                ":cat": cancelled_at,
                ":ns": notification_status,
            },
            ReturnValues="ALL_NEW",
        )
        return _from_dynamo(res.get("Attributes"))

    bookings = _read_json(BOOKINGS_FILE, [])
    updated = None
    for b in bookings:
        if b.get("booking_id") == booking_id:
            b["status"] = new_status
            b["cancelled_at"] = cancelled_at
            b["cancel_notification_status"] = notification_status
            updated = b
            break
    if updated is not None:
        _write_json(BOOKINGS_FILE, bookings)
    return updated


def get_booked_bus_seats(trip: dict, journey_date: str) -> list[str]:
    """Return pre-booked demo seats plus confirmed user-booked seats for a date."""
    booked = set(trip.get("booked_demo_seats", []))
    trip_id = trip.get("trip_id")
    for b in get_all_bookings():
        if (
            b.get("category") == "bus"
            and b.get("item_id") == trip_id
            and b.get("journey_date") == journey_date
            and b.get("status") == "Confirmed"
        ):
            for s in b.get("selected_seats", []):
                booked.add(s)
    return sorted(booked)


def get_available_hotel_rooms(hotel: dict) -> int:
    """Compute remaining demo rooms by subtracting confirmed bookings for this hotel."""
    base_rooms = int(hotel.get("rooms_available", 10))
    hotel_id = hotel.get("hotel_id")
    used = sum(
        int(b.get("rooms_booked", 1))
        for b in get_all_bookings()
        if b.get("category") == "hotel"
        and b.get("item_id") == hotel_id
        and b.get("status") == "Confirmed"
    )
    return max(0, base_rooms - used)


def send_notification(event_type: str, booking: dict) -> str:
    """
    Send booking/cancellation notification.
    - AWS mode  : Publishes to Amazon SNS topic (requires SNS_TOPIC_ARN).
    - Local mode: Logs clearly to data/notifications.log without pretending an email was sent.
    """
    subject = f"TravelGo {event_type}: {booking['booking_id']}"
    message = (
        f"TravelGo Demo Booking {event_type}\n"
        f"--------------------------------\n"
        f"Booking ID : {booking['booking_id']}\n"
        f"Category   : {booking['category'].title()}\n"
        f"Service    : {booking['title']}\n"
        f"Route/Stay : {booking['route_or_location']}\n"
        f"Date       : {booking['journey_date']}"
        + (f" to {booking['check_out']}" if booking.get("check_out") else "")
        + "\n"
        f"Passenger  : {booking['passenger_name']} ({booking['passenger_email']})\n"
        f"Details    : {booking['selection_details']}\n"
        f"Total (INR): Rs. {booking['total_amount']:,.2f} (Demo Booking)\n"
        f"Status     : {booking['status']}\n"
    )

    if APP_MODE == "aws":
        if not SNS_TOPIC_ARN:
            app.logger.warning("SNS_TOPIC_ARN is not configured; skipping SNS publish.")
            return "SNS Not Configured (Topic ARN missing)"
        try:
            _get_sns().publish(
                TopicArn=SNS_TOPIC_ARN,
                Subject=subject[:100],
                Message=message,
            )
            return "Sent via Amazon SNS"
        except (BotoCoreError, ClientError, RuntimeError) as exc:
            app.logger.error("Amazon SNS publish failed: %s", exc)
            return "SNS Publish Failed (check server logs)"

    # Local development mode: honestly log simulation only
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = (
        f"[{timestamp}] [LOCAL SIMULATION - NO REAL EMAIL/SMS SENT]\n"
        f"Subject: {subject}\n{message}\n"
    )
    with _file_lock:
        with NOTIFICATIONS_LOG.open("a", encoding="utf-8") as fh:
            fh.write(log_entry)
    print(f"[TravelGo Notification Simulation] {subject} logged to {NOTIFICATIONS_LOG}")
    return "Simulated locally (logged to data/notifications.log; no real email sent)"


# ==============================================================================
# 5. AUTH, SECURITY & VALIDATION HELPERS
# ==============================================================================

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^[0-9]{10,12}$")


def get_csrf_token() -> str:
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]


def validate_csrf() -> bool:
    token = request.form.get("csrf_token", "")
    expected = session.get("_csrf_token", "")
    return bool(token and expected and secrets.compare_digest(token, expected))


def is_safe_redirect(target: str) -> bool:
    """Prevent open-redirect attacks on ?next= parameters."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "user_email" not in session:
            flash("Please log in to continue with your booking.", "warning")
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return view_func(*args, **kwargs)

    return wrapped


def parse_iso_date(value: str, fallback: date | None = None) -> date | None:
    if not value:
        return fallback
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def unique_cities(records: list, fields=("source", "destination")) -> list[str]:
    cities = set()
    for item in records:
        for f in fields:
            if item.get(f):
                cities.add(item[f])
    return sorted(cities)


def generate_booking_id(category: str) -> str:
    prefix = CATEGORY_META.get(category, {}).get("prefix", "TRV")
    return f"TG-{prefix}-{secrets.token_hex(3).upper()}"


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.context_processor
def inject_globals():
    """Make common values available to every Jinja template."""
    user = None
    if "user_email" in session:
        user = {
            "email": session.get("user_email"),
            "full_name": session.get("user_name", "Traveller"),
            "phone": session.get("user_phone", ""),
        }
    return {
        "current_user": user,
        "app_mode": APP_MODE,
        "csrf_token": get_csrf_token,
        "today_str": date.today().isoformat(),
        "tomorrow_str": (date.today() + timedelta(days=1)).isoformat(),
        "category_meta": CATEGORY_META,
        "current_year": date.today().year,
    }


@app.template_filter("inr")
def format_inr(value) -> str:
    """Format numbers as Indian Rupee strings (e.g., 8999 -> 8,999)."""
    try:
        num = float(value)
        if num.is_integer():
            return f"₹{int(num):,}"
        return f"₹{num:,.2f}"
    except (TypeError, ValueError):
        return f"₹{value}"


@app.template_filter("pretty_dt")
def format_pretty_dt(value: str) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return value


# ==============================================================================
# 6. ROUTES - PUBLIC PAGES
# ==============================================================================

@app.route("/")
def index():
    all_trips = get_all_trips()
    all_hotels = get_all_hotels()
    cities = sorted(
        set(unique_cities(all_trips, ("source", "destination")))
        | set(unique_cities(all_hotels, ("city",)))
    )
    stats = {
        "buses": sum(1 for t in all_trips if t.get("category") == "bus"),
        "flights": sum(1 for t in all_trips if t.get("category") == "flight"),
        "trains": sum(1 for t in all_trips if t.get("category") == "train"),
        "hotels": len(all_hotels),
    }
    return render_template(
        "index.html",
        destinations=FEATURED_DESTINATIONS,
        cities=cities,
        stats=stats,
    )


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "app": "TravelGo",
            "team": "Pathbreakers",
            "mode": APP_MODE,
        }
    )


# ==============================================================================
# 7. ROUTES - AUTHENTICATION (REGISTER, LOGIN, LOGOUT)
# ==============================================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_email" in session:
        return redirect(url_for("dashboard"))

    form_data = {"full_name": "", "email": "", "phone": ""}
    if request.method == "POST":
        if not validate_csrf():
            flash("Invalid form session. Please try again.", "danger")
            return render_template("register.html", form_data=form_data), 400

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = re.sub(r"[\s\-+]", "", request.form.get("phone", "").strip())
        if phone.startswith("91") and len(phone) == 12:
            phone = phone[2:]
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"full_name": full_name, "email": email, "phone": phone}
        errors = []

        if len(full_name) < 2 or len(full_name) > 80:
            errors.append("Please enter your full name (2–80 characters).")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if not PHONE_REGEX.match(phone):
            errors.append("Please enter a valid 10-digit phone number.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            try:
                existing = get_user_by_email(email)
                if existing:
                    errors.append("An account with this email already exists. Please log in.")
                else:
                    create_user(full_name, email, phone, password)
                    flash("Account created successfully! Please log in to continue.", "success")
                    return redirect(url_for("login"))
            except ValueError as exc:
                errors.append(str(exc))
            except (BotoCoreError, ClientError, RuntimeError) as exc:
                app.logger.error("Registration backend error: %s", exc)
                if "ConditionalCheckFailedException" in str(exc):
                    errors.append("An account with this email already exists. Please log in.")
                else:
                    errors.append("Unable to register right now due to a database error. Please try again.")

        for err in errors:
            flash(err, "danger")
        return render_template("register.html", form_data=form_data), 400

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_email" in session:
        return redirect(url_for("dashboard"))

    next_url = request.args.get("next", "")
    email_prefill = ""

    if request.method == "POST":
        if not validate_csrf():
            flash("Invalid form session. Please try again.", "danger")
            return render_template("login.html", email_prefill=email_prefill, next_url=next_url), 400

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")
        email_prefill = email

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("login.html", email_prefill=email_prefill, next_url=next_url), 400

        try:
            user = get_user_by_email(email)
        except (BotoCoreError, ClientError, RuntimeError) as exc:
            app.logger.error("Login backend error: %s", exc)
            flash("Unable to reach the user database. Please try again shortly.", "danger")
            return render_template("login.html", email_prefill=email_prefill, next_url=next_url), 500

        if not user or not check_password_hash(user.get("password_hash", ""), password):
            flash("Invalid email or password. Please check your credentials.", "danger")
            return render_template("login.html", email_prefill=email_prefill, next_url=next_url), 401

        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["user_email"] = user["email"]
        session["user_name"] = user["full_name"]
        session["user_phone"] = user.get("phone", "")
        get_csrf_token()

        flash(f"Welcome back, {user['full_name']}!", "success")
        if is_safe_redirect(next_url):
            return redirect(next_url)
        return redirect(url_for("dashboard"))

    return render_template("login.html", email_prefill=email_prefill, next_url=next_url)


@app.route("/logout", methods=["POST"])
def logout():
    if not validate_csrf():
        flash("Invalid logout request. Please try again.", "warning")
        return redirect(url_for("index"))
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("index"))


# ==============================================================================
# 8. ROUTES - USER DASHBOARD
# ==============================================================================

@app.route("/dashboard")
@login_required
def dashboard():
    try:
        bookings = get_bookings_for_user(session["user_email"])
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        app.logger.error("Dashboard load error: %s", exc)
        flash("Could not load your bookings from the database.", "danger")
        bookings = []

    confirmed = [b for b in bookings if b.get("status") == "Confirmed"]
    cancelled = [b for b in bookings if b.get("status") == "Cancelled"]
    total_spend = sum(float(b.get("total_amount", 0)) for b in confirmed)

    counts_by_cat = {
        "bus": sum(1 for b in confirmed if b.get("category") == "bus"),
        "flight": sum(1 for b in confirmed if b.get("category") == "flight"),
        "train": sum(1 for b in confirmed if b.get("category") == "train"),
        "hotel": sum(1 for b in confirmed if b.get("category") == "hotel"),
    }

    return render_template(
        "dashboard.html",
        total_bookings=len(bookings),
        confirmed_count=len(confirmed),
        cancelled_count=len(cancelled),
        total_spend=total_spend,
        counts_by_cat=counts_by_cat,
        recent_bookings=bookings[:4],
    )


# ==============================================================================
# 9. ROUTES - TRAVEL SEARCH PAGES (BUSES, FLIGHTS, TRAINS, HOTELS)
# ==============================================================================

@app.route("/buses")
def buses():
    all_buses = get_all_trips("bus")
    source = request.args.get("source", "").strip()
    destination = request.args.get("destination", "").strip()
    journey_date = request.args.get("journey_date", date.today().isoformat()).strip()
    parsed_date = parse_iso_date(journey_date, date.today())
    if parsed_date is None or parsed_date < date.today():
        if request.args.get("journey_date"):
            flash("Please pick today or a future journey date.", "warning")
        journey_date = date.today().isoformat()
    else:
        journey_date = parsed_date.isoformat()

    try:
        passengers = max(1, min(6, int(request.args.get("passengers", 1))))
    except ValueError:
        passengers = 1

    sort_by = request.args.get("sort", "price_asc").strip()
    results = all_buses
    if source:
        results = [b for b in results if source.lower() in b.get("source", "").lower()]
    if destination:
        results = [b for b in results if destination.lower() in b.get("destination", "").lower()]

    if sort_by == "price_desc":
        results.sort(key=lambda x: x.get("price", 0), reverse=True)
    elif sort_by == "rating":
        results.sort(key=lambda x: x.get("rating", 0), reverse=True)
    elif sort_by == "departure":
        results.sort(key=lambda x: x.get("departure_time", "00:00"))
    else:
        results.sort(key=lambda x: x.get("price", 0))

    enriched = []
    for bus in results:
        b_copy = dict(bus)
        booked_seats = get_booked_bus_seats(bus, journey_date)
        b_copy["booked_seats"] = booked_seats
        b_copy["seats_left"] = max(0, len(ALL_BUS_SEATS) - len(booked_seats))
        enriched.append(b_copy)

    return render_template(
        "buses.html",
        buses=enriched,
        cities=unique_cities(all_buses),
        all_seats=ALL_BUS_SEATS,
        seat_rows=BUS_SEAT_ROWS,
        seats_per_row=BUS_SEATS_PER_ROW,
        source=source,
        destination=destination,
        journey_date=journey_date,
        passengers=passengers,
        sort_by=sort_by,
        total_available=len(all_buses),
    )


@app.route("/api/bus-seats/<trip_id>")
def api_bus_seats(trip_id: str):
    trip = get_trip_by_id(trip_id)
    if not trip or trip.get("category") != "bus":
        return jsonify({"error": "Bus not found"}), 404
    journey_date = request.args.get("journey_date", date.today().isoformat()).strip()
    parsed = parse_iso_date(journey_date, date.today()) or date.today()
    booked = get_booked_bus_seats(trip, parsed.isoformat())
    return jsonify(
        {
            "trip_id": trip_id,
            "journey_date": parsed.isoformat(),
            "booked_seats": booked,
            "available_count": max(0, len(ALL_BUS_SEATS) - len(booked)),
        }
    )


@app.route("/flights")
def flights():
    all_flights = get_all_trips("flight")
    source = request.args.get("source", "").strip()
    destination = request.args.get("destination", "").strip()
    journey_date = request.args.get("journey_date", date.today().isoformat()).strip()
    parsed_date = parse_iso_date(journey_date, date.today())
    if parsed_date is None or parsed_date < date.today():
        if request.args.get("journey_date"):
            flash("Please pick today or a future travel date.", "warning")
        journey_date = date.today().isoformat()
    else:
        journey_date = parsed_date.isoformat()

    try:
        passengers = max(1, min(9, int(request.args.get("passengers", 1))))
    except ValueError:
        passengers = 1

    sort_by = request.args.get("sort", "price_asc").strip()
    results = list(all_flights)
    if source:
        results = [f for f in results if source.lower() in f.get("source", "").lower()]
    if destination:
        results = [f for f in results if destination.lower() in f.get("destination", "").lower()]

    if sort_by == "price_desc":
        results.sort(key=lambda x: x.get("price", 0), reverse=True)
    elif sort_by == "rating":
        results.sort(key=lambda x: x.get("rating", 0), reverse=True)
    elif sort_by == "departure":
        results.sort(key=lambda x: x.get("departure_time", "00:00"))
    else:
        results.sort(key=lambda x: x.get("price", 0))

    return render_template(
        "flights.html",
        flights=results,
        cities=unique_cities(all_flights),
        source=source,
        destination=destination,
        journey_date=journey_date,
        passengers=passengers,
        sort_by=sort_by,
        total_available=len(all_flights),
    )


@app.route("/trains")
def trains():
    all_trains = get_all_trips("train")
    source = request.args.get("source", "").strip()
    destination = request.args.get("destination", "").strip()
    journey_date = request.args.get("journey_date", date.today().isoformat()).strip()
    parsed_date = parse_iso_date(journey_date, date.today())
    if parsed_date is None or parsed_date < date.today():
        if request.args.get("journey_date"):
            flash("Please pick today or a future journey date.", "warning")
        journey_date = date.today().isoformat()
    else:
        journey_date = parsed_date.isoformat()

    try:
        passengers = max(1, min(6, int(request.args.get("passengers", 1))))
    except ValueError:
        passengers = 1

    sort_by = request.args.get("sort", "departure").strip()
    results = list(all_trains)
    if source:
        results = [t for t in results if source.lower() in t.get("source", "").lower()]
    if destination:
        results = [t for t in results if destination.lower() in t.get("destination", "").lower()]

    if sort_by == "price_asc":
        results.sort(key=lambda x: x.get("price", 0))
    elif sort_by == "price_desc":
        results.sort(key=lambda x: x.get("price", 0), reverse=True)
    elif sort_by == "rating":
        results.sort(key=lambda x: x.get("rating", 0), reverse=True)
    else:
        results.sort(key=lambda x: x.get("departure_time", "00:00"))

    return render_template(
        "trains.html",
        trains=results,
        cities=unique_cities(all_trains),
        source=source,
        destination=destination,
        journey_date=journey_date,
        passengers=passengers,
        sort_by=sort_by,
        total_available=len(all_trains),
    )


@app.route("/hotels")
def hotels():
    all_hotels = get_all_hotels()
    city = request.args.get("city", "").strip()
    tier = request.args.get("tier", "all").strip().lower()
    check_in = request.args.get("check_in", date.today().isoformat()).strip()
    default_out = (date.today() + timedelta(days=2)).isoformat()
    check_out = request.args.get("check_out", default_out).strip()

    d_in = parse_iso_date(check_in, date.today())
    if d_in is None or d_in < date.today():
        d_in = date.today()
    d_out = parse_iso_date(check_out, d_in + timedelta(days=2))
    if d_out is None or d_out <= d_in:
        if request.args.get("check_out"):
            flash("Check-out date must be after check-in date. Adjusted automatically.", "warning")
        d_out = d_in + timedelta(days=1)

    nights = max(1, (d_out - d_in).days)
    check_in = d_in.isoformat()
    check_out = d_out.isoformat()

    try:
        guests = max(1, min(8, int(request.args.get("guests", 2))))
    except ValueError:
        guests = 2

    sort_by = request.args.get("sort", "rating").strip()
    results = list(all_hotels)
    if city:
        results = [
            h
            for h in results
            if city.lower() in h.get("city", "").lower()
            or city.lower() in h.get("name", "").lower()
            or city.lower() in h.get("location", "").lower()
        ]
    if tier in ("luxury", "budget"):
        results = [h for h in results if h.get("tier") == tier]

    enriched = []
    for hotel in results:
        h_copy = dict(hotel)
        h_copy["rooms_left"] = get_available_hotel_rooms(hotel)
        h_copy["estimated_stay"] = hotel.get("price_per_night", 0) * nights
        enriched.append(h_copy)

    if sort_by == "price_asc":
        enriched.sort(key=lambda x: x.get("price_per_night", 0))
    elif sort_by == "price_desc":
        enriched.sort(key=lambda x: x.get("price_per_night", 0), reverse=True)
    else:
        enriched.sort(key=lambda x: x.get("rating", 0), reverse=True)

    return render_template(
        "hotels.html",
        hotels=enriched,
        cities=unique_cities(all_hotels, ("city",)),
        city=city,
        tier=tier,
        check_in=check_in,
        check_out=check_out,
        nights=nights,
        guests=guests,
        sort_by=sort_by,
        total_available=len(all_hotels),
    )


# ==============================================================================
# 10. ROUTES - BOOKING CHECKOUT, CONFIRMATION & CANCELLATION
# ==============================================================================

def _fetch_item(category: str, item_id: str):
    if category == "hotel":
        return get_hotel_by_id(item_id)
    if category in ("bus", "flight", "train"):
        item = get_trip_by_id(item_id)
        if item and item.get("category") == category:
            return item
    return None


@app.route("/book/<category>/<item_id>", methods=["GET", "POST"])
@login_required
def book_item(category: str, item_id: str):
    category = category.lower()
    if category not in CATEGORY_META:
        abort(404)

    item = _fetch_item(category, item_id)
    if not item:
        flash("The selected travel option could not be found.", "danger")
        return redirect(url_for(CATEGORY_META[category]["endpoint"]))

    meta = CATEGORY_META[category]
    src_args = request.form if request.method == "POST" else request.args

    # Dates & counts
    journey_date = src_args.get("journey_date") or src_args.get("check_in") or date.today().isoformat()
    d_start = parse_iso_date(journey_date, date.today())
    if d_start is None or d_start < date.today():
        d_start = date.today()
    journey_date = d_start.isoformat()

    check_out = ""
    nights = 1
    if category == "hotel":
        raw_out = src_args.get("check_out", (d_start + timedelta(days=2)).isoformat())
        d_end = parse_iso_date(raw_out, d_start + timedelta(days=1))
        if d_end is None or d_end <= d_start:
            d_end = d_start + timedelta(days=1)
        check_out = d_end.isoformat()
        nights = max(1, (d_end - d_start).days)

    try:
        count = int(src_args.get("passengers") or src_args.get("guests") or 1)
    except ValueError:
        count = 1
    max_allowed = 8 if category == "hotel" else 6
    count = max(1, min(max_allowed, count))

    # Category-specific selections & context
    booked_seats = get_booked_bus_seats(item, journey_date) if category == "bus" else []
    selected_seats_raw = src_args.get("seats", "").strip()
    selected_seats = [s.strip().upper() for s in selected_seats_raw.split(",") if s.strip()]

    train_class_code = src_args.get("train_class", "").strip().upper()
    if category == "train":
        classes = item.get("classes", {})
        if train_class_code not in classes and classes:
            train_class_code = next(iter(classes.keys()))

    rooms_left = get_available_hotel_rooms(item) if category == "hotel" else None
    rooms_requested = max(1, (count + 1) // 2) if category == "hotel" else 1
    if category == "hotel" and src_args.get("rooms"):
        try:
            rooms_requested = max(1, min(5, int(src_args.get("rooms"))))
        except ValueError:
            pass

    cabin_class = src_args.get("cabin_class", "Economy").strip()
    if cabin_class not in ("Economy", "Premium Economy", "Business"):
        cabin_class = "Economy"

    # Compute pricing strictly on server side
    def compute_fare(pax_count: int, num_nights: int, num_rooms: int, t_class: str, f_cabin: str):
        if category == "bus":
            unit = float(item["price"])
            subtotal = unit * pax_count
        elif category == "flight":
            multiplier = {"Economy": 1.0, "Premium Economy": 1.35, "Business": 2.1}[f_cabin]
            unit = round(float(item["price"]) * multiplier)
            subtotal = unit * pax_count
        elif category == "train":
            cls_info = item.get("classes", {}).get(t_class, {"price": item["price"]})
            unit = float(cls_info["price"])
            subtotal = unit * pax_count
        else:  # hotel
            unit = float(item["price_per_night"])
            subtotal = unit * num_nights * num_rooms
        taxes = round(subtotal * TAX_RATE, 2)
        total = round(subtotal + taxes, 2)
        return unit, subtotal, taxes, total

    unit_price, subtotal, taxes, total_amount = compute_fare(
        count, nights, rooms_requested, train_class_code, cabin_class
    )

    if request.method == "POST":
        if not validate_csrf():
            flash("Invalid form session. Please try again.", "danger")
            return redirect(request.url)

        passenger_name = request.form.get("passenger_name", "").strip()
        passenger_email = request.form.get("passenger_email", "").strip().lower()
        passenger_phone = re.sub(r"[\s\-+]", "", request.form.get("passenger_phone", "").strip())
        if passenger_phone.startswith("91") and len(passenger_phone) == 12:
            passenger_phone = passenger_phone[2:]
        special_requests = request.form.get("special_requests", "").strip()[:240]

        errors = []
        if len(passenger_name) < 2:
            errors.append("Please enter the primary passenger / guest name.")
        if not EMAIL_REGEX.match(passenger_email):
            errors.append("Please enter a valid contact email address.")
        if not PHONE_REGEX.match(passenger_phone):
            errors.append("Please enter a valid 10-digit contact phone number.")

        # Verify category-specific constraints
        selection_details = ""
        final_seats = []

        if category == "bus":
            final_seats = sorted(set(s for s in selected_seats if s in ALL_BUS_SEATS))
            if len(final_seats) == 0:
                errors.append("Please select at least one seat from the seat map.")
            elif len(final_seats) != count:
                count = len(final_seats)
            conflict = [s for s in final_seats if s in booked_seats]
            if conflict:
                errors.append(f"Seat(s) {', '.join(conflict)} are already booked. Please choose other seats.")
            unit_price, subtotal, taxes, total_amount = compute_fare(
                count, 1, 1, "", ""
            )
            selection_details = f"Seats: {', '.join(final_seats)} ({item.get('bus_type', 'AC Bus')})"

        elif category == "flight":
            selection_details = f"{cabin_class} Class • {count} Passenger(s) • Baggage: {item.get('checkin_bag', '15 kg')}"

        elif category == "train":
            cls_info = item.get("classes", {}).get(train_class_code)
            if not cls_info:
                errors.append("Please choose a valid travel class.")
            else:
                selection_details = f"Class: {cls_info['label']} • {count} Passenger(s)"

        elif category == "hotel":
            if rooms_left is not None and rooms_requested > rooms_left:
                errors.append(f"Only {rooms_left} room(s) currently available at this hotel.")
            selection_details = (
                f"{item.get('room_type', 'Standard Room')} • {rooms_requested} Room(s) • "
                f"{nights} Night(s) • {count} Guest(s)"
            )

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            booking_id = generate_booking_id(category)
            if category == "hotel":
                title = item["name"]
                route_or_location = f"{item['city']} — {item['location']}"
                dep_time = "12:00 PM (Check-in)"
                arr_time = "11:00 AM (Check-out)"
            else:
                title = f"{item['provider']} ({item['code']})"
                route_or_location = f"{item['source']} → {item['destination']}"
                dep_time = item.get("departure_time", "")
                arr_time = item.get("arrival_time", "")

            booking = {
                "booking_id": booking_id,
                "user_id": session.get("user_id", ""),
                "user_email": session["user_email"],
                "category": category,
                "item_id": item_id,
                "title": title,
                "route_or_location": route_or_location,
                "journey_date": journey_date,
                "check_out": check_out,
                "nights": nights if category == "hotel" else 0,
                "rooms_booked": rooms_requested if category == "hotel" else 0,
                "departure_time": dep_time,
                "arrival_time": arr_time,
                "duration": item.get("duration", f"{nights} Night(s)"),
                "passengers_or_guests": count,
                "selected_seats": final_seats,
                "train_class": train_class_code if category == "train" else "",
                "cabin_class": cabin_class if category == "flight" else "",
                "selection_details": selection_details,
                "passenger_name": passenger_name,
                "passenger_email": passenger_email,
                "passenger_phone": passenger_phone,
                "special_requests": special_requests,
                "unit_price": unit_price,
                "subtotal": subtotal,
                "taxes": taxes,
                "total_amount": total_amount,
                "status": "Confirmed",
                "booking_date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "is_demo": True,
            }

            try:
                notification_status = send_notification("Confirmation", booking)
                booking["notification_status"] = notification_status
                save_booking(booking)
                flash(
                    f"Demo booking {booking_id} confirmed! No real payment was charged.",
                    "success",
                )
                return redirect(url_for("booking_confirmation", booking_id=booking_id))
            except (BotoCoreError, ClientError, RuntimeError) as exc:
                app.logger.error("Booking save error: %s", exc)
                flash("Booking could not be saved due to a database error. Please try again.", "danger")

    return render_template(
        "booking.html",
        mode="checkout",
        category=category,
        meta=meta,
        item=item,
        journey_date=journey_date,
        check_out=check_out,
        nights=nights,
        count=count,
        rooms_requested=rooms_requested,
        rooms_left=rooms_left,
        all_seats=ALL_BUS_SEATS,
        seat_rows=BUS_SEAT_ROWS,
        seats_per_row=BUS_SEATS_PER_ROW,
        booked_seats=booked_seats,
        selected_seats=selected_seats,
        train_class_code=train_class_code,
        cabin_class=cabin_class,
        unit_price=unit_price,
        subtotal=subtotal,
        taxes=taxes,
        total_amount=total_amount,
        booking=None,
    )


@app.route("/booking/confirmation/<booking_id>")
@login_required
def booking_confirmation(booking_id: str):
    booking = get_booking_by_id(booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for("my_bookings"))

    # Ownership check: users may only view their own bookings
    if booking.get("user_email", "").lower() != session["user_email"].lower():
        flash("You do not have permission to view that booking.", "danger")
        return redirect(url_for("my_bookings")), 403

    meta = CATEGORY_META.get(booking.get("category", "bus"), CATEGORY_META["bus"])
    return render_template(
        "booking.html",
        mode="confirmation",
        category=booking["category"],
        meta=meta,
        booking=booking,
        item=None,
    )


@app.route("/my-bookings")
@login_required
def my_bookings():
    filter_cat = request.args.get("category", "all").strip().lower()
    filter_status = request.args.get("status", "all").strip().lower()
    try:
        bookings = get_bookings_for_user(session["user_email"])
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        app.logger.error("Error fetching bookings: %s", exc)
        flash("Could not load bookings from the database.", "danger")
        bookings = []

    if filter_cat in CATEGORY_META:
        bookings = [b for b in bookings if b.get("category") == filter_cat]
    if filter_status in ("confirmed", "cancelled"):
        bookings = [b for b in bookings if b.get("status", "").lower() == filter_status]

    return render_template(
        "my_bookings.html",
        bookings=bookings,
        filter_cat=filter_cat,
        filter_status=filter_status,
    )


@app.route("/cancel-booking/<booking_id>", methods=["POST"])
@login_required
def cancel_booking(booking_id: str):
    if not validate_csrf():
        flash("Invalid cancellation request. Please try again.", "danger")
        return redirect(url_for("my_bookings"))

    booking = get_booking_by_id(booking_id)
    if not booking:
        flash("Booking not found.", "danger")
        return redirect(url_for("my_bookings"))

    # Ownership check
    if booking.get("user_email", "").lower() != session["user_email"].lower():
        flash("You are not authorized to cancel this booking.", "danger")
        return redirect(url_for("my_bookings")), 403

    if booking.get("status") == "Cancelled":
        flash(f"Booking {booking_id} is already cancelled.", "info")
        return redirect(url_for("my_bookings"))

    try:
        temp_booking = dict(booking)
        temp_booking["status"] = "Cancelled"
        notif_status = send_notification("Cancellation", temp_booking)
        update_booking_status(booking_id, "Cancelled", notif_status)
        flash(
            f"Booking {booking_id} has been cancelled. Notification status: {notif_status}",
            "success",
        )
    except (BotoCoreError, ClientError, RuntimeError) as exc:
        app.logger.error("Booking cancellation error: %s", exc)
        flash("Failed to cancel the booking due to a database error.", "danger")

    return redirect(url_for("my_bookings"))


# ==============================================================================
# 11. ERROR HANDLERS
# ==============================================================================

@app.errorhandler(404)
def page_not_found(error):
    return (
        render_template(
            "error.html",
            code=404,
            title="Page Not Found",
            message="The travel page you are looking for does not exist or may have moved.",
        ),
        404,
    )


@app.errorhandler(500)
def internal_server_error(error):
    return (
        render_template(
            "error.html",
            code=500,
            title="Something Went Wrong",
            message="An unexpected error occurred on our server. Please try again in a moment.",
        ),
        500,
    )


# ==============================================================================
# 12. OPTIONAL HELPER: SEED SAMPLE CATALOG INTO AMAZON DYNAMODB
# ==============================================================================

def seed_aws_tables() -> None:
    """Upload sample trips.json and hotels.json into DynamoDB tables."""
    if not BOTO3_AVAILABLE:
        raise RuntimeError("Install boto3 first: pip install boto3")
    dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)

    trips = _read_json(TRIPS_FILE, [])
    trips_table = dynamodb.Table(DYNAMODB_TRIPS_TABLE)
    with trips_table.batch_writer() as batch:
        for trip in trips:
            batch.put_item(Item=_to_dynamo(trip))
    print(f"Seeded {len(trips)} trips into DynamoDB table '{DYNAMODB_TRIPS_TABLE}'.")

    hotels = _read_json(HOTELS_FILE, [])
    hotels_table = dynamodb.Table(DYNAMODB_HOTELS_TABLE)
    with hotels_table.batch_writer() as batch:
        for hotel in hotels:
            batch.put_item(Item=_to_dynamo(hotel))
    print(f"Seeded {len(hotels)} hotels into DynamoDB table '{DYNAMODB_HOTELS_TABLE}'.")


if __name__ == "__main__":
    if "--seed-aws" in sys.argv:
        seed_aws_tables()
        sys.exit(0)

    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").strip().lower() == "true"
    print(f"Starting TravelGo ({APP_MODE.upper()} mode) at http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
