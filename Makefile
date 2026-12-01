# Simple Makefile for a repository of Markdown documents
# The at (@) prefix tells make to suppress output from the command

.PHONY: install
install: ## Install the Git hooks, and Prettier for use by an editor
	@echo "🚀 Installing Git prek hooks locally"
	@uvx prek install -f
	@echo "🚀 Installing Prettier using npm"
	@npm install -q --no-fund --include=dev

.PHONY: check
check: ## Check the formatting and spelling of every file
	@echo "🚀 Checking documents: Running prek"
	@uvx prek run -a

.PHONY: format
format: ## Format every file with Prettier
	@echo "🚀 Formatting documents: Running Prettier"
	@npx prettier --write --ignore-unknown .

.PHONY: clean
clean: ## Remove what 'make install' put in the working tree
	@echo "🚀 Removing node_modules"
	@rm -rf node_modules package-lock.json

.PHONY: help
help:
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.DEFAULT_GOAL := help
