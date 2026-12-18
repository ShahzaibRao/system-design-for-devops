"""Kafka consumer — async likes (Chapter 24).

post-likes topic se like events parh kar MongoDB par lagata
hai. Wahi $addToSet wala atomic rule jo sync path mein hai,
is liye duplicate event be-zarar hai: consumer crash ho kar
dobara parhe to count nahi barhta (idempotent). Lagane ke
baad feed cache saaf karta hai taake UI peeche na rahe.

Read PRIMARY se hai: Chapter 22 ka stale-read sabak consumer
par bhi lagta hai. Env se sab aata hai, secret code mein nahi:
  MONGO_URI, KAFKA_BOOTSTRAP_SERVERS, REDIS_URL
"""
import json
import os

import redis
from bson import ObjectId
from kafka import KafkaConsumer
from pymongo import MongoClient
from pymongo.read_preferences import ReadPreference

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
KAFKA_BOOTSTRAP_SERVERS = os.environ.get(
    "KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"
)
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
TOPIC = "post-likes"
GROUP_ID = "likes-group"


def invalidate_feed_cache(r):
    if r is None:
        return
    try:
        for key in r.scan_iter("feed:*"):
            r.delete(key)
    except Exception:
        pass  # fail-open: cache ki ghalti like nahi rokti


def main():
    client = MongoClient(
        MONGO_URI, read_preference=ReadPreference.PRIMARY
    )
    posts = client["social_lab"]["posts"]
    try:
        r = redis.Redis.from_url(
            REDIS_URL, decode_responses=True, socket_connect_timeout=2
        )
        r.ping()
    except Exception:
        r = None
    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        group_id=GROUP_ID,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    print("likes consumer started, waiting for events...", flush=True)
    for msg in consumer:
        event = msg.value
        post_id = event.get("post_id")
        username = event.get("username")
        try:
            object_id = ObjectId(post_id)
        except Exception:
            print("skip bad event %r" % (event,), flush=True)
            continue
        # $addToSet atomic hai: username pehle se ho to kuch
        # nahi badalta. Modified count hi batata hai ke ye
        # naya like tha ya duplicate event.
        result = posts.update_one(
            {"_id": object_id}, {"$addToSet": {"liked_by": username}}
        )
        if result.matched_count == 0:
            print("skip like for missing post %s" % post_id, flush=True)
            continue
        if result.modified_count == 0:
            print(
                "skip duplicate like %s on %s" % (username, post_id),
                flush=True,
            )
            continue
        invalidate_feed_cache(r)
        print("applied like %s on %s" % (username, post_id), flush=True)


if __name__ == "__main__":
    main()
