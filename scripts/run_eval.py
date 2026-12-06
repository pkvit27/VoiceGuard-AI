#!/usr/bin/env python3
"""Run VoiceGuard AI Evaluation Lab against the seeded synthetic evaluation cases."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

fd, db_path = tempfile.mkstemp(suffix=".db")
os.close(fd)
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
os.environ["LLM_MODE"] = "demo"

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from voiceguard.db.base import Base  # noqa: E402
from voiceguard.services.evaluation import run_evaluation_suite  # noqa: E402
from voiceguard.services.seed import seed_initial_data  # noqa: E402


def main() -> int:
    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        seed_initial_data(db)
        report = run_evaluation_suite(db, "tenant-acme")
        print(json.dumps(report.model_dump(mode="json"), indent=2))
    finally:
        db.close()
        engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
