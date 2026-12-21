# CLAUDE.md

Conventions for this Ansible repo. Read with `README.md`.

- Comments are in English. Write one only for a constraint the code cannot show.
- Every playbook starts with this header, right after `---`, and nothing more:

  ```yaml
  # Setup Traefik
  #
  # Notes:
  #   - What it does, and anything that would surprise a reader.
  #
  # Usage:
  #   make play ENV=development NAME=setup-traefik
  ```

- Playbook names: `setup-<thing>` for infrastructure, `<verb>-service` for services.
- Setup order lives only in `docs/ENVIRONMENT_SETUP.md`. Changing the order or adding a playbook updates that table in the same commit.
- Docs describe what exists. Planned work goes under Known Gaps in `README.md`.
- Before a commit: `make check`.
- Commands against `production` are run by a person, or after they say yes in the session.
