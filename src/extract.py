import re
from pathlib import Path

from bs4 import BeautifulSoup


def visible_text(html_path: Path) -> str:
    html = html_path.read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


KEYWORDS = {
    "generic_disclaimer": [r"tell your server", r"inform your server", r"allerg"],
    "named_allergens": [r"\bpeanut", r"\btree nut", r"\bnuts?\b", r"\bdairy\b",
                        r"\begg", r"\bsesame\b", r"\bgluten\b", r"\bsoy\b",
                        r"\bshellfish\b", r"\bfish\b", r"\bwheat\b"],
    "dish_markers": [r"\bGF\b", r"\bDF\b", r"\bV\b", r"gluten[- ]free",
                     r"dairy[- ]free", r"vegan"],
    "cross_contact": [r"cross[- ]contamination", r"cross[- ]contact",
                      r"shared (fryer|kitchen|equipment)"],
}


def find_signals(text: str) -> dict:
    results = {}
    for group, patterns in KEYWORDS.items():
        hits = {}
        for p in patterns:
            n = len(re.findall(p, text, flags=re.IGNORECASE if p != r"\bGF\b" and p != r"\bDF\b" and p != r"\bV\b" else 0))
            if n:
                hits[p] = n
        results[group] = hits
    return results



def print_report(text: str):
    signals = find_signals(text)

    labels = {
        "generic_disclaimer": "General allergy disclaimer",
        "named_allergens": "Potential allergen / ingredient mentions",
        "dish_markers": "Dietary labels",
        "cross_contact": "Cross-contact warnings",
    }

    print("=" * 60)
    print("ALLERGEN EXTRACTION REPORT")
    print("=" * 60)
    print(f"Text length: {len(text)} characters\n")

    for group, label in labels.items():
        print(f"\n{label}")
        print("-" * 40)

        hits = signals[group]

        if not hits:
            print("No matches found.")
            continue

        total = sum(hits.values())
        print(f"Total matches: {total}")

        for pattern, count in hits.items():
            print(f"\n  Pattern: {pattern}")
            print(f"  Count: {count}")

            # Show up to two examples of where the match appeared
            flags = (
                0
                if pattern in [r"\bGF\b", r"\bDF\b", r"\bV\b"]
                else re.IGNORECASE
            )

            matches = list(re.finditer(pattern, text, flags=flags))

            for match in matches[:2]:
                start = max(0, match.start() - 60)
                end = min(len(text), match.end() + 60)

                example = text[start:end].replace("\n", " ")
                print(f'  Example: "...{example}..."')

    print("\n" + "=" * 60)




if __name__ == "__main__":
    # path = Path("data/raw/test_missada/homepage.html")
    path = Path("data/raw/test_smor_ev/homepage.html")
    text = visible_text(path)
    print_report(text)