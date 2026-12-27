# Sabanpu (鯖ばんぷ.ᐟ.ᐟ) — SabaLang edition

[English](README.md) | [日本語](README.ja.md)

A SabaLang replacement candidate kept alongside the Python edition
(`src/sabanpu/`), pinned to the version in `sabalang-version.txt`.
The core is bump / up success detection, reminders, and the
configuration commands. Conversation topics, welcomes, and activity
aggregation are bundled as opt-in modules enabled by environment
flags. Like the Python edition, it never bumps automatically, never
rewards bumping, and never ranks individuals.

## Layout

- `sabanpu.saba` — entry point: detection, reminders, buttons,
  the periodic tick, the 17 `/sabanpu` commands, and the store
- `parts/services.saba` — the four built-in boards (DISBOARD
  120 min, Disoku / ディス速 120 min, DCafe 120 min, Dicoall
  60 min; success/failure phrases match the Python `domain.py`)
- `parts/topics.saba` — the 60 conversation topics
- `scripts/migrate_from_python.py` — Python DB to store conversion
- `scripts/smoke_test.py` — success-path checks on a fake Discord
- `scripts/check_dependencies.py` — dependency lock check
- `requirements.lock.txt` / `sabalang-version.txt` — pinned deps
- `.env.example` — environment variable template (keys only)

## Feature parity

Detection (bot ID plus success phrases, failure phrases excluded,
embeds included, edit follow-up, de-duplication, 🐟 reaction,
thank-you), reminders (combined message, mention only on the first
notice, widening re-notification interval with a cap, quiet hours,
done / 30 min / 1 hour / skip buttons), all 17 `/sabanpu` commands
with the same names and arguments, custom services (up to 10), and
service disabling match the Python edition.

Topics, welcomes, and activity aggregation only run when their
module flag (`TOPIC_MODULE_ENABLED`, `WELCOME_MODULE_ENABLED`,
`ACTIVITY_MODULE_ENABLED`) is `on` **and** the per-server setting
(`topic-setup` / `welcome-setup` / `activity`) is enabled. All
flags default to `off`; while off, the related commands explain
that the module is disabled and nothing is recorded or posted.

## Differences from the Python edition

- Privileged intents (Message Content, Server Members) are fixed
  declarations and must be enabled in the Developer Portal. There
  is no `ENABLE_*_INTENT` staged opt-out.
- The periodic tick runs every minute (Python: every 30 seconds),
  so reminders can be up to about a minute late.
- Success detection uses success phrases only; the interaction
  command name the Python edition also checks is unavailable.
- Reminder buttons act on the most recent reminder. Buttons on
  older reminders only explain that they are stale.
- Per-person activity detail is kept for 62 days (Python: 90) to
  fit the store dictionary limit; the 60 days needed for report
  comparisons are preserved. Daily totals and bump counts keep
  400 days, as before.
- Bump counts are aggregated per server-local day, so the
  last-7-days figure and report boundaries are day-granular.
- The weekly-report sent key is the Monday date; conversion
  translates the Python ISO-week notation.
- `setup` does not pre-check channel permissions; send failures
  are logged.
- `status` also lists boards that have a recorded state, not only
  boards currently present.

## Setup

```bash
cd sabalang
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
cp .env.example .env
```

Put the token and any module flags in `.env`. `saba` does not read
`.env` itself; pass it through systemd `EnvironmentFile` or your
shell. Enable Message Content Intent and Server Members Intent in
the Developer Portal. Invite permissions match the Python edition
(view channels, send messages, embed links, read message history,
add reactions; `85056`).

```bash
set -a; . ./.env; set +a
.venv/bin/saba sync sabanpu.saba
.venv/bin/saba run sabanpu.saba
```

The store defaults to `sabanpu.store.db` next to `sabanpu.saba`;
override with `SABA_STORE_PATH` or `--store`.

## Migrating from the Python edition

Stop the Python edition first; running both doubles detection and
notifications.

```bash
systemctl stop sabanpu
python3 sabalang/scripts/migrate_from_python.py \
  --from data/sabanpu.db --to sabalang/sabanpu.store.db --dry-run
python3 sabalang/scripts/migrate_from_python.py \
  --from data/sabanpu.db --to sabalang/sabanpu.store.db
```

The conversion covers guild settings, custom services, disabled
services, bump state, daily bump counts, processed success
messages, topic history, and activity aggregates. It backs up the
old DB to `data/sabanpu.db.pre-sabalang-<timestamp>.bak`, leaves
the original untouched, and verifies counts and values by reading
the store back. If the target already holds store values it stops;
pass `--overwrite` to replace them.

After converting, turn on the module flags you use. Servers that
used topics, welcomes, or activity aggregation keep their settings,
but those features stay off until the flags are `on`.

## Deployment (systemd)

`deploy/sabanpu-sabalang.service` is the template. Adjust `User`
and `WorkingDirectory`, copy it to
`/etc/systemd/system/sabanpu-sabalang.service`, and enable it. It
declares `Conflicts=sabanpu.service`, so the Python and SabaLang
editions cannot run at the same time.

When restoring after a rebuild: restore the repository and the old
DB, create the venv from the lock, write `.env`, confirm both
privileged intents in the portal, confirm the Python edition is
stopped, convert the DB, run `saba sync sabanpu.saba`, enable the
service, then verify `/sabanpu status`, board detection, reminders
and buttons, and the opt-in modules in real Discord.

To roll back, stop `sabanpu-sabalang` before starting the Python
edition. Bump state advanced under SabaLang does not flow back;
re-record with `/sabanpu record` if needed.

## Development

```bash
cd sabalang
.venv/bin/saba check sabanpu.saba
.venv/bin/saba test .
.venv/bin/python scripts/smoke_test.py
.venv/bin/python scripts/check_dependencies.py --installed
```

Conversion and parity are also covered by
`tests/test_sabalang_migration.py` at the repository root.
