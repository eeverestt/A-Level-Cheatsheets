import hashlib
import os
import re
import genanki

# --- CONFIGURATION ---
ROOT_DECK_NAME = "flashcards"
OUTPUT_FILENAME = "output_deck.apkg"


def generate_stable_id(text: str) -> int:
    """Generates a deterministic 31-bit integer ID from a string."""
    hash_object = hashlib.md5(text.encode("utf-8"))
    return int(hash_object.hexdigest()[:8], 16) % (2**31 - 1)


def clean_latex_text(text: str) -> str:
    """Cleans LaTeX formatting and converts it to Anki-friendly HTML."""
    text = re.sub(r"(?<!\\)%.*", "", text)

    text = re.sub(r"\\\\\s*", "<br>", text)

    text = re.sub(r"\\textbf\{(.*?)\}", r"<b>\1</b>", text)
    text = re.sub(r"\\textit\{(.*?)\}", r"<i>\1</i>", text)
    text = re.sub(r"\\underline\{(.*?)\}", r"<u>\1</u>", text)

    text = text.replace(r"\%", "%").replace(r"\&", "&").replace(r"\$", "$")

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    cleaned = " ".join(lines)

    cleaned = re.sub(r"\s*<br>\s*", "<br>", cleaned)
    return cleaned.strip()


def parse_tex_file(filepath: str) -> list[tuple[str, str]]:
    """Extracts (front, back) tuples from \begin{pastelbox}{Title}...\end{pastelbox}."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    pattern = re.compile(
        r"\\begin\{pastelbox\}\{(.*?)\}(.*?)\\end\{pastelbox\}", re.DOTALL
    )

    cards = []
    for match in pattern.finditer(content):
        front = clean_latex_text(match.group(1))
        back = clean_latex_text(match.group(2))
        if front and back:
            cards.append((front, back))

    return cards


def sanitize_tag(name: str) -> str:
    """Formats a filename into a valid Anki tag (no spaces allowed)."""
    tag = name.replace(" ", "_")
    return re.sub(r"[^\w\-]", "", tag)


def main():
    model_id = generate_stable_id(f"{ROOT_DECK_NAME}_Model_v1")
    note_model = genanki.Model(
        model_id,
        "Pastelbox LaTeX Model",
        fields=[
            {"name": "Term"},
            {"name": "Definition"},
            {"name": "Category"},
        ],
        templates=[
            {
                "name": "Card 1",
                "qfmt": """
                    <div class="category">{{Category}}</div>
                    <hr>
                    <div class="term">{{Term}}</div>
                """,
                "afmt": """
                    {{FrontSide}}
                    <hr id="answer">
                    <div class="definition">{{Definition}}</div>
                """,
            },
        ],
        css="""
            .card {
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                font-size: 20px;
                text-align: center;
                color: #2c3e50;
                background-color: #fdfdfd;
                padding: 20px;
            }
            .category {
                font-size: 13px;
                text-transform: uppercase;
                letter-spacing: 1px;
                color: #7f8c8d;
                font-weight: bold;
            }
            .term {
                font-size: 26px;
                font-weight: bold;
                margin: 20px 0;
                color: #1a252f;
            }
            .definition {
                font-size: 19px;
                line-height: 1.5;
                text-align: left;
                max-width: 600px;
                margin: 15px auto;
            }
        """,
    )

    base_dir = os.path.abspath(".")
    decks = {}
    total_cards = 0

    for root, dirs, files in os.walk(base_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]

        tex_files = [f for f in files if f.lower().endswith(".tex")]
        if not tex_files:
            continue

        rel_path = os.path.relpath(root, base_dir)
        if rel_path == ".":
            deck_name = ROOT_DECK_NAME
        else:
            folder_parts = rel_path.split(os.sep)
            deck_name = f"{ROOT_DECK_NAME}::" + "::".join(folder_parts)

        if deck_name not in decks:
            decks[deck_name] = genanki.Deck(
                generate_stable_id(deck_name), deck_name
            )

        current_deck = decks[deck_name]

        for tex_file in sorted(tex_files):
            filepath = os.path.join(root, tex_file)
            category_name = os.path.splitext(tex_file)[0]
            tag_name = sanitize_tag(category_name)

            cards = parse_tex_file(filepath)
            for front, back in cards:
                note = genanki.Note(
                    model=note_model,
                    fields=[front, back, category_name],
                    tags=[tag_name],
                    guid=genanki.guid_for(deck_name, category_name, front),
                )
                current_deck.add_note(note)
                total_cards += 1

            print(f"[{deck_name}] {tex_file} -> {len(cards)} cards")

    if not decks:
        print("No .tex files containing pastelbox environments were found.")
        return

    package = genanki.Package(list(decks.values()))
    package.write_to_file(OUTPUT_FILENAME)
    print(
        f"\nSuccess! Generated '{OUTPUT_FILENAME}' with {total_cards} cards across {len(decks)} deck(s)."
    )


if __name__ == "__main__":
    main()

