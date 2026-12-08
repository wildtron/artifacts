"""Every exercise on the SQL page, run against the practice databases.

Runs each solution on Postgres and MySQL (inside a transaction that is always
rolled back), fails if the two engines disagree, then writes the real output
into ../sql-querying.html between the <!--EX:key--> ... <!--/EX:key--> markers.

    docker compose up -d --wait
    uv run --no-project --with 'psycopg[binary]' --with pymysql python exercises.py
"""
import html
import re
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pymysql

PAGE = Path(__file__).resolve().parent.parent / "sql-querying.html"
EXERCISES = []


def E(sec, title, q, sql=None, pg=None, my=None, hint=None, show=10, only=None,
      setup=(), teardown=(), differs=False, error=False, note=None):
    """sql = same text for both engines; pg/my = per-engine text.
    only = 'pg' or 'my'. differs = the engines are meant to disagree (show both).
    error = the query is meant to fail (show the error)."""
    EXERCISES.append(dict(sec=sec, title=title, q=q, pg=pg or sql, my=my or sql, hint=hint,
                          show=show, only=only, setup=setup, teardown=teardown,
                          differs=differs, error=error, note=note, shared=sql is not None))


# Reused query pieces ---------------------------------------------------------
LINE = "i.quantity * i.unit_price * (1 - i.discount)"
MONTHLY_2025 = f"""monthly AS (
  SELECT EXTRACT(MONTH FROM o.ordered_at) AS mon,
         SUM({LINE}) AS revenue
  FROM orders o
  JOIN order_items i ON i.order_id = o.id
  WHERE o.ordered_at >= '2025-01-01' AND o.ordered_at < '2026-01-01'
    AND o.status <> 'cancelled'
  GROUP BY EXTRACT(MONTH FROM o.ordered_at)
)"""
SPEND = """spend AS (
  SELECT o.customer_id, SUM(p.amount) AS paid
  FROM orders o
  JOIN payments p ON p.order_id = o.id
  GROUP BY o.customer_id
)"""

# ============================ 1. Basics ======================================
E("basics", "The five most expensive products",
  "List the id, name and price of the five most expensive <em>active</em> products. Break ties by id.",
  """SELECT id, name, price
FROM products
WHERE active
ORDER BY price DESC, id
LIMIT 5""")

E("basics", "A page of results",
  "Sort products from cheapest to most expensive (ties by id) and show the third page, with 5 rows per page.",
  """SELECT id, name, price
FROM products
ORDER BY price, id
LIMIT 5 OFFSET 10""",
  hint="Page 3 skips 2 pages of 5 rows.")

E("basics", "The BETWEEN trap with timestamps",
  "Count the orders placed in February 2024 in two ways: with <code>BETWEEN '2024-02-01' AND '2024-02-29'</code> and with a half-open range. Why do they differ?",
  """SELECT
  (SELECT COUNT(*) FROM orders
   WHERE ordered_at BETWEEN '2024-02-01' AND '2024-02-29') AS with_between,
  (SELECT COUNT(*) FROM orders
   WHERE ordered_at >= '2024-02-01' AND ordered_at < '2024-03-01') AS half_open""",
  note="<code>'2024-02-29'</code> means midnight at the start of the 29th, so <code>BETWEEN</code> misses almost all of that day. Use <code>&gt;= start AND &lt; next start</code> for time ranges.")

E("basics", "Filter with IN and LIKE",
  "How many customers in the Philippines (<code>PH</code>) and Japan (<code>JP</code>) have a last name starting with M? One row per country.",
  """SELECT country, COUNT(*) AS customers
FROM customers
WHERE country IN ('PH', 'JP')
  AND last_name LIKE 'M%'
GROUP BY country
ORDER BY country""")

E("basics", "Labels with CASE",
  "Group orders into <code>open</code> (pending, shipped), <code>done</code> (delivered) and <code>problem</code> (everything else). Count each group, largest first.",
  """SELECT CASE
         WHEN status IN ('pending', 'shipped') THEN 'open'
         WHEN status = 'delivered' THEN 'done'
         ELSE 'problem'
       END AS bucket,
       COUNT(*) AS orders
FROM orders
GROUP BY bucket
ORDER BY orders DESC""",
  note="Postgres and MySQL let <code>GROUP BY</code> use a <code>SELECT</code> alias. Standard SQL (and Oracle before 23ai) needs you to repeat the <code>CASE</code>.")

E("basics", "Counting distinct values",
  "How many different countries and different cities do customers come from?",
  """SELECT COUNT(DISTINCT country) AS countries,
       COUNT(DISTINCT city) AS cities
FROM customers""")

E("basics", "Busiest hours",
  "Which three hours of the day get the most orders?",
  """SELECT EXTRACT(HOUR FROM ordered_at) AS hour_of_day, COUNT(*) AS orders
FROM orders
GROUP BY EXTRACT(HOUR FROM ordered_at)
ORDER BY orders DESC, hour_of_day
LIMIT 3""")

# ============================ 2. NULL ========================================
E("nulls", "COUNT(*) vs COUNT(column)",
  "How many customers are there, how many have an email, and how many are missing one?",
  """SELECT COUNT(*) AS all_rows,
       COUNT(email) AS with_email,
       COUNT(*) - COUNT(email) AS missing
FROM customers""")

E("nulls", "= NULL never matches",
  "Count customers with no referrer using <code>= NULL</code>, then using <code>IS NULL</code>.",
  """SELECT
  (SELECT COUNT(*) FROM customers WHERE referred_by = NULL) AS eq_null,
  (SELECT COUNT(*) FROM customers WHERE referred_by IS NULL) AS is_null""",
  note="<code>x = NULL</code> is <em>unknown</em>, never true, so the row is never kept.")

E("nulls", "NOT does not flip unknown",
  "Count all employees, those who left before 2024, and those where <code>NOT (left_on &lt; '2024-01-01')</code>. Why don't the last two add up to the first?",
  """SELECT COUNT(*) AS total,
       SUM(CASE WHEN left_on < '2024-01-01' THEN 1 ELSE 0 END) AS left_before_2024,
       SUM(CASE WHEN NOT (left_on < '2024-01-01') THEN 1 ELSE 0 END) AS not_left_before_2024
FROM employees""",
  note="For people who never left, <code>left_on</code> is NULL, so both tests are unknown. <code>NOT unknown</code> is still unknown.")

E("nulls", "COALESCE for display",
  "List employees with no department. Show <code>(none)</code> in place of the missing department name.",
  """SELECT e.id, e.first_name, e.last_name,
       COALESCE(d.name, '(none)') AS department
FROM employees e
LEFT JOIN departments d ON d.id = e.department_id
WHERE e.department_id IS NULL
ORDER BY e.id""")

E("nulls", "NULLIF to skip a value",
  "What is the average discount over all order lines, and over only the lines that had a discount?",
  """SELECT ROUND(AVG(discount), 4) AS avg_all,
       ROUND(AVG(NULLIF(discount, 0)), 4) AS avg_discounted_only
FROM order_items""",
  note="<code>NULLIF(x, 0)</code> turns 0 into NULL, and <code>AVG</code> skips NULLs.")

E("nulls", "Where do NULLs sort?",
  "List orders 1 to 12 by <code>shipped_at</code>, newest first, with unshipped orders last on <em>both</em> engines.",
  """SELECT id, status, shipped_at
FROM orders
WHERE id <= 12
ORDER BY CASE WHEN shipped_at IS NULL THEN 1 ELSE 0 END,
         shipped_at DESC,
         id""",
  show=12,
  note="Postgres puts NULLs first in <code>DESC</code> order; MySQL puts them last. Postgres also has <code>NULLS LAST</code>; the <code>CASE</code> works everywhere.")

E("nulls", "Null-safe equality",
  "How many pairs of employees share the same department, counting two NULL departments as equal? Only count pairs where the department is NULL.",
  pg="""SELECT COUNT(*) AS pairs
FROM employees a
JOIN employees b
  ON a.department_id IS NOT DISTINCT FROM b.department_id
 AND a.id < b.id
WHERE a.department_id IS NULL""",
  my="""SELECT COUNT(*) AS pairs
FROM employees a
JOIN employees b
  ON a.department_id <=> b.department_id
 AND a.id < b.id
WHERE a.department_id IS NULL""",
  note="Plain <code>=</code> would find 0 pairs, because NULL = NULL is unknown.")

# ============================ 3. Joins =======================================
E("joins", "Inner join",
  "Show the first five orders (by id) with the customer's full name.",
  """SELECT o.id, o.ordered_at,
       CONCAT(c.first_name, ' ', c.last_name) AS customer
FROM orders o
JOIN customers c ON c.id = o.customer_id
ORDER BY o.id
LIMIT 5""")

E("joins", "Anti join with NOT EXISTS",
  "How many customers have never placed an order?",
  """SELECT COUNT(*) AS never_ordered
FROM customers c
WHERE NOT EXISTS (
  SELECT 1 FROM orders o WHERE o.customer_id = c.id
)""")

E("joins", "Anti join with LEFT JOIN … IS NULL",
  "List the first five products (by id) that were never ordered.",
  """SELECT p.id, p.name
FROM products p
LEFT JOIN order_items i ON i.product_id = p.id
WHERE i.product_id IS NULL
ORDER BY p.id
LIMIT 5""")

E("joins", "The NOT IN trap",
  "Count employees who manage nobody, once with <code>NOT IN</code> and once with <code>NOT EXISTS</code>.",
  """SELECT
  (SELECT COUNT(*) FROM employees
   WHERE id NOT IN (SELECT manager_id FROM employees)) AS with_not_in,
  (SELECT COUNT(*) FROM employees e
   WHERE NOT EXISTS (SELECT 1 FROM employees r
                     WHERE r.manager_id = e.id)) AS with_not_exists""",
  note="The CEO's <code>manager_id</code> is NULL. <code>x NOT IN (…, NULL)</code> is never true, so <code>NOT IN</code> returns nothing. Use <code>NOT EXISTS</code>, or filter NULLs out of the subquery.")

E("joins", "Semi join with EXISTS",
  "How many customers have paid with a gift card at least once?",
  """SELECT COUNT(*) AS customers
FROM customers c
WHERE EXISTS (
  SELECT 1
  FROM orders o
  JOIN payments p ON p.order_id = o.id
  WHERE o.customer_id = c.id
    AND p.method = 'gift_card'
)""",
  note="<code>EXISTS</code> counts each customer once. A plain join would repeat a customer for every gift card payment.")

E("joins", "Self join",
  "Show the first six employees with their manager's first and last name. Keep the CEO, who has no manager.",
  """SELECT e.id, e.first_name, e.last_name,
       m.first_name AS manager_first, m.last_name AS manager_last
FROM employees e
LEFT JOIN employees m ON m.id = e.manager_id
ORDER BY e.id
LIMIT 6""")

