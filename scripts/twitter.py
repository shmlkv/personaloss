#!/usr/bin/env python3
"""Twitter integration for PersonalOS.

Provides functions to post tweets, get timeline, reply to tweets.
Uses Twitter API v2 with OAuth 1.0a User Context.
"""

import os
from pathlib import Path

import httpx
from requests_oauthlib import OAuth1
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# Twitter API v2 credentials
TWITTER_API_KEY = os.getenv("TWITTER_API_KEY")
TWITTER_API_SECRET = os.getenv("TWITTER_API_SECRET")
TWITTER_ACCESS_TOKEN = os.getenv("TWITTER_ACCESS_TOKEN")
TWITTER_ACCESS_SECRET = os.getenv("TWITTER_ACCESS_SECRET")

TWITTER_API_BASE = "https://api.twitter.com/2"


def _get_auth():
    """Get OAuth1 auth object for Twitter API."""
    if not all([TWITTER_API_KEY, TWITTER_API_SECRET, TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_SECRET]):
        missing = []
        if not TWITTER_API_KEY:
            missing.append("TWITTER_API_KEY")
        if not TWITTER_API_SECRET:
            missing.append("TWITTER_API_SECRET")
        if not TWITTER_ACCESS_TOKEN:
            missing.append("TWITTER_ACCESS_TOKEN")
        if not TWITTER_ACCESS_SECRET:
            missing.append("TWITTER_ACCESS_SECRET")
        raise ValueError(f"Twitter credentials not configured. Missing: {', '.join(missing)}")

    return OAuth1(
        TWITTER_API_KEY,
        TWITTER_API_SECRET,
        TWITTER_ACCESS_TOKEN,
        TWITTER_ACCESS_SECRET,
    )


