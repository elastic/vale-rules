#!/usr/bin/env python3
"""Run focused regression tests for local Vale rules."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "rule-tests" / "fixtures"
DEFAULT_CONFIG = REPO_ROOT / ".vale.ini"

ALL_RULES_EXPECTED = {
    "Elastic.Accessibility": [(12, "a victim of")],
    "Elastic.Articles": [(16, "a FAQ")],
    "Elastic.BritishSpellings": [(20, "optimise")],
    "Elastic.Clone": [(22, "Clone")],
    "Elastic.ConflictMarkers": [(28, "<<<<<<< HEAD")],
    "Elastic.DeviceAgnosticism": [(36, "tap")],
    "Elastic.Dimensions": [(40, "1920 x 1080")],
    "Elastic.DirectionalLanguage": [(44, "shown below")],
    "Elastic.DontUse": [(36, "Please")],
    "Elastic.Ellipses": [(48, "...")],
    "Elastic.EndPuntuaction": [(56, ".")],
    "Elastic.Exclamation": [(60, "amazing!")],
    "Elastic.Gender": [(64, "s/he")],
    "Elastic.GenderBias": [(68, "fireman")],
    "Elastic.HeadingColons": [(72, ": w")],
    "Elastic.KibanaChromeTerms": [(76, "side nav")],
    "Elastic.Latinisms": [(48, "etc")],
    "Elastic.MappedPages": [(2, "mapped_pages:")],
    "Elastic.MeaningfulCTAs": [(84, "click here")],
    "Elastic.MenuArrows": [(88, "Find > Root")],
    "Elastic.MenuArrowsBold": [(92, "Select **Stack Management** > **Index Management**.")],
    "Elastic.Negations": [(96, "cannot proceed without")],
    "Elastic.OxfordComma": [(100, "indexing, searching and analytics.")],
    "Elastic.PluralAbbreviations": [(104, "API's are")],
    "Elastic.QuotesPunctuation": [(108, '"do not modify the file",')],
    "Elastic.Repetition": [(112, "test test")],
    "Elastic.Semicolons": [(116, ";")],
    "Elastic.Versions": [(120, "and higher")],
    "Elastic.WordChoice": [(124, "Simply")],
    "Elastic.Wordiness": [(128, "In order to")],
}


def run_vale(config: Path, fixture: Path) -> list[dict]:
    result = subprocess.run(
        [
            "vale",
            f"--config={config}",
            "--no-global",
            "--output=JSON",
            str(fixture),
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    if result.returncode not in (0, 1):
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        raise AssertionError(f"Vale failed for {fixture} with exit code {result.returncode}.")

    if not result.stdout.strip():
        return []

    output = json.loads(result.stdout)
    return output.get(str(fixture), [])


def rule_matches(alerts: list[dict], rule: str) -> list[tuple[int, str]]:
    # Vale 3.18+ includes trailing whitespace consumed by a token in the reported match.
    return [(alert["Line"], alert["Match"].strip()) for alert in alerts if alert["Check"] == rule]


def assert_rule_matches(
    name: str,
    alerts: list[dict],
    rule: str,
    expected: list[tuple[int, str]],
) -> None:
    actual = rule_matches(alerts, rule)

    if actual != expected:
        raise AssertionError(
            f"{name} expected {rule} matches {expected}, but got {actual}."
        )

    print(f"ok {name}")


def assert_rule_contains(
    name: str,
    alerts: list[dict],
    rule: str,
    expected: list[tuple[int, str]],
) -> None:
    actual = rule_matches(alerts, rule)
    missing = [match for match in expected if match not in actual]

    if missing:
        raise AssertionError(
            f"{name} expected {rule} to include {missing}, but got {actual}."
        )

    print(f"ok {name} {rule}")


def assert_all_rules_have_assertions(asserted_rules: set[str]) -> None:
    rule_files = sorted((REPO_ROOT / "styles" / "Elastic").glob("*.yml"))
    available_rules = {f"Elastic.{path.stem}" for path in rule_files}

    missing_assertions = sorted(available_rules - asserted_rules)
    stale_assertions = sorted(asserted_rules - available_rules)

    if missing_assertions or stale_assertions:
        problems = []
        if missing_assertions:
            problems.append(f"missing assertions for {missing_assertions}")
        if stale_assertions:
            problems.append(f"stale assertions for {stale_assertions}")
        raise AssertionError("; ".join(problems))

    print(f"ok all {len(available_rules)} rules have assertions")


def spelling_config(tmp_dir: Path) -> Path:
    config = tmp_dir / "spelling.vale.ini"
    config.write_text(
        "\n".join(
            [
                f"StylesPath = {REPO_ROOT / 'styles'}",
                "MinAlertLevel = suggestion",
                "Vocab = ElasticTerms, ThirdPartyProducts, TechJargon, GeographicNames",
                "",
                "[*.md]",
                "BasedOnStyles = Elastic",
                "Elastic.Spelling = YES",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return config


def default_spelling_config(tmp_dir: Path) -> Path:
    # The repo config with spelling on, as repos enable it through .vale-overrides.ini.
    config = tmp_dir / "default-spelling.vale.ini"
    text = DEFAULT_CONFIG.read_text(encoding="utf-8")
    text = text.replace("StylesPath = styles", f"StylesPath = {REPO_ROOT / 'styles'}", 1)
    text = text.replace("Elastic.Spelling = NO", "Elastic.Spelling = YES", 1)
    config.write_text(text, encoding="utf-8")
    return config


def main() -> int:
    asserted_rules: set[str] = set()

    all_rule_alerts = run_vale(DEFAULT_CONFIG, FIXTURES / "all-rules.md")
    for rule, expected in ALL_RULES_EXPECTED.items():
        assert_rule_contains("all-rules.md", all_rule_alerts, rule, expected)
        asserted_rules.add(rule)

    first_person_alerts = run_vale(DEFAULT_CONFIG, FIXTURES / "first-person.md")
    assert_rule_matches(
        "first-person boundaries",
        first_person_alerts,
        "Elastic.FirstPerson",
        [
            (2, "My"),
            (3, "me"),
            (4, "mine"),
            (7, "me"),
            (7, "my"),
            (7, "mine"),
        ],
    )
    asserted_rules.add("Elastic.FirstPerson")

    code_block_alerts = run_vale(DEFAULT_CONFIG, FIXTURES / "code-blocks.md")
    assert_rule_matches(
        "code blocks and metadata stay unlinted",
        code_block_alerts,
        "Elastic.QuotesPunctuation",
        [
            (3, '"do not modify the file",'),
            (32, '"keep linting after the fence",'),
        ],
    )
    assert_rule_matches(
        "inline code is masked, not dropped",
        code_block_alerts,
        "Elastic.Repetition",
        [],
    )

    metadata_alerts = run_vale(DEFAULT_CONFIG, FIXTURES / "ignored-metadata.md")
    assert_rule_matches(
        "tab :sync: keys stay unlinted",
        metadata_alerts,
        "Elastic.WordChoice",
        [(19, "launch")],
    )

    product_name_alerts = run_vale(DEFAULT_CONFIG, FIXTURES / "product-names.md")
    assert_rule_matches(
        "the acronym TAP is ignored, but Tap is still flagged",
        product_name_alerts,
        "Elastic.DeviceAgnosticism",
        [(2, "Tap")],
    )

    with tempfile.TemporaryDirectory() as tmp:
        spelling_alerts = run_vale(
            spelling_config(Path(tmp)),
            FIXTURES / "spelling-cloud-regions.md",
        )
        metadata_spelling_alerts = run_vale(
            default_spelling_config(Path(tmp)),
            FIXTURES / "ignored-metadata.md",
        )

    assert_rule_matches(
        "YAML url: values stay unlinted",
        metadata_spelling_alerts,
        "Elastic.Spelling",
        [(21, "Gatewaty")],
    )

    assert_rule_matches(
        "cloud-region spelling vocabulary",
        spelling_alerts,
        "Elastic.Spelling",
        [(4, "Gatewaty")],
    )
    asserted_rules.add("Elastic.Spelling")

    assert_all_rules_have_assertions(asserted_rules)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as error:
        print(f"not ok {error}", file=sys.stderr)
        raise SystemExit(1)
