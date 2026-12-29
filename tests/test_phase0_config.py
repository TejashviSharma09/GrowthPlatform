import unittest
from pydantic import ValidationError
from phase0.config import load_packs, Pack

class PackTests(unittest.TestCase):
    def test_two_packs_and_intake(self):
        packs = load_packs()
        self.assertEqual(set(packs), {"salon", "gym"})
        for pack in packs.values():
            intake = {f.key: f.options[0] for f in pack.fields}
            self.assertEqual(dict(pack.validate_intake(intake)), intake)
            with self.assertRaises(ValueError):
                pack.validate_intake({})
            with self.assertRaises(ValueError):
                pack.validate_intake({**intake, "extra": "x"})
            with self.assertRaises(ValueError):
                pack.validate_intake({**intake, pack.fields[0].key: "not allowed"})

    def test_invalid_manifest(self):
        data = load_packs()["salon"].model_dump()
        for bad in ({**data, "execute": "arbitrary"}, {**data, "version": 2},
                    {**data, "fields": (data["fields"][0],)*2}):
            with self.assertRaises(ValidationError):
                Pack.model_validate(bad)
