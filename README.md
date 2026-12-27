# Sabanpu (鯖ばんぷ.ᐟ.ᐟ)

[English](README.md) | [日本語](README.ja.md)

![Sabanpu icon](assets/icon.webp)

Pronounced **sabanpu**.

A Discord bot that helps keep a server active. It makes board
bump / up reminders hard to forget, and also supports conversation
starters, welcomes, and activity reviews at a relaxed pace.

## What it does

- Automatically detects successful DISBOARD (`/bump`), Disoku / ディス速
  (`/up`), DCafe (`/up`), and Dicoall (`/up`) posts and records when the
  next one becomes available
- Reminds a notification channel and an optional role when the next bump
  is available (multiple boards are combined into one message; mentions
  only on the first notice; re-notifications widen the interval, up to
  3 times; each notice shows how long it has been available and when
  the next notice will come, or that it is the last one)
- "In 30 minutes", "in 1 hour", and "skip this time" buttons
- Quiet hours (for example at night) when no notifications are sent
- Configurable re-notification interval and limit
- Add other board bots as custom services
- `/sabanpu topic` for a conversation starter
- Daily topic posting
- Welcome messages for new members
- Activity aggregation that never stores message bodies
- Admin activity reports and a Monday weekly report
- `/sabanpu forget-me` to delete your own activity data

## Safety policy

- No automatic bumping. Bump / up is always done by a person.
- No rewards for bumping, no per-person rankings, no forcing.
- Activity aggregation only runs when an admin enables it.
- Message bodies are never stored.
- Per-person daily activity data is cleaned up after 90 days.
- Privileged intents are opt-in.

DISBOARD's guidelines prohibit automated bumping by bots or scripts and
soliciting bumps with rewards. Sabanpu only records successes and tells
you when the next bump is available.

## Requirements

- Python 3.12 or later
- discord.py 2.4 or later
- A bot application created in the Discord Developer Portal

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install .
cp .env.example .env
```

Put the bot token and application ID in `.env`.

```dotenv
DISCORD_TOKEN=...
DISCORD_APPLICATION_ID=...
ENABLE_MESSAGE_CONTENT_INTENT=true
ENABLE_GUILD_MEMBERS_INTENT=true
```

For automatic detection, also enable these in the bot settings of the
Discord Developer Portal:

- Message Content Intent: needed to detect board bots' success messages
- Server Members Intent: needed for welcome messages and join counts

Sync the slash commands. During development, putting a test server ID
in `DISCORD_GUILD_IDS` in `.env` makes updates apply faster.

```bash
.venv/bin/sabanpu-sync-commands
.venv/bin/sabanpu
```

Invite the bot by replacing the application ID in this URL:

```text
https://discord.com/oauth2/authorize?client_id=YOUR_APPLICATION_ID&permissions=85056&scope=bot%20applications.commands
```

Permission `85056` covers viewing channels, sending messages, embedding
links, reading message history, and adding reactions.

If you mention a notification role, enabling "Allow anyone to mention
this role" for that role is recommended. The bot does not need the
"Mention @everyone, @here, and all roles" permission.

## Initial configuration

Run by a server admin:

```text
/sabanpu setup channel:#bump mention_role:@bump-team
```

Optionally silence notifications at night:

```text
/sabanpu quiet start:23:00 end:07:00
```

For a daily topic:

```text
/sabanpu topic-setup enabled:true channel:#chat time:20:00
```

For welcome messages:

```text
/sabanpu welcome-setup enabled:true channel:#welcome
```

For activity aggregation and the weekly report:

```text
/sabanpu activity enabled:true weekly_report:true report_time:09:00
```

## Commands

### For everyone

- `/sabanpu help` — how to use
- `/sabanpu status` — when the next bump / up is available
- `/sabanpu topic` — a conversation starter
- `/sabanpu privacy` — what data is stored
- `/sabanpu forget-me` — delete your own activity data

### For admins

- `/sabanpu setup` — notification channel, mention role, timezone, thank-you message
- `/sabanpu record` — record a success manually
- `/sabanpu service-list` — list board services
- `/sabanpu service-add` — add another board bot
- `/sabanpu service-remove` — remove an added service
- `/sabanpu service-toggle` — enable / disable a service
- `/sabanpu quiet` — quiet hours
- `/sabanpu reminder` — re-notification interval and limit
- `/sabanpu topic-setup` — daily topic posting
- `/sabanpu welcome-setup` — welcome messages
- `/sabanpu activity` — activity aggregation and weekly report
- `/sabanpu report` — activity report

## Custom services

Boards other than the four built-in ones can be added as long as the bot
posts a success message:

```text
/sabanpu service-add key:example label:Example bot_id:123456789012345678 command_label:/up cooldown_minutes:120 success_keyword:表示順位を上げました
```

You can find a bot ID by enabling Developer Mode in Discord,
right-clicking the bot, and choosing "Copy User ID".

## Data

By default, data is stored in SQLite at `data/sabanpu.db`.

Stored data: server settings, bump / up success and next-available
times, topic usage history, and activity aggregates. Per-person bump
counts are not stored.

## Deployment

- systemd: `deploy/sabanpu.service`
- pm2: `deploy/ecosystem.config.cjs`

Run only one instance either way. Sharing the same database and
notifications across multiple instances is not supported.

## SabaLang edition

`sabalang/` holds a SabaLang edition (replacement candidate) kept
alongside the Python edition. The core is detection, reminders, and
configuration commands; topics, welcomes, and activity aggregation
are opt-in modules behind environment flags (off by default). See
[sabalang/README.md](sabalang/README.md) for migration from the
Python DB, deployment steps, and differences. Never run both
editions at once; notifications would double.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install .
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

## Roadmap candidates

- Per-server custom topics
- Reminders before events and recruitments start
- Self-introduction templates for new members
- Broader success-message detection per board
- Admin dashboard

## License

[MIT License](LICENSE). See [SECURITY.md](SECURITY.md) for vulnerability
reporting, [docs/privacy.md](docs/privacy.md) for the privacy policy,
and [docs/terms.md](docs/terms.md) for the terms of use.
