# 🚀 Deployment

Deploy, check or roll back one service.

## 🏷️ Which tag goes where

| Trigger in the service repo | Image tag | Environment | Deploy |
|---|---|---|---|
| Push to `develop` | git sha | `development` | Automatic, by CI |
| Git tag `v1.2.3` | `v1.2.3` | `production` | By a person, from their machine |

CI has no production SSH key, inventory or vault password, so a stolen CI secret cannot reach production.

## 🔵🟢 Deploy

```bash
make deploy ENV=production SERVICE=user-service TAG=v1.2.3
make verify ENV=production SERVICE=user-service
```

```mermaid
flowchart TD
  A[Start new container next to the old one] --> B{Healthy within 60s?}
  B -->|yes| C[Swap names, stop the old one, record the tag]
  B -->|no| D[Print logs, remove the new one. Old one keeps running]
```

> [!NOTE]
> Traefik switches without dropping requests to a healthy container. Calls between internal services can fail for a few milliseconds during the swap, so clients should retry.

## ⏪ Roll back

```bash
make rollback ENV=production SERVICE=user-service              # the tag before this one
make rollback ENV=production SERVICE=user-service TAG=v1.2.2   # a tag you choose
```

> [!WARNING]
> Only the image goes back. Database changes stay, and config comes from your checkout: to undo a config change, revert the commit and deploy again.

## 🔧 Change config only

Edit `services/<name>/`, then deploy the tag that is already running. `make verify` prints that tag.
