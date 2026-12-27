# Maintained downstream: Hermes Agent

This fork carries narrowly scoped integration changes while continuing to incorporate upstream Hermes development. Prefer supported configuration/plugins and remove downstream patches when upstream genuinely replaces them.

- Owned repository: https://github.com/LiterallyBlah/hermes-agent
- Maintained branch: `blahsec-integration`
- Vendor repository (`upstream`): https://github.com/NousResearch/hermes-agent
- Current vendor baseline: v1.1.1, `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec`.
- Initial vendor baseline: `c314285f077e91937c995d419b9fa40af9eb4981`.
- `origin` is the owned fork; `upstream` is the vendor. Verify both URLs before updates/pushes.

## Update contract

**An update means merging selected upstream changes into our maintained code, validating the combination, and promoting that tested candidate. It does not mean resetting to a stock release or synchronising our custom branch to the vendor.**

Do not use an ordinary `hermes update`, release-channel switch, fork force-sync, reset, or reinstall as a substitute for this procedure. The vendor updater has useful preservation/recovery mechanisms, but preserving an edit or a rescue ref is not proof that the running release still contains a working downstream feature. Existing source checkouts, package-manager environments and running gateways may point at different revisions; discover the installation actually executing the work.

1. Inspect the live launcher, installation-bound source, active services/gateway authority, branch/remotes and working tree. Preserve unrelated edits and feature branches. Never automatically stage, stash, reset or commit someone else's work. Use an isolated candidate worktree.
2. Fetch the owned fork and vendor. Read the selected upstream release's changes. Create an `update/<release>` candidate from `origin/blahsec-integration`, then merge the exact chosen upstream tag/commit. Keep the maintained patch set rather than replacing it with one side of a conflict.
3. Review the patch ledger and existing native extension points. When upstream provides equivalent behaviour, remove our replacement code in a separate focused change, preserving compatibility and behavioural tests. A similarly named setting or feature is not enough.
4. Read root/area `AGENTS.md`, `CONTRIBUTING.md` and the current package-manager instructions. Provision isolated development/test environments through Hermes PM; do not mutate live environments with pip/uv. Run the canonical `scripts/run_tests.sh` for the changed contract and relevant regression surface, `python scripts/check` for blocking lint, and the release/full-suite checks required by the checkout. Use isolated homes/runtime directories, no real credentials or live user state. Do not bypass HomeIOGuard or weaken tests to obtain a pass.
5. Build/package the combined candidate through the supported package manager. Record the tested commit, dependency/build identity and check results. Account for cross-version gateway protocol/client compatibility and all active frontends before activation.
6. Back up affected configuration, profile/session state and supported install metadata separately from Git, preserving file permissions and secret isolation. Reuse still-applicable evidence rather than rerunning unrelated experiments. Never silently omit uncommitted fixes that the live installation currently depends on; either preserve them during a selective deployment or explicitly integrate them under their own authorised work.
7. Review, promote and push the tested candidate to `blahsec-integration`, then independently read back its remote commit. Activate through the actual installation's supported mechanism. Restart/reload only the relevant authority and clients, respecting active work. Existing processes may retain imported old code.
8. Verify real CLI/ACP/gateway behaviour and the downstream acceptance checks after activation. Retain a compatible rollback code/environment/state combination. Roll back deliberately on failure, not by deleting useful partial work.

Example source preparation:

```sh
git remote -v
git fetch origin
git fetch upstream --tags
git worktree add -b update/RELEASE ../hermes-update-RELEASE origin/blahsec-integration
cd ../hermes-update-RELEASE
git merge --no-ff UPSTREAM_REF
# Resolve, inspect, provision, test and build before promoting/deploying.
```

No scheduled merges, unattended deployment, publication upstream, new infrastructure or spend is implied. Update when requested; batch maintenance into a tested candidate.

## Integration ledger

### Patches carried on v1.1.1

A patch is dropped only when its own behavioural test passes on the plain vendor release.

