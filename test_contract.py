"""Testes de integração da CLI, sem dependências externas."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CONTRACTS = json.loads((HERE / "contracts.json").read_text())
EVENTS = json.loads((HERE / "events.json").read_text())

class TestCLI(unittest.TestCase):
    def setUp(self):
        self.c, self.e = copy.deepcopy(CONTRACTS), copy.deepcopy(EVENTS)

    def run_case(self, code=0, raw_contract=None, raw_events=None):
        with tempfile.TemporaryDirectory() as dest:
            c, e = Path(dest) / "c.json", Path(dest) / "e.json"
            c.write_text(json.dumps(self.c) if raw_contract is None else raw_contract)
            e.write_text(json.dumps(self.e) if raw_events is None else raw_events)
            run = subprocess.run([sys.executable, str(HERE / "contract.py"),
                                  str(c), str(e)], capture_output=True,
                                 text=True, timeout=5)
            self.assertEqual(run.returncode, code, run.stdout + run.stderr)
            self.assertEqual(run.stderr, "")
            return json.loads(run.stdout)

    def schema_block(self, reason):
        r = self.run_case(2)
        self.assertIn(reason, [i["reason"] for t in r["transitions"] for i in t["issues"]])
        self.assertEqual(r["replay"], [])
        self.assertIsNone(r["replay_digest"])

    def event_block(self, reason):
        r = self.run_case(2)
        self.assertIn(reason, [i for e in r["invalid_events"] for i in e["reasons"]])
        self.assertEqual(r["replay"], [])
        self.assertIsNone(r["replay_digest"])

    def test_compatible(self):
        r = self.run_case()
        self.assertEqual(r["decision"], "PASS")
        self.assertEqual(r["duplicate_events"], 1)
        self.assertEqual(r["unique_ids"], 3)
        self.assertEqual([x["id"] for x in r["replay"]], ["E1","E2","E3"])
        self.assertNotIn("tag", r["replay"][0]["payload"])
        self.assertIsNone(r["replay"][1]["payload"]["tag"])
        self.assertEqual(len(r["replay_digest"]), 64)

    def test_order_independent(self):
        r = self.run_case()
        self.e.reverse()
        self.assertEqual(self.run_case(), r)

    def test_removed(self):
        del self.c[1]["fields"]["ready"]
        self.schema_block("removed")

    def test_changed_type(self):
        self.c[1]["fields"]["units"]["type"] = "string"
        self.schema_block("type_changed")

    def test_new_required(self):
        self.c[1]["fields"]["tag"]["required"] = True
        self.schema_block("new_required")

    def test_optional_to_required(self):
        self.c[0]["fields"]["units"]["required"] = False
        self.schema_block("optional_to_required")

    def test_nullability_narrowed(self):
        self.c[0]["fields"]["units"]["nullable"] = True
        self.schema_block("nullable_to_nonnullable")

    def test_widen_nullability_and_required(self):
        self.c[1]["fields"]["units"].update(nullable=True, required=False)
        self.assertEqual(self.run_case()["decision"], "PASS")

    def test_unknown_field(self):
        self.e[0]["payload"]["ghost"] = True
        self.event_block("unknown:ghost")

    def test_required_missing(self):
        del self.e[0]["payload"]["units"]
        self.event_block("missing:units")

    def test_bool_not_integer(self):
        self.e[0]["payload"]["units"] = True
        self.event_block("type_or_null:units")

    def test_int_not_bool(self):
        self.e[0]["payload"]["ready"] = 1
        self.event_block("type_or_null:ready")

    def test_null_not_allowed(self):
        self.e[0]["payload"]["units"] = None
        self.event_block("type_or_null:units")

    def test_unknown_version(self):
        self.e[0]["version"] = 3
        self.event_block("unknown_version")

    def test_bool_not_version(self):
        self.e[0]["version"] = True
        self.event_block("unknown_version")

    def test_conflict(self):
        self.e[2]["payload"]["units"] = 19
        self.e.append(copy.deepcopy(self.e[2]))
        r = self.run_case(2)
        self.assertEqual(r["conflicting_ids"], ["E2"])
        self.assertEqual(r["duplicate_events"], 1)
        self.assertFalse(r["replay"])
        self.e.reverse()
        self.assertEqual(self.run_case(2), r)

    def test_nonconsecutive(self):
        self.c[1]["version"] = 3
        self.assertEqual(self.run_case(1)["decision"], "ERROR")

    def test_bad_flags(self):
        self.c[0]["fields"]["units"]["nullable"] = 0
        self.assertEqual(self.run_case(1)["decision"], "ERROR")

    def test_empty_events(self):
        self.e = []
        self.assertEqual(self.run_case()["replay"], [])

    def test_invalid_json(self):
        self.assertEqual(self.run_case(1, raw_events="[")["decision"], "ERROR")

    def test_duplicate_json_key(self):
        self.assertEqual(self.run_case(1, raw_events='[{"id":"A","id":"B"}]')["decision"], "ERROR")

    def test_large_input(self):
        self.assertEqual(self.run_case(1, raw_events=" " * (128*1024+1))["decision"], "ERROR")

if __name__ == "__main__":
    unittest.main()
