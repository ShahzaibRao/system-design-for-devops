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
- EC2 **key pair** (usi se VMs par SSH hoga) — neeche wala section parhen, key hai ya nahi, dono ka tareeqa hai
- IAM user ki access key (access key ID + secret access key)

## SSH key — pehle ye tayyar karen

Is series mein jo key use hui hai wo pehle se AWS account ke andar thi.
Terraform khud koi nayi key **nahi** banata, wo sirf key pair ka **naam** leta hai
(`key_name` variable) aur har VM par wahi key laga deta hai. To pehle ye tay karen
ke aap ki key kaun si hai.

> Key pair **region-specific** hota hai: jis region mein VMs banengi
> (default `eu-north-1`), key pair bhi usi region mein hona chahiye.

### Case A — Aap ke AWS account mein pehle se key pair hai

Bas us key ka naam `terraform.tfvars` mein likh dein, aur kuch nahi karna:

```hcl
key_name = "aap-ki-key-ka-naam"
```

Key ka naam dekhne ke liye AWS Console mein **EC2 → Key Pairs** kholen, wahan
saari keys ke naam nazar aa jayenge.

Note: SSH ke liye sirf naam kaafi nahi, us key ki **private key file** (`.pem`)
aap ke paas honi chahiye. Agar `.pem` file kho gayi hai to wo dobara download
nahi hoti, AWS private key sirf aik dafa deta hai. Us surat mein neeche
Case B se nayi key bana len.

### Case B — Key pair nahi hai, khud key dein

Do tareeqay hain, jo asaan lage wo chunen.

**Tareeqa 1 — AWS Console se naya key pair banana**

1. AWS Console mein **EC2 → Key Pairs → Create key pair** par jayen.
2. Naam likhen, masalan `system-design-key`, type **RSA** aur format **.pem** chunen.
3. **Create key pair** dabayen, `.pem` file download ho jayegi. Ye file sirf
   aik dafa milti hai, sambhal kar rakhen.
4. File ko mehfooz jagah rakhen aur permissions band karen:

```bash
mkdir -p ~/.ssh
mv ~/Downloads/system-design-key.pem ~/.ssh/
chmod 400 ~/.ssh/system-design-key.pem
```

5. Phir `terraform.tfvars` mein wahi naam likhen:

```hcl
key_name = "system-design-key"
```

**Tareeqa 2 — Apni mojooda SSH key import karna**

Agar aap ke paas pehle se SSH key hai to us ki **public key** AWS mein import
kar sakte hain, phir wohi purani private key se SSH hoga. Key nahi hai to
pehle bana len:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/system-design-key
```

Is se do files banengi: `system-design-key` (private, ye kabhi share na karen)
aur `system-design-key.pub` (public, yehi AWS ko deni hai).

Phir public key import karen, console se ya command se, dono theek hain:

- Console: **EC2 → Key Pairs → Actions → Import key pair**, naam likhen
  (masalan `system-design-key`) aur `system-design-key.pub` file select kar dein.
- Ya AWS CLI se:

```bash
aws ec2 import-key-pair \
  --key-name system-design-key \
  --public-key-material fileb://~/.ssh/system-design-key.pub \
  --region eu-north-1
```

Phir `terraform.tfvars` mein wahi naam likhen:

```hcl
key_name = "system-design-key"
```

> **Warning:** Private key (`.pem` file ya `system-design-key` file) kabhi
> kisi ke saath share na karen aur Git mein commit na karen. Is folder ki
> `.gitignore` inhein pehle se rok ti hai, phir bhi khud bhi khayal rakhen.
> Jis ke paas private key hai, wo aap ki VMs mein ghus sakta hai.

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

Machine banne ke baad usi private key se SSH karen jis ka naam `key_name`
mein diya tha. Console se banai hui key (`.pem`) ke saath:

```bash
ssh -i ~/.ssh/system-design-key.pem ubuntu@<vm-ka-public-ip>
```

Import ki hui apni key ke saath private key file dein (`.pub` wali nahi):

```bash
ssh -i ~/.ssh/system-design-key ubuntu@<vm-ka-public-ip>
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
