# Profile: autonomy levels, v0.2

**URI:** `https://openintentschema.io/profiles/autonomy/v0.2`
**For:** OIS 0.3. [Version 0.1](../v0.1/) holds the same rule for OIS 0.2 and stays published.
**Status:** draft.
**Schema:** [`profile.schema.json`](profile.schema.json)

The profile grades how independently an agent acts. The core records who decided and under which
delegation (R18); it does not grade autonomy. Until OIS 0.1 the level was the actor member
`autonomyLevel`; the first design partner round moved it here.

## Extension

The profile defines the extension namespace `io.openintentschema.autonomy` on actor records:

| Member | Type | Presence | Description |
| --- | --- | --- | --- |
| `level` | integer 0–3 | REQUIRED | The autonomy level of this actor version. |

```json
{ "ois": "0.3", "type": "actor", "id": "https://ois.acme.example/actors/qe-agent",
  "createdAt": "2026-09-01T08:00:00Z", "kind": "agent", "name": "QE agent", "version": "2.1",
  "profiles": ["https://openintentschema.io/profiles/autonomy/v0.2"],
  "extensions": { "io.openintentschema.autonomy": { "level": 2 } } }
```

The levels have a fixed meaning. How a level is assigned is out of scope.

| Level | Name | Meaning |
| --- | --- | --- |
| 0 | Suggest | The actor only proposes. A human performs the action. |
| 1 | Full review | Every output is reviewed by a human before it takes effect. |
| 2 | Sampled review | Outputs take effect after risk-based or sampled human review. |
| 3 | Autonomous within policy | Outputs take effect when all policy gates pass. |

A change of level is a change of the agent's settings and needs a new actor version
(specification section 4.4).

## Rules

| ID | Rule | Checked by |
| --- | --- | --- |
| A1 | An actor of kind `agent` that lists this profile MUST carry the extension `io.openintentschema.autonomy` with `level`, an integer from 0 to 3. | schema |

A validator that supports this profile reports a broken rule as a violation with the rule ID
`autonomy/A1`. The rule applies to the agents that list the profile, not to every agent of a
bundle that holds one: a bundle may carry agents of teams that do not grade autonomy. The
conformance fixtures under `fixtures/invalid/autonomy/` test the rule.

## Open questions

- Should a level limit the gates an agent may decide, for example no `release` decision below
  level 3 without a delegation?
- Should the level be stated per gate or per kind of output, where one agent reviews its merges
  fully but samples its test code?
