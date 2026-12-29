"""Auditoria local de contratos versionados: subconjunto intencional de JSON."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

MAX_BYTES = 128 * 1024

class Invalid(ValueError):
    pass

def unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise Invalid(f"chave JSON repetida: {key}")
        result[key] = val
    return result

def reject_constant(token):
    raise Invalid(f"constante JSON inválida: {token}")

def load(path):
    with Path(path).open("rb") as src:
        raw = src.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise Invalid("arquivo excede limite")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=reject_constant)

def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def obj(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise Invalid(f"{label}: formato inválido")

def nonempty(value):
    return isinstance(value, str) and bool(value.strip())

def allowed(value, spec):
    if value is None:
        return spec["nullable"]
    kind = spec["type"]
    if kind == "integer":
        return type(value) is int
    if kind == "boolean":
        return type(value) is bool
    if kind == "string":
        return isinstance(value, str)
    return False

def parse_contracts(entries):
    if not isinstance(entries, list) or not entries:
        raise Invalid("contratos: esperado array não vazio")
    versions = {}
    for idx, version in enumerate(entries, 1):
        obj(version, {"version", "fields"}, "contrato")
        if type(version["version"]) is not int or version["version"] != idx:
            raise Invalid("versões devem ser inteiros consecutivos desde 1")
        fields = version["fields"]
        if not isinstance(fields, dict) or not fields:
            raise Invalid("fields deve ser objeto não vazio")
        for name, spec in fields.items():
            if not nonempty(name):
                raise Invalid("nome de campo vazio")
            obj(spec, {"type", "required", "nullable"}, f"campo {name}")
            if spec["type"] not in ("integer", "boolean", "string"):
                raise Invalid(f"tipo desconhecido: {name}")
            if type(spec["required"]) is not bool or type(spec["nullable"]) is not bool:
                raise Invalid(f"flags inválidas: {name}")
        versions[idx] = fields
    return versions

def changes(old, new):
    issues = []
    for key in sorted(old):
        if key not in new:
            issues.append((key, "removed"))
            continue
        before, after = old[key], new[key]
        if before["type"] != after["type"]:
            issues.append((key, "type_changed"))
        if not before["required"] and after["required"]:
            issues.append((key, "optional_to_required"))
        if before["nullable"] and not after["nullable"]:
            issues.append((key, "nullable_to_nonnullable"))
    for key in sorted(set(new) - set(old)):
        if new[key]["required"]:
            issues.append((key, "new_required"))
    return [{"field": field, "reason": reason} for field, reason in issues]

def validate(payload, fields):
    if not isinstance(payload, dict):
        return ["payload_not_object"]
    issues = []
    for key in sorted(set(payload) - set(fields)):
        issues.append(f"unknown:{key}")
    for key, spec in sorted(fields.items()):
        if key not in payload:
            if spec["required"]:
                issues.append(f"missing:{key}")
        elif not allowed(payload[key], spec):
            issues.append(f"type_or_null:{key}")
    return issues

def audit(contracts, events):
    versions = parse_contracts(contracts)
    if not isinstance(events, list):
        raise Invalid("eventos: esperado array")
    latest = max(versions)
    transitions = []
    for v in range(2, latest + 1):
        issues = changes(versions[v-1], versions[v])
        transitions.append({"from": v-1, "to": v, "issues": issues})
    schema_ok = not any(t["issues"] for t in transitions)

    errors, seen, conflicts, duplicates = [], {}, set(), 0
    signatures = set()
    for index, event in enumerate(events):
        obj(event, {"id", "version", "payload"}, f"evento {index}")
        eid, version, payload = event["id"], event["version"], event["payload"]
        if not nonempty(eid):
            raise Invalid(f"evento {index}: id inválido")
        if type(version) is not int or version not in versions:
            reason = ["unknown_version"]
        else:
            reason = validate(payload, versions[version])
            if not reason and schema_ok:
                reason = validate(payload, versions[latest])
        if reason:
            errors.append({"id": eid, "reasons": reason})
        # Duplicate IDs compare the complete event; even malformed payloads
        # cannot be silently discarded when they conflict.
        raw = canonical(event)
        signature = (eid, raw)
        if signature in signatures:
            duplicates += 1
        signatures.add(signature)
        if eid in seen and seen[eid] != raw:
            conflicts.add(eid)
        else:
            seen[eid] = raw

    blocked = not schema_ok or bool(errors) or bool(conflicts)
    # Return no replay records when any defect exists. Missing optional
    # fields stay missing; explicit null stays explicit.
    rows = ([] if blocked else [
        {"id": eid, "source_version": parsed["version"],
         "target_version": latest, "payload": parsed["payload"]}
        for eid in sorted(seen) for parsed in [json.loads(seen[eid])]
    ])
    errors.sort(key=canonical)
    result = {"decision": "BLOCK" if blocked else "PASS",
              "latest_version": latest, "schema_digest": digest(contracts),
              "transitions": transitions, "invalid_events": errors,
              "conflicting_ids": sorted(conflicts), "duplicate_events": duplicates,
              "input_events": len(events), "unique_ids": len(seen),
              "replay": rows, "replay_digest": None if blocked else digest(rows)}
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contracts")
    parser.add_argument("events")
    args = parser.parse_args()
    try:
        result = audit(load(args.contracts), load(args.events))
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(json.dumps({"decision": "ERROR", "error": str(exc)},
                         ensure_ascii=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True))
    return 2 if result["decision"] == "BLOCK" else 0

if __name__ == "__main__":
    sys.exit(main())
