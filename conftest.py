

# KURDWAY QA COLLECTION PROTECTION

def pytest_ignore_collect(collection_path, config):
    from pathlib import Path

    root = Path(__file__).resolve().parent
    robot = root / "QA-BOT"
    path = Path(collection_path).resolve()

    if path == robot or robot in path.parents:
        return True

    return None
