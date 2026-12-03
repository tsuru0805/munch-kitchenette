"""Eating at the edges: lists and marks, food in the fridge, rows put back, pots that lost their link to
the menu, replies of two roles, and two writers at once."""
from __future__ import annotations

import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient

from kitchenette import config, db, fridge, inline, kitchen, menu, naming, potion, service, stamina, tools
from kitchenette.api import create_app

from conftest import A, B, DAY, notes, play_on
from test_eat_pots import (_take_row_meanwhile, eaten_at, gain, hungry, meals, outside, pending_rows, pot,  # noqa: F401
                           refused, rests, sat, untouched)


def on_fire(who, dish, now):
    c = kitchen._conn()
    c.execute("INSERT INTO cook_sessions (id,who,dish,note,duration_seconds,started_at,status,created_at)"
              " VALUES (?,?,?,'',600,?,'cooking',?)", (f"fire-{dish}", who, dish, now, now))
    c.commit()
    c.close()


def own_kind(name, who, **kw):
    k = fridge.add_kind(name, "fruit", raw_edible=True, art=False)
    fridge.buy_her(who, [k["id"]])
    return k["id"]


def have(who, item_id):
    return sum(b["qty"] for b in fridge.overview(who)["items"] if b["item_id"] == item_id)


# ── food in the fridge ───────────────────────────────────────────────────

def test_food_in_the_fridge_comes_before_a_pot_that_is_only_contained(hungry):
    k = own_kind("草莓蛋糕", A)
    on_fire(A, "蛋糕", hungry["now"])
    had = have(A, k)
    r = tools.call("eat", {"meal": "草莓蛋糕"}, A, key="k1")
    assert not r.is_error and have(A, k) == had - 1
    assert kitchen.can_eat(A, "巧克力蛋糕")["why"] == "cooking"                  # the hint is still there
    on_fire(A, "草莓蛋糕", hungry["now"])
    r = tools.call("eat", {"meal": "草莓蛋糕"}, A, key="k2")                     # the very pot: still on the fire
    assert r.is_error and "『草莓蛋糕』还在火上" in r.text and have(A, k) == had - 1


def test_a_list_is_not_one_thing_in_the_fridge(hungry):
    k = own_kind("草莓牛奶", A)
    had = have(A, k)
    for meal in ("草莓、牛奶", "「草莓」「牛奶」", "草莓\n牛奶", "草莓🍓牛奶"):
        assert tools.call("eat", {"meal": meal}, A, key=meal).is_error and have(A, k) == had, meal
    assert not tools.call("eat", {"meal": "🍓草莓 牛奶！"}, A, key="k1").is_error and have(A, k) == had - 1


def test_only_eating_is_lenient_about_names_in_the_fridge(hungry):
    play_on("recipes_public", "recipe_book", "seal_jars")
    for odd in ("🍎苹果", "苹 果", "苹果！"):
        assert fridge.resolve(odd) is None and fridge.resolve(odd, gone=True) is None, odd
    conn = kitchen._conn()
    conn.execute("INSERT INTO coupons (who, count) VALUES (?,2)", (A,))
    conn.commit()
    conn.close()
    assert tools.call("kitchen_buy", {"items": ["🍎苹果"]}, A).is_error
    fridge.buy_her(A, ["apple", "egg"])
    assert tools.call("kitchen_cook", {"dish": "汤", "minutes": 5, "ingredients": ["鸡 蛋"]}, A).is_error
    assert tools.call("kitchen_toss", {"what": "🍎苹果"}, A).is_error
    had = have(A, "apple")
    assert not inline.execute(A, "[封罐 🍎苹果 糖]", "m1")[0].ok and have(A, "apple") == had
    assert not tools.call("eat", {"meal": "🍎苹 果！"}, A, key="k1").is_error and have(A, "apple") == had - 1
    menu.add("粥", "human", A)                     # and the same through a host's own tool
    outside(A, "t1", "苹果🍎")
    assert have(A, "apple") == had - 2


