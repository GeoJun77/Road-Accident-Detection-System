# Deploying on Azure for Students

One Ubuntu VM runs the whole stack with Docker Compose: PostGIS, the FastAPI API, the Next.js
front end and Caddy, which serves HTTPS with a free Let's Encrypt certificate. Only ports 22, 80 and
443 are open; the database and the API are reachable only inside Docker.

```
browser ──https──▶ Caddy :443 ──▶ web (Next.js :3000) ──/api/*──▶ api (FastAPI :8000) ──▶ db (PostGIS)
```

Live at https://roadsafety-rtu.austriaeast.cloudapp.azure.com (Austria East, Standard_B2als_v2).

Cost: a Standard_B2als_v2 VM (2 vCPU AMD x64, 4 GB) is paid from the $100 student credit, about
$32 a month in Austria East (check the price the portal shows). Stopping the VM ("Stop", which deallocates it) stops the
compute charge; the disk keeps costing a little.

## 1. On your machine: SSH key and files to upload

```bash
ssh-keygen -t ed25519 -f ~/.ssh/azure_rtu          # keep ~/.ssh/azure_rtu private, never share it
cat ~/.ssh/azure_rtu.pub                           # the PUBLIC key, pasted into Azure in step 2

cd ~/projects/road-accident-detection
./deploy/export_db.sh                              # -> deploy/dump/roadsafety.dump (local db running)
cp data/processed/severity_model.joblib data/processed/severity_calibration.joblib models/
git archive --format=tar.gz -o /tmp/roadsafety.tgz HEAD    # the committed code only
```

## 2. Azure portal: create the VM

portal.azure.com → **Virtual machines** → **Create** → **Azure virtual machine**

| Setting | Value |
|---|---|
| Subscription | Azure for Students |
| Resource group | Create new: `roadsafety-rg` |
| Virtual machine name | `roadsafety-vm` |
| Region | one the student policy allows (see below); we use **Austria East** |
| Availability options | No infrastructure redundancy required |
| Security type | Standard |
| Image | **Ubuntu Server 24.04 LTS - x64 Gen2** |
| Size | **Standard_B2als_v2** (2 vCPU, 4 GiB); Standard_B2ls_v2 or B2s also fit. Avoid `p` sizes (ARM) and 1 GiB sizes |
| Authentication type | SSH public key |
| Username | `azureuser` |
| SSH public key source | Use existing public key → paste the `.pub` line |
| Public inbound ports | Allow selected ports: **SSH (22), HTTP (80), HTTPS (443)** |
| Disks → OS disk type | Standard SSD (default size 30 GiB is enough) |

**Review + create** → **Create**.

Azure for Students only allows a few regions (`RequestDisallowedByAzure` otherwise). List them in
Cloud Shell (Bash, no storage account needed):

```bash
az policy assignment list --disable-scope-strict-match --query "[].parameters.listOfAllowedLocations.value" -o tsv
```

In December 2026 this gave norwayeast, spaincentral, francecentral, austriaeast, italynorth.
Not every size exists in every region: B2als_v2 was missing in France Central.

Then give the VM a stable name (needed for HTTPS): open the VM → **Overview** → click the **Public
IP address** → **Configuration** → **DNS name label**: e.g. `roadsafety-rtu` → **Save**. The site
address becomes `roadsafety-rtu.austriaeast.cloudapp.azure.com`. In the same page set the IP
**Assignment** to **Static** so it does not change when the VM is stopped.

Budget alert: **Cost Management** → **Budgets** → **Add**: monthly, $40, email alert at 80%.

## 3. Upload the files

```bash
VM=azureuser@roadsafety-rtu.austriaeast.cloudapp.azure.com
scp -i ~/.ssh/azure_rtu /tmp/roadsafety.tgz $VM:~
ssh -i ~/.ssh/azure_rtu $VM 'mkdir -p app/deploy/dump app/models && tar -xzf roadsafety.tgz -C app'
scp -i ~/.ssh/azure_rtu deploy/dump/roadsafety.dump $VM:~/app/deploy/dump/
scp -i ~/.ssh/azure_rtu models/severity_model.joblib models/severity_calibration.joblib $VM:~/app/models/
```

## 4. On the VM: Docker, configuration, start

```bash
ssh -i ~/.ssh/azure_rtu azureuser@roadsafety-rtu.austriaeast.cloudapp.azure.com

# Docker from the Ubuntu repositories
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 docker-buildx
sudo usermod -aG docker $USER && newgrp docker

# 2 GB of swap: the Next.js build needs it on a 4 GB machine
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

cd ~/app
cp deploy/.env.prod.example .env
sed -i "s|^SITE_ADDRESS=.*|SITE_ADDRESS=roadsafety-rtu.austriaeast.cloudapp.azure.com|" .env
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" .env

docker compose -f docker-compose.prod.yml up -d --build db      # database first
./deploy/restore_db.sh                                          # expect 1,251,627 collisions
docker compose -f docker-compose.prod.yml up -d --build         # api, web, caddy (build: ~5-10 min)
docker compose -f docker-compose.prod.yml ps
```

Open `https://roadsafety-rtu.austriaeast.cloudapp.azure.com`. The first visit can take a few seconds
while Caddy obtains the certificate.

## Everyday commands (on the VM, in ~/app)

| What | Command |
|---|---|
| Status | `docker compose -f docker-compose.prod.yml ps` |
| Logs | `docker compose -f docker-compose.prod.yml logs -f --tail 50 api` (or `web`, `caddy`) |
| Restart | `docker compose -f docker-compose.prod.yml restart` |
| Deploy new code | on your machine, after a commit: `./deploy/update.sh` (keeps the database and models) |
| API health | `curl -s https://<site>/api/health` |

The containers restart on their own after a VM reboot (`restart: unless-stopped`).

## Troubleshooting

- **Site unreachable**: check that ports 80/443 are in the VM's **Networking** → inbound rules.
- **Certificate error**: `SITE_ADDRESS` in `.env` must be exactly the DNS name; see `logs caddy`.
- **"model": false in /api/health**: the `.joblib` files are missing from `~/app/models`.
- **Build killed (out of memory)**: check that swap is on (`free -h`).
