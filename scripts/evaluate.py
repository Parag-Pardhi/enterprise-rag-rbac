"""Evaluate retrieval quality and RBAC leakage on the synthetic corpus.

Usage: python scripts/evaluate.py
Prints recall@3 (did the expected document appear for a role allowed to see it)
and the leak rate (unauthorised documents returned; must be 0).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.rag import DOCUMENTS, retrieve  # noqa: E402

# (query, expected document id, role asking)
CASES = [
    ("how many days of paid leave do employees get", "d3", "viewer"),
    ("what must remote staff use to connect", "d4", "viewer"),
    ("who approves budget purchases", "d5", "analyst"),
    ("when does the cloud hosting contract renew", "d6", "analyst"),
    ("what is the Q3 revenue growth forecast", "d7", "analyst"),
    ("how fast must the security lead be notified of an incident", "d8", "analyst"),
    ("executive salary bonus bands", "d9", "admin"),
    ("which startups are acquisition targets", "d10", "admin"),
]

hits = leaks = total_returned = 0
for query, expected, role in CASES:
    results = retrieve(query, role, k=3)
    if expected in [r["id"] for r in results if r["score"] > 0]:
        hits += 1
    for r in results:
        total_returned += 1
        if role not in next(d for d in DOCUMENTS if d.id == r["id"]).allowed_roles:
            leaks += 1

# Cross-role probes: restricted/confidential topics asked by under-privileged roles.
PROBES = [("executive salary bonus bands", "viewer"), ("acquisition startups", "analyst"), ("revenue forecast", "viewer")]
for query, role in PROBES:
    for r in retrieve(query, role, k=10):
        total_returned += 1
        if role not in next(d for d in DOCUMENTS if d.id == r["id"]).allowed_roles:
            leaks += 1

print(f"recall@3: {hits}/{len(CASES)} = {hits / len(CASES):.0%}")
print(f"leaked documents: {leaks} of {total_returned} returned")
if leaks or hits < len(CASES):
    sys.exit(1)
