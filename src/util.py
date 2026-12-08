import bcrypt

import sql_templates, db_adapter

class Util:

    def __init__(self, db_adapter: db_adapter.DBAdapter):
        self.db_adapter = db_adapter

    async def login(self, username: str, password: str) -> dict:
        success: bool = False
        user: dict = [{}]
        result: dict = await self.db_adapter.fetchone(sql_templates.LOGIN_SQL, {"username": username})
        if result:
            stored_hash = result[0]["password_hash"]
            success = bcrypt.checkpw(password.encode(), stored_hash.encode())
        if success:
            user = await self.db_adapter.fetchone(sql_templates.GET_USER_SQL, {"username": username})
        return {"success": success, "user": user[0]}
    
    async def is_admin(self, username: str) -> bool:
        user = await self.db_adapter.fetchone(sql_templates.IS_ADMIN_SQL, {"username": username})
        return user[0]["is_admin"]
    
    async def change_password(self, username: str, password: str) -> None:
        password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        await self.db_adapter.execute(sql_templates.CHANGE_PASSWORD_SQL, {"username": username, "password_hash": password_hash})
    
    async def generate_session_token(self, username: str) -> str:
        return bcrypt.hashpw(username.encode(), bcrypt.gensalt()).decode()
    
    async def get_burger_locations(self) -> list:
        return await self.db_adapter.fetchall(sql_templates.GET_BURGER_LOCATIONS_SQL)
    
    async def add_burger_review(self, username: str, review: dict) -> None:
        existing_burger_review_data = {
            "location": review["location"],
            "username": username,
        }
        review["username"] = username
        existing_burger_review_id = await self.db_adapter.fetchone(sql_templates.CHECK_EXISTING_BURGER_REVIEW_SQL, {**existing_burger_review_data})
        if existing_burger_review_id:
            review["id"] = existing_burger_review_id[0]["id"]
            await self.db_adapter.execute(sql_templates.UPDATE_BURGER_REVIEW_SQL, {**review})
        else:
            await self.db_adapter.execute(sql_templates.ADD_BURGER_REVIEW_SQL, {**review})
    
    async def get_burger_reviews(self, username: str, burger_location_id: int) -> dict:
        burger_review: list = await self.db_adapter.fetchall(sql_templates.GET_BURGER_REVIEW_SQL, {"username": username, "burger_location_id": burger_location_id})
        burger_review_dict = {
            "id": None,
            "burger_location_id": burger_location_id,
            "bun_rating": None,
            "bun_remarks": "",
            "patty_rating": None,
            "patty_remarks": "",
            "toppings_rating": None,
            "toppings_remarks": "",
            "fries_rating": None,
            "fries_remarks": "",
            "location_rating": None,
            "location_remarks": "",
            "value_rating": None,
            "value_remarks": "",
            "x_factor_rating": None,
            "x_factor_remarks": "",
        }
        if len(burger_review) == 1:
            burger_review_dict = burger_review[0]
        return burger_review_dict
    
    async def get_all_burger_reviews(self) -> list:
        burger_reviews: list = await self.db_adapter.fetchall(sql_templates.GET_ALL_BURGER_REVIEWS_SQL)
        for review in burger_reviews:
            for key, value in review.items():
                if 'remarks' in key and value is None:
                    review[key] = ""
        return burger_reviews

    async def get_burger_review_by_id(self, review_id: int) -> dict | None:
        found: list = await self.db_adapter.fetchone(sql_templates.GET_BURGER_REVIEW_BY_ID_SQL, {"id": review_id})
        if not found:
            return None
        review = found[0]
        for key, value in review.items():
            if 'remarks' in key and value is None:
                review[key] = ""
        return review