# ── lists and marks ──────────────────────────────────────────────────────

@pytest.mark.parametrize("meal", [
    "1. 咕噜肉\n2. 炒包菜", "1.咕噜肉 2.炒包菜", "1、咕噜肉 2、炒包菜", "1) 咕噜肉\n2) 炒包菜", "1）咕噜肉2）炒包菜",
    "①咕噜肉②炒包菜", "1️⃣咕噜肉2️⃣炒包菜", "1️⃣ 咕噜肉\n2️⃣ 炒包菜", "一、咕噜肉\n二、炒包菜", "A. 咕噜肉\nB. 炒包菜",
    "今天：1.咕噜肉 2.炒包菜", "９．咕噜肉\n１０．炒包菜", "⑴咕噜肉⑵炒包菜",
    "咕噜肉和炒包菜​", "﻿咕噜肉和炒包菜", "咕噜肉​和炒包菜️", "咕噜肉⁠、炒‍包菜", "咕噜肉、炒包菜1️⃣"])
def test_a_list_however_numbered_is_eaten_whole(hungry, meal):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60)
    one, _ = pot(A, "咕噜肉炒包菜", now - 60)
    r = tools.call("eat", {"meal": meal}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and eaten_at(one) is None, r.text


@pytest.mark.parametrize("meal", ["煎蛋1、炒包菜2、粥", "煎蛋 1、炒包菜 2、粥", "煎蛋x1，炒包菜x2", "两份煎蛋，一份炒包菜", "1.5份煎蛋", "煎蛋\n1.5份炒包菜"])
def test_a_quantity_is_not_a_number_in_a_list(hungry, meal):
    s1, _ = pot(A, "煎蛋", hungry["now"] - 60)
    s2, _ = pot(A, "炒包菜", hungry["now"] - 60)
    assert "像它的" in refused(A, meal)
    assert untouched(A, s1, s2, rows=2)


@pytest.mark.parametrize("meal", ["「咕噜肉」「炒包菜」", "“咕噜肉”“炒包菜”", "(咕噜肉)(炒包菜)", "咕噜肉\n炒包菜", "咕噜肉🍅炒包菜",
                                  "《咕噜肉》《炒包菜》", '"咕噜肉""炒包菜"'])
def test_wrapped_or_parted_dishes_are_not_one_dishs_name(hungry, meal):
    now = hungry["now"]
    one, _ = pot(A, "咕噜肉炒包菜", now - 60)
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60)
    r = tools.call("eat", {"meal": meal}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and eaten_at(one) is None, r.text


@pytest.mark.parametrize("meal", ["咕噜肉（微辣）", "咕噜肉(微辣)", "「咕噜肉（微辣）」", "咕噜肉微辣", "咕噜肉「微辣」！"])
def test_a_name_with_brackets_of_its_own(hungry, meal):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉（微辣）", now - 60)
    s2, _ = pot(A, "咕噜肉", now - 60)
    tools.call("eat", {"meal": meal}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) is None


def test_unseen_characters_in_the_dishs_own_name(hungry):
    s1, _ = pot(A, "❤️汤", hungry["now"] - 60)
    s2, _ = pot(A, "\ufeff咕噜\u200b肉", hungry["now"] - 60)
    tools.call("eat", {"meal": "❤️汤和咕噜肉、粥"}, A, key="k1")
    assert eaten_at(s1) == hungry["now"] and eaten_at(s2) == hungry["now"]


def test_a_joining_word_joins_two_sides(hungry):
    rice, _ = pot(A, "饭团", hungry["now"] - 60)
    steak, _ = pot(A, "牛", hungry["now"] - 60)
    for meal in ("加饭团", "和牛", "饭团加", "，和牛", "- 加饭团", "with 饭团", "饭团以及"):
        assert "像它的" in refused(A, meal), meal
        assert untouched(A, rice, steak, rows=2)
    cola, _ = pot(A, "可乐", hungry["now"] - 60)
    assert not tools.call("eat", {"meal": "可乐加冰"}, A, key="k1").is_error and eaten_at(cola) == hungry["now"]


@pytest.mark.parametrize("text", ["-" * 60000, "\n" * 60000, "😀" * 60000, "汤" * 60000, "汤和" * 30000, "汤-" * 30000, "1. " * 30000,
                                  "吃了" + "汤" * 60000, "甲" + "!" * 60000 + "乙", " " * 60000 + "a", "1" * 60000, "、" * 60000 + "甲"])
def test_a_long_text_is_matched_in_linear_time(text):
    t0 = time.perf_counter()
    naming.find(["汤", "番茄蛋花汤", "汤-", "甲乙"], text)
    naming.whole("甲乙", text)
    assert time.perf_counter() - t0 < 3.0


# ── feeding a row again ──────────────────────────────────────────────────

def test_a_row_fed_and_put_back_can_be_fed_again_and_its_pot_is_not_settled_twice(hungry):
    c = TestClient(create_app(scheduler=False, with_mcp=False))
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60)
    assert c.post(f"/api/menu/{rid}/feed").json()["outcome"] == "great"
    v, at = sat(A), eaten_at(sid)
    assert c.post(f"/api/menu/{rid}/feed").status_code == 409
    for n in (2, 3):
        menu.patch(rid, {"eaten_at": None})
        hungry["now"] += 1
        fridge.satiety(A)
        before = fridge.satiety(A)
        r = c.post(f"/api/menu/{rid}/feed")
        assert r.status_code == 200 and r.json()["ok"] and r.json()["row"]["eaten_ts"] == hungry["now"]
        assert eaten_at(sid) == at and fridge.satiety(A) == pytest.approx(before) and meals(A) == n
    assert v == pytest.approx(gain("great"))


