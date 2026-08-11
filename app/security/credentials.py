import json
from pathlib import Path
from cryptography.fernet import Fernet,InvalidToken
class CredentialStore:
 def __init__(self,key_path,repo):self.key_path,self.repo=Path(key_path),repo
 def _fernet(self):
  self.key_path.parent.mkdir(parents=True,exist_ok=True)
  if not self.key_path.exists():self.key_path.write_bytes(Fernet.generate_key())
  return Fernet(self.key_path.read_bytes())
 def save(self,account_id,provider,data,scopes):self.repo.upsert(account_id,provider,self._fernet().encrypt(json.dumps(data).encode()).decode(),json.dumps(scopes))
 def load(self,account_id):
  item=self.repo.get(account_id)
  if not item:raise ValueError("Encrypted credentials are missing. Reconnect the account.")
  try:return json.loads(self._fernet().decrypt(item.encrypted_credentials.encode()).decode())
  except (InvalidToken,ValueError):raise ValueError("Stored credentials cannot be decrypted. Reconnect the account.")
 def delete(self,account_id):self.repo.delete(account_id)
 def exists(self,account_id):return self.repo.get(account_id) is not None
