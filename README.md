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

## What I learned

### Technical

### Design decisions I'd revisit

### What surprised me
