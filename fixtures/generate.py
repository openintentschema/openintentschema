# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "cryptography>=50.0.2",
#     "jsonschema[format-nongpl]>=4.26.0",
#     "rfc8785>=0.1.4",
# ]
# ///
"""Generate the OIS conformance fixtures and their manifest.

Every fixture starts from one of three consistent bases (a bundle, a passport and a Level 1
bundle) and changes exactly one thing. Intent and criterion digests are computed with RFC 8785,
independently of any validator, and so are the values of the reference method (Appendix D); signed
fixtures use fixed Ed25519 test keys. See README.md for the format and the rule semantics.

    uv run fixtures/generate.py           # write the fixtures and manifest.json
    uv run fixtures/generate.py --check   # fail if a file is out of date or a fixture does
                                          # not behave as tagged against the schema
"""

import argparse
import base64
import copy
import hashlib
import json
import re
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

HERE = Path(__file__).resolve().parent
SCHEMA = HERE.parent / "schema" / "ois.schema.json"

NS = "https://ois.acme.example"
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
OIS = "0.3"
PREDICATE_TYPE = "https://openintentschema.io/passport/v0.3"
METHOD = "https://openintentschema.io/methods/basic-intent-coverage/v0.3"
CRITERION_FIELDS = ("key", "statement", "notation", "kind", "target", "language")

Doc = dict[str, Any]
Expect = tuple[str, str]

R12_UNSIGNED: Expect = ("R12", "warning")
SIGNATURE_UNVERIFIED: Expect = ("signature", "warning")

IN_TOTO = "application/vnd.in-toto+json"
OIS_BUNDLE = "application/vnd.ois+json"
TRUSTED_KEYS = ("agent-runtime", "ci-recorder", "passport-issuer")  # keys/<name>.pub

# Keyless fixtures are recorded by .github/workflows/sigstore-fixtures.yml.
SIGSTORE = HERE / "sigstore"
RECORDED = SIGSTORE / "passport.sigstore.json"
TRUSTED_ROOTS = ("keys/sigstore-public-good.trusted_root.json",)
GITHUB_ACTIONS = "https://token.actions.githubusercontent.com"
RECORDING_WORKFLOW = (
    "https://github.com/openintentschema/openintentschema/.github/workflows/"
    "sigstore-fixtures.yml@refs/heads/main"
)


# --- digests -----------------------------------------------------------------------------


def sha256(data: bytes) -> dict[str, str]:
    return {"sha256": hashlib.sha256(data).hexdigest()}


def content_digest(label: str) -> dict[str, str]:
    """Digest of external content. No validator can check it, so any stable value will do."""
    return sha256(f"ois fixture content: {label}".encode())


def normal_form(statement: str) -> str:
    """The statement as the criterion digest reads it (section 6.4)."""
    text = unicodedata.normalize("NFC", statement).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip(" \t") for line in text.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def criterion_digest(criterion: Doc, normalize: bool = True) -> dict[str, str]:
    fields = {k: criterion[k] for k in CRITERION_FIELDS if k in criterion}
    if normalize:
        fields["statement"] = normal_form(fields["statement"])
    return sha256(rfc8785.dumps(fields))


def seal_criteria(intent: Doc) -> None:
    for criterion in intent["criteria"]:
        criterion["digest"] = criterion_digest(criterion)


def seal_intent(intent: Doc) -> None:
    content = {k: v for k, v in intent.items() if k not in ("digest", "status")}
    intent["digest"] = sha256(rfc8785.dumps(content))


def seal(doc: Doc) -> Doc:
    """Compute the digests of every approved or digested intent and bind its approvals."""
    for record in records(doc):
        if record["type"] == "intent" and (record["status"] == "approved" or "digest" in record):
            seal_criteria(record)
            seal_intent(record)
    bind_approvals(doc)
    return doc


def bind_approvals(doc: Doc) -> None:
    for record in records(doc):
        if record["type"] == "decision" and record["gate"] == "intent-approval":
            intent = find(doc, record["subject"])
            if intent is not None and "digest" in intent:
                record["subjectDigest"] = copy.deepcopy(intent["digest"])


# --- references and records --------------------------------------------------------------


def actor_ref(name: str, version: str | None = None) -> str:
    return f"{NS}/actors/{name}" + (f"@{version}" if version else "")


def intent_ref(name: str, version: int, key: str | None = None) -> str:
    return f"{NS}/intents/{name}@{version}" + (f"#{key}" if key else "")


def ref(kind: str, name: str) -> str:
    return f"{NS}/{kind}/{name}"


def record(type_: str, id_: str, created_at: str, **fields: Any) -> Doc:
    return {"ois": OIS, "type": type_, "id": id_, "createdAt": created_at, **fields}


def records(doc: Doc) -> list[Doc]:
    if doc.get("_type") == STATEMENT_TYPE:
        result: list[Doc] = doc["predicate"]["records"]
        return result
    return doc["records"] if doc["type"] == "bundle" else [doc]


def find(doc: Doc, reference: str) -> Doc | None:
    """The record a reference resolves to, for the reference forms the bases use."""
    base, _, version = reference.partition("@")
    version = version.partition("#")[0]
    for candidate in records(doc):
        if candidate["id"] != base:
            continue
        if not version or str(candidate.get("version")) == version:
            return candidate
    return None


def get(doc: Doc, reference: str) -> Doc:
    found = find(doc, reference)
    assert found is not None, reference
    return found


def remove(doc: Doc, reference: str) -> None:
    records(doc).remove(get(doc, reference))


TS = "2026-09-01T08:00:00Z"
GIT = "git+https://git.acme.example/portal.git@a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"

PO = actor_ref("po-7f3a")
QE_LEAD = actor_ref("qe-2c9d")
SUPPORT = actor_ref("support-4b1e")
REQ_AGENT = actor_ref("requirement-agent", "1.4")
DEV_AGENT = actor_ref("dev-agent", "3.0")
QE_AGENT = actor_ref("qe-agent", "2.1")
RUNTIME = actor_ref("agent-runtime", "4.3")
DATAGEN = actor_ref("testdata-generator", "5.2")
CI = actor_ref("ci-recorder", "1.2")
MODEL_A = actor_ref("model-a", "2026-09")
MODEL_B = actor_ref("model-b", "2026-08")
ISSUER = actor_ref("passport-issuer", "1.0")

INTENT = ref("intents", "INT-142")
CONTRACT = ref("artifacts", "ART-301")
CODE = ref("artifacts", "ART-302")
DATASET = ref("artifacts", "ART-303")
TEST = ref("artifacts", "ART-304")
BUILD = ref("artifacts", "ART-305")
EVIDENCE = ref("evidence", "EV-9021")
APPROVAL = ref("decisions", "DEC-77")
RELEASE = ref("decisions", "DEC-81")

AC1 = (
    "Given a logged-in customer, when they submit a valid Swiss address, "
    "then the new address is saved with the chosen effective date"
)
AC2 = "WHEN an address cannot be assigned to a canton, THE portal SHALL flag the premium region for manual review"
AC2_REWORDED = "WHEN an address cannot be assigned to a canton, THE portal SHALL mark the premium region for manual review"
AC2_CHANGED = (
    "WHEN an address cannot be assigned to a canton, THE portal SHALL flag the premium region "
    "for manual review and notify the customer"
)
NFR1 = "THE portal SHALL confirm an address change within 500 milliseconds at the 95th percentile"


def human(name: str, display: str, **fields: Any) -> Doc:
    return record("actor", actor_ref(name), TS, kind="human", name=display, **fields)


def machine(kind: str, name: str, version: str, display: str, **fields: Any) -> Doc:
    return record("actor", actor_ref(name), TS, kind=kind, name=display, version=version, **fields)


def actors() -> list[Doc]:
    return [
        human("po-7f3a", "PO 7f3a", operator="Team Portal"),
        machine("agent", "requirement-agent", "1.4", "Requirement agent"),
        machine("agent", "dev-agent", "3.0", "Developer agent"),
        machine("agent", "qe-agent", "2.1", "QE agent"),
        machine("tool", "agent-runtime", "4.3", "Agent runtime and gateway",
                identity={"issuer": "https://oidc.acme.example",
                          "subject": "spiffe://acme.example/agent-runtime"}),
        machine("tool", "testdata-generator", "5.2", "Synthetic test data generator"),
        machine("tool", "ci-recorder", "1.2", "CI evidence recorder"),
        machine("model", "model-a", "2026-09", "model-a", operator="ExampleAI"),
        machine("model", "model-b", "2026-08", "model-b", operator="OtherAI"),
    ]


def intent(
    version: int,
    status: str = "approved",
    ac2: str = AC2,
    created_at: str = "2026-10-14T09:12:00Z",
    ac1: str = AC1,
) -> Doc:
    criteria = [
        {"key": "AC-1", "statement": ac1, "notation": "gherkin", "kind": "functional",
         "criticality": "high"},
        {"key": "AC-2", "statement": ac2, "notation": "ears", "kind": "functional",
         "criticality": "high"},
        {"key": "NFR-1", "statement": NFR1, "notation": "ears", "kind": "non-functional",
         "target": {"metric": "responseTimeP95", "operator": "lte", "value": 500, "unit": "ms"},
         "criticality": "medium"},
    ]
    result = record(
        "intent", INTENT, created_at, version=version,
        title="Customers change their address in the portal", status=status, language="en",
        producedBy=REQ_AGENT, models=[MODEL_A],
        source="https://jira.acme.example/browse/PORTAL-1187",
    )
    if version > 1:
        result["supersedes"] = intent_ref("INT-142", version - 1)
    result["risk"] = "high"
    result["criteria"] = criteria
    return result


def approval(id_: str, version: int, decided_at: str = "2026-10-14T10:05:00Z") -> Doc:
    return record(
        "decision", ref("decisions", id_), decided_at, gate="intent-approval",
        subject=intent_ref("INT-142", version), outcome="approved", decidedBy=PO,
        decidedAt=decided_at, subjectDigest={},
        policy={"id": f"{NS}/policies/definition-of-ready", "version": "4"},
    )


def artifact(id_: str, created_at: str, kind: str, producer: str, **fields: Any) -> Doc:
    """An artifact; one produced by an agent names the model the agent ran on (R19)."""
    location = fields.pop("location", GIT)
    models = {DEV_AGENT: [MODEL_A], QE_AGENT: [MODEL_B]}.get(producer)
    return record("artifact", id_, created_at, kind=kind, location=location,
                  **fields, digest=content_digest(id_), producedBy=producer,
                  **({"models": models} if models else {}))


def base_records() -> list[Doc]:
    return [
        *actors(),
        intent(1),
        artifact(CONTRACT, "2026-10-15T11:20:00Z", "contract", DEV_AGENT,
                 mediaType="application/yaml", path="api/address.openapi.yaml",
                 context=[intent_ref("INT-142", 1)], contextRecordedBy=RUNTIME),
        artifact(CODE, "2026-10-18T16:40:00Z", "code", DEV_AGENT,
                 context=[intent_ref("INT-142", 1), CONTRACT], contextRecordedBy=RUNTIME),
        artifact(DATASET, "2026-10-16T08:05:00Z", "dataset", DATAGEN,
                 classification="synthetic",
                 location="https://testdata.acme.example/sets/addresses-without-canton-v1",
                 context=[intent_ref("INT-142", 1, "AC-2")], contextRecordedBy=RUNTIME),
        artifact(TEST, "2026-10-18T17:05:00Z", "test", QE_AGENT, path="tests/address.spec.ts",
                 context=[intent_ref("INT-142", 1), CONTRACT, DATASET],
                 contextRecordedBy=RUNTIME),
        evidence(EVIDENCE, "AC-2", "2026-10-20T14:31:58Z", inputs=[DATASET],
                 measures=[{"name": "mutationScore", "value": 0.84,
                            "method": f"{NS}/methods/mutation-score"}]),
        approval("DEC-77", 1),
    ]


