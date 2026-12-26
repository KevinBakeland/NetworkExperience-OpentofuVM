
import os
import requests
import base64
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("GITHUB_TOKEN")
OWNER = os.getenv("GITHUB_OWNER")
REPO = os.getenv("GITHUB_REPO")
BRANCH = os.getenv("GITHUB_BRANCH", "main")

BASE_URL = f"https://api.github.com/repos/{OWNER}/{REPO}"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json"
}


def get_file_data(filename):
    response = requests.get(
        f"{BASE_URL}/contents/{filename}",
        headers=HEADERS,
        params={"ref": BRANCH},
        timeout=15
    )

    response.raise_for_status()
    return response.json()


def get_file(filename):
    data = get_file_data(filename)

    return base64.b64decode(
        data["content"]
    ).decode("utf-8")


def update_file(filename, content, message, sha):
    encoded = base64.b64encode(
        content.encode("utf-8")
    ).decode("utf-8")

    response = requests.put(
        f"{BASE_URL}/contents/{filename}",
        headers=HEADERS,
        json={
            "message": message,
            "content": encoded,
            "sha": sha,
            "branch": BRANCH
        },
        timeout=15
    )

    response.raise_for_status()
    return response.json()
