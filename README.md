# Self-Healing GitOps Platform with Automated Canary Rollbacks

An end-to-end, production-grade **DevSecOps & Progressive Delivery** platform built on Kubernetes (`kind`), **Helm**, **ArgoCD**, **Argo Rollouts**, **Prometheus**, and **GitHub Actions**.  
When a faulty release introduces HTTP 5xx errors, Prometheus metrics trigger an automated Argo Rollouts `AnalysisRun` failure that aborts the canary rollout and restores the healthy baseline version with **zero human intervention**—tuned to run reliably inside an **8 GB RAM** workstation.

---

## Architecture

```text
+------------------+       push / PR       +-----------------------------------------------+
|                  | --------------------> |               GitHub Actions CI               |
|  GitHub Repo     |                       |  1. helm lint & helm template validation      |
|  (Dainik78)      |                       |  2. Docker Buildx (non-root python:3.12-slim) |
|                  | <-------------------- |  3. Trivy CVE Scan (block fixable CRITICAL)   |
+--------+---------+   image + tags        |  4. Push to ghcr.io/dainik78/order-api        |
         |                                 +-----------------------------------------------+
         | GitOps Poll / Webhook
         v
+------------------+    sync (prune +      +-----------------------------------------------+
|     ArgoCD       |      selfHeal)        |           Kubernetes (kind: devops-stack)     |
|  (argocd ns)     | --------------------> |                                               |
+------------------+                       |  +-----------------------------------------+  |
                                           |  |       Argo Rollouts (demo-app ns)       |  |
                                           |  |  v1 Stable RS <---> v2 Canary RS (50%)  |  |
                                           |  +-------------------+---------------------+  |
                                           |                      |                        |
                                           |         PromQL       | /metrics (10s scrape)  |
                                           |    AnalysisRun       v                        |
                                           |  +-----------------------------------------+  |
                                           |  |   Prometheus (monitoring ns, 256Mi cap) |  |
                                           |  +-----------------------------------------+  |
                                           +-----------------------------------------------+
```

---

## Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Local Cluster** | `kind` (`devops-stack`) | Lightweight multi-namespace Kubernetes control plane on 8 GB RAM |
| **Microservice** | Python 3.12, Flask, Gunicorn | `order-api` exposing `/`, `/health`, `/metrics`, and `BUG_MODE` fault injection |
| **Packaging** | Helm v3 (`charts/order-api`) | Parameterized `Rollout`, `Service`, `AnalysisTemplate`, and env value overrides |
| **GitOps CD** | ArgoCD | Declarative sync from `main` with `automated.prune` and `automated.selfHeal` |
| **Env Promotion** | Kargo (`v1.12.8`) | `Warehouse` -> `Freight` -> `Stage` (`dev` -> `qa` -> `prod`) Git promotion |
| **Progressive Delivery** | Argo Rollouts | Canary traffic shifting (`50%` -> `25s` pause -> `AnalysisRun` gate) |
| **Observability** | Prometheus (`monitoring` ns) | 10s scrape interval evaluating 1-minute HTTP 5xx error ratio via PromQL |
| **DevSecOps CI** | GitHub Actions, Trivy, GHCR | Chart validation, container build, CVE gating, and image publishing |

---

## Repository Structure

```text
self-healing-gitops/
├── .github/
│   └── workflows/
│       └── ci.yml                       # Helm lint, Docker build, Trivy scan, GHCR push
├── app/
│   ├── Dockerfile                       # Non-root appuser, Gunicorn 1 worker / 4 threads
│   ├── main.py                          # Flask API with /metrics Counter & BUG_MODE
│   └── requirements.txt                 # Flask + Gunicorn dependencies
├── argocd/
│   ├── application.yaml                 # Single-env ArgoCD Application (demo-app)
│   └── applications-multi-env.yaml      # Multi-env ArgoCD Apps (demo-dev, demo-qa, demo-prod)
├── charts/
│   └── order-api/
│       ├── Chart.yaml                   # Helm chart metadata
│       ├── values.yaml                  # Local kind defaults (order-api:v1)
│       ├── values-dev.yaml              # Dev override (1 replica, 15% error limit)
│       ├── values-qa.yaml               # QA override (1 replica, 10% error limit)
│       ├── values-staging.yaml          # Staging override (1 replica, 10% error limit)
│       ├── values-prod.yaml             # Production override (2 replicas, 5% error limit)
│       └── templates/
│           ├── analysis-template.yaml   # Prometheus PromQL AnalysisTemplate
│           ├── rollout.yaml             # Argo Rollout (50% canary + analysis step)
│           └── service.yaml             # ClusterIP Service on port 80 -> 8080
├── kargo/
│   └── pipeline.yaml                    # Kargo Project, Warehouse, and dev/qa/prod Stages
├── .gitignore
└── README.md
```

---

## Verified Self-Healing Canary Rollback Demo