E("joins", "Earning more than the boss",
  "How many employees earn more than their manager?",
  """SELECT COUNT(*) AS employees
FROM employees e
JOIN employees m ON m.id = e.manager_id
WHERE e.salary > m.salary""")

E("joins", "Cross join to fill in zeros",
  "For Japan and Sweden, count orders in every status, and show 0 where a country has none.",
  """SELECT c.country, s.status, COUNT(o.id) AS orders
FROM (SELECT DISTINCT country FROM customers
      WHERE country IN ('JP', 'SE')) c
CROSS JOIN (SELECT DISTINCT status FROM orders) s
LEFT JOIN customers cu ON cu.country = c.country
LEFT JOIN orders o ON o.customer_id = cu.id AND o.status = s.status
GROUP BY c.country, s.status
ORDER BY c.country, s.status""",
  note="Count <code>o.id</code>, not <code>*</code>: <code>COUNT(*)</code> would count the empty joined rows as 1.")

E("joins", "Join then aggregate",
  "Who are the top five customers by total amount paid?",
  """SELECT c.id, c.first_name, c.last_name, SUM(p.amount) AS paid
FROM customers c
JOIN orders o   ON o.customer_id = c.id
JOIN payments p ON p.order_id = o.id
GROUP BY c.id, c.first_name, c.last_name
ORDER BY paid DESC, c.id
LIMIT 5""")

E("joins", "Join on a range",
  "How many customers placed an order within 7 days of signing up?",
  pg="""SELECT COUNT(DISTINCT c.id) AS quick_buyers
FROM customers c
JOIN orders o
  ON o.customer_id = c.id
 AND o.ordered_at < c.signed_up_at + INTERVAL '7 days'""",
  my="""SELECT COUNT(DISTINCT c.id) AS quick_buyers
FROM customers c
JOIN orders o
  ON o.customer_id = c.id
 AND o.ordered_at < c.signed_up_at + INTERVAL 7 DAY""")

E("joins", "LATERAL: top 2 per row",
  "For customers 1 to 6, show their two most recent orders.",
  """SELECT c.id AS customer_id, t.id AS order_id, t.ordered_at
FROM customers c
CROSS JOIN LATERAL (
  SELECT o.id, o.ordered_at
  FROM orders o
  WHERE o.customer_id = c.id
  ORDER BY o.ordered_at DESC, o.id DESC
  LIMIT 2
) t
WHERE c.id <= 6
ORDER BY c.id, t.ordered_at DESC""",
  show=12,
  note="A <code>LATERAL</code> subquery can use columns from tables to its left. MySQL has it from 8.0.14. Oracle and SQL Server call it <code>CROSS APPLY</code>.")

# ============================ 4. Aggregation =================================
E("agg", "Share of each status",
  "Count orders per status and show each one's percent of all orders.",
  """SELECT status, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM orders), 1) AS pct
FROM orders
GROUP BY status
ORDER BY orders DESC""")

E("agg", "Revenue per year",
  "Total item revenue per year (quantity × price × (1 − discount)), leaving out cancelled orders.",
  f"""SELECT EXTRACT(YEAR FROM o.ordered_at) AS yr,
       ROUND(SUM({LINE}), 2) AS revenue
FROM orders o
JOIN order_items i ON i.order_id = o.id
WHERE o.status <> 'cancelled'
GROUP BY EXTRACT(YEAR FROM o.ordered_at)
ORDER BY yr""")

E("agg", "HAVING filters groups",
  "Which customers have placed at least 100 orders?",
  """SELECT customer_id, COUNT(*) AS orders
FROM orders
GROUP BY customer_id
HAVING COUNT(*) >= 100
ORDER BY orders DESC, customer_id""",
  note="<code>WHERE</code> filters rows before grouping. <code>HAVING</code> filters groups after.")

E("agg", "Conditional aggregation",
  "One row per year: total orders, and how many were delivered, cancelled and returned.",
  """SELECT EXTRACT(YEAR FROM ordered_at) AS yr,
       COUNT(*) AS total,
       SUM(CASE WHEN status = 'delivered' THEN 1 ELSE 0 END) AS delivered,
       SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled,
       SUM(CASE WHEN status = 'returned'  THEN 1 ELSE 0 END) AS returned
FROM orders
GROUP BY EXTRACT(YEAR FROM ordered_at)
ORDER BY yr""")

E("agg", "COUNT(DISTINCT …)",
  "Top five countries by number of customers who ordered, with their order counts.",
  """SELECT c.country,
       COUNT(DISTINCT o.customer_id) AS buyers,
       COUNT(*) AS orders
FROM orders o
JOIN customers c ON c.id = o.customer_id
GROUP BY c.country
ORDER BY buyers DESC, c.country
LIMIT 5""")

E("agg", "Salary stats per department",
  "Per department: headcount, lowest, highest and average salary. Highest average first.",
  """SELECT d.name AS department, COUNT(*) AS staff,
       MIN(e.salary) AS min_salary, MAX(e.salary) AS max_salary,
       ROUND(AVG(e.salary), 2) AS avg_salary
FROM employees e
JOIN departments d ON d.id = e.department_id
GROUP BY d.name
ORDER BY avg_salary DESC""")

E("agg", "Subtotals with ROLLUP",
  "Payments made in 2025 by method, with a grand total row at the end.",
  pg="""SELECT COALESCE(method, 'TOTAL') AS pay_method,
       COUNT(*) AS payments, SUM(amount) AS amount
FROM payments
WHERE paid_at >= '2025-01-01' AND paid_at < '2026-01-01'
GROUP BY ROLLUP (method)
ORDER BY GROUPING(method), amount DESC""",
  my="""SELECT COALESCE(method, 'TOTAL') AS pay_method,
       COUNT(*) AS payments, SUM(amount) AS amount
FROM payments
WHERE paid_at >= '2025-01-01' AND paid_at < '2026-01-01'
GROUP BY method WITH ROLLUP
ORDER BY GROUPING(method), amount DESC""",
  note="<code>GROUPING(method)</code> is 1 on the subtotal row. Use it instead of testing for NULL, because a real group can be NULL too.")

E("agg", "Joining strings in a group",
  "For each top-level category, list its direct child categories in one comma-separated string.",
  pg="""SELECT p.name AS parent,
       STRING_AGG(c.name, ', ' ORDER BY c.name) AS children
FROM categories c
JOIN categories p ON p.id = c.parent_id
WHERE p.parent_id IS NULL
GROUP BY p.name
ORDER BY p.name""",
  my="""SELECT p.name AS parent,
       GROUP_CONCAT(c.name ORDER BY c.name SEPARATOR ', ') AS children
FROM categories c
JOIN categories p ON p.id = c.parent_id
WHERE p.parent_id IS NULL
GROUP BY p.name
ORDER BY p.name""")

E("agg", "The fan-out trap",
  "For orders paid in two parts, join items <em>and</em> payments together and sum the payments. Compare that with the real amount paid.",
  """SELECT o.id,
       COUNT(DISTINCT i.line_no) AS item_lines,
       SUM(p.amount) AS naive_paid,
       (SELECT SUM(x.amount) FROM payments x WHERE x.order_id = o.id) AS real_paid
FROM orders o
JOIN order_items i ON i.order_id = o.id
JOIN payments p    ON p.order_id = o.id
WHERE o.id IN (SELECT order_id FROM payments
               GROUP BY order_id HAVING COUNT(*) > 1)
GROUP BY o.id
ORDER BY o.id
LIMIT 5""",
  note="Every payment row is repeated once per item line, so the sum is multiplied. Aggregate each child table on its own first (see the CTE section), then join.")

# ============================ 5. Subqueries ==================================
E("sub", "Correlated subquery",
  "How many products cost more than the average price of their own category?",
  """SELECT COUNT(*) AS products
FROM products p
WHERE p.price > (SELECT AVG(x.price)
                 FROM products x
                 WHERE x.category_id = p.category_id)""")

E("sub", "Derived table",
  "Average number of lines per order, by order status.",
  """SELECT o.status, ROUND(AVG(t.n_lines), 2) AS avg_lines
FROM orders o
JOIN (SELECT order_id, COUNT(*) AS n_lines
      FROM order_items
      GROUP BY order_id) t ON t.order_id = o.id
GROUP BY o.status
ORDER BY o.status""",
  note="Don't call the column <code>lines</code>: it is a reserved word in MySQL.")

E("sub", "Scalar subqueries in SELECT",
  "For customers 1 to 5: order count and date of their latest order.",
  """SELECT c.id, c.first_name,
       (SELECT COUNT(*) FROM orders o WHERE o.customer_id = c.id) AS orders,
       (SELECT MAX(o.ordered_at) FROM orders o WHERE o.customer_id = c.id) AS last_order
FROM customers c
ORDER BY c.id
LIMIT 5""")

E("sub", "First order per customer",
  "For customers 1 to 10, show each one's first order, using a correlated subquery.",
  """SELECT o.customer_id, o.id AS order_id, o.ordered_at
FROM orders o
WHERE o.customer_id <= 10
  AND o.ordered_at = (SELECT MIN(x.ordered_at)
                      FROM orders x
                      WHERE x.customer_id = o.customer_id)
ORDER BY o.customer_id""")

E("sub", "IN with a subquery",
  "How many employees manage at least one person in Sales (department 1)?",
  """SELECT COUNT(*) AS managers
FROM employees
WHERE id IN (SELECT manager_id FROM employees WHERE department_id = 1)""")

E("sub", "ALL",
  "How many products cost more than <em>every</em> product in the Fiction category?",
  """SELECT COUNT(*) AS products
FROM products
WHERE price > ALL (SELECT price FROM products
                   WHERE category_id = (SELECT id FROM categories
                                        WHERE name = 'Fiction'))""")

E("sub", "Churned customers",
  "How many customers ordered in 2024 but not in 2025?",
  """SELECT COUNT(*) AS churned
FROM customers c
WHERE EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id
              AND o.ordered_at >= '2024-01-01' AND o.ordered_at < '2025-01-01')
  AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id
              AND o.ordered_at >= '2025-01-01' AND o.ordered_at < '2026-01-01')""")

# ============================ 6. CTEs ========================================
E("cte", "Name a step",
  "Work out each non-cancelled order's total in a CTE, then show the order count and average order value per year.",
  f"""WITH order_totals AS (
  SELECT o.id, o.ordered_at, SUM({LINE}) AS total
  FROM orders o
  JOIN order_items i ON i.order_id = o.id
  WHERE o.status <> 'cancelled'
  GROUP BY o.id, o.ordered_at
)
SELECT EXTRACT(YEAR FROM ordered_at) AS yr,
       COUNT(*) AS orders,
       ROUND(AVG(total), 2) AS avg_order
FROM order_totals
GROUP BY EXTRACT(YEAR FROM ordered_at)
ORDER BY yr""")

