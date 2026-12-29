"""Optional Czech translation of the games, texts in the code are English"""
import os


def default_language():
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(name):
            return "cs" if os.environ[name].startswith("cs") else "en"
    return "en"


def add_argument(parser):
    parser.add_argument("--lang", choices=("en", "cs"), default=default_language(),
                        help="language of the game (default: by locale)")


def translator(language, czech):
    """Returns function translating English text by the dictionary"""
    return lambda text: czech.get(text, text) if language == "cs" else text
