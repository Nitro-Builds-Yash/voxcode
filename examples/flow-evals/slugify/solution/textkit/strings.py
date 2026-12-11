import re


def title_case(text):
    return " ".join(word.capitalize() for word in text.split())


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
