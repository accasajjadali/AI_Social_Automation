from app.auth.password import hash_password, verify_password

class AuthService:
    def __init__(self, users, session, audit): self.users, self.session, self.audit = users, session, audit
    def login(self, identity: str, password: str):
        user = self.users.by_identity(identity)
        if not user or not user.is_active or not verify_password(password, user.password_hash):
            self.audit.record("auth.login_failed", identity, {}); raise PermissionError("Invalid credentials.")
        self.session.set(user.id); self.audit.record("auth.login", user.id, {"user_id": user.id}); return user
    def logout(self):
        user_id = self.session.get(); self.session.clear()
        if user_id: self.audit.record("auth.logout", user_id, {"user_id": user_id})
    def current_user(self):
        user_id = self.session.get(); return self.users.get(user_id) if user_id else None
    def change_password(self, user, password: str):
        self.users.set_password(user.id, hash_password(password)); self.audit.record("auth.password_changed", user.id, {"user_id": user.id})
