# 🔐 Vault Setup

Secrets are committed, always encrypted. Each environment has its own password.

| File | Holds |
|---|---|
| `inventory/group_vars/<env>/vault.yml` | Shared secrets. Required keys: `inventory/vault.example.yml` |
| `services/<name>/secrets.<env>.yml` | What one service reads. References shared secrets instead of repeating them |

## 🔑 Vault password

```bash
openssl rand -base64 32 > .vault_pass.development   # new project only; otherwise get it from the password manager
chmod 600 .vault_pass.development
```

`.vault_pass.*` is gitignored. Keep both in the team password manager. CI gets the development one only.

## ✏️ Create or edit a secret

```bash
make secret ENV=development FILE=inventory/group_vars/development/vault.yml
```

> [!CAUTION]
> Never write the plain file first and encrypt it later: one early commit puts the value in git history. `make setup` installs a hook that blocks this, and `make check` runs the same test.

## 🔄 Rotate

- **A secret leaked, or was committed in plain text:** change it at its source, then here, then redeploy. Encrypting the file afterwards does not remove it from history.
- **Someone left:** remove their key from `deploy_ssh_public_keys` and run `setup-deploy-access`. Change the vault password with `ansible-vault rekey`, and rotate the secrets they could read.
