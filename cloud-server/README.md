# HanziDay cloud server

Django server with everything that belongs to a user: account, profile, saved
words with their photos, review schedule and practice results. The AI models
run on the other server ([`ai-server/`](../ai-server)).

| App | What it does |
|---|---|
| `accounts` | sign up, log in, log out, profile (name, level, avatar, daily goal), delete account |
| `learning` | saved words and photos, spaced review, practice results, progress |

Reviews are planned by [FSRS](https://github.com/open-spaced-repetition/py-fsrs),
the ready-made scheduler that Anki uses.

## API

Send `Authorization: Token <token>` with every request except `/`, sign up and
log in. Errors are always `{"error": "<message>"}`. A word of another user is
answered with 404.

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Service name and version |
| `POST` | `/api/auth/signup` | `username`, `password`, optional `display_name`, `level`, `avatar` → token and profile |
| `POST` | `/api/auth/login` | `username`, `password` → token and profile |
| `POST` | `/api/auth/logout` | The token stops working |
| `GET` `PATCH` | `/api/me` | Read or change the profile |
| `DELETE` | `/api/me` | Delete the account and all its data (needs `password`) |
| `GET` `POST` | `/api/words` | The notebook; save a word (`han`, `pinyin`, `english`, optional `label`, `category`, `photo`) |
| `GET` `DELETE` | `/api/words/<id>` | One word with its last practice results |
| `GET` | `/api/words/<id>/photo` | The photo (only for its owner) |
| `POST` | `/api/words/<id>/practices` | Keep a result: `kind` (`pronunciation`, `writing`), `score`, `details` |
| `GET` | `/api/reviews` | The words to review now, with the next date for each button |
| `POST` | `/api/words/<id>/review` | `rating`: `again`, `hard`, `good` or `easy` |
| `GET` | `/api/progress` | Streak, week, averages, hardest words, and what the user photographs most |

`/admin/` is Django's admin site (`python manage.py createsuperuser`).

## Run it on this computer

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

It prints the address to enter in the app. Tests:

```powershell
.venv\Scripts\python.exe manage.py test --settings hanziday.test_settings
```

## Privacy and security

- Passwords are stored as hashes by Django; weak ones are refused, and login
  attempts are limited.
- Photos are re-encoded, which removes the place where they were taken, and are
  sent only to their owner.
- `data/` (database and photos) and `.env` are not in git.

## Deploy to the Azure VM

`compose.yaml` starts Django and [Caddy](https://caddyserver.com), which gets a
free HTTPS certificate, so passwords are never sent as plain text. As in Mini
Project 4, a self-hosted runner on the VM deploys every release
(`.github/workflows/cd_cloud_server.yaml`). To turn it on:

1. Azure portal: give the VM's public IP a DNS name, and open ports 80 and 443.
2. On the VM: `sudo apt install -y docker.io docker-compose-v2`, then add a
   self-hosted runner for this repository.
3. GitHub, Settings → Secrets and variables → Actions: secret
   `DJANGO_SECRET_KEY`, variables `SITE_ADDRESS` (the DNS name) and
   `DEPLOY_ENABLED` = `true`.
