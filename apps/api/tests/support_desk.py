"""A second made-up company, unlike Vaga-lume in names, language, keys, periods and patterns.

A help desk with whole-number ids called `id` in every table, seven months of data (so weeks, not
months) and patterns that the lamp store does not have: a cut in a decimal column, a relation that
goes down and lives in a linked table, a rise instead of a fall, and a country that waits longer.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

START = date(2025, 3, 3)
WEEKS = 30
CHAT_OPENS = date(2025, 7, 7)
NEW_TOOL = date(2025, 8, 4)
SLOW_MINUTES = 37.5
FAR_COUNTRY = "Peru"


def build(seed: int = 11) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    n = 5000
    agents = pd.DataFrame(
        {
            "id": np.arange(1, 41),
            "agent name": [f"Agent {chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(40)],
            "squad": np.resize(["Day", "Evening", "Night", "Weekend"], 40),
            "seniorityYears": rng.permutation(np.repeat(np.arange(1, 11), 4)),
        }
    )
    companies = pd.DataFrame(
        {
            "id": np.arange(1, 301),
            "company": [f"Company {i:03d}" for i in range(1, 301)],
            "segment": rng.choice(["Startup", "Retail", "Enterprise"], 300, p=[0.45, 0.35, 0.2]),
            "country": rng.choice(["Brazil", "Chile", "Peru", "Mexico"], 300),
        }
    )
    companies.loc[companies.index[companies.country == "Brazil"][:12], "country"] = "BRAZIL"

    opened = [START + timedelta(days=int(d)) for d in rng.integers(0, WEEKS * 7, n)]
    opened[0], opened[1] = START, START + timedelta(days=WEEKS * 7 - 1)
    late = np.array([d >= CHAT_OPENS for d in opened])
    channel = np.where(
        rng.random(n) < np.where(late, 0.4, 0.08), "chat", rng.choice(["email", "phone"], n)
    )
    agent, company = rng.integers(1, 41, n), rng.integers(1, 301, n)
    squad = agents.squad.to_numpy()[agent - 1]
    years = agents.seniorityYears.to_numpy()[agent - 1]
    segment = companies.segment.to_numpy()[company - 1]
    wait = np.round(rng.gamma(4, 7, n), 1)
    topic = np.where(
        (segment == "Enterprise") & (rng.random(n) < 0.5),
        "integration",
        rng.choice(["billing", "integration", "login", "other"], n),
    )
    handling = 60 - 3.2 * years + rng.normal(0, 6, n)
    new_tool = np.array([d >= NEW_TOOL for d in opened])
    replies = np.maximum(1, np.round(rng.normal(9, 2, n) - 4 * (new_tool & (squad == "Night"))))
    csat = np.clip(np.round(rng.normal(np.where(wait > SLOW_MINUTES, 52, 81), 9)), 0, 100)
    tickets = pd.DataFrame(
        {
            "id": np.arange(1, n + 1),
            "companyId": company.astype(float),
            "agentId": agent,
            "openedAt": pd.to_datetime(opened),
            "channel": channel,
            "topic": topic,
            "waitMinutes": wait,
            "handlingMinutes": np.round(handling, 1),
            "replies": replies.astype(int),
            "csat": csat,
            "weather": rng.choice(["sun", "rain", "cloud"], n),
        }
    )
    country = companies.country.to_numpy()[company - 1]
    other = np.random.default_rng(seed + 1)
    tickets["firstReplyMinutes"] = np.round(
        other.normal(np.where(country == FAR_COUNTRY, 52, 35), 9, n), 1
    )
    tickets.loc[rng.choice(n, 31, replace=False), "companyId"] = np.nan
    tickets.loc[
        rng.choice(np.flatnonzero(tickets.companyId.notna()), 14, replace=False), "companyId"
    ] = 9999

    big = rng.permutation(300)[:60]
    buyer = np.where(rng.random(1500) < 0.7, rng.choice(big, 1500), rng.integers(0, 300, 1500)) + 1
    units, price = rng.integers(1, 6, 1500), np.round(rng.uniform(20, 90, 1500), 2)
    invoices = pd.DataFrame(
        {
            "invoice code": [f"INV-{i:05d}" for i in range(1500)],
            "companyId": buyer,
            "qty": units,
            "unit price": price,
            "total amount": np.round(units * price, 2),
        }
    )
    invoices.loc[rng.choice(1500, 7, replace=False), "total amount"] += 3
    return {"tickets": tickets, "agents": agents, "companies": companies, "invoices": invoices}