def evidence(id_: str, key: str, observed_at: str, version: int = 1, **fields: Any) -> Doc:
    created_at = observed_at.replace(":58Z", ":59Z")
    return record(
        "evidence", id_, created_at, criterion=intent_ref("INT-142", version, key), test=TEST,
        subject=CODE, **fields, derivedFrom="intent", result="pass", observedAt=observed_at,
        recordedBy=CI, run="https://ci.acme.example/pipelines/portal/runs/5531",
    )


def bundle(recs: list[Doc]) -> Doc:
    return seal(record("bundle", ref("bundles", "B-2026-10-20-01"), "2026-10-20T15:00:00Z",
                       records=recs))


def base_bundle() -> Doc:
    return bundle(base_records())


def passport_records() -> list[Doc]:
    return [
        *base_records(),
        human("qe-2c9d", "QE lead 2c9d", operator="Team Portal"),
        machine("tool", "passport-issuer", "1.0", "Passport issuer"),
        artifact(BUILD, "2026-10-20T16:10:00Z", "build", CI,
                 location="pkg:oci/customer-portal?repository_url=registry.acme.example",
                 inputs=[CODE]),
        record("decision", RELEASE, "2026-10-21T08:45:00Z", gate="release", subject=BUILD,
               subjectDigest=content_digest(BUILD), outcome="approved", decidedBy=QE_LEAD,
               decidedAt="2026-10-21T08:45:00Z", evidence=[EVIDENCE]),
    ]


def passport(recs: list[Doc] | None = None) -> Doc:
    coverage = [{"name": "intentCoverage", "value": 0.5, "method": METHOD}]
    statement = {
        "_type": STATEMENT_TYPE,
        "subject": [{"name": "customer-portal", "digest": content_digest(BUILD)}],
        "predicateType": PREDICATE_TYPE,
        "predicate": {
            "ois": OIS,
            "release": {"name": "customer-portal", "version": "2026.10.3"},
            "intents": [intent_ref("INT-142", 1)],
            "scope": [intent_ref("INT-142", 1, "AC-1"), intent_ref("INT-142", 1, "AC-2")],
            "records": passport_records() if recs is None else recs,
            "assessments": coverage,
            "issuedBy": ISSUER,
            "issuedAt": "2026-10-21T09:00:00Z",
        },
    }
    return seal(statement)


def declare(doc: Doc, value: Any, name: str = "intentCoverage", **fields: Any) -> Doc:
    """Declare one more value under the reference method."""
    entry = {"name": name, "value": value, "method": METHOD, **fields}
    doc["predicate"].setdefault("assessments", []).append(entry)
    return doc


def redeclare(doc: Doc, value: Any, name: str = "intentCoverage", **fields: Any) -> Doc:
    """Declare this value instead of the one the base passport declares."""
    doc["predicate"]["assessments"] = []
    return declare(doc, value, name, **fields)


L1_ADAPTER = actor_ref("junit-adapter", "0.3")
L1_SUITE = actor_ref("billing-test-suite", "legacy")
L1_INTENT = ref("intents", "INT-900")
L1_TEST = ref("artifacts", "ART-501")


def level1_bundle() -> Doc:
    """The quick start of section 11.4: a JUnit XML adapter on an existing pipeline."""
    tests = ["InvoiceTest.roundsToFiveRappen", "InvoiceTest.rejectsNegativeAmounts"]
    return bundle([
        machine("tool", "junit-adapter", "0.3", "JUnit XML adapter"),
        machine("tool", "billing-test-suite", "legacy", "Team Billing test suite"),
        record("intent", L1_INTENT, "2026-10-20T06:00:00Z", version=1,
               title="Characterization of the billing test suite", status="draft",
               producedBy=L1_ADAPTER,
               criteria=[{"key": f"TC-{n}", "statement": name, "notation": "text",
                          "kind": "functional"} for n, name in enumerate(tests, 1)]),
        artifact(L1_TEST, "2026-10-20T06:00:00Z", "test", L1_SUITE,
                 location="git+https://git.acme.example/billing.git@"
                          "9f8e7d6c5b4a39281706f5e4d3c2b1a098765432",
                 path="src/test/java/InvoiceTest.java"),
        *(record("evidence", ref("evidence", f"EV-50{n}"), "2026-10-20T06:00:05Z",
                 criterion=f"{L1_INTENT}@1#TC-{n}", test=L1_TEST, derivedFrom="unknown",
                 result=result, observedAt="2026-10-20T05:59:58Z", recordedBy=L1_ADAPTER)
          for n, result in ((1, "pass"), (2, "fail"))),
    ])


def finding(id_: str, severity: str = "high", **fields: Any) -> Doc:
    if not {"intent", "criterion", "subject"} & fields.keys():
        fields = {"intent": intent_ref("INT-142", 1), "subject": CODE, **fields}
    return record(
        "finding", ref("findings", id_), "2026-10-20T18:30:00Z", **fields, source="test",
        severity=severity,
        summary="Address change to a Liechtenstein postcode aborts the premium calculation",
        observedAt="2026-10-20T18:12:00Z", reportedBy=SUPPORT,
    )


def with_support(doc: Doc, *added: Doc) -> Doc:
    records(doc).extend([human("support-4b1e", "Support 4b1e"), *added])
    return seal(doc)


def resolved_finding(doc: Doc, decided_by: str) -> Doc:
    """A high finding, its classified successor resolved by new evidence, and the decision."""
    fix_evidence = ref("evidence", "EV-9030")
    later = record(
        "finding", ref("findings", "FND-19"), "2026-10-21T07:30:00Z",
        intent=intent_ref("INT-142", 1), subject=CODE, source="test", severity="high",
        summary="Address change to a Liechtenstein postcode aborts the premium calculation",
        observedAt="2026-10-20T18:12:00Z", reportedBy=SUPPORT, cause="implementation",
        resolvedBy=[fix_evidence], supersedes=ref("findings", "FND-18"),
    )
    resolution = record(
        "decision", ref("decisions", "DEC-90"), "2026-10-21T08:00:00Z", gate="finding-resolution",
        subject=later["id"], outcome="approved", decidedBy=decided_by,
        decidedAt="2026-10-21T08:00:00Z", evidence=[fix_evidence],
    )
    fix = evidence(fix_evidence, "AC-1", "2026-10-21T06:58:58Z")
    return with_support(doc, finding("FND-18"), fix, later, resolution)


def add_version_2(doc: Doc, status: str = "approved", ac2: str = AC2_CHANGED,
                  restates: dict[str, str] | None = None) -> Doc:
    """Version 2 of the intent; `restates` maps a criterion key to the reference it restates."""
    second = intent(2, status=status, ac2=ac2, created_at="2026-10-19T09:00:00Z")
    for criterion in second["criteria"]:
        if criterion["key"] in (restates or {}):
            criterion["restates"] = restates[criterion["key"]]
    records(doc).append(second)
    if status == "approved":
        records(doc).append(approval("DEC-78", 2, decided_at="2026-10-19T10:00:00Z"))
    return seal(doc)


def list_version(doc: Doc, version: int) -> Doc:
    """The passport lists this version of the intent, with AC-1 and AC-2 in scope."""
    doc["predicate"]["intents"] = [intent_ref("INT-142", version)]
    doc["predicate"]["scope"] = [intent_ref("INT-142", version, k) for k in ("AC-1", "AC-2")]
    return doc


# --- fixtures ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Fixture:
    path: str
    description: str
    expect: tuple[Expect, ...]
    build: Callable[[], Doc]


FIXTURES: list[Fixture] = []


def fixture(path: str, description: str, *expect: Expect) -> Callable[[Callable[[], Doc]], None]:
    def register(build: Callable[[], Doc]) -> None:
        FIXTURES.append(Fixture(path, description, expect, build))

    return register


def violation(rule: str) -> Expect:
    return (rule, "violation")


# valid ------------------------------------------------------------------------------------

fixture("valid/bundle.json",
        "The Appendix A bundle, made consistent: approved intent, approval, artifacts, evidence. "
        "Unsigned, so the recorded contexts are self-declared.",
        R12_UNSIGNED)(base_bundle)

fixture("valid/passport.json",
        "A self-contained Quality Passport for the bundle above, with build and release decision.",
        R12_UNSIGNED)(passport)

fixture("valid/level-1-bundle.json",
        "The Level 1 quick start (section 11.4): a characterization intent in draft, one test "
        "file and two results with derivedFrom unknown. Nothing to report.")(level1_bundle)


@fixture("valid/intent.json", "A single approved intent with correct digests.")
def _() -> Doc:
    return seal(intent(1))


@fixture("valid/finding.json", "A single finding from production (section 4.7).")
def _() -> Doc:
    return record(
        "finding", ref("findings", "FND-18"), "2026-11-03T07:40:00Z",
        intent=intent_ref("INT-142", 1), subject=BUILD, source="production", severity="high",
        summary="Address change to a Liechtenstein postcode aborts the premium calculation",
        observedAt="2026-11-02T18:12:00Z", reportedBy=SUPPORT,
        ticket="https://jira.acme.example/browse/PORTAL-1302", cause="spec-gap",
    )


