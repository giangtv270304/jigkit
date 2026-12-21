# ⚙️ operations

Ansible repo that sets up servers and deploys **Acme** services.

## 🏗️ Architecture

```mermaid
flowchart LR
  Client -->|443| Traefik
  subgraph server [One server, shared Docker network]
    Traefik --> api-gateway --> user-service
    user-service --> Valkey
  end
  user-service --> Postgres[(Postgres: container in dev, managed in production)]
```

## 🧩 Services

| Service | Public? | Depends on |
|---|---|---|
| `api-gateway` | ✅ `api.<domain>` | none |
| `user-service` | ❌ Internal | Postgres, Valkey |

## 🗂️ Where things live

| I want to change | Open |
|---|---|
| Server address | `inventory/<env>` (not in git) |
| Domain, database host, who may deploy | `inventory/group_vars/<env>/vars.yml` |
| Image versions, service list, databases | `inventory/group_vars/all/vars.yml` |
| Shared secrets | `inventory/group_vars/<env>/vault.yml` (encrypted) |
| One service | `services/<name>/` |

## 🚀 Start here

```bash
make setup   # collections and git hook, once per clone
make help    # every command
```

| Goal | Read |
|---|---|
| Set up an environment | [`docs/ENVIRONMENT_SETUP.md`](docs/ENVIRONMENT_SETUP.md) |
| Deploy or roll back one service | [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) |
| Add a service | [`docs/SERVICE_REGISTRATION.md`](docs/SERVICE_REGISTRATION.md) |
| Create, edit or rotate a secret | [`docs/VAULT_SETUP.md`](docs/VAULT_SETUP.md) |

## ⚠️ Known Gaps

List what is planned but does not exist yet. Delete a line when it is done.