def test_a_row_fed_by_an_older_version_and_put_back_can_be_fed_again(hungry):
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60)
    c = kitchen._conn()                              # what 0.2.2 left: the pot eaten, the key without the role
    c.execute("INSERT INTO once_keys (key, at, result) VALUES (?,?,'')", (f"fill:eat:fed:{rid}", 1.0))
    c.execute("UPDATE cook_sessions SET eaten_at=1 WHERE id=?", (sid,))
    c.commit()
    c.close()
    got = menu.feed(rid)
    assert got["row"]["eaten_ts"] == hungry["now"] and eaten_at(sid) == 1 and sat(A) == 0
    with pytest.raises(menu.MenuError) as e:
        menu.feed(rid)
    assert e.value.code == "already_eaten"


def test_a_put_back_row_whose_pot_was_never_eaten_settles_it(hungry):
    """0.2.2 fed by name: feeding one row could eat the other pot of that name."""
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60, outcome="burnt")
    c = kitchen._conn()
    c.execute("INSERT INTO once_keys (key, at, result) VALUES (?,?,'')", (f"fill:eat:fed:{rid}", 1.0))
    c.commit()
    c.close()
    assert menu.feed(rid)["outcome"] == "burnt" and eaten_at(sid) == hungry["now"]
    menu.patch(rid, {"eaten_at": None})
    assert menu.feed(rid)["outcome"] is None and sat(A) == pytest.approx(gain("burnt")) and meals(A) == 2


def test_a_row_of_a_role_no_longer_allowed_can_still_be_fed(hungry):
    row = menu.add("粥", "human", "old-role")
    config.override(roles_allowed=[A])
    got = menu.feed(row["id"])
    assert got["row"]["eaten_ts"] == hungry["now"] and got["outcome"] is None


