# fixtures

The conformance test suite of section 11.3. A validator conforms if it reports, for every
fixture, exactly the rules and levels the manifest expects.

## Layout

```
manifest.json            every fixture with its description and expected reports
valid/                   inputs that conform: no violation (warnings may be expected)
invalid/schema/          inputs that break Appendix B
invalid/signature/       DSSE envelopes and Sigstore bundles whose signature does not hold
invalid/<rule>/          inputs that trigger one rule of section 5, R1 to R21
invalid/regulated/<P…>/  inputs that break one rule of the regulated profile (profiles/regulated/v0.3)
invalid/autonomy/<A…>/   inputs that break one rule of the autonomy profile (profiles/autonomy/v0.2)
keys/                    public test keys and the Sigstore trusted root the verifier trusts
sigstore/                input for keyless signing and the recorded Sigstore bundle
generate.py              builds all of the above
```

Each fixture is one OIS document: a single record, a bundle, or a Quality Passport as an in-toto
Statement v1. Fixtures named `signed-…` are DSSE envelopes around a bundle or passport (section
8.3), `keyless-…` fixtures Sigstore bundles around a passport; `invalid/signature/` holds both. Feed every fixture to a validator as it is, with the keys listed in `trustedKeys` and
the Sigstore trusted roots listed in `trustedRoots` as what it trusts.

## Manifest

```json
{
  "ois": "0.3",
  "trustedKeys": ["keys/agent-runtime.pub", "keys/ci-recorder.pub", "keys/passport-issuer.pub"],
  "trustedRoots": ["keys/sigstore-public-good.trusted_root.json"],
  "fixtures": [
    {
      "path": "invalid/R5/same-producer.json",
      "description": "derivedFrom intent, but the developer agent produced both the test and the code.",
      "expect": [
        { "rule": "R5", "level": "violation" },
        { "rule": "R12", "level": "warning" }
      ]
    }
  ]
}
```

`expect` is the exact set of (rule, level) pairs the validator must report. How often a pair is
reported, the path and the message are up to the validator. A fixture conforms when `expect`
holds no violation.

`rule` is `schema` for Appendix B, `signature` for DSSE envelopes and Sigstore bundles (section
8.3), `R1` to `R21` for section 5 (section 11.1) and `<profile>/<rule>` for a profile. `level` is `violation`,
`warning` or `info` (section 11.1).

`coverage` is there for a passport whose release decision satisfies R16 and that has a criterion in
scope: the values the reference method of Appendix D gives with the trusted keys and roots above,
rounded to four decimal places. Entries without `subject` are for all intents of the passport
together; a passport that lists several also has the values of each, with `subject`:

```json
"coverage": [
  { "name": "intentCoverage", "value": 0.6667 },
  { "name": "intentCoverage", "value": 0.5, "subject": "https://ois.acme.example/intents/INT-142@1" }
]
```

They are what the records show, not what the passport declares: an implementation can test its
computation with them, also where R21 has nothing to compare.

Most fixtures are unsigned, so every one whose records carry a `context` expects the R12 warning
for self-declared context. In the signed fixtures, R12 stays silent where the recorder signed.

## How the rules are read

The fixtures pin down choices the specification leaves to the validator. Where this README and
the specification disagree, the specification wins and the fixtures are wrong.

**Scope.** A single record is checked against Appendix B and R17 only. All other rules relate
records to each other and are checked within a bundle or a passport (`predicate.records`). The
fixtures do not use `predicate.bundles`.

**References** are the Ref-typed fields: `producedBy`, `models`, `supersedes` and the `restates` of a
criterion (intent);
`producedBy`, `models`, `inputs`, `context`, `contextRecordedBy` (artifact); `criterion`, `test`,
`subject`, `inputs`, `recordedBy` (evidence); `subject`, `decidedBy`, `models`, `authority`,
`evidence` (decision); the `subject` of a measurement in `measures` or `assessments`; `criterion`, `intent`, `subject`, `reportedBy`, `resolvedBy`, `supersedes`
(finding); `intents`, `scope`, `issuedBy` (passport predicate). URIs such as `source`,
`location`, `run`, `ticket` or `policy.id` are not references. Neither are the entries of
`grants.subjects` and `grants.models` on a delegation: they say what the delegation covers, are
compared as written and need not resolve (section 4.6).

