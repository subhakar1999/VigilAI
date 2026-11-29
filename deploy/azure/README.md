# Deploy VigilAI on Azure: Central India

This configuration creates **one Ubuntu 24.04 x86-64 VM** for the existing Linux production Docker stack. It keeps the dashboard, API, PostgreSQL, worker and restricted egress together. Local Windows evaluation remains unchanged. Vercel is optional and is not used in this deployment.

This is a single-host deployment suitable for a trial and a small initial deployment after release checks. It is not high availability. Terraform creates infrastructure and installs Docker; you separately deploy a reviewed application release and create its private credentials.

## Cost and trial limits

The default `Standard_D2s_v5` has 2 vCPUs and 8 GiB RAM. It provides room for the containers and image builds; benchmark before serving customers. **This VM is not a free-tier size.** The 128-GiB Standard SSD OS disk, Standard public IPv4, outbound bandwidth and any backups also have their own charges. No LLM/GPU is installed or included.

Check your actual remaining credit, expiry, allowed regions and quota in the Azure portal before applying. The standard Azure free account offers USD 200 equivalent credit for 30 days; your account's offer and remaining balance are authoritative. Do not remove its spending limit merely to make a deployment succeed. Credit exhaustion/expiry can interrupt service. See [Microsoft's trial and spending-limit guidance](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/spending-limit).