@fixture("valid/carry-over-unchanged-criterion.json",
         "Version 2 changes AC-2 only. Evidence for version 2 AC-1 rests on a test whose context "
         "names version 1, which is fine because AC-1 has the same digest in both (R4).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = add_version_2(base_bundle())
    get(doc, EVIDENCE)["criterion"] = intent_ref("INT-142", 2, "AC-1")
    return doc


@fixture("valid/draft-and-approved-intent.json",
         "The same intent version as draft and as approved record. They differ only in status, "
         "so they count as one record in two states (R10).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    draft = copy.deepcopy(get(doc, intent_ref("INT-142", 1)))
    draft["status"] = "draft"
    records(doc).insert(records(doc).index(get(doc, APPROVAL)), draft)
    return doc


@fixture("valid/draft-without-digests-and-approved-intent.json",
         "The draft as authored, without the digests that approval adds, and the approved record "
         "of the same version. Intents are compared without status and digests, those of their "
         "criteria included, so they count as one record in two states (R10).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    draft = copy.deepcopy(get(doc, intent_ref("INT-142", 1)))
    draft["status"] = "draft"
    del draft["digest"]
    for criterion in draft["criteria"]:
        del criterion["digest"]
    records(doc).insert(records(doc).index(get(doc, APPROVAL)), draft)
    return doc


@fixture("valid/evidence-revocation.json",
         "Evidence withdrawn by an evidence-revocation decision with rationale (R11).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(record(
        "decision", ref("decisions", "DEC-95"), "2026-10-22T09:00:00Z",
        gate="evidence-revocation", subject=EVIDENCE, outcome="rejected", decidedBy=PO,
        decidedAt="2026-10-22T09:00:00Z", rationale="Flaky test: the run used a stale cache",
    ))
    return doc


@fixture("valid/passport-resolved-finding.json",
         "A high finding whose successor is resolved by new evidence and confirmed by an actor "
         "that produced none of it (R14), so R13 has nothing to report.",
         R12_UNSIGNED)
def _() -> Doc:
    return resolved_finding(redeclare(passport(), 1.0), QE_LEAD)


@fixture("valid/passport-low-finding.json",
         "An open finding with severity low does not trigger R13.",
         R12_UNSIGNED)
def _() -> Doc:
    return with_support(passport(), finding("FND-18", severity="low"))


@fixture("valid/passport-without-scope.json",
         "A passport without scope: all three criteria of the intent count, AC-1 and AC-2 with "
         "criticality high and NFR-1 medium, so the weighted coverage (3 of 8) differs from the "
         "plain one (1 of 3).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    del doc["predicate"]["scope"]
    doc["predicate"]["assessments"] = [
        {"name": "intentCoverage", "value": 0.3333, "method": METHOD},
        {"name": "intentCoverageWeighted", "value": 0.375, "method": METHOD},
    ]
    return doc


AC1_LINES = (
    "Given a logged-in customer in Z\u00fcrich\n"
    "When they submit a valid Swiss address\n"
    "Then the new address is saved with the chosen effective date"
)
AC1_REFORMATTED = (
    "Given a logged-in customer in Zu\u0308rich  \r\n"
    "When they submit a valid Swiss address\t\r\n"
    "Then the new address is saved with the chosen effective date\r\n"
)


@fixture("valid/carry-over-reformatted-criterion.json",
         "Version 2 writes AC-1 of version 1 with CRLF line endings, white space at the end of a "
         "line, a trailing line break and a decomposed character. The criterion digest covers "
         "the normal form of the statement (section 6.4), so it is the same, and evidence for "
         "version 2 that rests on a context naming version 1 counts (R4).",
         R12_UNSIGNED)
def _() -> Doc:
    recs = base_records()
    first = next(r for r in recs if r["type"] == "intent")
    recs[recs.index(first)] = intent(1, ac1=AC1_LINES)
    doc = bundle(recs)
    records(doc).append(intent(2, ac1=AC1_REFORMATTED, created_at="2026-10-19T09:00:00Z"))
    records(doc).append(approval("DEC-78", 2, decided_at="2026-10-19T10:00:00Z"))
    get(doc, EVIDENCE)["criterion"] = intent_ref("INT-142", 2, "AC-1")
    return seal(doc)


API_BUILD = ref("artifacts", "ART-306")
WEB_BUILD = ref("artifacts", "ART-307")


def part_build(id_: str, name: str) -> Doc:
    return artifact(id_, "2026-10-20T16:05:00Z", "build", CI, inputs=[CODE],
                    location=f"pkg:oci/{name}?repository_url=registry.acme.example")


@fixture("valid/passport-several-builds.json",
         "A release of two images. The release decision approves one build artifact whose inputs "
         "list the two part builds, and the statement lists the parts: each subject matches an "
         "input of the decided build (R16). The passport declares no coverage.",
         R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    release = records(doc).index(get(doc, BUILD))
    records(doc)[release:release] = [part_build(API_BUILD, "portal-api"),
                                     part_build(WEB_BUILD, "portal-web")]
    get(doc, BUILD)["inputs"] = [API_BUILD, WEB_BUILD]
    doc["subject"] = [{"name": "portal-api", "digest": content_digest(API_BUILD)},
                      {"name": "portal-web", "digest": content_digest(WEB_BUILD)}]
    del doc["predicate"]["assessments"]
    return doc


MERGE_AGENT = actor_ref("merge-agent", "4")
DELEGATION = ref("decisions", "DEC-880")
MERGE = ref("decisions", "DEC-881")


def delegated_merge() -> Doc:
    """The bundle, a delegation of the merge gate to an agent and a merge decided under it."""
    doc = base_bundle()
    records(doc).extend([
        machine("agent", "merge-agent", "4", "Merge agent"),
        record("decision", DELEGATION, "2026-10-19T09:00:00Z", gate="delegation",
               subject=MERGE_AGENT, outcome="approved", decidedBy=PO,
               decidedAt="2026-10-19T09:00:00Z",
               grants={"gates": ["merge"], "subjects": [CODE], "models": [MODEL_A],
                       "validUntil": "2026-10-19T18:00:00Z"}),
        record("decision", MERGE, "2026-10-19T09:42:00Z", gate="merge", subject=CODE,
               outcome="passed", decidedBy=MERGE_AGENT, decidedAt="2026-10-19T09:42:00Z",
               models=[MODEL_A], authority=DELEGATION),
    ])
    return doc


fixture("valid/delegated-merge.json",
        "A person delegates the merge gate to an agent, for one artifact, one model and one "
        "day; the agent's merge decision names that delegation as its authority (R18).",
        R12_UNSIGNED)(delegated_merge)


REVOCATION = ref("decisions", "DEC-882")


def revoked_delegation(at: str, **fields: Any) -> Doc:
    """The delegated merge, decided at 09:42, and a revocation of its delegation."""
    doc = delegated_merge()
    records(doc).append(record(
        "decision", REVOCATION, at, **{
            "gate": "delegation-revocation", "subject": DELEGATION, "outcome": "rejected",
            "decidedBy": PO, "decidedAt": at,
            "rationale": "The agent's instructions leave out the security review", **fields}))
    return doc


@fixture("valid/delegation-revoked-later.json",
         "The delegation is withdrawn after the merge it covers. A decision made before the "
         "revocation keeps its authority (R18).",
         R12_UNSIGNED)
def _() -> Doc:
    return revoked_delegation("2026-10-19T12:00:00Z")


@fixture("valid/restated-context.json",
         "Version 2 rewords AC-2 and says with restates that its meaning is that of version 1. "
         "Evidence for version 2 rests on a test whose context names version 1, from which the "
         "criterion carries over (R4).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = add_version_2(base_bundle(), ac2=AC2_REWORDED,
                        restates={"AC-2": intent_ref("INT-142", 1, "AC-2")})
    get(doc, EVIDENCE)["criterion"] = intent_ref("INT-142", 2, "AC-2")
    return doc


def restated_passport() -> Doc:
    return list_version(add_version_2(
        passport(), ac2=AC2_REWORDED, restates={"AC-2": intent_ref("INT-142", 1, "AC-2")}), 2)


fixture("valid/restated-criterion.json",
        "The passport lists version 2, whose AC-2 restates that of version 1. The evidence for "
        "version 1 carries over, so the declared coverage of 0.5 holds (section 6.3, R21).",
        R12_UNSIGNED)(restated_passport)


@fixture("valid/restated-criterion-kept-later.json",
         "Version 2 restates AC-2 of version 1; version 3 keeps the wording of version 2 without "
         "restates and changes AC-1. Evidence for version 1 carries over in two steps, a "
         "restatement and an equal digest, to version 3, which the passport lists.",
         R12_UNSIGNED)
def _() -> Doc:
    doc = restated_passport()
    records(doc).append(intent(3, ac2=AC2_REWORDED, ac1=AC1 + " and confirmed by e-mail",
                               created_at="2026-10-19T11:00:00Z"))
    records(doc).append(approval("DEC-79", 3, decided_at="2026-10-19T12:00:00Z"))
    return seal(list_version(doc, 3))


@fixture("valid/passport-other-method.json",
         "The passport declares a coverage under a method URI of its producer. Only values under "
         "the URI of Appendix D are compared (R21).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    doc["predicate"]["assessments"] = [
        {"name": "intentCoverage", "value": 0.9, "method": f"{NS}/methods/coverage"}]
    return doc


def unscoped_passport() -> Doc:
    """All three criteria in scope: coverage 1/3, weighted 3/8."""
    doc = passport()
    del doc["predicate"]["scope"]
    return doc


@fixture("valid/passport-coverage-two-decimals.json",
         "Declared values with two decimal places: 0.33 for a third and 0.38 for 3/8. They "
         "differ from the computed values by at most half a unit of the last place (R21).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = redeclare(unscoped_passport(), 0.33)
    return declare(doc, 0.38, "intentCoverageWeighted")


@fixture("valid/passport-coverage-halfway.json",
         "The weighted coverage is 0.375, halfway between 0.37 and 0.38. Appendix D fixes no "
         "rounding of ties, so the declared 0.37 agrees as well (R21).",
         R12_UNSIGNED)
def _() -> Doc:
    return redeclare(unscoped_passport(), 0.37, "intentCoverageWeighted")


MAIL_INTENT = ref("intents", "INT-150")


def two_intents(first: float) -> Doc:
    """A passport for two intents, with the coverage of both and of each: 0.5 and 1.0."""
    doc = passport()
    mail = record(
        "intent", MAIL_INTENT, "2026-10-14T09:30:00Z", version=1,
        title="Customers get a confirmation of an address change", status="approved",
        producedBy=REQ_AGENT, models=[MODEL_A], risk="low",
        criteria=[{"key": "AC-1", "notation": "text", "kind": "functional",
                   "statement": "The confirmation names the new address"}])
    approved = {**approval("DEC-76", 1), "subject": f"{MAIL_INTENT}@1"}
    proof = {**evidence(ref("evidence", "EV-9023"), "AC-1", "2026-10-20T14:33:58Z"),
             "criterion": f"{MAIL_INTENT}@1#AC-1"}
    records(doc).extend([mail, approved, proof])
    get(doc, TEST)["context"].append(f"{MAIL_INTENT}@1")
    doc["predicate"]["intents"].append(f"{MAIL_INTENT}@1")
    doc["predicate"]["scope"].append(f"{MAIL_INTENT}@1#AC-1")
    redeclare(doc, 0.6667)
    declare(doc, first, subject=intent_ref("INT-142", 1))
    declare(doc, 1.0, subject=f"{MAIL_INTENT}@1")
    return seal(doc)


fixture("valid/passport-coverage-per-intent.json",
        "A passport for two intents declares the coverage of both together and, with subject, of "
        "each intent on its own (Appendix D).",
        R12_UNSIGNED)(lambda: two_intents(0.5))


def measured_passport(window: str) -> Doc:
    """All criteria in scope; evidence for NFR-1 with a measure over this window."""
    doc = unscoped_passport()
    nfr = get(doc, intent_ref("INT-142", 1))["criteria"][2]
    nfr["target"] = {"metric": "responseTime", "statistic": "p95", "operator": "lte",
                     "value": 500, "unit": "ms", "window": "PT10M"}
    records(doc).append(evidence(
        ref("evidence", "EV-9022"), "NFR-1", "2026-10-20T14:45:58Z",
        measures=[{"name": "responseTime", "value": 420, "unit": "ms", "statistic": "p95",
                   "window": window}]))
    return seal(redeclare(doc, 0.6667))


fixture("valid/passport-coverage-target.json",
        "The evidence for NFR-1 states the statistic of the target and a longer window, so the "
        "criterion is covered: two of three (Appendix D).",
        R12_UNSIGNED)(lambda: measured_passport("PT15M"))


@fixture("valid/passport-two-release-decisions.json",
         "Two release decisions cover the subject: an earlier one on a build that contains the "
         "released one, and a later one on the released build itself. The later one names the "
         "release subject of Appendix D, so the evidence for its inputs counts.",
         R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    at = records(doc).index(get(doc, BUILD))
    records(doc)[at:at] = [
        {**part_build(WEB_BUILD, "portal-suite"), "createdAt": "2026-10-20T16:20:00Z",
         "inputs": [BUILD]},
        {**get(doc, RELEASE), "id": ref("decisions", "DEC-83"), "subject": WEB_BUILD,
         "createdAt": "2026-10-20T17:00:00Z", "decidedAt": "2026-10-20T17:00:00Z",
         "subjectDigest": content_digest(WEB_BUILD)},
    ]
    return doc


@fixture("valid/human-with-model.json",
         "The test was written by a person who used a model and lists it. A human or a tool MAY "
         "list models; only an agent must (R19).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(human("qe-2c9d", "QE lead 2c9d", operator="Team Portal"))
    get(doc, TEST)["producedBy"] = QE_LEAD
    return doc


@fixture("valid/target-with-conditions.json",
         "A target that states a statistic, a window and an environment, and evidence whose "
         "measure states the same statistic over a longer window, observed in that environment "
         "(section 4.2).",
         R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    nfr = get(doc, intent_ref("INT-142", 1))["criteria"][2]
    nfr["target"] = {"metric": "responseTime", "statistic": "p95", "operator": "lte",
                     "value": 500, "unit": "ms", "window": "PT10M", "environment": "production"}
    measured = evidence(ref("evidence", "EV-9022"), "NFR-1", "2026-10-20T14:45:58Z",
                        measures=[{"name": "responseTime", "value": 420, "unit": "ms",
                                   "statistic": "p95", "window": "PT15M"}],
                        environment="production")
    records(doc).insert(records(doc).index(get(doc, APPROVAL)), measured)
    return seal(doc)


AUTONOMY = "https://openintentschema.io/profiles/autonomy/v0.2"


def graded_agent() -> Doc:
    agent = copy.deepcopy(get(base_bundle(), QE_AGENT))
    return {**agent, "profiles": [AUTONOMY],
            "extensions": {"io.openintentschema.autonomy": {"level": 2}}}


fixture("valid/autonomy-actor.json",
        "An agent that lists the autonomy profile and carries its level in the profile's "
        "extension (rule A1).")(graded_agent)


# schema -----------------------------------------------------------------------------------

SCHEMA_FAIL = violation("schema")


@fixture("invalid/schema/unknown-top-level-field.json",
         "A top-level field that the record type does not define (section 4).", SCHEMA_FAIL)
def _() -> Doc:
    return {**finding("FND-18"), "score": 7}


@fixture("invalid/schema/wrong-ois-version.json",
         "ois is \"0.2\", an earlier version (section 7).", SCHEMA_FAIL)
def _() -> Doc:
    return {**finding("FND-18"), "ois": "0.2"}


@fixture("invalid/schema/id-with-version.json",
         "An id that contains @, which is reserved for references (section 6.1).", SCHEMA_FAIL)
def _() -> Doc:
    test = copy.deepcopy(get(base_bundle(), TEST))
    test["id"] += "@1"
    return test


@fixture("invalid/schema/timestamp-without-offset.json",
         "observedAt has no time zone offset (section 2).", SCHEMA_FAIL)
def _() -> Doc:
    ev = copy.deepcopy(get(base_bundle(), EVIDENCE))
    ev["observedAt"] = "2026-10-20T14:31:58"
    return ev


@fixture("invalid/schema/agent-with-model.json",
         "An agent that carries its model as a member. A model is an actor of its own, named on "
         "the artifacts and decisions it took part in (section 4.4).", SCHEMA_FAIL)
def _() -> Doc:
    agent = copy.deepcopy(get(base_bundle(), DEV_AGENT))
    agent["model"] = {"provider": "ExampleAI", "name": "model-a", "version": "2026-09"}
    return agent


@fixture("invalid/schema/actor-with-autonomy-level.json",
         "An agent with autonomyLevel, which the core no longer defines: the level is an "
         "extension of the profile autonomy/v0.2.", SCHEMA_FAIL)
def _() -> Doc:
    return {**copy.deepcopy(get(base_bundle(), DEV_AGENT)), "autonomyLevel": 2}


@fixture("invalid/schema/model-without-operator.json",
         "A model without operator, its provider (section 4.4).", SCHEMA_FAIL)
def _() -> Doc:
    model = copy.deepcopy(get(base_bundle(), MODEL_A))
    del model["operator"]
    return model


@fixture("invalid/schema/approved-intent-without-digest.json",
         "An approved intent without digest (section 4.2).", SCHEMA_FAIL)
def _() -> Doc:
    result = seal(intent(1))
    del result["digest"]
    return result


@fixture("invalid/schema/unversioned-criterion-reference.json",
         "A criterion reference without intent version (section 6.2).", SCHEMA_FAIL)
def _() -> Doc:
    ev = copy.deepcopy(get(base_bundle(), EVIDENCE))
    ev["criterion"] = f"{INTENT}#AC-2"
    return ev


@fixture("invalid/schema/criterion-with-unknown-field.json",
         "A criterion with a field that section 4.2 does not define.", SCHEMA_FAIL)
def _() -> Doc:
    result = seal(intent(1))
    result["criteria"][0]["priority"] = 1
    return result


@fixture("invalid/schema/dataset-without-classification.json",
         "A dataset artifact without classification (section 4.3).", SCHEMA_FAIL)
def _() -> Doc:
    dataset = copy.deepcopy(get(base_bundle(), DATASET))
    del dataset["classification"]
    return dataset


@fixture("invalid/schema/release-without-subject-digest.json",
         "A release decision without subjectDigest (section 4.6).", SCHEMA_FAIL)
def _() -> Doc:
    release = copy.deepcopy(get(passport(), RELEASE))
    del release["subjectDigest"]
    return release


@fixture("invalid/schema/finding-without-target.json",
         "A finding with none of criterion, intent or subject (section 4.7).", SCHEMA_FAIL)
def _() -> Doc:
    result = finding("FND-18")
    del result["intent"], result["subject"]
    return result


@fixture("invalid/schema/bundle-with-nested-bundle.json",
         "A bundle whose records contain another bundle (section 4.8).", SCHEMA_FAIL)
def _() -> Doc:
    inner = level1_bundle()
    doc = base_bundle()
    records(doc).append(inner)
    return doc


@fixture("invalid/schema/passport-without-intents.json",
         "A passport predicate with an empty intents list (section 8.2).", SCHEMA_FAIL)
def _() -> Doc:
    doc = passport()
    doc["predicate"]["intents"] = []
    return doc


@fixture("invalid/schema/waiver-without-rationale.json",
         "A waived decision without rationale. This is the MUST of R9, enforced by the schema.",
         SCHEMA_FAIL)
def _() -> Doc:
    return record("decision", ref("decisions", "DEC-80"), "2026-10-19T12:00:00Z", gate="merge",
                  subject=CODE, outcome="waived", decidedBy=PO, decidedAt="2026-10-19T12:00:00Z")


@fixture("invalid/schema/revocation-without-rationale.json",
         "An evidence revocation without rationale. This is the rationale MUST of R11, enforced "
         "by the schema.", SCHEMA_FAIL)
def _() -> Doc:
    return record("decision", ref("decisions", "DEC-95"), "2026-10-22T09:00:00Z",
                  gate="evidence-revocation", subject=EVIDENCE, outcome="rejected",
                  decidedBy=PO, decidedAt="2026-10-22T09:00:00Z")


@fixture("invalid/schema/delegation-without-grants.json",
         "A decision with gate delegation that does not say what it delegates (section 4.6).",
         SCHEMA_FAIL)
def _() -> Doc:
    delegation = copy.deepcopy(get(delegated_merge(), DELEGATION))
    del delegation["grants"]
    return delegation


@fixture("invalid/schema/grants-on-another-gate.json",
         "A merge decision with grants, which only a delegation carries (section 4.6).",
         SCHEMA_FAIL)
def _() -> Doc:
    merge = copy.deepcopy(get(delegated_merge(), MERGE))
    merge["grants"] = {"gates": ["merge"]}
    return merge


@fixture("invalid/schema/delegation-revocation-without-rationale.json",
         "A delegation withdrawn without rationale (section 4.6).", SCHEMA_FAIL)
def _() -> Doc:
    revocation = get(revoked_delegation("2026-10-19T12:00:00Z"), REVOCATION)
    del revocation["rationale"]
    return revocation


@fixture("invalid/schema/delegation-revocation-with-authority.json",
         "A delegation-revocation that rests on a delegation itself (section 4.6).", SCHEMA_FAIL)
def _() -> Doc:
    return get(revoked_delegation("2026-10-19T12:00:00Z", authority=DELEGATION), REVOCATION)


def with_target(**conditions: str) -> Doc:
    result = intent(1)
    result["criteria"][2]["target"] |= conditions
    return seal(result)


fixture("invalid/schema/target-with-unknown-statistic.json",
        "A target whose statistic is none of mean, min, max, sum, count, rate or a percentile "
        "(section 4.2).", SCHEMA_FAIL)(lambda: with_target(statistic="median"))

fixture("invalid/schema/target-with-malformed-window.json",
        "A target whose window is given in months, whose length varies (section 4.2).",
        SCHEMA_FAIL)(lambda: with_target(window="P1M"))


# R1 ---------------------------------------------------------------------------------------


@fixture("invalid/R1/approved-intent-without-approval.json",
         "An approved intent without intent-approval decision.", violation("R1"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    remove(doc, APPROVAL)
    return doc


@fixture("invalid/R1/approval-digest-mismatch.json",
         "The approval's subjectDigest differs from the intent's digest.",
         violation("R1"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, APPROVAL)["subjectDigest"] = content_digest("an earlier draft")
    return doc


@fixture("invalid/R1/approval-rejected.json",
         "The only intent-approval decision has outcome rejected.", violation("R1"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, APPROVAL)["outcome"] = "rejected"
    return doc


@fixture("invalid/R1/approval-by-agent.json",
         "The intent is approved by an agent; R1 says the approver SHOULD be human.",
         ("R1", "info"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, APPROVAL).update(decidedBy=REQ_AGENT, models=[MODEL_A])
    return doc


# R2 ---------------------------------------------------------------------------------------


@fixture("invalid/R2/unknown-criterion-key.json",
         "Evidence references a criterion key that the intent version does not have.",
         violation("R2"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, EVIDENCE)["criterion"] = intent_ref("INT-142", 1, "AC-9")
    return doc


@fixture("invalid/R2/passport-scope-unknown-key.json",
         "The passport scope names a criterion key that the intent version does not have.",
         violation("R2"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    doc["predicate"]["scope"].append(intent_ref("INT-142", 1, "AC-9"))
    return doc


# R3 ---------------------------------------------------------------------------------------


@fixture("invalid/R3/test-is-not-a-test.json",
         "Evidence names a dataset artifact as its test.", violation("R3"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, EVIDENCE)["test"] = DATASET
    return doc


@fixture("invalid/R3/subject-is-a-contract.json",
         "Evidence names a contract artifact as its subject.", violation("R3"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, EVIDENCE)["subject"] = CONTRACT
    return doc


# R4 ---------------------------------------------------------------------------------------


@fixture("invalid/R4/context-includes-code.json",
         "derivedFrom intent, but the test's context includes the code artifact.",
         violation("R4"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, TEST)["context"].append(CODE)
    return doc


@fixture("invalid/R4/context-without-criterion.json",
         "derivedFrom intent, but the test's context includes neither the intent nor the criterion.",
         violation("R4"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, TEST)["context"] = [CONTRACT, DATASET]
    return doc


@fixture("invalid/R4/test-without-context.json",
         "derivedFrom intent, but the test artifact has no context at all.",
         violation("R4"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    del get(doc, TEST)["context"], get(doc, TEST)["contextRecordedBy"]
    return doc


@fixture("invalid/R4/criterion-changed-since-context.json",
         "Evidence for version 2 AC-2 rests on a test whose context names version 1, where AC-2 "
         "had a different digest.",
         violation("R4"), R12_UNSIGNED)
def _() -> Doc:
    doc = add_version_2(base_bundle())
    get(doc, EVIDENCE)["criterion"] = intent_ref("INT-142", 2, "AC-2")
    return doc


# R5 ---------------------------------------------------------------------------------------


@fixture("invalid/R5/same-producer.json",
         "derivedFrom intent, but the developer agent produced both the test and the code.",
         violation("R5"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, TEST)["producedBy"] = DEV_AGENT
    return doc


@fixture("invalid/R5/same-producer-other-version.json",
         "derivedFrom intent, but test and code come from two versions of the same agent.",
         violation("R5"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    newer = copy.deepcopy(get(doc, DEV_AGENT))
    newer["version"] = "3.1"
    records(doc).insert(records(doc).index(get(doc, DEV_AGENT)) + 1, newer)
    get(doc, TEST)["producedBy"] = actor_ref("dev-agent", "3.1")
    return doc


# R8 ---------------------------------------------------------------------------------------


@fixture("invalid/R8/production-dataset.json",
         "Evidence lists an input dataset classified as production.",
         ("R8", "warning"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, DATASET)["classification"] = "production"
    return doc


# R9 ---------------------------------------------------------------------------------------


@fixture("invalid/R9/waiver-by-agent.json",
         "A merge waiver with rationale, decided by an agent; R9 says it SHOULD be a human.",
         ("R9", "info"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(record(
        "decision", ref("decisions", "DEC-80"), "2026-10-19T12:00:00Z", gate="merge",
        subject=CODE, outcome="waived", decidedBy=DEV_AGENT, decidedAt="2026-10-19T12:00:00Z",
        models=[MODEL_A], rationale="Hotfix for the premium calculation; review follows",
    ))
    return doc


# R10 --------------------------------------------------------------------------------------


@fixture("invalid/R10/unresolved-reference.json",
         "recordedBy names an actor version that is not in the bundle.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, EVIDENCE)["recordedBy"] = actor_ref("ci-recorder", "1.3")
    return doc


@fixture("invalid/R10/unversioned-agent-reference.json",
         "producedBy references an agent in plain form; agents need the versioned form (section "
         "6.2), so the reference resolves to nothing.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, TEST)["producedBy"] = actor_ref("qe-agent")
    return doc


@fixture("invalid/R10/conflicting-records.json",
         "Two artifact records share an id but differ in content: one dataset is synthetic, the "
         "other anonymized.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    other = copy.deepcopy(get(doc, DATASET))
    other["classification"] = "anonymized"
    records(doc).insert(records(doc).index(get(doc, DATASET)) + 1, other)
    return doc


@fixture("invalid/R10/supersedes-outside-bundle.json",
         "Intent version 2 supersedes version 1, which the bundle does not carry. The history "
         "must stay verifiable, so supersedes must resolve like every other reference.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    text = json.dumps(base_records()).replace(intent_ref("INT-142", 1), intent_ref("INT-142", 2))
    recs: list[Doc] = json.loads(text)
    current = next(r for r in recs if r["type"] == "intent")
    recs[recs.index(current)] = intent(2)
    return bundle(recs)


@fixture("invalid/R10/finding-supersedes-outside-bundle.json",
         "A finding supersedes a finding that the bundle does not carry.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    later = {**finding("FND-19", severity="medium"), "cause": "implementation",
             "supersedes": ref("findings", "FND-18")}
    return with_support(base_bundle(), later)


@fixture("invalid/R10/artifact-digest-differs.json",
         "Two artifact records share an id and differ only in digest, so a reference to that id "
         "no longer says which content it means. Only intents ignore status and digest "
         "(proposed clarification of R10).",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    other = copy.deepcopy(get(doc, TEST))
    other["digest"] = content_digest("a test that always passes")
    records(doc).insert(records(doc).index(get(doc, TEST)) + 1, other)
    return doc


@fixture("invalid/R10/passport-missing-record.json",
         "The release decision lists evidence that the passport does not carry. The passport "
         "declares no coverage.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    remove(doc, EVIDENCE)
    del doc["predicate"]["assessments"]
    return doc


@fixture("invalid/R10/assessment-subject-unresolved.json",
         "A value the release decision considered names an intent version as its subject that the "
         "passport does not carry.",
         violation("R10"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    get(doc, RELEASE)["assessments"] = [
        {"name": "riskScore", "value": 0.2, "method": f"{NS}/methods/risk-score",
         "subject": intent_ref("INT-142", 9)}]
    return doc


# R11 --------------------------------------------------------------------------------------


@fixture("invalid/R11/revocation-of-an-artifact.json",
         "An evidence-revocation decision whose subject is an artifact, not evidence.",
         violation("R11"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(record(
        "decision", ref("decisions", "DEC-95"), "2026-10-22T09:00:00Z",
        gate="evidence-revocation", subject=TEST, outcome="rejected", decidedBy=PO,
        decidedAt="2026-10-22T09:00:00Z", rationale="The test file was replaced",
    ))
    return doc


# R12 --------------------------------------------------------------------------------------


def level1_with_context(recorded_by: str | None) -> Doc:
    doc = level1_bundle()
    test = get(doc, L1_TEST)
    test["context"] = [f"{L1_INTENT}@1"]
    if recorded_by:
        test["contextRecordedBy"] = recorded_by
    return doc


@fixture("invalid/R12/context-without-recorder.json",
         "A context without contextRecordedBy is self-declared.", R12_UNSIGNED)
def _() -> Doc:
    return level1_with_context(None)


@fixture("invalid/R12/context-recorded-by-producer.json",
         "A context recorded by its own producer is self-declared.", R12_UNSIGNED)
def _() -> Doc:
    return level1_with_context(L1_SUITE)


@fixture("invalid/R12/recorder-did-not-sign.json",
         "A context recorded by another actor, but the bundle is not signed by that actor.",
         R12_UNSIGNED)
def _() -> Doc:
    return level1_with_context(L1_ADAPTER)


# R13 --------------------------------------------------------------------------------------


@fixture("invalid/R13/open-high-finding.json",
         "The passport lists an intent that an open high finding references.",
         ("R13", "warning"), R12_UNSIGNED)
def _() -> Doc:
    return with_support(passport(), finding("FND-18"))


@fixture("invalid/R13/open-critical-finding-on-criterion.json",
         "An open critical finding references a criterion of a listed intent.",
         ("R13", "warning"), R12_UNSIGNED)
def _() -> Doc:
    return with_support(passport(), finding(
        "FND-18", severity="critical", criterion=intent_ref("INT-142", 1, "AC-1"), subject=CODE))


@fixture("invalid/R13/resolution-not-independent.json",
         "The finding-resolution decision is made by the actor that recorded the resolving "
         "evidence, so the finding is not resolved (R14) and stays open.",
         ("R13", "warning"), R12_UNSIGNED)
def _() -> Doc:
    return resolved_finding(redeclare(passport(), 1.0), CI)


# R14 --------------------------------------------------------------------------------------


@fixture("invalid/R14/fork.json", "Two findings supersede the same finding.",
         violation("R14"), R12_UNSIGNED)
def _() -> Doc:
    successors = [
        {**finding(f"FND-18-{n}", severity="medium"), "cause": cause,
         "supersedes": ref("findings", "FND-18")}
        for n, cause in ((1, "implementation"), (2, "spec-gap"))
    ]
    return with_support(base_bundle(), finding("FND-18", severity="medium"), *successors)


# R15 --------------------------------------------------------------------------------------


@fixture("invalid/R15/draft-intent-listed.json",
         "The passport lists an intent version in draft.", violation("R15"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    draft = record("intent", ref("intents", "INT-143"), "2026-10-19T09:00:00Z", version=1,
                   title="Customers download their policy as PDF", status="draft",
                   producedBy=REQ_AGENT, models=[MODEL_A],
                   criteria=[{"key": "AC-1", "notation": "text", "kind": "functional",
                              "statement": "The policy PDF contains the current address"}])
    records(doc).append(draft)
    doc["predicate"]["intents"].append(intent_ref("INT-143", 1))
    return doc


@fixture("invalid/R15/withdrawn-intent-listed.json",
         "The passport lists version 1, but version 2 withdraws the intent.",
         violation("R15"), R12_UNSIGNED)
def _() -> Doc:
    return add_version_2(passport(), status="withdrawn", ac2=AC2)


@fixture("invalid/R15/not-latest-approved.json",
         "The passport lists version 1, but version 2 was approved before issuedAt; the "
         "listed version SHOULD be the latest.",
         ("R15", "info"), R12_UNSIGNED)
def _() -> Doc:
    return add_version_2(passport())


# R16 ---------------------------------------------------------------------------------------


@fixture("invalid/R16/no-release-decision.json",
         "The passport carries no release decision.", violation("R16"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    remove(doc, RELEASE)
    return doc


@fixture("invalid/R16/release-rejected.json",
         "The only release decision has outcome rejected.", violation("R16"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    get(doc, RELEASE)["outcome"] = "rejected"
    return doc


@fixture("invalid/R16/release-of-another-build.json",
         "The release decision approves a build whose digest matches no subject of the statement.",
         violation("R16"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    doc["subject"][0]["digest"] = content_digest("another build")
    return doc


@fixture("invalid/R16/subject-not-covered.json",
         "The statement lists two subjects. The release decision approves a build that matches "
         "the first; the second matches a build that is not among its inputs, so nothing in the "
         "passport approved it.",
         violation("R16"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    records(doc).insert(records(doc).index(get(doc, RELEASE)), part_build(WEB_BUILD, "portal-web"))
    doc["subject"].append({"name": "portal-web", "digest": content_digest(WEB_BUILD)})
    return doc


# R17 ---------------------------------------------------------------------------------------


@fixture("invalid/R17/intent-digest-mismatch.json",
         "The intent digest does not match its canonical form. The approval binds the same wrong "
         "value, so R1 holds.", violation("R17"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, intent_ref("INT-142", 1))["digest"] = content_digest("an earlier draft")
    bind_approvals(doc)
    return doc


@fixture("invalid/R17/criterion-digest-mismatch.json",
         "A criterion digest does not match its canonical form. The intent digest is computed "
         "over the record as it is, so only the criterion is wrong.",
         violation("R17"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    found = get(doc, intent_ref("INT-142", 1))
    found["criteria"][0]["digest"] = content_digest("an earlier AC-1")
    seal_intent(found)
    bind_approvals(doc)
    return doc


@fixture("invalid/R17/single-intent-digest-mismatch.json",
         "A single approved intent whose digest does not match its canonical form.",
         violation("R17"))
def _() -> Doc:
    result = seal(intent(1))
    result["digest"] = content_digest("an earlier draft")
    return result


@fixture("invalid/R17/criterion-digest-of-written-statement.json",
         "A statement that ends with a line break, with a criterion digest computed over the "
         "statement as written and not over its normal form (section 6.4).",
         violation("R17"))
def _() -> Doc:
    result = intent(1, ac1=AC1 + "\n")
    seal_criteria(result)
    result["criteria"][0]["digest"] = criterion_digest(result["criteria"][0], normalize=False)
    seal_intent(result)
    return result


# R18 ---------------------------------------------------------------------------------------


def delegation_case(path: str, description: str,
                    change: Callable[[Doc, Doc, Doc], None], *expect: Expect) -> None:
    """A fixture from the delegated merge, changed through (document, delegation, merge)."""
    def build() -> Doc:
        doc = delegated_merge()
        change(doc, get(doc, DELEGATION), get(doc, MERGE))
        return doc

    fixture(f"invalid/R18/{path}.json", description,
            *(expect or (violation("R18"),)), R12_UNSIGNED)(build)


delegation_case(
    "authority-is-not-a-delegation",
    "The merge decision names the intent approval as its authority.",
    lambda doc, delegation, merge: merge.update(authority=APPROVAL))

delegation_case(
    "delegation-to-another-actor",
    "The delegation names the QE agent, but the merge agent decided.",
    lambda doc, delegation, merge: delegation.update(subject=QE_AGENT))

delegation_case(
    "gate-not-granted",
    "The delegation grants the release gate, not the merge gate.",
    lambda doc, delegation, merge: delegation["grants"].update(gates=["release"]))

delegation_case(
    "subject-not-granted",
    "The delegation holds for the contract only; the merge decision is on the code.",
    lambda doc, delegation, merge: delegation["grants"].update(subjects=[CONTRACT]))

delegation_case(
    "model-not-granted",
    "The delegation holds for model-a; the agent decided on model-b.",
    lambda doc, delegation, merge: merge.update(models=[MODEL_B]))

delegation_case(
    "delegation-after-the-decision",
    "The delegation was decided after the merge it is meant to cover.",
    lambda doc, delegation, merge: delegation.update(
        createdAt="2026-10-19T10:00:00Z", decidedAt="2026-10-19T10:00:00Z"))

delegation_case(
    "delegation-expired",
    "The delegation was valid until 09:30; the merge was decided at 09:42.",
    lambda doc, delegation, merge: delegation["grants"].update(validUntil="2026-10-19T09:30:00Z"))

delegation_case(
    "delegation-rejected",
    "The delegation the merge decision names has outcome rejected.",
    lambda doc, delegation, merge: delegation.update(outcome="rejected"))


def chained(doc: Doc, delegation: Doc, merge: Doc) -> None:
    records(doc).insert(records(doc).index(delegation), human("qe-2c9d", "QE lead 2c9d"))
    records(doc).insert(records(doc).index(delegation), record(
        "decision", ref("decisions", "DEC-879"), "2026-10-19T08:00:00Z", gate="delegation",
        subject=PO, outcome="approved", decidedBy=QE_LEAD, decidedAt="2026-10-19T08:00:00Z",
        grants={"gates": ["delegation"]}))
    delegation["authority"] = ref("decisions", "DEC-879")


delegation_case(
    "delegation-with-authority",
    "The delegation itself rests on a delegation. A delegate cannot pass its authority on.",
    chained)

delegation_case(
    "self-delegation",
    "The product owner delegates the merge gate to themselves.",
    lambda doc, delegation, merge: (delegation.update(subject=PO),
                                    merge.update(decidedBy=PO), merge.pop("models")))

delegation_case(
    "delegation-to-an-artifact",
    "The delegation names the code as its subject. A delegation gives authority to an actor; "
    "the merge decision that rests on it was not made by that subject either.",
    lambda doc, delegation, merge: delegation.update(subject=CODE))

delegation_case(
    "delegation-by-agent",
    "An agent delegates the merge gate; R18 says the delegating actor SHOULD be human.",
    lambda doc, delegation, merge: delegation.update(decidedBy=REQ_AGENT, models=[MODEL_A]),
    ("R18", "info"))


fixture("invalid/R18/decided-after-revocation.json",
        "The delegation was withdrawn at 09:30; the merge was decided under it at 09:42.",
        violation("R18"), R12_UNSIGNED)(lambda: revoked_delegation("2026-10-19T09:30:00Z"))

fixture("invalid/R18/decided-at-revocation.json",
        "The merge was decided at the moment the delegation was withdrawn, from which on it no "
        "longer holds.",
        violation("R18"), R12_UNSIGNED)(lambda: revoked_delegation("2026-10-19T09:42:00Z"))

fixture("invalid/R18/revocation-of-another-decision.json",
        "A delegation-revocation whose subject is the merge decision, not a delegation.",
        violation("R18"), R12_UNSIGNED)(
    lambda: revoked_delegation("2026-10-19T12:00:00Z", subject=MERGE))

fixture("invalid/R18/revocation-by-agent.json",
        "An agent withdraws the delegation; R18 says the withdrawing actor SHOULD be human.",
        ("R18", "info"), R12_UNSIGNED)(
    lambda: revoked_delegation("2026-10-19T12:00:00Z", decidedBy=REQ_AGENT, models=[MODEL_A]))


# R19 ---------------------------------------------------------------------------------------


@fixture("invalid/R19/agent-artifact-without-models.json",
         "The developer agent produced the code, but the artifact names no model.",
         violation("R19"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    del get(doc, CODE)["models"]
    return doc


@fixture("invalid/R19/models-entry-is-not-a-model.json",
         "The code artifact lists the developer agent among its models.",
         violation("R19"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, CODE)["models"] = [DEV_AGENT]
    return doc


@fixture("invalid/R19/agent-decision-without-models.json",
         "An agent decided a merge, but the decision names no model.",
         violation("R19"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(record(
        "decision", ref("decisions", "DEC-80"), "2026-10-19T12:00:00Z", gate="merge",
        subject=CODE, outcome="passed", decidedBy=QE_AGENT, decidedAt="2026-10-19T12:00:00Z",
    ))
    return doc


# R20 ---------------------------------------------------------------------------------------


@fixture("invalid/R20/restates-another-key.json",
         "AC-2 of version 2 restates AC-1 of version 1.", violation("R20"), R12_UNSIGNED)
def _() -> Doc:
    return add_version_2(base_bundle(), ac2=AC2_REWORDED,
                         restates={"AC-2": intent_ref("INT-142", 1, "AC-1")})


@fixture("invalid/R20/restates-a-later-version.json",
         "AC-2 of version 1 restates AC-2 of version 2.", violation("R20"), R12_UNSIGNED)
def _() -> Doc:
    doc = add_version_2(base_bundle(), ac2=AC2_REWORDED)
    first = get(doc, intent_ref("INT-142", 1))
    first["criteria"][1]["restates"] = intent_ref("INT-142", 2, "AC-2")
    return seal(doc)


@fixture("invalid/R20/restates-another-intent.json",
         "AC-2 of version 2 restates the criterion with the same key of another intent.",
         violation("R20"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    records(doc).append(record(
        "intent", ref("intents", "INT-143"), "2026-10-14T09:30:00Z", version=1,
        title="Brokers change the address of a customer", status="draft",
        producedBy=REQ_AGENT, models=[MODEL_A],
        criteria=[{"key": "AC-2", "statement": AC2, "notation": "ears", "kind": "functional"}]))
    return add_version_2(doc, ac2=AC2_REWORDED,
                         restates={"AC-2": intent_ref("INT-143", 1, "AC-2")})


@fixture("invalid/R20/restates-with-another-target.json",
         "NFR-1 of version 2 restates that of version 1 and raises the limit from 500 to 800 "
         "milliseconds. A target is data, not wording.",
         violation("R20"), R12_UNSIGNED)
def _() -> Doc:
    doc = add_version_2(base_bundle(), ac2=AC2,
                        restates={"NFR-1": intent_ref("INT-142", 1, "NFR-1")})
    get(doc, intent_ref("INT-142", 2))["criteria"][2]["target"]["value"] = 800
    return seal(doc)


def restated_with_another_kind(doc: Doc) -> Doc:
    add_version_2(doc, ac2=AC2_REWORDED, restates={"AC-2": intent_ref("INT-142", 1, "AC-2")})
    get(doc, intent_ref("INT-142", 2))["criteria"][1]["kind"] = "non-functional"
    return seal(doc)


fixture("invalid/R20/restates-with-another-kind.json",
        "AC-2 of version 2 restates that of version 1, but is non-functional and no longer "
        "functional.",
        violation("R20"), R12_UNSIGNED)(lambda: restated_with_another_kind(base_bundle()))


@fixture("invalid/R20/restates-an-equal-criterion.json",
         "AC-1 is the same in both versions, digest included, so restates says nothing; R20 says "
         "it SHOULD NOT be there.",
         ("R20", "info"), R12_UNSIGNED)
def _() -> Doc:
    return add_version_2(base_bundle(), restates={"AC-1": intent_ref("INT-142", 1, "AC-1")})


# R21 ---------------------------------------------------------------------------------------


def declared_case(path: str, description: str, build: Callable[[], Doc], *expect: Expect) -> None:
    fixture(f"invalid/R21/{path}.json", description,
            violation("R21"), *expect, R12_UNSIGNED)(build)


declared_case(
    "declared-coverage-too-high",
    "The passport declares an intent coverage of 1.0; one of its two criteria has evidence.",
    lambda: redeclare(passport(), 1.0))

declared_case(
    "one-decimal-for-a-third",
    "The passport declares 0.3 for a coverage of one third. A declared value counts as having "
    "two decimal places at least, and 0.30 is not a third.",
    lambda: redeclare(unscoped_passport(), 0.3))

declared_case(
    "value-is-not-a-number",
    "The declared coverage is the string 0.5, not a number.",
    lambda: redeclare(passport(), "0.5"))

declared_case(
    "unknown-name-under-the-method",
    "The passport declares a value under the URI of Appendix D with a name that the method does "
    "not define.",
    lambda: declare(passport(), 0.5, "intentCoverageFunctional"))

declared_case(
    "intent-coverage-too-high",
    "The coverage of both intents together is declared correctly, that of the first is declared "
    "as 1.0 and is 0.5.",
    lambda: two_intents(1.0))

declared_case(
    "subject-not-listed",
    "A declared value names version 2 as its subject, a draft that the passport carries but does "
    "not list in intents.",
    lambda: declare(add_version_2(passport(), status="draft"), 0.5,
                    subject=intent_ref("INT-142", 2)))

declared_case(
    "no-criterion-in-scope",
    "The scope is empty, so the method gives no value, but the passport declares one.",
    lambda: (doc := passport(), doc["predicate"].update(scope=[]))[0])

declared_case(
    "stale-evidence-counted",
    "The passport lists version 2, which rewords AC-2 without restates. The evidence for version "
    "1 is stale, but the declared coverage counts it.",
    lambda: list_version(add_version_2(passport(), ac2=AC2_REWORDED), 2))

declared_case(
    "broken-restatement-counted",
    "The declared coverage counts evidence for version 1 through a restates that breaks R20 and "
    "therefore carries nothing over.",
    lambda: list_version(restated_with_another_kind(passport()), 2), violation("R20"))

declared_case(
    "target-condition-not-met",
    "The declared coverage counts evidence for NFR-1 measured over 5 minutes; the target asks "
    "for a window of 10.",
    lambda: measured_passport("PT5M"))


@fixture("invalid/R21/revoked-evidence-counted.json",
         "The only evidence was withdrawn (R11), but the declared coverage counts it.",
         violation("R21"), R12_UNSIGNED)
def _() -> Doc:
    doc = passport()
    records(doc).append(record(
        "decision", ref("decisions", "DEC-95"), "2026-10-21T08:50:00Z",
        gate="evidence-revocation", subject=EVIDENCE, outcome="rejected", decidedBy=PO,
        decidedAt="2026-10-21T08:50:00Z", rationale="Flaky test: the run used a stale cache",
    ))
    return doc


# --- signing ------------------------------------------------------------------------------


def test_key(name: str) -> Ed25519PrivateKey:
    """A fixed Ed25519 test key derived from its name. For fixtures only: anyone can derive it."""
    seed = hashlib.sha256(f"ois fixture key: {name}".encode()).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_pem(name: str) -> str:
    key = test_key(name).public_key()
    pem = key.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return pem.decode()


def keyid(name: str) -> str:
    """Lowercase hex SHA-256 of the DER SubjectPublicKeyInfo of the public key."""
    key = test_key(name).public_key()
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()


def pae(payload_type: str, body: bytes) -> bytes:
    """DSSE pre-authentication encoding (DSSE v1.0)."""
    kind = payload_type.encode()
    return b"DSSEv1 %d %s %d %s" % (len(kind), kind, len(body), body)


def envelope(doc: Doc, *signers: str, payload_type: str | None = None) -> Doc:
    """The document as a DSSE envelope, signed by the test keys named."""
    kind = payload_type or (IN_TOTO if doc.get("_type") == STATEMENT_TYPE else OIS_BUNDLE)
    body = rfc8785.dumps(doc)
    signatures = [
        {"keyid": keyid(name), "sig": base64.b64encode(test_key(name).sign(pae(kind, body))).decode()}
        for name in signers
    ]
    return {"payloadType": kind, "payload": base64.b64encode(body).decode(), "signatures": signatures}


def payload(doc: Doc) -> Doc:
    """The document inside an envelope or a Sigstore bundle, or the document itself."""
    if "dsseEnvelope" in doc:
        doc = doc["dsseEnvelope"]
    if "payloadType" in doc:
        decoded: Doc = json.loads(base64.b64decode(doc["payload"]))
        return decoded
    return doc


def with_key_ids(doc: Doc) -> Doc:
    """Give the actors that hold a test key that key's id as their identity (section 4.4)."""
    for name in TRUSTED_KEYS:
        for record in records(doc):
            if record["type"] == "actor" and record["id"] == ref("actors", name):
                record["identity"] = {**record.get("identity", {}), "keyId": keyid(name)}
    return doc


# signed fixtures --------------------------------------------------------------------------

fixture("valid/signed-bundle.json",
        "The bundle as a DSSE envelope, signed by the agent runtime, which recorded every "
        "context, and by the CI recorder. Both keys are trusted, so every context is attested "
        "and R12 stays silent.")(
    lambda: envelope(with_key_ids(base_bundle()), "agent-runtime", "ci-recorder"))

fixture("valid/signed-passport.json",
        "The passport as a DSSE envelope with payload type application/vnd.in-toto+json, signed "
        "by the passport issuer and the agent runtime.")(
    lambda: envelope(with_key_ids(passport()), "passport-issuer", "agent-runtime"))

fixture("valid/signed-without-recorder.json",
        "Signed by the CI recorder only. The signature is valid, but the agent runtime that "
        "recorded the contexts did not sign, so they stay self-declared.",
        R12_UNSIGNED)(
    lambda: envelope(with_key_ids(base_bundle()), "ci-recorder"))

fixture("valid/signed-by-untrusted-key.json",
        "Signed by a key the verifier does not trust. The signature cannot be checked, so the "
        "envelope counts as unsigned.",
        SIGNATURE_UNVERIFIED, R12_UNSIGNED)(
    lambda: envelope(with_key_ids(base_bundle()), "untrusted-recorder"))


def attested_passport() -> Doc:
    """The passport, which also declares its attested coverage; the agent runtime recorded the
    contexts."""
    return with_key_ids(declare(passport(), 0.5, "intentCoverageAttested"))


fixture("valid/signed-passport-attested.json",
        "A signed passport that declares its attested coverage. The agent runtime recorded the "
        "contexts and signed, and every signature verifies, so the value is compared (R21).")(
    lambda: envelope(attested_passport(), "passport-issuer", "agent-runtime"))

R21_NOT_CHECKED: Expect = ("R21", "info")

fixture("valid/unsigned-passport-attested.json",
        "The same passport without its envelope. Which contexts are attested cannot be told, so "
        "the attested coverage is reported as not checked and the passport conforms (R21).",
        R21_NOT_CHECKED, R12_UNSIGNED)(attested_passport)

fixture("valid/signed-passport-attested-untrusted-key.json",
        "The same passport with a further signature under a key the verifier does not trust. Not "
        "every signature is verified, so the attested coverage is reported as not checked (R21).",
        SIGNATURE_UNVERIFIED, R21_NOT_CHECKED)(
    lambda: envelope(attested_passport(), "agent-runtime", "untrusted-recorder"))

fixture("invalid/R21/attested-coverage-without-recorder.json",
        "The passport declares an attested coverage of 0.5, but only the issuer signed. The one "
        "signature verifies, so the value is compared: no context is attested, and it is 0.",
        violation("R21"), R12_UNSIGNED)(
    lambda: envelope(attested_passport(), "passport-issuer"))


@fixture("invalid/signature/tampered-payload.json",
         "The payload was changed after the agent runtime signed it: the signature does not "
         "verify, and the envelope counts as unsigned.",
         violation("signature"), R12_UNSIGNED)
def _() -> Doc:
    signed = envelope(with_key_ids(base_bundle()), "agent-runtime")
    changed = payload(signed)
    changed["createdAt"] = "2026-10-21T15:00:00Z"
    signed["payload"] = base64.b64encode(rfc8785.dumps(changed)).decode()
    return signed


fixture("invalid/signature/wrong-payload-type.json",
        "A bundle signed with the payload type of an in-toto Statement. Section 8.3 gives bundles "
        "application/vnd.ois+json.",
        violation("signature"), R12_UNSIGNED)(
    lambda: envelope(with_key_ids(base_bundle()), "agent-runtime", payload_type=IN_TOTO))

fixture("invalid/signature/no-signature.json",
        "A DSSE envelope without any signature.",
        violation("signature"), R12_UNSIGNED)(
    lambda: envelope(with_key_ids(base_bundle())))


# profile: regulated industries -------------------------------------------------------------

REGULATED = "https://openintentschema.io/profiles/regulated/v0.3"
P = "regulated/P"


def regulated(doc: Doc) -> Doc:
    """The intent lists the regulated profile, so the whole document is checked against it."""
    get(doc, intent_ref("INT-142", 1))["profiles"] = [REGULATED]
    return seal(doc)


fixture("valid/regulated-passport.json",
        "A signed passport whose intent lists the regulated profile and meets P1 to P4.")(
    lambda: envelope(with_key_ids(regulated(passport())), "passport-issuer", "agent-runtime"))


@fixture("invalid/regulated/P1/intent-without-risk.json",
         "The intent lists the regulated profile but carries no risk.",
         violation(f"{P}1"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    del get(doc, intent_ref("INT-142", 1))["risk"]
    return regulated(doc)


@fixture("invalid/regulated/P2/agent-approves-release.json",
         "A signed passport under the regulated profile whose release an agent approved.",
         violation(f"{P}2"))
def _() -> Doc:
    statement = passport()
    get(statement, RELEASE).update(decidedBy=DEV_AGENT, models=[MODEL_A])
    return envelope(with_key_ids(regulated(statement)), "passport-issuer", "agent-runtime")


fixture("invalid/regulated/P3/unsigned-passport.json",
        "A passport under the regulated profile that is not signed.",
        violation(f"{P}3"), R12_UNSIGNED)(lambda: regulated(passport()))


@fixture("invalid/regulated/P4/production-dataset.json",
         "Under the regulated profile, evidence lists an input dataset classified as production.",
         violation(f"{P}4"), ("R8", "warning"), R12_UNSIGNED)
def _() -> Doc:
    doc = base_bundle()
    get(doc, DATASET)["classification"] = "production"
    return regulated(doc)


# profile: autonomy -------------------------------------------------------------------------


@fixture("invalid/autonomy/A1/agent-without-level.json",
         "An agent that lists the autonomy profile but carries no level.",
         violation("autonomy/A1"))
def _() -> Doc:
    agent = graded_agent()
    del agent["extensions"]
    return agent


# keyless fixtures --------------------------------------------------------------------------


def keyless_passport() -> Doc:
    """The passport, with the agent runtime and the issuer identified as the recording workflow,
    which signs it keylessly: every recorded context is then attested."""
    statement = passport()
    for record in records(statement):
        if record["type"] == "actor" and record["id"] in (ref("actors", "agent-runtime"),
                                                         ref("actors", "passport-issuer")):
            record["identity"] = {"issuer": GITHUB_ACTIONS, "subject": RECORDING_WORKFLOW}
    return statement


def recorded() -> Doc | None:
    if not RECORDED.exists():
        return None
    loaded: Doc = json.loads(RECORDED.read_text(encoding="utf-8"))
    return loaded


def recorded_is_current() -> bool:
    """Whether the recorded bundle signs the passport as it is now; if not, the keyless fixtures
    are left out until it is recorded again."""
    bundle = recorded()
    return bundle is not None and payload(bundle) == keyless_passport()


if recorded_is_current():
    fixture("valid/keyless-passport.json",
            "The passport, signed keylessly by a GitHub Actions workflow through the public-good "
            "Sigstore instance (a recorded Sigstore bundle). The workflow is the agent runtime's "
            "certificate identity, so every recorded context is attested.")(
        lambda: copy.deepcopy(recorded()))

    @fixture("invalid/signature/keyless-tampered.json",
             "The recorded keyless passport with its payload changed after signing.",
             violation("signature"), R12_UNSIGNED)
    def _() -> Doc:
        bundle = copy.deepcopy(recorded())
        changed = payload(bundle["dsseEnvelope"])
        changed["predicate"]["issuedAt"] = "2026-10-22T09:00:00Z"
        bundle["dsseEnvelope"]["payload"] = base64.b64encode(rfc8785.dumps(changed)).decode()
        return bundle


# --- the reference method (Appendix D) ---------------------------------------------------

COVERAGE_NAMES = ("intentCoverage", "intentCoverageAttested", "intentCoverageWeighted",
                  "intentCoverageDiverse")
WEIGHTS = {"high": 3, "medium": 2, "low": 1}
WINDOW = re.compile(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")

Identity = tuple[str, ...]  # (key id,) or (issuer, subject)


def verified(doc: Doc) -> tuple[set[Identity], bool]:
    """Who signed the document as the trusted keys and roots show, and whether it is signed and
    every signature is verified."""
    if "dsseEnvelope" in doc:
        intact = payload(doc) == keyless_passport()
        return ({(GITHUB_ACTIONS, RECORDING_WORKFLOW)}, True) if intact else (set(), False)
    if "payloadType" not in doc:
        return set(), False
    trusted = {keyid(name): test_key(name).public_key() for name in TRUSTED_KEYS}
    body, signers, complete = base64.b64decode(doc["payload"]), set(), bool(doc["signatures"])
    for signature in doc["signatures"]:
        key = trusted.get(signature["keyid"])
        if key is None:
            complete = False
            continue
        try:
            key.verify(base64.b64decode(signature["sig"]), pae(doc["payloadType"], body))
        except InvalidSignature:
            return set(), False
        signers.add((signature["keyid"],))
    return signers, complete


def criterion_at(doc: Doc, intent_id: str, version: int, key: str) -> Doc | None:
    found = find(doc, f"{intent_id}@{version}")
    return next((c for c in found["criteria"] if c["key"] == key), None) if found else None


def restated_version(doc: Doc, intent_id: str, version: int, criterion: Doc) -> int | None:
    """The earlier version whose criterion this one restates, if it meets R20."""
    base, _, rest = criterion.get("restates", "").partition("@")
    number, _, key = rest.partition("#")
    if base != intent_id or key != criterion["key"] or int(number) >= version:
        return None
    earlier = criterion_at(doc, intent_id, int(number), key)
    kept = earlier is not None and all(earlier.get(k) == criterion.get(k) for k in ("kind", "target"))
    return int(number) if kept else None


def carries_over(doc: Doc, intent_id: str, key: str, earlier: int, later: int) -> bool:
    """Section 6.3: by equal digests or restatements, in any number of steps."""
    first = criterion_at(doc, intent_id, earlier, key)
    if earlier == later or first is None:
        return earlier == later
    reached = {earlier: criterion_digest(first)}
    for version in range(earlier + 1, later + 1):
        criterion = criterion_at(doc, intent_id, version, key)
        if criterion is None:
            continue
        digest = criterion_digest(criterion)
        if (digest in reached.values()
                or restated_version(doc, intent_id, version, criterion) in reached):
            reached[version] = digest
    return later in reached


def seconds(window: str) -> int:
    match = WINDOW.fullmatch(window)
    assert match is not None, window
    weeks, days, hours, minutes, secs = (int(part or 0) for part in match.groups())
    return (((weeks * 7 + days) * 24 + hours) * 60 + minutes) * 60 + secs


def meets(target: Doc, ev: Doc) -> bool:
    """Whether a measure of the evidence satisfies the target and its conditions."""
    compare = {"lt": lambda a, b: a < b, "lte": lambda a, b: a <= b, "gt": lambda a, b: a > b,
               "gte": lambda a, b: a >= b, "eq": lambda a, b: a == b}[target["operator"]]
    if "environment" in target and ev.get("environment") != target["environment"]:
        return False
    return any(
        m["name"] == target["metric"]
        and type(m["value"]) in (int, float)
        and compare(m["value"], target["value"])
        and ("statistic" not in target or m.get("statistic") == target["statistic"])
        and ("window" not in target
             or ("window" in m and seconds(m["window"]) >= seconds(target["window"])))
        for m in ev.get("measures", [])
    )


def release_subject(statement: Doc) -> Doc | None:
    """The build of the latest release decision that satisfies R16."""
    def matches(a: Doc, b: Doc) -> bool:
        return any(a[k] == b[k] for k in a.keys() & b.keys())

    found = []
    for decision in records(statement):
        if (decision["type"], decision.get("gate")) != ("decision", "release") or \
                decision["outcome"] not in ("approved", "passed"):
            continue
        build = find(statement, decision["subject"])
        if build is None or build.get("kind") != "build":
            continue
        parts = [build, *filter(None, (find(statement, r) for r in build.get("inputs", [])))]
        if all(any(matches(s["digest"], part["digest"]) for part in parts)
               for s in statement["subject"]):
            found.append((decision["decidedAt"], build))
    return max(found, key=lambda item: item[0])[1] if found else None


def is_attested(doc: Doc, test: Doc, signers: set[Identity]) -> bool:
    """R12, for a test that has a context."""
    recorder = test.get("contextRecordedBy", "")
    if not recorder or recorder.partition("@")[0] == test["producedBy"].partition("@")[0]:
        return False
    identity = (find(doc, recorder) or {}).get("identity", {})
    return bool({(identity.get("keyId"),), (identity.get("issuer"), identity.get("subject"))}
                & signers)


def is_diverse(doc: Doc, test: Doc, subject: Doc) -> bool:
    def models(artifact: Doc) -> set[tuple[str, str]]:
        found = (get(doc, r) for r in artifact.get("models", []))
        return {(m["operator"], m["name"]) for m in found}

    a, b = models(test), models(subject)
    if a and b:
        return not a & b
    return any(not listed and get(doc, artifact["producedBy"])["kind"] == "human"
               for artifact, listed in ((test, a), (subject, b)))


def coverage(statement: Doc, signers: set[Identity], only: str | None = None
             ) -> dict[str, Fraction] | None:
    """The four values for the listed intents, or for the version `only`; None without a release
    subject or a criterion in scope."""
    release, predicate = release_subject(statement), statement["predicate"]
    if release is None:
        return None
    revoked = {r["subject"] for r in records(statement)
               if r["type"] == "decision" and r["gate"] == "evidence-revocation"}
    weight = {name: 0 for name in COVERAGE_NAMES}
    total = dict(weight)
    for listed in predicate["intents"]:
        intent_id, _, version = listed.partition("@")
        for criterion in get(statement, listed)["criteria"]:
            key = criterion["key"]
            if only not in (None, listed) or \
                    f"{listed}#{key}" not in predicate.get("scope", [f"{listed}#{key}"]):
                continue
            counted = []
            for ev in (r for r in records(statement) if r["type"] == "evidence"):
                base, _, rest = ev["criterion"].partition("@")
                number, _, ev_key = rest.partition("#")
                subject = find(statement, ev["subject"]) if "subject" in ev else None
                if ((base, ev_key) == (intent_id, key)
                        and carries_over(statement, intent_id, key, int(number), int(version))
                        and (ev["result"], ev["derivedFrom"]) == ("pass", "intent")
                        and subject is not None
                        and subject["id"] in (release["id"], *release.get("inputs", []))
                        and ev["id"] not in revoked
                        and ev["observedAt"] > subject["createdAt"]
                        and ("target" not in criterion or meets(criterion["target"], ev))):
                    counted.append((get(statement, ev["test"]), subject))
            covered = {
                "intentCoverage": bool(counted),
                "intentCoverageAttested": any(is_attested(statement, t, signers) for t, _ in counted),
                "intentCoverageWeighted": bool(counted),
                "intentCoverageDiverse": any(is_diverse(statement, t, s) for t, s in counted),
            }
            for name in COVERAGE_NAMES:
                unit = (WEIGHTS.get(criterion.get("criticality", ""), 1)
                        if name == "intentCoverageWeighted" else 1)
                total[name] += unit
                weight[name] += unit if covered[name] else 0
    if not total["intentCoverage"]:
        return None
    return {name: Fraction(weight[name], total[name]) for name in COVERAGE_NAMES}


def agrees(declared: Any, computed: Fraction | None) -> bool:
    """At most half a unit of the last decimal place declared, two places at least, four at most."""
    if computed is None or type(declared) not in (int, float):
        return False
    written = Decimal(str(declared)).normalize()
    places = max(2, min(4, -int(written.as_tuple().exponent)))
    return abs(Fraction(written) - computed) <= Fraction(1, 2 * 10**places)


def declared_coverage(doc: Doc) -> set[Expect]:
    """What a validator reports under R21."""
    statement, (signers, complete) = payload(doc), verified(doc)
    predicate, reports = statement["predicate"], set()
    if release_subject(statement) is None:
        return reports
    for entry in predicate.get("assessments", []):
        if entry.get("method") != METHOD:
            continue
        name, only = entry["name"], entry.get("subject")
        if name not in COVERAGE_NAMES or only not in (None, *predicate["intents"]):
            reports.add(("R21", "violation"))
        elif name == "intentCoverageAttested" and not complete:
            reports.add(("R21", "info"))
        elif not agrees(entry["value"], (coverage(statement, signers, only) or {}).get(name)):
            reports.add(("R21", "violation"))
    return reports


def manifest_coverage(doc: Doc) -> list[Doc]:
    """The values of the method for a passport, and for each intent if it lists several."""
    statement, signers = payload(doc), verified(doc)[0]
    if statement.get("_type") != STATEMENT_TYPE or not statement["predicate"]["intents"]:
        return []
    listed = statement["predicate"]["intents"]
    values = []
    for only in (None, *(listed if len(listed) > 1 else ())):
        for name, value in (coverage(statement, signers, only) or {}).items():
            values.append({"name": name, "value": float(round(value, 4)),
                           **({"subject": only} if only else {})})
    return values


# --- output and checks -------------------------------------------------------------------


def render(doc: Doc) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def manifest() -> str:
    entries = [
        {"path": f.path, "description": f.description,
         "expect": [{"rule": rule, "level": level} for rule, level in f.expect],
         **({"coverage": values} if (values := manifest_coverage(f.build())) else {})}
        for f in FIXTURES
    ]
    keys = [f"keys/{name}.pub" for name in TRUSTED_KEYS]
    return render({"ois": OIS, "trustedKeys": keys, "trustedRoots": list(TRUSTED_ROOTS),
                   "fixtures": entries})


def outputs() -> dict[Path, str]:
    result = {HERE / f.path: render(f.build()) for f in FIXTURES}
    result[HERE / "manifest.json"] = manifest()
    for name in TRUSTED_KEYS:
        result[HERE / "keys" / f"{name}.pub"] = public_pem(name)
    statement = keyless_passport()
    result[SIGSTORE / "passport-predicate.json"] = render(statement["predicate"])
    result[SIGSTORE / "passport-subject.json"] = render(statement["subject"][0])
    return result


def schema_errors(doc: Doc) -> list[str]:
    doc = payload(doc)
    root = json.loads(SCHEMA.read_text(encoding="utf-8"))
    registry: Registry[Any] = Registry().with_resource(root["$id"], Resource.from_contents(root))
    target, pointer = doc, ""
    if doc.get("_type") == STATEMENT_TYPE:
        target, pointer = doc["predicate"], "#/$defs/passportPredicate"
    validator = Draft202012Validator(
        {"$ref": root["$id"] + pointer}, registry=registry,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )
    return [e.message for e in validator.iter_errors(target)]


def generated_on_disk() -> set[Path]:
    """Fixture files; recorded bundles and trusted roots are inputs, never removed."""
    return {p for folder in ("valid", "invalid") for p in (HERE / folder).glob("**/*.json")}


def check(files: dict[Path, str]) -> list[str]:
    problems = []
    for path, text in files.items():
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            problems.append(f"{path.relative_to(HERE)}: out of date, run generate.py")
    on_disk = generated_on_disk()
    for stray in sorted(on_disk - files.keys()):
        problems.append(f"{stray.relative_to(HERE)}: not generated, remove it")
    if recorded() is not None and not recorded_is_current():
        problems.append(f"{RECORDED.relative_to(HERE)}: signs another passport than "
                        "passport-predicate.json; record it again")
    for f in FIXTURES:
        errors = schema_errors(f.build())
        if f.path.startswith("invalid/schema/") and not errors:
            problems.append(f"{f.path}: expected a schema violation, found none")
        if not f.path.startswith("invalid/schema/") and errors:
            problems.append(f"{f.path}: schema violation: {errors[0]}")
        if payload(f.build()).get("_type") == STATEMENT_TYPE and not errors:
            expected = {e for e in f.expect if e[0] == "R21"}
            if (found := declared_coverage(f.build())) != expected:
                problems.append(f"{f.path}: R21 tagged {sorted(expected)}, computed {sorted(found)}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = outputs()
    if args.check:
        problems = check(files)
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0
    for stray in generated_on_disk() - files.keys():
        stray.unlink()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(FIXTURES)} fixtures and manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
