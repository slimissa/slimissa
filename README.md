<p align="center"><img src="assets/hero.svg" alt="LASS, aka Le P'tit, aka WassWas. Mohamed Salim Issa, Founder of QuantOS (project). Lookahead bias should be a compile error." width="100%"></p>

```text
$ whoami
LASS · Le P'tit · WassWas        # same person, three call signs
$ cat ~/.motto
Every number in the docs is checked by CI, or it doesn't ship.
```

I build verifiable infrastructure for quantitative finance: reference-data registries, a financial language, and a trading shell.

## The ecosystem

<p align="center"><img src="assets/ecosystem.svg" alt="Dependency map of the QuantOS registries with their latest versions" width="100%"></p>

## Live versions

<!-- versions:start -->
| Project | Version | Since | Previous |
|---|---|---|---|
| [iso3166](https://github.com/slimissa/iso3166) | `v1.14.5` 🟢 ▲ | 2026-12-08 | `v1.14.4` |
| [iso10383](https://github.com/slimissa/iso10383) | `v1.1.9` | 2026-11-24 | `v1.1.8` |
| [exchange-calendar](https://github.com/slimissa/exchange-calendar) | `v2.43.1` 🟢 ▲ | 2026-12-13 | `v2.43.0` |
| [iso4217](https://github.com/slimissa/iso4217) | `v1.9.7` | 2026-11-28 | `v1.9.6` |
| [asset-identifiers](https://github.com/slimissa/asset-identifiers) | built, release pending | – | – |
| [corporate-actions](https://github.com/slimissa/corporate-actions) | `v1.3.2` 🟢 ▲ | 2026-12-13 | `v1.3.1` |
| [cagoule](https://github.com/slimissa/cagoule) | `v3.1.0` | 2026-08-10 | `v3.0.0` |
| [qlf-sentinel](https://github.com/slimissa/qlf-sentinel) | unreleased | – | – |

**Release tape:** `2026-12-13` **exchange-calendar** v2.43.0 → v2.43.1 · `2026-12-13` **corporate-actions** v1.3.1 → v1.3.2 · `2026-12-08` **iso3166** v1.14.4 → v1.14.5 · `2026-12-08` **iso3166** v1.14.3 → v1.14.4 · `2026-12-07` **iso3166** v1.14.2 → v1.14.3 · `2026-12-07` **exchange-calendar** v2.42.1 → v2.43.0

<sub>Refreshed 2026-12-13 from the GitHub API by `scripts/gen_profile.py`. ▲ = new version in the last 7 days.</sub>
<!-- versions:end -->

| | |
|---|---|
| **Registries** (Apache 2.0) | [iso4217](https://github.com/slimissa/iso4217) currencies · [iso3166](https://github.com/slimissa/iso3166) countries, with dated EU/EEA/eurozone membership · [iso10383](https://github.com/slimissa/iso10383) market identifier codes · [exchange-calendar](https://github.com/slimissa/exchange-calendar) trading calendars with their evidence · [corporate-actions](https://github.com/slimissa/corporate-actions) corporate actions · [asset-identifiers](https://github.com/slimissa/asset-identifiers) asset identifiers (built, release pending) |
| **Tools** | LAS_Shell a trading shell in C where a strategy is a pipeline (private for now) |
| **Research** | [CAGOULE](https://github.com/slimissa/cagoule) a from-scratch cipher inside a standard AEAD envelope. Research only, not for production (MIT) |
| **In development** | [qlf-sentinel](https://github.com/slimissa/qlf-sentinel) watches the contracts between the registries and the health of their sources (Apache 2.0) · Tempus a finance-first compiled language (private for now) |
| **Planned, not released** | fin-conventions · settlement-calendar · QLF · DeBou |

## Contribute

The registries share one release discipline and one test contract. Start with `RELEASE_PATTERN.md` in any of them.

## Contact

- Email: [slimissabara@gmail.com](mailto:slimissabara@gmail.com)
- LinkedIn: [mohamed-salim-issa-a8536a365](https://www.linkedin.com/in/mohamed-salim-issa-a8536a365/)
<!-- - Website: [slimissa.github.io](https://slimissa.github.io) -->