Use the [Azure pricing calculator](https://azure.microsoft.com/en-us/pricing/calculator/) for **Central India**, your selected VM, disk, public IP and estimated traffic. Set a subscription budget and email alerts in Cost Management before deployment; a budget alert does **not** cap spending or stop the VM. See [Microsoft's budget guidance](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets).

The small free-eligible VMs are not the sizing baseline for this stack. Region capacity and trial restrictions can prevent even the documented default from being allocated. Changing region is a new deployment; do not change an existing production VM's region casually.

## What Terraform creates

- A dedicated resource group, VNet, subnet and network interface.
- A static Standard IPv4 with an Azure DNS label, so a purchased domain is optional.
- A network security group: public TCP 80/443, SSH only from your explicitly supplied IPv4 `/32` addresses, and a deny rule for all other inbound traffic.
- An Ubuntu VM with SSH key authentication, Secure Boot, vTPM, managed boot diagnostics and a 128-GiB persistent OS disk. Azure managed disks have platform encryption at rest; this configuration does not add a customer-managed encryption key.
- Cloud-init installs Git, Python and Docker Engine/Compose from Docker's official apt repository, then prepares `/srv/VigilAI`. It does not clone code, generate app secrets, or start VigilAI.

Only Caddy publishes application ports. PostgreSQL, API, Next.js, worker and egress proxy remain on the production Compose networks. The Azure host has outbound access for installation/updates; application egress restrictions remain in [the production stack](../production/compose.yml). An administrator with Docker access effectively has root access.

## 1. Prepare your workstation and account

Use PowerShell on Windows with [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-windows), [Terraform](https://developer.hashicorp.com/terraform/install) 1.7+ and OpenSSH Client installed. No Azure service principal/client secret is needed for this interactive workflow.

From your local repository root:

```powershell
az login
az account list --query "[].{Name:name,Id:id,State:state}" --output table
$subscriptionId = "YOUR-SUBSCRIPTION-UUID"
az account set --subscription $subscriptionId
az account show --query "{Name:name,Id:id,State:state}" --output table

# Explicitly register only the resource providers this deployment uses.
az provider register --namespace Microsoft.Compute --wait
az provider register --namespace Microsoft.Network --wait

# Check quota, capacity restrictions, and the image before planning.
az vm list-usage --location centralindia --output table
az vm list-skus --location centralindia --resource-type virtualMachines --all --query "[?name=='Standard_D2s_v5'].{Name:name,Restrictions:restrictions}" --output json
az vm image show --location centralindia --urn Canonical:ubuntu-24_04-lts:server:latest --query "{Version:name,Architecture:architecture}" --output json
```

Check each command succeeds before continuing. You need permission to register these providers and create resources, for example Contributor on this subscription. An empty SKU result, a subscription restriction or insufficient regional/family vCPU quota must be resolved first. Do not interpret an empty restrictions array as a guarantee of live capacity. If registration is denied, have your subscription administrator register these two providers; Terraform intentionally does not register unrelated providers.

Create a dedicated RSA key **only if that path does not already contain a key**. Choose a passphrase when prompted; keep the private key on your workstation:

```powershell
ssh-keygen -t rsa -b 4096 -f "$env:USERPROFILE\.ssh\vigilai-azure"
```

Obtain your current **public outbound IPv4** from your network administrator or a trusted IP lookup. A LAN address such as `192.168.x.x` will not work. Use that exact address with `/32`. If a VPN or office network changes the outgoing IP, update the Terraform input and apply the reviewed NSG-only change before connecting.

## 2. Configure and review Terraform

```powershell
cd deploy/azure
# First setup only; do not overwrite your existing configuration.
Copy-Item terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars` with your subscription UUID, current administrator public IPv4 `/32`, and a unique DNS label. Keep `location = "centralindia"`. `203.0.113.10` and the UUID in the example are documentation placeholders. The DNS label must be available in Central India. Use a dedicated name/resource group for this deployment.

Supply **only the public key** through an environment variable:

```powershell
$env:TF_VAR_ssh_public_key = (Get-Content "$env:USERPROFILE\.ssh\vigilai-azure.pub" -Raw).Trim()
terraform init
terraform fmt -check -recursive
terraform validate
terraform test
terraform plan -out deploy.tfplan
terraform show deploy.tfplan
```

`terraform test` uses a mocked Azure provider; it creates no Azure resources. Review the real plan separately: it should add **eight resources** in the dedicated group, expose only 22/80/443 with SSH restricted to your addresses, and create no account passwords. Saved plan/state files still contain infrastructure details and must remain private. Check that your intended subscription is selected. Never pass a private SSH key or application passwords into Terraform.

Commit the generated `.terraform.lock.hcl` with the shared code after review. Keep `terraform.tfvars`, `.terraform/`, state and plans out of Git; ignore rules are provided. The initial workflow uses local state: protect it, retain an encrypted backup and allow only one operator to apply at a time. For a team, migrate to a separately provisioned Azure Blob backend with Entra authentication and state locking before concurrent operations; do not put storage access keys in backend configuration. See [the AzureRM backend documentation](https://developer.hashicorp.com/terraform/language/backend/azurerm).

Terraform validation and a plan cannot prove quota, live allocation, cloud-init success, DNS or application behavior. No deployment in your subscription has been performed by preparing these files.

## 3. Create the host

After reviewing costs and the saved plan:

```powershell
terraform apply deploy.tfplan
$sshTarget = terraform output -raw ssh_target
$appDomain = terraform output -raw public_fqdn
$resourceGroup = terraform output -raw resource_group_name
$vmName = terraform output -raw vm_name
terraform output
```

Azure provides the `public_fqdn` DNS name, typically ending in `.centralindia.cloudapp.azure.com`. Use the exact output rather than constructing it. It can be used as the Caddy domain. For a custom domain, point its A record to `terraform output -raw public_ip` and use your custom hostname consistently instead. DNS updates and certificate issuance take time.

Before accepting a new SSH host key, retrieve its fingerprint through Azure's authenticated control plane and compare it with SSH's prompt:

```powershell
az vm run-command invoke --resource-group $resourceGroup --name $vmName --command-id RunShellScript --scripts "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub" --query "value[].message" --output tsv
ssh -i "$env:USERPROFILE\.ssh\vigilai-azure" $sshTarget
```

Run the following **inside the Linux SSH session**:

```bash
sudo cloud-init status --wait --long
sudo test -f /var/lib/vigilai-bootstrap-complete
docker version
docker compose version
python3 --version
df -h /
```

All checks must succeed. Cloud-init can take several minutes after Terraform finishes. If Docker permission is denied, confirm cloud-init completed, disconnect, and reconnect so the new Docker group membership takes effect. For bootstrap errors, inspect `sudo tail -n 100 /var/log/cloud-init-output.log`; resolve the underlying package/network error before rerunning `sudo bash /usr/local/sbin/vigilai-bootstrap`. Do not continue deploying an incompletely prepared host.

## 4. Deploy the application on Linux

First commit/review the application and Azure files and make that release available in GitHub. **Uncommitted workstation files do not reach this VM.** Use your normal Git authentication for a private repository; do not embed access tokens in clone URLs, Terraform inputs or cloud-init.

In the Linux SSH session:

```bash
git clone https://github.com/subhakar1999/VigilAI.git /srv/VigilAI
cd /srv/VigilAI
git checkout YOUR_REVIEWED_COMMIT
test -f deploy/production/compose.yml
test -f scripts/production.py
git status --short
git rev-parse HEAD
```

Replace the domain below with the exact Azure `public_fqdn` output (or your configured custom domain). Replace the email and agent hostname with real values. Production agents must be reachable at **public HTTPS port 443**, globally and tenant approved, and implement the supported request/trace contract. Localhost fixtures and Ollama examples on ports 9000/9100 remain local evaluation tools; do not expose those test services on the internet.

```bash
python3 scripts/production.py init \
  --domain YOUR-AZURE-FQDN \
  --email YOUR-OPERATIONS-EMAIL \
  --agent-hosts YOUR-AUTHORIZED-AGENT-HOSTNAME \
  --release "$(git rev-parse HEAD)"

python3 scripts/production.py build
python3 scripts/production.py migrate

# Prompts for a private owner password (14–256 characters).
python3 scripts/production.py admin create-tenant \
  --tenant acme --name 'Acme' --username YOUR-OWNER-EMAIL \
  --agent-hosts YOUR-AUTHORIZED-AGENT-HOSTNAME \
  --worker-token-file /bootstrap/worker-token

python3 scripts/production.py check
python3 scripts/production.py up
python3 scripts/production.py smoke --username YOUR-OWNER-EMAIL
```

Run each command successfully before continuing. `init` runs once and refuses to overwrite existing settings. Secrets are generated under the private `.production/` directory on the VM; no shared evaluation username/password is used. Caddy obtains HTTPS certificates when DNS points to the VM and ports 80/443 are reachable. Open the `application_url` Terraform output, sign in with the owner account and register your authorized endpoint. No AI model is needed to run VigilAI itself.

If you do not have a compatible public agent yet, the inventory/dashboard can be deployed, but production dynamic tests need such a target. Do not use an unrelated third-party host merely to populate the allowlist.

## 5. Verify before opening to users

Follow the full [production release checks and operations guide](../../PRODUCTION.md#release-verification), including two tenants/roles, a completed assessment with evidence, egress denial, backup/restore, resource pressure and rollback. The smoke command validates the real TLS chain; never bypass certificate validation to make it pass.

From Windows, the public web interface should respond while internal service ports stay closed:

```powershell
curl.exe -I "https://$appDomain"
Test-NetConnection $appDomain -Port 443
Test-NetConnection $appDomain -Port 8000
Test-NetConnection $appDomain -Port 5432
Test-NetConnection $appDomain -Port 3000
```

The last three TCP checks should fail. Also verify SSH is denied from an address outside your approved `/32` entries. Monitor TLS renewal, uptime, disk usage, container health/restarts, assessment queue failures and backup age. External monitoring, alert routing and an off-host backup destination are **not provisioned** by this Terraform configuration. Schedule security updates/reboots and review image/dependency updates in a maintenance window.

All Docker volumes and app secrets currently live on the VM's persistent OS disk. Azure disk encryption and local dumps do not replace an encrypted off-host backup. Before customer use, schedule `python3 scripts/production.py backup`, securely copy dumps **and** the protected production settings/secrets off-host, and rehearse recovery on another host. Never share a raw `.production` archive publicly. See [backup/recovery instructions](../../PRODUCTION.md#backups-restore-and-recovery).

## 6. Start, stop, and avoid unnecessary charges

For an already initialized deployment, on Linux:

```bash
cd /srv/VigilAI
python3 scripts/production.py status
python3 scripts/production.py start
python3 scripts/production.py stop
```

From the local Windows repository root, start an already-running Azure host's configured app over SSH:

```powershell
.\Start-Production.cmd -Server $sshTarget -RepositoryPath /srv/VigilAI -IdentityFile "$env:USERPROFILE\.ssh\vigilai-azure"
```

These commands operate the app; they do not allocate/deallocate the Azure VM. Stopping Docker alone does **not** stop VM compute charges. To pause a trial, stop the app cleanly first, then use Azure CLI from your workstation:

```powershell
az vm deallocate --resource-group $resourceGroup --name $vmName
# Later:
az vm start --resource-group $resourceGroup --name $vmName
```

Deallocation stops VM compute billing, but disks, the reserved Standard public IP and other retained resources can still incur charges. If services were stopped explicitly, SSH in and run `production.py start` after the VM resumes. Extra tenant workers have their separate startup commands. See [Azure VM states and billing](https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing).

To permanently remove this trial, first export/rehearse your off-host backups. From local `deploy/azure`, with the same state and input values:

```powershell
terraform plan -destroy -out destroy.tfplan
terraform show destroy.tfplan
# Only after reviewing removal and confirming the required data is backed up:
terraform apply destroy.tfplan
```

**Destroying/replacing this VM deletes its OS disk, database volumes, local backups and app secrets.** A plan that replaces the VM (for example, changing cloud-init/image inputs) is a data migration event, not a routine app update. Use the reviewed application update commands in `PRODUCTION.md` for code releases. Do not apply a replacement plan without a tested recovery/migration path. Never manually delete the resource group or lose the Terraform state while resources remain allocated; review Azure Cost Management afterward for any separately created resources.

## Verification scope

The checked-in native Terraform tests cover key-only access, Secure Boot/vTPM, inbound port restrictions, administrator `/32` sources, static IP/disk settings, and rejection of broad SSH ranges, private-key input and undersized VMs. CI runs provider/schema validation, these mocked plans, and cloud-init YAML/Bash syntax checks without Azure credentials. These checks do not create a VM or test the Azure control plane. Actual subscription allocation, bootstrap, public certificates and end-to-end behavior must be verified after applying your reviewed plan.

References: [Azure Linux VM Terraform guidance](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/quick-create-terraform), [Azure public IP DNS labels](https://learn.microsoft.com/en-us/azure/virtual-network/ip-services/public-ip-addresses), [Ubuntu image reference](https://ubuntu.com/azure/docs/azure-how-to/instances/find-ubuntu-images/), [Docker installation](https://docs.docker.com/engine/install/ubuntu/).
