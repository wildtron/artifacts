"""Write the sample "shop" database as SQL for Postgres and MySQL.

Same seed + same Faker version = the same rows every run, so a reset
always gives you the exact same data.

    python generate.py OUT_DIR   ->  OUT_DIR/postgres/*.sql, OUT_DIR/mysql/*.sql
"""
import random
import sys
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from faker import Faker

SEED = 42
START = datetime(2022, 1, 1)
END = datetime(2025, 12, 31, 23, 59, 59)

Faker.seed(SEED)
fake = Faker("en_US")
rnd = random.Random(SEED)


def money(x):
    # Half up, like SQL ROUND(), so line totals match ROUND(qty * price * (1 - discount), 2).
    return Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP)


def between(a, b):
    return a + timedelta(seconds=rnd.randint(0, int((b - a).total_seconds())))


# ---------- departments ----------
DEPTS = ["Sales", "Support", "Engineering", "Marketing", "Finance",
         "People", "Operations", "Legal", "Product", "Logistics"]
departments = [(i, n, fake.city()) for i, n in enumerate(DEPTS, 1)]
SALES = 1

# ---------- employees (a tree: employee 1 is the CEO) ----------
employees = []
dept_of = {1: None}
for i in range(1, 301):
    first, last = fake.first_name(), fake.last_name()
    if i == 1:
        mgr, dept, salary = None, None, money(350000)
    else:
        mgr = rnd.randint(max(1, i // 5), max(1, i // 2))
        dept = dept_of[mgr] if dept_of[mgr] and rnd.random() < 0.85 else rnd.randint(1, len(DEPTS))
        if i in (37, 141, 288):          # contractors with no department
            dept = None
        salary = money(rnd.randrange(38000, 190000, 500))
    dept_of[i] = dept
    hired = fake.date_between(date(2014, 1, 1), date(2025, 6, 30)) if i > 1 else date(2014, 1, 1)
    left = hired + timedelta(days=rnd.randint(90, 1500)) if i > 1 and rnd.random() < 0.08 else None
    if left and left > END.date():
        left = None
    email = f"{first}.{last}{i}@shop.example".lower()
    employees.append((i, first, last, email, dept, mgr, fake.job()[:100], salary, hired, left))
sales_reps = [e[0] for e in employees if e[4] == SALES and e[9] is None] or [2]

# ---------- categories (a tree, 3 levels) ----------
TREE = {
    "Electronics": {"Computers": ["Laptops", "Monitors", "Keyboards"], "Audio": ["Headphones", "Speakers"], "Phones": []},
    "Home": {"Kitchen": ["Cookware", "Knives"], "Furniture": ["Chairs", "Desks"], "Garden": []},
    "Sports": {"Outdoor": ["Tents", "Backpacks"], "Fitness": ["Weights", "Yoga"]},
    "Books": {"Fiction": [], "Non-fiction": ["History", "Science"]},
    "Toys": {"Board games": [], "Puzzles": []},
    "Clothing": {"Shoes": [], "Jackets": []},
}
categories, leaves = [], []
for root, kids in TREE.items():
    rid = len(categories) + 1
    categories.append((rid, root, None))
    for kid, grandkids in kids.items():
        kid_id = len(categories) + 1
        categories.append((kid_id, kid, rid))
        if not grandkids:
            leaves.append(kid_id)
        for g in grandkids:
            categories.append((len(categories) + 1, g, kid_id))
            leaves.append(len(categories))

# ---------- products (the last 20 are never ordered) ----------
products = []
for i in range(1, 401):
    cat = rnd.choice(leaves)
    name = f"{fake.color_name()} {fake.word().title()} {categories[cat - 1][1]}"
    price = money(rnd.choice([rnd.uniform(3, 40), rnd.uniform(20, 200), rnd.uniform(150, 1800)]))
    products.append((i, name, cat, price, rnd.random() < 0.9))
orderable = products[:380]

# ---------- customers (ids follow sign-up time; some were referred) ----------
COUNTRIES = ["US"] * 8 + ["GB"] * 3 + ["DE"] * 3 + ["PH"] * 3 + ["FR", "FR", "CA", "CA", "AU", "JP", "BR", "IN", "NL", "SE"]
signups = sorted(between(START, END - timedelta(days=30)) for _ in range(5000))
customers, emails = [], []
for i, signed_up in enumerate(signups, 1):
    first, last = fake.first_name(), fake.last_name()
    email = f"{first}.{last}{rnd.randint(1, 99)}@{fake.free_email_domain()}".lower()
    if rnd.random() < 0.02:
        email = None                                   # missing email
    elif emails and rnd.random() < 0.01:
        email = rnd.choice([e for e in emails[-200:] if e] or [email]).upper()  # duplicate, other case
    emails.append(email)
    referred_by = rnd.randint(1, i - 1) if i > 1 and rnd.random() < 0.3 else None
    country = rnd.choice(COUNTRIES)
    customers.append((i, first, last, email, country, fake.city(), signed_up, referred_by))

# ---------- orders, order_items, payments ----------
buyers = [c for c in customers if rnd.random() > 0.1]   # ~10% never order
weights = [rnd.paretovariate(1.5) for _ in buyers]
raw = []
for c in rnd.choices(buyers, weights, k=30000):
    raw.append((between(c[6], END), c[0]))
raw.sort()
STATUSES = ["delivered"] * 80 + ["shipped"] * 6 + ["pending"] * 3 + ["cancelled"] * 7 + ["returned"] * 4
orders, items, payments = [], [], []
for oid, (ordered_at, cid) in enumerate(raw, 1):
    status = rnd.choice(STATUSES)
    if ordered_at > END - timedelta(days=3):
        status = "pending"
    rep = rnd.choice(sales_reps) if rnd.random() > 0.15 else None
    shipped = None if status in ("pending", "cancelled") else ordered_at + timedelta(hours=rnd.randint(2, 170))
    orders.append((oid, cid, rep, ordered_at, status, shipped))
    total = Decimal(0)
    for line, p in enumerate(rnd.sample(orderable, rnd.choice([1, 1, 2, 2, 3, 4, 5])), 1):
        qty = rnd.choice([1] * 6 + [2] * 3 + [3, 4, 10])
        unit = p[3] if rnd.random() < 0.8 else money(p[3] * Decimal(rnd.uniform(0.9, 1.1)))
        disc = rnd.choice([Decimal("0")] * 5 + [Decimal("0.05"), Decimal("0.10"), Decimal("0.20")])
        items.append((oid, line, p[0], qty, unit, disc))
        total += money(unit * qty * (1 - disc))
    if status == "cancelled" or rnd.random() < 0.03:     # some orders stay unpaid
        continue
    paid_at = ordered_at + timedelta(minutes=rnd.randint(0, 2880))
    method = rnd.choice(["card"] * 6 + ["paypal"] * 2 + ["bank_transfer", "gift_card"])
    if rnd.random() < 0.05 and total > 10:              # split payment
        first_part = money(total * Decimal(rnd.uniform(0.2, 0.8)))
        payments.append((len(payments) + 1, oid, paid_at, first_part, "gift_card"))
        payments.append((len(payments) + 1, oid, paid_at + timedelta(minutes=1), total - first_part, method))
    else:
        payments.append((len(payments) + 1, oid, paid_at, total, method))

# ---------- page_views (sessions: bursts of clicks with gaps between) ----------
PAGES = ["/", "/cart", "/checkout", "/account", "/search"]
views = []
for c in rnd.sample(customers, 600):
    t = between(max(c[6], END - timedelta(days=365)), END - timedelta(days=2))
    for _ in range(rnd.randint(2, 12)):
        for _ in range(rnd.randint(1, 15)):
            if t > END:
                break
            url = rnd.choice(PAGES) if rnd.random() < 0.4 else f"/products/{rnd.randint(1, 400)}"
            views.append((t, c[0], url))
            t += timedelta(seconds=rnd.randint(5, 600))
        t += timedelta(hours=rnd.randint(1, 24 * 20))
views.sort()
page_views = [(i, cid, t, url) for i, (t, cid, url) in enumerate(views, 1)]

# ---------- flights (a graph with cycles) ----------
AIRPORTS = ["MNL", "CEB", "SIN", "HKG", "NRT", "ICN", "SYD", "DXB", "LHR", "CDG",
            "FRA", "AMS", "JFK", "SFO", "LAX", "ORD", "YVR", "GRU", "BOM", "DEL"]
edges = set()
while len(edges) < 70:
    a, b = rnd.sample(AIRPORTS, 2)
    edges.add((a, b))
flights = []
for i, (a, b) in enumerate(sorted(edges), 1):
    km = rnd.randint(300, 11000)
    flights.append((i, a, b, km, money(40 + km * rnd.uniform(0.05, 0.12))))

TABLES = [
    ("departments", "id, name, city", departments),
    ("employees", "id, first_name, last_name, email, department_id, manager_id, job_title, salary, hired_on, left_on", employees),
    ("categories", "id, name, parent_id", categories),
    ("products", "id, name, category_id, price, active", products),
    ("customers", "id, first_name, last_name, email, country, city, signed_up_at, referred_by", customers),
    ("orders", "id, customer_id, employee_id, ordered_at, status, shipped_at", orders),
    ("order_items", "order_id, line_no, product_id, quantity, unit_price, discount", items),
    ("payments", "id, order_id, paid_at, amount, method", payments),
    ("page_views", "id, customer_id, viewed_at, url", page_views),
    ("flights", "id, origin, destination, distance_km, price", flights),
]

# Foreign keys are table-level on purpose: MySQL 8.4 and older parse an inline
# "col INT REFERENCES t (id)" and then silently ignore it.
SCHEMA = """\
CREATE TABLE departments (
  id   INTEGER PRIMARY KEY,
  name VARCHAR(50) NOT NULL UNIQUE,
  city VARCHAR(100) NOT NULL
);
CREATE TABLE employees (
  id            INTEGER PRIMARY KEY,
  first_name    VARCHAR(50) NOT NULL,
  last_name     VARCHAR(50) NOT NULL,
  email         VARCHAR(150) NOT NULL UNIQUE,
  department_id INTEGER,
  manager_id    INTEGER,
  job_title     VARCHAR(100) NOT NULL,
  salary        DECIMAL(10,2) NOT NULL,
  hired_on      DATE NOT NULL,
  left_on       DATE,
  FOREIGN KEY (department_id) REFERENCES departments (id),
  FOREIGN KEY (manager_id) REFERENCES employees (id)
);
CREATE TABLE categories (
  id        INTEGER PRIMARY KEY,
  name      VARCHAR(50) NOT NULL,
  parent_id INTEGER,
  FOREIGN KEY (parent_id) REFERENCES categories (id)
);
CREATE TABLE products (
  id          INTEGER PRIMARY KEY,
  name        VARCHAR(150) NOT NULL,
  category_id INTEGER NOT NULL,
  price       DECIMAL(10,2) NOT NULL,
  active      BOOLEAN NOT NULL,
  FOREIGN KEY (category_id) REFERENCES categories (id)
);
CREATE TABLE customers (
  id           INTEGER PRIMARY KEY,
  first_name   VARCHAR(50) NOT NULL,
  last_name    VARCHAR(50) NOT NULL,
  email        VARCHAR(150),
  country      CHAR(2) NOT NULL,
  city         VARCHAR(100) NOT NULL,
  signed_up_at {ts} NOT NULL,
  referred_by  INTEGER,
  FOREIGN KEY (referred_by) REFERENCES customers (id)
);
CREATE TABLE orders (
  id          INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL,
  employee_id INTEGER,
  ordered_at  {ts} NOT NULL,
  status      VARCHAR(20) NOT NULL,
  shipped_at  {ts},
  FOREIGN KEY (customer_id) REFERENCES customers (id),
  FOREIGN KEY (employee_id) REFERENCES employees (id)
);
CREATE TABLE order_items (
  order_id   INTEGER NOT NULL,
  line_no    INTEGER NOT NULL,
  product_id INTEGER NOT NULL,
  quantity   INTEGER NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL,
  discount   DECIMAL(4,2) NOT NULL,
  PRIMARY KEY (order_id, line_no),
  FOREIGN KEY (order_id) REFERENCES orders (id),
  FOREIGN KEY (product_id) REFERENCES products (id)
);
CREATE TABLE payments (
  id       INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL,
  paid_at  {ts} NOT NULL,
  amount   DECIMAL(10,2) NOT NULL,
  method   VARCHAR(20) NOT NULL,
  FOREIGN KEY (order_id) REFERENCES orders (id)
);
CREATE TABLE page_views (
  id          INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL,
  viewed_at   {ts} NOT NULL,
  url         VARCHAR(200) NOT NULL,
  FOREIGN KEY (customer_id) REFERENCES customers (id)
);
CREATE TABLE flights (
  id          INTEGER PRIMARY KEY,
  origin      CHAR(3) NOT NULL,
  destination CHAR(3) NOT NULL,
  distance_km INTEGER NOT NULL,
  price       DECIMAL(10,2) NOT NULL
);
"""


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, datetime):
        return f"'{v:%Y-%m-%d %H:%M:%S}'"
    if isinstance(v, date):
        return f"'{v.isoformat()}'"
    # MySQL reads a backslash as an escape and Postgres does not: drop them.
    return "'" + str(v).replace("\\", "").replace("'", "''") + "'"


def data_sql():
    out = []
    for name, cols, rows in TABLES:
        for i in range(0, len(rows), 1000):
            chunk = ",\n".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows[i:i + 1000])
            out.append(f"INSERT INTO {name} ({cols}) VALUES\n{chunk};\n")
    return "".join(out)


if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "build")
    data = data_sql()
    for engine, ts in (("postgres", "TIMESTAMP"), ("mysql", "DATETIME")):
        d = root / engine
        d.mkdir(parents=True, exist_ok=True)
        (d / "01-schema.sql").write_text(SCHEMA.format(ts=ts))
        (d / "02-data.sql").write_text(data)
    (root / "postgres" / "03-vacuum.sql").write_text("VACUUM ANALYZE;\n")  # stable plans from the first query
    for name, _, rows in TABLES:
        print(f"{name:12} {len(rows):>7}")
