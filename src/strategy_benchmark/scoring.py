"""Deterministic scorers. Expected answers never go to a strategy."""
import json
import math

from .contracts import Score


def reject_constant(token):
    raise ValueError(f"Non-JSON constant: {token}")


def finite_float(token):
    value = float(token)
    return value if math.isfinite(value) else reject_constant(token)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key}")
        result[key] = value
    return result


def parse_answer(value, format):
    if value is None or format == "text":
        return value
    text = value.strip()
    if text.startswith(("```json\n", "```\n")) and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    try:
        decoded = json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_object,
                             parse_float=finite_float)
    except (ValueError, RecursionError):
        return None
    return decoded if isinstance(decoded, dict) else None


def comparable(value):
    """Preserve JSON types while ignoring whitespace and equivalent numbers."""
    if isinstance(value, str):
        return ("string", " ".join(value.split()))
    if value is None or isinstance(value, bool):
        return ("literal", value)
    if isinstance(value, int) or isinstance(value, float) and math.isfinite(value):
        return ("number", value)
    if isinstance(value, list):
        return ("list", tuple(comparable(v) for v in value))
    if isinstance(value, dict):
        return ("object", tuple((k, comparable(v)) for k, v in sorted(value.items())))
    raise ValueError(f"Unsupported value type: {type(value).__name__}")


def exact(task, expected, answer):
    return Score(int(answer is not None and comparable(answer) == comparable(expected)), 1)


def leaves(value, path=()):
    if isinstance(value, dict) and value:
        for key, item in value.items():
            yield from leaves(item, (*path, key))
    elif isinstance(value, list) and value:
        for index, item in enumerate(value):
            yield from leaves(item, (*path, index))
    else:
        yield path, value


def path_label(path):
    return json.dumps(path, ensure_ascii=False)


def tree(paths):
    """Reconstruct a JSON answer using paths that reached consensus."""
    if () in paths:
        return paths[()]
    groups = {}
    for (key, *rest), value in paths.items():
        groups.setdefault(key, {})[tuple(rest)] = value
    if not groups:
        return {}
    if all(isinstance(key, int) for key in groups):
        items = [None] * (max(groups) + 1)
        for key, group in groups.items():
            items[key] = tree(group)
        return items
    return {key: tree(group) for key, group in groups.items() if isinstance(key, str)}


def leaf_score(task, expected, answer, normalize):
    if not isinstance(expected, dict) or not expected:
        raise ValueError(f"{task.id}: extraction requires a nonempty object")
    truth = dict(leaves(expected))
    values = dict(leaves(answer)) if isinstance(answer, dict) and answer else {}
    correct, wrong, missing = [], {}, []
    for path, want in truth.items():
        label = path_label(path)
        if path not in values or values[path] is None:
            missing.append(label)
        elif normalize(path, values[path]) == normalize(path, want):
            correct.append(label)
        else:
            wrong[label] = {"expected": want, "actual": values[path]}
    extra = sorted(path_label(p) for p in values.keys() - truth.keys() if values[p] is not None)
    return Score(len(correct), len(truth) + len(extra),
                 {"correct": correct, "wrong": wrong, "missing": missing, "extra": extra,
                  "expected_fields": len(truth)})


def nested_fields(task, expected, answer):
    return leaf_score(task, expected, answer, lambda path, value: comparable(value))


def invoice(task, expected, answer):
    """Invoice v1: normalize explicit amount fields and calendar dates only."""
    import re
    from datetime import date, datetime
    from decimal import Decimal, InvalidOperation

    def normalize(path, value):
        key = path[-1]
        if isinstance(value, str) and (key in {"issue_date", "due_date", "delivery_by"}):
            v = value.strip()
            try:
                return ("date", date.fromisoformat(v))
            except ValueError:
                try:
                    return ("date", datetime.strptime(v, "%d/%m/%Y").date())
                except ValueError:
                    return comparable(value)
        if isinstance(key, str) and (key.endswith(("_ils", "_percent")) or key == "quantity"):
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                return comparable(value)
            v = str(value).strip()
            v = re.sub(r'\s*(?:₪|ש"ח|ILS|%)\s*$', '', v).removeprefix("₪").strip()
            if re.fullmatch(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", v):
                try:
                    return ("amount", Decimal(v.replace(",", "")))
                except InvalidOperation:
                    pass
        return comparable(value)
    return leaf_score(task, expected, answer, normalize)


BUILTINS = {"exact": exact, "fields": nested_fields, "invoice-fields-v1": invoice}
