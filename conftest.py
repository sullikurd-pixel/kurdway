

# KURDWAY QA COLLECTION PROTECTION

def pytest_ignore_collect(collection_path, config):
    from pathlib import Path

    root = Path(__file__).resolve().parent
    robot = root / "QA-BOT"
    path = Path(collection_path).resolve()

    if path == robot or robot in path.parents:
        return True

    return None


import pytest


@pytest.fixture
def member_session(tmp_path, monkeypatch):
    """Use only the normal hashed customer session schema in a synthetic store."""
    import secrets
    import time
    from contextlib import closing
    import database
    import account
    import api_access
    monkeypatch.setattr(database, "STORE", tmp_path / "members")
    monkeypatch.setattr(api_access, "clients", api_access.Quota(120))
    monkeypatch.setattr(api_access, "members", api_access.Quota(30))
    database.initialize()
    token = secrets.token_urlsafe(32)
    with closing(database.connect()) as db, db:
        db.execute("INSERT INTO users(id,email,email_verified_at) VALUES(1,'qa@example.com',CURRENT_TIMESTAMP)")
        db.execute("INSERT INTO customer_sessions VALUES(?,1,?)",
                   (account.digest(token), int(time.time())+600))
    return token
