"""Optional local labels must not turn unknown rows into guessed upgrades."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from farmbot import catalog
from farmbot.game import T
from farmbot.tasks import build_list, row_names
from farmbot.tasks.build_list import HOME, BUILDER, Row
from farmbot.vision import Match, match_template


LABEL = "buttons/gold_mine_row"


class LabelPage:
    size = (700, 350)

    def __init__(self, *, present=True, two=False, broken=False, y=195):
        self.present, self.broken, self.calls = present, broken, []
        self.template = np.zeros((24, 115, 3), dtype=np.uint8)
        cv2.putText(self.template, "Gold Mine", (1, 18), cv2.FONT_HERSHEY_SIMPLEX,
                    .6, (255, 255, 255), 1, cv2.LINE_AA)
        self.screen = np.zeros((350, 700, 3), dtype=np.uint8)
        self.screen[y - 12:y + 12, 350:465] = self.template
        if two:
            self.screen[y - 12:y + 12, 490:605] = self.template

    def has(self, name):
        return self.present and name == LABEL

    def refresh(self):
        return self.screen

    def swipe(self, *a, **kw):
        pass  # a saved synthetic page, never a device

    def find_all(self, name, threshold=None, region=None):
        self.calls.append((name, region))
        if self.broken:
            raise FileNotFoundError("invalid local picture")
        return match_template(self.screen, self.template, threshold, region, name)


def row(kind="elixir", y=220, price=700):
    return Row(kind, price, 670, y, 23, ())


def read_page(monkeypatch, lines=()):
    monkeypatch.setattr(row_names, "read", lambda *a, **kw: list(lines))


@pytest.mark.parametrize("price", [700, 12345])
def test_picked_row_recovers_generated_label_without_changing_price(monkeypatch, price):
    read_page(monkeypatch)
    target = row(price=price)
    assert row_names.names(LabelPage(), [target]) == {target: "Gold Mine"}


def test_survey_keeps_label_in_seen_and_priced(monkeypatch):
    read_page(monkeypatch)
    target = row()
    monkeypatch.setattr(build_list, "rows", lambda *a: [target])
    monkeypatch.setattr(build_list, "list_ends_here", lambda *a: True)
    priced = {}
    assert build_list._names_to_the_end(LabelPage(), HOME, "buildings", priced) == {"Gold Mine"}
    assert priced == {"Gold Mine": [target]}


@pytest.mark.parametrize("kwargs", [{"present": False}, {"two": True}, {"broken": True},
                                    {"y": 165}, {"y": 225}])
def test_absent_invalid_ambiguous_or_outside_label_stays_unknown(monkeypatch, kwargs):
    read_page(monkeypatch)
    target = row()
    assert row_names.names(LabelPage(**kwargs), [target]) == {target: None}


@pytest.mark.parametrize("kind", ["gold", "dark"])
def test_wrong_currency_never_uses_label(monkeypatch, kind):
    read_page(monkeypatch)
    game, target = LabelPage(), row(kind)
    assert row_names.names(game, [target]) == {target: None}
    assert game.calls == []


@pytest.mark.parametrize("lst,which", [(BUILDER, "buildings"), (HOME, "research"),
                                      (HOME, "equipment")])
def test_other_lists_never_use_home_label(monkeypatch, lst, which):
    read_page(monkeypatch)
    game, target = LabelPage(), row()
    assert row_names.names(game, [target], lst, which) == {target: None}
    assert game.calls == []


def test_known_ocr_name_is_never_overwritten(monkeypatch):
    read_page(monkeypatch, [(195, "Gold Storage")])
    game, target = LabelPage(), row()
    assert row_names.names(game, [target]) == {target: "Gold Storage"}
    assert game.calls == []


@pytest.mark.parametrize("other_kind", ["gold", "elixir"])
def test_label_that_could_belong_to_two_rows_is_not_assigned(monkeypatch, other_kind):
    read_page(monkeypatch)
    first, second = row(), row(other_kind, y=230, price=800)
    assert row_names.names(LabelPage(), [first, second]) == {first: None, second: None}


def test_duplicate_row_does_not_claim_one_hit_twice(monkeypatch):
    read_page(monkeypatch)
    target = row()
    assert row_names.names(LabelPage(), [target, target]) == {target: None}


def test_top_edge_band_is_not_filled(monkeypatch):
    read_page(monkeypatch)
    game, target = LabelPage(y=95), row(y=119)
    assert row_names.names(game, [target]) == {target: None}
    assert game.calls == []


def test_neighbor_label_cannot_name_another_row(monkeypatch):
    read_page(monkeypatch)
    target = row(y=135)
    assert row_names.names(LabelPage(), [target]) == {target: None}


def test_another_unknown_row_keeps_survey_incomplete(monkeypatch):
    read_page(monkeypatch)
    target, unknown = row(), row("gold", y=135, price=1200)
    monkeypatch.setattr(build_list, "rows", lambda *a: [unknown, target])
    monkeypatch.setattr(build_list, "list_ends_here", lambda *a: True)
    assert build_list._names_to_the_end(LabelPage(), HOME, "buildings", {}) is None


def test_derived_home_descriptor_uses_same_qualified_label(monkeypatch):
    read_page(monkeypatch)
    target = row()
    derived = replace(HOME, left_out=())
    assert row_names.names(LabelPage(), [target], derived) == {target: "Gold Mine"}


@pytest.mark.parametrize("hit", [Match(LABEL, 407, 195, .89, 115, 24),
                                  Match(LABEL, 260, 195, 1, 115, 24),
                                  Match(LABEL, 407, 175, 1, 115, 24),
                                  Match(LABEL, 407, 215, 1, 115, 24),
                                  Match(LABEL, 407, 195, 1, 0, 24)])
def test_incomplete_or_unqualified_hit_stays_unknown(monkeypatch, hit):
    read_page(monkeypatch)
    game, target = LabelPage(), row()
    monkeypatch.setattr(game, "find_all", lambda *a, **kw: [hit])
    assert row_names.names(game, [target]) == {target: None}


def test_duplicate_match_is_ambiguous(monkeypatch):
    read_page(monkeypatch)
    game, target = LabelPage(), row()
    hit = Match(LABEL, 407, 195, 1, 115, 24)
    monkeypatch.setattr(game, "find_all", lambda *a, **kw: [hit, hit])
    assert row_names.names(game, [target]) == {target: None}


def test_label_cannot_resolve_a_conflicting_known_ocr_line():
    target = row()
    assert row_names.fill_gold_mine_label(LabelPage(), [target], [(195, "Gold Storage")],
                                          {target: None}) == {target: None}


@pytest.mark.parametrize("kind,price,name,expected", [
    ("elixir", 700, "Gold Mine", True),
    ("elixir", 700, "Gold Storage", False),
    ("elixir", 800, "Gold Mine", False),
    ("gold", 700, "Gold Mine", False),
])
def test_find_row_still_requires_exact_kind_price_and_name(monkeypatch, kind, price, name, expected):
    read_page(monkeypatch)
    target = row()
    monkeypatch.setattr(build_list, "rows", lambda game, kinds, lst: [target] if target.kind in kinds else [])
    monkeypatch.setattr(build_list, "list_ends_here", lambda *a: True)
    monkeypatch.setattr(build_list, "list_still", lambda *a: True)
    monkeypatch.setattr(build_list, "settle_list", lambda *a: None)
    result = build_list.find_row(LabelPage(), kind, price, name)
    assert result == (target if expected else None)


def test_label_is_optional_in_the_existing_picture_catalog():
    picture = next(p for p in catalog.PICTURES if p.name == T.GOLD_MINE_LABEL)
    assert picture.name == LABEL
    assert not picture.required


def test_whole_ocr_failure_is_not_replaced_by_one_label(monkeypatch):
    monkeypatch.setattr(row_names, "read", lambda *a, **kw: None)
    game = LabelPage()
    assert row_names.names(game, [row()]) is None
    assert game.calls == []


def test_missing_optional_picture_keeps_survey_incomplete(monkeypatch):
    read_page(monkeypatch)
    monkeypatch.setattr(build_list, "rows", lambda *a: [row()])
    monkeypatch.setattr(build_list, "list_ends_here", lambda *a: True)
    assert build_list._names_to_the_end(LabelPage(present=False), HOME, "buildings", {}) is None
