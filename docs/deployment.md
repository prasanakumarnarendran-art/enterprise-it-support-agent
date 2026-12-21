# Docker, delivery and private EC2 pilot

## Local stack

The root README starts the stack. Only Nginx publishes a port, on loopback. Change WEB_PORT in a root .env if 8080 is occupied. Nginx forwards /api/ to FastAPI. Docker creates a separate PostgreSQL 18 cluster. The host development server on port 5173 and its accounts are independent.

* Run `docker compose ps` for health. Use `docker compose logs --tail 60 api web db` to troubleshoot. Run `docker compose stop` to pause and `docker compose up -d --wait` to resume.
* Run `python deploy/smoke.py` for read-only checks. The --exercise flag creates persistent test data, so use it only in disposable CI.
* The [PostgreSQL image](https://hub.docker.com/_/postgres) initializes schema and grants only on a new volume. The application uses it_support_app, never the administrator. Future schema changes need migrations.
* The secret generator creates two separate random passwords under .secrets and never replaces existing files. Back them up separately from database backups. Never regenerate them for existing volumes or commit them. Restrict access to the project directory. [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/) are files on the host, not a managed vault.
* For AI chat, configure OPENAI_API_KEY and OPENAI_MODEL in an ignored root .env. For external observability, use the same optional settings as backend/.env.example. Do not copy the host database credentials. Recreate the API with `docker compose up -d --wait api`. Keep rendered Compose settings private. Docker administrators can read container environment variables.
* pgdata, reviews and usage are named volumes. Keep the API at one worker for the session and approval design. A restart clears active logins. Never use down -v on a database you want to keep.

## GitHub Actions

The workflow verifies pushes and pull requests targeting dev or main. It uses a temporary PostgreSQL database, runs pytest and Playwright, builds the web bundle and both images, and exercises the real HTTP stack without paid AI calls. compose.ci.yaml uses temporary storage and a host-only database port. Never apply that override to an existing installation.

Image delivery is manual. Once the workflow file exists on the default branch, select **Actions → Verify and deliver IT support → Run workflow**, select a reviewed dev or main commit's branch and check **publish**. The publish job receives only the tested image archive, uses the GitHub token with packages write access and pushes api and web images to GHCR tagged with the full Git SHA. No cloud deployment occurs on a push. See [GitHub image publishing](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images).

## AWS deployment preparation

This is a private single-host pilot. No AWS resources are created by the local scripts or workflow. EC2, EBS, outbound transfers and a NAT gateway can incur charges. Review costs and permissions before launching.

1. Choose an existing VPC and a private subnet with DNS and outbound NAT for SSM, software packages, GitHub and registry downloads. The [SSM connectivity requirements](https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-create-vpc.html) apply. The template uses Amazon Linux 2023 x86-64, a t3.medium instance, encrypted 32 GiB gp3 root storage, IMDSv2, an SSM instance role, no public address and no inbound security group rules.
2. In CloudFormation, review deploy/ec2.yaml, select the VPC and subnet and acknowledge IAM creation. Inspect the change set before launching. Record the InstanceId output. Wait for SSM registration and verify `sudo cloud-init status --wait` and `sudo docker compose version`. See /var/log/cloud-init-output.log if bootstrap failed.
3. In a Session Manager shell, use a trusted administrator account. Replace the example SHA with the full tested commit. Use an absolute location on the host and protect the credentials there.

```bash
sudo -i
git clone --branch dev https://github.com/prasanakumarnarendran-art/enterprise-it-support-agent.git /opt/it-support
cd /opt/it-support
git checkout --detach FULL_TESTED_COMMIT_SHA
python3 deploy/init_secrets.py
bash deploy/release.sh
```

For private images, authenticate Docker to ghcr.io with a read-only package credential using password-stdin before running release.sh. Never paste tokens into the repository. Alternatively build from the reviewed source with `docker compose up -d --build --wait --wait-timeout 180` and run `python3 deploy/smoke.py`. Keep using the same deployment method and directory on subsequent releases.

4. From an authorized workstation with the AWS CLI and Session Manager plugin, [forward the local port](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html) to the instance, replacing INSTANCE_ID.

```bash
aws ssm start-session --target INSTANCE_ID --document-name AWS-StartPortForwardingSession --parameters '{"portNumber":["8080"],"localPortNumber":["18080"]}'
```

Visit http://127.0.0.1:18080 while the tunnel is open. This pilot does not expose an internet-facing application.

## Backups and rollback

Before upgrades, take a PostgreSQL dump and consistent backups of both SQLite volumes, the secret files and root .env. Store backups encrypted outside the instance and test restoration on a separate host. The template deletes the root disk on instance termination, including local volumes. Do not terminate or replace the instance until backups are verified.

Record the previous commit and image digests. For a compatible rollback, check out that commit in the same directory and rerun release.sh. If schemas changed, follow a tested migration rollback or restore in an isolated environment first. Confirm health and sign in again.

Before wider use, add managed secrets, TLS and authenticated ingress, rate limits, registration controls, shared session storage and durable managed database backups. Validate real model access and external telemetry separately.
