"""Static checks of the Angular sources: translation coverage and colour contrast.

Browser automation is not allowed in this project, so these checks read the
sources directly; the manual checklist in docs/MANUAL_TESTS.md covers the rest.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
I18N = (ROOT / "frontend/src/i18n.ts").read_text()
MAIN = (ROOT / "frontend/src/main.ts").read_text()


def backend_messages() -> set[str]:
    messages: set[str] = set()
    for path in (ROOT / "backend").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                for arg in node.exc.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        messages.add(arg.value)
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == "error"
                        and isinstance(value, ast.Constant)
                    ):
                        messages.add(value.value)
            if isinstance(node, ast.JoinedStr):
                parts = [
                    part.value
                    for part in node.values
                    if isinstance(part, ast.Constant)
                ]
                if parts and parts[0] == "Ligne ":
                    messages.add(parts[-1].removeprefix(" : "))
    return messages


def english_keys() -> set[str]:
    block = I18N.split("SERVER_MESSAGES_EN", 1)[1].split("};", 1)[0]
    return set(re.findall(r"^\s*'([^']+)':", block, re.MULTILINE))


def test_every_backend_message_has_an_english_translation() -> None:
    messages = backend_messages()
    assert len(messages) > 40
    assert messages <= english_keys(), sorted(messages - english_keys())


def column_warning_samples() -> list[str]:
    """Render each backend "Colonne ..." f-string with sample values."""
    samples = []
    for path in (ROOT / "backend").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.JoinedStr):
                first = node.values[0]
                if isinstance(first, ast.Constant) and str(first.value).startswith(
                    "Colonne"
                ):
                    samples.append("".join(
                        part.value if isinstance(part, ast.Constant) else "J"
                        for part in node.values
                    ))
    return samples


def test_column_warnings_have_an_english_pattern() -> None:
    samples = column_warning_samples()
    assert len(samples) == 2
    patterns = [
        re.compile(pattern)
        for pattern in re.findall(
            r"^const \w+ = /(\^Colonne.+\$)/;$", I18N, re.MULTILINE
        )
    ]
    for sample in samples:
        assert any(p.fullmatch(sample) for p in patterns), sample


def test_french_and_english_catalogues_have_the_same_keys() -> None:
    def keys(name: str) -> list[str]:
        start = I18N.index(f"const {name}")
        body = I18N[start : I18N.index("\n};", start)]
        return re.findall(r"^\s{2}(\w+):", body, re.MULTILINE)

    assert keys("fr") == keys("en")
    used = set(re.findall(r"\bt\('(\w+)'", MAIN)) | set(
        re.findall(r"key: '(\w+)'", MAIN)
    )
    assert used <= set(keys("fr")), sorted(used - set(keys("fr")))


def test_no_translation_is_empty() -> None:
    """#9 review: an empty value passed the catalogue test unnoticed."""
    empty = re.findall(r"^\s{2}(\w+):\s*(?:''|\"\"|``)\s*,", I18N, re.MULTILINE)
    assert not empty, empty


def test_live_regions_exist_before_their_content() -> None:
    """#9 review: a live region created together with its message is often not
    announced; the container stays in the page and only its content changes."""
    regions = re.findall(r"<(\w+) role=\"(?:alert|status)\"([^>]*)>", MAIN)
    # Every live region is a persistent "live" container placed outside any
    # @if, except the always-rendered list summary (#40 review: the regex used
    # to see only a role right after an @if).
    loose = [r for r in regions if r != ("div", ' class="live"') and r[0] != "span"]
    assert not loose, loose
    # The import warnings region no longer appears together with the preview.
    warnings = (
        '<div role="status" class="live">'
        "@if (previewToken() && previewWarnings()"
    )
    assert warnings in MAIN
    assert MAIN.count('class="live"') == 15


def palette(selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\{(--[^}]+)\}", MAIN)
    assert block, selector
    return dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6})", block.group(1)))


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


TEXT_PAIRS = [
    ("text", "bg"), ("text", "surface"), ("muted", "surface"),
    ("muted", "surface-2"), ("muted", "bg"), ("accent", "surface"),
    ("link", "surface"), ("on-primary", "primary"), ("error", "surface"),
    ("badge-text", "badge"), ("allowed-text", "allowed"),
    ("warning-text", "warning-bg"),
]
UI_PAIRS = [
    ("field-border", "surface"),
    ("focus", "surface"),
    ("focus", "bg"),
    ("danger-border", "surface"),  # #9 review: the delete button outline
]


def test_light_and_dark_themes_meet_wcag_aa_contrast() -> None:
    themes = {
        "light": palette(":host"),
        "dark": palette(":host([data-theme=dark])"),
        "system dark": palette(":host([data-theme=system])"),
    }
    assert themes["dark"] == themes["system dark"]
    failures = [
        f"{theme} {fg}/{bg} {contrast(colours[fg], colours[bg]):.2f}"
        for theme, colours in themes.items()
        for pairs, minimum in ((TEXT_PAIRS, 4.5), (UI_PAIRS, 3.0))
        for fg, bg in pairs
        if contrast(colours[fg], colours[bg]) < minimum
    ]
    assert not failures, failures


def test_accessibility_landmarks_are_present() -> None:
    assert 'class="skip" href="#main"' in MAIN
    assert '<main id="main" tabindex="-1">' in MAIN
    assert "<caption" in MAIN
    assert MAIN.count('scope="col"') == 6
    assert "document.documentElement.lang" in MAIN


def method_body(name: str) -> str:
    """Source of one component method, up to the next member declaration."""
    start = next(
        MAIN.index(f"  {prefix}{name}(")
        for prefix in ("", "async ", "private async ")
        if f"  {prefix}{name}(" in MAIN
    )
    member = r"\n  (?:async |get |readonly |private (?:async )?|/\*\*)?\w+\("
    end = re.search(member, MAIN[start + 3 :])
    return MAIN[start : start + 3 + (end.start() if end else len(MAIN))]


def test_a_prepared_message_survives_reloads_until_recorded_or_discarded() -> None:
    """#13 review: a refresh after an import, restore, delete or lift must not
    discard a message the user may already have sent; only record or discard."""
    assert "prepared.set(null)" not in method_body("load")
    for name in ("toggle", "setMailLimit", "setPhoneClause"):
        assert "if (this.mailBusy() || this.prepared()) return;" in method_body(
            name
        ) or "if (this.prepared()) return;" in method_body(name), name
    copy = method_body("copyMail")
    assert "prepareMail" not in copy and "this.prepared()" in copy
    discard = method_body("discardMail")
    # #40 review: the server lock is released before the message is cleared.
    assert discard.index("/api/manual-mail/discard") < discard.index(
        "prepared.set(null)"
    )
    assert "mailBusy.set(true)" in discard and "discardRetry" in discard
    # A reload resumes the pending message from the token kept in the tab.
    assert "resumeMail()" in method_body("constructor")
    resume = method_body("resumeMail")
    assert "/api/manual-mail/resume" in resume
    # #42 Codex review: only a definitive 400 forgets the token; a transient
    # failure (5xx, interrupted body, network) keeps it for the next reload.
    forget = resume.index("keepPendingToken(null)")
    assert "response.status === 400 && error" in resume[:forget][-120:]
    assert resume.count("keepPendingToken(null)") == 1
    assert "resumeRetry" in resume.split("catch")[-1]
    assert "keepPendingToken(value.token)" in method_body("prepareMail")
    assert "keepPendingToken(null)" in method_body("recordMail")
    assert "!!prepared()" in MAIN  # selection controls are locked meanwhile