E("cte", "Chain CTEs",
  "Put each customer who paid anything into a tier: gold (≥ 20,000 paid), silver (≥ 5,000) or bronze. Count customers per tier.",
  f"""WITH {SPEND},
tiers AS (
  SELECT customer_id,
         CASE WHEN paid >= 20000 THEN 'gold'
              WHEN paid >= 5000  THEN 'silver'
              ELSE 'bronze' END AS tier
  FROM spend
)
SELECT tier, COUNT(*) AS customers
FROM tiers
GROUP BY tier
ORDER BY customers""",
  note="Each CTE can read the ones above it, so a long query reads top to bottom like steps.")

E("cte", "Use one CTE twice",
  "Revenue per month of 2025, with each month as a percent of the best month.",
  f"""WITH {MONTHLY_2025}
SELECT mon,
       ROUND(revenue, 2) AS revenue,
       ROUND(100 * revenue / (SELECT MAX(revenue) FROM monthly), 1) AS pct_of_best
FROM monthly
ORDER BY mon""",
  show=12)

E("cte", "Fix the fan-out",
  "Find orders (not cancelled) where the amount paid is less than the amount due. Count them and sum what is owed, per status.",
  """WITH due AS (
  SELECT order_id,
         SUM(ROUND(quantity * unit_price * (1 - discount), 2)) AS due
  FROM order_items
  GROUP BY order_id
),
paid AS (
  SELECT order_id, SUM(amount) AS paid
  FROM payments
  GROUP BY order_id
)
SELECT o.status, COUNT(*) AS orders,
       SUM(d.due - COALESCE(p.paid, 0)) AS owed
FROM orders o
JOIN due d       ON d.order_id = o.id
LEFT JOIN paid p ON p.order_id = o.id
WHERE o.status <> 'cancelled'
  AND COALESCE(p.paid, 0) < d.due
GROUP BY o.status
ORDER BY o.status""",
  note="Each child table is summed to one row per order <em>before</em> the join, so nothing is counted twice.")

E("cte", "Top sales reps",
  "The three sales reps with the most revenue in 2025.",
  f"""WITH rep_sales AS (
  SELECT o.employee_id, SUM({LINE}) AS revenue
  FROM orders o
  JOIN order_items i ON i.order_id = o.id
  WHERE o.employee_id IS NOT NULL
    AND o.status <> 'cancelled'
    AND o.ordered_at >= '2025-01-01' AND o.ordered_at < '2026-01-01'
  GROUP BY o.employee_id
)
SELECT e.id, e.first_name, e.last_name, ROUND(r.revenue, 2) AS revenue
FROM rep_sales r
JOIN employees e ON e.id = r.employee_id
ORDER BY r.revenue DESC
LIMIT 3""")

E("cte", "Compare with your own average",
  "Customer 2964 has many orders. How many of their orders are bigger than their own average order?",
  f"""WITH t AS (
  SELECT o.id, SUM({LINE}) AS total
  FROM orders o
  JOIN order_items i ON i.order_id = o.id
  WHERE o.customer_id = 2964
  GROUP BY o.id
)
SELECT COUNT(*) AS above_avg,
       (SELECT COUNT(*) FROM t) AS orders
FROM t
WHERE total > (SELECT AVG(total) FROM t)""")

E("cte", "Repeat buyers by first-order month",
  "For customers whose first order was in 2025, group them by the month of that first order. How many came back for a second order?",
  """WITH firsts AS (
  SELECT customer_id, MIN(ordered_at) AS first_at, COUNT(*) AS n
  FROM orders
  GROUP BY customer_id
),
new_2025 AS (
  SELECT * FROM firsts
  WHERE first_at >= '2025-01-01' AND first_at < '2026-01-01'
)
SELECT EXTRACT(MONTH FROM first_at) AS first_month,
       COUNT(*) AS new_customers,
       SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS came_back
FROM new_2025
GROUP BY EXTRACT(MONTH FROM first_at)
ORDER BY first_month""",
  show=12)

E("cte", "CTE inside a subquery",
  "Some customers have more than one order on the same day. On how many (customer, day) pairs did that happen?",
  """SELECT COUNT(*) AS busy_days
FROM (
  WITH per_day AS (
    SELECT customer_id, CAST(ordered_at AS DATE) AS day, COUNT(*) AS n
    FROM orders
    GROUP BY customer_id, CAST(ordered_at AS DATE)
  )
  SELECT * FROM per_day WHERE n > 1
) x""",
  note="A <code>WITH</code> can open any <code>SELECT</code>, including one inside a subquery. Most people put it at the top; it's good to know you can do this.")

# ============================ 7. Recursive CTEs ==============================
E("rec", "Count to ten",
  "Use a recursive CTE to make the numbers 1 to 10, and add them up.",
  """WITH RECURSIVE n (i) AS (
  SELECT 1
  UNION ALL
  SELECT i + 1 FROM n WHERE i < 10
)
SELECT SUM(i) AS total FROM n""",
  note="Anchor (<code>SELECT 1</code>) runs once. The recursive part runs on the rows from the last step until it returns no rows; the <code>WHERE</code> is what stops it.")

E("rec", "Fibonacci",
  "List the first 15 Fibonacci numbers.",
  """WITH RECURSIVE fib (n, a, b) AS (
  SELECT 1, 0, 1
  UNION ALL
  SELECT n + 1, b, a + b FROM fib WHERE n < 15
)
SELECT n, a AS fib FROM fib ORDER BY n""",
  show=15)

E("rec", "A calendar with no gaps",
  "Daily page views from 1 to 14 March 2025. Every day must appear, even with 0 views.",
  pg="""WITH RECURSIVE days (day) AS (
  SELECT DATE '2025-03-01'
  UNION ALL
  SELECT day + 1 FROM days WHERE day < DATE '2025-03-14'
)
SELECT d.day, COUNT(v.id) AS views
FROM days d
LEFT JOIN page_views v
  ON v.viewed_at >= d.day AND v.viewed_at < d.day + 1
GROUP BY d.day
ORDER BY d.day""",
  my="""WITH RECURSIVE days (day) AS (
  SELECT DATE '2025-03-01'
  UNION ALL
  SELECT day + INTERVAL 1 DAY FROM days WHERE day < DATE '2025-03-14'
)
SELECT d.day, COUNT(v.id) AS views
FROM days d
LEFT JOIN page_views v
  ON v.viewed_at >= d.day AND v.viewed_at < d.day + INTERVAL 1 DAY
GROUP BY d.day
ORDER BY d.day""",
  show=14,
  note="In Postgres you'd normally use <code>generate_series</code> (see the Postgres section).")

E("rec", "Everyone under a manager",
  "Find everyone who reports to employee 2, at any level. Count them by depth (employee 2 is depth 0).",
  """WITH RECURSIVE team AS (
  SELECT id, 0 AS depth FROM employees WHERE id = 2
  UNION ALL
  SELECT e.id, t.depth + 1
  FROM employees e
  JOIN team t ON e.manager_id = t.id
)
SELECT depth, COUNT(*) AS people
FROM team
GROUP BY depth
ORDER BY depth""")

E("rec", "Why does this fail?",
  "This query should build the chain of command from employee 250 up to the CEO. It fails on both engines, with different errors. Read them.",
  """WITH RECURSIVE up AS (
  SELECT id, manager_id, first_name AS chain
  FROM employees WHERE id = 250
  UNION ALL
  SELECT m.id, m.manager_id, CONCAT(up.chain, ' > ', m.first_name)
  FROM employees m
  JOIN up ON m.id = up.manager_id
)
SELECT chain FROM up WHERE manager_id IS NULL""",
  error=True,
  note="The anchor sets each column's type. Postgres wants the recursive part to have exactly the same type: <code>varchar(50)</code> is not the same as plain <code>varchar</code>. MySQL keeps the anchor's width (50 characters), so the longer string doesn't fit. The next exercise fixes it.")

E("rec", "Chain of command",
  "Fix the last query: show the chain from employee 250 up to the CEO as one string.",
  pg="""WITH RECURSIVE up AS (
  SELECT id, manager_id, CAST(first_name AS TEXT) AS chain
  FROM employees WHERE id = 250
  UNION ALL
  SELECT m.id, m.manager_id, up.chain || ' > ' || m.first_name
  FROM employees m
  JOIN up ON m.id = up.manager_id
)
SELECT chain FROM up WHERE manager_id IS NULL""",
  my="""WITH RECURSIVE up AS (
  SELECT id, manager_id, CAST(first_name AS CHAR(1000)) AS chain
  FROM employees WHERE id = 250
  UNION ALL
  SELECT m.id, m.manager_id, CONCAT(up.chain, ' > ', m.first_name)
  FROM employees m
  JOIN up ON m.id = up.manager_id
)
SELECT chain FROM up WHERE manager_id IS NULL""",
  hint="Cast the anchor column: to <code>TEXT</code> in Postgres, to <code>CHAR(1000)</code> in MySQL (MySQL can't cast to <code>VARCHAR</code>).")

E("rec", "Org chart, depth first",
  "Draw the team under employee 21 as an indented list, each person right under their manager.",
  pg="""WITH RECURSIVE tree AS (
  SELECT id, first_name, 0 AS depth,
         LPAD(CAST(id AS TEXT), 4, '0') AS sort_path
  FROM employees WHERE id = 21
  UNION ALL
  SELECT e.id, e.first_name, t.depth + 1,
         t.sort_path || '/' || LPAD(CAST(e.id AS TEXT), 4, '0')
  FROM employees e
  JOIN tree t ON e.manager_id = t.id
)
SELECT CONCAT(REPEAT('    ', depth), first_name) AS org_chart, depth
FROM tree
ORDER BY sort_path""",
  my="""WITH RECURSIVE tree AS (
  SELECT id, first_name, 0 AS depth,
         CAST(LPAD(id, 4, '0') AS CHAR(500)) AS sort_path
  FROM employees WHERE id = 21
  UNION ALL
  SELECT e.id, e.first_name, t.depth + 1,
         CONCAT(t.sort_path, '/', LPAD(e.id, 4, '0'))
  FROM employees e
  JOIN tree t ON e.manager_id = t.id
)
SELECT CONCAT(REPEAT('    ', depth), first_name) AS org_chart, depth
FROM tree
ORDER BY sort_path""",
  note="The padded id path sorts each person right after their manager. Without padding, <code>'10'</code> would sort before <code>'9'</code>.")

E("rec", "Headcount of each branch",
  "For each direct report of the CEO, how many people are in their branch, themselves included?",
  """WITH RECURSIVE t AS (
  SELECT id, id AS root FROM employees WHERE manager_id = 1
  UNION ALL
  SELECT e.id, t.root
  FROM employees e
  JOIN t ON e.manager_id = t.id
)
SELECT t.root, r.first_name, r.last_name, COUNT(*) AS headcount
FROM t
JOIN employees r ON r.id = t.root
GROUP BY t.root, r.first_name, r.last_name
ORDER BY headcount DESC""",
  note="Carry the starting id (<code>root</code>) down through every step. That's how you group a whole subtree.")