During live cluster testing in `devops-stack` (`demo-app` namespace):

1. **Healthy Baseline (`v1`):** Deployed `order-api` with `BUG_MODE="false"` (`ReplicaSet order-api-8589d6d479`, `2/2 Running`).
2. **Sustained Traffic:** Streamed continuous requests (`GET /` every `0.5s`) using an in-cluster `traffic-gen` pod.
3. **Faulty Canary (`v2`):** Upgraded to `BUG_MODE="true"` (`ReplicaSet order-api-8f9b7c944`), shifting 50% weight to the canary and pausing `25s`.
4. **Prometheus Detection:** `AnalysisTemplate` (`order-api-error-rate`) queried `http://prometheus-server.monitoring.svc.cluster.local` every `10s` (`count: 3`, `failureLimit: 1`, `successCondition: result[0] < 0.05`) and recorded:
   - `15:01:04Z`: **28.9%** (`0.2889`) HTTP 5xx error rate
   - `15:01:14Z`: **29.3%** (`0.2933`) HTTP 5xx error rate
5. **Automated Recovery:** Exceeding the 5% threshold twice (`failed (2) > failureLimit (1)`) caused Argo Rollouts to emit `AnalysisRunFailed` and `RolloutAborted`, automatically scaling `v1` (`8589d6d479`) back from `1` to `2` pods and scaling broken `v2` (`8f9b7c944`) down from `1` to `0` pods with zero manual intervention.

### Screenshots (Live Cluster Verification)

**ArgoCD GitOps Sync & Resource Tree (`order-api` Healthy & Synced to `main`):**

![ArgoCD GitOps Sync Tree](docs/images/argocd-sync-tree.jpg)

**Control Plane (`argocd`, `argo-rollouts`, `monitoring`) & Helm Validation:**

![Control Plane and Helm Lint](docs/images/cluster-stack.png)

**Automated Canary Rollback Proof (`demo-app`):**

![Canary Rollback Proof](docs/images/canary-rollback-proof.png)

**Prometheus `/metrics` Endpoint (`order-api`):**

![Order API Prometheus Metrics](docs/images/metrics-endpoint.png)

**Kargo Multi-Environment Project & Warehouse (`order-api`):**

![Kargo Projects Overview](docs/images/kargo-projects.png)

**Kargo `dev` Stage Promotion (`step-4` `git-push` Auth Diagnosis):**

![Kargo Promotion Step-4 Error](docs/images/kargo-promotion-step4-error.png)

**Kargo `dev` & `qa` Stage Promotions Succeeded (All 5 Steps Green):**

![Kargo Dev Promotion Succeeded](docs/images/kargo-dev-promotion-succeeded.png)

![Kargo QA Promotion Succeeded](docs/images/kargo-qa-promotion-succeeded.png)

**Kargo Multi-Environment Pipeline (`dev` -> `qa` -> `prod` Ready & Healthy):**

![Kargo Pipeline Dev QA Prod Healthy](docs/images/kargo-pipeline-dev-qa-prod-healthy.png)

---

## Engineering Challenges & Post-Mortem Fixes

1. **8 GB RAM Pressure on Local Kubernetes**
   - *Issue:* Running full observability and GitOps controllers together exhausted host memory.
   - *Fix:* Removed duplicate `minikube` clusters, disabled Alertmanager, Pushgateway, Node Exporter, Kube State Metrics, and PersistentVolumes in Prometheus, capped Prometheus at `128Mi` request / `256Mi` limit, and scaled Argo Rollouts to `1` replica.
2. **Gunicorn Multi-Worker Split Metrics**
   - *Issue:* Running `--workers 2` split the in-memory `http_requests_total` Prometheus counter across separate OS processes (e.g., 10 requests recorded as 6 on one worker and 4 on the other), skewing scrape results.
   - *Fix:* Switched `app/Dockerfile` to `--workers 1 --threads 4` so a single process owns 100% of in-memory metrics while still handling concurrent requests.
3. **Prometheus 60s Default Scrape Delay**
   - *Issue:* Default `60s` scrape intervals returned empty vectors during fast 25s canary windows.
   - *Fix:* Updated Prometheus via `helm upgrade --reuse-values` to `scrape_interval=10s` and `scrape_timeout=5s`.
4. **Helm & Argo Rollouts Syntax Collisions & File Pitfalls**
   - *Issue:* Argo Rollouts `{{args.app-name}}` placeholders collided with Helm Go templating; Linux case-sensitivity (`Values.yaml` vs `values.yaml`), misplaced manifests outside `templates/`, YAML indentation errors, and an unsaved 0-byte `analysis-template.yaml` caused silent or broken renders.
   - *Fix:* Escaped Argo Rollouts arguments with Go literal backticks (``{{`{{args.app-name}}`}}``), enforced lowercase `values.yaml` inside `charts/order-api/`, and validated every change with `helm lint` and `helm template`.
