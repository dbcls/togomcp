# Report format

Write for a reader who knows the field and has not seen your queries. Use the user's
language. Keep the working notes out unless asked for.

## 1. Main claim and conclusion

One sentence for the claim, one to three for the conclusion, in the paper's terms.
State whether you had the full text or only the abstract.

## 2. Verdict in one line

Whether the premises that matter hold, and what is most in doubt. For example:
"Four of five premises are supported, three of them independently of this paper; the
step from X to Y rests on a premise the databases do not cover."

## 3. The argument, step by step

One block per tested premise, in the order of the argument. Put a CONTRADICTED premise
first if there is one.

```
Step n: <what the paper observed> → <what it infers>
Premise:   <the known fact the inference needs>
Criterion: supported if <...>; contradicted if <...>
Result:    <the returned value, with its ID and database>
Verdict:   SUPPORTED | PARTIAL | CONTRADICTED | SILENT | NOT CHECKABLE
Source:    independent | same paper | shared source | not traceable (<PMIDs>)
```

With more than about four premises, give a table (premise, result, verdict, source) and
write out only those that need explanation.

Keep the paper's own observations visibly separate. They are new data and have no
verdict.

## 4. Gaps

For each CONTRADICTED premise: what conflicts, and which false mismatches you excluded.

For each SILENT premise: the most likely reason (query artifact, scope, curation lag,
textbook, candidate novelty), your confidence, and what would settle it. For a
candidate novelty, say how each of the other four was excluded. A gap is a question
about why the databases are silent, not proof of a discovery.

## 5. Limits

- Premises identified but not tested.
- Premises checked with the general procedure.
- Criteria changed after seeing a result, and why.
- Databases that were unreachable.
- The date of the queries. The same check can give a different answer after a
  database release.

Databases record what has been curated. Support means that the premise agrees with
curated knowledge, not that the experiment was done well: methods, statistics and
controls are outside this check.
