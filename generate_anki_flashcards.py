import hashlib
import os
import re
import subprocess
import tempfile
import genanki

BASE_DIR = "."
ROOT_DECK_NAME = "LaTeX Notes"
OUTPUT_FILENAME = "latex_deck.apkg"

LATEX_PREAMBLE = r"""
\documentclass[preview,border=2pt]{standalone}
\usepackage{amsmath, amssymb, amsfonts, mathtools}
\usepackage{array, booktabs, multirow, tabularx}
\usepackage{tikz, pgfplots}
\pgfplotsset{compat=1.18}
\usepackage{xcolor}
\begin{document}
"""
LATEX_POSTAMBLE = r"\end{document}"

COMPLEX_ENVS = (
    r"(?:tabular|tabularx|tikzpicture|pgfpicture|circuitikz|align\*?|gather\*?)"
)


def generate_stable_id(name: str) -> int:
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) & 0x7FFFFFFF


def sanitize_tag(name: str) -> str:
    return re.sub(r"\s+", "_", name.strip())


def compile_latex_to_svg(latex_code: str, media_dir: str) -> str:
    code_hash = hashlib.sha256(latex_code.encode("utf-8")).hexdigest()[:16]
    svg_filename = f"latex_{code_hash}.svg"
    svg_path = os.path.join(media_dir, svg_filename)

    if os.path.exists(svg_path):
        return svg_filename

    full_tex = f"{LATEX_PREAMBLE}\n{latex_code}\n{LATEX_POSTAMBLE}"

    with tempfile.TemporaryDirectory() as tmpdir:
        tex_path = os.path.join(tmpdir, "snippet.tex")
        pdf_path = os.path.join(tmpdir, "snippet.pdf")

        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(full_tex)

        subprocess.run(
            [
                "pdflatex",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "snippet.tex",
            ],
            cwd=tmpdir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )

        subprocess.run(
            ["dvisvgm", "--pdf", "--no-fonts", pdf_path, "-o", svg_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )

    return svg_filename


def format_for_anki(text: str, media_dir: str, media_files: set) -> str:
    text = text.strip()

    env_pattern = re.compile(
        rf"(?:\\centering\s*)?(\\begin\{{{COMPLEX_ENVS}\}}.*?\\end\{{{COMPLEX_ENVS}\}})",
        re.DOTALL,
    )

    def _replace_env(match):
        raw_latex = match.group(1)
        try:
            svg_file = compile_latex_to_svg(raw_latex, media_dir)
            media_files.add(os.path.join(media_dir, svg_file))
            return f'<div class="latex-svg"><img src="{svg_file}"></div>'
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"  [Warning] Failed to compile LaTeX block to SVG: {e}")
            return f"<pre>{raw_latex}</pre>"

    text = env_pattern.sub(_replace_env, text)
    text = re.sub(r"\$\$(.+?)\$\$", r"\\[\1\\]", text, flags=re.DOTALL)
    text = re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", r"\\(\1\\)", text, flags=re.DOTALL)
    text = re.sub(r"\\textbf\{([^{}]*)\}", r"<b>\1</b>", text)
    text = re.sub(r"\\(?:textit|emph)\{([^{}]*)\}", r"<i>\1</i>", text)
    text = re.sub(r"\\texttt\{([^{}]*)\}", r"<code>\1</code>", text)
    text = text.replace("}}", "} }")
    text = text.replace("\n", "<br>\n")
    return text


def parse_tex_file(filepath: str) -> list[tuple[str, str]]:
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    content = re.sub(r"(?<!\\)%.*", "", content)

    pattern = re.compile(
        r"\\begin\{pastelbox\}(?:\[[^\]]*\])?\{(.*?)\}(.*?)\\end\{pastelbox\}",
        re.DOTALL,
    )

    cards = []
    for match in pattern.finditer(content):
        front = match.group(1).strip()
        back = match.group(2).strip()
        if front and back:
            cards.append((front, back))

    return cards


note_model = genanki.Model(
    generate_stable_id("PastelBoxLaTeXModel_v1"),
    "PastelBox LaTeX Card",
    fields=[
        {"name": "Front"},
        {"name": "Back"},
        {"name": "Category"},
    ],
    templates=[
        {
            "name": "Card 1",
            "qfmt": """
                <div class="category">{{Category}}</div>
                <div class="front">{{Front}}</div>
            """,
            "afmt": """
                {{FrontSide}}
                <hr id="answer">
                <div class="back">{{Back}}</div>
            """,
        },
    ],
    css="""
        .card {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            font-size: 18px;
            text-align: center;
            color: #1f2328;
            background-color: #ffffff;
            line-height: 1.5;
            padding: 20px;
        }
        .category {
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #656d76;
            margin-bottom: 12px;
        }
        .front {
            font-weight: 600;
            font-size: 20px;
        }
        .back {
            text-align: left;
            display: inline-block;
            max-width: 100%;
        }
        .latex-svg {
            text-align: center;
            margin: 12px 0;
        }
        .latex-svg img {
            max-width: 100%;
            height: auto;
        }
        .nightMode .latex-svg img {
            filter: invert(1) hue-rotate(180deg);
        }
    """,
)


def main(base_dir: str = BASE_DIR):
    decks = {}
    total_cards = 0

    media_dir = os.path.join(tempfile.gettempdir(), "anki_latex_svg_cache")
    os.makedirs(media_dir, exist_ok=True)
    media_files = set()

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
                rendered_front = format_for_anki(front, media_dir, media_files)
                rendered_back = format_for_anki(back, media_dir, media_files)

                note = genanki.Note(
                    model=note_model,
                    fields=[rendered_front, rendered_back, category_name],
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
    package.media_files = list(media_files)
    package.write_to_file(OUTPUT_FILENAME)
    print(
        f"\nSuccess! Generated '{OUTPUT_FILENAME}' with {total_cards} cards across {len(decks)} deck(s)."
    )


if __name__ == "__main__":
    main()

