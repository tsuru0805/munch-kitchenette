"""Upgrading from 0.2.2: the database 0.2.2 left behind (tests/fixtures/kitchenette-0.2.2.sql, made by
running 0.2.2 itself) is opened by this version with nothing done by hand. Nothing in it changes shape;
opening it again changes nothing; a bite 0.2.2 already settled is not settled again when its key comes
back; the two pots 0.2.2 left uneaten behind a crossed-off menu are never eaten by a new meal; and the
dishes still on the menu are eaten the new way, each pot by its own result. No network."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from kitchenette import config, db, fridge, kitchen, menu, service, stamina, tools

from conftest import DAY

FIXTURE = Path(__file__).parent / "fixtures" / "kitchenette-0.2.2.sql"
W = "companion"                              # the role the 0.2.2 kitchen was used with
AFTER = 1796242100.0                         # a moment after the last thing done in 0.2.2
LATER = AFTER + 12 * 3600                    # hungry again, still before the dishes would grow worms
OLD_POTS = ("dbac1bfa60484094812ccb0c390d7944", "224c806154814a74bb590a736b115039")    # 咕噜肉, 炒白菜
SOUP, EGG = "55ca77ffe57344ef9a2c08c2c811a521", "7b0829a9ae0147bc91f2813b276a4b53"     # 蛋花汤, 煎蛋 (on the menu)


@pytest.fixture()
def old_db(clock):
    """The 0.2.2 database at this test's database path, nothing of this version having touched it yet."""
    path = config.get().server_db_path
    raw = sqlite3.connect(path)
    raw.executescript(FIXTURE.read_text(encoding="utf-8"))
    raw.close()
    db.forget()
    clock["now"] = AFTER
    return path


def _everything(path: str) -> dict:
    """{(table, primary key or rowid): {column: value}} plus the schema: all there is in the file."""
    raw = sqlite3.connect(path)
    try:
        schema = sorted((n, s or "") for n, s in raw.execute("SELECT name, sql FROM sqlite_master"))
        out = {("schema", ""): {n: s for n, s in schema}}
        for table, sql in schema:
            if not sql.startswith("CREATE TABLE"):
                continue
            cur = raw.execute(f'SELECT rowid, * FROM "{table}" ORDER BY rowid')
            cols = [c[0] for c in cur.description]
            for row in cur.fetchall():
                out[(table, row[0])] = dict(zip(cols, row))
        return out
    finally:
        raw.close()


def _changed(before: dict, after: dict) -> set:
    """(table, column) of every value that differs, (table, "+") for new rows, (table, "-") for gone ones."""
    out = {(k[0], "+") for k in after.keys() - before.keys()} | {(k[0], "-") for k in before.keys() - after.keys()}
    return out | {(k[0], c) for k in before.keys() & after.keys()
                  for c in before[k].keys() | after[k].keys() if before[k].get(c) != after[k].get(c)}


def _eaten_at(sid: str):
    c = db.connect()
    try:
        return c.execute("SELECT eaten_at FROM cook_sessions WHERE id=?", (sid,)).fetchone()[0]
    finally:
        c.close()


def _meals() -> int:
    return len(menu.meals_since(W, since=0)["meals"])


def _sat() -> float:
    return fridge.overview(W)["satiety"]["value"]


def test_it_opens_with_nothing_changed_and_a_second_open_changes_nothing(old_db):
    before = _everything(old_db)
    assert len(before) > 40
    for _ in range(3):                                 # the first open, then a restart, twice
        db.forget()
        db.connect().close()
        assert _changed(before, _everything(old_db)) == set()      # not one value


