# sr18-emu

Project goal and qualification criteria are in `OBJECTIVE.md` and
`ACCEPTANCE.tsv`. The source layout is described in `doc/architecture.md`.
Use C++23, CMake/Ninja and the checked-in Clang formatting and lint settings.
Store manufacturer files and private analysis under `build/local/`. Track
reference provenance in `doc/downloads.json`.

## GitHub issue and branch workflow

- Each host or agent may own and work on one active branch with one associated
  open GitHub issue at a time. Name the branch `{hostname}/{issueid}_{issuename}`.
  Use the hostname, the issue number without `#`, and a branch-safe issue title.
- The agent that owns the branch opens its pull request with `gh pr create`
  and merges it with `gh pr merge` into the repository's default branch,
  `main` or `master`, after the required checks and approvals pass.
