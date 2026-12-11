# driftlink

A URL shortener that notices when the page behind a link has changed since it was shared, and counts clicks without storing who clicked.

**Status:** in progress. The design, library choices and build path are in
[docs/study-guide.pdf](docs/study-guide.pdf) and [docs/spec.yaml](docs/spec.yaml);
the request flow and table layout are in [docs/architecture.md](docs/architecture.md).

## Running locally

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Tests run the Lambda
handlers against DynamoDB faked by moto, so no AWS account is involved.

```bash
uv sync
make lint
make test
```

The dashboard needs Node 22.12 or later:

```bash
cd web && npm ci && npm test && npm run build
```

To click around, run the API locally (fake DynamoDB, two demo links with a day of
made-up clicks) and the dashboard dev server in another terminal:

```bash
PYTHONPATH=src uv run python tools/local_api.py --demo
```

```bash
cd web && npm run dev
```

## Results so far

All from local runs; nothing here is measured on AWS yet.

- Redirects against the local API (real handler, moto DynamoDB): p95 8.2 ms at 50
  requests/s with no failures. The local server saturates at about 170 requests/s.
  Details and caveats: [docs/results/load-test-local.md](docs/results/load-test-local.md).
- Drift threshold of 18 of 64 SimHash bits: none of 90 trials replacing 5% of a page's
  words reached it (max 17); 25% edits averaged 22 to 24 bits. Method and table:
  [docs/results/drift-threshold.md](docs/results/drift-threshold.md).
- Python tests: 102, 99% line coverage. Dashboard tests: 15.

## Known issues

- Hours with no clicks are never published, so the stats reveal exactly which hours
  had at least one click (ADR 0003 has the fix).
- Stream delivery is at least once; a retried batch can count clicks twice.
- No screenshots yet: the dashboard has been built and tested but not captured.

## Deploying

Nothing is deployed yet; it needs an AWS account. The stack is in `infra/`
(API Gateway HTTP API, five Lambda functions, one DynamoDB table with a stream,
two EventBridge schedules and a budget alert). Terraform is only validated in CI.

```bash
make package
cd infra && cp terraform.tfvars.example terraform.tfvars   # set alert_email
terraform init && terraform plan
```

`terraform destroy` removes everything, table included.

## What I learned

### Technical

### Design decisions I'd revisit

### What surprised me