def test_a_put_back_row_renamed_while_being_fed_again(hungry, monkeypatch):
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60)
    menu.feed(rid)
    menu.patch(rid, {"eaten_at": None})
    real, done = kitchen.eat_detail, []

    def renamed_after(*a, **k):
        out = real(*a, **k)
        if not done:
            done.append(1)
            menu.patch(rid, {"dish": "荷包蛋"})
        return out
    monkeypatch.setattr(kitchen, "eat_detail", renamed_after)
    menu.feed(rid)
    assert [m["meal"] for m in menu.meals_since(A, since=0)["meals"]] == ["煎蛋", "荷包蛋"]


def test_a_put_back_row_crossed_off_meanwhile_is_not_fed_again(hungry, monkeypatch):
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60)
    menu.feed(rid)
    menu.patch(rid, {"eaten_at": None})
    real = kitchen.eat_detail

    def crossed_after(*a, **k):
        out = real(*a, **k)
        menu.patch(rid, {"eaten_at": 5.0})
        return out
    monkeypatch.setattr(kitchen, "eat_detail", crossed_after)
    with pytest.raises(menu.MenuError) as e:
        menu.feed(rid)
    assert e.value.code == "already_eaten" and menu.get(rid)["eaten_ts"] == 5.0 and meals(A) == 1


def test_a_put_back_row_does_not_settle_its_pot_again_when_eaten(hungry):
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60, outcome="spoiled")
    menu.feed(rid)
    at = eaten_at(sid)
    c = kitchen._conn()
    c.execute("UPDATE appetite SET dizzy_until=NULL, dizzy_dish=NULL")
    c.commit()
    c.close()
    menu.patch(rid, {"eaten_at": None})
    hungry["now"] += 60
    d = kitchen.eat_detail(A, "煎蛋", key="k1", menu_rows=[{"id": rid, "dish": "煎蛋"}])
    assert [p["session_id"] for p in d["portions"]] == [None] and eaten_at(sid) == at
    assert fridge.overview(A)["dizzy"] is None
    assert not [h for h in stamina.history(A, 20) if h["rule"].startswith("kitchen:")]


# ── a pot whose row is up but not linked ─────────────────────────────────

def _unlinked(who, dish, now, **kw):
    """The row went up, and the process died before the pot was told (mark_menu_added failed)."""
    sid, rid = pot(who, dish, now, **kw)
    c = kitchen._conn()
    c.execute("UPDATE cook_sessions SET menu_added_at=NULL, menu_row_id=NULL, woke_at=NULL WHERE id=?", (sid,))
    c.commit()
    c.close()
    return sid, rid


@pytest.mark.parametrize("how", ["feed", "eat", "outside"])
def test_a_row_up_but_not_linked_eats_its_pot_and_is_not_put_up_again(hungry, how):
    now = hungry["now"]
    sid, rid = _unlinked(A, "咕噜肉", now - 60, outcome="burnt")
    if how == "feed":
        assert menu.feed(rid)["outcome"] == "burnt"
    elif how == "eat":
        menu.eat(A, "咕噜肉", key="k1")
    else:
        outside(A, "t1", "咕噜肉")
    assert eaten_at(sid) == now and sat(A) == pytest.approx(gain("burnt"))
    c = kitchen._conn()
    assert c.execute("SELECT menu_row_id FROM cook_sessions WHERE id=?", (sid,)).fetchone()[0] == rid
    c.close()
    service.scan_all()
    assert pending_rows(A) == [] and kitchen.due_work(A) == []
    assert [n["kind"] for n in notes(A) if "served" in n["kind"]] == []      # eaten already: not told it is ready
    with pytest.raises(menu.EatRefused):
        menu.eat(A, "咕噜肉", key="k2")


def test_only_the_rows_own_pot_is_linked(hungry):
    now = hungry["now"]
    later, _ = pot(A, "咕噜肉", now, hung=False, outcome="burnt")      # served after the row went up
    row = menu.add("咕噜肉", "human", A, now=now - 600)                 # the human's own
    assert menu.feed(row["id"])["outcome"] == "her" and eaten_at(later) is None
    row = menu.add("咕噜肉", A, A, now=now - 600)                       # the role's, of an earlier pot
    assert menu.feed(row["id"])["outcome"] == "her" and eaten_at(later) is None
    old, _ = pot(A, "炖牛肉", now - 2 * DAY, hung=False)                # too long ago to be put up any more
    row = menu.add("炖牛肉", A, A, now=now)
    assert menu.feed(row["id"])["outcome"] == "her" and eaten_at(old) is None


