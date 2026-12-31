# Mivelo

**Anonymous conversations. Real connections.**

Mivelo is an early-stage Telegram bot for anonymous one-to-one conversations between adults. It is an MVP under development and is **not ready for public launch**.

## Current MVP capabilities

Implemented on the `feat/mvp-registration-safety` branch:

- All bot features are private-chat-only: onboarding, age confirmation, profile/settings, account deletion, chat commands, moderation commands, and message relay reject group/supergroup messages.
- 18+ self-declaration gate (this is not independent age verification); an under-18 denial is persisted and prevents another age prompt until account deletion.
- Persistent SQLite matching queue and one-to-one chat sessions; queue entries and active sessions are retained across bot restarts when the same database file is reused. Restart recovery is covered by automated tests.
- FIFO matching (oldest waiting eligible user first; not random matching).
- Plain-text-only message relay using Telegram's copy operation rather than forwarding attribution.
- Rejection of media/structured payloads and forwarded messages in the MVP.
- Message routing bound to the original session ID, with per-session serialization of relay and end-session actions in a single bot process.
- `/find`, `/next`, and `/stop` chat controls.
- `/report` and `/block` controls; blocked pairs are excluded from future matching.
- Admin-only, read-only `/reports` inbox showing at most 10 reports with minimal metadata; no message content and no automatic sanctions.
- Persistent per-user cooldowns for `/find`, `/next`, and relayed messages.
- Confirmed `/delete_account` flow that ends an active chat and deletes the user's stored account, block/report, queue, and cooldown records.
- Automated pytest suite and GitHub Actions workflow.
- Telegram delivery failures return a generic user-facing error; operational warnings record only the exception class, not message content or participant IDs. Aiogram polling remains responsible for its polling/reconnect loop; full process-restart behavior still requires manual operational testing.

The `main` branch has not been merged with this work. No production deployment is configured by this project branch.

## Commands

| Command | Behavior |
| --- | --- |
| `/start` | Register and show the 18+ self-declaration prompt |
| `/find` | Join the waiting queue or connect to the oldest eligible user |
| `/next` | End the current chat and search again |
| `/stop` | Leave the queue or end the current chat |
| `/profile` | Show the basic profile response |
| `/settings` | Show the settings response |
| `/help` | Show help |
| `/delete_account` | Confirm and permanently delete the account's stored data |
| `/report` | Report the active chat partner and end the chat |
| `/block` | Block the active chat partner and end the chat |
| `/reports` | Admin-only, private-chat inbox for recent moderation report metadata |

## Admin moderation inbox

The optional `/reports` command is restricted to numeric Telegram user IDs listed in the private local `.env` setting `ADMIN_IDS` (comma-separated). Leave it empty to disable admin access. Never commit real administrator IDs or `.env`.

The inbox is available only in a private chat with the bot. All user-facing functionality—including registration, age confirmation, profile/settings, account deletion, `/find`, `/next`, `/stop`, `/report`, `/block`, and message relay—is restricted to private chats. Group and supergroup messages are rejected before database access. It shows only report ID, reporter ID, reported ID, session ID, and timestamp, limited to the 10 most recent reports. It does not expose message text, usernames, or profile names. A report does not automatically ban an account; this MVP inbox is read-only and does not yet provide a review-status workflow or sanction controls. Access should be granted only to trusted moderators.

## Technology

- Python 3.12
- Aiogram 3
- SQLite via aiosqlite
- pytest
- Environment variables for credentials and local configuration

## Local development (Windows PowerShell)

1. Install Python 3.12 and Git.
2. Clone the development branch:

   ```powershell
   git clone --branch feat/mvp-registration-safety https://github.com/behzadking1721/Mivelo.git D:\AI\Mivelo
   Set-Location D:\AI\Mivelo
   ```

   If the repository already exists locally, do not clone over it. Open that folder and run:

   ```powershell
   git fetch origin
   git switch feat/mvp-registration-safety
   git pull
   ```

