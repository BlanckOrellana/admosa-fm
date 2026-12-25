# ADMOSA Operations Runbook

This runbook covers first-time AWS provisioning, deployment, verification, backup and recovery, rollback, monitoring, HSTS enablement, and troubleshooting for the single-host demo environment.

The infrastructure has **not** been applied and no public environment has been verified from this workspace. Commands below are written for an AWS account in `eu-west-1` and must be run by an operator with the required AWS permissions.

## 1. Deployment architecture and safety boundaries

```text
Dedicated Terraform state bucket (versioned, SSE, private)
  └── demo state + DynamoDB lock table

VPC (single AZ, public subnet) + Internet Gateway + S3 Gateway Endpoint
  └── EC2 Ubuntu 24.04 host with Elastic IP
        ├── Docker Compose
        │     ├── proxy: Caddy 2.8.4 (80/443 only)
        │     ├── web: Django/Gunicorn (internal only)
        │     └── db: PostgreSQL 16 (internal only, EBS-backed volume)
        ├── SSM Agent (administration, no SSH)
        └── CloudWatch Agent (host/backup logs + disk/memory metrics)

Private S3 bucket
  ├── objects/             application files (retained; no delete policy)
  ├── database-backups/    pg_dump backups, 30-day lifecycle
  └── deployment/          compose/Caddy/scripts synced by SSM
```

Boundaries and assumptions:

- Single host and single PostgreSQL container; no high availability.
- Security Group inbound: TCP 80 and 443 only. No SSH, database, or Gunicorn ingress.
- No static AWS keys in GitHub, application images, or compose. EC2 uses its instance role; GitHub uses OIDC.
- No secret values are stored in Terraform variables, Terraform state, user data, or `config.env`.
- Daily database backup target: 24-hour RPO, 30-day retention. EBS persistence is not a backup.
- The bucket policy denies non-application-role access to `objects/*`; deleting/retaining objects is not exposed through the application.
- The public hostname must point at the Elastic IP before Caddy can issue a certificate. HSTS is disabled by default until HTTPS is verified.

## 2. Prerequisites

