SHELL := /bin/bash
ENVS := development production
VAULT_ID = $(ENV)@.vault_pass.$(ENV)
PLAYBOOK = ansible-playbook -i inventory/$(ENV) --vault-id $(VAULT_ID)

.PHONY: help setup env ping play deploy rollback verify secret check

help:
	@echo "make setup                                    install collections and the git hook"
	@echo "make ping     ENV=development                 check SSH access"
	@echo "make play     ENV=development NAME=setup-traefik [ARGS='--check --diff']"
	@echo "make deploy   ENV=development SERVICE=user-service TAG=<tag>"
	@echo "make rollback ENV=development SERVICE=user-service [TAG=<tag>]"
	@echo "make verify   ENV=development [SERVICE=user-service]"
	@echo "make secret   ENV=development FILE=<path>      create or edit an encrypted file"
	@echo "make check                                    encrypted secrets + playbook syntax"

setup:
	ansible-galaxy collection install -r requirements.yml
	git config core.hooksPath githooks

env:
	@[[ " $(ENVS) " == *" $(ENV) "* && -n "$(ENV)" ]] || { echo "ENV must be one of: $(ENVS)"; exit 1; }
	@[[ -f .vault_pass.$(ENV) ]] || { echo "missing .vault_pass.$(ENV), see docs/VAULT_SETUP.md"; exit 1; }

ping: env
	ansible -i inventory/$(ENV) --vault-id $(VAULT_ID) servers -m ping

play: env
	$(PLAYBOOK) playbooks/$(NAME).yml $(ARGS)

deploy: env
	$(PLAYBOOK) playbooks/deploy-service.yml -e service=$(SERVICE) -e image_tag=$(TAG)

rollback: env
	$(PLAYBOOK) playbooks/rollback-service.yml -e service=$(SERVICE) $(if $(TAG),-e image_tag=$(TAG))

verify: env
	$(PLAYBOOK) playbooks/verify-services.yml $(if $(SERVICE),-e service=$(SERVICE))

secret: env
	@if [[ -f "$(FILE)" ]]; then ansible-vault edit --vault-id $(VAULT_ID) "$(FILE)"; \
	else ansible-vault create --vault-id $(VAULT_ID) --encrypt-vault-id $(ENV) "$(FILE)"; fi

check:
	scripts/check-secrets.sh
	ansible-playbook -i localhost, --syntax-check playbooks/*.yml