E("rec", "Category paths",
  "Show the full path of every leaf category, like <code>Electronics &gt; Computers &gt; Laptops</code>.",
  pg="""WITH RECURSIVE tree AS (
  SELECT id, CAST(name AS TEXT) AS path
  FROM categories WHERE parent_id IS NULL
  UNION ALL
  SELECT c.id, t.path || ' > ' || c.name
  FROM categories c
  JOIN tree t ON c.parent_id = t.id
)
SELECT path
FROM tree
WHERE id NOT IN (SELECT parent_id FROM categories
                 WHERE parent_id IS NOT NULL)
ORDER BY path""",
  my="""WITH RECURSIVE tree AS (
  SELECT id, CAST(name AS CHAR(500)) AS path
  FROM categories WHERE parent_id IS NULL
  UNION ALL
  SELECT c.id, CONCAT(t.path, ' > ', c.name)
  FROM categories c
  JOIN tree t ON c.parent_id = t.id
)
SELECT path
FROM tree
WHERE id NOT IN (SELECT parent_id FROM categories
                 WHERE parent_id IS NOT NULL)
ORDER BY path""",
  show=25,
  note="See the <code>IS NOT NULL</code> in the subquery: it's what keeps <code>NOT IN</code> safe.")

E("rec", "Roll revenue up a tree",
  "Revenue (not cancelled) for each top-level category, counting every product in any category below it.",
  f"""WITH RECURSIVE tree AS (
  SELECT id, name AS root FROM categories WHERE parent_id IS NULL
  UNION ALL
  SELECT c.id, t.root
  FROM categories c
  JOIN tree t ON c.parent_id = t.id
)
SELECT t.root, ROUND(SUM({LINE}), 2) AS revenue
FROM tree t
JOIN products p    ON p.category_id = t.id
JOIN order_items i ON i.product_id = p.id
JOIN orders o      ON o.id = i.order_id
WHERE o.status <> 'cancelled'
GROUP BY t.root
ORDER BY revenue DESC""")

E("rec", "Bought from every department",
  "How many customers have bought something from all six top-level categories?",
  """WITH RECURSIVE tree AS (
  SELECT id, id AS root FROM categories WHERE parent_id IS NULL
  UNION ALL
  SELECT c.id, t.root
  FROM categories c
  JOIN tree t ON c.parent_id = t.id
)
SELECT COUNT(*) AS customers
FROM (
  SELECT o.customer_id
  FROM orders o
  JOIN order_items i ON i.order_id = o.id
  JOIN products p    ON p.id = i.product_id
  JOIN tree t        ON t.id = p.category_id
  GROUP BY o.customer_id
  HAVING COUNT(DISTINCT t.root) =
         (SELECT COUNT(*) FROM categories WHERE parent_id IS NULL)
) x""",
  note="This is \"relational division\": find the rows linked to <em>every</em> item of a set. Count the distinct matches and compare with the size of the set.")

E("rec", "Referral chain lengths",
  "Customers can be referred by an earlier customer. Starting at customers nobody referred (length 1), how many customers sit at each chain length?",
  """WITH RECURSIVE chain AS (
  SELECT id, 1 AS len FROM customers WHERE referred_by IS NULL
  UNION ALL
  SELECT c.id, ch.len + 1
  FROM customers c
  JOIN chain ch ON c.referred_by = ch.id
)
SELECT len AS chain_length, COUNT(*) AS customers
FROM chain
GROUP BY len
ORDER BY len""",
  show=15)

E("rec", "Biggest referral trees",
  "Which five customers started the biggest referral trees? Count everyone below them, at any depth.",
  """WITH RECURSIVE chain AS (
  SELECT id, id AS root FROM customers WHERE referred_by IS NULL
  UNION ALL
  SELECT c.id, ch.root
  FROM customers c
  JOIN chain ch ON c.referred_by = ch.id
)
SELECT root, COUNT(*) - 1 AS referred_total
FROM chain
GROUP BY root
ORDER BY referred_total DESC, root
LIMIT 5""")

E("rec", "Where can you fly? (UNION stops cycles)",
  "How many airports can you reach from MNL, MNL included? The flight graph has loops.",
  """WITH RECURSIVE reach (airport) AS (
  SELECT CAST('MNL' AS CHAR(3))
  UNION
  SELECT f.destination
  FROM reach r
  JOIN flights f ON f.origin = r.airport
)
SELECT COUNT(*) AS reachable FROM reach""",
  note="With <code>UNION</code> (not <code>UNION ALL</code>), a row already found is thrown away, so the loop ends once no new airports turn up. With <code>UNION ALL</code> this query would never stop.")

E("rec", "Fewest flights to each airport",
  "From MNL, what is the fewest number of flights to reach each other airport? Stop at 6 flights.",
  """WITH RECURSIVE reach AS (
  SELECT destination AS airport, 1 AS legs
  FROM flights WHERE origin = 'MNL'
  UNION ALL
  SELECT f.destination, r.legs + 1
  FROM reach r
  JOIN flights f ON f.origin = r.airport
  WHERE r.legs < 6
)
SELECT airport, MIN(legs) AS fewest_legs
FROM reach
WHERE airport <> 'MNL'
GROUP BY airport
ORDER BY fewest_legs, airport""",
  show=20,
  note="The <code>legs &lt; 6</code> limit is what stops the loop. Without it, paths can go around a cycle forever.")

E("rec", "Cheapest routes, no airport twice",
  "List the five cheapest routes from MNL to JFK with at most 5 flights, never visiting an airport twice.",
  pg="""WITH RECURSIVE trip AS (
  SELECT destination AS airport,
         CAST(origin || '-' || destination AS TEXT) AS route,
         1 AS legs, CAST(price AS NUMERIC) AS cost
  FROM flights WHERE origin = 'MNL'
  UNION ALL
  SELECT f.destination, t.route || '-' || f.destination,
         t.legs + 1, t.cost + f.price
  FROM trip t
  JOIN flights f ON f.origin = t.airport
  WHERE t.legs < 5
    AND t.airport <> 'JFK'
    AND POSITION(f.destination IN t.route) = 0
)
SELECT route, legs, cost
FROM trip
WHERE airport = 'JFK'
ORDER BY cost, route
LIMIT 5""",
  my="""WITH RECURSIVE trip AS (
  SELECT destination AS airport,
         CAST(CONCAT(origin, '-', destination) AS CHAR(100)) AS route,
         1 AS legs, price AS cost
  FROM flights WHERE origin = 'MNL'
  UNION ALL
  SELECT f.destination, CONCAT(t.route, '-', f.destination),
         t.legs + 1, t.cost + f.price
  FROM trip t
  JOIN flights f ON f.origin = t.airport
  WHERE t.legs < 5
    AND t.airport <> 'JFK'
    AND POSITION(f.destination IN t.route) = 0
)
SELECT route, legs, cost
FROM trip
WHERE airport = 'JFK'
ORDER BY cost, route
LIMIT 5""",
  note="The path string is the cycle check: skip a flight if its destination is already in the route. Postgres also needs <code>CAST(price AS NUMERIC)</code>, because <code>numeric(10,2)</code> in the anchor and plain <code>numeric</code> in the recursive part count as different types.")

# ============================ 8. Window functions ============================
E("win", "ROW_NUMBER, RANK, DENSE_RANK",
  "Rank Swedish (<code>SE</code>) customers by number of orders in 2025 with all three ranking functions. Show the top 10.",
  """WITH c AS (
  SELECT o.customer_id, COUNT(*) AS orders
  FROM orders o
  JOIN customers cu ON cu.id = o.customer_id
  WHERE cu.country = 'SE' AND o.ordered_at >= '2025-01-01'
  GROUP BY o.customer_id
)
SELECT customer_id, orders,
       ROW_NUMBER() OVER (ORDER BY orders DESC, customer_id) AS row_num,
       RANK()       OVER (ORDER BY orders DESC) AS rnk,
       DENSE_RANK() OVER (ORDER BY orders DESC) AS dense
FROM c
ORDER BY row_num
LIMIT 10""",
  note="Ties share a <code>RANK</code> and the next rank is skipped. <code>DENSE_RANK</code> doesn't skip. Don't name the column <code>rank</code>: it's reserved in MySQL 8.")

E("win", "Best product in each category",
  "The most expensive product in each category (ties broken by id).",
  """SELECT category, name, price
FROM (
  SELECT c.name AS category, p.name, p.price,
         ROW_NUMBER() OVER (PARTITION BY p.category_id
                            ORDER BY p.price DESC, p.id) AS rn
  FROM products p
  JOIN categories c ON c.id = p.category_id
) x
WHERE rn = 1
ORDER BY category""",
  note="You can't use a window function in <code>WHERE</code>, because windows are worked out after <code>WHERE</code>. Wrap it in a subquery or CTE.")

E("win", "Top 3 per group",
  "The top three customers by amount paid in Japan and in the Philippines.",
  """WITH spend AS (
  SELECT c.country, c.id, c.first_name, c.last_name, SUM(p.amount) AS paid
  FROM customers c
  JOIN orders o   ON o.customer_id = c.id
  JOIN payments p ON p.order_id = o.id
  WHERE c.country IN ('PH', 'JP')
  GROUP BY c.country, c.id, c.first_name, c.last_name
),
ranked AS (
  SELECT s.*, ROW_NUMBER() OVER (PARTITION BY country
                                 ORDER BY paid DESC, id) AS rn
  FROM spend s
)
SELECT country, rn, id, first_name, last_name, paid
FROM ranked
WHERE rn <= 3
ORDER BY country, rn""")

E("win", "LAG: time between orders",
  "For customer 2847's first 8 orders, show how many days passed since their previous order.",
  pg="""SELECT id, ordered_at,
       CAST(ordered_at AS DATE)
       - CAST(LAG(ordered_at) OVER (ORDER BY ordered_at, id) AS DATE)
         AS days_since_prev
FROM orders
WHERE customer_id = 2847
ORDER BY ordered_at, id
LIMIT 8""",
  my="""SELECT id, ordered_at,
       DATEDIFF(ordered_at,
                LAG(ordered_at) OVER (ORDER BY ordered_at, id))
         AS days_since_prev
FROM orders
WHERE customer_id = 2847
ORDER BY ordered_at, id
LIMIT 8""")

E("win", "Running total",
  "Monthly revenue in 2025 and the running total for the year.",
  f"""WITH {MONTHLY_2025}
SELECT mon,
       ROUND(revenue, 2) AS revenue,
       ROUND(SUM(revenue) OVER (ORDER BY mon), 2) AS running_total
FROM monthly
ORDER BY mon""",
  show=12)