3. Create and activate a virtual environment:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

4. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

5. Create your private environment file:

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

   Set `BOT_TOKEN` to the token from BotFather. Keep the token only in this local `.env` file. Never paste it into chat, commit it, or put it in screenshots. The default database path is `data/mivelo.db`.

6. Run automated tests before starting the bot:

   ```powershell
   python -m pytest -q
   ```

7. Start the bot in polling mode:

   ```powershell
   python -m app.main
   ```

   Keep this terminal open while testing. Press `Ctrl+C` to stop it. Do not run a second polling instance with the same bot token at the same time.

## Two-account manual test

Use two Telegram accounts that you control. Start the local bot once, then:

1. Open the bot from each account and send `/start`.
2. Each account must independently confirm that it is 18 or older. Do not use this test as proof of age assurance for a public service.
3. From account A, send `/find`; it should enter the waiting queue.
4. From account B, send `/find`; both accounts should receive a connection message.
5. Send harmless test text from A and verify it arrives in B; reply from B and verify it arrives in A.
6. Send a harmless test photo, contact card, location, and forwarded text; each must be rejected with the plain-text-only privacy notice.
7. Test `/next` and `/stop` in separate sessions.
8. Test `/report` and `/block` only with accounts you control; after blocking, the pair should not match again.
9. Send rapid repeated messages and repeated `/find`/`/next` commands to confirm cooldown behavior. Safety commands `/stop`, `/report`, and `/block` must remain available.

Record each result and any error without sharing bot tokens, personal messages, or account identifiers.

## Privacy and safety limitations

- The database stores Telegram IDs because the bot needs them for routing and moderation; it does not intentionally store Telegram usernames or profile names.
- Reports store minimal participant/session metadata, not message text; deleting either involved account removes associated report rows.
- `/delete_account` requires an explicit confirmation, serializes deletion with active-session message delivery, ends any active session, removes account-linked block/report records and cooldowns, and notifies the former chat partner without revealing the deletion reason.
- Account deletion also removes the user's block and report history. This favors data deletion but means prior block relationships are not retained if the same Telegram account registers again.
- The MVP rejects images, contact cards, locations, and other non-text payloads, as well as forwarded messages. It cannot prevent users from voluntarily sharing identifying details in plain text. Test only with harmless content and warn users not to share sensitive information.
- Copying a Telegram message avoids forwarding attribution, but it does not make user-supplied content anonymous if that content itself identifies the sender.
- The 18+ step is self-declaration only, not independent age verification. Choosing “I am under 18” is recorded on the account and blocks another age prompt until the account is deleted; this is a guardrail, not proof of age.
- Matching is FIFO, not random.
- The admin `/reports` inbox is a minimal metadata-only, read-only view. It is not a staffed review process and does not yet provide a production abuse-response policy.

Do not launch publicly until real two-account testing, operational monitoring, age-assurance decisions, moderation procedures, privacy review, and deployment hardening are complete.

## Database backups

Create a consistent SQLite backup while the bot is running:

```powershell
python -m app.database.backup --database data/mivelo.db --destination D:\\MiveloBackups
```

The command uses SQLite's online backup API and verifies the resulting file with `PRAGMA integrity_check`. Each run creates a timestamped backup. The destination folder should be on a separate disk or trusted private storage; backups contain Telegram account IDs and moderation metadata, so restrict access and do not send them to public services. The repository ignores the local `backups/` directory.

Backups are manual in this MVP; no automatic schedule or off-site upload is configured. To restore, stop the bot first, preserve the current database separately, then replace the database file with a verified backup and start the bot. Never restore while the bot is running.

## Secrets and local data

- Keep credentials in `.env`; never commit tokens or API credentials.
- Local `.env`, `data/`, and SQLite database files are ignored by Git.
- Do not upload real user data or private chat content to the repository.

## License

No license has been selected yet. Until one is added, the repository should not be treated as granting permission to reuse or redistribute its code.
