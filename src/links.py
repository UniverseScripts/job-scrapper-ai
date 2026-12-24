"""Finds the apply link of a Hacker News job post with plain code, without a model call.

The model only sees the first 1,200 characters of a post, and most missing apply links come after
that. This module reads the whole post, so it costs no tokens.
"""
import html
import re
from typing import Dict, List, NamedTuple, Optional
from urllib.parse import unquote, urlsplit

# Job boards and form tools: any page on these is a place to apply.
JOB_BOARD_HOSTS = (
    "applicantstack.com", "applytojob.com", "ashbyhq.com", "bamboohr.com", "breezy.hr", "careerpuck.com",
    "comeet.com", "dover.com", "factorialhr.com", "forms.gle", "freshteam.com", "gem.com", "greenhouse.io",
    "grnh.se", "homerun.co", "icims.com", "jazz.co", "jobscore.com", "jobvite.com", "join.com", "kula.ai",
    "lever.co", "myworkdayjobs.com", "notion.site", "paylocity.com", "personio.com", "personio.de",
    "pinpointhq.com", "polymer.co", "recruitee.com", "rippling.com", "smartrecruiters.com", "tally.so",
    "teamtailor.com", "trinethire.com", "typeform.com", "ultipro.com", "welcometothejungle.com",
    "wellfound.com", "workable.com", "workatastartup.com", "zohorecruit.com",
)

# Profiles, videos, news and social sites: never a place to apply.
OTHER_HOSTS = (
    "apple.com", "arxiv.org", "bloomberg.com", "crunchbase.com", "discord.gg", "facebook.com", "forbes.com",
    "glassdoor.com", "instagram.com", "medium.com", "news.ycombinator.com", "nytimes.com",
    "play.google.com", "substack.com", "t.me", "techcrunch.com", "twitter.com", "wikipedia.org", "wsj.com",
    "x.com", "youtu.be", "youtube.com",
)

JOB_PATH = re.compile(
    r"(?:^|[/._-])(?:jobs?|careers?|apply|applications?|positions?|openings?|open-roles|vacanc\w*|hiring|"
    r"join(?:-us|us)?|roles?|recruit\w*|work-with-us|work-at|opportunit\w*|karriere|stellen\w*)(?:$|[/._-])",
    re.IGNORECASE,
)
JOB_SUBDOMAIN = re.compile(r"(?:jobs?|careers?|apply|hiring|join|recruiting)\.")
LANGUAGE_PATH = re.compile(r"[a-z]{2}(?:-[a-z]{2})?", re.IGNORECASE)

# "apply here:", "Applications:" and the like, in the same sentence just before the link.
APPLY_CONTEXT = re.compile(r"\b(?:apply|applying|applications?)\b[^.!?]*$", re.IGNORECASE)
CONTEXT_CHARS = 70

EMAIL = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|[\w.+-]+\s*[\[({<]\s*at\s*[\])}>]\s*[\w-]+\s*(?:\.|[\[({<]\s*dot\s*[\])}>]|\bdot\b)\s*[a-z]{2,}"
    r"|[\w.+-]+ at [\w-]+ dot [a-z]{2,}"
    # "name at acme.com" counts only right after a word such as "email", and not "contact us at acme.com".
    r"|[\w.+-]+ at gmail\.com"
    r"|\b(?:e-?mail|reach out|contact)\b[^\n]{0,40}?\b(?!(?:us|me|out|here|directly|team) )[\w.+-]+ at [\w-]+(?:\.[a-z]{2,})+",
    re.IGNORECASE,
)

ANCHOR = re.compile(r'<a\s[^>]*?href="([^"]*)"[^>]*>.*?</a>', re.IGNORECASE | re.DOTALL)
# After _flatten(): a linked address between markers, or an address typed as plain text.
ADDRESS = re.compile(
    "\x02([^\x03]*)\x03"
    r"|(?<![\w@./-])((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s<>\"')\],\x02]*)?)",
    re.IGNORECASE,
)


class Link(NamedTuple):
    url: str
    kind: str      # "apply", "homepage", "page" (unknown page) or "other"; see classify()
    linked: bool   # False when the address was typed as plain text
    context: str   # the text just before it, on the same line


