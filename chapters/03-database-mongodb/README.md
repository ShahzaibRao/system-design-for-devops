# Chapter 03 — Database (MongoDB)

Episode 3 ka exact code. Chapter 02 mein password hash ho kar save hota tha,
lekin users app ki memory (dictionary) mein thay — server restart hota to
sab users gayab, login 401.
Is chapter mein users MongoDB mein chale gaye hain. App restart ho jaye,
data database mein zinda rehta hai, login phir bhi 200.
Bahar ka jawab pehle jaisa hi hai: wahi signup, wahi login, wahi status codes.
Sirf signup ke jawab mein `id` ab number nahi, database ki lambi ObjectId hai.

Database mein har user aik document hai: `username`, `email`, `password_hash`.
Plain password kahin save nahi hota — hash wala tareeqa Chapter 02 wala hi hai.
Username aur email par unique index hai, taake do users aik hi naam se
aik saath signup karein to database khud doosre ko rok de. Sirf code mein
check karna kaafi nahi hota, asal hifazat database mein hoti hai.

## AI se code kaisay maanga gaya
Episode mein dikhaya gaya prompt:

> Users abhi memory ki dictionary mein hain, inhein MongoDB mein rakho.
> Username aur email par unique index lagao.
> Duplicate aaye to wahi purana jawab do, chaar sau, username taken.
> Password ka hash wala tareeqa bilkul na badlo, aur bahar ka jawab bhi waisa hi rakho.

Is mein teen cheezein hain: masla kya hai, hal kaisa chahiye, aur kya cheez nahi badalni.
Unique index wali baat khaas tor par maangi gayi hai — ye wohi cheez hai jo
sirf "database laga do" kehne se aksar nahi milti.

## Chalana
Pehle MongoDB container chalao. Data Docker volume (`mongo_data`) mein rehta hai,
container se bahar — container delete ho jaye to bhi data volume mein bacha rehta hai.

```bash
docker compose up -d
docker ps
```

Phir app chalao:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -c "from pymongo import MongoClient; print(MongoClient('mongodb://localhost:27017').admin.command('ping'))"
# {'ok': 1.0}
.venv/bin/uvicorn main:app --port 8000
```

Ping ka jawab na aaye to teen sawal poochho: container chal raha hai?
Port 27017 khula hai? App sahi address par knock kar rahi hai?
Production mein aadhi troubleshooting yehi teen sawal hain.

Database ka address code mein hardcode nahi hai. App `MONGO_URI`
environment variable se parhti hai, aur wo na mile to
`mongodb://localhost:27017` use karti hai. Secret ya asal address
kabhi code ke andar mat likho — environment se do:

```bash
MONGO_URI="mongodb://localhost:27017" .venv/bin/uvicorn main:app --port 8000
```

Note: `docker-compose.yml` mein `--wiredTigerCacheSizeGB 0.25` hai.
Ye Mongo ki memory cache ko chhoti machine (1 GB RAM wali VM, jahan ye
code test hua) par qaboo mein rakhta hai. Bari machine par ye line
hatana ya barhana tumhari marzi hai.

## Test (curl)
```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/signup -H "Content-Type: application/json" -d '{"username":"ali","email":"ali@example.com","password":"secret123"}'
# 201 {"id":"<lambi ObjectId>","username":"ali","email":"ali@example.com"}

curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"ali","password":"secret123"}'
# 200 {"message":"login successful","username":"ali"}
```

Asal imtihan restart hai. Server band karo (Ctrl+C), dobara chalao,
phir wahi login dobara bhejo:

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"ali","password":"secret123"}'
# 200 {"message":"login successful","username":"ali"}
```

Chapter 01/02 mein yehi login restart ke baad 401 deta tha.
Ab 200 hai — data app ke bahar, database mein hai.

```bash
# wahi signup dobara:
# 400 {"detail":"username taken"}

# password "wrongpass" ke saath login:
# 401 {"detail":"invalid username or password"}
```

Ghalat password aur na-maujood user, dono ka jawab aik hi hai —
taake bahar wale ko pata na chale ke username asal mein hai ya nahi.

## Tor kar dekho
Database band kar ke login bhejo:

```bash
docker compose stop mongo
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"ali","password":"secret123"}'
# takreeban 31 second intezaar, phir 500 Internal Server Error (plain text, JSON nahi)

docker compose start mongo
# wahi login dobara: 200 {"message":"login successful","username":"ali"}
```

## Limitations jo test karne se milein
- **Database band ho to jawab dair se aata hai.** Mongo band ho to login
  takreeban 31 second latakta hai, phir plain text 500 aata hai.
  Wajah: pymongo default mein 30 second tak database dhoondta rehta hai
  (server selection timeout), aur app ne is error ko pakra hi nahi.
  User ko na saaf jawab milta hai, na jaldi milta hai.
- **`docker compose down -v` data ura deta hai.** `-v` volume bhi delete
  kar deta hai, aur volume hi mein tumhara data hai. Container rokna ho to
  `docker compose stop` ya `docker compose down` (baghair `-v`) use karo.
  `-v` sirf tab, jab waqai saara data saaf karna ho.
- **Database aik hi machine par hai.** Wo machine gayi to app bhi gayi,
  data bhi. Backup aur doosri copy (replica) abhi nahi hai.
- **Rate limiting abhi bhi nahi hai.** Koi hazaaron dafa ghalat password
  try kar sakta hai — ye baad ke chapter ka kaam hai.
- **Har signup/login database tak jata hai.** Username check har dafa
  database se poochhta hai. Chhoti app ke liye theek hai, bari traffic
  par yehi cheez sochni pare gi (cache waghera).

`requirements.txt` mein `bcrypt==5.0.0` pin hai (Chapter 02 wali wajah),
taake har kisi ko wohi result mile jo episode mein dikhaya gaya hai.

## Publish checklist
Database lag gaya, lekin publish se pehle poochho:
- Kya password hash ho kar save hota hai? (haan — Chapter 02 se)
- Kya restart ke baad data bacha rehta hai? (is chapter mein: haan)
- Kya koi hazaaron dafa ghalat password try kar sakta hai? (abhi haan — rate limiting baad mein)
- Kya database band ho to user ko saaf aur jaldi jawab milta hai? (abhi nahi — 31 second baad 500)
- Kya koi secret key code ke andar likhi hui hai? (nahi — `MONGO_URI` environment se aata hai)
