import os
from contextlib import asynccontextmanager

import bcrypt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from bloom import BloomFilter

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
FILTER_ENABLED = os.environ.get("FILTER_ENABLED", "true").lower() == "true"
# Filter ka size users ke hisaab se rakho: capacity se zyada naam
# daalo ge to false positive barhta jaye ga aur faida khatam ho jaye ga.
FILTER_CAPACITY = int(os.environ.get("FILTER_CAPACITY", "10000"))
client = MongoClient(MONGO_URI)
db = client["social_lab"]
users_collection = db["users"]
users_collection.create_index("username", unique=True)
users_collection.create_index("email", unique=True)

# Filter RAM mein rehta hai. Database asal sach hai, filter sirf pehla jawab hai.
username_filter = BloomFilter(capacity=FILTER_CAPACITY, error_rate=0.01)
stats = {"usernames_loaded": 0, "db_queries": 0, "db_queries_saved": 0}


@asynccontextmanager
async def lifespan(app):
    # Restart par RAM saaf ho jati hai, is liye startup par saaray
    # usernames database se filter mein dobara load karte hain.
    count = 0
    for user in users_collection.find({}, {"username": 1}):
        username_filter.add(user["username"])
        count += 1
    stats["usernames_loaded"] = count
    print(f"Bloom filter loaded: {count} usernames from MongoDB (FILTER_ENABLED={FILTER_ENABLED})")
    yield


app = FastAPI(title="social-lab", lifespan=lifespan)


class SignupRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


@app.get("/health")
def health():
    return {"status": "ok", "app": "social-lab"}


@app.get("/api/v1/auth/check-username")
def check_username(username: str):
    if FILTER_ENABLED and username not in username_filter:
        # Pakka jawab: ye username nahi hai. Database tak gaye hi nahi.
        stats["db_queries_saved"] += 1
        return {"username": username, "available": True}
    # Filter band hai, ya jawab "shayad hai" hai: database se pakka karo.
    stats["db_queries"] += 1
    user = users_collection.find_one({"username": username})
    return {"username": username, "available": user is None}


@app.get("/api/v1/auth/filter-stats")
def filter_stats():
    return {"filter_enabled": FILTER_ENABLED, **stats}


@app.post("/api/v1/auth/signup", status_code=201)
def signup(data: SignupRequest):
    if FILTER_ENABLED:
        if data.username in username_filter:
            if users_collection.find_one({"username": data.username}):
                raise HTTPException(status_code=400, detail="username taken")
    else:
        if users_collection.find_one({"username": data.username}):
            raise HTTPException(status_code=400, detail="username taken")
    if users_collection.find_one({"email": data.email}):
        raise HTTPException(status_code=400, detail="email taken")
    password_hash = bcrypt.hashpw(data.password.encode(), bcrypt.gensalt())
    try:
        result = users_collection.insert_one({
            "username": data.username,
            "email": data.email,
            "password_hash": password_hash,
        })
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="username or email taken")
    # Pehle database mein likha, phir filter mein. Order ulta mat karo.
    username_filter.add(data.username)
    return {"id": str(result.inserted_id), "username": data.username, "email": data.email}


@app.post("/api/v1/auth/login")
def login(data: LoginRequest):
    user = users_collection.find_one({"username": data.username})
    if not user or not bcrypt.checkpw(data.password.encode(), user["password_hash"]):
        raise HTTPException(status_code=401, detail="invalid username or password")
    return {"message": "login successful", "username": user["username"]}