E("win", "Moving average",
  "Monthly revenue in 2025 with a 3-month moving average (this month and the two before it).",
  f"""WITH {MONTHLY_2025}
SELECT mon,
       ROUND(revenue, 2) AS revenue,
       ROUND(AVG(revenue) OVER (ORDER BY mon
             ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS moving_avg_3
FROM monthly
ORDER BY mon""",
  show=12)

E("win", "Month-over-month growth",
  "Growth in percent from each month of 2025 to the next.",
  f"""WITH {MONTHLY_2025}
SELECT mon,
       ROUND(revenue, 2) AS revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (ORDER BY mon))
             / LAG(revenue) OVER (ORDER BY mon), 1) AS growth_pct
FROM monthly
ORDER BY mon""",
  show=12)

E("win", "ROWS vs RANGE",
  "For customer 2964, count orders so far by day, once with a <code>ROWS</code> frame and once with the default (<code>RANGE</code>). Look at days with two orders.",
  """SELECT CAST(ordered_at AS DATE) AS day, id,
       COUNT(*) OVER (ORDER BY CAST(ordered_at AS DATE), id
                      ROWS UNBOUNDED PRECEDING) AS rows_count,
       COUNT(*) OVER (ORDER BY CAST(ordered_at AS DATE)) AS range_count
FROM orders
WHERE customer_id = 2964
ORDER BY day, id
LIMIT 8""",
  note="With <code>ORDER BY</code> and no frame, the default is <code>RANGE UNBOUNDED PRECEDING</code>, which takes in every row tied with the current one. <code>ROWS</code> stops at the current row.")

E("win", "Percent of total with a window",
  "Orders per status and the percent of all orders, using a window instead of a subquery.",
  """SELECT status, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
FROM orders
GROUP BY status
ORDER BY orders DESC""",
  note="<code>SUM(COUNT(*)) OVER ()</code>: the window runs after grouping, so it can sum the group counts.")

E("win", "Quartiles with NTILE",
  "Split paying customers into 4 equal groups by amount paid. Show each group's size and range.",
  f"""WITH {SPEND},
q AS (
  SELECT paid, NTILE(4) OVER (ORDER BY paid, customer_id) AS quartile
  FROM spend
)
SELECT quartile, COUNT(*) AS customers,
       MIN(paid) AS min_paid, MAX(paid) AS max_paid
FROM q
GROUP BY quartile
ORDER BY quartile""")

E("win", "The LAST_VALUE trap",
  "In Legal (department 8), next to each person, show the name of the most recent hire. Do it with the default frame and with a full frame.",
  """SELECT first_name, hired_on,
       LAST_VALUE(first_name) OVER (ORDER BY hired_on, id) AS default_frame,
       LAST_VALUE(first_name) OVER (ORDER BY hired_on, id
         ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS full_frame
FROM employees
WHERE department_id = 8
ORDER BY hired_on, id
LIMIT 6""",
  note="The default frame ends at the current row, so <code>LAST_VALUE</code> just returns the current row.")

E("win", "Named windows",
  "For each department: the first and the latest person hired. Use a <code>WINDOW</code> clause to write the window once.",
  """SELECT DISTINCT d.name AS department,
       FIRST_VALUE(CONCAT(e.first_name, ' ', e.last_name)) OVER w AS first_hire,
       LAST_VALUE(CONCAT(e.first_name, ' ', e.last_name))  OVER w AS latest_hire
FROM employees e
JOIN departments d ON d.id = e.department_id
WINDOW w AS (PARTITION BY d.name ORDER BY e.hired_on, e.id
             ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
ORDER BY department""")

E("win", "Second-highest salary",
  "The second-highest salary in each department.",
  """SELECT DISTINCT department, salary
FROM (
  SELECT d.name AS department, e.salary,
         DENSE_RANK() OVER (PARTITION BY d.id ORDER BY e.salary DESC) AS dr
  FROM employees e
  JOIN departments d ON d.id = e.department_id
) x
WHERE dr = 2
ORDER BY department""")

E("win", "WHERE runs before the window",
  "Show employees 2 to 7 with their salary and their department's average salary. The average must cover the <em>whole</em> department.",
  """SELECT *
FROM (
  SELECT id, first_name, department_id, salary,
         ROUND(AVG(salary) OVER (PARTITION BY department_id), 2) AS dept_avg
  FROM employees
) x
WHERE id BETWEEN 2 AND 7
ORDER BY id""",
  note="Put <code>WHERE id BETWEEN 2 AND 7</code> in the inner query and the average would cover only those six people.")

# ============================ 9. Patterns ====================================
E("patterns", "Find duplicates",
  "Find emails used by more than one customer, ignoring case. Show the five with the most copies and the lowest id to keep.",
  """SELECT LOWER(email) AS email, COUNT(*) AS copies, MIN(id) AS keep_id
FROM customers
WHERE email IS NOT NULL
GROUP BY LOWER(email)
HAVING COUNT(*) > 1
ORDER BY copies DESC, email
LIMIT 5""")

E("patterns", "Rows to delete when deduping",
  "If you keep only the lowest id per email (ignoring case), how many rows would you delete?",
  """SELECT COUNT(*) AS to_delete
FROM (
  SELECT id, ROW_NUMBER() OVER (PARTITION BY LOWER(email) ORDER BY id) AS rn
  FROM customers
  WHERE email IS NOT NULL
) x
WHERE rn > 1""")

E("patterns", "Latest row per group",
  "For customers 1 to 8, show only their most recent order.",
  """SELECT customer_id, id AS order_id, ordered_at, status
FROM (
  SELECT o.*, ROW_NUMBER() OVER (PARTITION BY customer_id
                                 ORDER BY ordered_at DESC, id DESC) AS rn
  FROM orders o
  WHERE customer_id <= 8
) x
WHERE rn = 1
ORDER BY customer_id""")

E("patterns", "Gaps and islands: streaks",
  "Which five customers ordered in the most consecutive months in a row?",
  """WITH m AS (
  SELECT DISTINCT customer_id,
         EXTRACT(YEAR FROM ordered_at) * 12 + EXTRACT(MONTH FROM ordered_at) AS mi
  FROM orders
),
g AS (
  SELECT customer_id, mi,
         mi - ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY mi) AS grp
  FROM m
),
s AS (
  SELECT customer_id, grp, COUNT(*) AS streak
  FROM g
  GROUP BY customer_id, grp
)
SELECT customer_id, MAX(streak) AS longest_streak_months
FROM s
GROUP BY customer_id
ORDER BY longest_streak_months DESC, customer_id
LIMIT 5""",
  note="Within a run of consecutive months, the month number and the row number both go up by 1, so their difference stays the same. That difference names the island.")

E("patterns", "Gaps: the longest quiet spells",
  "In 2025, what were the five longest stretches of days with no orders from Swedish (<code>SE</code>) customers?",
  pg="""WITH d AS (
  SELECT DISTINCT CAST(o.ordered_at AS DATE) AS day
  FROM orders o
  JOIN customers c ON c.id = o.customer_id
  WHERE c.country = 'SE'
    AND o.ordered_at >= '2025-01-01' AND o.ordered_at < '2026-01-01'
),
n AS (
  SELECT day, LEAD(day) OVER (ORDER BY day) AS next_day FROM d
)
SELECT day AS last_order_day, next_day, next_day - day - 1 AS empty_days
FROM n
WHERE next_day - day > 1
ORDER BY empty_days DESC, day
LIMIT 5""",
  my="""WITH d AS (
  SELECT DISTINCT CAST(o.ordered_at AS DATE) AS day
  FROM orders o
  JOIN customers c ON c.id = o.customer_id
  WHERE c.country = 'SE'
    AND o.ordered_at >= '2025-01-01' AND o.ordered_at < '2026-01-01'
),
n AS (
  SELECT day, LEAD(day) OVER (ORDER BY day) AS next_day FROM d
)
SELECT day AS last_order_day, next_day, DATEDIFF(next_day, day) - 1 AS empty_days
FROM n
WHERE DATEDIFF(next_day, day) > 1
ORDER BY empty_days DESC, day
LIMIT 5""")

E("patterns", "Sessions from clicks",
  "A new session starts when a customer has been idle for more than 30 minutes. How many sessions are there, and how many views per session on average?",
  pg="""WITH v AS (
  SELECT CASE
           WHEN viewed_at - LAG(viewed_at) OVER w <= INTERVAL '30 minutes'
           THEN 0 ELSE 1
         END AS new_session
  FROM page_views
  WINDOW w AS (PARTITION BY customer_id ORDER BY viewed_at, id)
)
SELECT SUM(new_session) AS sessions, COUNT(*) AS views,
       ROUND(1.0 * COUNT(*) / SUM(new_session), 2) AS views_per_session
FROM v""",
  my="""WITH v AS (
  SELECT CASE
           WHEN TIMESTAMPDIFF(SECOND, LAG(viewed_at) OVER w, viewed_at) <= 1800
           THEN 0 ELSE 1
         END AS new_session
  FROM page_views
  WINDOW w AS (PARTITION BY customer_id ORDER BY viewed_at, id)
)
SELECT SUM(new_session) AS sessions, COUNT(*) AS views,
       ROUND(1.0 * COUNT(*) / SUM(new_session), 2) AS views_per_session
FROM v""",
  note="The first view has no <code>LAG</code>, so the test is unknown and the <code>ELSE 1</code> starts a session. That's the NULL rule working for you.")

E("patterns", "Number the sessions",
  "List customer 57's sessions: number, start, end, and number of views.",
  pg="""WITH v AS (
  SELECT viewed_at,
         CASE WHEN viewed_at - LAG(viewed_at) OVER (ORDER BY viewed_at, id)
                   <= INTERVAL '30 minutes' THEN 0 ELSE 1 END AS new_session,
         id
  FROM page_views
  WHERE customer_id = 57
),
s AS (
  SELECT viewed_at,
         SUM(new_session) OVER (ORDER BY viewed_at, id
                                ROWS UNBOUNDED PRECEDING) AS session_no
  FROM v
)
SELECT session_no, MIN(viewed_at) AS started, MAX(viewed_at) AS ended,
       COUNT(*) AS views
FROM s
GROUP BY session_no
ORDER BY session_no""",
  my="""WITH v AS (
  SELECT viewed_at,
         CASE WHEN TIMESTAMPDIFF(SECOND,
                     LAG(viewed_at) OVER (ORDER BY viewed_at, id), viewed_at)
                   <= 1800 THEN 0 ELSE 1 END AS new_session,
         id
  FROM page_views
  WHERE customer_id = 57
),
s AS (
  SELECT viewed_at,
         SUM(new_session) OVER (ORDER BY viewed_at, id
                                ROWS UNBOUNDED PRECEDING) AS session_no
  FROM v
)
SELECT session_no, MIN(viewed_at) AS started, MAX(viewed_at) AS ended,
       COUNT(*) AS views
FROM s
GROUP BY session_no
ORDER BY session_no""",
  show=12,
  note="A running sum of the \"new session\" flags gives each session its number.")

