import session

class Sessions:

    def __init__(self):
        self.sessions = {}

    async def login(self, username: str, session_token: str, is_admin: bool = False):
        self.sessions[session_token] = session.Session(username, session_token, is_admin)

    async def logout(self, session_token: str):
        self.sessions.pop(session_token, None)