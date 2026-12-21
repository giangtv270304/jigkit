# 🧪 Environment Setup

Takes an empty Ubuntu server to running services. Commands use `development`; for production, change `ENV`.

## 📋 Prerequisites

- [ ] New Ubuntu LTS server that accepts your SSH key as `root`.
- [ ] Your name and public key in `admin_users`, in `inventory/group_vars/all/vars.yml`.
- [ ] DNS A record for `api.<domain>` pointing at the server.
- [ ] `.vault_pass.<env>` and `inventory/group_vars/<env>/vault.yml`, see [`VAULT_SETUP.md`](VAULT_SETUP.md).
- [ ] Production: a managed Postgres cluster with daily backups, reachable from the server's private network.

```bash
cp inventory/development.example inventory/development   # then fill in the address and your own user
```

## 📖 Setup Order

Each step needs the ones above it. Every playbook is safe to run again.

| Step | `NAME=` | dev | prod | Done when |
|---|---|---|---|---|
| 1 | `setup-admin-users` | ✅ | ✅ | `make ping ENV=<env>` answers `pong` |
| 2 | `bootstrap-server` | ✅ | ✅ | `sudo docker ps` works on the server |
| 3 | `setup-deploy-access` | ✅ | ✅ | `ssh deploy-ci@<server> docker ps` works; `ssh root@<server>` is refused |
| 4 | `setup-traefik` | ✅ | ✅ | `http://<server>` redirects to HTTPS |
| 5 | `setup-postgres` | ✅ | ❌ managed | container `postgres` is healthy |
| 6 | `setup-databases` | ✅ | ✅ | one database per entry in `databases` |
| 7 | `setup-valkey` | ✅ | ✅ | container `valkey` is healthy |

```bash
make play ENV=development NAME=setup-admin-users ARGS='-e ansible_user=root'   # step 1 only: connects as root
make play ENV=development NAME=bootstrap-server
```

> [!WARNING]
> Keep your current SSH session open during step 3 and test a new login before closing it.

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
