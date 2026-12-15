# GameCareer for macOS · 2.7.1

[Download the Mac installer ZIP](https://raw.githubusercontent.com/BananaMi1kshake/Jobs/v2.7.1/downloads/GameCareer-macOS-2.7.1.zip) · [Release and checksum](https://github.com/BananaMi1kshake/Jobs/releases/tag/v2.7.1)

1. Extract the ZIP. Keep its files together in a folder you control.
2. Double-click **Install GameCareer.command**. Terminal shows progress and asks for any missing tools. No manual clone or administrator command is part of this installer.
3. Choose a fresh installation or restore. For the private snapshot select **GameCareer-1437.tar.gpg**, then the **recovery key text file** when Finder asks. A fresh database has employer seeds and zero collected roles.
4. Accept the launch prompt. For subsequent use, open **GameCareer.app** in your home folder’s **Applications** directory. Drag it to the Dock if desired. Reopening the app reuses the existing service. Use the launcher instead of bookmarking the changing port.

## Updating from 2.7.0

Double-click **Update GameCareer.command** in the original folder, wait for the check and build to finish, and accept the browser prompt. Close the old tab. The updater makes a safety backup and keeps your database. This release needs no schema migration or restore.

Find **GameCareer.app** in Finder under **Go → Home → Applications**. You can also press Shift–Command–G and enter `~/Applications/`. The system-wide Applications folder is a different location. The new installer offers to reveal the app. The updated dashboard also has **Reveal app in Finder**, even when using the older updater.

## Collect vacancies

1. Choose **Start first collection** to fetch listings from enabled sources. The registry alone contains no vacancies. You can browse during collection. Wait for completion before editing, updating or stopping the service.
2. **Refresh due sources** checks boards that have never been attempted or whose interval has elapsed (normally 24 hours). **Refresh all enabled sources** runs a full pass. **Retry failed sources** targets errors. Failed checks leave existing listings open.
3. **Verify enabled sources** tests connections without importing jobs. **Verify and activate eligible sources** checks known inactive boards after confirmation. Only eligible boards that pass are enabled. Mixed and excluded employers stay off. Refresh all afterward to collect their jobs.
4. The table and counts reload when the operation ends. New counts come from the latest finished collection with attempts. The successful timestamp uses the most recent fully successful run. Professional relevance includes direct, transferable and transition roles. See **Employers** and **Diagnostics** for details.

Collection controls use a loopback service, local browser origin checks and a service token. Keep this service private. Do not forward the port. Live employer requests require internet access. HeadHunter automation stays off.

## Requirements and security

The scripts detect macOS and the active architecture, including Intel and Apple Silicon Homebrew paths. Use a macOS version supported by your Python and Node distributions. Installation and updates need internet access. Normal launch needs the installed Python runtime and your browser. Keep Python 3.12 installed. The dashboard needs no Vite server, cloud deployment, AI credentials or HeadHunter access.

The recommended tools are Python 3.12 and Node 24 with npm. The installer checks for Git, Homebrew, Python and Node. It offers to install missing runtimes through an existing Homebrew installation only with consent. Otherwise obtain missing tools from [Python](https://www.python.org/downloads/macos/), [Node](https://nodejs.org/) or [Homebrew](https://brew.sh/), then rerun the command. [GnuPG](https://gnupg.org/download/) is optional except for encrypted recovery. Updates use Git from Apple Command Line Tools or Homebrew. Third-party installers may have their own prompts.

The ZIP has no Developer ID signature or notarization. The installer builds the AppleScript launcher locally with macOS osacompile. Verify the release source and checksum. If Gatekeeper blocks a trusted item, use **System Settings → Privacy & Security → Open Anyway** for that specific file when permitted. On older versions use Control-click → Open. Never disable Gatekeeper or remove quarantine globally. Respect managed-device policy. The launcher opens the dashboard and exits. To stop the background server use the supplied Stop command.

## Controls and recovery

Keep the extracted folder for its controls. Run one command at a time. Stop any old developer server and collection jobs before migration or restore.

| Double-click | What happens |
|---|---|
| Install GameCareer.command | Installs a private Python environment, builds React, stages migrations, checks SQLite and tests the dashboard and API. A matching build can be reused. |
| Update GameCareer.command | Compares versions and retrieves main from the configured public GitHub repository in a separate temporary checkout. No changes are made to developer checkouts. |
| Backup GameCareer.command | Uses SQLite online backup, verifies the copy and opens the backups folder. This .db contains all database records and is unencrypted. Protect it with FileVault and secure off-device storage. |
| Restore GameCareer.command | Select a compatible .db or the original encrypted archive and its separate key. Declining the RESTORE prompt leaves installed data intact. |
| Stop GameCareer.command | Requests graceful shutdown only from an identified GameCareer process. No process is killed by port or PID. |
| Open Data GameCareer.command | Opens the private Application Support directory in Finder. |
| Open Logs GameCareer.command | Opens the service and manager log directory. Installation output also appears in Terminal. |

Private data lives in `~/Library/Application Support/GameCareer/`. The active `career.db` stores jobs, profiles, tracking, assessments and run diagnostics. The backups, reports and logs folders are separate. Encrypted recovery reads the key file through standard input and decrypts only into a private temporary directory. It checks archive members and database integrity. The legacy preferences and audit baseline are restored when absent. Existing side files are retained. Local .db snapshots cover the database only. Keep the original encrypted backup and its key separately.

For a previous developer installation, run the installer from a checkout containing `backend/career.db` to be offered a copy, or select that file from the downloaded installer. The original stays in place. An existing installed database takes priority. Use Restore for intentional replacement. Never commit a private database, key, backup or logs.

Updates are manual. The installer prepares code under `~/Applications/.GameCareer/` before stopping an active instance. It takes a verified pre-change backup under an exclusive database lock and runs migrations and smoke checks on a staged copy. Existing data is replaced only after explicit restore or schema migration confirmation. If staging fails, the prior code and data stay in place. A failed switch attempts to restore the previous database and code link. A running service is restarted. If interrupted, retain the **before-** backup, rerun the installer and use Restore if needed. Prior release directories and safety backups remain local and use disk space.

## Troubleshooting and development

- **Blocked or missing files** — Extract the complete ZIP again using Finder. Review security settings. Check the final Terminal message.
- **Missing runtime** — Reinstall Python 3.12 and rerun Install. For npm or pip errors check connectivity, storage and package availability.
- **Busy or unverified service** — Wait for the active operation. Check logs. If a service cannot be verified, restart the Mac before retrying. Do not terminate an unknown port owner.
- **Empty dashboard** — Choose **Start first collection**. If a check failed, inspect **Diagnostics** and retry. Use Restore only to recover a previous database.
- **Developer workflow** — The existing FastAPI and Vite workflow remains available with its default backend/career.db or DATABASE_URL. The installed app serves frontend/dist, SPA navigation and /api from one ephemeral IPv4 loopback socket. /api/health returns application and version. The launcher checks a fresh challenge against a private instance key. Access is local to the computer and has no multi-user authentication.

## Physical Mac verification checklist

The automated checks ran on Linux. A fresh Linux installation collected 1,370 vacancies from 43 enabled boards in one live Chromium check. Counts vary over time. No native Mac test or notarization is claimed.

- [ ] On Intel and Apple Silicon, extract the ZIP and verify the Finder command opens with executable permissions. Check prerequisite prompts and Gatekeeper behavior.
- [ ] Update from 2.7.0, check existing records, reveal the app in Finder and confirm collection refreshes the table.
- [ ] Install once, confirm the launcher in the user Applications folder and launch from the Dock. Open twice and confirm both tabs use the same address.
- [ ] Stop the app, select the encrypted backup and recovery key, and confirm 1,437 stored vacancies before refreshing. Verify profiles, tracking and export.
- [ ] Create a backup, cancel a restore and verify no data changed. Check both Finder shortcuts.
- [ ] Run Update while active. Confirm a new safety backup, automatic restart and intact private records. Reboot and launch again without Terminal.
