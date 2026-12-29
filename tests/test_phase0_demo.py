import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from fastapi.testclient import TestClient
from phase0.demo import create_app

class DemoTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        self.body = {"key": str(uuid4()), "pack": "salon",
                     "intake":{"service":"Bridal makeup","occasion":"Wedding"}}

    def test_full_workflow(self):
        c = self.client
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(c.get("/demo.js").status_code, 200)
        self.assertEqual(c.post("/api/leads",json=self.body).status_code, 201)
        self.assertEqual(c.get("/api/leads/1/preview").status_code,409)
        self.assertEqual(c.post("/api/leads/1/transition",json={"target":"assigned","staff":"Demo staff A"}).status_code,200)
        self.assertFalse(c.get("/api/leads/1/preview").json()["sent"])
        for target in ["contacted","won"]:
            self.assertEqual(c.post("/api/leads/1/transition",json={"target":target}).status_code,200)
        self.assertEqual(c.get("/api/summary").json(),
                         {"total":1,"pending":0,"won":1,"lost":0,"simulated":True})
        self.assertEqual(c.get("/api/leads/1/preview").status_code,409)
        self.assertEqual(c.post("/api/leads/1/transition",json={"target":"contacted"}).status_code,409)

    def test_concurrent_replay_and_conflict(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            responses=list(pool.map(lambda _:self.client.post("/api/leads",json=self.body),range(8)))
        self.assertTrue(all(r.status_code==201 and r.json()==responses[0].json() for r in responses))
        self.assertEqual(self.client.get("/api/summary").json()["total"],1)
        self.assertEqual(self.client.post("/api/leads",json={**self.body,"intake":{"service":"Hair and makeup","occasion":"Wedding"}}).status_code,409)

    def test_invalid_and_second_pack(self):
        self.assertEqual(self.client.post("/api/leads",json={**self.body,"intake":{"service":"x"}}).status_code,422)
        body={"key":str(uuid4()),"pack":"gym","intake":{"session":"Strength trial","membership":"Monthly"}}
        r=self.client.post("/api/leads",json=body)
        self.assertEqual(r.status_code,201)
        self.assertEqual(r.json()["outcome"],"First paid membership")
        self.assertEqual(self.client.post("/api/leads/1/transition",json={"target":"won"}).status_code,409)
        self.assertEqual(self.client.get("/api/leads/99/preview").status_code,404)
