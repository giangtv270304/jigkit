# 🧩 Add a Service

Example name: `notification-service`. Only files in this repo change, no playbook.

## Steps

1. **Copy the template**

   ```bash
   cp -r services/_template services/notification-service && rm services/notification-service/secrets.example.yml
   ```

2. **Fill in `config.yml`.** Service must answer 200 on `health_path`, and its image needs `wget` or `curl`.

   | Field | Meaning |
   |---|---|
   | `image` | Image without a tag |
   | `port`, `health_path` | Inside the container |
   | `domain` | Only for a public service. Leave it out for internal ones |
   | `config_files` | Files in this folder to mount read-only |
   | `env` | Every setting the app reads, except secrets |

3. **Create the secrets**, once per environment. Example content: `services/_template/secrets.example.yml`.

   ```bash
   make secret ENV=development FILE=services/notification-service/secrets.development.yml
   ```

4. **Add it to `services`** in `inventory/group_vars/all/vars.yml`, before the public services.

5. **Needs a database?** Add `notification_service: "{{ vault_notification_service_db_password }}"` to `databases` in the same file, add that key to each `vault.yml`, then:

   ```bash
   make play ENV=development NAME=setup-databases
   ```

6. **Called by clients?** Add its routes to `services/api-gateway/routing.<env>.yml` and deploy `api-gateway` again.

7. **CI**: copy `ci/*.yml` into the service repo and change the names at the top.

## ✅ Before merging

- [ ] `make check` passes.
- [ ] Deployed to `development` and `make verify` passes.
