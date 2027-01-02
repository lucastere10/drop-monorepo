import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import ActionCost, User
from core.models import ProtectedUpload, Report
from core.services.cleanup import cleanup_expired_uploads
from core.services.findings.engine import Analysis
from core.services.report import check, template
from core.services.report.compose import compose
from core.services.report.facts import Aliases, fill, show
from tests.masked import masked_vaga_lume, people, send
from tests.test_contracts import check as follows_contract
from workers.models import Job
from workers.services.runner import run_job


class FakeAI:
    """Answers in order, and keeps what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def complete(self, request):
        self.requests.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        content = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return {"content": content, "provider": "fake", "model": "fake"}


def finding(**changes):
    return {
        "version": 1,
        "id": "threshold:pedidos.dias_entrega>pedidos.nota",
        "kind": "threshold",
        "columns": [
            {"table": "pedidos", "name": "dias_entrega", "role": "measure"},
            {"table": "pedidos", "name": "nota", "role": "measure"},
        ],
        "strength": 0.8,
        "p_value": 0.001,
        "n": 3680,
        "facts": [
            {"id": "cut", "label": "Limite de dias", "value": 10, "format": "integer"},
            {"id": "until", "label": "Nota até o limite", "value": 4.54, "format": "decimal"},
            {"id": "after", "label": "Nota acima do limite", "value": 2.16, "format": "decimal"},
            {"id": "share", "label": "Parte", "value": 57.2, "format": "percent"},
            {"id": "money", "label": "Receita", "value": 480509.02, "format": "currency"},
        ],
        "chart": {
            "type": "strip",
            "x": {"label": "Dias de entrega", "format": "integer"},
            "y": {"label": "Nota", "format": "integer"},
            "data": [{"x": 1, "y": 5, "value": 3}],
            "marks": [],
        },
        "caveats": ["not_a_cause"],
        **changes,
    }


HEALTH = {"grade": "A", "reason": "Nada errado.", "passed": [], "not_checked": []}

GOOD = {
    "manchete": "Entregas lentas vêm com notas menores",
    "resumo": "A nota cai de {{F1.until}} para {{F1.after}} quando o pedido demora.",
    "blocos": [
        {
            "achado": "F1",
            "titulo": "Depois de certo ponto, a nota cai",
            "texto": "Até {{F1.cut}} dias, a nota média é {{F1.until}}. Depois, é {{F1.after}}.",
        }
    ],
    "proximos_passos": ["Rever as entregas mais lentas."],
}


def with_text(text):
    return {**GOOD, "blocos": [{**GOOD["blocos"][0], "texto": text}]}


# --- the check --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("A nota cai depois de 10 dias.", "Número digitado: 10"),
        ("Cai para 2,16 em média.", "Número digitado: 2,16"),
        ("A nota cai pela metade.", "Número por extenso: metade"),
        ("Depois de dez dias, a nota cai.", "Número por extenso: dez"),
        ("A nota é {{F1.nada}}.", "não existe"),
        ("A nota é {{F9.cut}}.", "marca mal escrita"),
        ("Quando dias_entrega passa do limite, cai.", "Nome técnico"),
        ("A nota sobe de {{F1.until}} para {{F1.after}}.", "diz que o valor sobe"),
        ("A nota cai de {{F1.after}} para {{F1.until}}.", "diz que o valor cai"),
        ("palavra " * 80, "Texto longo"),
        ("Entregas lentas reduzem a nota.", "afirma causa: reduzem a"),
        ("O desconto faz subir a quantidade.", "afirma causa"),
        ("  ", "vazio"),
    ],
)
def test_refuses_what_cannot_be_trusted(text, problem):
    f = finding()
    found = check.problems(check.tidy(Aliases([f]).expand(text), [f]), [f], "text")
    assert any(problem in p for p in found), found


@pytest.mark.parametrize(
    "text",
    [
        "Até {{F1.cut}} dias, a nota é {{ F1.until }}.",
        "A nota cai de {{F1.until}} para {{F1.after}} depois do limite.",
        "A nota sobe de {{F1.after}} para {{F1.until}} com entrega rápida.",
        "Um cliente em cada pedido, e uma nota por vez.",
        "A nota cai com a demora, e o Sul reduziu o prazo.",
    ],
)
def test_accepts_a_text_whose_numbers_come_from_the_data(text):
    f = finding()
    assert check.problems(check.tidy(Aliases([f]).expand(text), [f]), [f], "text") == []


def test_does_not_repeat_the_unit_of_a_number():
    f = finding()
    text = check.tidy(Aliases([f]).expand("**São** {{F1.share}}% e R$ {{F1.money}}."), [f])
    assert fill(text, [f]) == "São 57,2% e R$ 480.509."


def test_shows_values_as_people_read_them():
    assert show(1234.5, "decimal") == "1.234,5"
    assert show(6, "decimal") == "6"
    assert show(100, "integer") == "100"
    assert show(105.9, "currency") == "R$ 105,90"
    assert show("2026-06-01", "date") == "01/06/2026"


# --- the writing ------------------------------------------------------------------------------------


def test_a_good_answer_becomes_the_report():
    ai = FakeAI(GOOD)
    made = compose(ai, [finding()], [], [])
    assert made.by_ai and len(ai.requests) == 1
    follows_contract("report", made.content)
    assert fill(made.content["summary"], made.content["findings"]) == (
        "A nota cai de 4,54 para 2,16 quando o pedido demora."
    )


def test_a_typed_number_goes_back_to_the_ai_with_the_reason():
    ai = FakeAI(with_text("A nota cai depois de 12 dias."), GOOD)
    made = compose(ai, [finding()], [], [])
    assert len(ai.requests) == 2
    assert "Número digitado: 12" in ai.requests[1]["messages"][-1]["content"]
    assert "12" not in json.dumps(made.content["blocks"])
    follows_contract("report", made.content)


def test_a_block_only_talks_about_its_own_chart():
    other = finding(id="threshold:a>b")
    wrong = {**GOOD["blocos"][0], "texto": "Depois, é {{F2.after}}."}
    ai = FakeAI({**GOOD, "blocos": [wrong]}, GOOD)
    compose(ai, [finding(), other], [], [])
    assert "O texto cita F2, mas o gráfico" in ai.requests[1]["messages"][-1]["content"]


def test_a_text_that_never_passes_becomes_a_plain_sentence():
    ai = FakeAI(with_text("A nota cai depois de 12 dias."))
    made = compose(ai, [finding()], [], [])
    assert len(ai.requests) == 3
    assert made.by_ai
    assert made.content["headline"] == GOOD["manchete"]
    assert made.content["blocks"][0]["text"] == template.block(finding())[1]
    follows_contract("report", made.content)


@pytest.mark.parametrize("answer", [RuntimeError("down"), "not json", {"blocos": []}])
def test_without_an_answer_the_report_still_comes_out(answer):
    made = compose(FakeAI(answer), [finding()], [], [])
    assert not made.by_ai
    assert [b["finding_id"] for b in made.content["blocks"]] == [finding()["id"]]
    follows_contract("report", made.content)


def test_says_so_when_there_is_nothing_to_tell():
    ai = FakeAI(GOOD)
    made = compose(ai, [], [], [])
    assert made.content["blocks"] == [] and not ai.requests
    follows_contract("report", made.content)


def test_a_column_name_with_digits_does_not_break_the_report():
    chart = {**finding()["chart"], "y": {"label": "Vendas 2025", "format": "integer"}}
    made = compose(None, [finding(chart=chart)], [], [])
    follows_contract("report", made.content)
    assert "Vendas 2025" in fill(made.content["blocks"][0]["title"], made.content["findings"])


def test_every_kind_has_plain_sentences():
    with open("../../contracts/examples/findings.json", encoding="utf-8") as file:
        examples = json.load(file)
    for example in examples:
        made = compose(None, [example], [], [])
        follows_contract("report", made.content)


# --- from the upload to the link --------------------------------------------------------------------


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.LOCAL_STORAGE_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAI(GOOD)
    monkeypatch.setattr("workers.services.llm_factory.get_llm_client", lambda: fake)
    return fake


def sign_in(email="dona@example.com"):
    for action, cost in (("analysis.upload", 1), ("ai.overview", 5)):
        ActionCost.objects.get_or_create(action=action, defaults={"cost": cost})
    user = User.objects.create_user(email=email)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client, user


def make(client, tables=None):
    """An upload whose report is ready. on_commit never fires inside the test."""
    resp = send(client, *(tables or [people()]))
    assert resp.status_code == 201, resp.json()
    report = Report.objects.get(pk=resp.json()["report_id"])
    run_job(str(report.job_id))
    report.refresh_from_db()
    return report


@pytest.fixture
def vaga_lume(db, ai):
    ai.answers = [
        {
            "manchete": "O que os dados mostram",
            "resumo": "Um resumo.",
            "blocos": [
                {"achado": f"F{i}", "titulo": f"Título {'ABC'[i - 1]}", "texto": "Um texto."}
                for i in (1, 2, 3)
            ],
            "proximos_passos": ["Um passo."],
        }
    ]
    client, _ = sign_in()
    return client, make(client, masked_vaga_lume())


def test_an_upload_becomes_a_report_with_no_other_request(vaga_lume, ai):
    client, report = vaga_lume
    follows_contract("report", report.content)
    assert report.written_by_ai and report.title == "O que os dados mostram"
    assert len(report.content["quality"]) == 7
    assert report.content["health"]["hidden"] == 0
    assert report.content["overview"]["figures"][0]["value"] == 2887463.47
    assert len(report.candidates["findings"]) > len(report.content["findings"]) == 3
    body = client.get(f"/api/reports/{report.id}/").json()
    assert body["status"] == "ready" and body["content"] == report.content
    assert "candidates" not in body
    assert [r["status"] for r in client.get("/api/reports/").json()] == ["ready"]


def test_the_ai_never_sees_a_row_or_a_name(vaga_lume, ai):
    asked = json.dumps(ai.requests, ensure_ascii=False)
    rows = (people()[1] + "").split()
    assert "Pessoa 0001" not in asked and rows
    assert "example.com" not in asked


def test_says_it_is_being_written_and_when_it_failed(db, ai):
    client = APIClient()
    resp = send(client, people())
    url = f"/api/reports/{resp.json()['report_id']}/"
    assert client.get(url).json()["status"] == "writing"
    Job.objects.update(status=Job.Status.FAILED, error="Deu errado.")
    assert client.get(url).json()["status"] == "failed"
    assert client.get(url).json()["error"] == "Deu errado."
    assert client.post(f"{url}rewrite/").status_code == 202
    assert client.get(url).json()["status"] == "writing"
    assert client.post(f"{url}rewrite/").status_code == 409


def test_gives_the_credits_back_when_the_ai_did_not_write(db, ai, monkeypatch):
    client, user = sign_in()
    before = user.credit_account.balance
    monkeypatch.setattr(
        "core.services.findings.analyze",
        lambda *a: Analysis([finding()], [], 1, HEALTH),
    )
    ai.answers = [RuntimeError("down")]
    report = make(client)
    user.credit_account.refresh_from_db()
    assert not report.written_by_ai
    assert user.credit_account.balance == before - 1


def test_keeps_nothing_when_there_are_no_credits_for_the_report(db, ai):
    client, user = sign_in()
    type(user.credit_account).objects.filter(user=user).update(balance=3)
    resp = send(client, people())
    assert resp.status_code == 402
    assert resp.json()["details"] == {"required": 5, "balance": 3}
    assert not Report.objects.exists() and not ProtectedUpload.objects.exists()
    user.credit_account.refresh_from_db()
    assert user.credit_account.balance == 3


def test_moves_and_removes_blocks_and_undoes(vaga_lume):
    client, report = vaga_lume
    url = f"/api/reports/{report.id}/"
    assert client.get(url).json()["can_undo"] is False
    body = client.patch(url, {"blocks": ["b3", "b1"]}, format="json").json()
    assert [b["id"] for b in body["content"]["blocks"]] == ["b3", "b1"]
    assert len(body["content"]["findings"]) == 2
    follows_contract("report", body["content"])
    for wrong in (["b9"], ["b1", "b1"], "b1", [1]):
        assert client.patch(url, {"blocks": wrong}, format="json").status_code == 400
    body = client.post(f"{url}undo/").json()
    assert [b["id"] for b in body["content"]["blocks"]] == ["b1", "b2", "b3"]
    assert len(body["content"]["findings"]) == 3
    assert client.post(f"{url}undo/").status_code == 400


def test_a_summary_keeps_its_numbers_when_their_block_leaves(db, ai, monkeypatch):
    other = finding(id="threshold:a>b")
    monkeypatch.setattr(
        "core.services.findings.analyze",
        lambda *a: Analysis([finding(), other], [], 1, HEALTH),
    )
    second = {"achado": "F2", "titulo": "Outro", "texto": "Outro texto."}
    ai.answers = [{**GOOD, "blocos": [*GOOD["blocos"], second]}]
    client = APIClient()
    report = make(client)
    url = f"/api/reports/{report.id}/"
    content = client.patch(url, {"blocks": ["b2"]}, format="json").json()["content"]
    follows_contract("report", content)
    assert "{{" not in fill(content["summary"], content["findings"])


def test_the_link_shows_only_the_report(vaga_lume):
    client, report = vaga_lume
    url = f"/api/reports/{report.id}/"
    token = client.patch(url, {"is_public": True}, format="json").json()["share_token"]
    visitor = APIClient()
    shared = visitor.get(f"/api/share/reports/{token}/")
    assert set(shared.json()) == {"title", "source", "content", "created_at"}
    follows_contract("report", shared.json()["content"])
    # Which rows have a problem is for who will correct them.
    assert any("rows" in issue for issue in client.get(url).json()["content"]["quality"])
    assert not any("rows" in issue for issue in shared.json()["content"]["quality"])
    assert visitor.get(url).status_code == 404
    assert client.patch(url, {"is_public": False}, format="json").json()["share_token"] == ""
    assert visitor.get(f"/api/share/reports/{token}/").status_code == 404


def test_another_person_reaches_nothing(vaga_lume):
    _, report = vaga_lume
    other, _ = sign_in("outra@example.com")
    url = f"/api/reports/{report.id}/"
    assert other.get(url).status_code == 404
    assert other.patch(url, {"is_public": True}, format="json").status_code == 404
    assert other.delete(url).status_code == 404
    for action in ("undo", "rewrite", "claim"):
        assert other.post(f"{url}{action}/").status_code == 404
    assert other.get("/api/reports/").json() == []


def test_signing_in_keeps_the_report_made_without_an_account(db, ai):
    report = make(APIClient())
    assert report.expires_at == report.upload.expires_at
    client, user = sign_in()
    assert client.post(f"/api/reports/{report.id}/claim/").status_code == 200
    report.refresh_from_db()
    assert report.user == user and report.expires_at is None
    assert report.upload.expires_at > timezone.now() + timedelta(days=6)
    assert APIClient().get(f"/api/reports/{report.id}/").status_code == 404


def test_the_report_outlives_the_tables_of_who_has_an_account(vaga_lume, storage):
    client, report = vaga_lume
    ProtectedUpload.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    cleanup_expired_uploads()
    assert not list(storage.iterdir())
    body = client.get(f"/api/reports/{report.id}/").json()
    assert body["status"] == "ready" and body["has_data"] is False


def test_without_an_account_both_go_after_a_day(db, ai, storage):
    make(APIClient())
    past = timezone.now() - timedelta(minutes=1)
    ProtectedUpload.objects.update(expires_at=past)
    Report.objects.update(expires_at=past)
    cleanup_expired_uploads()
    assert not Report.objects.exists() and not list(storage.iterdir())


def test_deleting_a_report_deletes_its_tables(vaga_lume, storage):
    client, report = vaga_lume
    assert client.delete(f"/api/reports/{report.id}/").status_code == 204
    assert not ProtectedUpload.objects.exists() and not list(storage.iterdir())
