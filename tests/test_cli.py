# -*- coding: utf-8 -*-
"""CLI parser contract: --proxy accepted after every subcommand."""

import pytest

from tsm.cli import build_parser


@pytest.mark.parametrize("argv", [
    ["wx"], ["air"], ["sat"], ["index"], ["mnd"], ["poly"],
    ["watch"], ["serve"],
    ["zones", "list"],
    ["zones", "add", "--name", "X", "--end", "2026-12-31"],
    ["zones", "rm", "--name", "X"],
])
def test_proxy_accepted_after_subcommand(argv):
    p = build_parser()
    args = p.parse_args([*argv, "--proxy", "http://127.0.0.1:7897"])
    assert args.proxy == "http://127.0.0.1:7897"


def test_version_rejects_proxy():
    # version is the only subcommand without network; keep it proxy-free
    p = build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["version", "--proxy", "x"])
    args = p.parse_args(["version"])
    assert args.command == "version"


def test_sat_date_default_is_none():
    args = build_parser().parse_args(["sat"])
    assert args.date is None


def test_mnd_days_default_3():
    args = build_parser().parse_args(["mnd"])
    assert args.days == 3


def test_report_accepts_proxy_and_nosave():
    args = build_parser().parse_args(["report", "--no-save", "--proxy", "http://x:1"])
    assert args.no_save is True and args.proxy == "http://x:1"