# ── replies of two roles, and replies from before the upgrade ────────────

def test_the_same_message_id_from_two_roles_is_two_replies(hungry):
    for who in (A, B):
        menu.add("粥", "human", who)
        menu.add("饭团" if who == A else "面", "human", who)
    a = inline.execute(A, "[吃 饭团]", "m1")[0]
    b = inline.execute(B, "[吃 面]", "m1")[0]
    assert a.ok and b.ok and a.text != b.text and [d for _, d in pending_rows(B)] == ["粥"]
    assert inline.execute(A, "[吃 饭团]", "m1")[0].text == a.text and inline.execute(B, "[吃 面]", "m1")[0].text == b.text
    assert meals(A) == meals(B) == 1
    for who in (A, B):
        assert inline.execute(who, "[零食 布丁]", "m2")[0].ok
    from kitchenette import snacks
    assert [snacks.state(w)["snacks"][0]["id"] for w in (A, B)] and all(
        next(s for s in snacks.state(w)["snacks"] if s["id"] == "pudding")["eaten"] == 1 for w in (A, B))


def test_a_marker_of_the_upgrade_from_two_roles(hungry):
    play_on("dishwash")
    from kitchenette import dishes
    for who in (A, B):
        dishes.set_settings(who, self_wash=True)
        menu.add("粥", "human", who)
        menu.eat(who, "粥", key="k")
    a, b = (inline.execute(w, "[刷盘子]", "m1")[0] for w in (A, B))
    assert a.ok and b.ok and a.attachments[0]["job_id"] != b.attachments[0]["job_id"]


def test_a_receipt_kept_before_the_upgrade_still_answers(hungry):
    """The key and the receipt as 0.2.2 wrote them, without the role."""
    import hashlib
    import json
    menu.add("粥", "human", A)
    key = hashlib.sha1(b"eat:m1:0").hexdigest()[:16]
    c = kitchen._conn()
    c.execute("INSERT INTO once_keys (key, at, result) VALUES (?,1,?)", (f"inline:{key}", json.dumps(
        {"marker": "吃", "args": "粥", "ok": True, "text": "旧回执", "rendered": "旧", "attachments": []})))
    c.commit()
    c.close()
    assert inline.execute(A, "[吃 粥]", "m1")[0].text == "旧回执"
    assert meals(A) == 0 and len(pending_rows(A)) == 1


def test_a_bite_of_a_reply_from_before_the_upgrade_is_not_eaten_again(hungry):
    """0.2.2 ate it and died before it kept the receipt."""
    import hashlib
    menu.add("粥", "human", A)
    key = hashlib.sha1(b"eat:m1:0").hexdigest()[:16]
    fridge.settle_meal(A, 40, key=f"eat:{key}")
    v = sat(A)
    assert inline.execute(A, "[吃 粥]", "m1")[0].ok
    assert sat(A) == pytest.approx(v) and meals(A) == 0 and len(pending_rows(A)) == 1


# ── exact names first ────────────────────────────────────────────────────

def test_cancel_and_toss_take_the_exact_name_first(hungry):
    now = hungry["now"]
    on_fire(A, "汤🍲", now - 5)
    on_fire(A, "汤", now)
    assert not kitchen._exec_cancel({"dish": "汤"}, A)[1]
    c = kitchen._conn()
    st = dict(c.execute("SELECT dish, status FROM cook_sessions").fetchall())
    c.close()
    assert st == {"汤🍲": "cooking", "汤": "cancelled"}
    assert not kitchen._exec_cancel({"dish": " 汤 "}, A)[1]                     # the other, by the same name
    _, r1 = pot(B, "炒饭🍳", now - DAY, worm="noted")
    _, r2 = pot(B, "炒饭", now - DAY + 5, worm="noted")
    assert kitchen.toss_wormed_dish(B, "炒饭", key="t1") and menu.get(r2) is None and menu.get(r1) is not None
    assert kitchen.toss_wormed_dish(B, "炒饭", key="t2") and menu.get(r1) is None


