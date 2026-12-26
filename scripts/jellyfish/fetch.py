"""Reads my merged pull requests and contribution year, and says if the picture needs redrawing."""
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

LOGIN = os.environ.get("LOGIN", "sadiqkhzn")
DATA = Path(__file__).parent / "data.json"
PRIVATE = Path(__file__).parent / "private.txt"  # how many got merged in private repos, kept by hand
API = "https://api.github.com"
YEAR = """query($login: String!) {
  user(login: $login) { contributionsCollection { contributionCalendar {
    weeks { contributionDays { date contributionCount } }
  } } }
}"""


def ask(path, body=None):
    request = urllib.request.Request(API + path, data=body and json.dumps(body).encode(), headers={
        "Accept": "application/vnd.github+json", "User-Agent": LOGIN,
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    })
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)


def merged():
    """Every public pull request of mine that got merged, in my own projects too."""
    query = urllib.parse.quote(f"is:pr is:merged is:public author:{LOGIN}")
    found, page = [], 1
    while True:
        answer = ask(f"/search/issues?q={query}&per_page=100&page={page}")
        if answer["incomplete_results"]:
            sys.exit("GitHub sent only a part of the list, trying again next time")
        for pr in answer["items"]:
            repo = pr["repository_url"].split("/repos/")[1]
            found.append({"repo": repo, "number": pr["number"], "at": pr["pull_request"]["merged_at"]})
        if not answer["items"] or len(found) >= answer["total_count"]:
            return found
        page += 1


def year():
    answer = ask("/graphql", {"query": YEAR, "variables": {"login": LOGIN}})
    weeks = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [[d["date"], d["contributionCount"]] for w in weeks for d in w["contributionDays"]]


def main():
    old = json.loads(DATA.read_text()) if DATA.exists() else {"merged": [], "days": [], "drawn": "2000-01-01"}
    new = {"merged": merged(), "private": int(PRIVATE.read_text()), "days": year(),
           "drawn": str(dt.date.today())}
    if len(new["merged"]) < len(old["merged"]) - 3:
        sys.exit("far fewer pull requests than last time, so the picture stays as it is")

    def prs(data):
        return {(pr["repo"], pr["number"]) for pr in data["merged"]}

    age = dt.date.today() - dt.date.fromisoformat(old["drawn"])
    redraw = prs(new) != prs(old) or new["private"] != old.get("private", 0) or age.days >= 7
    DATA.write_text(json.dumps(new, indent=1))
    print(len(new["merged"]), "public and", new["private"], "private merged,", "redrawing" if redraw else "nothing new")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"redraw={str(redraw).lower()}\n")


if __name__ == "__main__":
    main()
