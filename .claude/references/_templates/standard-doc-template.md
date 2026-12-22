---
id: <lang>/<doc-name>            # e.g. java25/error-handling
title: <Concept Name>
code: <SHORT>                    # rule prefix segment, e.g. ERR → J-ERR-01
load_when: <one line — the task signals that should cause an agent to load this doc>
related: [<lang>/<other-doc>]
---

# <Concept Name>

<One or two sentences: what this concept is and why we standardise it.>

## Rules

| ID | Level | Rule |
|---|---|---|
| <P>-<SHORT>-01 | MUST | <Imperative, testable statement.> |
| <P>-<SHORT>-02 | SHOULD | <…> |
| <P>-<SHORT>-03 | MUST NOT | <…> |

## Examples

### <P>-<SHORT>-01 — <short name>

```<lang>
// ❌ Don't
```

```<lang>
// ✅ Do
```

## Template

<Smallest complete, copy-paste starting point an agent can fill in. Use `{{placeholders}}`.>

```<lang>
```

## Review checklist

- [ ] <P>-<SHORT>-01 <how a reviewer verifies it>
- [ ] <P>-<SHORT>-02 <…>
