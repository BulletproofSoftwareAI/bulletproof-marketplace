# Releasing (maintainers)

1. In the plugin repo: bump `version` in `.claude-plugin/plugin.json`, add the CHANGELOG entry, merge to
   `main`, and tag `<plugin>--v<version>` on that commit (bulletproof-compliance: the product
   release tag `v<version>`, whose version `plugin/.claude-plugin/plugin.json` spells the semver way,
   `0.1.0-dev.14` for `v0.1.0.dev14`).
2. Here: move the entry's `ref` to the new tag and its `sha` to the commit that tag points at
   (`git rev-parse '<tag>^{commit}'` in the plugin repo: the full 40-character SHA). Claude Code
   installs the `sha`, so a tag that is moved later does not change what users get, and an entry
   whose `sha` was not moved with its `ref` still installs the previous release. Then run

   ```bash
   claude plugin validate .
   python3 scripts/check-release.py --repos-root <dir holding the bulletproof-* checkouts>
   ```

3. Test the install path before publishing:

   ```bash
   python3 scripts/dev-marketplace.py --repos-root <dir> --ref <branch> --out /tmp/bp-dev
   CLAUDE_CONFIG_DIR=/tmp/bp-dev-home claude plugin marketplace add /tmp/bp-dev
   CLAUDE_CONFIG_DIR=/tmp/bp-dev-home claude plugin install context-guard@bulletproof-dev
   ```

   `--ref` is applied to every entry, so it must be a branch (or other ref) that exists in every
   repo; a release tag (`<plugin>--v<version>`) exists in one repo only. The script exits 1 and
   names the repos that lack the ref, without writing a catalog.

   **Dependencies resolve through tags, not through `--ref`.** Claude Code finds a plugin's
   `dependencies[]` (conductor-dev needs conductor-kernel) by looking for a `<plugin>--v<version>`
   tag in the dependency's repo. With `--ref <branch>` and no tags,
   `claude plugin install conductor-dev@bulletproof-dev` fails with
   `Dependency "conductor-kernel@bulletproof-dev" has no git tag satisfying >=0.2.0 <0.3.0-0`.
   Either install conductor-kernel first and then conductor-dev, or test on throwaway clones that
   carry the release tags (never tag the real repos for a test). `dev-marketplace.py` prints a
   note when this applies.

   `check-release.py` checks each tag is reachable from `main`; before the release branch is
   merged, run it on throwaway tagged clones with `--main-branch <branch>`.

4. Service repos that ship a container image: build it, then apply the image release rule
   (needs `trivy` on `PATH`). It blocks any HIGH/CRITICAL that has a fix and any HIGH/CRITICAL in a
   language package; base-OS findings with no upstream fix are written to the repo's
   `docs/SECURITY-ACCEPTED-RISK.md`, which is committed with the release.

   ```bash
   python3 scripts/image-risk.py <image:tag> <repo>/docs/SECURITY-ACCEPTED-RISK.md --repo-name <repo>
   ```

   Exit 0 = release may proceed, 1 = blockers listed, 2 = the scan cannot be trusted (trivy is
   not on `PATH` or cannot be run, trivy failed, or it printed no usable JSON report with a
   `Results` list). An image with no packages
   at all (for example `FROM scratch` around a static binary) always exits 2, by design: there
   is no evidence to pass. `--help` lists the rules.

   **Blind spot:** trivy does not scan, as language binaries, files that an OS package manager
   installed (for example a Go toolchain from `apk add go`), and the distribution's advisory
   feed may not list the upstream language CVEs for them. image-risk cannot see those. Prefer
   language runtimes and toolchains copied from an upstream build stage over OS packages, and
   for any that remain, scan the binary directly (copy it out of the image and run
   `trivy rootfs --scanners vuln --severity HIGH,CRITICAL <dir>`).
