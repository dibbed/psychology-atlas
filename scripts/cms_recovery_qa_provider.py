"""Synthetic browser QA adapter. Refuses all persistent and non-fixture databases."""
import json
import os
from pathlib import Path
import tempfile

from django.contrib.auth import get_user_model
from django.conf import settings


class SyntheticProvider:
    def __init__(self):
        db = Path(settings.DATABASES["default"]["NAME"]).resolve()
        temp = Path(tempfile.gettempdir()).resolve()
        if (os.environ.get("CMS_QA_PHASE") != "p14"
                or os.environ.get("CMS_QA_RECOVERY_TEST") != "1"
                or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3"
                or db.parent.parent != temp
                or not db.parent.name.startswith("atlas-p14-browser-recovery-")
                or db.name != "cms-journey.sqlite3"):
            raise RuntimeError("Synthetic recovery adapter requires isolated QA")
        self.inbox = db.parent / "synthetic-inbox"
        self.inbox.mkdir(exist_ok=True)

    def verify_subject(self, subject_id):
        return get_user_model().objects.filter(pk=subject_id, username="qa_p14_private_subject").exists()

    def deliver(self, subject_id, challenge_id, token, expires_at):
        if not self.verify_subject(subject_id):
            return False
        with (self.inbox / (str(challenge_id) + ".json")).open("x", encoding="utf-8") as file:
            json.dump({"challenge_id": str(challenge_id), "token": token}, file)
        return True

    def notify_completed(self, subject_id, challenge_id):
        if not self.verify_subject(subject_id):
            return False
        (self.inbox / (str(challenge_id) + ".notice")).touch(exist_ok=True)
        return True
