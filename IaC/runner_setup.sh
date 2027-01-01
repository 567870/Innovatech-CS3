#!/bin/bash
set -euo pipefail

exec > >(tee -a /var/log/runner-bootstrap.log) 2>&1
echo "[$(date -u)] Starting Innovatech CS3 Self-Hosted Runner bootstrap..."

# 1GB Swap to prevent OOM on t3.micro during Terraform/Docker builds
fallocate -l 1G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' | tee -a /etc/fstab

GH_OWNER="567870"
GH_REPO="Innovatech-CS3"
AWS_REGION="eu-central-1"
SSM_PAT_PARAM="/innovatech/cs3/github_runner_pat"
TERRAFORM_VERSION="1.16.4"
RUNNER_DIR="/opt/actions-runner"
RUNNER_USER="ec2-user"

# 1. Wait for NAT Gateway / outbound HTTPS readiness
for i in $(seq 1 12); do
  if curl -fsSL --max-time 5 https://api.github.com/zen >/dev/null 2>&1; then
    break
  fi
  echo "Waiting for outbound NAT connectivity ($i/12)..."
  sleep 5
done

# 2. Install base CI/CD and runtime dependencies (libicu required by .NET runner)
dnf install -y git python3-pip docker jq unzip tar libicu
systemctl enable --now docker
usermod -aG docker "${RUNNER_USER}"

# 3. Install Python dependencies globally (available to ec2-user and ssm-user)
pip3 install --no-cache-dir boto3 pymysql cryptography

# 4. Install Terraform (pinned to v1.16.4) and kubectl
curl -fsSL "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_amd64.zip" -o /tmp/terraform.zip
unzip -o /tmp/terraform.zip -d /usr/local/bin
rm -f /tmp/terraform.zip

KUBECTL_VER=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
curl -fsSL "https://dl.k8s.io/release/${KUBECTL_VER}/bin/linux/amd64/kubectl" -o /tmp/kubectl
install -o root -g root -m 0755 /tmp/kubectl /usr/local/bin/kubectl
rm -f /tmp/kubectl

# 5. Fetch Fine-Grained PAT from SSM and exchange for a 1-hour registration token
GH_PAT=$(aws ssm get-parameter --region "${AWS_REGION}" --name "${SSM_PAT_PARAM}" --with-decryption --query "Parameter.Value" --output text)

REG_TOKEN=$(curl -fsSL -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer ${GH_PAT}" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/runners/registration-token" | jq -r '.token')

if [ -z "${REG_TOKEN}" ] || [ "${REG_TOKEN}" = "null" ]; then
  echo "ERROR: Failed to obtain registration token. Verify PAT has Administration: Read and write."
  exit 1
fi

# 6. Download and extract latest Linux x64 GitHub Actions Runner
RUNNER_URL=$(curl -fsSL -H "Authorization: Bearer ${GH_PAT}" https://api.github.com/repos/actions/runner/releases/latest \
  | jq -r '.assets[] | select(.name | test("actions-runner-linux-x64-[0-9.]+\\.tar\\.gz$")) | .browser_download_url' | head -n 1)

if [ -z "${RUNNER_URL}" ] || [ "${RUNNER_URL}" = "null" ]; then
  RUNNER_URL="https://github.com/actions/runner/releases/download/v2.338.2/actions-runner-linux-x64-2.338.2.tar.gz"
fi

mkdir -p "${RUNNER_DIR}"
curl -fsSL "${RUNNER_URL}" -o /tmp/actions-runner.tar.gz
tar xzf /tmp/actions-runner.tar.gz -C "${RUNNER_DIR}"
rm -f /tmp/actions-runner.tar.gz
chown -R "${RUNNER_USER}:${RUNNER_USER}" "${RUNNER_DIR}"

# 7. Register unattended (--replace overwrites stale entries after destroy/apply)
su - "${RUNNER_USER}" -c "cd ${RUNNER_DIR} && ./config.sh --url https://github.com/${GH_OWNER}/${GH_REPO} --token '${REG_TOKEN}' --name 'innovatech-private-runner' --labels 'self-hosted,linux,x64,aws-private' --unattended --replace"

# 8. Install and start persistent systemd service
cd "${RUNNER_DIR}"
./svc.sh install "${RUNNER_USER}"
./svc.sh start

unset GH_PAT REG_TOKEN
echo "[$(date -u)] Runner bootstrap complete."
