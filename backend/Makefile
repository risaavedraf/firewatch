SERVICE ?= jobs
SERVICES := gateway jobs risk prevention inference
POSTGRES_SERVICE ?= postgres

.PHONY: test build up down logs integration demo seed-demo seed-demo-check
test:
	@for service in $(SERVICES); do (cd services/$$service && GOWORK=off go test ./... && GOWORK=off go vet ./...) || exit 1; done
build:
	docker compose build $(SERVICE)
up:
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f $(SERVICE)
integration:
	docker compose --profile test run --build --rm jobs-test
	docker compose --profile test run --build --rm risk-test
	docker compose --profile test run --build --rm prevention-test
demo:
	python scripts/smoke.py

# The demo seed writes publications straight into the database, so it needs the
# running postgres container of this compose project. `docker compose ps -q`
# resolves it, which keeps an isolated `-p`/COMPOSE_PROJECT_NAME stack on its own
# database instead of a container name being written down here.
seed-demo: SEED_FLAGS :=
seed-demo-check: SEED_FLAGS := --check
seed-demo seed-demo-check:
	@container="$$(docker compose ps -q $(POSTGRES_SERVICE))"; \
	if [ -z "$$container" ]; then \
		echo "$@: no running '$(POSTGRES_SERVICE)' service in this compose project; start the stack with 'make up' first." >&2; \
		exit 1; \
	fi; \
	python scripts/seed_demo_zone.py $(SEED_FLAGS) --container "$$container"
