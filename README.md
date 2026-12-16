# renovate-config

Shared [Renovate](https://docs.renovatebot.com/) configuration presets for
[twistymaze](https://github.com/twistymaze) repositories.

## Presets

Reference these from a repo's `.github/renovate.json` via `extends`.

### `:default`

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github>twistymaze/renovate-config:default"]
}
```

Shared baseline policy, **no auto-merge**. Every PR is assigned to `ervwalter`
so it gets noticed and merged manually. Includes:

- `config:recommended`, semantic commits, dependency dashboard
- Digest pinning for Docker images and GitHub Actions (supply-chain hygiene)
- 5-day minimum release age (supply-chain cooldown); security fixes fast-tracked to 12h
  (via `vulnerabilityAlerts`, whose default would otherwise skip the cooldown entirely)
- Updates with no release timestamp (e.g. GitHub Action digest bumps) are treated as
  stable rather than leaving `renovate/stability-days` pending forever
  (`minimumReleaseAgeBehaviour: timestamp-optional`); `pin`/`pinDigest` updates skip the
  cooldown since they only pin what is already in use
- OSV vulnerability alerts
- Major updates batched into one PR per dependency manager, separate from the non-major batch
- All non-major updates batched into a single PR
- No hourly PR creation limit; Renovate's default concurrency limits still apply
- Temporary: `npmrc: "allow-remote=all"` (merged with each repo's `.npmrc`) to work
  around npm 12 rejecting official registry tarballs during bundled-dependency
  inspection (`EALLOWREMOTE`, [npm/cli#9800](https://github.com/npm/cli/issues/9800)).
  This applies only to Renovate runs, not local or CI npm. A repo that sets its own
  `npmrc` replaces this value. Remove it once the hosted Renovate runner ships the
  upstream fix.

Use this for repos that should review/merge dependency PRs by hand.

### `:auto-merge`

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github>twistymaze/renovate-config:auto-merge"]
}
```

Extends `:default` and enables Renovate's native GitHub squash auto-merge
(`automerge: true`, `automergeType: "pr"`, `automergeStrategy: "squash"`,
`platformAutomerge: true`) for non-major updates, lockfile maintenance, security
fixes, and **major GitHub Actions updates only**. Assignees are cleared on
auto-merged PRs to avoid notification spam; other major updates stay assigned to
`ervwalter` for manual review.

Repos using this preset must have required status checks, `allow_auto_merge`,
and squash merging enabled in GitHub repository settings. To opt a specific
dependency out of auto-merge, set `"automerge": false` in a repo-local
`packageRule`.
