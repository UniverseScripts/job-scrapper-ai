import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from links import classify, find_links, resolve  # noqa: E402

# Post shapes below come from real "Who is hiring?" posts checked by hand on 2026-12-24.
# Text is shortened and email addresses are replaced with example.com ones.
FILLER = "We build software with a small senior team and care about quality. " * 25


def a(url):
    """A link the way the HN API returns it: escaped href, display text cut short."""
    escaped = url.replace("&", "&amp;").replace("/", "&#x2F;")
    return f'<a href="{escaped}" rel="nofollow">{escaped[:40]}...</a>'


def test_apply_link_after_the_model_cutoff_is_found():
    text = f"Chronograph | Platform Engineer<p>{FILLER}<p>If interested, apply here: {a('https://grnh.se/1pm4u2ys7us')}"
    assert text.index("grnh.se") > 1200

    assert resolve(text, None) == {
        "application_url": "https://grnh.se/1pm4u2ys7us",
        "apply_method": "link",
        "company_url": None,
    }


def test_apply_link_beats_an_earlier_homepage():
    text = (
        f"Bitonic | Sysops Engineer | {a('https://bitonic.nl/')}<p>{FILLER}"
        f"<p>View full vacancy and apply here: {a('https://bitonic.homerun.co/sysops-engineer-2/en')}"
    )
    assert resolve(text, None)["application_url"] == "https://bitonic.homerun.co/sysops-engineer-2/en"
    # The model often answered with the homepage because it was the only link it could see.
    assert resolve(text, "https://bitonic.nl")["application_url"] == "https://bitonic.homerun.co/sysops-engineer-2/en"


def test_link_next_to_apply_beats_an_earlier_role_link():
    text = (
        f"Common Prefix | Engineer<p>Most of our work is open: {a('https://github.com/commonprefix')}"
        f"<p>Role: {a('https://commonprefix.notion.site/swe-folk-bedrock')}"
        f"<p>Apply (we only review applications sent through this form; NO recruiters): "
        f"{a('https://commonprefix.notion.site/2b7bf672de828051b53cdd37811f0d0a')}"
    )
    assert resolve(text, None)["application_url"] == "https://commonprefix.notion.site/2b7bf672de828051b53cdd37811f0d0a"


def test_blog_and_newsletter_links_are_not_apply_links():
    text = (
        f"Ashby | Product Engineers<p>{a('https://www.ashbyhq.com/blog/engineering/ai-ashby-engineering')}"
        f"<p>{a('https://nextplayso.substack.com/p/should-you-join-ashby')}"
        f"<p>Full list of open roles: {a('https://www.ashbyhq.com/careers?utm_source=HNwhoshiring')}"
    )
    assert resolve(text, None)["application_url"] == "https://www.ashbyhq.com/careers?utm_source=HNwhoshiring"


def test_model_link_is_kept_when_it_is_in_the_post():
    text = (
        f"Reframe | Several roles<p>All jobs: {a('https://jobs.ashbyhq.com/reframesystems')}"
        f"<p>Firmware: {a('https://jobs.ashbyhq.com/reframesystems/799455e3')}"
    )
    assert resolve(text, "https://jobs.ashbyhq.com/reframesystems/799455e3")["application_url"].endswith("/799455e3")


def test_model_link_on_an_unrecognised_page_is_kept():
    text = f"MyDataValue | Founding Engineer<p>Details {a('https://www.mydatavalue.com/founding-product-engineer/')}"

    assert resolve(text, None)["application_url"] is None
    kept = resolve(text, "https://www.mydatavalue.com/founding-product-engineer")
    assert kept["application_url"] == "https://www.mydatavalue.com/founding-product-engineer/"
    assert kept["apply_method"] == "link"


def test_model_link_cut_mid_address_is_restored():
    text = (
        f"Pagelove | Two roles<p>{a('https://ats.pagelove.com/roles/designer/')}"
        f"<p>{a('https://ats.pagelove.com/roles/founding-software-engineer/')}"
    )
    fixed = resolve(text, "https://ats.pagelove.com/roles/founding-software-engin")
    assert fixed["application_url"] == "https://ats.pagelove.com/roles/founding-software-engineer/"


