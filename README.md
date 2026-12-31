# Mivelo

**Anonymous conversations. Real connections.**

Mivelo is an anonymous one-to-one Telegram chat bot designed to help adults meet new people and have conversations without sharing their Telegram identity.

> **Project status:** Early development. The repository currently contains project documentation; bot functionality is not implemented yet.

## Project goals

- Match people for one-to-one anonymous conversations.
- Keep Telegram usernames and personal details private by default.
- Let users start, end, and switch conversations.
- Provide block and report controls.
- Reduce spam and abusive behavior with basic safety controls.
- Start with a low-cost, self-hostable MVP.

## Planned user commands

| Command | Planned behavior |
| --- | --- |
| `/start` | Register and show the welcome menu |
| `/find` | Find a conversation partner |
| `/next` | End the current chat and search again |
| `/stop` | End the current conversation |
| `/profile` | View basic profile information |
| `/settings` | Manage preferences |
| `/help` | Show usage and safety guidance |
| `/report` | Report the current conversation partner |
| `/block` | Block the current conversation partner |

These commands are planned interface entries; they will become functional as the corresponding features are implemented.

## Planned technology

- **Python**
- **Aiogram 3** for the Telegram Bot API
- **SQLite** for the initial MVP, with a data layer that can later migrate to PostgreSQL
- **pytest** for automated tests
- **Environment variables** for secrets and configuration

## Development roadmap

1. Project structure, configuration, and documentation
2. Database schema and user registration
3. Anonymous matching queue and conversation relay
4. Stop, next, profile, and settings flows
5. Blocking, reporting, rate limits, and abuse prevention
6. Automated tests, deployment guide, and operational checks
7. Optional growth and monetization features

The roadmap may change as the MVP is tested.

## Privacy and safety principles

- Never ask users to publish their bot token or other secrets.
- Keep bot credentials in a local `.env` file; commit only a safe `.env.example`.
- Do not reveal a conversation partner's Telegram username or numeric Telegram ID to the other participant.
- Provide clear ways to stop, block, and report.
- Design for adults (18+) and make the age requirement clear.
- Collect only the data needed to operate the service.

An anonymous chat service cannot guarantee that another person will not disclose information they receive in a conversation. Users should avoid sharing passwords, financial details, addresses, or other sensitive information.

## Local development

The setup instructions will be added when the initial application code is introduced.

Do not commit real bot tokens, API credentials, database files, or personal user data.

## License

No license has been selected yet. Until one is added, the repository should not be treated as granting permission to reuse or redistribute its code.
