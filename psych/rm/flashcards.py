import csv
import re

with open("experements.tex", "r", encoding="utf-8") as file:
    content = file.read()

pattern = r"\\begin\{pastelbox\}\{(.*?)\}(.*?)\\end\{pastelbox\}"
matches = re.findall(pattern, content, re.DOTALL)

with open("flashcards.csv", "w", newline="", encoding="utf-8") as csvfile:
    writer = csv.writer(csvfile)
    for term, definition in matches:
        clean_term = term.strip()
        clean_def = definition.replace("\\\\", "<br>").strip()
        clean_def = re.sub(r"\s+", " ", clean_def)  # Normalize extra spaces

        writer.writerow([clean_term, clean_def])

print(f"Successfully generated {len(matches)} flashcards in flashcards.csv!")

