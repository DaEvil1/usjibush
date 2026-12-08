LOGIN_SQL = """
SELECT password_hash FROM "user" WHERE username = %(username)s
"""

CHANGE_PASSWORD_SQL = """
UPDATE "user" SET password_hash = %(password_hash)s WHERE username = %(username)s
"""

GET_USER_SQL = """
SELECT * FROM "user" WHERE username = %(username)s
"""

GET_BURGER_LOCATIONS_SQL = """
SELECT id, "name" FROM burger_location order by "name"
"""

ADD_BURGER_REVIEW_SQL = """
INSERT INTO burger_review (
    user_id,
    burger_location_id,
    date,
    burger_name,
    bun_rating,
    bun_remarks,
    patty_rating,
    patty_remarks,
    toppings_rating,
    toppings_remarks,
    fries_rating,
    fries_remarks,
    taste_total_rating,
    taste_total_remarks,
    location_rating,
    location_remarks,
    value_rating, 
    value_remarks,
    x_factor_rating,
    x_factor_remarks,
    overall_remarks)
VALUES (
    (SELECT id FROM "user" WHERE username = %(username)s),
    %(location)s,
    %(date)s,
    %(burger_name)s,
    %(bun_rating)s,
    %(bun_remarks)s,
    %(patty_rating)s,
    %(patty_remarks)s,
    %(toppings_rating)s,
    %(toppings_remarks)s,
    %(fries_rating)s,
    %(fries_remarks)s,
    %(taste_total_rating)s,
    %(taste_total_remarks)s,
    %(location_rating)s,
    %(location_remarks)s,
    %(value_rating)s,
    %(value_remarks)s,
    %(x_factor_rating)s,
    %(x_factor_remarks)s,
    %(overall_remarks)s
    )
"""

CHECK_EXISTING_BURGER_REVIEW_SQL = """
SELECT id FROM burger_review WHERE user_id = (SELECT id FROM "user" WHERE username = %(username)s) AND burger_location_id = %(location)s
"""

UPDATE_BURGER_REVIEW_SQL = """
UPDATE burger_review SET
date = %(date)s,
burger_name = %(burger_name)s,
bun_rating = %(bun_rating)s,
bun_remarks = %(bun_remarks)s,
patty_rating = %(patty_rating)s,
patty_remarks = %(patty_remarks)s,
toppings_rating = %(toppings_rating)s,
toppings_remarks = %(toppings_remarks)s,
fries_rating = %(fries_rating)s,
fries_remarks = %(fries_remarks)s,
taste_total_rating = %(taste_total_rating)s,
taste_total_remarks = %(taste_total_remarks)s,
location_rating = %(location_rating)s,
location_remarks = %(location_remarks)s,
value_rating = %(value_rating)s,
value_remarks = %(value_remarks)s,
x_factor_rating = %(x_factor_rating)s,
x_factor_remarks = %(x_factor_remarks)s,
overall_remarks = %(overall_remarks)s
WHERE id = %(id)s
"""

GET_BURGER_REVIEW_SQL = """
SELECT * FROM burger_review WHERE user_id = (SELECT id FROM "user" WHERE username = %(username)s) AND burger_location_id = %(burger_location_id)s
"""

# Same formula as recalculateOverallRating() in client/js/review_burger.js:
# the average of all ratings, where fries only count when they were rated.
_OVERALL_RATING_EXPR = """
ROUND(
    (br.bun_rating + br.patty_rating + br.toppings_rating + COALESCE(br.fries_rating, 0)
     + br.taste_total_rating + br.location_rating + br.value_rating + br.x_factor_rating)::numeric
    / (7 + CASE WHEN br.fries_rating IS NULL THEN 0 ELSE 1 END),
    2
)::float
"""

GET_ALL_BURGER_REVIEWS_SQL = f"""
SELECT 
br.id,
u.username,
bl."name" AS location,
br.date,
br.burger_name,
br.bun_rating,
br.bun_remarks,
br.patty_rating,
br.patty_remarks,
br.toppings_rating,
br.toppings_remarks,
br.fries_rating,
br.fries_remarks,
br.taste_total_rating,
br.taste_total_remarks,
br.location_rating,
br.location_remarks,
br.value_rating,
br.value_remarks,
br.x_factor_rating,
br.x_factor_remarks,
br.overall_remarks,
{_OVERALL_RATING_EXPR} AS overall_rating
FROM burger_review br
JOIN "user" u ON br.user_id = u.id
JOIN burger_location bl ON br.burger_location_id = bl.id
ORDER BY br.date DESC, u.username
"""

GET_BURGER_REVIEW_BY_ID_SQL = f"""
SELECT 
br.id,
u.username,
bl."name" AS location,
br.date,
br.burger_name,
br.bun_rating,
br.bun_remarks,
br.patty_rating,
br.patty_remarks,
br.toppings_rating,
br.toppings_remarks,
br.fries_rating,
br.fries_remarks,
br.taste_total_rating,
br.taste_total_remarks,
br.location_rating,
br.location_remarks,
br.value_rating,
br.value_remarks,
br.x_factor_rating,
br.x_factor_remarks,
br.overall_remarks,
{_OVERALL_RATING_EXPR} AS overall_rating
FROM burger_review br
JOIN "user" u ON br.user_id = u.id
JOIN burger_location bl ON br.burger_location_id = bl.id
WHERE br.id = %(id)s
"""

IS_ADMIN_SQL = """
SELECT
case when r.name = 'admin' then true else false end as is_admin
from "user" u
join "role" r on u.role_id = r.id
where u.username = %(username)s
"""
