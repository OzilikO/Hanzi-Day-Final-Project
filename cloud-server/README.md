# HanziDay cloud server

Django server with everything that belongs to a user: account, profile, saved
words with their photos, review schedule and practice results. The AI models
run on the other server ([`ai-server/`](../ai-server)).

| App | What it does |
|---|---|
| `accounts` | sign up, log in, log out, profile (name, level, avatar, daily goal), delete account |
| `learning` | saved words and photos, spaced review, practice results, progress |
| `helpbot` | passes questions about the app on to the [`help-bot/`](../help-bot) |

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
| `POST` | `/api/help` | `question` → `answer` (a help text, or null) and `others` (similar ones); 503 when the help bot does not run |

`/admin/` is Django's admin site (`python manage.py createsuperuser`).

## Run it on this computer

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

It prints the address to enter in the app. For the help bot, also start
`..\help-bot\run.ps1`; its address is in `HELP_URL`. Tests:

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

`compose.yaml` starts Django, the help bot (only Django can reach it) and
[Caddy](https://caddyserver.com), which gets a free HTTPS certificate, so passwords are
never sent as plain text. As in Mini
Project 4, a runner on the VM deploys every release
(`.github/workflows/cd_cloud_server.yaml`). Set up once:

### 1. The VM (Azure portal → Virtual machines → Create)

| Setting | Value |
|---|---|
| Resource group | `ee471-fp` |
| Name | `hanziday-backend-cloud-vm` |
| Region | Belgium Central |
| Image | Ubuntu Server 24.04 LTS, x64 |
| Size | `Standard_B2als_v2` (2 vCPU, 4 GiB) |
| Authentication | SSH public key, user `azureuser`, a new key pair (keep the `.pem` file private) |
| Inbound ports | SSH (22), HTTP (80), HTTPS (443) |

Then open the VM → **Public IP address** → **Configuration**: give it a DNS name
label and save. The address is now `<label>.belgiumcentral.cloudapp.azure.com`.

### 2. GitHub (repository → Settings)

1. **Actions → General → Approval for running fork pull request workflows**: require
   approval for **all** external contributors. The repository is public, and nobody
   else should be able to start code on the VM.
2. **Secrets and variables → Actions → Secrets**: `DJANGO_SECRET_KEY`. Make one with
   `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
3. **Variables** (the tab next to it): `SITE_ADDRESS` = the address from step 1,
   without `https://`.

### 3. The runner (on the VM)

GitHub → Settings → Actions → Runners → **New self-hosted runner** → Linux shows a
`--token`. It is valid for one hour.

Windows refuses a key file that others can read. In PowerShell:

```powershell
icacls <key>.pem /inheritance:r /grant:r "${env:USERNAME}:R"
icacls <key>.pem /remove "*S-1-5-11" "*S-1-5-32-545"   # Authenticated Users, Users
```

```bash
ssh -i <key>.pem azureuser@<address>
curl -fsSLO https://raw.githubusercontent.com/OzilikO/Hanzi-Day-Final-Project/main/cloud-server/setup_vm.sh
bash setup_vm.sh <token>
```

### 4. Turn it on

Add the variable `DEPLOY_ENABLED` = `true`, then **Actions → CD Cloud Server → Run
workflow**. After that, every release is deployed by itself. Check:

```bash
curl https://<address>/           # {"service": ..., "version": ...}
sudo docker logs -f hanziday-cloud   # on the VM: every request
```

Accounts and photos are in the Docker volume `cloud-server_data`. **Never run
`docker compose down -v`**: it deletes them.

After the term: delete the resource group, so nothing costs credit. Stopping the VM
only stops the cost of the computer, not of its disk and IP address.
