# Home Assistant Integration Quality Scale status

**No Quality Scale tier is claimed or certified by this scaffold.** The Home Assistant scale has four scored tiers (Bronze, Silver, Gold, Platinum); all rules for lower tiers must also be met. The current official all-rules reference lists 20 Bronze, 10 Silver, 21 Gold, and 3 Platinum rules (54 total). A HACS custom integration is not thereby reviewed, tested, or awarded one of those tiers. The special `custom` label denotes distribution type, not a scored tier.

## Assessment at scaffold time

This repository is an implementation starting point rather than a completed quality-scale submission. Some Bronze-related work is represented (UI config flow, common modules, unique entity IDs, entity state subscriptions and setup/unload paths). Many requirements are incomplete or unverified. In particular:

- No Home Assistant test environment or automated test suite is included yet; config-flow, setup failure, entity behavior, unload, and >95% coverage are not demonstrated.
- There are no actions, conditions, or triggers in this design, and the docs do not have full actions/conditions/triggers descriptions. Verify whether the scale criteria are applicable and document justified exemptions if creating a `quality_scale.yaml`.
- Brand assets, validated translations, CI/hassfest, release automation, an assigned integration owner, docs-quality checks, and runtime compatibility have not been established.
- Silver, Gold, and Platinum rule compliance is not asserted.
- The manifest uses a placeholder documentation URL; update it to the actual repository URL before a release.

Before claiming a tier, work through the live [official rule checklist](https://developers.home-assistant.io/docs/core/quality-scale/rules/) and run current Home Assistant validation. Rules can change; the checklist and a reviewed `quality_scale.yaml` should be current when submitted.
