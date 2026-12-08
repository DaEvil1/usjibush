class Session:

    def __init__(self, username: str, session_token: str, is_admin: bool = False):
        self.username: str = username
        self.session_token: str = session_token
        self.is_admin: bool = is_admin