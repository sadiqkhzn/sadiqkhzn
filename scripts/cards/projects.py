"""Writes the part of the README on other people's projects: how many merges, and a table with their stars."""
import json
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "jellyfish"))
from fetch import LOGIN, ask  # noqa: E402

README = HERE.parent.parent / "README.md"
GAP = "&nbsp;&nbsp; "
START, END = "<!-- projects -->", "<!-- /projects -->"
KINDS = {
    "Agents and search": ["langchain-ai/langchain", "langchain-ai/docs", "neuml/txtai", "qdrant/mcp-server-qdrant"],
    "Data": ["run-llama/liteparse", "lancedb/lancedb", "dbcli/mycli", "feast-dev/feast", "petl-developers/petl"],
    "Python tools": ["psf/black", "schemathesis/schemathesis", "piskvorky/smart_open", "pypa/packaging", "pypa/bandersnatch"],
    "Apps and web": ["symfony/symfony", "kivy/kivy", "formatjs/formatjs", "marcomusy/vedo", "PyConAPAC/PyConAPAC.github.io"],
}
NAMES = {"langchain-ai/docs": "langchain docs", "PyConAPAC/PyConAPAC.github.io": "PyConAPAC"}


def stars(repos):
    query = urllib.parse.quote(" ".join(f"repo:{repo}" for repo in repos))
    return {repo["full_name"].lower(): repo["stargazers_count"] for repo in ask(f"/search/repositories?q={query}&per_page=100")["items"]}


def short(count):
    return str(count) if count < 1000 else f"{count / 1000:.1f}k".replace(".0k", "k") if count < 9950 else f"{count / 1000:.0f}k"


def table(repos, count):
    def cell(repo):
        name = NAMES.get(repo, repo.split("/")[1])
        link = f"https://github.com/{repo}/pulls?q=is%3Apr+is%3Amerged+author%3A{LOGIN}"
        likes = count.get(repo.lower(), 0)
        # a name and its stars stay on one line
        name = name.replace("-", "&#8209;").replace(" ", "&nbsp;")
        return f'<a href="{link}">{name}</a>' + (f"&nbsp;{short(likes)}&nbsp;★" if likes >= 100 else "")

    known = {repo for group in KINDS.values() for repo in group}
    rows = "<table>\n"
    for kind, group in [*KINDS.items(), ("More", sorted(repos - known))]:
        mine = sorted(repos & set(group), key=lambda repo: -count.get(repo.lower(), 0))
        if mine:
            rows += f'<tr><td nowrap><b>{kind}</b></td><td>{GAP.join(map(cell, mine))}</td></tr>\n'
    return rows + "</table>"


def main():
    data = json.loads((HERE.parent / "jellyfish/data.json").read_text())
    merged, private = data["merged"], data.get("private", 0)
    others = [pr["repo"] for pr in merged if not pr["repo"].startswith(f"{LOGIN}/")]
    repos = set(others)
    line = (f"<p>Of those {len(merged) + private:,}, {private} are in private repos and "
            f"{len(others)} went into other people's open source projects:</p>")
    text = README.read_text()
    if START not in text or END not in text:
        return print("no place for the table in the README, leaving it alone")
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    count = {}
    names = sorted(repos)
    for k in range(0, len(names), 20):
        count.update(stars(names[k:k + 20]))
    README.write_text(f"{before}{START}\n{line}\n{table(repos, count)}\n{END}{after}")


if __name__ == "__main__":
    main()