# ── failures that are not the bite's ─────────────────────────────────────

def test_a_potion_that_fails_is_not_told_as_a_meal_that_could_not_be_written(hungry, monkeypatch):
    potion.hang(A, 30, None, "human")

    def broken(*a, **k):
        raise sqlite3.OperationalError("disk")
    monkeypatch.setattr(potion, "drink", broken)
    with pytest.raises(sqlite3.OperationalError):
        tools.call("eat", {"meal": " 精力 补充药剂 "}, A, key="k1")


# ── two writers at once ──────────────────────────────────────────────────

def test_another_process_eating_under_the_same_key_is_a_replay_not_a_refusal(hungry, monkeypatch):
    pot(A, "咕噜肉", hungry["now"] - 60)
    real, seen, text = menu._menu_hits, [], []

    def eaten_elsewhere_first(*a, **k):
        if not seen:
            seen.append(1)
            text.append(menu._eat_locked(A, "咕噜肉", "", key="k1", now=None)["text"])     # no lock: another process
        return real(*a, **k)
    monkeypatch.setattr(menu, "_menu_hits", eaten_elsewhere_first)
    r = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    assert not r.is_error and r.text == text[0] and meals(A) == 1
    assert tools.call("eat", {"meal": "咕噜肉"}, A, key="k2").is_error              # another bite is refused


def _race(monkeypatch, *calls):
    """Run the calls on their own connections; each is held a moment inside its transaction, just after
    it has looked whether the bite was settled."""
    real, out = kitchen._settled, [None] * len(calls)

    def held(conn, who, key):
        got = real(conn, who, key)
        inside.append(1)
        if len(inside) >= len(calls):
            everyone.set()
        everyone.wait(0.4)
        return got
    inside: list[int] = []
    everyone = threading.Event()
    monkeypatch.setattr(kitchen, "_settled", held)

    def run(i):
        try:
            out[i] = calls[i]()
        except Exception as e:  # noqa: BLE001
            out[i] = e
    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for th in threads:
        th.start()
    for th in threads:
        th.join(20)
    return out


def test_two_connections_with_the_same_key_settle_once(hungry, monkeypatch):
    sid, rid = pot(A, "咕噜肉", hungry["now"] - 60)
    db.connect().close()

    def bite():
        return kitchen.eat_detail(A, "咕噜肉", key="k1", menu_rows=[{"id": rid, "dish": "咕噜肉"}],
                                  record=("咕噜肉", None), call="eat")
    out = _race(monkeypatch, bite, bite)
    assert sorted(type(x).__name__ for x in out) == ["NoneType", "dict"], out
    assert meals(A) == 1 and sat(A) == pytest.approx(gain("great")) and len(rests(A)) == 1


def test_two_connections_after_the_same_row_settle_it_once(hungry, monkeypatch):
    sid, rid = pot(A, "咕噜肉", hungry["now"] - 60)
    db.connect().close()

    def bite(key):
        return lambda: kitchen.eat_detail(A, "咕噜肉", key=key, menu_rows=[{"id": rid, "dish": "咕噜肉"}],
                                          record=("咕噜肉", None), call="eat")
    out = _race(monkeypatch, bite("k1"), bite("k2"))
    assert sorted(type(x).__name__ for x in out) == ["BiteTaken", "dict"], out
    assert meals(A) == 1 and sat(A) == pytest.approx(gain("great")) and len(rests(A)) == 1


