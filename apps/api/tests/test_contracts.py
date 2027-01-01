import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT / "contracts"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


SCHEMAS = {p.name: _load(p) for p in CONTRACTS.glob("*.schema.json")}
REGISTRY = Registry().with_resources(
    (name, Resource.from_contents(schema)) for name, schema in SCHEMAS.items()
)


def check(name: str, value) -> None:
    Draft202012Validator(SCHEMAS[f"{name}.schema.json"], registry=REGISTRY).validate(value)


@pytest.fixture
def report():
    return _load(CONTRACTS / "examples/report.json")


@pytest.fixture
def findings():
    return _load(CONTRACTS / "examples/findings.json")


def test_examples_follow_the_schemas(report, findings):
    for schema in SCHEMAS.values():
        Draft202012Validator.check_schema(schema)
    check("protected-upload", _load(CONTRACTS / "examples/protected-upload.json"))
    check("report", report)
    for finding in findings:
        check("finding", finding)


def test_there_is_one_example_of_each_kind(findings):
    kinds = SCHEMAS["finding.schema.json"]["properties"]["kind"]["enum"]
    assert sorted(f["kind"] for f in findings) == sorted(kinds)


def test_every_number_in_the_report_text_is_a_known_fact(report):
    known = {f"{f['id']}#{fact['id']}" for f in report["findings"] for fact in f["facts"]}
    texts = [report["headline"], report["summary"], *report["next_steps"]]
    for block in report["blocks"]:
        texts += [block["title"], block["text"]]
    cited = {ref for text in texts for ref in re.findall(r"\{\{(.+?)\}\}", text)}
    assert cited
    assert cited <= known
    assert {b["finding_id"] for b in report["blocks"]} == {f["id"] for f in report["findings"]}


def test_a_typed_number_is_refused(report):
    report["blocks"][0]["text"] = "A nota cai depois de 10 dias."
    with pytest.raises(ValidationError):
        check("report", report)


def test_a_chart_of_the_wrong_type_is_refused(findings):
    findings[0]["chart"]["type"] = "line"
    with pytest.raises(ValidationError):
        check("finding", findings[0])


def test_a_difference_between_groups_needs_its_range(findings):
    finding = next(f for f in findings if f["kind"] == "group_difference")
    del finding["chart"]["data"][0]["low"]
    with pytest.raises(ValidationError):
        check("finding", finding)


def test_example_facts_match_the_answer_key(findings):
    truth = _load(ROOT / "examples/vaga-lume/truth.json")
    for expected in truth["findings"]:
        facts = next(f for f in findings if f["kind"] == expected["kind"])["facts"]
        values = {fact["value"] for fact in facts}
        numbers = {v for v in expected["expect"].values() if isinstance(v, (int, float))}
        assert numbers <= values, expected["kind"]


def test_examples_carry_no_personal_data():
    people = (ROOT / "apps/web/public/samples/vaga-lume/clientes.csv").read_text(encoding="utf-8")
    rows = [line.split(";") for line in people.splitlines()[1:]]
    personal = {value for row in rows for value in row[1:5]}
    for path in (CONTRACTS / "examples").glob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert not [value for value in personal if value in text]
