import csv
import io
import json
import logging
import os
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pytest
from django.core.checks import run_checks
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import ActionCost, User
from core.models import ProtectedTable, ProtectedUpload, RateLimitEvent
from core.services.cleanup import cleanup_expired_uploads
from core.services.personal_data import find_personal_data
from core.services.protected_upload import load_protected_tables

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / "apps/web/public/samples/vaga-lume"
CASES = json.loads((Path(__file__).parent / "personal_data_cases.json").read_text("utf-8"))

CPF = "529.982.247-25"


def column(name, kind="text", protection=None):
    return {"name": name, "type": kind, "protection": protection}


def table(table_id, rows, columns, **changes):
    """Manifest entry and CSV of one table."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows([[c["name"] for c in columns], *rows])
    entry = {
        "id": table_id,
        "source": {"file_name": f"{table_id}.csv", "sheet": None},
        "n_rows": len(rows),
        "columns": columns,
        "dropped_columns": [],
    }
    return {**entry, **changes}, out.getvalue()


def people(**changes):
    return table(
        "clientes",
        [["C1", "Pessoa 0001", "2026-01-05"], ["C2", "Pessoa 0002", ""]],
        [
            column("id"),
            column("nome", protection={"kind": "name", "masked_values": 2}),
            column("cadastro", "date"),
        ],
        **changes,
    )


def send(client, *tables, **extra):
    manifest = {"version": 1, "tables": [entry for entry, _ in tables]}
    files = {
        entry["id"]: SimpleUploadedFile(f"{entry['id']}.csv", text.encode(), "text/csv")
        for entry, text in tables
    }
    data = {"manifest": json.dumps(manifest), **files, **extra}
    return client.post("/api/uploads/", data, format="multipart")


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.LOCAL_STORAGE_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def user(db):
    ActionCost.objects.get_or_create(action="analysis.upload", defaults={"cost": 1})
    return User.objects.create_user(email="dona@example.com")


@pytest.fixture
def owner(user):
    client = APIClient()
    token = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def visitor(db):
    return APIClient()


@pytest.fixture
def vaga_lume():
    """The six tables of the contract example, masked here as the browser does."""
    manifest = json.loads((ROOT / "contracts/examples/protected-upload.json").read_text("utf-8"))
    read = {"sep": ";", "decimal": ",", "dtype": {"cpf": str}}
    data = {n: pd.read_csv(SAMPLES / f"{n}.csv", **read) for n in
            ("clientes", "pedidos", "itens", "pagamentos")}
    data |= pd.read_excel(SAMPLES / "produtos.xlsx", sheet_name=None)
    labels = {"name": "Pessoa", "cpf": "CPF", "email": "E-mail", "phone": "Telefone"}
    tables = []
    for entry in manifest["tables"]:
        df = data[entry["id"]][[c["name"] for c in entry["columns"]]].copy()
        for c in entry["columns"]:
            values = df[c["name"]]
            if c["protection"]:
                codes = pd.factorize(values)[0] + 1
                df[c["name"]] = [f"{labels[c['protection']['kind']]} {n:04d}" for n in codes]
            elif c["type"] == "date":
                df[c["name"]] = pd.to_datetime(values, format="%d/%m/%Y").dt.date
            elif c["type"] == "integer":
                df[c["name"]] = values.astype("Int64")
        tables.append((entry, df.to_csv(index=False, lineterminator="\n")))
    return tables


def test_stores_the_six_tables_and_gives_them_back_typed(visitor, vaga_lume, storage):
    resp = send(visitor, *vaga_lume)
    assert resp.status_code == 201, resp.json()
    truth = json.loads((ROOT / "examples/vaga-lume/truth.json").read_text("utf-8"))
    assert {t["id"]: t["n_rows"] for t in resp.json()["tables"]} == truth["tables"]
    assert len(list(storage.iterdir())) == 6

    tables = load_protected_tables(ProtectedUpload.objects.get(pk=resp.json()["id"]))
    assert {name: len(df) for name, df in tables.items()} == truth["tables"]
    orders = tables["pedidos"]
    assert orders.dtypes.astype(str).to_dict() == {
        "id_pedido": "str",
        "id_cliente": "str",
        "data": orders["data"].dtype.name,
        "canal": "str",
        "dias_entrega": "Int64",
        "nota": "Int64",
    }
    assert orders["data"].dtype.kind == "M"
    assert orders["nota"].isna().sum() == truth["empty_ratings"]
    assert tables["itens"]["preco_unitario"].dtype == "float64"
    for left, right in truth["links"][1:]:
        (lt, lc), (rt, rc) = left.split("."), right.split(".")
        assert tables[lt][lc].isin(tables[rt][rc]).all()


def test_types_survive_the_round_trip(visitor):
    columns = [
        *[column("texto"), column("inteiro", "integer"), column("decimal", "decimal")],
        *[column("dia", "date"), column("hora", "datetime"), column("ok", "boolean")],
    ]
    rows = [
        ["NA", "-5", "-1.50", "2026-01-05", "2026-01-05T10:20:30", "true"],
        ["'=SOMA(A1)", "123456789012345", "0.1", "9999-12-31", "", "false"],
        ["", "", "", "", "", ""],
        ['a,"b"\nc', "0", "1e3".replace("e3", "000"), "1900-01-01", "", "true"],
    ]
    resp = send(visitor, table("t", rows, columns), table("s", [["1"], [""]], [column("x", "integer")]))
    assert resp.status_code == 201, resp.json()
    tables = load_protected_tables(ProtectedUpload.objects.get())
    df = tables["t"]
    assert df["texto"].tolist()[:2] == ["NA", "=SOMA(A1)"]
    assert df["texto"].tolist()[3] == 'a,"b"\nc'
    assert df["inteiro"].tolist()[:2] == [-5, 123456789012345]
    assert df["decimal"].tolist()[:2] == [-1.5, 0.1]
    assert df["dia"].dt.year.tolist()[:2] == [2026, 9999]
    assert df["hora"][0] == pd.Timestamp("2026-01-05 10:20:30")
    assert df["ok"].tolist()[:2] == [True, False]
    assert df.iloc[2].isna().all()
    assert tables["s"]["x"].isna().tolist() == [False, True]


@pytest.mark.parametrize(("kind", "text"), CASES["found"])
def test_second_barrier_finds(kind, text):
    assert find_personal_data(text) == kind


@pytest.mark.parametrize("text", CASES["clean"])
def test_second_barrier_ignores(text):
    assert find_personal_data(text) is None


def test_second_barrier_is_fast_on_a_long_text():
    assert find_personal_data("a" * 300_000 + "@") is None
    assert find_personal_data("1" * 300_000) is None


@pytest.mark.parametrize(
    ("where", "value", "tables"),
    [
        ("table", CPF, lambda v: [table("t", [["a"], [v]], [column("x")])]),
        ("table", "52998224725", lambda v: [table("t", [[v]], [column("x", "integer")])]),
        ("table", "ana@example.com", lambda v: [people(), table("t", [[f"Ana {v}"]], [column("x")])]),
        ("manifest", "11.222.333/0001-81", lambda v: [table("t", [["a"]], [column(v)])]),
        ("manifest", CPF, lambda v: [people(source={"file_name": f"{v}.csv", "sheet": None})]),
        ("manifest", "52998224725", lambda v: [table(f"t_{v}", [["a"]], [column("x")])]),
        (
            "manifest",
            "ana@example.com",
            lambda v: [people(dropped_columns=[{"name": v, "reason": "free_text"}])],
        ),
    ],
)
def test_refuses_personal_data_without_repeating_it(visitor, storage, caplog, where, value, tables):
    with caplog.at_level(logging.DEBUG):
        resp = send(visitor, *tables(value))
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "personal_data_found"
    assert body["details"]["where"] == where
    logged = "".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "upload.personal_data" in logged
    for text in (resp.content.decode(), logged):
        assert value not in text
    assert not ProtectedUpload.objects.exists()
    assert not list(storage.iterdir())


@pytest.mark.parametrize(
    ("code", "tables"),
    [
        # Each one is the good table with a single thing wrong.
        ("invalid_manifest", lambda e, t: [({**e, "extra": 1}, t)]),
        ("invalid_manifest", lambda e, t: [({**e, "id": "Com Espaço"}, t)]),
        ("invalid_manifest", lambda e, t: [({**e, "id": "x" * 65}, t)]),
        ("invalid_manifest", lambda e, t: [({**e, "columns": [e["columns"][0]] * 3}, t)]),
        ("invalid_manifest", lambda e, t: [({**e, "source": {"file_name": "\0", "sheet": None}}, t)]),
        ("invalid_table", lambda e, t: [({**e, "n_rows": 3}, t)]),
        ("invalid_table", lambda e, t: [(e, t.replace("id,", "outro,"))]),
        ("invalid_table", lambda e, t: [(e, t + "C3,Pessoa 0003\n")]),
        ("invalid_table", lambda e, t: [(e, t.replace("2026-01-05", "05/01/2026"))]),
        ("invalid_table", lambda e, t: [(e, t.replace("2026-01-05", "2026-02-30"))]),
        ("invalid_table", lambda e, t: [(e, t.replace("Pessoa 0002", "Ana Lima"))]),
        ("invalid_table", lambda e, t: [(e, t.replace("C2", "=1+1"))]),
        ("invalid_table", lambda e, t: [(e, t.replace("C2", '"C2'))]),
    ],
)
def test_refuses_what_does_not_match_the_contract(visitor, storage, code, tables):
    resp = send(visitor, *tables(*people()))
    assert (resp.status_code, resp.json()["code"]) == (400, code)
    assert "Ana" not in resp.content.decode()
    assert not list(storage.iterdir())


def test_the_answer_for_a_bad_manifest_does_not_quote_it(visitor):
    entry, text = people()
    entry["columns"][0]["type"] = "Ana Lima"
    resp = send(visitor, (entry, text))
    assert resp.json()["details"] == {"path": "$.tables[0].columns[0].type"}
    assert "Ana" not in resp.content.decode()


def test_accepts_each_reason_to_leave_a_column_out(visitor):
    reasons = ("free_text", "personal_data", "empty")
    dropped = [{"name": reason, "reason": reason} for reason in reasons]
    assert send(visitor, people(dropped_columns=dropped)).status_code == 201
    dropped[0]["reason"] = "outro"
    assert send(visitor, people(dropped_columns=dropped)).json()["code"] == "invalid_manifest"


def test_refuses_parts_that_are_not_in_the_manifest(visitor):
    extra = SimpleUploadedFile("original.csv", b"nome\nAna\n")
    assert send(visitor, people(), original=extra).json()["code"] == "tables_mismatch"
    assert send(visitor, people(), nota="oi").json()["code"] == "invalid_manifest"
    empty = visitor.post("/api/uploads/", {}, format="multipart")
    assert (empty.status_code, empty.json()["code"]) == (400, "invalid_manifest")
    many = [table(f"t{i}", [["1"]], [column("x")]) for i in range(51)]
    assert send(visitor, *many).json()["code"] == "too_many_tables"
    too_many_parts = [table(f"t{i}", [["1"]], [column("x")]) for i in range(101)]
    assert send(visitor, *too_many_parts).json()["code"] == "too_many_tables"


def test_limits_of_the_plan_count_all_tables_together(visitor, owner, user, settings):
    settings.ANONYMOUS_MAX_ROWS = 3
    assert send(visitor, people()).status_code == 201
    both = [people(), people(id="outros")]
    assert send(visitor, *both).json()["code"] == "too_many_rows"
    # The same upload fits in the plan of who has an account.
    assert send(owner, *both).status_code == 201

    tier = user.credit_account.tier
    tier.max_rows = 3
    tier.save()
    assert send(owner, *both).json()["code"] == "too_many_rows"

    settings.ANONYMOUS_MAX_UPLOAD_MB = 0
    assert send(visitor, people()).json()["code"] == "file_too_large"
    settings.ANONYMOUS_MAX_UPLOAD_MB = 1
    big = table("t", [["x" * 1000]] * 1100, [column("a")])
    assert send(visitor, big).json()["code"] == "file_too_large"


def test_hourly_limit_is_shared_with_the_upload_of_one_file(visitor, settings):
    settings.RATE_LIMIT_ANON_UPLOAD_PER_HOUR = 2
    RateLimitEvent.objects.create(scope="anon_upload", key="127.0.0.1")
    assert send(visitor, people()).status_code == 201
    resp = send(visitor, people())
    assert (resp.status_code, resp.json()["code"]) == (429, "rate_limited")


def test_an_upload_costs_the_same_as_before(owner, user, storage):
    account = user.credit_account
    before = account.balance
    assert send(owner, people()).status_code == 201
    account.refresh_from_db()
    assert account.balance == before - 1

    account.balance = 0
    account.save()
    resp = send(owner, people())
    assert resp.status_code == 402
    assert resp.json()["details"] == {"required": 1, "balance": 0}
    assert ProtectedUpload.objects.count() == 1
    assert len(list(storage.iterdir())) == 1


def test_a_failure_while_storing_leaves_no_file_behind(visitor, storage, monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("database is down")

    monkeypatch.setattr(ProtectedTable.objects, "create", fail)
    visitor.raise_request_exception = False
    assert send(visitor, people()).status_code == 500
    assert not list(storage.iterdir())
    assert not ProtectedUpload.objects.exists()


def test_everyone_has_a_deadline(visitor, owner, settings):
    def time_left(client):
        upload = ProtectedUpload.objects.get(pk=send(client, people()).json()["id"])
        return upload.expires_at - timezone.now()

    minute = timedelta(minutes=1)
    assert abs(time_left(visitor) - timedelta(hours=24)) < minute
    assert abs(time_left(owner) - timedelta(days=7)) < minute
    settings.PROTECTED_UPLOAD_TTL_DAYS = 2
    assert abs(time_left(owner) - timedelta(days=2)) < minute


def test_expired_tables_are_deleted_for_everyone_and_the_others_stay(
    visitor, owner, storage
):
    ids = [send(client, people()).json()["id"] for client in (visitor, owner, owner)]
    late = timezone.now() - timedelta(minutes=1)
    ProtectedUpload.objects.filter(pk__in=ids[:2]).update(expires_at=late)
    expired = ProtectedUpload.objects.get(pk=ids[1])
    with pytest.raises(ValueError, match="prazo"):
        load_protected_tables(expired)

    # The cleanup also deletes old files that no record points to. These are old, but valid.
    for path in storage.iterdir():
        os.utime(path, (0, 0))
    assert cleanup_expired_uploads() == 2
    assert [str(u.pk) for u in ProtectedUpload.objects.all()] == ids[2:]
    assert len(list(storage.iterdir())) == 1
    kept = load_protected_tables(ProtectedUpload.objects.get())
    assert len(kept["clientes"]) == 2


def test_a_large_table_arrives_whole(owner):
    # Above 2.5 MB Django keeps the file on disk instead of in memory.
    rows = [[f"SKU-{i:06d}", "x" * 80] for i in range(40_000)]
    resp = send(owner, table("t", rows, [column("sku"), column("nome")]))
    assert resp.status_code == 201, resp.json()
    df = load_protected_tables(ProtectedUpload.objects.get())["t"]
    assert len(df) == 40_000
    assert df["sku"].iloc[-1] == "SKU-039999"


def test_a_missing_schema_stops_the_deploy(settings, tmp_path):
    assert not [e for e in run_checks() if e.id == "core.E001"]
    settings.PROTECTED_UPLOAD_SCHEMA = tmp_path / "nada.json"
    assert [e for e in run_checks() if e.id == "core.E001"]


def test_the_image_has_the_schema_where_the_api_looks_for_it(settings):
    dockerfile = (ROOT / "apps/api/Dockerfile").read_text("utf-8")
    assert "COPY contracts /opt/drop/contracts\n" in dockerfile
    assert "WORKDIR /opt/drop/apps/api\n" in dockerfile
    place = settings.PROTECTED_UPLOAD_SCHEMA.relative_to(settings.BASE_DIR.parents[1])
    assert place == Path("contracts/protected-upload.schema.json")