def test_settle_outside_waits_for_a_bite_in_progress(hungry):
    sid, rid = pot(A, "煎蛋", hungry["now"] - 60)
    done = []
    with kitchen.due_lock(A):
        th = threading.Thread(target=lambda: done.append(menu.settle_outside(A, "煎蛋", key="o1")))
        th.start()
        th.join(0.3)
        assert th.is_alive() and done == []
    th.join(5)
    assert done and eaten_at(sid) == hungry["now"]


def test_settle_outside_whose_rows_are_taken_is_a_meal_eaten_elsewhere(hungry, monkeypatch):
    sid, _ = pot(A, "煎蛋", hungry["now"] - 60)
    _take_row_meanwhile(monkeypatch, "煎蛋")[0] = hungry["now"]
    d = menu.settle_outside(A, "煎蛋", key="o1")
    assert [p["outcome"] for p in d["portions"]] == ["her"] and eaten_at(sid) is None
    assert sat(A) == pytest.approx(gain("her")) and meals(A) == 0


# ── which pot, and whose ─────────────────────────────────────────────────

def test_of_two_fresh_pots_of_a_name_the_earlier_served_is_eaten(hungry):
    now = hungry["now"]
    later, _ = pot(A, "煎蛋", now - 30, hung=False, outcome="burnt")
    earlier, _ = pot(A, "煎蛋", now - 300, hung=False)
    menu.eat(A, "煎蛋", key="k1")
    assert eaten_at(earlier) == now and eaten_at(later) is None
    menu.eat(A, "煎蛋", key="k2")
    assert eaten_at(later) == now


def test_of_two_rows_of_a_name_the_earlier_served_goes_not_the_earlier_hung(hungry):
    now = hungry["now"]
    late, late_row = pot(A, "煎蛋", now - 100, outcome="burnt")
    early, early_row = pot(A, "煎蛋", now - 900)
    c = kitchen._conn()                              # put up the other way round
    c.execute("UPDATE menu SET created_at=? WHERE id=?", (now - 950, late_row))
    c.execute("UPDATE menu SET created_at=? WHERE id=?", (now - 50, early_row))
    c.commit()
    c.close()
    menu.eat(A, "煎蛋", key="k1")
    assert eaten_at(early) == now and eaten_at(late) is None


def _late_and_unlinked_then_a_newer_one(now):
    """Two pots of a name, no worms: the older was put up late and its link was lost; the newer is linked."""
    old, old_row = _unlinked(A, "煎蛋", now - 600, outcome="burnt")
    new, new_row = pot(A, "煎蛋", now - 60)
    c = kitchen._conn()
    c.execute("UPDATE menu SET created_at=? WHERE id=?", (now - 10, old_row))
    c.commit()
    c.close()
    return old, old_row, new, new_row


@pytest.mark.parametrize("how", ["eat", "outside"])
def test_a_pot_that_lost_its_link_keeps_its_place_among_its_namesakes(hungry, how):
    now = hungry["now"]
    old, old_row, new, new_row = _late_and_unlinked_then_a_newer_one(now)
    bite = (lambda k: menu.eat(A, "煎蛋", key=k)) if how == "eat" else (lambda k: outside(A, k, "煎蛋"))
    bite("k1")
    assert eaten_at(old) == now and eaten_at(new) is None and pending_rows(A) == [(new_row, "煎蛋")]
    assert sat(A) == pytest.approx(gain("burnt"))
    bite("k2")
    assert eaten_at(new) == now and pending_rows(A) == []
    assert sat(A) == pytest.approx(gain("burnt") + gain("great"))


def test_feeding_goes_by_the_row_among_its_namesakes_too(hungry):
    now = hungry["now"]
    old, old_row, new, new_row = _late_and_unlinked_then_a_newer_one(now)
    assert menu.feed(new_row)["outcome"] == "great" and eaten_at(old) is None
    assert menu.feed(old_row)["outcome"] == "burnt" and eaten_at(old) == now