- AWS account and credentials with permission for bootstrap/apply of the demo infrastructure and SSM parameters.
- Terraform `1.9.8` (exact) and AWS provider `5.82.2` (pinned; lock files are committed).
- AWS CLI v2 and (for interactive shell access) the AWS Session Manager plugin.
- A GitHub repository containing this project, with a protected `main` branch and Actions enabled.
- A domain or subdomain that can be pointed at an Elastic IP, preferably a real domain. A `sslip.io` hostname is only a temporary fallback.
- Optional: an SNS topic and subscriptions if alarm notifications are wanted.
- Cost awareness: see [Cost estimate](#12-cost-estimate).

## 3. Bootstrap Terraform state

Bootstrap state is local to this initial configuration because the state bucket and lock table do not exist yet. Do not commit its state files.

```bash
cd infrastructure/bootstrap
terraform init
terraform validate
terraform plan \
  -var="state_bucket_name=<globally-unique-state-bucket>" \
  -var="lock_table_name=admosa-terraform-locks" \
  -out=bootstrap.tfplan
terraform apply bootstrap.tfplan
```

Record the outputs:

```bash
terraform output state_bucket_name
terraform output lock_table_name
```

The bootstrap configuration creates:

- S3 state bucket with versioning, SSE-S3, Block Public Access, BucketOwnerEnforced, TLS-only bucket policy, and `prevent_destroy`.
- DynamoDB lock table (`LockID`, on-demand, encrypted, deletion protection, `prevent_destroy`).

Keep bootstrap state files offline or in a separately secured location.

## 4. Configure and apply the demo environment

### 4.1 DNS choice

Preferred: choose a domain or subdomain you control, for example `admosa.example.com`, and plan to create an A record pointing to the Elastic IP after the first apply.

Temporary fallback when no domain is available: `sslip.io` derives a hostname from the IP by replacing dots with dashes (for example `203-0-113-10.sslip.io`). The Elastic IP is not known until Terraform allocates it, so this fallback requires an initial targeted apply to obtain the EIP, then updating `domain` and applying again (which replaces the instance because user data contains the domain). After that replacement, update the GitHub `AWS_INSTANCE_ID` variable and any alarm/dashboard references to the new instance ID. Treat this path as temporary and non-production.

### 4.2 Terraform configuration

```bash
cd infrastructure/environments/demo
cp backend.tf.example backend.tf
cp terraform.tfvars.example terraform.tfvars
```

Edit `backend.tf` using the bootstrap outputs:

```hcl
terraform {
  backend "s3" {
    bucket         = "<state bucket from bootstrap>"
    key            = "admosa/demo/terraform.tfstate"
    region         = "eu-west-1"
    encrypt        = true
    dynamodb_table = "admosa-terraform-locks"
  }
}
```

Edit `terraform.tfvars`; at minimum set:

- `project_name` (default `admosa`) and `environment` (default `demo`)
- `domain` (public hostname, no scheme)
- `bucket_name` (globally unique private S3 bucket; also used for files, backups, deployment assets)
- `github_repository` (`owner/repository` allowed by the deployment role)
- optional `github_oidc_provider_arn` (set to an existing GitHub OIDC provider ARN if one already exists in the account; otherwise leave null and Terraform creates one)
- optional `instance_type` (default `t3.small`), `ami_id` (null selects latest Canonical Ubuntu 24.04), `ssm_parameter_prefix` (default `/admosa/demo`), `alarm_actions` (SNS topic ARNs)

Do not commit `backend.tf`, `terraform.tfvars`, `.terraform/`, plans, or state.

```bash
# Run from repository root for format check:
terraform fmt -check -recursive infrastructure

cd infrastructure/environments/demo
terraform init
terraform validate
terraform plan -out=demo.tfplan
# Review the plan before applying.
terraform apply demo.tfplan
```

Important outputs:

```bash
terraform output public_ip
terraform output public_url
terraform output instance_id
terraform output ecr_repository_url
terraform output github_deploy_role_arn
terraform output github_oidc_provider_arn
terraform output files_bucket_name
terraform output ssm_parameter_prefix
terraform output web_log_group_name
terraform output proxy_log_group_name
terraform output host_log_group_name
terraform output cloudwatch_alarm_names
```

### 4.3 DNS

Create an A record for `domain` pointing to `public_ip`. Do not use a CNAME for the apex unless your DNS provider supports ALIAS/ANAME. Wait for DNS propagation:

```bash
dig +short <domain>
```

Caddy will obtain and renew a Let's Encrypt certificate after DNS resolves and port 80/443 are reachable, and after the application containers start.

### 4.4 Temporary `sslip.io` fallback

If no domain is available:

1. Temporarily set `domain` to a syntactically valid placeholder in `terraform.tfvars` and run a targeted apply to allocate the EIP and instance dependencies, or otherwise obtain the EIP. Review target behavior carefully; targeted operations can omit resources.
2. Read `terraform output public_ip`, set `domain = "<ip-with-dashes>.sslip.io"` in `terraform.tfvars`, and run `terraform plan`/`terraform apply`.
3. Because user data includes the domain, the instance is replaced; re-read `terraform output instance_id`, update the GitHub `AWS_INSTANCE_ID` variable, and update any SNS/alarm references.
4. Document the hostname as temporary in the evaluation notes. Do not treat it as a production ownership arrangement.

## 5. Create SSM SecureString parameters

The application fetches these at deployment time from the EC2 instance role. Create all four before the first GitHub deployment. Names are relative to `ssm_parameter_prefix` (default `/admosa/demo`):

- `django_secret_key`
- `postgres_password`
- `demo_user_password`
- `demo_admin_password`

Example with AWS CLI (run from an operator workstation; avoid putting real secret values in shell history):

```bash
export AWS_REGION=eu-west-1
export PREFIX=/admosa/demo

# Example generation; capture or hand off securely.
DJANGO_SECRET="$(openssl rand -base64 48)"
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/django_secret_key" \
  --type SecureString --value "$DJANGO_SECRET" --overwrite
unset DJANGO_SECRET

read -rsp "PostgreSQL application password: " PG_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/postgres_password" \
  --type SecureString --value "$PG_PASS" --overwrite
unset PG_PASS

read -rsp "Demo user password (12+ chars, not common/numeric): " USER_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/demo_user_password" \
  --type SecureString --value "$USER_PASS" --overwrite
unset USER_PASS

read -rsp "Demo administrator password (12+ chars, not common/numeric): " ADMIN_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/demo_admin_password" \
  --type SecureString --value "$ADMIN_PASS" --overwrite
unset ADMIN_PASS
```

Verify only metadata, not values:

```bash
aws ssm get-parameters-by-path --region eu-west-1 --path "$PREFIX" \
  --query 'Parameters[].{Name:Name,Type:Type}' --output table
```

Do not place secret values in Terraform, user data, Git, GitHub variables, issue trackers, or chat. Hand off credentials to evaluators through an agreed secure channel. Rotating the PostgreSQL password requires changing the database role password as well as the SSM parameter; otherwise new containers cannot authenticate.

## 6. Configure GitHub Actions deployment

The deployment job runs only on pushes to `main`. It assumes `AWS_DEPLOY_ROLE_ARN` through GitHub OIDC; no long-lived AWS keys are stored.

### 6.1 Repository or environment variables

Create a GitHub environment named `demo` (recommended: add required reviewers for production-like approval) and configure these variables, using Terraform outputs:

| GitHub variable | Value |
|---|---|
| `AWS_REGION` | `eu-west-1` |
| `AWS_DEPLOY_ROLE_ARN` | `terraform output github_deploy_role_arn` |
| `ECR_REPOSITORY_URL` | `terraform output ecr_repository_url` |
| `DEPLOY_BUCKET_NAME` | `terraform output files_bucket_name` |
| `AWS_INSTANCE_ID` | `terraform output instance_id` |
| `PUBLIC_DOMAIN` | `terraform output` domain value (no scheme) |

These values are not secrets, but should be scoped to the environment/repository.

### 6.2 GitHub OIDC trust

The Terraform identity module creates a GitHub OIDC provider if `github_oidc_provider_arn` is null, plus a deployment role whose trust policy is restricted to:

- `aud` = `sts.amazonaws.com`
- `sub` = `repo:<owner>/<repository>:ref:refs/heads/main`

The role can push only to the application ECR repository, write only `deployment/*` in the deployment bucket, send `AWS-RunShellScript` commands to instances tagged with the project/environment, and read command invocation status. It cannot read application files or database backups.

Protect `main` and require pull-request review; the workflow is not configured for pull-request deployment.

### 6.3 Optional Terraform plan workflow variables

The manual `Terraform` workflow (`workflow_dispatch`) runs `terraform fmt`, validation, and an AWS `plan` job. It requires an existing role trusted by GitHub OIDC (for example, a separately administrated plan role) and variables in the `infrastructure` environment:

- `AWS_REGION=eu-west-1`, `PROJECT_NAME`, `ENVIRONMENT`, `PUBLIC_DOMAIN`
- `DEPLOY_BUCKET_NAME`, `SSM_PARAMETER_PREFIX`, `INSTANCE_TYPE`
- `TERRAFORM_PLAN_ROLE_ARN`, `TF_STATE_BUCKET`, `TF_STATE_LOCK_TABLE`

The plan role must have read access to the S3 state bucket/DynamoDB lock table and read permissions for the managed AWS resources. It is not created automatically; adjust the workflow/trust policy if your organization uses a different review process. The validate job runs without AWS credentials for pull requests.

## 7. Deployment process

### 7.1 Automatic deployment on `main`

After merge to `main` and successful CI:

1. Build `application/Dockerfile` and push `ECR_REPOSITORY_URL:<commit-sha>` (immutable tag).
2. Upload compose files, Caddyfile, and scripts to `s3://<bucket>/deployment/`.
3. Send an SSM `AWS-RunShellScript` command to the tagged EC2 instance. The command:
   - syncs deployment assets to `/opt/admosa/deploy/`,
   - makes scripts executable,
   - runs `/opt/admosa/deploy/scripts/deploy.sh <immutable-image-uri>`.
4. `deploy.sh` fetches the four SSM secrets into its process environment, logs in to ECR, pulls the web image, starts `db` and waits for health, runs a pre-deployment database backup, runs `migrate` and idempotent `seed_demo` as one-off web containers, then runs `compose up --wait`.
5. The workflow waits for the SSM command and then runs `scripts/smoke-test.sh https://<domain>` with retries while Caddy obtains/renews TLS and services settle.

On the host, the previous known-good image URI is stored in `/opt/admosa/previous_image`; the deployed URI is stored in `/opt/admosa/current_image`. The service exits non-zero on failure, preserving the prior running container if migration/startup does not succeed. A failed migration can still have partially applied schema changes; use the backup taken before deployment and follow rollback/recovery below.

### 7.2 Manual deployment or redeployment

Use the protected environment and workflow for normal changes. If an operator must redeploy the current image after editing non-secret host configuration, use SSM (no SSH):

```bash
# Example through SSM Run Command; instance ID from Terraform output.
aws ssm send-command --region eu-west-1 \
  --instance-ids <instance-id> \
  --document-name AWS-RunShellScript \
  --parameters 'commands=["set -euo pipefail","IMAGE=$(cat /opt/admosa/current_image)","/opt/admosa/deploy/scripts/deploy.sh \"$IMAGE\""]'
```

Do not pass secrets in SSM command parameters. The host fetches them from SSM Parameter Store itself. Avoid concurrent deployments; the workflow and single host assume one deployment at a time.

### 7.3 First deployment checklist

- Terraform applied successfully; DNS resolves to the Elastic IP.
- Four SSM SecureString parameters exist and the EC2 role can read them.
- GitHub environment variables are configured with the exact Terraform outputs.
- `main` is protected and the deployment environment is approved.
- Merge to `main` or trigger the main workflow; monitor Actions logs.
- Verify `/healthz` and run `scripts/smoke-test.sh https://<domain>`.
- Run the role-based checks in [smoke-test-checklist.md](smoke-test-checklist.md).
- Enable HSTS only after external HTTPS verification (section 9).

## 8. Access, logs, and routine checks

### 8.1 Administrative shell through SSM

No SSH is exposed. Use SSM Session Manager:

```bash
aws ssm start-session --region eu-west-1 --target <instance-id>
```

On the host:

```bash
cd /opt/admosa/deploy
sudo /opt/admosa/deploy/scripts/deploy.sh "$(cat /opt/admosa/current_image)"  # only for redeploy
/opt/admosa/deploy/scripts/compose.sh ps
/opt/admosa/deploy/scripts/compose.sh logs --tail=100 web proxy db
cat /opt/admosa/current_image
cat /opt/admosa/previous_image
```

Secrets are not in `/opt/admosa/config.env`; do not print environment files from running containers.

### 8.2 CloudWatch

Terraform creates 30-day-retention log groups:

- `/admosa/demo/web` — Gunicorn/Django JSON logs via Docker `awslogs`
- `/admosa/demo/proxy` — Caddy JSON access logs via Docker `awslogs`
- `/admosa/demo/host` — CloudWatch Agent streams for `/var/log/admosa-bootstrap.log` and `/var/log/admosa-backup.log`

```bash
aws logs tail /admosa/demo/web --follow --region eu-west-1
aws logs tail /admosa/demo/proxy --follow --region eu-west-1
aws logs tail /admosa/demo/host --follow --region eu-west-1
```

Logs include request IDs and structured fields. Do not log passwords, session IDs, cookies, authorization headers, file contents, or S3 object keys. Access to CloudWatch should be restricted to operators.

### 8.3 Alarms

Terraform creates alarms for:

- EC2 `StatusCheckFailed`
- EC2 `CPUUtilization` > 80% sustained
- CloudWatch Agent disk utilization > 85% (root `/`, expected ext4)
- CloudWatch Agent memory utilization > 85%

Alarm actions and OK actions are set only if `alarm_actions` is supplied (SNS topic ARNs). Without an SNS topic, inspect alarms in CloudWatch and configure notifications separately. Memory/disk alarms report `notBreaching` when metrics are missing; confirm the CloudWatch Agent is running and publishing to namespace `ADMOSA/admosa-demo` after boot. Container restarts and health are visible through `/opt/admosa/deploy/scripts/compose.sh ps`, the CloudWatch logs, and `/healthz`.

## 9. Post-deploy verification and HSTS

### 9.1 Smoke checks

```bash
scripts/smoke-test.sh https://<domain>
```

Expected behavior:

- `/healthz` returns HTTP 200 with `{"status":"ok",...}` and security headers (CSP, nosniff, frame deny).
- `/accounts/login/` returns HTTP 200 with CSP.
- Unauthenticated `/files/` and `/manage/users/` return 302 to login.
- Caddy presents a trusted certificate (use `curl -I https://<domain>`; do not use `-k` as proof).
- No `Server` header is exposed by the proxy; HTTPS redirect works.

Then perform the manual role-based checklist in [smoke-test-checklist.md](smoke-test-checklist.md).

### 9.2 HSTS enablement (only after HTTPS verification)

HSTS is intentionally `0` by default so plain HTTP access can be verified and the certificate can be fixed before browsers pin HTTPS. Enable it only after a valid certificate and external HTTPS access are confirmed:

1. Connect via SSM Session Manager.
2. Edit `/opt/admosa/config.env` and set `DJANGO_SECURE_HSTS_SECONDS=3600` first (short value for validation).
3. Redeploy the currently recorded immutable image so compose picks up the changed environment:

   ```bash
   IMAGE="$(cat /opt/admosa/current_image)"
   /opt/admosa/deploy/scripts/deploy.sh "$IMAGE"
   ```

4. Verify the header over HTTPS: `curl -sSI https://<domain>/ | grep -i strict-transport-security`. Expected `max-age=3600`.
5. If confirmed, raise the value (for example `31536000`) and redeploy again. HSTS is cached by browsers for the max-age; plan before increasing. This configuration does not enable `includeSubDomains` or preload.

## 10. Backup and restore

### 10.1 Daily database backup

Terraform user data installs a root cron entry at `/etc/cron.d/admosa-backup`:

```cron
0 2 * * * root /opt/admosa/deploy/scripts/backup-db.sh >> /var/log/admosa-backup.log 2>&1
```

`backup-db.sh`:

1. Loads host config and fetches secrets from SSM into the process environment.
2. Runs `pg_dump --format=custom` in the `db` container, writing to a mode-`077` temporary file.
3. Uploads the file to `s3://<bucket>/database-backups/admosa-<UTC timestamp>.dump` with SSE-S3.
4. Removes the local temp file and logs only a generic success/failure message.

Backups are also taken automatically before every deployment after the database is healthy. S3 lifecycle expires `database-backups/` objects after 30 days (and noncurrent versions after 30 days). Deleting a database backup cannot be performed by the application role.

Manual backup:

```bash
# Via SSM Session Manager on the host:
/opt/admosa/deploy/scripts/backup-db.sh
```

Verify backup objects (operator AWS credentials):

```bash
aws s3 ls s3://<bucket>/database-backups/ --region eu-west-1
```

### 10.2 Restore into a fresh database (preferred verification/recovery path)

The restore script never overwrites an existing database. It validates the backup key and target name, downloads the object, creates a new database, and runs `pg_restore --no-owner --no-privileges`.

```bash
# On the EC2 host through SSM Session Manager:
/opt/admosa/deploy/scripts/restore-db.sh \
  database-backups/admosa-20261225T020000Z.dump \
  admosa_restore_20261225
```

If the target exists or the backup is invalid, it exits non-zero; inspect and remove any partial restore database manually before retrying. After restore, verify data without changing the live service, for example:

```bash
/opt/admosa/deploy/scripts/compose.sh exec db \
  psql -U admosa -d admosa_restore_20261225 -c '\dt'
```

Cutover, if required, is an operator decision: stop application traffic, take a final backup of the current database, update `POSTGRES_DB` in `/opt/admosa/config.env` to the verified restored database name, and redeploy the recorded image. The PostgreSQL container's `POSTGRES_DB` only controls initial cluster initialization; an existing volume is not overwritten. Keep the old database for comparison until the incident closes. Document the schema version and run smoke checks after cutover.

### 10.3 File recovery

S3 versioning is enabled, and the application never calls `DeleteObject`; logical deletion retains objects. If an operator must recover an overwritten/missing object version, use a privileged AWS operator to inspect versions:

```bash
aws s3api list-object-versions --bucket <bucket> --prefix objects/ --region eu-west-1
```

The bucket policy explicitly denies non-application-role principals access to `objects/*` (including Get/Put/Delete), so recovery requires an authorized bucket-policy change or a controlled application-role workflow. Record the change, restore only the intended version, and restore the policy immediately. Do not expose object keys or presigned URLs to end users. The demo has no automatic purge or file replication; production requirements should define replication and retention based on RPO/RTO.

### 10.4 Backup and restore drills

At least once before evaluation sign-off, run a backup, restore into a new database as above, verify core tables/row counts and login with known data, and record the result. No restore drill has been performed in this workspace.

## 11. Rollback and incident response

### 11.1 Application rollback

`rollback.sh` uses the previous known-good image recorded by the last successful deployment:

```bash
# On the host through SSM Session Manager:
/opt/admosa/deploy/scripts/rollback.sh
```

It logs in to ECR, pulls the previous immutable image, runs `compose up -d --wait`, records it as current, and moves the old current image to previous (allowing a controlled toggle). It does **not** reverse database migrations. Before rollback, determine whether the previous image is compatible with the current schema; if not, restore the pre-deployment backup into a fresh database and follow the cutover procedure. ECR keeps only the most recent 30 images; an expired previous image cannot be pulled.

### 11.2 Failed GitHub deployment

1. Inspect the failed Actions job and the SSM command invocation output.
2. Connect via SSM and inspect `/opt/admosa/deploy/scripts/compose.sh ps`, `/opt/admosa/deploy/scripts/compose.sh logs web`, and `/var/log/admosa-bootstrap.log` or `/var/log/admosa-backup.log` if relevant.
3. If the previous container is still serving and schema is compatible, leave it running and fix forward. If the database was partially migrated, restore the pre-deployment backup to a fresh database, verify it, cut over, and deploy the compatible image.
4. Never destroy the EC2 instance, S3 bucket, DynamoDB state table, or state bucket to recover a failed application deployment; Terraform `prevent_destroy` and backup policies exist for a reason.

### 11.3 Host or database failure

The single host is a single point of failure. Recreate infrastructure with Terraform if the host is lost; point DNS at the new Elastic IP (or re-associate as designed), bootstrap SSM, restore the latest database backup into a fresh database, cut over, deploy the recorded image, and verify files in S3. The EC2 instance and EIP are protected by `prevent_destroy`; deliberate replacement requires an approved Terraform change and state review.

## 12. Cost estimate

Approximate order-of-magnitude only; AWS prices vary by date, usage, taxes, free tier, and account agreements. Confirm with the AWS Pricing Calculator before committing. Assumptions: one `t3.small` On-Demand Linux instance, one 30 GB gp3 volume, one public IPv4/EIP, modest demo traffic (a few GB S3, a few GB CloudWatch logs/month), one ECR repository with under 1 GB stored, one S3 state bucket, one DynamoDB on-demand lock table, three log groups, and four CloudWatch alarms. Domain registration, ACME, support plan, taxes, data transfer beyond allowances, and large file/backup storage are excluded.

| Item | Approximate monthly contribution |
|---|---|
| EC2 `t3.small` (730 hours, On-Demand) | ~$17 |
| EBS gp3 30 GB | ~$2–3 |
| Public IPv4 / Elastic IP charges | ~$4 |
| S3 files, backups, deployment assets, state | ~$1–4 |
| S3 requests and internet transfer | usually <$1–3 at demo volume |
| CloudWatch logs ingestion/storage and metrics/alarms | ~$2–8 depending on volume |
| ECR storage | <$1 |
| DynamoDB on-demand lock table | <$1 |
| Total (excluding domain/taxes/support) | roughly **$27–40/month** |

A purchased domain adds roughly $10–20/year depending on TLD. CloudWatch log ingestion and retention, public IPv4, and data transfer are the main variable drivers. Production HA, RDS, backups at scale, WAF, or multiple instances would be materially more expensive and are out of scope for the demo.

## 13. Troubleshooting

| Symptom | Checks | Likely action |
|---|---|---|
| Instance not visible in SSM | Outbound 443/DNS, IAM instance profile, SSM agent service | Wait for user data/cloud-init; verify SG egress and IAM role; cloud-init logs via serial/console if needed |
| SSM command fails before deployment | SSM command output; `/var/log/admosa-bootstrap.log`; missing assets | Confirm `deployment/*` objects exist and instance role S3 access; re-run after bootstrap finishes |
| `deploy.sh` cannot read SSM parameter | Parameter prefix/names, EC2 role IAM policy | Create/fix the four parameters or IAM policy; never pass secrets on the command line |
| Compose reports missing variable | SSM fetch only supplies the four secrets; other values come from `config.env` | Inspect `/opt/admosa/config.env` (nonsecret) and Terraform-generated user data outputs |
| `web` unhealthy / proxy not starting | `compose.sh logs web`, `/healthz`, AWS credentials, bucket name, allowed host | Healthcheck sends `Host` = first `DJANGO_ALLOWED_HOSTS` and `X-Forwarded-Proto: https`; fix S3 head-bucket access, DB health, or domain |
| Caddy certificate failure | DNS A record, port 80/443 SG ingress, domain in `Caddyfile` env, rate limits | Point DNS to EIP, verify ports, check Caddy logs; avoid repeated aggressive retries |
| Login redirects/400 | `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, forwarded headers | Ensure both use the public `https://<domain>` values and Caddy overwrites X-Forwarded-* |
| 502 from Caddy | `compose.sh ps`, web health, Gunicorn logs | Fix web health failure; check CloudWatch `/admosa/demo/web` |
| Backups fail | `/var/log/admosa-backup.log`, DB health, S3 bucket policy/IAM | Run `backup-db.sh` manually; verify `database-backups/` PutObject/multipart permissions and `pg_dump` |
| Restore refuses | Key regex `database-backups/<name>.dump`, target name lowercase identifier, existing target | Use a new lowercase DB name; list backup objects; clean partial targets deliberately |
| Alarms show no data | CloudWatch Agent metric namespace/dimensions, IAM `cloudwatch:PutMetricData`, host log group | Confirm agent service and `/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json`; expected namespace `ADMOSA/admosa-demo` |
| Audit mutation attempt | PostgreSQL trigger, application service guards | Do not disable trigger; investigate database/app access; privileged DB owner can remove trigger (residual risk) |

## 14. Teardown and sensitive-data cautions

Do not run `terraform destroy` while the public environment is under evaluation. Several resources use `prevent_destroy` to reduce accidental loss, and S3 versioning/lifecycle retains data. If teardown is explicitly authorized, review the plan, preserve audit/backup requirements, remove prevent_destroy only in a separate approved change, and delete SSM secrets only after the environment is no longer needed. Never commit Terraform state, plans, populated tfvars, `.env` files, SSM values, or evaluation credentials.