E("patterns", "A simple funnel",
  "How many customers viewed any page, the cart, and the checkout?",
  """SELECT COUNT(DISTINCT customer_id) AS any_view,
       COUNT(DISTINCT CASE WHEN url = '/cart' THEN customer_id END) AS saw_cart,
       COUNT(DISTINCT CASE WHEN url = '/checkout' THEN customer_id END) AS saw_checkout
FROM page_views""")

E("patterns", "Cohorts",
  "Group customers by sign-up year. What share ordered within 30 days of signing up?",
  pg="""SELECT cohort, COUNT(*) AS customers, SUM(quick) AS ordered_30d,
       ROUND(100.0 * SUM(quick) / COUNT(*), 1) AS pct
FROM (
  SELECT EXTRACT(YEAR FROM c.signed_up_at) AS cohort,
         CASE WHEN EXISTS (
           SELECT 1 FROM orders o
           WHERE o.customer_id = c.id
             AND o.ordered_at < c.signed_up_at + INTERVAL '30 days'
         ) THEN 1 ELSE 0 END AS quick
  FROM customers c
) x
GROUP BY cohort
ORDER BY cohort""",
  my="""SELECT cohort, COUNT(*) AS customers, SUM(quick) AS ordered_30d,
       ROUND(100.0 * SUM(quick) / COUNT(*), 1) AS pct
FROM (
  SELECT EXTRACT(YEAR FROM c.signed_up_at) AS cohort,
         CASE WHEN EXISTS (
           SELECT 1 FROM orders o
           WHERE o.customer_id = c.id
             AND o.ordered_at < c.signed_up_at + INTERVAL 30 DAY
         ) THEN 1 ELSE 0 END AS quick
  FROM customers c
) x
GROUP BY cohort
ORDER BY cohort""")

E("patterns", "Pivot rows into columns",
  "Amount paid per year (rows) by payment method (columns), plus a total.",
  """SELECT EXTRACT(YEAR FROM paid_at) AS yr,
       SUM(CASE WHEN method = 'card'          THEN amount ELSE 0 END) AS card,
       SUM(CASE WHEN method = 'paypal'        THEN amount ELSE 0 END) AS paypal,
       SUM(CASE WHEN method = 'bank_transfer' THEN amount ELSE 0 END) AS bank,
       SUM(CASE WHEN method = 'gift_card'     THEN amount ELSE 0 END) AS gift_card,
       SUM(amount) AS total
FROM payments
GROUP BY EXTRACT(YEAR FROM paid_at)
ORDER BY yr""",
  note="Payments run into January 2026 because some 2025 orders were paid a day or two later.")

E("patterns", "Median without a median function",
  "What is the median amount paid per order? Use only window functions.",
  """WITH t AS (
  SELECT order_id, SUM(amount) AS total FROM payments GROUP BY order_id
),
r AS (
  SELECT total,
         ROW_NUMBER() OVER (ORDER BY total, order_id) AS rn,
         COUNT(*) OVER () AS n
  FROM t
)
SELECT ROUND(AVG(total), 2) AS median
FROM r
WHERE rn IN (FLOOR((n + 1) / 2.0), CEIL((n + 1) / 2.0))""",
  note="Divide by <code>2.0</code>, not <code>2</code>. In Postgres, integer / integer drops the fraction, so <code>CEIL</code> would get the wrong value when n is even.")

E("patterns", "All-or-nothing",
  "How many customers had every one of their orders delivered?",
  """SELECT COUNT(*) AS customers
FROM (
  SELECT customer_id
  FROM orders
  GROUP BY customer_id
  HAVING SUM(CASE WHEN status <> 'delivered' THEN 1 ELSE 0 END) = 0
) x""")

E("patterns", "Bought together",
  "Which five pairs of products show up in the same order most often?",
  """SELECT a.product_id AS product_a, b.product_id AS product_b,
       COUNT(*) AS together
FROM order_items a
JOIN order_items b
  ON b.order_id = a.order_id
 AND b.product_id > a.product_id
GROUP BY a.product_id, b.product_id
ORDER BY together DESC, product_a, product_b
LIMIT 5""",
  note="<code>b.product_id &gt; a.product_id</code> counts each pair once and skips pairing a product with itself.")

# ============================ 10. Set operations =============================
E("sets", "UNION vs UNION ALL",
  "Stack the customer countries on top of themselves with <code>UNION ALL</code> and with <code>UNION</code>. Count the rows.",
  """SELECT
  (SELECT COUNT(*) FROM (SELECT country FROM customers
                         UNION ALL
                         SELECT country FROM customers) a) AS union_all,
  (SELECT COUNT(*) FROM (SELECT country FROM customers
                         UNION
                         SELECT country FROM customers) b) AS union_distinct""",
  note="<code>UNION</code> removes duplicates, and that needs a sort or a hash. Use <code>UNION ALL</code> unless you need the duplicates gone.")

E("sets", "INTERSECT",
  "Which cities have both a department and at least one customer?",
  """SELECT city FROM departments
INTERSECT
SELECT city FROM customers
ORDER BY city""",
  note="MySQL has <code>INTERSECT</code> and <code>EXCEPT</code> from 8.0.31.")

E("sets", "EXCEPT",
  "How many customers who signed up in 2024 have never ordered?",
  """SELECT COUNT(*) AS customers
FROM (
  SELECT id FROM customers
  WHERE signed_up_at >= '2024-01-01' AND signed_up_at < '2025-01-01'
  EXCEPT
  SELECT customer_id FROM orders
) x""",
  note="Oracle calls it <code>MINUS</code> (21c and later accept <code>EXCEPT</code> too).")

E("sets", "One timeline from two tables",
  "Show customer 44's first 10 events: orders and payments in one list, by time.",
  """SELECT 'order' AS kind, id AS ref, ordered_at AS at_time
FROM orders WHERE customer_id = 44
UNION ALL
SELECT 'payment', p.id, p.paid_at
FROM payments p
JOIN orders o ON o.id = p.order_id
WHERE o.customer_id = 44
ORDER BY at_time, kind
LIMIT 10""",
  note="Column names come from the first <code>SELECT</code>. The <code>ORDER BY</code> applies to the whole result.")

E("sets", "FULL OUTER JOIN (and how MySQL fakes it)",
  "From October 2024 on, show each month's order count and page view count. Keep a month if it has either one.",
  pg="""WITH o AS (
  SELECT EXTRACT(YEAR FROM ordered_at) * 100 + EXTRACT(MONTH FROM ordered_at) AS ym,
         COUNT(*) AS orders
  FROM orders WHERE ordered_at >= '2024-10-01'
  GROUP BY 1
),
v AS (
  SELECT EXTRACT(YEAR FROM viewed_at) * 100 + EXTRACT(MONTH FROM viewed_at) AS ym,
         COUNT(*) AS views
  FROM page_views WHERE viewed_at >= '2024-10-01'
  GROUP BY 1
)
SELECT COALESCE(o.ym, v.ym) AS ym, o.orders, v.views
FROM o
FULL JOIN v ON v.ym = o.ym
ORDER BY ym""",
  my="""WITH o AS (
  SELECT EXTRACT(YEAR FROM ordered_at) * 100 + EXTRACT(MONTH FROM ordered_at) AS ym,
         COUNT(*) AS orders
  FROM orders WHERE ordered_at >= '2024-10-01'
  GROUP BY 1
),
v AS (
  SELECT EXTRACT(YEAR FROM viewed_at) * 100 + EXTRACT(MONTH FROM viewed_at) AS ym,
         COUNT(*) AS views
  FROM page_views WHERE viewed_at >= '2024-10-01'
  GROUP BY 1
)
SELECT o.ym, o.orders, v.views
FROM o LEFT JOIN v ON v.ym = o.ym
UNION ALL
SELECT v.ym, NULL, v.views
FROM v LEFT JOIN o ON o.ym = v.ym
WHERE o.ym IS NULL
ORDER BY ym""",
  show=15,
  note="MySQL has no <code>FULL JOIN</code>. Take the <code>LEFT JOIN</code>, then add the right-side rows that found no match.")

# ============================ 11. Types, dates, strings ======================
E("types", "Integer division",
  "What is 7 / 2?",
  "SELECT 7 / 2 AS int_division, 7 / 2.0 AS decimal_division",
  differs=True,
  note="Postgres (and SQL Server) drop the fraction when both sides are integers. MySQL and Oracle return 3.5. Use <code>2.0</code> or a <code>CAST</code> when you want the fraction.")

E("types", "CONCAT with a NULL",
  "What does <code>CONCAT('a', NULL, 'b')</code> return? And <code>'a' || NULL</code> in Postgres?",
  pg="SELECT CONCAT('a', NULL, 'b') AS concat_result, 'a' || NULL AS pipes_result",
  my="SELECT CONCAT('a', NULL, 'b') AS concat_result, CONCAT_WS('', 'a', NULL, 'b') AS concat_ws_result",
  differs=True,
  note="Postgres <code>CONCAT</code> skips NULLs but <code>||</code> returns NULL. MySQL <code>CONCAT</code> returns NULL; <code>CONCAT_WS</code> skips NULLs. In MySQL, <code>||</code> means OR unless you turn on <code>PIPES_AS_CONCAT</code>.")

E("types", "Case-sensitive or not?",
  "Count customers whose last name equals <code>'SMITH'</code> in capitals.",
  "SELECT COUNT(*) AS smiths FROM customers WHERE last_name = 'SMITH'",
  differs=True,
  note="MySQL's default collation (<code>utf8mb4_0900_ai_ci</code>) ignores case and accents. Postgres compares exactly. In Postgres use <code>LOWER()</code> or <code>ILIKE</code>; in MySQL use <code>COLLATE utf8mb4_bin</code> for an exact match.")

E("types", "Orders by weekday",
  "Number of orders for each day of the week, Monday first.",
  pg="""SELECT EXTRACT(ISODOW FROM ordered_at) AS dow,
       TO_CHAR(ordered_at, 'Dy') AS day,
       COUNT(*) AS orders
FROM orders
GROUP BY 1, 2
ORDER BY 1""",
  my="""SELECT WEEKDAY(ordered_at) + 1 AS dow,
       DATE_FORMAT(ordered_at, '%a') AS day,
       COUNT(*) AS orders
FROM orders
GROUP BY 1, 2
ORDER BY 1""")

