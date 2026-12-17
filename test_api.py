import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import main
import reports


class PhonebookTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(main, "DB", Path(folder) / "test.db"))
        self.api = self.enterContext(TestClient(main.app))
        self.contact = {
            "name": "  Мария Иванова  ",
            "phone": "+7 (901) 123-45-67",
            "group_id": 1,
        }

    def test_create_and_search(self):
        result = self.api.post("/api/contacts", json=self.contact)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["name"], "Мария Иванова")
        for query in ("АРИ", "иван", "901123", "123-45"):
            self.assertEqual(
                self.api.get("/api/contacts", params={"q": query}).json(),
                [result.json()],
            )
        for query in ("%", "x123", "' OR 1=1", "Нет"):
            self.assertEqual(
                self.api.get("/api/contacts", params={"q": query}).json(), []
            )

    def test_groups(self):
        group = self.api.post("/api/groups", json={"name": " Спорт "}).json()
        self.assertEqual(
            self.api.post("/api/groups", json={"name": "спорт"}).status_code, 409
        )
        path = f"/api/groups/{group['id']}"
        self.assertEqual(
            self.api.put(path, json={"name": "Клуб"}).json()["name"], "Клуб"
        )
        self.assertEqual(self.api.delete(path).status_code, 204)
        self.assertEqual(self.api.delete(path).status_code, 404)

    def test_transfer_and_delete(self):
        item = self.api.post("/api/contacts", json=self.contact).json()
        path = f"/api/contacts/{item['id']}"
        self.assertEqual(self.api.delete("/api/groups/1").status_code, 409)
        data = dict(self.contact, group_id=2, email="a@example.org", note="Рабочий")
        self.assertEqual(self.api.put(path, json=data).json()["note"], "Рабочий")
        self.assertEqual(self.api.get("/api/contacts?group_id=1").json(), [])
        self.assertEqual(len(self.api.get("/api/contacts?group_id=2&q=мар").json()), 1)
        self.assertEqual(self.api.delete(path).status_code, 204)
        self.assertEqual(self.api.put(path, json=data).status_code, 404)
        self.assertEqual(self.api.delete(path).status_code, 404)

    def test_validation(self):
        for changed in (
            {"name": " "},
            {"phone": ""},
            {"phone": "abc"},
            {"phone": "+"},
            {"email": "wrong"},
            {"group_id": 55},
            {"group_id": None},
        ):
            response = self.api.post("/api/contacts", json=self.contact | changed)
            self.assertEqual(response.status_code, 422)
            self.assertTrue(response.json()["detail"])
        self.assertEqual(self.api.post("/api/contacts", json={}).status_code, 422)
        self.assertEqual(self.api.get("/api/contacts").json(), [])

    def test_restart(self):
        self.api.post("/api/contacts", json=self.contact)
        self.api.put("/api/groups/1", json={"name": "Дом"})
        self.api.delete("/api/groups/3")
        with TestClient(main.app) as restarted:
            groups = restarted.get("/api/groups").json()
            self.assertEqual([g["name"] for g in groups], ["Дом", "Работа"])
            self.assertEqual(groups[0]["total"], 1)

    def test_report(self):
        for group_id in [1, 1, 3]:
            self.api.post("/api/contacts", json=self.contact | {"group_id": group_id})
        with TestClient(reports.app) as client, patch("reports.httpx.Client") as mock:
            mock.return_value.__enter__.return_value = self.api
            rows = client.get("/api/reports/groups").json()
            self.assertEqual([row["count"] for row in rows], [2, 0, 1])

    def test_report_offline(self):
        with (
            TestClient(reports.app) as client,
            patch("reports.httpx.Client", side_effect=httpx.ConnectError("offline")),
        ):
            self.assertEqual(client.get("/api/reports/groups").status_code, 503)


if __name__ == "__main__":
    unittest.main()
