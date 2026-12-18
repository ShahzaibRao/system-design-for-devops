# Chapter 02 — Password hashing (bcrypt)

Episode 2 ka exact code. Signup mein password plain save nahi hota, bcrypt hash save hota hai.
Login par `checkpw` typed password ko stored hash se milata hai.
Bahar ka jawab Chapter 01 jaisa hi hai: wahi signup, wahi login, wahi status codes.

## AI se code kaisay maanga gaya
Episode mein dikhaya gaya prompt:

> signup mein password plain store ho raha hai, isay bcrypt se hash kar ke store karo, login par checkpw se check karo, aur bahar ka jawab bilkul na badlo.

Is mein teen cheezein hain: masla kya hai, hal kaisa chahiye, aur kya cheez nahi badalni.
Ye teen cheezein tabhi likh sako ge jab design samajhte ho.

## Chalana

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99, sirf app):

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

## Test (curl)

**Ye main app wali VM ka terminal hai** (doosra terminal, app chal rahi hai):

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/signup -H "Content-Type: application/json" -d '{"username":"ali","email":"ali@example.com","password":"secret123"}'
# 201 {"id":1,"username":"ali","email":"ali@example.com"}
```

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"username":"ali","password":"secret123"}'
# 200 {"message":"login successful","username":"ali"}

# password "wrongpass": 401 {"detail":"invalid username or password"}
```

```bash
python3 -c 'import bcrypt; print(bcrypt.hashpw(b"secret123", bcrypt.gensalt()).decode())'
# har dafa alag hash (salt har dafa naya)
```

## Limitation jo test karne se mili
Bcrypt 72 bytes se lamba password qabool nahi karta.
Bohat lamba password bhejo to signup 500 error de kar toot jata hai.
AI ne ye nahi bataya tha — code mil jana kaafi nahi, test tumhein hi karna hai.
Isi liye `requirements.txt` mein `bcrypt==5.0.0` pin hai, taake har kisi ko wohi result mile jo episode mein dikhaya gaya hai.
(Purane bcrypt par lamba password chup chaap kat kar 201 de deta tha.)

## Publish checklist
Password hashing sirf pehla qadam hai. Publish se pehle poochho:
- Kya password hash ho kar save hota hai? (is chapter mein: haan)
- Kya restart ke baad data bacha rehta hai? (abhi nahi — database agla chapter)
- Kya koi hazaaron dafa ghalat password try kar sakta hai? (abhi haan — rate limiting baad mein)
- Kya bohat lamba ya ghalat input app ko tor deta hai? (lamba password: haan, upar dekho)
- Kya koi secret key code ke andar likhi hui hai?