E("types", "Truncate to the month",
  "Orders per month for the first half of 2025, with the month as a date.",
  pg="""SELECT CAST(DATE_TRUNC('month', ordered_at) AS DATE) AS month,
       COUNT(*) AS orders
FROM orders
WHERE ordered_at >= '2025-01-01' AND ordered_at < '2025-07-01'
GROUP BY 1
ORDER BY 1""",
  my="""SELECT CAST(DATE_FORMAT(ordered_at, '%Y-%m-01') AS DATE) AS month,
       COUNT(*) AS orders
FROM orders
WHERE ordered_at >= '2025-01-01' AND ordered_at < '2025-07-01'
GROUP BY 1
ORDER BY 1""")

E("types", "Time between two timestamps",
  "The average time from order to shipping, in hours, per year.",
  pg="""SELECT EXTRACT(YEAR FROM ordered_at) AS yr,
       ROUND(AVG(EXTRACT(EPOCH FROM shipped_at - ordered_at) / 3600), 1)
         AS avg_hours_to_ship
FROM orders
WHERE shipped_at IS NOT NULL
GROUP BY 1
ORDER BY 1""",
  my="""SELECT EXTRACT(YEAR FROM ordered_at) AS yr,
       ROUND(AVG(TIMESTAMPDIFF(SECOND, ordered_at, shipped_at) / 3600), 1)
         AS avg_hours_to_ship
FROM orders
WHERE shipped_at IS NOT NULL
GROUP BY 1
ORDER BY 1""")

E("types", "Days between dates",
  "For customers 1 to 5, how many days from sign-up to 31 December 2025?",
  pg="""SELECT id, signed_up_at,
       DATE '2025-12-31' - CAST(signed_up_at AS DATE) AS days_as_customer
FROM customers
WHERE id <= 5
ORDER BY id""",
  my="""SELECT id, signed_up_at,
       DATEDIFF('2025-12-31', signed_up_at) AS days_as_customer
FROM customers
WHERE id <= 5
ORDER BY id""")

E("types", "Pull apart a string",
  "The five most common email domains.",
  """SELECT LOWER(SUBSTRING(email FROM POSITION('@' IN email) + 1)) AS domain,
       COUNT(*) AS customers
FROM customers
WHERE email IS NOT NULL
GROUP BY LOWER(SUBSTRING(email FROM POSITION('@' IN email) + 1))
ORDER BY customers DESC, domain
LIMIT 5""",
  note="<code>SUBSTRING(x FROM n)</code> and <code>POSITION(a IN b)</code> are standard and work on both. The shortcuts are <code>split_part(email, '@', 2)</code> in Postgres and <code>SUBSTRING_INDEX(email, '@', -1)</code> in MySQL.")

E("types", "String basics",
  "For customers 1 to 5: initials, last name in capitals, and length of the full name.",
  """SELECT id,
       CONCAT(LEFT(first_name, 1), LEFT(last_name, 1)) AS initials,
       UPPER(last_name) AS last_upper,
       CHAR_LENGTH(CONCAT(first_name, ' ', last_name)) AS name_length
FROM customers
WHERE id <= 5
ORDER BY id""",
  note="Use <code>CHAR_LENGTH</code>, not <code>LENGTH</code>: in MySQL, <code>LENGTH</code> counts bytes, so accented letters count twice.")

# ============================ 12. Speed ======================================
E("perf", "Keyset pagination",
  "Show 5 orders after the last one you saw, at ordered_at = 2025-06-01 00:00:00 and id = 0, in time order.",
  """SELECT id, ordered_at
FROM orders
WHERE (ordered_at, id) > ('2025-06-01 00:00:00', 0)
ORDER BY ordered_at, id
LIMIT 5""",
  note="<code>OFFSET 100000</code> still reads and throws away 100,000 rows. A keyset jumps straight there through an index on <code>(ordered_at, id)</code>.")

E("perf", "A plan without an index",
  "Show the plan for finding customer 2964's orders. (Postgres; <code>COSTS OFF</code> hides the numbers.)",
  "EXPLAIN (COSTS OFF) SELECT * FROM orders WHERE customer_id = 2964",
  only="pg",
  note="Postgres does not index foreign key columns for you, so it reads the whole table.")

E("perf", "The same plan with an index",
  "Create an index on <code>orders(customer_id)</code> and look at the plan again.",
  "EXPLAIN (COSTS OFF) SELECT * FROM orders WHERE customer_id = 2964",
  only="pg",
  setup=["CREATE INDEX orders_customer_idx ON orders (customer_id)"],
  note="The checker runs <code>CREATE INDEX</code> and rolls it back afterwards. To keep the index, run it yourself (<code>DROP INDEX orders_customer_idx</code> to undo).")

E("perf", "A function on the column kills the index",
  "With an index on <code>ordered_at</code>, look at the plan for counting March 2025 orders with <code>EXTRACT</code> on the column.",
  """EXPLAIN (COSTS OFF)
SELECT COUNT(*) FROM orders
WHERE EXTRACT(YEAR FROM ordered_at) = 2025
  AND EXTRACT(MONTH FROM ordered_at) = 3""",
  only="pg",
  setup=["CREATE INDEX orders_ordered_at_idx ON orders (ordered_at)"])

E("perf", "A range uses the index",
  "Same question written as a range on the bare column.",
  """EXPLAIN (COSTS OFF)
SELECT COUNT(*) FROM orders
WHERE ordered_at >= '2025-03-01' AND ordered_at < '2025-04-01'""",
  only="pg",
  setup=["CREATE INDEX orders_ordered_at_idx ON orders (ordered_at)"],
  note="Keep the column bare on one side of the comparison (\"sargable\"). Otherwise, build an index on the expression itself. For a range covering a big part of the table (say a whole year, about a quarter of the rows), a full scan is cheaper, and Postgres will rightly pick it.")

# ============================ 13. Postgres only ==============================
E("pg", "DISTINCT ON",
  "For customers 1 to 8, show only their latest order, using <code>DISTINCT ON</code>.",
  """SELECT DISTINCT ON (customer_id)
       customer_id, id AS order_id, ordered_at, status
FROM orders
WHERE customer_id <= 8
ORDER BY customer_id, ordered_at DESC, id DESC""",
  only="pg",
  note="It keeps the first row of each <code>customer_id</code> by the <code>ORDER BY</code>. It gives the same answer as the <code>ROW_NUMBER</code> version in Patterns.")

E("pg", "FILTER",
  "Orders per year by status, with <code>FILTER</code> in place of <code>CASE</code>.",
  """SELECT EXTRACT(YEAR FROM ordered_at) AS yr,
       COUNT(*) AS total,
       COUNT(*) FILTER (WHERE status = 'delivered') AS delivered,
       COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled,
       COUNT(*) FILTER (WHERE status = 'returned')  AS returned
FROM orders
GROUP BY 1
ORDER BY 1""",
  only="pg")

E("pg", "generate_series",
  "Daily page views from 1 to 14 March 2025, with zero days, using <code>generate_series</code>.",
  """SELECT CAST(d AS DATE) AS day, COUNT(v.id) AS views
FROM generate_series(DATE '2025-03-01', DATE '2025-03-14', INTERVAL '1 day') AS d
LEFT JOIN page_views v
  ON v.viewed_at >= d AND v.viewed_at < d + INTERVAL '1 day'
GROUP BY d
ORDER BY d""",
  only="pg", show=14)

E("pg", "SEARCH DEPTH FIRST",
  "Draw the org chart under employee 21 again, but let <code>SEARCH</code> build the sort order (Postgres 14+).",
  """WITH RECURSIVE tree AS (
  SELECT id, first_name, 0 AS depth FROM employees WHERE id = 21
  UNION ALL
  SELECT e.id, e.first_name, t.depth + 1
  FROM employees e
  JOIN tree t ON e.manager_id = t.id
) SEARCH DEPTH FIRST BY id SET ord
SELECT REPEAT('    ', depth) || first_name AS org_chart, depth
FROM tree
ORDER BY ord""",
  only="pg",
  note="<code>SEARCH BREADTH FIRST</code> orders by level instead.")

E("pg", "CYCLE",
  "The five cheapest MNL → JFK routes of at most 5 flights, with the <code>CYCLE</code> clause doing the loop check (Postgres 14+).",
  """WITH RECURSIVE trip AS (
  SELECT destination, CAST(price AS NUMERIC) AS cost, 1 AS legs
  FROM flights WHERE origin = 'MNL'
  UNION ALL
  SELECT f.destination, t.cost + f.price, t.legs + 1
  FROM trip t
  JOIN flights f ON f.origin = t.destination
  WHERE t.legs < 5 AND t.destination <> 'JFK'
) CYCLE destination SET is_cycle USING path
SELECT CAST(path AS TEXT) AS path, legs, cost
FROM trip
WHERE destination = 'JFK' AND NOT is_cycle
ORDER BY cost, path
LIMIT 5""",
  only="pg",
  note="<code>path</code> holds the airports visited (MNL itself isn't in it, because the anchor starts at the first destination). <code>is_cycle</code> becomes true, and recursion stops, when a destination repeats.")

E("pg", "MATERIALIZED",
  "Look at the plan when a CTE is forced to be <code>MATERIALIZED</code>.",
  """EXPLAIN (COSTS OFF)
WITH c AS MATERIALIZED (SELECT * FROM orders)
SELECT * FROM c WHERE id = 5""",
  only="pg",
  note="Since Postgres 12, a CTE used once is folded into the main query, so it can use the primary key. <code>MATERIALIZED</code> forces it to be computed first, in full. That's useful as an \"optimization fence\" and bad here.")

E("pg", "NOT MATERIALIZED (the default here)",
  "The same query, with the CTE folded into the main query.",
  """EXPLAIN (COSTS OFF)
WITH c AS NOT MATERIALIZED (SELECT * FROM orders)
SELECT * FROM c WHERE id = 5""",
  only="pg")

E("pg", "Data-modifying CTE",
  "Cancel stale pending orders (placed before 30 December 2025) and count how many changed, in one statement.",
  """WITH cancelled AS (
  UPDATE orders
  SET status = 'cancelled'
  WHERE status = 'pending' AND ordered_at < '2025-12-30'
  RETURNING id
)
SELECT COUNT(*) AS cancelled_now FROM cancelled""",
  only="pg",
  note="The checker rolls this back. To try it yourself without keeping the change: <code>BEGIN;</code> … <code>ROLLBACK;</code>. All parts of the statement see the same snapshot of the data.")

E("pg", "percentile_cont",
  "The median amount paid per order, with <code>percentile_cont</code>.",
  """SELECT ROUND(CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY total)
                  AS NUMERIC), 2) AS median
FROM (SELECT order_id, SUM(amount) AS total
      FROM payments GROUP BY order_id) t""",
  only="pg",
  note="Same answer as the window-function version in Patterns.")