**Resolution.** `<id>@<version>` resolves to the intent or actor with that `id` and `version`.
`<id>` resolves to a record with that `id` and no `version` (artifact, evidence, decision,
finding, human actor). A plain reference to an agent, tool, model or intent therefore does not
resolve.
`<id>@<version>#<key>` resolves to the intent version and then to its criterion with that `key`.

**No cascades.** A check that needs a record behind an unresolved reference is skipped. The
unresolved reference is reported once, under R10 (record missing) or R2 (criterion key missing).

| Rule | Level | What the fixtures expect |
| --- | --- | --- |
| R1 | violation | Every intent with status `approved` has a decision with gate `intent-approval`, outcome `approved`, `subject` `<id>@<version>` and `subjectDigest` equal to the intent's `digest`. |
| R1 | info | That decision's `decidedBy` is not a human actor. |
| R2 | violation | A criterion reference whose intent version resolves, but which has no criterion with that `key`. |
| R3 | violation | Evidence `test` resolves to an artifact of a kind other than `test`, or `subject` to one other than `code` or `build`. |
| R4 | violation | Evidence with `derivedFrom: intent` whose test artifact has no `context`, a `context` with an artifact of kind `code`, or a `context` that includes neither the criterion reference nor an intent version reference that covers it. A version other than the evidence's covers it only if its criterion with the same `key` has the same digest, or if it is an earlier one whose criterion carries over (section 6.3): in one or several steps, each an equal digest or a `restates` that meets R20. |
| R5 | violation | Evidence with `derivedFrom: intent` whose test and subject have `producedBy` actors with the same `id`, in any version. |
| R8 | warning | Evidence `inputs` include a dataset classified `production`. |
| R9 | info | A decision with outcome `waived` whose `decidedBy` is not human. The MUST (rationale) is in Appendix B. |
| R10 | violation | A reference that does not resolve, or two records with the same `id` (and `version` for intents and actors) that differ in content. Intents are compared without `status` and digests (the intent's and its criteria's), so a draft as authored and its approved record count as one; every other record type is compared in full, `digest` included. `supersedes` is a reference like any other, so the history a document claims is always carried and checkable. |
| R11 | violation | A decision with gate `evidence-revocation` whose `subject` is not an evidence record. Rationale and outcome are in Appendix B. |
| R12 | warning | An artifact with `context` whose `contextRecordedBy` is missing or equals `producedBy` by actor `id`, or whose document is not signed by that actor (see Signatures). |
| R13 | warning | A passport lists an intent version that a current finding with severity `high` or `critical` references through `intent`, or through a `criterion` of that version, and that finding is not resolved. The current finding is the last of its `supersedes` chain. It is resolved if a decision with gate `finding-resolution`, outcome `approved` and the current finding as `subject` exists, made by an actor whose `id` is not `producedBy`, `recordedBy` or `decidedBy` of any record in its `resolvedBy` (R14). |
| R14 | violation | Two findings supersede the same finding. |
| R15 | violation | A passport lists an intent version that is not `approved`, or for which a later version with status `withdrawn` exists. |
| R15 | info | A later version is approved, by a decision made before `issuedAt`. |
| R16 | violation | A passport without a decision with gate `release`, outcome `approved` or `passed`, whose `subject` is an artifact of kind `build` that covers every entry of the statement's `subject`. An entry is covered when one of its digests equals the digest of the same algorithm of that build artifact or of an artifact its `inputs` list; inputs of inputs do not count. Two release decisions that each cover a part do not add up. |
| R17 | violation | An intent `digest` or criterion `digest` whose `sha256` differs from the value computed by section 6.4, with the statement of a criterion in its normal form. |
| R18 | violation | A decision with `authority` that resolves to a decision which is not a delegation with outcome `approved`, whose `subject` differs from the decision's `decidedBy` as written, whose `grants.gates` lack the decision's `gate`, whose `grants.subjects` are present and lack the decision's `subject`, whose `grants.models` are present and lack an entry of the decision's `models`, whose `decidedAt` is later than the decision's, or whose `grants.validUntil` is earlier than it. Also a delegation that carries `authority`, whose `subject` resolves to a record that is not an actor, or whose `decidedBy` and `subject` name actors with the same `id`. An `authority` that does not resolve is R10's concern. |
| R18 | violation | A decision with `authority` whose delegation is the `subject` of a decision with gate `delegation-revocation` with a `decidedAt` that is not later than the decision's; at the same moment the delegation no longer holds. Also a `delegation-revocation` whose `subject` resolves to anything but a decision with gate `delegation`. Its rationale and outcome, and that it carries no `authority`, are in Appendix B. |
| R18 | info | A delegation or a `delegation-revocation` whose `decidedBy` is not a human actor. |
| R19 | violation | An entry of `models` on an intent, an artifact or a decision that resolves to an actor of a kind other than `model`. An artifact whose `producedBy`, or a decision whose `decidedBy`, resolves to an actor of kind `agent` and that lists no `models`. An intent without `models` is not reported. |
| R20 | violation | A `restates` that names another `key`, another intent, or the same or a later version, or that resolves to a criterion with another `kind` or another `target`. Two targets are compared as JSON values, a missing one equals only a missing one. A `restates` that does not resolve is the concern of R10 or R2. |
| R20 | info | A `restates` that meets the rule but resolves to a criterion with the same digest. |
| R21 | violation | An entry of the predicate's `assessments` with the method URI of Appendix D and a name the appendix does not define, a `subject` that is not one of the passport's `intents`, or a `value` that is not a number or does not agree with the computed value: they differ by more than half a unit of the last declared decimal place, counted as two places at least and four at most. Compare exactly or with a small tolerance: at a tie, such as 0.37 for 0.375, the value agrees. Without a criterion in scope no value agrees. `assessments` of decisions are not compared. |
| R21 | info | An entry `intentCoverageAttested` in a passport that is not signed or whose signatures are not all verified. An entry with another fault, an unknown name or `subject`, is a violation all the same. |

