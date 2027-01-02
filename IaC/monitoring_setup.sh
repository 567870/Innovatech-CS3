#!/bin/bash
set -e

# 1GB Swap to prevent OOM on t3.micro
fallocate -l 1G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' | tee -a /etc/fstab

dnf update -y
dnf install -y wget tar unzip

# 1. Grafana Loki & Promtail
cd /tmp
wget -q https://github.com/grafana/loki/releases/download/v2.9.4/loki-linux-amd64.zip
wget -q https://github.com/grafana/loki/releases/download/v2.9.4/promtail-linux-amd64.zip
unzip -o loki-linux-amd64.zip && unzip -o promtail-linux-amd64.zip
mv loki-linux-amd64 /usr/local/bin/loki
mv promtail-linux-amd64 /usr/local/bin/promtail
chmod +x /usr/local/bin/loki /usr/local/bin/promtail

mkdir -p /etc/loki /var/lib/loki /var/lib/loki/compactor
cat << 'EOF' > /etc/loki/loki-config.yaml
auth_enabled: false
server:
  http_listen_port: 3100
common:
  instance_addr: 127.0.0.1
  path_prefix: /var/lib/loki
  storage:
    filesystem:
      chunks_directory: /var/lib/loki/chunks
      rules_directory: /var/lib/loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory
schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v12
      index:
        prefix: index_
        period: 24h
compactor:
  working_directory: /var/lib/loki/compactor
  compaction_interval: 10m
  retention_enabled: true
  retention_delete_delay: 2h
  retention_delete_worker_count: 150
  delete_request_store: filesystem
limits_config:
  retention_period: 720h
EOF

cat << 'EOF' > /etc/systemd/system/loki.service
[Unit]
Description=Grafana Loki
After=network-online.target
[Service]
Type=simple
ExecStart=/usr/local/bin/loki -config.file=/etc/loki/loki-config.yaml
Restart=always
[Install]
WantedBy=multi-user.target
EOF

# 2. Node Exporter
useradd --no-create-home --shell /bin/false node_exporter || true
wget -q https://github.com/prometheus/node_exporter/releases/download/v1.7.0/node_exporter-1.7.0.linux-amd64.tar.gz
tar xzf node_exporter-1.7.0.linux-amd64.tar.gz
cp node_exporter-1.7.0.linux-amd64/node_exporter /usr/local/bin/
chown node_exporter:node_exporter /usr/local/bin/node_exporter

cat << 'EOF' > /etc/systemd/system/node_exporter.service
[Unit]
Description=Node Exporter
After=network-online.target
[Service]
User=node_exporter
ExecStart=/usr/local/bin/node_exporter
Restart=always
[Install]
WantedBy=multi-user.target
EOF

# 3. Prometheus (Auto-discovers k3s nodes by tag Component=k3s)
useradd --no-create-home --shell /bin/false prometheus || true
mkdir -p /etc/prometheus /var/lib/prometheus
wget -q https://github.com/prometheus/prometheus/releases/download/v2.50.1/prometheus-2.50.1.linux-amd64.tar.gz
tar xzf prometheus-2.50.1.linux-amd64.tar.gz
cp prometheus-2.50.1.linux-amd64/prometheus prometheus-2.50.1.linux-amd64/promtool /usr/local/bin/

cat << 'EOF' > /etc/prometheus/alert_rules.yml
groups:
  - name: CS3PlatformAlerts
    rules:
      - alert: K3sNodeDown
        expr: up{job="k3s-nodes"} == 0
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "k3s cluster node is unreachable"
      - alert: K3sClusterNodesMissing
        expr: count(up{job="k3s-nodes"} == 1) < 3
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "Fewer than 3 k3s nodes are running/reporting metrics"
      - alert: HRPortalAPIDown
        expr: up{job="hr-api"} == 0 or absent(up{job="hr-api"})
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "HR Portal API metrics target is unreachable"
      - alert: HighNodeCPU
        expr: 100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100) > 80
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "Node CPU exceeded 80%"
      - alert: HighAPILatencyP95
        expr: histogram_quantile(0.95, sum(rate(hr_api_request_duration_seconds_bucket[2m])) by (le)) > 0.5
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "HR Portal API p95 latency exceeded 500ms SLA"
      - alert: HighAPIErrorRate
        expr: (sum(rate(hr_api_requests_total{status=~"5.."}[2m])) / clamp_min(sum(rate(hr_api_requests_total[2m])), 1)) > 0.01
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "HR Portal API 5xx error rate exceeded 1%"
EOF

cat << 'EOF' > /etc/prometheus/prometheus.yml
global:
  scrape_interval: 5s
  evaluation_interval: 5s
rule_files:
  - /etc/prometheus/alert_rules.yml
scrape_configs:
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]
  - job_name: "monitoring-node"
    static_configs:
      - targets: ["localhost:9100"]
  - job_name: "k3s-nodes"
    ec2_sd_configs:
      - region: eu-central-1
        port: 9100
        filters:
          - name: tag:Component
            values: ["k3s"]
    relabel_configs:
      - source_labels: [__meta_ec2_instance_state]
        regex: running
        action: keep
      - source_labels: [__meta_ec2_private_ip]
        target_label: __address__
        replacement: '${1}:9100'
  - job_name: "hr-api"
    metrics_path: /metrics
    static_configs:
      - targets: ["k3s.innovatech.internal:30081"]
EOF

chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus

cat << 'EOF' > /etc/systemd/system/prometheus.service
[Unit]
Description=Prometheus
After=network-online.target
[Service]
User=prometheus
ExecStart=/usr/local/bin/prometheus --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/var/lib/prometheus/
Restart=always
[Install]
WantedBy=multi-user.target
EOF

# 4. Grafana
cat << 'EOF' > /etc/yum.repos.d/grafana.repo
[grafana]
name=grafana
baseurl=https://rpm.grafana.com
repo_gpgcheck=1
enabled=1
gpgcheck=1
gpgkey=https://rpm.grafana.com/gpg.key
sslverify=1
sslcacert=/etc/pki/tls/certs/ca-bundle.crt
EOF

dnf install -y grafana
mkdir -p /etc/grafana/provisioning/datasources
cat << 'EOF' > /etc/grafana/provisioning/datasources/datasources.yaml
apiVersion: 1
datasources:
  - name: Prometheus
    uid: prometheus
    type: prometheus
    access: proxy
    url: http://localhost:9090
    isDefault: true
  - name: Loki
    uid: loki
    type: loki
    access: proxy
    url: http://localhost:3100
EOF

mkdir -p /etc/grafana/provisioning/dashboards /var/lib/grafana/dashboards
cat << 'EOF' > /etc/grafana/provisioning/dashboards/dashboards.yaml
apiVersion: 1
providers:
  - name: InnovatechCS3
    orgId: 1
    folder: ""
    type: file
    disableDeletion: false
    editable: true
    options:
      path: /var/lib/grafana/dashboards
EOF

chown -R grafana:grafana /etc/grafana/provisioning /var/lib/grafana/dashboards

systemctl daemon-reload
systemctl enable --now loki node_exporter prometheus grafana-server