| Patch | Files | Decision | Evidence on plain v1.1.1 |
|---|---|---|---|
| Admitted-turn usage reports cache read/write (PR #1) | `gateway/run_turn_runner.py` | Keep | `tests/gateway/test_turn_runner_cache_usage.py`: 2 of 2 fail |
| `skills.index_preamble: on_demand` (PR #2) | `agent/skill_utils.py`, `agent/prompt_builder.py`, `hermes_cli/config_defaults.py`, docs | Keep | `tests/agent/test_skills_index_preamble.py`: 3 of 8 fail |
| `execute_code` kernels end with their run (PR #3) | `tools/code_kernel.py`, `tools/code_kernel_remote.py`, `agent/conversation_loop.py`, `hermes_cli/config_defaults.py`, docs | Keep | No run scope upstream; `tests/tools/test_code_kernel_run_scope.py` cannot import it |
| Host-wide lock helper (PR #3) | `tools/host_lock.py` | Keep | Absent upstream |
| ACP prompts honour the busy preference (`steer`) | `acp_adapter/gateway_busy.py`, `acp_adapter/gateway_server.py` | Keep | Absent upstream |
| A failed compression retry on the main model restores the auxiliary route | `agent/context_compressor.py`, `agent/context_compressor_summary.py` | Keep | `tests/agent/test_compression_fallback_attempt_scope.py`: 1 of 4 fails |
| Codex model list uses a live pooled login when the stored one has expired | `hermes_cli/auth_codex.py` | Keep, reduced to the selection rule | `tests/hermes_cli/test_codex_catalog_expired_singleton.py`: 1 of 8 fails |
| Auxiliary client picks the pool login for the requested model | `agent/auxiliary_client.py` | Drop | Upstream does this; our test passes unchanged |
| Queued controls accept the local source | `gateway/session_queued_controls.py` | Drop | Upstream does this; our test, ported to the new names, passes |
| `/compress` explains a no-op | `acp_adapter/commands.py` | Drop | Upstream does this; our test, ported, passes |
| `agent/profile_owned_registry.py` | itself | Drop | Orphan: nothing imports it |

Upstream tests changed because a kept patch changes the behaviour they describe:

- `tests/hermes_cli/test_codex_catalog_quota_cooldown.py`: the case that lists a refreshable expired stored login's own catalogue is removed. Upstream chose that on purpose; we choose the live pooled login.
- `tests/agent/test_context_compressor_overload.py`: a fresh attempt tries the auxiliary route again, so the case fails both routes.
- `tests/acp_adapter/test_gateway_replay_gap.py`, `test_gateway_submit_retry.py`, `test_gateway_unacked_slash.py` and `tests/hermes_cli/test_gateway_client_recovery_backlog.py`: the fakes answer the busy-preference read.

### Uncommitted deployment changes folded in (27 paths)

| Path | Result |
|---|---|
| `acp_adapter/gateway_busy.py`, `acp_adapter/gateway_server.py` | Kept (busy steer) |
| `agent/context_compressor.py`, `agent/context_compressor_summary.py` | Kept (compression route) |
| `hermes_cli/auth_codex.py` | Kept, reduced |
| `hermes_cli/codex_models.py`, `hermes_cli/models.py` | Dropped: upstream has its own `resolve_codex_catalog_credentials`, which the kept rule now changes |
| `agent/auxiliary_client.py`, `gateway/session_queued_controls.py`, `acp_adapter/commands.py`, `agent/profile_owned_registry.py` | Dropped, see above |
| `tests/acp_adapter/test_gateway_busy_steer.py`, `test_gateway_replay_gap.py`, `test_gateway_submit_retry.py`, `test_gateway_unacked_slash.py` | Kept |
| `tests/agent/test_compression_fallback_attempt_scope.py`, `tests/hermes_cli/test_codex_catalog_expired_singleton.py` | Kept |
| `tests/acp_adapter/test_compress_noop_feedback.py`, `tests/agent/test_auxiliary_codex_model_scoped_credentials.py`, `tests/gateway/test_queued_controls_local_policy.py` | Dropped with their patches |
| `tests/agent/test_auxiliary_client.py`, `test_codex_cloudflare_headers.py`, `test_codex_usage_attribution.py`, `tests/plugins/image_gen/test_openai_codex_provider.py` | Dropped: only fitted fakes to the dropped auxiliary-client signature |
| `tests/agent/test_required_capabilities.py`, `tests/run_agent/test_request_tool_snapshot.py`, `tests/test_profile_plugin_runtime_isolation.py` | Dropped: they call symbols that exist in neither source |

### Checks on this fork

`.github/workflows/downstream-tests.yml` runs the vendor suite and `scripts/check` on standard runners. Move its `VENDOR_BASE` with each vendor update. The vendor's own workflows need runners this fork does not have.

### Config changes to review when activating v1.1.1

The v1.1.1 config migration (52 to 61) rewrites some saved values, including `delegation.max_iterations: 250` and `lsp.enabled: true`. Its new defaults also turn on proactive behaviour (`cron.proactive`, `display.prompt_suggestions`, `plugins.auto_apply`, `compression.prepare_ahead`). Back up `config.yaml`, migrate, then set the values you want to keep, before starting a gateway.

### Retired

The external-run gateway changes introduced by `171d79e10952ecffb1fbc1a823b762b555f852e8` and its cleanup-test follow-up have been retired by owner request. The Paperclip integration is being moved to an adapter-owned Python-library process around the existing Hermes APIs; its credentials, supervision and cancellation belong at that integration boundary, not in the shared gateway.

That retirement restored the executable source to the initial vendor baseline; the patches above are later. It does not remove unrelated local runtime fixes, profiles, credentials, memory or session history. The abandoned capability remains in Git history for reference, not as an active dependency. Do not reintroduce it merely to support the former CLI/SSH adapter.

## State and other local work

This source fork must not contain profiles, provider tokens, board credentials, runtime overlays, user memory, session databases, logs or private deployment details. Profiles are state separation, not separate installed code; a shared-gateway code update can affect multiple frontends. Native extension/plugin compatibility and profile boundaries remain required.

The original deployment checkout can contain unrelated local fixes. Its presence in this fork's remote configuration does not mean those fixes have been reviewed, committed or published. Do not absorb them into the external-run patch merely to obtain a clean working tree.

Host-specific source/launcher mappings and activation cautions belong in the operator's private Hermes skill reference, not in this public repository.