def test_model_link_that_is_not_in_the_post_is_dropped():
    text = f"Scorecard | Engineer<p>{a('https://jobs.ashbyhq.com/scorecard/51abb435')}"
    assert resolve(text, "https://www.scorecard.io/careers/software-engineer")["application_url"] == (
        "https://jobs.ashbyhq.com/scorecard/51abb435"
    )
    assert resolve("Plainwork | Engineer | Remote", "https://www.plainwork.website/")["application_url"] is None


def test_homepage_only_goes_to_company_url():
    text = f"CoVar | Durham, NC | {a('https://covar.com/')} | Full-time<p>Visit covar.com for our current openings!"

    assert resolve(text, "https://covar.com") == {
        "application_url": None,
        "apply_method": "homepage",
        "company_url": "https://covar.com/",
    }


def test_email_post_is_marked_without_publishing_the_address():
    text = f"Anterior | Engineers | {a('https://anterior.app')}<p>Apply: hiring@example.com with your CV"

    result = resolve(text, "mailto:hiring@example.com")

    assert result == {"application_url": None, "apply_method": "email", "company_url": "https://anterior.app"}


@pytest.mark.parametrize("contact", [
    "work [at] example.com",
    "work (at) example (dot) com",
    "work at example dot com",
    "me. Email: sasan at example.ai with anything relevant",
    "someone26 at gmail.com",
])
def test_disguised_email_is_recognised(contact):
    assert resolve(f"Acme | Engineer | Remote<p>Write to {contact}", None)["apply_method"] == "email"


@pytest.mark.parametrize("sentence", [
    "Join the engineers at Acme. We are growing.",
    "Follow @acme for news.",
    "Contact us at example.com for more.",
    "Have a look at example.com first.",
])
def test_ordinary_sentence_is_not_an_email(sentence):
    assert resolve(f"Acme | Engineer | Remote<p>{sentence}", None)["apply_method"] == "none"


def test_post_without_any_contact_is_none():
    assert resolve("Four characters more in the description is all we ask", None) == {
        "application_url": None,
        "apply_method": "none",
        "company_url": None,
    }


def test_profile_links_are_never_apply_links():
    text = f"I'm a full-stack engineer<p>LinkedIn: {a('https://www.linkedin.com/in/someone')}"
    assert resolve(text, "https://www.linkedin.com/in/someone")["application_url"] is None


def test_chat_invites_are_not_apply_links():
    text = f"Trusty | Engineer<p>Chat with us: {a('https://trustytech.zulipchat.com/join/h5usqnt2bet7/')}"
    assert resolve(text, None)["application_url"] is None


def test_link_typed_as_plain_text_is_found():
    text = "Axmed | AI Engineer | Remote<p>Apply at axmed.teamtailor.com&#x2F;jobs&#x2F;8175859-ai-engineer."
    assert resolve(text, None)["application_url"] == "https://axmed.teamtailor.com/jobs/8175859-ai-engineer"


def test_only_web_links_are_returned():
    text = '<a href="javascript:alert(1)">apply</a> <a href="ftp:&#x2F;&#x2F;example.com&#x2F;jobs">apply</a>'
    assert find_links(text) == []


def test_resolving_twice_changes_nothing():
    posts = [
        f"A | {a('https://a.com')}<p>{a('https://a.com/careers')}",
        f"B | {a('https://b.com')}<p>Mail b@example.com",
        "C | nothing here",
    ]
    for text in posts:
        first = resolve(text, "https://a.com")
        assert resolve(text, first["application_url"]) == first


@pytest.mark.parametrize("url,kind", [
    ("https://job-boards.greenhouse.io/oklo/jobs/4018702004", "apply"),
    ("https://www.linkedin.com/jobs/view/4468585742/", "apply"),
    ("https://www.linkedin.com/company/runplutus/jobs/", "apply"),
    ("https://jobs.ml6.eu/", "apply"),
    ("https://acme.breezy.hr/", "apply"),
    ("https://forms.gle/tZwq7j2Ldwcas1wb7", "apply"),
    ("https://example.com/en", "homepage"),
    ("https://example.com", "homepage"),
    ("https://example.com/product", "page"),
    ("https://www.youtube.com/watch?v=nFWQArUkd5I", "other"),
])
def test_classify(url, kind):
    assert classify(url) == kind