R21 is skipped where R16 is violated. R6 and R7 are not checked (section 5) and have no fixtures of
their own; that evidence is stale shows in the coverage of a passport. The parts of R9 and R11 that
Appendix B already enforces are fixtures under `invalid/schema/`.

## Signatures

The test keys are Ed25519 keys derived from a fixed seed in `generate.py`; anyone can derive the
private keys, so they serve for fixtures only. Ed25519 signs deterministically, which keeps the
signed fixtures reproducible.

- **Envelope.** A DSSE envelope has `payloadType`, `payload` (standard base64) and `signatures`,
  each with `keyid` and `sig` (standard base64). A signature covers the DSSE v1 pre-authentication
  encoding of payload type and payload. The payload is the JSON of a passport (payload type
  `application/vnd.in-toto+json`) or of a bundle (`application/vnd.ois+json`); the rules apply
  to it as to an unwrapped document.
- **Key ids.** A `keyid` is the lowercase hexadecimal SHA-256 of the key's DER-encoded
  SubjectPublicKeyInfo, so a verifier derives it from the key it trusts.
- **Trust.** The verifier decides which public keys it trusts; nothing in the document can make
  it trust a key. The fixtures trust the keys in `trustedKeys`.
- **Attribution.** An actor signed the document when a signature verifies under a trusted key
  whose key id equals the actor's `identity.keyId` (section 8.3), or, for keyless signatures,
  when its certificate identity equals the actor's `identity.issuer` and `identity.subject`.

