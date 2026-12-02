"""Proofread. Run this file with Python 3.10+ and open http://127.0.0.1:8765."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener, urlopen
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
DEFAULT_CHECK_URL = "http://127.0.0.1:8081/v2/check"
LOCAL_HTTP = build_opener(ProxyHandler({}))
LIMIT = 20000
UPLOAD_LIMIT = 5 * 1024 * 1024
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TYPO = dict(zip(
    "recieve recieved teh adress definately seperate occured becuase freind tommorow accomodate enviroment goverment untill wich sucess wierd neccessary reccomend".split(),
    "receive received the address definitely separate occurred because friend tomorrow accommodate environment government until which success weird necessary recommend".split(),
))
BASE_VERB = dict(zip(
    "slept went ate saw came took wrote made bought gave had was were did ran said spoke left found got played worked finished watched walked".split(),
    "sleep go eat see come take write make buy give have be be do run say speak leave find get play work finish watch walk".split(),
))
RULES = [
    (r"(?:^|[.!?]\s+)(hi|hello|hey)(?=\s+(?:how|what|are|do|can|could|would|is)\b)", "Punctuation", "Add a comma after the greeting.", lambda m: m[1] + ","),
    (r"\bhow\s+(Are|Is|Was|Were)(?=\s+(?:you|he|she|it|they|we)\b)", "Capitalization", "Use lowercase inside the question.", lambda m: m[1].lower()),
    (r"(?:\A\s*|[!?]\s+|(?<!\.)\.\s{1,2}\n?\s*)([a-z][a-z’']*)\b", "Capitalization", "Start the sentence with a capital letter.", lambda m: m[1][0].upper() + m[1][1:]),
    (r"\b(i)\b", "Capitalization", "Capitalize the pronoun I.", lambda m: "I"),
    (r"\b(?:did|can|could|will|would|should|must)\s+(?:(?:i|you|he|she|it|we|they)\s+)?(" + "|".join(BASE_VERB) + r")\b", "Grammar", "Use the base form of the verb after an auxiliary such as did or can.", lambda m: BASE_VERB[m[1].lower()]),
    (r"\b(?:he|she|it)\s+(go|have|do|walk|work|like|play|eat|run|sleep|need|want)\b", "Grammar", "Match the present-tense verb to the singular subject.", lambda m: {"go": "goes", "have": "has", "do": "does"}.get(m[1].lower(), m[1].lower() + "s")),
    (r"\b(?:you|we|they)\s+(is|was|has|does)\b", "Grammar", "Match the verb to the subject.", lambda m: {"is": "are", "was": "were", "has": "have", "does": "do"}[m[1].lower()]),
    (r"\b(dont|doesnt|didnt|cant|couldnt|wouldnt|shouldnt|hasnt|havent|isnt|arent|wasnt|werent)\b", "Punctuation", "Add the apostrophe in the contraction.", lambda m: m[1][:-1] + "'" + m[1][-1]),
    (r"([!?])\1+", "Punctuation", "A single punctuation mark is usually enough.", lambda m: m[1]),
    (r"(?<=\S)([ \t]+)(?=[,;!?])", "Punctuation", "Remove the space before this punctuation mark.", lambda m: ""),
    (r"(?<=[^\s])([ \t]{2,})(?=\S)", "Punctuation", "Use one space between words.", lambda m: " "),

]


TYPO.update({"mesage": "message", "childs": "children", "womans": "women"})
PARTICIPLES = {
    "saw": "seen", "took": "taken", "went": "gone", "wrote": "written",
    "ate": "eaten", "spoke": "spoken", "gave": "given", "drove": "driven",
}
PAST = {"go": "went", "see": "saw", "eat": "ate", "write": "wrote", "take": "took"}
MODAL_VERBS = {
    "sings": "sing", "walks": "walk", "works": "work", "goes": "go",
    "plays": "play", "eats": "eat", "runs": "run", "does": "do", "has": "have",
}
PROGRESSIVE = {"work": "working", "wait": "waiting", "study": "studying", "sleep": "sleeping"}
EXTRA_RULES = [
    (r"\b(?:has|have|had)\s+(" + "|".join(PARTICIPLES) + r")\b", "Use the past participle after have, has, or had.", lambda m: PARTICIPLES[m[1].lower()]),
    (r"\b(?:can|could|will|would|should|must)\s+(" + "|".join(MODAL_VERBS) + r")\b", "Use the base verb after a modal.", lambda m: MODAL_VERBS[m[1].lower()]),
    (r"\b(?:has|have|had)\s+been\s+(" + "|".join(PROGRESSIVE) + r")(?=\s+(?:here|there|since|for|on)\b)", "Use the -ing form in the perfect progressive.", lambda m: PROGRESSIVE[m[1].lower()]),
    (r"\b(?:yesterday|last night|last week),\s+(?:I|you|he|she|we|they)\s+(" + "|".join(PAST) + r")\b", "Use the past tense for this completed action.", lambda m: PAST[m[1].lower()]),
    (r"\b(?:every (?:morning|afternoon|evening|day)|usually),[ \t]+(?-i:[A-Z][a-z]+)\s+(walk|work|eat|go|play|run|sleep)\b", "Use the singular present-tense form with one person.", lambda m: "goes" if m[1].lower() == "go" else m[1].lower() + "s"),
    (r"\b(?:my|our|your|his|her|their)\s+(?:brothers|sisters|parents|friends|children)\s+(goes|walks|works|has|does|is|was)\b", "Use a plural verb here.", lambda m: {"goes":"go","walks":"walk","works":"work","has":"have","does":"do","is":"are","was":"were"}[m[1].lower()]),
    (r"\beach of (?:the|these|those|my|our|their)\s+[\w-]+\s+(have|are|were|do)\b", "The subject each is singular.", lambda m: {"have":"has","are":"is","were":"was","do":"does"}[m[1].lower()]),
    (r"\bthere\s+(is)(?=\s+(?:two|three|four|five|six|seven|eight|nine|several|many)\s+[a-z]+s\b)", "Use are before this plural noun phrase.", lambda m: "are"),
    (r"\bthe news\s+(are|were|have)\b", "News takes a singular verb here.", lambda m: {"are":"is","were":"was","have":"has"}[m[1].lower()]),
    (r"\b(?:these|those)\s+\w+s(?:\s+(?:on|in|under|near)\s+the\s+\w+)?\s+(is|was)\b", "Use the plural verb with these or those.", lambda m: "are" if m[1].lower() == "is" else "were"),
    (r"\b(a)(?=\s+(?:umbrella|apple|orange|egg|hour|hourglass)\b)", "Use an before a vowel sound.", lambda m: "an"),
    (r"\b(an)(?=\s+(?:notebook|book|university|uniform|user|european)\b)", "Use a before a consonant sound.", lambda m: "a"),
    (r"\binterested\s+(on)(?=\s+(?:photography|music|art|science|learning)\b)", "Use interested in for topics and activities.", lambda m: "in"),
    (r"\bdiscuss(?:ed|es|ing)?( about)(?=\s+(?:the|this|that|our|your)\b)", "Use discuss directly before its object.", lambda m: ""),
    (r"\bprefer\s+[a-z]+\s+(than)(?=\s+[a-z]+\b)", "Use prefer X to Y when comparing nouns.", lambda m: "to"),
    (r"\b(more )(?=(?:shorter|longer|better|worse|faster|slower|taller|smaller)\b)", "Use one comparative form.", lambda m: ""),
    (r"\b(?:sing|sings|sang)\s+(beautiful)(?=\s+(?:when|while|during)\b|[.!?])", "Use an adverb to describe how someone sings.", lambda m: "beautifully"),
    (r"\b(your)(?=\s+going to\s+(?:need|be|have|want|see)\b)", "Use you're for you are.", lambda m: "you're"),
    (r"\b(their|there)(?=\s+(?:waiting\s+(?:over|for)|going to\s+(?:bring|see|need|be|have)|trying to\s+\w+)\b)", "Use they're for they are.", lambda m: "they're"),
    (r"\b(it's)(?=\s+(?:own|tail|name|color|colour)\b)", "Use its for possession.", lambda m: "its"),
    (r"\b(its)(?=\s+(?:raining|snowing|getting)\b)", "Use it's for it is.", lambda m: "it's"),
    (r"\b(?:have|has|had|carry|bought|made)\s+(to)(?=\s+(?:many|much|few)\s+\w+)", "Use too to express excess.", lambda m: "too"),
    (r"\bdifferent\s+in\s+(?:color|colour|size|shape)\s+(then)\b", "Use than for a comparison.", lambda m: "than"),
    (r"\b(is|are|was|were|the|and)[ \t]+(\1)\b", "Remove the repeated word.", lambda m: m[1]),
]


LIST_VERBS = {
    "selling": "sell", "making": "make", "writing": "write", "designing": "design",
    "printing": "print", "serving": "serve", "buying": "buy", "organizing": "organize",
}
PARALLEL_LIST = re.compile(
    r"\b(?:planned|intended|agreed|decided|promised) to [a-z]+ [^,.!?\n]+,\s+"
    r"(?P<verb>" + "|".join((*LIST_VERBS, *LIST_VERBS.values())) + r")"
    r" [^,.!?\n]+,\s+and (?:(?P<extra_to>to)[ \t]+)?(?=[a-z]+\b)"
)
SENTENCE_RULES = [
    (
        r"\b(?:I|we|you|he|she|they) (?:finished|completed|wrote|printed|read|checked)"
        r" (?:the|my|our|your|his|her|their) [a-z-]+(?P<edit>,\s+(?P<first>I|we|you|he|she|they))"
        r"(?= (?:sent|submitted|filed|shared|printed|delivered)\b)",
        "Add and after the comma to join the two complete clauses.",
        lambda m: ", and " + m["first"],
    ),
    (
        r"\b(?:stopped working|broke down|ran out of [a-z]+|shut down)"
        r"(?P<edit>[ \t]+(?P<first>we|they|he|she|I|you))"
        r"(?= (?:had to|needed to|decided to|could not|couldn't)\b)",
        "Add a semicolon between the two complete clauses.",
        lambda m: "; " + m["first"],
    ),
]


TIME_BEFORE_SO = re.compile(
    r"(?<=\d )([ap]\.m\.?[ \t]*,[ \t]*so)(?=\s+(?:arrive|leave|come|be|get|allow)\b)",
    re.IGNORECASE,
)
PUNCTUATION_RULES = [
    (
        r"(?:\A\s*|(?<=[.!?])\s+)(Yes|No)(?=\s+(?:I|you|he|she|we|they|it)\b)",
        "Add a comma after the opening response.",
        lambda m: m[1] + ",",
    ),
    (
        r"(?:\A\s*|(?<=[.!?])\s+)([A-Z][a-z]+)(?=\s+please\s+(?:close|open|help|send|bring|check|wait|call|read|stop|tell|look|come|take|give)\b)",
        "Use a comma after the name of the person being addressed.",
        lambda m: m[1] + ",",
    ),
    (
        r"\b([A-Za-z]+;)(?=[ \t]+because\s+(?:I|you|he|she|it|we|they|the)\b)",
        "Remove the semicolon before the dependent clause.",
        lambda m: m[1][:-1],
    ),
    (
        r"(?:\A\s*|(?<=[.!?])\s+)(?:What|Where|When|Why|How)\s+"
        r"(?:[a-z]+\s+){0,3}(?:does|do|did|is|are|was|were|can|could|will|would|should)\s+"
        r"[^.!?\n]+?([A-Za-z]+\.)(?![.\w])",
        "End this direct question with a question mark.",
        lambda m: m[1][:-1] + "?",
    ),
    (
        r"\b(?:packed|bought|brought|ordered|included|listed|served)(:)(?=[ \t]+[a-z][^:.!?;\n]*,)",
        "Remove the colon between the verb and its list of objects.",
        lambda m: "",
    ),
    (
        r'\b(?:asked|inquired),[ \t]+"(?:Where|When|Why|What|Who|How) [^"!?\n]+(\?)(?=[ \t]+[A-Z])',
        "Close the quotation after the quoted question.",
        lambda m: '?"',
    ),

]


def match_case(replacement, original):
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def proofread(text, variant):
    # Browser selections count UTF-16 code units. Convert Python indices once.
    units = [0]
    for char in text:
        units.append(units[-1] + (2 if ord(char) > 0xFFFF else 1))
    char_at = {offset: index for index, offset in enumerate(units)}
    found = []

    def offer(start, end, category, reason, replacements):
        replacement_list = list(dict.fromkeys(replacements))
        found.append(dict(start=start, end=end, category=category,
                          reason=reason, replacements=replacement_list[:6]))

    time_breaks = list(TIME_BEFORE_SO.finditer(text))
    for match in time_breaks:
        start, end = match.span(1)
        offer(units[start], units[end], "Punctuation",
              "Finish the time abbreviation and remove the comma.",
              [match[1][:3] + ". so"])

    for index, (pattern, category, reason, fix) in enumerate(RULES):
        flags = 0 if index in (1, 2, 3, 8, 9, 10) else re.IGNORECASE
        for match in re.finditer(pattern, text, flags):
            start, end = (match.span() if index == 8 else match.span(1))
            if index in (9, 10) and any(
                time_break.start(1) <= start and end <= time_break.end(1)
                for time_break in time_breaks
            ):
                continue
            if index == 2 and re.search(r"(?i)\b(?:[ap]\.m|mr|mrs|ms|dr|prof|jr|sr|e\.g|i\.e)\.[ \t]*$", text[max(0, start - 20):start]):
                continue
            replacement = fix(match)
            if index == 0 and replacement[0].islower():
                offer(units[start], units[end], category,
                      "Capitalize the greeting and add a comma.",
                      [replacement[0].upper() + replacement[1:]])
                continue
            if index == 2 and any(
                item["start"] == units[start] and item["end"] == units[end]
                and item["reason"] == "Capitalize the greeting and add a comma."
                for item in found
            ):
                continue
            offer(units[start], units[end], category, reason, [replacement])
            if index == 10:
                before = re.search(r"[^\W_]+$", text[:start])
                after = re.match(r"[^\W_]+", text[end:])
                if before and after:
                    found[-1]["highlights"] = [[units[before.start()], units[end + after.end()]]]


    for pattern, reason, fix in PUNCTUATION_RULES:
        for match in re.finditer(pattern, text):
            if reason == "Close the quotation after the quoted question." and text.count('"') % 2 == 0:
                continue
            start, end = match.span(1)
            offer(units[start], units[end], "Punctuation", reason, [fix(match)])

    for match in re.finditer(
        r"\b(explain(?:ed|s)?)[ \t]+(me|him|her|us|them)[ \t]+"
        r"((?:the|this|that|these|those|your|our|their)[ \t]+[a-z]+)\b",
        text, re.IGNORECASE,
    ):
        start, end = match.start(2), match.end(3)
        offer(units[start], units[end], "Grammar",
              "Put the thing being explained before the recipient.",
              [match[3] + " to " + match[2]])
        found[-1]["highlights"] = [[units[start], units[match.end(2)]]]

    for pattern, reason, fix in EXTRA_RULES:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            start, end = match.span(1) if match.lastindex == 1 else match.span()
            replacement = match_case(fix(match), text[start:end])
            offer(units[start], units[end], "Grammar", reason, [replacement])

    for match in PARALLEL_LIST.finditer(text):
        verb = match["verb"]
        if verb in LIST_VERBS:
            start, end = match.span("verb")
            replacement = LIST_VERBS[verb]
            offer(units[start], units[end], "Grammar",
                  "Use the base verb to match the other actions in the list.", [replacement])
            found[-1]["apply_label"] = replacement
        if match["extra_to"]:
            start, end = match.span("extra_to")
            offer(units[start], units[match.end()], "Grammar",
                  "The first to can apply to all three actions.", [""])
            found[-1]["highlights"] = [[units[start], units[end]]]

    for pattern, reason, fix in SENTENCE_RULES:
        for match in re.finditer(pattern, text):
            start, end = match.span("edit")
            offer(units[start], units[end], "Grammar", reason, [fix(match)])
            found[-1]["highlights"] = [
                [units[match.start(name)], units[match.end(name)]]
                for name in ("first", "second") if name in match.groupdict()
            ]

    for match in re.finditer(r"\b[A-Za-z]+\b", text):
        word = match[0]
        correction = TYPO.get(word.lower())
        if correction:
            offer(units[match.start()], units[match.end()], "Spelling",
                  "Check the spelling of this word.", [match_case(correction, word)])

    preferred_reasons = {
        "Capitalize the greeting and add a comma.",
        "Finish the time abbreviation and remove the comma.",
        "Add and after the comma to join the two complete clauses.",
        "Add a semicolon between the two complete clauses.",
        "Put the thing being explained before the recipient.",
    }
    built_in_ranges = {
        (item["start"], item["end"]) for item in found if item["replacements"]
    }
    preferred = [item for item in found if item["reason"] in preferred_reasons]
    endpoint = os.getenv("LANGUAGETOOL_URL", DEFAULT_CHECK_URL)
    status = "Built-in checks"
    if endpoint and text.strip():
        request = Request(endpoint, urlencode({"text": text, "language": variant}).encode())
        try:
            open_request = LOCAL_HTTP.open if endpoint == DEFAULT_CHECK_URL else urlopen
            with open_request(request, timeout=5) as response:
                matches = json.load(response)["matches"]
            for match in matches:
                start = match["offset"]
                end = start + match["length"]
                if start not in char_at or end not in char_at or start > end:
                    continue
                rule = match["rule"]
                # Prefer fixing the verb when a singular article supports this/that.
                if rule.get("id") == "THIS_NNS" and re.match(
                    r"(?:this|that)\s+are\s+an?\b",
                    text[char_at[start]:],
                    re.IGNORECASE,
                ):
                    continue
                if (start, end) in built_in_ranges or any(
                    item["start"] <= start <= end <= item["end"] for item in preferred
                ):
                    continue
                rule_type = rule.get("issueType")
                group = rule.get("category", {}).get("id", "")
                category = {
                    "misspelling": "Spelling", "typographical": "Punctuation",
                    "whitespace": "Punctuation", "style": "Clarity",
                    "register": "Delivery", "uncategorized": "Other",
                }.get(rule_type, "Grammar")
                if category in ("Clarity", "Delivery", "Other"):
                    continue
                if group == "CASING" or "UPPERCASE" in rule.get("id", ""):
                    category = "Capitalization"
                elif group == "PUNCTUATION":
                    category = "Punctuation"
                replacements = [entry["value"] for entry in match["replacements"]]
                original = text[char_at[start]:char_at[end]]
                message = match["message"]
                if category == "Spelling" and replacements:
                    best = replacements[0]
                    if original.islower() and best != original and best.lower() == original:
                        category = "Capitalization"
                        message = "Capitalize this word."
                        replacements = [best]
                offer(start, end, category, message, replacements)
            status = "LanguageTool active · supplemented by built-in checks"
        except (URLError, TimeoutError, ValueError, KeyError, TypeError):
            status = "LanguageTool unavailable · showing built-in checks"

    unique = {}
    for item in found:
        start, end = item["start"], item["end"]
        original = text[char_at[start]:char_at[end]]
        item["replacements"] = [
            replacement for replacement in item["replacements"] if replacement != original
        ][:4 if item["category"] == "Spelling" else 1]
        if not item["replacements"]:
            continue
        key = (start, end)
        previous = unique.get(key)
        if previous is None:
            unique[key] = item
        elif previous["category"] == item["category"] == "Spelling":
            previous["replacements"] = list(dict.fromkeys(
                previous["replacements"] + item["replacements"]
            ))[:4]
    return {"issues": sorted(unique.values(), key=lambda item: (item["start"], item["end"])),
            "engine": status}


def import_document(data, kind):
    if kind == "txt":
        text = data.decode("utf-8-sig")
    else:
        with ZipFile(BytesIO(data)) as archive:
            document = archive.getinfo("word/document.xml")
            if document.file_size > UPLOAD_LIMIT:
                raise ValueError("The Word document is too large to open.")
            root = ElementTree.fromstring(archive.read(document))
        paragraphs = []
        for paragraph in root.iter(WORD_NS + "p"):
            parts = []
            for node in paragraph.iter():
                if node.tag == WORD_NS + "t":
                    parts.append(node.text or "")
                elif node.tag == WORD_NS + "tab":
                    parts.append("\t")
                elif node.tag in (WORD_NS + "br", WORD_NS + "cr"):
                    parts.append("\n")
            paragraphs.append("".join(parts))
        text = "\n".join(paragraphs)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ValueError("This document has no text to proofread.")
    if len(text.encode("utf-16-le")) // 2 > LIMIT:
        raise ValueError("Use a document with up to 20,000 characters.")
    return text


class Handler(BaseHTTPRequestHandler):
    def send_body(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.send_body(json.dumps(payload).encode(), "application/json", status)

    def do_GET(self):
        assets = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                  "/style.css": ("style.css", "text/css")}
        if self.path not in assets:
            self.send_error(404)
            return
        name, content_type = assets[self.path]
        self.send_body((ROOT / name).read_bytes(), content_type + "; charset=utf-8")

    def do_POST(self):
        if self.path in ("/import/txt", "/import/docx"):
            self.handle_import(self.path.rsplit("/", 1)[1])
            return
        if self.path != "/check":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 300000:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            text, variant = data["text"], data["variant"]
            if not isinstance(text, str) or variant not in ("en-US", "en-GB"):
                raise ValueError()
            if len(text) > LIMIT:
                self.send_json({"error": "Use at most 20,000 characters per draft."}, 413)
                return
        except (ValueError, TypeError, KeyError):
            self.send_json({"error": "Invalid check request."}, 400)
            return
        self.send_json(proofread(text, variant))


    def handle_import(self, kind):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= UPLOAD_LIMIT:
                raise ValueError("Choose a nonempty file up to 5 MB.")
            text = import_document(self.rfile.read(length), kind)
        except UnicodeError:
            self.send_json({"error": "Save the text file as UTF-8 and try again."}, 400)
            return
        except (BadZipFile, ElementTree.ParseError, KeyError, RuntimeError, NotImplementedError):
            self.send_json({"error": "Could not read this Word document. Try a .docx or .txt file."}, 400)
            return
        except ValueError as error:
            self.send_json({"error": str(error)}, 400)
            return
        self.send_json({"text": text})


def local_checker_ready():
    try:
        with LOCAL_HTTP.open("http://127.0.0.1:8081/v2/languages", timeout=0.5) as response:
            return isinstance(json.load(response), list)
    except (OSError, ValueError):
        return False


@contextmanager
def local_checker():
    """Reuse an existing local checker or start one for this app session."""
    process = None
    try:
        if "LANGUAGETOOL_URL" not in os.environ and not local_checker_ready():
            server = shutil.which("languagetool-server")
            if not server and Path("/opt/homebrew/bin/languagetool-server").is_file():
                server = "/opt/homebrew/bin/languagetool-server"
            if server:
                print("Starting the local LanguageTool checker…", flush=True)
                try:
                    process = subprocess.Popen(
                        [server, "--port", "8081"], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    deadline = time.monotonic() + 15
                    while process.poll() is None and time.monotonic() < deadline:
                        if local_checker_ready():
                            break
                        time.sleep(0.25)
                except OSError:
                    print("Couldn't start LanguageTool. Using built-in checks.", flush=True)
        yield
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the local Proofread app.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        try:
            with local_checker():
                print(f"Open http://127.0.0.1:{args.port} in your browser.", flush=True)
                server.serve_forever()
        except KeyboardInterrupt:
            pass