def test_the_minutes_work_changes_only_what_it_should(old_db, clock):
    before = _everything(old_db)
    service.scan_all()
    assert _changed(before, _everything(old_db)) == set()      # nothing is due yet
    clock["now"] = AFTER + DAY                                  # overnight: worms and hunger
    service.scan_all()
    after = _everything(old_db)
    assert _changed(before, after) == {
        ("cook_sessions", "worm_state"), ("cook_sessions", "wormed_at"), ("cook_sessions", "outcome"),
        ("menu", "note"), ("menu", "updated_at"), ("worm_pending", "+"),
        ("fridge_log", "+"), ("appetite", "hungry_told"), ("notes", "+"), ("sqlite_sequence", "seq")}
    pots = {r["id"]: r for k, r in after.items() if k[0] == "cook_sessions"}
    assert all(pots[s]["worm_state"] == "skipped" and pots[s]["outcome"] == "great" for s in OLD_POTS)
    assert all(pots[s]["worm_state"] == "noted" and pots[s]["outcome"] == "spoiled" for s in (SOUP, EGG))
    rows = {k: r for k, r in after.items() if k[0] == "menu" and r != before[k]}
    assert sorted(r["dish"] for r in rows.values()) == ["煎蛋", "蛋花汤"]       # the two left on the table, no other
    assert {r["kind"] for k, r in after.items() if k[0] == "fridge_log" and k not in before} == {"wormed"}
    assert [r["kind"] for k, r in after.items() if k[0] == "notes" and k not in before] == ["hungry"]


@pytest.mark.parametrize("key, meal", [("call-eat-1", "咕噜肉＋炒白菜"), ("call-eat-2", "番茄炒蛋")])
def test_a_bite_0_2_2_settled_is_not_settled_again(old_db, key, meal):
    meals, sat, st = _meals(), _sat(), stamina.read(W)
    r = tools.call("eat", {"meal": meal}, W, key=key)
    assert not r.is_error and r.text == f"这一口已经算过了：{meal}。"
    assert _meals() == meals and _sat() == pytest.approx(sat) and stamina.read(W) == pytest.approx(st)
    assert all(_eaten_at(s) is None for s in OLD_POTS)


def test_pots_0_2_2_left_uneaten_behind_a_crossed_off_menu_stay_that_way(old_db):
    for meal in ("咕噜肉", "炒白菜"):                   # not on the table, not just served: refused
        r = tools.call("eat", {"meal": meal}, W, key=f"new-{meal}")
        assert r.is_error and r.text == f"没吃成:桌上没有{meal},想吃得先做。"
    menu.add("咕噜肉", "human", W)
    r = tools.call("eat", {"meal": "咕噜肉"}, W, key="new-1")
    assert not r.is_error and "菜单划掉：咕噜肉" in r.text
    assert all(_eaten_at(s) is None for s in OLD_POTS)  # her dish was eaten, not the old pot
    assert kitchen.on_eat(W, "炒白菜", key="new-2") == "her" and all(_eaten_at(s) is None for s in OLD_POTS)
    service.scan_all()


def test_dishes_on_the_menu_are_eaten_the_new_way(old_db, clock):
    clock["now"] = LATER
    assert _sat() == pytest.approx(0)
    r = tools.call("eat", {"meal": "蛋花汤＋煎蛋"}, W, key="new-3")
    assert not r.is_error and "菜单划掉：蛋花汤" in r.text and "菜单划掉：煎蛋" in r.text
    assert _eaten_at(SOUP) == LATER and _eaten_at(EGG) == LATER
    assert _sat() == pytest.approx(2 * config.get().satiety_gain["great"])
    assert sorted(h["rule"] for h in stamina.history(W, 20) if h["at"] == LATER) == [
        "kitchen:great", "kitchen:great", "rest"]          # each pot's difference, the meal's rest once
    assert [d["dish"] for d in menu.list_rows(for_who=W, pending=True)] == ["饭团"]
    assert _meals() == 3
    again = tools.call("eat", {"meal": "蛋花汤＋煎蛋"}, W, key="new-3")
    assert again.text == r.text and _meals() == 3
    fed = menu.feed(menu.list_rows(for_who=W, pending=True)[0]["id"])
    assert fed["outcome"] == "her" and _meals() == 4
