# 🧪 Environment Setup

Takes an empty Ubuntu server to running services. Commands use `development`; for production, change `ENV`.

## 📋 Prerequisites

- [ ] Ubuntu LTS server, with your own sudo user and SSH key on it (not root).
- [ ] DNS A record for `api.<domain>` pointing at the server.
- [ ] `.vault_pass.<env>` and `inventory/group_vars/<env>/vault.yml`, see [`VAULT_SETUP.md`](VAULT_SETUP.md).
- [ ] Production: a managed Postgres cluster with daily backups, reachable from the server's private network.

```bash
cp inventory/development.example inventory/development   # then fill in the address and user
make ping ENV=development                                # expect: pong
```

## 📖 Setup Order

Each step needs the ones above it. Every playbook is safe to run again.

| Step | `NAME=` | dev | prod | Done when |
|---|---|---|---|---|
| 1 | `bootstrap-server` | ✅ | ✅ | `docker ps` works on the server |
| 2 | `setup-deploy-access` | ✅ | ✅ | `ssh deploy-ci@<server> docker ps` works; `ssh root@<server>` is refused |
| 3 | `setup-traefik` | ✅ | ✅ | `http://<server>` redirects to HTTPS |
| 4 | `setup-postgres` | ✅ | ❌ managed | container `postgres` is healthy |
| 5 | `setup-databases` | ✅ | ✅ | one database per entry in `databases` |
| 6 | `setup-valkey` | ✅ | ✅ | container `valkey` is healthy |

```bash
make play ENV=development NAME=bootstrap-server
```

> [!WARNING]
> Keep your current SSH session open during step 2 and test a new login before closing it.

## 🚀 Deploy the services

Internal services first, public ones last. That is the order of `services` in `inventory/group_vars/all/vars.yml`.

```bash
make deploy ENV=development SERVICE=user-service TAG=<tag>
make deploy ENV=development SERVICE=api-gateway TAG=<tag>
```

## ✅ Verify

- [ ] `make verify ENV=development` passes.
- [ ] `curl https://api.<domain>/health` returns 200 from your machine. Development uses a staging certificate, so add `-k`.
- [ ] One real request goes through the gateway to each internal service.
- [ ] From outside, only ports 22, 80 and 443 are open: `nmap -Pn <server>`.
- [ ] Production: a database backup was restored to a scratch database and checked.
