import asyncio
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import create_app
from gateway.limits import Quotas
from gateway.providers import Provider, stream
from gateway.service import Chat, Gateway
from rag.index import chunks
from rag.service import Question

HEAD = {"Authorization": "Bearer student-demo"}
CHAT = "/v1/chat/completions"
BODY = {"messages": [{"role": "user", "content": "Explain fallback routing"}]}

def fixture(path):
    return Gateway(
        backends=[Provider("swift-demo", "swift"), Provider("atlas-demo", "atlas")],
        quotas=Quotas(path / "usage.db", burst=100, budget=25000),
    )

class LabTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.gate = fixture(cls.folder)
        cls.app = create_app(cls.folder, sample_only=True, gateway=cls.gate)
        cls.client = TestClient(cls.app)
        cls.client.__enter__()
        cls.library = cls.app.state.library

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def ask(self, q):
        r = self.client.post("/rag/ask", json={"question": q})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def chat(self, **kwargs):
        return self.client.post(CHAT, headers=HEAD, json={**BODY, **kwargs})

    def test_interface(self):
        self.assertIn("Project Lab", self.client.get("/").text)
        self.assertEqual(self.client.get("/info").json()["documents"], 810)
        self.assertIn("/rag/ask", self.client.get("/static/lab.js").text)
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)

    def test_citation_and_abstention(self):
        data = self.ask("When is the project abstract due?")
        self.assertIn("18 August", data["answer"])
        claim = data["claims"][0]
        self.assertIn(claim["quote"], self.client.get("/sources/" + claim["id"]).text)
        self.assertTrue(self.ask("Who won the cricket world cup?")["refused"])
        self.assertEqual(self.client.get("/sources/nope").status_code, 404)

    def test_precise_symbol(self):
        for name in ("json.dumps", "json.loads", "heapq.heappop"):
            self.assertEqual(
                self.ask("What does " + name + " do?")["claims"][0]["title"], name
            )

    def test_fabricated_citations_are_dropped(self):
        index = self.library.index
        good, hits = index.evidence("What is the abstract deadline?")
        false = [
            dict(id=good[0]["id"], quote="On the day of graduation."),
            dict(id="fake", quote=good[0]["quote"]),
        ]
        self.assertEqual(index.verify(false, hits), [])

    def test_heading_and_overlap(self):
        item = {
            "text": "# Heading\n"
            + " ".join(map(str, range(150)))
            + "\n# End\nNothing else.",
            "title": "Test",
            "source": "Local",
        }
        a, b, c = list(chunks(item))
        self.assertEqual(a["text"].split()[-22:], b["text"].split()[:22])
        self.assertEqual(c["section"], "End")
        self.assertNotEqual(a["id"], b["id"])

    def test_reload_custom_doc(self):
        with tempfile.TemporaryDirectory() as tmp, patch("rag.index.DOCS", Path(tmp)):
            (Path(tmp) / "guide.md").write_text(
                "# Check-in\nThe robotics hackathon begins at noon in room Z9."
            )
            self.library.include_user = True
            try:
                self.assertEqual(
                    self.client.post("/rag/reindex").json()["documents"], 811
                )
                self.assertIn(
                    "Z9", self.ask("When does the robotics hackathon begin?")["answer"]
                )
                (Path(tmp) / "empty.txt").touch()
                self.assertEqual(self.client.post("/rag/reindex").status_code, 400)
                self.assertEqual(self.library.index.count, 811)
            finally:
                self.library.include_user = False
                self.library.rebuild()

    def test_untrusted_model_output_never_becomes_a_quote(self):
        async def fake(body, team):
            return {
                "model": "example",
                "choices": [
                    {"message": {"content": '[{"id":"bad","quote":"invented"}]'}}
                ],
            }

        with (
            patch.object(self.gate, "live", True),
            patch.object(self.gate, "complete", fake),
        ):
            result = asyncio.run(
                self.library.answer(
                    Question(
                        question="What is the abstract deadline?", model_assist=True
                    )
                )
            )
            self.assertTrue(result["refused"])
            self.assertEqual(result["claims"], [])

