# Specs

A spec is a Markdown file in `spec/` at the repo root, reviewed on its own branch before anyone builds it. Specs are never GitHub issues; the tickets made from them are.

## Writing a spec

1. **Number and name it.** Take the next two-digit number after the highest in `spec/`, checking open `spec/*` branches too, and a short kebab-case slug: `02-auth`.
2. **Create the branch** `spec/<NN>-<slug>` from an up-to-date `main`. If the current branch already has that name, use it. One spec per branch.
3. **Write** `spec/<NN>-<slug>.md` using the `/to-spec` template, under this header:

   ```markdown
   # <NN>: <Title>

   - Status: draft
   - Date: YYYY-MM-DD
   - Roadmap: <the roadmap item it delivers, linked>
   ```

4. **Keep the branch to the spec** and the docs, ADRs and glossary terms it settles. Code goes on implementation branches.
5. **When the user approves it**, set the status to `ready-for-agent` and merge the branch straight into `main`. Open a pull request only if the user wants one. Merge before making tickets, since they point at the spec's path.

## Status

| Status | Meaning |
| --- | --- |
| `draft` | Being written or reviewed |
| `ready-for-agent` | Approved by the user; tickets can be made from it |
| `implemented` | Every ticket is closed |

The status line replaces the triage label for specs. Only the user approves a spec.

## After the merge

- `/to-tickets spec/<NN>-<slug>.md` creates one GitHub issue per ticket. Each starts with `Spec: spec/<NN>-<slug>.md`, since there is no parent issue to link. Each gets an [Effort and a Priority](issue-tracker.md#effort-and-priority), shown in the breakdown the user approves.
- Implementation branches start from `main`, and never reuse the `spec/` prefix.
- If the work shows the spec is wrong, change the spec in the same pull request as the code, along with any open tickets it affects.
- The pull request that closes the last ticket sets the status to `implemented`. After that the spec is a record: `docs/` describes the system as it is, and a later change gets a new spec.