def _flatten(text: str) -> str:
    """Turns HN comment HTML into plain text, keeping each link's full address between markers."""
    text = ANCHOR.sub("\x02\\1\x03", text)
    text = re.sub(r"<p>|<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def _on_host(host: str, domains) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def _key(url: str) -> str:
    """The part of an address that matters when comparing two of them."""
    return re.sub(r"^https?://(?:www\.)?", "", unquote(html.unescape(url.strip())), flags=re.IGNORECASE).rstrip("/").lower()


def classify(url: str, context: str = "") -> str:
    """Sorts a link into "apply" (apply or careers page), "homepage", "page" (unknown) or "other"."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    path = parts.path.strip("/")

    if _on_host(host, ("linkedin.com",)):
        return "apply" if "jobs" in path.split("/") else "other"
    if "/join/" in parts.path or _on_host(host, OTHER_HOSTS):  # /join/ is a chat invite.
        return "other"
    if not path or LANGUAGE_PATH.fullmatch(path):
        # acme.breezy.hr is Acme's job board; breezy.hr is Breezy's own homepage.
        own_board = _on_host(host, JOB_BOARD_HOSTS) and host not in JOB_BOARD_HOSTS
        return "apply" if own_board or JOB_SUBDOMAIN.match(host) else "homepage"
    if path.split("/")[0] == "blog":
        return "page"
    if host == "ashbyhq.com":  # Ashby's own site; its customers' job boards are on jobs.ashbyhq.com.
        return "apply" if JOB_PATH.search(path) else "page"
    if host == "docs.google.com" and path.startswith("forms"):
        return "apply"
    if _on_host(host, JOB_BOARD_HOSTS) or JOB_SUBDOMAIN.match(host) or JOB_PATH.search(path):
        return "apply"
    return "apply" if APPLY_CONTEXT.search(context) else "page"


def find_links(text: str) -> List[Link]:
    """Every web address in a post, in order, including ones typed as plain text."""
    flat = _flatten(text)
    links = []
    for match in ADDRESS.finditer(flat):
        linked = match.group(1) is not None
        url = match.group(1).strip() if linked else match.group(2).rstrip(".,;:!?")
        if not linked and "://" not in url:
            url = "https://" + url
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
            continue
        line = flat[:match.start()].rsplit("\n", 1)[-1]
        context = re.sub(r"[\x02\x03]", " ", line)[-CONTEXT_CHARS:]
        # Plain text such as "Node.js/React" looks like an address, so it must qualify on its own.
        links.append(Link(url, classify(url, context if linked else ""), linked, context))
    return links


def _match_model_link(links: List[Link], model_url: str) -> Optional[Link]:
    """The post's own copy of the link the model returned, or None if the post doesn't have it.

    A link that straddles the cut-off reaches the model incomplete, so a link that starts with the
    model's answer counts as the same one.
    """
    wanted = _key(model_url)
    if not wanted:
        return None
    usable = [link for link in links if link.kind in ("apply", "page")]
    for link in usable:
        if _key(link.url) == wanted:
            return link
    if "/" in wanted:
        for link in usable:
            if _key(link.url).startswith(wanted):
                return link
    return None


def resolve(text: str, model_url: Optional[str]) -> Dict[str, Optional[str]]:
    """Decides what a row says about applying: application_url, apply_method and company_url.

    apply_method is "link", "email", "homepage" or "none". The email address itself is not returned:
    the dataset is public, and readers can open the HN post.
    """
    links = find_links(text)
    chosen = _match_model_link(links, model_url) if isinstance(model_url, str) else None
    if chosen is None:
        apply_links = [link for link in links if link.kind == "apply"]
        next_to_apply = [link for link in apply_links if APPLY_CONTEXT.search(link.context)]
        chosen = next(iter(next_to_apply or apply_links), None)
    if chosen:
        return {"application_url": chosen.url, "apply_method": "link", "company_url": None}

    homepage = next((link.url for link in links if link.kind == "homepage" and link.linked), None)
    if EMAIL.search(_flatten(text)):
        method = "email"
    else:
        method = "homepage" if homepage else "none"
    return {"application_url": None, "apply_method": method, "company_url": homepage}