5. **Canary Analysis False-Pass & No-Op Rollout Traps**
   - *Issue:* An early `v2` test passed with `0` error rate because traffic generation expired before the `25s` pause ended; re-applying identical `v2` values produced a no-op because the pod template hash (`8f9b7c944`) did not change.
   - *Fix:* Always reset to a clean `v1` baseline (`8589d6d479`) and maintain a continuous in-cluster traffic loop throughout the canary and analysis window.

---

## Local Reproduction & GitOps Setup

### 1. Validate the Helm Chart Locally
```bash
helm lint ./charts/order-api
helm template order-api ./charts/order-api -f charts/order-api/values.yaml -f charts/order-api/values-prod.yaml -n demo-app
```

### 2. Deploy Locally on `kind` (`devops-stack`)
```bash
# Deploy healthy v1 baseline
helm upgrade --install order-api ./charts/order-api -n demo-app --create-namespace

# Trigger faulty v2 canary (with sustained traffic running) to observe auto-rollback
helm upgrade order-api ./charts/order-api -n demo-app --set app.version=v2 --set app.bugMode=true
kubectl argo rollouts get rollout order-api -n demo-app --watch
```

### 3. Enable Declarative GitOps with ArgoCD
```bash
kubectl apply -f argocd/application.yaml
kubectl get application order-api -n argocd
```

---

## Multi-Environment Promotion with Kargo (`dev` -> `qa` -> `prod`)

### Why Namespaces Instead of 3 Separate Clusters?
On an **8 GB RAM** workstation running `kind` (`devops-stack`), spinning up 3 separate Kubernetes clusters would exceed available memory. Using isolated namespaces (`demo-dev`, `demo-qa`, `demo-prod`) on a single cluster keeps RAM usage around ~2.2 GiB while exercising the full multi-environment GitOps + Kargo promotion lifecycle with zero extra hardware cost.

### Responsibility Split
1. **Kargo (`Warehouse` & `Stages`):** Watches `ghcr.io/dainik78/order-api` (`imageSelectionStrategy: Digest`, `constraint: latest`), mints immutable `Freight`, and promotes across `dev` -> `qa` -> `prod` by updating `charts/order-api/values-<env>.yaml` in Git and calling `argocd-update`.
2. **Argo CD (`order-api-dev`, `order-api-qa`, `order-api-prod`):** Reconciles each environment's Helm values from `main` into `demo-dev`, `demo-qa`, and `demo-prod` (`kargo.akuity.io/authorized-stage` enabled).
3. **Argo Rollouts + Prometheus:** Executes canary traffic shifting and automatically aborts/rolls back if the environment's `canary.maxErrorRate` (`0.15` in dev, `0.10` in qa, `0.05` in prod) is breached.

### Apply, Inspect & Clean Up (Memory-Safe)
```bash
# 1. Apply multi-env Argo CD Applications and Kargo pipeline
kubectl apply -f argocd/applications-multi-env.yaml
kubectl apply -f kargo/pipeline.yaml

# 2. Add GitHub PAT secret (`github-repo-creds`) in `order-api` namespace so Kargo `git-push` can authenticate
# kubectl create secret generic github-repo-creds -n order-api \
#   --from-literal=repoURL=https://github.com/Dainik78/self-healing-gitops.git \
#   --from-literal=username=Dainik78 \
#   --from-literal=password=<YOUR_GITHUB_PAT>
# kubectl label secret github-repo-creds -n order-api kargo.akuity.io/cred-type=git

# 3. Inspect Kargo Warehouse, Stages, and Argo CD Applications
kubectl get warehouse,stage,freight -n order-api
kubectl get applications -n argocd

# 4. Port-forward Kargo UI (https://localhost:8444)
kubectl port-forward svc/kargo-api -n kargo 8444:443

# 5. Clean up multi-env demo namespaces when conserving RAM
kubectl delete -f argocd/applications-multi-env.yaml
kubectl delete -f kargo/pipeline.yaml
```

### Troubleshooting: `step-4` (`git-push`) Authentication Failure
During initial `dev` stage promotion, `git-clone`, `yaml-update`, and `git-commit` succeeded, while `step-4` (`git-push`) failed with:
```text
error pushing commits to remote: error pushing branch: error executing cmd [/usr/bin/git push origin HEAD:main]: fatal: could not read Username for 'https://github.com': No such device or address
```
**Root Cause & Fix:** Kargo had no Git credentials Secret in the `order-api` namespace for `https://github.com/Dainik78/self-healing-gitops.git`. Creating the `github-repo-creds` Kubernetes Secret in `order-api` with `repoURL`, `username`, and `password` (a GitHub PAT with `repo` scope) and labeling it `kargo.akuity.io/cred-type=git` supplies HTTPS push authentication at runtime without storing any tokens in Git.