**Keyless signatures (Sigstore).** A Sigstore bundle (media type
`application/vnd.dev.sigstore.bundle.v0.3+json`, as `actions/attest`, cosign and sigstore-python
write it) carries a DSSE envelope, a short-lived certificate and a transparency log entry. It is
verified against the trusted roots of `trustedRoots`: certificate chain, log entry and signature.
A verified signature is attributed to the actor whose `identity.issuer` equals the certificate's
OIDC issuer (extension 1.3.6.1.4.1.57264.1.8) and whose `identity.subject` equals its subject
alternative name, exactly. For a GitHub Actions workflow these are
`https://token.actions.githubusercontent.com` and
`https://github.com/<owner>/<repo>/.github/workflows/<file>@<ref>`. Without a trusted root the
bundle cannot be checked (warning); a bundle that does not verify counts as unsigned (violation).

Keyless signatures cannot be generated reproducibly, so they are recorded:
`.github/workflows/sigstore-fixtures.yml` signs `sigstore/passport-predicate.json` and its bundle
is committed as `sigstore/passport.sigstore.json`. `generate.py --check` fails when the predicate
changed and the bundle must be recorded again; until then the two keyless fixtures are left out,
because the recorded bundle signs a passport the current rules may no longer accept. The trusted root is a snapshot of the public-good
instance's; it keeps verifying the recorded bundle, while bundles signed after a key rotation need
a newer one.

| Rule | Level | What the fixtures expect |
| --- | --- | --- |
| signature | violation | An envelope without signatures, with a payload type other than the one its payload requires, or with a signature under a trusted key id that does not verify. |
| signature | warning | A signature whose key id is not trusted, or a Sigstore bundle without a trusted root: it cannot be checked. |

An envelope with a `signature` violation counts as unsigned: no actor signed it. A signature by
an untrusted key attributes nothing either. R12 then reports the recorded contexts as
self-declared, as for an unsigned document.

## Profiles

A document is checked against a profile when one of its records lists the profile's URI in
`profiles`; the profile's rules then apply to the whole document, as for the core rules, unless
a rule names the records it applies to. A validator that does not know a profile ignores it. The
fixtures cover the example profile [regulated/v0.3](../profiles/regulated/v0.3/), whose rule IDs
are `regulated/P1` to `regulated/P4`, and the profile [autonomy/v0.2](../profiles/autonomy/v0.2/)
with `autonomy/A1` (level violation):

| Rule | What the fixtures expect |
| --- | --- |
| regulated/P1 | An intent without `risk`. |
| regulated/P2 | A decision with gate `intent-approval` or `release` whose `decidedBy` resolves to an actor that is not `human`. An unresolved actor is R10's concern. |
| regulated/P3 | A passport that is not a DSSE envelope or Sigstore bundle with at least one signature. Whether the signature holds is the `signature` rule's concern. |
| regulated/P4 | An evidence record whose `inputs` include an artifact of kind `dataset` classified as `production`. R8 reports its warning too. |
| autonomy/A1 | An actor of kind `agent` that lists the profile and carries no `extensions["io.openintentschema.autonomy"].level` that is an integer from 0 to 3. Agents that do not list the profile are not reported. |

## Digests

Intent and criterion digests are computed by `generate.py` with RFC 8785, the criterion digest
over the normal form of the statement (section 6.4), independently of any validator. Artifact and passport subject digests stand for external content that no validator
can read; they are stable placeholder values.

## Changing fixtures

Never edit the JSON files by hand. Change `generate.py`, then:

```bash
uv run fixtures/generate.py           # rewrite fixtures and manifest
uv run fixtures/generate.py --check   # what CI runs
```

`--check` fails if a file is out of date or stray, if a fixture outside `invalid/schema/` breaks
the schema or one inside it does not, or if a passport's declared coverage does not give the R21
reports the fixture expects. `generate.py` computes the reference method on its own, independently
of any validator.
