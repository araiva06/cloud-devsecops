# cloud-devsecops

CRM7002 group project: every change to AWS goes through a pipeline (preventive), and changes made
outside the pipeline are detected (detective). The workload is [Hermes Agent](https://github.com/NousResearch/hermes-agent),
an open-source AI agent by Nous Research (MIT license), deployed by this team on EC2.

| Folder | What it is |
|---|---|
| `bootstrap/` | Created once by hand: state bucket, GitHub OIDC provider, deploy/read-only/instance roles, scenario user |
| `infra/` | Deployed only by the pipeline: Hermes on EC2 (no inbound ports), data volume, S3 data bucket, CloudTrail, SNS |
| `policies/` | Custom Checkov policy (approved EC2 instance types) |
| `detector/` | CloudTrail rules R1-R5 with unit tests |
| `.github/workflows/` | `iac-checks` (validate, Checkov, tests), `deploy` (plan on PR, apply on main), `detect` (daily) |

Step-by-step setup (Thai): [docs/RUNBOOK.md](docs/RUNBOOK.md)
