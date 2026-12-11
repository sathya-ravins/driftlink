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