def test_looking_at_the_rows_links_nothing(hungry):
    old, old_row, new, new_row = _late_and_unlinked_then_a_newer_one(hungry["now"])
    assert kitchen.pots_for_rows(A, [old_row, new_row])[old_row]["id"] == old
    c = kitchen._conn()
    assert tuple(c.execute("SELECT menu_row_id, menu_added_at FROM cook_sessions WHERE id=?", (old,)).fetchone()) == (None, None)
    c.close()


def test_a_row_with_a_pot_of_its_own_is_given_no_other(hungry):
    """Fed, put back: its pot is eaten. A lost pot of that name is not settled in its stead."""
    now = hungry["now"]
    sid, rid = pot(A, "煎蛋", now - 60)
    menu.feed(rid)
    menu.patch(rid, {"eaten_at": None})
    lost, _ = pot(A, "煎蛋", now - 60, hung=False, outcome="burnt")
    assert menu.feed(rid)["outcome"] is None and eaten_at(lost) is None and sat(A) == pytest.approx(gain("great"))


def test_feeding_takes_no_fresh_pot_and_no_stamina(hungry):
    now = hungry["now"]
    fresh, _ = pot(A, "煎蛋", now - 60, hung=False, outcome="spoiled")
    assert menu.feed(menu.add("煎蛋", "human", A)["id"])["outcome"] == "her" and eaten_at(fresh) is None
    sid, rid = pot(A, "炒饭", now - 60, outcome="burnt")
    assert menu.feed(rid)["outcome"] == "burnt" and stamina.history(A, 20) == []


def test_a_bites_key_cannot_be_mistaken_for_another_bites(hungry):
    for who in ("x", "x:y", "x:3"):
        menu.add("粥", "human", who)
    menu.eat("x", "粥", key="y:k")
    assert kitchen.bite_done("x:y", "k") is None and "粥" in menu.eat("x:y", "粥", key="k")
    menu.add("粥", "human", "x")
    menu.eat("x", "粥", key="1:a")
    assert kitchen.bite_done("x:3", "a") is None and "粥" in menu.eat("x:3", "粥", key="a")
    s1, _ = pot(A, "咕噜肉", hungry["now"] - 60)
    s2, _ = pot(A, "炒包菜", hungry["now"] - 30)
    d = kitchen.eat_detail(A, "咕噜肉、炒包菜", key="k", menu_rows=[
        {"id": r["id"], "dish": r["dish"]} for r in menu.list_rows(for_who=A, pending=True)])
    second = d["portions"][1]["session_id"]
    menu.add("粥", "human", A)
    assert "菜单划掉：粥" in menu.eat(A, "粥", key=f"k/{second}")


def test_the_calls_own_stamina_is_once_per_key_and_capped(hungry):
    config.override(stamina_rest={"eat": 0.9})

    def settle(who, key):
        c = db.connect()
        stamina.settle_call_in_tx(c, who, "eat", hungry["now"], key)
        c.commit()
        c.close()
    settle(A, "k")
    settle(A, "k")
    settle(B, "k")
    assert [h["delta"] for h in rests(A)] == [config.get().stamina_recharge_cap] and len(rests(B)) == 1
    settle(A, "k2")
    assert len(rests(A)) == 2


def test_a_potion_said_with_a_dish_is_not_eaten_as_one(hungry):
    row = potion.hang(A, 30, None, "human")["row"]
    sid, _ = pot(A, "咕噜肉", hungry["now"] - 60)
    r = tools.call("eat", {"meal": "咕噜肉、精力补充药剂"}, A, key="k1")
    assert eaten_at(sid) == hungry["now"] and menu.get(row["id"])["eaten_ts"] is None
    assert "菜单划掉：精力补充药剂" not in r.text and "像它的：精力补充药剂" not in r.text
    assert sat(A) == pytest.approx(gain("great"))
    d = menu.settle_outside(A, "精力补充药剂和粥", key="o1")
    assert menu.get(row["id"])["eaten_ts"] is None and [p["outcome"] for p in d["portions"]] == ["her"]
