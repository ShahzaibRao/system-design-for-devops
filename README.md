# DevOps ke liye System Design

Ye repo "DevOps ke liye System Design" video series ka code hai.
Har chapter ka folder hai, aur us folder mein wohi exact code hai jo episode mein dikhaya gaya hai.

## Ye series kis ke liye hai
- **DevOps engineers**, jo production sambhalte hain aur developer ki request ke peeche ka system samajhna chahte hain.
- **Vibe coders**, jo AI se app banate hain aur usay achay tareeqay se publish karna chahte hain.

AI code likh sakta hai. Lekin kya maangna hai, aur jo mila wo theek hai ya nahi, ye faisla tumhara hai. Isi ko system design kehte hain.

Har episode mein chaar kaam hote hain: masla samjho, AI se sahi cheez maango, code check karo, aur phir tor kar dekho.

## Shuru kahan se karen — Chapter 00 Infrastructure

Agar aap ke paas AWS account hai to pehle [Chapter 00 — Infrastructure](chapters/00-infrastructure) se shuru karen.
Wahan Terraform code hai jis se aap apni 7 VMs (app, database, replica, monitoring, stress, cache, kafka)
AWS par bana kar series ke saaray tasks khud perform kar sakte hain, bilkul videos ki tarah.
Cost warning wahan likhi hai: kaam ke baad VMs stop ya destroy kar den, bill aap ke account par aayega.

## Chapters
| Chapter | Folder | Tag |
|---|---|---|
| 00 — Infrastructure (AWS VMs, Terraform) | [chapters/00-infrastructure](chapters/00-infrastructure) | — |
| 01 — Simple signup/login | [chapters/01-simple-signup-login](chapters/01-simple-signup-login) | `ep01-simple-signup-login` |
| 02 — Password hashing | [chapters/02-password-hashing](chapters/02-password-hashing) | `ep02-password-hashing` |
| 03 — Database (MongoDB) | [chapters/03-database-mongodb](chapters/03-database-mongodb) | `ep03-database-mongodb` |
| 04 — Username filter (Bloom) | [chapters/04-username-filter](chapters/04-username-filter) | `ep04-username-filter` |
| 05 — Observability + load testing | [chapters/05-observability-load-testing](chapters/05-observability-load-testing) | `ep05-observability-load-testing` |
| 06 — Signup load test (bcrypt cost) | [chapters/06-signup-load-test](chapters/06-signup-load-test) | `ep06-signup-load-test` |
| 07 — Login rate limiting | [chapters/07-login-rate-limiting](chapters/07-login-rate-limiting) | `ep07-login-rate-limiting` |
| 08 — Frontend pages | [chapters/08-frontend-pages](chapters/08-frontend-pages) | `ep08-frontend-pages` |
| 09 — Feed page | [chapters/09-feed-page](chapters/09-feed-page) | `ep09-feed-page` |
| 10 — Session handling | [chapters/10-session-handling](chapters/10-session-handling) | `ep10-session-handling` |
| 11 — XSS attack and patch | [chapters/11-xss-attack-and-patch](chapters/11-xss-attack-and-patch) | `ep11-xss-attack-and-patch` |
| 12 — CSRF protection | [chapters/12-csrf-protection](chapters/12-csrf-protection) | `ep12-csrf-protection` |
| 13 — Unique views (Redis HyperLogLog) | [chapters/13-unique-views](chapters/13-unique-views) | `ep13-unique-views` |
| 14 — Refresh tokens + shorter sessions | [chapters/14-refresh-tokens](chapters/14-refresh-tokens) | `ep14-refresh-tokens` |
| 15 — CSP headers | [chapters/15-csp-headers](chapters/15-csp-headers) | `ep15-csp-headers` |
| 16 — Authorization and IDOR | [chapters/16-authorization-idor](chapters/16-authorization-idor) | `ep16-authorization-idor` |
| 17 — Cursor pagination | [chapters/17-cursor-pagination](chapters/17-cursor-pagination) | `ep17-cursor-pagination` |
| 18 — Feed cache | [chapters/18-feed-cache](chapters/18-feed-cache) | `ep18-feed-cache` |
| 19 — Followers + followed-only feed | [chapters/19-followers-feed](chapters/19-followers-feed) | `ep19-followers-feed` |
| 20 — Database indexing | [chapters/20-db-indexing](chapters/20-db-indexing) | `ep20-db-indexing` |
| 21 — Replication + read/write split | [chapters/21-replication](chapters/21-replication) | `ep21-replication` |
| 22 — App-level read/write split | [chapters/22-app-read-write-split](chapters/22-app-read-write-split) | `ep22-app-read-write-split` |
| 23 | [Sharding](chapters/23-sharding/) | Hashed vs range shard key, hot shard, distribution naapa gaya |
| 24 | [Kafka: Async Likes](chapters/24-kafka/) | Sync vs async k6 ramp, burst lag drain, duplicate safety |

## Kisi chapter ko chalana
```bash
cd chapters/02-password-hashing
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --port 8000
```
Phir doosri terminal mein chapter ke README wale curl commands chalao.
