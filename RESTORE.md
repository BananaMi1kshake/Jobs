# Restore the private GameCareer snapshot on macOS

For the installed macOS app, use the [Mac installer and guided Restore command](MACOS.md). The instructions below apply to a separate developer checkout.

Download the encrypted archive and the separate recovery key from the private delivery. Keep the key in a password manager and the encrypted archive in a separate location. Neither belongs in Git. The database includes the profiles, vacancy history and source diagnostics.

Use a **new clone** for recovery. This procedure keeps any existing project and database untouched. Stop if the clone or any check fails. Install GnuPG with `brew install gnupg` if needed. Assuming the two files are in Downloads, run the following in a terminal.

```sh
(
set -eu
umask 077
archive="$HOME/Downloads/GameCareer-1437.tar.gpg"
key="$HOME/Downloads/GameCareer-recovery-key.txt"
chmod 600 "$archive" "$key"
shasum -a 256 "$archive"
git clone --branch main https://github.com/BananaMi1kshake/Jobs.git GameCareer-restored
cd GameCareer-restored/backend
test ! -e career.db
test ! -e preferences.json
test ! -e reports
tmpdir=$(mktemp -d)
gpg --batch --no-symkey-cache --pinentry-mode loopback --passphrase-file "$key" \
  --output "$tmpdir/snapshot.tar" --decrypt "$archive"
tar -xkf "$tmpdir/snapshot.tar" career.db reports/baseline25.db preferences.json
chmod 600 career.db reports/baseline25.db preferences.json
python3 - <<'PY'
import sqlite3
for path, expected in [('career.db', 1437), ('reports/baseline25.db', 1393)]:
    with sqlite3.connect('file:' + path + '?mode=ro', uri=True) as db:
        assert db.execute('pragma integrity_check').fetchall() == [('ok',)]
        assert not db.execute('pragma foreign_key_check').fetchall()
        count = db.execute('select count(*) from vacancies').fetchone()[0]
        assert count == expected
        print(path, count, 'vacancies verified')
PY
python3 -c 'import pathlib,sys; pathlib.Path(sys.argv[1]).unlink()' "$tmpdir/snapshot.tar"
rmdir "$tmpdir"
git status --short
)
```

Compare the SHA-256 output to the checksum in the private delivery. If decryption or validation fails, keep the original archive and key. Treat the temporary directory as sensitive. Git status should be clean. Follow [local setup](PHASE25.md) from the restored project root. The restored database already has the Phase 2.5 schema and employers. Skip seed preparation, live collection and verification until you want to refresh. The audit snapshot is for comparisons only.
