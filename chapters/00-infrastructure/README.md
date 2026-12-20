# Chapter 00 — Infrastructure (AWS par apni VMs)

Is series ke saaray tasks asal machines par perform kiye gaye hain, aik hi laptop par nahi.
Agar aap ke paas **AWS account** hai to aap bhi is folder ke Terraform code se apni VMs
bana kar series ke saaray tasks khud perform kar sakte hain, bilkul waisay jaisay videos mein dikhaya gaya hai.

Har VM ka sirf aik kaam hai, taake aap ko asal production jaisa setup mile:
application alag machine par, database alag, cache alag, monitoring alag.

## Kaun si VMs banengi

| VM | Kaam |
|---|---|
| `app-server` | Application (FastAPI / Uvicorn) sirf isi par chalti hai |
| `database-server` | MongoDB primary |
| `replica-server` | MongoDB secondary + arbiter (replication chapter ke liye) |
| `monitoring-server` | Prometheus + Grafana |
| `stress-testing` | k6 load testing yahin se chalti hai |
| `cache-server` | Redis |
| `kafka-server` | Kafka broker |

Saari VMs `t3.micro` (2 vCPU, 1 GB RAM) hain aur Ubuntu 22.04 chalati hain.
VMs aik doosri se **private IP** par baat karti hain, jaisay asal production mein hota hai.

## Cost warning — pehle ye parhen

- 7 VMs chalti rahen to **bill aap ke AWS account par aayega**. t3.micro chhoti machine hai,
  lekin 7 machines 24 ghantay chalti rahen to mahina mehnga par sakta hai.
- Kaam khatam ho to VMs **stop** kar den (neeche tareeqa hai) ya `terraform destroy` kar den.
  Stopped VM ka compute bill nahi aata, sirf disk (EBS) ka chhota sa bill aata hai.
- Agar aap ka account free tier par hai to pehle check kar len ke t3.micro aur 7 machines
  aap ke free tier mein aati hain ya nahi. Shak ho to kam VMs se shuru karen
  (`terraform.tfvars` mein sirf wohi VMs rakhen jo us chapter ke liye chahiyein).

## Prerequisites

- AWS account
- AWS CLI aur Terraform apni machine par install
- AWS console mein aik EC2 **key pair** banaya hua (usi se SSH hoga), `.pem` file sambhal kar rakhen
- IAM user ki access key (access key ID + secret access key)

## Step 1 — Apni values likhen

```bash
cd chapters/00-infrastructure/terraform
cp .env.example .env
cp terraform.tfvars.example terraform.tfvars
```

Ab `.env` file khol kar apni asal AWS keys likhen:

```bash
nano .env
```

Aur `terraform.tfvars` mein `key_name` ki jagah apne key pair ka naam likhen:

```bash
nano terraform.tfvars
```

> `.env` aur `terraform.tfvars` kabhi Git mein commit na karen. `.gitignore` inhein pehle se rokta hai.

## Step 2 — Credentials load karen

```bash
source .env
```

## Step 3 — Terraform chalao

```bash
terraform init
terraform plan
terraform apply
```

`apply` ke baad Terraform har VM ka public IP, private IP aur role output mein de dega.
Yehi IPs aage ke chapters mein istemal honge: app ko database ka private IP dena hai,
Prometheus ko app ka private IP, waghera.

## Step 4 — VM par SSH

```bash
ssh -i your-key.pem ubuntu@<vm-ka-public-ip>
```

## VMs stop / start karna

`terraform.tfvars` mein jis VM ko band karna hai us ka `state` badal den:

```hcl
state = "stopped"
```

Phir dobara:

```bash
source .env
terraform apply
```

Wapas chalane ke liye `state = "running"` kar ke phir `terraform apply` karen.
Note: stop/start ke baad public IP badal jata hai, private IP wohi rehta hai.

## Sab kuch khatam karna (destroy)

Series khatam ho jaye ya bill rokna ho to:

```bash
source .env
terraform destroy
```

Ye saari 7 VMs delete kar dega. Data bhi chala jayega, is liye pehle soch len.

## Security note

Lab asaan rakhne ke liye security group saari inbound traffic allow karta hai.
Ye sirf seekhne ke liye hai, **production mein kabhi aisa na karen**.
Behtar hai `terraform.tfvars` mein apni IP tak mehdood kar den:

```hcl
allowed_ingress_cidr = "your-public-ip/32"
```

## Is ke baad

VMs tayyar hain to [Chapter 01](../01-simple-signup-login) se shuru karen.
Har chapter ke README mein likha hai ke kaun si cheez kis VM par chalegi.