E("pg", "Arrays",
  "For orders 1 to 3, collect the product ids into an array, then count the orders that contain product 7.",
  """SELECT order_id, ARRAY_AGG(product_id ORDER BY line_no)::text AS products
FROM order_items
WHERE order_id <= 3
GROUP BY order_id
ORDER BY order_id""",
  only="pg",
  note="Turn an array back into rows with <code>unnest(arr)</code>, and test it with <code>7 = ANY(arr)</code>.")

E("pg", "JSON out",
  "Build order 1 as a JSON document with its lines.",
  """SELECT jsonb_build_object(
         'order', o.id,
         'status', o.status,
         'lines', jsonb_agg(jsonb_build_object('product', i.product_id,
                                               'qty', i.quantity)
                            ORDER BY i.line_no))::text AS doc
FROM orders o
JOIN order_items i ON i.order_id = o.id
WHERE o.id = 1
GROUP BY o.id, o.status""",
  only="pg")

E("pg", "ILIKE and regex",
  "Count customers whose last name starts with \"Mc\" (regex), and whose email ends in <code>@GMAIL.COM</code> in any case.",
  """SELECT COUNT(*) FILTER (WHERE last_name ~ '^Mc') AS mc_names,
       COUNT(*) FILTER (WHERE email ILIKE '%@GMAIL.COM') AS gmail
FROM customers""",
  only="pg")

# ============================ 14. MySQL only =================================
E("my", "Recursion depth limit",
  "Count to 5000 with a recursive CTE.",
  """WITH RECURSIVE n (i) AS (
  SELECT 1
  UNION ALL
  SELECT i + 1 FROM n WHERE i < 5000
)
SELECT COUNT(*) AS numbers FROM n""",
  only="my", error=True,
  note="<code>cte_max_recursion_depth</code> is 1000 by default.")

E("my", "Raise the limit for one query",
  "Same query, with the limit raised by an optimizer hint.",
  """WITH RECURSIVE n (i) AS (
  SELECT 1
  UNION ALL
  SELECT i + 1 FROM n WHERE i < 5000
)
SELECT /*+ SET_VAR(cte_max_recursion_depth = 10000) */ COUNT(*) AS numbers
FROM n""",
  only="my",
  note="Or <code>SET SESSION cte_max_recursion_depth = 10000;</code> for the whole connection.")

E("my", "ONLY_FULL_GROUP_BY",
  "Select a column that isn't grouped.",
  "SELECT customer_id, status, COUNT(*) FROM orders GROUP BY customer_id",
  only="my", error=True,
  note="This mode is on by default since 5.7. Group by the column, aggregate it, or use <code>ANY_VALUE(status)</code> if any value will do.")

E("my", "GROUP_CONCAT is cut short",
  "Join every customer email into one string. How long is the result?",
  "SELECT CHAR_LENGTH(GROUP_CONCAT(email)) AS result_length FROM customers",
  only="my",
  note="<code>group_concat_max_len</code> is 1024 by default, and the extra text is dropped with only a warning. Raise it with <code>SET SESSION group_concat_max_len = 1000000;</code>.")

E("my", "No LIMIT inside IN",
  "Count orders from the first three customers using <code>IN (… LIMIT 3)</code>.",
  "SELECT COUNT(*) AS orders FROM orders WHERE customer_id IN (SELECT id FROM customers ORDER BY id LIMIT 3)",
  only="my", error=True)

E("my", "Work around it with a derived table",
  "Same question, with the <code>LIMIT</code> subquery wrapped in a derived table.",
  """SELECT COUNT(*) AS orders
FROM orders
WHERE customer_id IN (
  SELECT id FROM (SELECT id FROM customers ORDER BY id LIMIT 3) first3
)""",
  only="my")

E("my", "JSON_TABLE",
  "Turn a JSON array of product ids into rows and join it to products.",
  """SELECT p.id, p.name, p.price
FROM JSON_TABLE('[5, 12, 7]', '$[*]' COLUMNS (pid INT PATH '$')) AS j
JOIN products p ON p.id = j.pid
ORDER BY p.id""",
  only="my")

E("my", "Exact match on a case-insensitive column",
  "Count customers named exactly <code>'SMITH'</code> (capitals), using a binary collation.",
  "SELECT COUNT(*) AS smiths FROM customers WHERE last_name COLLATE utf8mb4_bin = 'SMITH'",
  only="my")

E("my", "Inline REFERENCES: version matters",
  "Make a table with an inline foreign key (<code>customer_id INT REFERENCES customers (id)</code>), then count the foreign keys MySQL actually created on it.",
  """SELECT COUNT(*) AS foreign_keys
FROM information_schema.REFERENTIAL_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = 'shop' AND TABLE_NAME = 'fk_demo'""",
  only="my",
  setup=["DROP TABLE IF EXISTS fk_demo",
         "CREATE TABLE fk_demo (customer_id INT REFERENCES customers (id))"],
  teardown=["DROP TABLE IF EXISTS fk_demo"],
  note="New MySQL creates the key. MySQL 8.4 and older parse the inline form and drop it without a word: no constraint, no index, and this count is 0. If your code may run on those, write <code>FOREIGN KEY (customer_id) REFERENCES customers (id)</code> as its own line.")

E("my", "IF and IFNULL",
  "Count current employees and those who left, using <code>IF</code>.",
  """SELECT IF(left_on IS NULL, 'current', 'left') AS state, COUNT(*) AS employees
FROM employees
GROUP BY state
ORDER BY state""",
  only="my",
  note="<code>IF(c, a, b)</code> is MySQL's short <code>CASE</code>; <code>IFNULL(a, b)</code> is a two-argument <code>COALESCE</code>. Use the standard forms when the query must run elsewhere.")

E("my", "EXPLAIN FORMAT=TREE",
  "Read the plan for one customer's orders. (MySQL indexes foreign keys for you.)",
  "EXPLAIN FORMAT=TREE SELECT * FROM orders WHERE customer_id = 2964",
  only="my",
  note="The cost and row numbers come from sampled statistics and may differ a little on your machine. <code>EXPLAIN ANALYZE</code> runs the query and adds real times.")


# ============================ runner =========================================
def fmt(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return v.decode()
    return str(v)


def norm(cell):
    try:
        return str(Decimal(cell).normalize())
    except Exception:
        return cell


def run(conn, ex, sql):
    cur = conn.cursor()
    try:
        for s in ex["setup"]:
            cur.execute(s)
        cur.execute(sql)
        cols = [d[0].lower() for d in cur.description]
        return cols, [[fmt(v) for v in r] for r in cur.fetchall()]
    except (psycopg.Error, pymysql.Error) as e:
        if isinstance(e, pymysql.Error):
            return None, f"ERROR {e.args[0]}: {e.args[1]}"
        return None, f"ERROR: {e.diag.message_primary}"
    finally:
        conn.rollback()
        for s in ex["teardown"]:
            cur.execute(s)
        conn.commit()


def table(cols, rows, show):
    if cols is None:
        return f'<pre class="err">{html.escape(rows)}</pre>'
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
                   for r in rows[:show])
    more = f'<p class="more">… {len(rows) - show} more rows</p>' if len(rows) > show else ""
    n = len(rows)
    return (f'<div class="tbl out"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
            f'{more}<p class="rows">{n} row{"s" if n != 1 else ""}</p>')


def code(label, sql):
    lab = f'<div class="lang">{label}</div>' if label else ""
    return f"{lab}<pre><code>{html.escape(sql)}</code></pre>"


def main():
    pg = psycopg.connect("host=127.0.0.1 port=15432 user=learner password=learner dbname=shop")
    my = pymysql.connect(host="127.0.0.1", port=13306, user="learner", password="learner",
                         database="shop", charset="utf8mb4")
    problems, blocks = [], {}
    for n, ex in enumerate(EXERCISES, 1):
        engines = [e for e in ("pg", "my") if ex["only"] in (None, e)]
        res = {e: run(pg if e == "pg" else my, ex, ex[e]) for e in engines}
        for e, (cols, rows) in res.items():
            if (cols is None) != ex["error"]:
                problems.append(f"#{n} {ex['title']} [{e}]: {rows if cols is None else 'expected an error'}")
        both = len(res) == 2
        same = both and res["pg"][0] == res["my"][0] and (
            res["pg"][0] is None or
            [[norm(c) for c in r] for r in res["pg"][1]] == [[norm(c) for c in r] for r in res["my"][1]])
        if both and not same and not ex["differs"] and not ex["error"]:
            problems.append(f"#{n} {ex['title']}: Postgres and MySQL disagree\n  pg {res['pg']}\n  my {res['my']}")
        if both and same and ex["differs"]:
            problems.append(f"#{n} {ex['title']}: meant to differ but the engines agree")

        tag = {"pg": "Postgres only", "my": "MySQL only"}.get(ex["only"], "")
        if ex["only"] or ex["shared"]:
            sol = code("", ex[engines[0]])
        else:
            sol = code("Postgres", ex["pg"]) + code("MySQL", ex["my"])
        if both and (ex["differs"] or ex["error"]):
            out = ('<div class="lang">Postgres</div>' + table(*res["pg"], ex["show"]) +
                   '<div class="lang">MySQL</div>' + table(*res["my"], ex["show"]))
        else:
            out = table(*res[engines[0]], ex["show"])
        label = "Expected error" if ex["error"] else "Expected output"
        hint = f'<details><summary>Hint</summary><p>{ex["hint"]}</p></details>' if ex["hint"] else ""
        note = f'<p class="why">{ex["note"]}</p>' if ex["note"] else ""
        shows_query = ex["error"] or ex["differs"]
        body = (f'<div class="ex" id="ex-{n}" data-ex="{n}">'
                f'<h4><span class="num">{n}</span>{html.escape(ex["title"])}'
                f'{f" <span class=tag>{tag}</span>" if tag else ""}</h4>'
                f'<p>{ex["q"]}</p>{hint}'
                + (f'<div class="given">{sol}</div>' if shows_query else
                   f'<details class="sol"><summary>Solution</summary>{sol}</details>')
                + f'<div class="expect"><div class="lbl">{label}</div>{out}</div>'
                + (note if shows_query else f'<details class="sol"><summary>Notes</summary>{note}</details>' if note else "")
                + '</div>')
        blocks.setdefault(ex["sec"], []).append(body)

    if problems:
        print("\n".join(problems))
        sys.exit(1)
    page = PAGE.read_text()
    for sec, items in blocks.items():
        pat = re.compile(rf"(<!--EX:{sec}-->).*?(<!--/EX:{sec}-->)", re.S)
        if not pat.search(page):
            sys.exit(f"marker <!--EX:{sec}--> missing in {PAGE.name}")
        page = pat.sub(lambda m: m.group(1) + "\n" + "\n".join(items) + "\n" + m.group(2), page)
    PAGE.write_text(page)
    print(f"{len(EXERCISES)} exercises checked and written to {PAGE.name}")


if __name__ == "__main__":
    main()
