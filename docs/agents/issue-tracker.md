# Issue tracker: GitHub

Issues and tickets for this repo live as GitHub issues. Use the `gh` CLI for all operations. Specs are the exception: they are Markdown files in `spec/`, never issues (see [specs.md](specs.md)).

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Make an issue a sub-issue of a parent**: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>` afterwards (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>` (database id, as in **Blocking** below). Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Blocking**: GitHub's **native issue dependencies**, the canonical, UI-visible representation. Add an edge with `gh issue create --blocked-by <n>,<n> ...` or `gh issue edit <child> --add-blocked-by <blocker>` (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's numeric **database id** (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, _not_ the `#number` or `node_id`). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Count open blockers**: `gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by` (open blockers only; 0 means startable). `gh issue view <n> --json blockedBy` also lists closed blockers, so filter it: `--jq '[.blockedBy.nodes[] | select(.state == "OPEN")] | length'`.
- **Comment on an issue**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: post the explanation with `gh issue comment <number> --body "..."`, then `gh issue close <number>`. On an already-closed issue, `gh issue close --comment` drops the comment and still exits 0.

Infer the repo from `git remote -v`; `gh` does this automatically when run inside a clone.

File issues only into the user's own repo. Never file into `mattpocock/skills` (the repo these skills come from) unless the user owns it. In a fork, `gh` can default to the upstream parent, so before the first `gh issue create` of a session, check the target with `gh repo view --json nameWithOwner` and confirm it with the user if it is not their repo.

## Effort and Priority

Every issue has two GitHub issue fields, **Effort** and **Priority**. Fill in both when you create an issue, and include them in any ticket breakdown shown to the user for approval. If the scope of an open issue changes, update them.

**Effort** is a Scrum-style estimate on the Fibonacci scale: 1, 2, 3, 5, 8, 13. One point is one hour of work for a human developer, including tests, docs and review fixes. Never estimate agent time. Round up between two values. If a ticket comes out above 13, propose splitting it.

**Priority** says how much the issue matters, not when it can start; blocking edges already say that.

| Priority | Use for |
| --- | --- |
| `Urgent` | Something in use is broken, or data or secrets are at risk. Stop other work for it. |
| `High` | Later features are built on it, or it holds up most of the remaining work |
| `Medium` | Needed to finish its milestone. The default. |
| `Low` | The milestone could finish without it |

An issue never has a lower priority than one it blocks.

`gh issue create` and `gh issue edit` can't set these fields, so set them afterwards through the API:

```bash
gh api graphql -f query='mutation($issue: ID!, $effort: Float!, $priority: ID!) {
  setIssueFieldValue(input: {issueId: $issue, issueFields: [
    {fieldId: "IFN_kgDOAxgZ6g", numberValue: $effort}
    {fieldId: "IFSS_kgDOAxgZqg", singleSelectOptionId: $priority}
  ]}) { clientMutationId }
}' -f issue="$(gh issue view <n> --json id --jq .id)" -F effort=5 -f priority=IFSSO_kgDOBWs-tQ
```

| Priority | Option id |
| --- | --- |
| `Urgent` | `IFSSO_kgDOBWs-sw` |
| `High` | `IFSSO_kgDOBWs-tA` |
| `Medium` | `IFSSO_kgDOBWs-tQ` |
| `Low` | `IFSSO_kgDOBWs-tg` |

If an id is rejected, the fields were changed on GitHub. Look up the new ids and update this section:

```bash
gh api graphql -f query='{repository(owner: "Wolfyre243", name: "chrysos") {issueFields(first: 20) {nodes {
  ... on IssueFieldNumber {id name}
  ... on IssueFieldSingleSelect {id name options {id name}}
}}}}'
```

Read an issue's values with `gh api repos/Wolfyre243/chrysos/issues/<n>/issue-field-values`.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

When set to `yes`, PRs run through the same labels and states as issues, using the `gh pr` equivalents:

- **Read a PR**: `gh pr view <number>`, then `gh pr view <number> --comments` (off a TTY, `--comments` prints only the comments, not the body), and `gh pr diff <number>` for the diff.
- **List external PRs for triage**: `gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Comment / label / close**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either: resolve with `gh pr view 42` and fall back to `gh issue view 42`.

## When a skill says "publish to the issue tracker"

- **A spec** (`/to-spec`): write it to `spec/<NN>-<slug>.md` on its own branch, following [specs.md](specs.md). Don't create an issue or apply a label; the file's status line takes the label's place.
- **Anything else**, including tickets made from a spec: create a GitHub issue, then set its [Effort and Priority](#effort-and-priority).

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above. If the ticket starts with a `Spec:` line, read that file too.

## When a skill looks for the spec

It is the file in `spec/` named by the ticket's `Spec:` line, by the path the user gave, or by the branch name.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (see **Make an issue a sub-issue of a parent**). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: see **Blocking** under Conventions.
- **Frontier query**: list the map's open children (`gh issue list --state open`, scoped to the map's sub-issues / task list), drop any with an open blocker (see **Count open blockers**, or an open issue in the `Blocked by` line) or an assignee; first in map order wins.
- **Claim**: `gh issue edit <n> --add-assignee @me`, the session's first write.
- **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer (gist + link) to the map's Decisions-so-far.
