SAFE := tools/safe-run.sh

.PHONY: setup lint test check up down package

setup:
	uv sync
	pre-commit install

lint:
	uv run ruff check . && uv run ruff format --check . && uv run mypy

test:
	$(SAFE) uv run pytest -n 2

check: lint test
	gitleaks detect --no-banner
	trivy fs --scanners vuln,misconfig,secret --severity HIGH,CRITICAL .

up:
	tools/containers.sh up && docker compose up -d

down:
	docker compose down

# Lambda package for infra/: our code plus pydantic and httpx built for the
# Lambda runtime (linux, arm64, Python 3.12), at the versions in uv.lock.
package:
	rm -rf build/lambda && mkdir -p build/lambda
	uv export --frozen --no-dev --no-hashes --no-emit-project -o build/requirements.txt
	uv pip install --quiet --target build/lambda --python-version 3.12 \
		--python-platform aarch64-manylinux2014 --only-binary :all: -r build/requirements.txt
	cp -R src/driftlink build/lambda/
