from uuid import uuid4
from app.database.models import User

class UserRepository:
    def __init__(self, sessions): self.sessions = sessions
    def count(self):
        with self.sessions() as s: return s.query(User).count()
    def get(self, ident):
        if not ident: return None
        with self.sessions() as s: return s.get(User, ident)
    def by_identity(self, identity):
        with self.sessions() as s: return s.query(User).filter((User.username == identity) | (User.email == identity)).one_or_none()
    def create(self, username, email, password_hash, superuser=False):
        with self.sessions() as s:
            item = User(id=str(uuid4()), username=username, email=email, password_hash=password_hash, is_superuser=superuser); s.add(item); s.commit(); s.refresh(item); return item
    def list(self):
        with self.sessions() as s: return s.query(User).order_by(User.username).all()
    def active(self, user_id, value):
        with self.sessions() as s:
            item=s.get(User,user_id); item.is_active=value; s.commit(); return item
    def set_password(self, user_id, value):
        with self.sessions() as s: s.get(User,user_id).password_hash=value; s.commit()