def post_tweet(text: str) -> dict:
    """Post a tweet.

    Args:
        text: Tweet text (max 280 characters)

    Returns:
        dict with tweet_id, url, text on success
        dict with error on failure
    """
    if len(text) > 280:
        return {"success": False, "error": f"Tweet too long: {len(text)} chars (max 280)"}

    try:
        import requests
        resp = requests.post(
            f"{TWITTER_API_BASE}/tweets",
            auth=_get_auth(),
            json={"text": text},
        )

        if resp.status_code in (200, 201):
            data = resp.json()
            tweet_id = data["data"]["id"]
            return {
                "success": True,
                "tweet_id": tweet_id,
                "url": f"https://twitter.com/i/status/{tweet_id}",
                "text": text,
            }
        else:
            return {
                "success": False,
                "error": f"Twitter API error {resp.status_code}: {resp.text}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


def reply_to_tweet(text: str, tweet_id: str) -> dict:
    """Reply to an existing tweet.

    Args:
        text: Reply text (max 280 characters)
        tweet_id: ID of the tweet to reply to

    Returns:
        dict with reply_id, url, in_reply_to on success
    """
    if len(text) > 280:
        return {"success": False, "error": f"Reply too long: {len(text)} chars (max 280)"}

    try:
        import requests
        resp = requests.post(
            f"{TWITTER_API_BASE}/tweets",
            auth=_get_auth(),
            json={
                "text": text,
                "reply": {"in_reply_to_tweet_id": tweet_id},
            },
        )

        if resp.status_code in (200, 201):
            data = resp.json()
            reply_id = data["data"]["id"]
            return {
                "success": True,
                "reply_id": reply_id,
                "url": f"https://twitter.com/i/status/{reply_id}",
                "in_reply_to": tweet_id,
                "text": text,
            }
        else:
            return {
                "success": False,
                "error": f"Twitter API error {resp.status_code}: {resp.text}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_my_tweets(count: int = 10) -> dict:
    """Get recent tweets from authenticated user.

    Args:
        count: Number of tweets (5-100)

    Returns:
        dict with user, tweets list on success
    """
    count = max(5, min(count, 100))  # Twitter API requires 5-100

    try:
        import requests

        # First get user ID
        me_resp = requests.get(
            f"{TWITTER_API_BASE}/users/me",
            auth=_get_auth(),
        )

        if me_resp.status_code != 200:
            return {"success": False, "error": f"Failed to get user: {me_resp.text}"}

        user_data = me_resp.json()
        user_id = user_data["data"]["id"]
        username = user_data["data"]["username"]

        # Get user's tweets
        tweets_resp = requests.get(
            f"{TWITTER_API_BASE}/users/{user_id}/tweets",
            auth=_get_auth(),
            params={
                "max_results": count,
                "tweet.fields": "created_at,public_metrics",
            },
        )

        if tweets_resp.status_code != 200:
            return {"success": False, "error": f"Failed to get tweets: {tweets_resp.text}"}

        tweets_data = tweets_resp.json()
        tweets = tweets_data.get("data", [])

        return {
            "success": True,
            "user": username,
            "count": len(tweets),
            "tweets": [
                {
                    "id": t["id"],
                    "text": t["text"],
                    "created_at": t.get("created_at"),
                    "metrics": t.get("public_metrics"),
                    "url": f"https://twitter.com/i/status/{t['id']}",
                }
                for t in tweets
            ],
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def _get_user_id() -> str:
    """Get authenticated user's ID."""
    import requests
    resp = requests.get(
        f"{TWITTER_API_BASE}/users/me",
        auth=_get_auth(),
    )
    if resp.status_code == 200:
        return resp.json()["data"]["id"]
    raise ValueError(f"Failed to get user ID: {resp.text}")


def like_tweet(tweet_id: str) -> dict:
    """Like a tweet.

    Args:
        tweet_id: ID of the tweet to like

    Returns:
        dict with success status
    """
    try:
        import requests
        user_id = _get_user_id()

        resp = requests.post(
            f"{TWITTER_API_BASE}/users/{user_id}/likes",
            auth=_get_auth(),
            json={"tweet_id": tweet_id},
        )

        if resp.status_code in (200, 201):
            return {
                "success": True,
                "liked_tweet_id": tweet_id,
                "url": f"https://twitter.com/i/status/{tweet_id}",
            }
        else:
            return {
                "success": False,
                "error": f"Twitter API error {resp.status_code}: {resp.text}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


def unlike_tweet(tweet_id: str) -> dict:
    """Unlike a tweet.

    Args:
        tweet_id: ID of the tweet to unlike

    Returns:
        dict with success status
    """
    try:
        import requests
        user_id = _get_user_id()

        resp = requests.delete(
            f"{TWITTER_API_BASE}/users/{user_id}/likes/{tweet_id}",
            auth=_get_auth(),
        )

        if resp.status_code == 200:
            return {"success": True, "unliked_tweet_id": tweet_id}
        else:
            return {
                "success": False,
                "error": f"Twitter API error {resp.status_code}: {resp.text}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_home_timeline(count: int = 20) -> dict:
    """Get home timeline (tweets from people we follow).

    Args:
        count: Number of tweets (10-100)

    Returns:
        dict with tweets list on success
    """
    count = max(10, min(count, 100))

    try:
        import requests

        # Reverse chronological timeline
        resp = requests.get(
            f"{TWITTER_API_BASE}/users/me/reverse_chronological_timeline",
            auth=_get_auth(),
            params={
                "max_results": count,
                "tweet.fields": "created_at,public_metrics,author_id,conversation_id",
                "expansions": "author_id",
                "user.fields": "username,name,description",
            },
        )

        if resp.status_code != 200:
            # Fallback: try search for recent tweets
            return {"success": False, "error": f"Timeline API error {resp.status_code}: {resp.text}"}

        data = resp.json()
        tweets = data.get("data", [])

        # Build user lookup
        users = {u["id"]: u for u in data.get("includes", {}).get("users", [])}

        return {
            "success": True,
            "count": len(tweets),
            "tweets": [
                {
                    "id": t["id"],
                    "text": t["text"],
                    "author_id": t.get("author_id"),
                    "author": users.get(t.get("author_id"), {}).get("username", "unknown"),
                    "author_name": users.get(t.get("author_id"), {}).get("name", ""),
                    "created_at": t.get("created_at"),
                    "metrics": t.get("public_metrics"),
                    "conversation_id": t.get("conversation_id"),
                    "url": f"https://twitter.com/i/status/{t['id']}",
                }
                for t in tweets
            ],
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def delete_tweet(tweet_id: str) -> dict:
    """Delete a tweet by ID.

    Args:
        tweet_id: ID of the tweet to delete

    Returns:
        dict with deleted_tweet_id on success
    """
    try:
        import requests
        resp = requests.delete(
            f"{TWITTER_API_BASE}/tweets/{tweet_id}",
            auth=_get_auth(),
        )

        if resp.status_code == 200:
            return {
                "success": True,
                "deleted_tweet_id": tweet_id,
            }
        else:
            return {
                "success": False,
                "error": f"Twitter API error {resp.status_code}: {resp.text}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Twitter CLI for PersonalOS")
    parser.add_argument("--post", type=str, help="Post a tweet")
    parser.add_argument("--reply", type=str, help="Reply text")
    parser.add_argument("--to", type=str, help="Tweet ID to reply to")
    parser.add_argument("--like", type=str, help="Like a tweet by ID")
    parser.add_argument("--unlike", type=str, help="Unlike a tweet by ID")
    parser.add_argument("--delete", type=str, help="Delete tweet by ID")
    parser.add_argument("--timeline", action="store_true", help="Get my recent tweets")
    parser.add_argument("--home", action="store_true", help="Get home timeline")
    parser.add_argument("--count", type=int, default=10, help="Number of tweets to fetch")
    args = parser.parse_args()

    if args.post:
        result = post_tweet(args.post)
        print(json.dumps(result, indent=2))
    elif args.reply and args.to:
        result = reply_to_tweet(args.reply, args.to)
        print(json.dumps(result, indent=2))
    elif args.like:
        result = like_tweet(args.like)
        print(json.dumps(result, indent=2))
    elif args.unlike:
        result = unlike_tweet(args.unlike)
        print(json.dumps(result, indent=2))
    elif args.delete:
        result = delete_tweet(args.delete)
        print(json.dumps(result, indent=2))
    elif args.home:
        result = get_home_timeline(args.count)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.timeline:
        result = get_my_tweets(args.count)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        parser.print_help()
