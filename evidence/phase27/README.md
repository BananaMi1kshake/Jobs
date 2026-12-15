# Phase 2.7 validation

The test host was Linux with Python 3.12 and Node.js 24. No physical Mac was available. Native bundle compilation, Gatekeeper, Finder dialogs, Dock behavior and browser handoff remain on the [Mac checklist](../../MACOS.md).

| Check | Observed outcome |
|---|---|
| Backend suite | 150 passed in 15.57 seconds, including the previous 138 |
| Static checks | Ruff passed for the backend, tests and lifecycle manager. Bash syntax passed for seven commands and the helper. |
| Frontend | TypeScript and Vite production build succeeded. |
| Storage | All four migrations applied on a clean database. Alembic detected no schema drift. The original database passed SQLite integrity checks with 1,437 vacancies and 803 employers. |
| Recovery | Decrypted the existing private GPG archive into a temporary folder. Verified 1,437 live records, three profiles and a separate 1,393-record audit snapshot. Tested online backup under the running service. |
| Local service | The root returned HTML. Health, dashboard and profiles returned JSON. A missing API endpoint returned JSON with HTTP 404. A second launch reused the same port. Stop released the service lock. |
| Installer package | Extracted the staged ZIP. Tested installation twice under a home path containing spaces with native bundle compilation mocked and launch prompts declined. The first install built dependencies and seeded an empty inventory. The second reused the installed build and verified a backup. |
| Update and restore faults | Tests rejected an incorrect remote, a corrupt database, unexpected archive paths and an unverified service. Cancellation preserved the original. A failed staging operation restarted the prior service. A simulated failed code switch restored the prior database. |

The archive contains runtime source inputs, public registries, dependency manifests, commands and documentation. A file and executable-bit check covered all 67 package files. Credentials, live databases, profiles, recovery keys, local environments, node_modules and generated reports are excluded. No live collection was necessary for this release.

The isolated updater fetched the public main branch, compared the installed version, reused the unchanged build, verified a backup and restarted the local service. The test substituted the platform-specific app installation step. GitHub's separate uploads host rejected asset uploads with HTTP 401. The release instead links to the checked ZIP and SHA-256 file stored under downloads in the versioned repository.
