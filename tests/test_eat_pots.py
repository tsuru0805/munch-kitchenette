"""Which pots a bite eats: the menu and the kitchen recognise a dish the same way.

A pot is eaten through the menu row the bite crossed off, or as a pot just served and not on the
menu yet; one bite eats one dish of a name; every pot eaten settles by its own result."""
from __future__ import annotations

import uuid

import pytest

from kitchenette import config, fridge, kitchen, menu, playkit, stamina, tools

from conftest import A, B, DAY, play_on


@pytest.fixture()
def hungry(clock):
    """Satiety starts at 0, so each portion's gain is visible below the cap."""
    config.override(satiety_init=0.0)
    return clock


def pot(who, dish, at, *, outcome="great", hung=True, worm=None, row_eaten=None):
    """A served pot, with its menu row when hung=True. Returns (pot id, row id)."""
    rid = None
    if hung:
        rid = menu.add(dish, who, who, now=at)["id"]
        if row_eaten is not None:
            menu.patch(rid, {"eaten_at": row_eaten})
    sid = uuid.uuid4().hex
    c = kitchen._conn()
    c.execute("INSERT INTO cook_sessions (id,who,dish,note,duration_seconds,started_at,status,created_at,served_at,"
              "outcome,menu_added_at,menu_row_id,woke_at,worm_state,wormed_at) VALUES (?,?,?,'',600,?,'served',?,?,?,?,?,?,?,?)",
              (sid, who, dish, at - 600, at - 600, at, outcome, at if hung else None, rid,
               at if hung else None, worm, at if worm else None))
    c.commit()
    c.close()
    return sid, rid


def eaten_at(sid):
    c = kitchen._conn()
    try:
        return c.execute("SELECT eaten_at FROM cook_sessions WHERE id=?", (sid,)).fetchone()[0]
    finally:
        c.close()


def pending_rows(who):
    return [(r["id"], r["dish"]) for r in menu.list_rows(for_who=who, pending=True)]


def sat(who):
    return fridge.overview(who)["satiety"]["value"]


def gain(outcome):
    return config.get().satiety_gain[outcome]


@pytest.fixture()
def pulses(monkeypatch):
    """Every stamina change: the dish differences (inside the bite) and the meal's rest (after)."""
    got = []
    monkeypatch.setattr(stamina, "pulse", lambda who, delta, **kw: got.append((who, delta, kw.get("rule"))) or 0.5)
    monkeypatch.setattr(stamina, "pulse_in_tx",
                        lambda conn, who, delta, now, rule="": got.append((who, delta, rule)) or 0.5)
    return got


# ── 1. crossing off the menu and eating the pot are one ───────────────────

def test_one_meal_two_dishes_eats_both_pots_each_by_its_result(hungry, pulses):
    now = hungry["now"]
    s1, r1 = pot(A, "咕噜肉", now - 300, outcome="great")
    s2, r2 = pot(A, "炒包菜", now - 200, outcome="burnt")
    out = tools.call("eat", {"meal": "咕噜肉＋炒包菜加煎蛋"}, A, key="k1")
    assert not out.is_error
    assert "菜单划掉：咕噜肉" in out.text and "菜单划掉：炒包菜" in out.text
    assert eaten_at(s1) == now and eaten_at(s2) == now
    assert pending_rows(A) == []
    assert sat(A) == pytest.approx(gain("great") + gain("burnt"))
    delta = config.get().stamina_outcome_delta
    kitchen_pulses = sorted(p for p in pulses if p[2].startswith("kitchen:"))
    assert kitchen_pulses == sorted([(A, delta["great"], "kitchen:great"), (A, delta["burnt"], "kitchen:burnt")])
    assert [p[2] for p in pulses].count("rest") == 1        # the meal itself, once
    assert len(menu.meals_since(A)["meals"]) == 1          # still one meal


def untouched(who, *sids, rows):
    """Nothing was eaten: no pot, no row, no meal, no satiety, no stamina, no plate."""
    c = kitchen._conn()
    try:
        logs = c.execute("SELECT COUNT(*) FROM stamina_log WHERE who=?", (who,)).fetchone()[0]
        plates = c.execute("SELECT COUNT(*) FROM dishes WHERE who=?", (who,)).fetchone()[0]
    finally:
        c.close()
    return (all(eaten_at(s) is None for s in sids) and len(pending_rows(who)) == rows and meals(who) == 0
            and sat(who) == 0 and logs == 0 and plates == 0)


def refused(who, meal):
    r = tools.call("eat", {"meal": meal}, who, key=f"no-{meal}")
    assert r.is_error, r.text
    return r.text


def test_a_longer_dish_does_not_cross_off_the_short_one_inside_it(hungry):
    play_on("dishwash")
    sid, _ = pot(A, "蛋花汤", hungry["now"] - 60)
    for meal in ("番茄蛋花汤", "吃了蛋花汤", "番茄 蛋花汤", "蛋花汤面", "一盘蛋花汤"):
        assert refused(A, meal) == f"没吃成:桌上没有「{meal}」。有道像它的:蛋花汤,想吃它就只写菜名,再吃一次。"
        assert untouched(A, sid, rows=1)


def test_the_longer_name_takes_its_characters(hungry):
    now = hungry["now"]
    soup, _ = pot(A, "蛋花汤", now - 600)
    tomato, _ = pot(A, "番茄蛋花汤", now - 60, outcome="ok")
    out = tools.call("eat", {"meal": "番茄蛋花汤"}, A, key="k1")
    assert "菜单划掉：番茄蛋花汤" in out.text and "像它的" not in out.text
    assert eaten_at(tomato) == now and eaten_at(soup) is None and sat(A) == pytest.approx(gain("ok"))


def test_the_longer_name_takes_its_characters_inside_a_sentence(hungry):
    now = hungry["now"]
    veg, _ = pot(A, "炒包菜", now - 60)
    egg, _ = pot(A, "煎蛋", now - 60)
    both, _ = pot(A, "炒包菜加煎蛋", now - 60, outcome="burnt")
    out = tools.call("eat", {"meal": "炒包菜加煎蛋，饱了"}, A, key="k1")
    assert not out.is_error and "像它的" not in out.text
    assert eaten_at(both) == now and eaten_at(veg) is None and eaten_at(egg) is None
    assert sat(A) == pytest.approx(gain("burnt"))


def test_both_the_long_and_the_short_dish_when_both_are_said(hungry):
    now = hungry["now"]
    soup, _ = pot(A, "蛋花汤", now - 600)
    tomato, _ = pot(A, "番茄蛋花汤", now - 60, outcome="burnt")
    tools.call("eat", {"meal": "番茄蛋花汤和蛋花汤"}, A, key="k1")
    assert eaten_at(tomato) == now and eaten_at(soup) == now
    assert sat(A) == pytest.approx(gain("great") + gain("burnt"))


def test_a_dish_whose_name_has_a_joining_word_in_it(hungry):
    now = hungry["now"]
    meat, _ = pot(A, "咕噜肉", now - 60)
    both, _ = pot(A, "炒包菜加煎蛋", now - 60, outcome="burnt")
    tools.call("eat", {"meal": "咕噜肉＋炒包菜加煎蛋"}, A, key="k1")
    assert eaten_at(meat) == now and eaten_at(both) == now and pending_rows(A) == []


@pytest.mark.parametrize("meal", ["咕噜肉和炒包菜", "咕噜肉跟炒包菜", "咕噜肉与炒包菜", "咕噜肉加炒包菜", "咕噜肉配炒包菜",
                                  "咕噜肉还有炒包菜", "咕噜肉以及炒包菜", "咕噜肉、炒包菜", "咕噜肉🍖炒包菜🥬", "咕噜肉❤️炒包菜", "❤️炒包菜🧑‍🍳咕噜肉", "「咕噜肉」(炒包菜)",
                                  "咕噜肉 炒包菜", "咕噜肉炒包菜", "咕噜肉 and 炒包菜", "咕噜肉with炒包菜", "咕噜肉 plus 炒包菜",
                                  "炒包菜，咕噜肉，都吃完啦"])
def test_what_may_stand_next_to_a_dish(hungry, meal):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    r = tools.call("eat", {"meal": meal}, A, key="k1")
    assert not r.is_error and eaten_at(s1) == now and eaten_at(s2) == now and "像它的" not in r.text


def test_dishes_run_together_count_only_if_both_ends_are_free(hungry):
    s1, _ = pot(A, "咕噜肉", hungry["now"] - 60)
    s2, _ = pot(A, "炒包菜", hungry["now"] - 60)
    assert "有道像它的:咕噜肉、炒包菜," in refused(A, "吃了咕噜肉炒包菜")
    assert untouched(A, s1, s2, rows=2)


def test_english_names(hungry):
    now = hungry["now"]
    soup, _ = pot(A, "soup", now - 60)
    for meal in ("tomato soup", "Tomato-Soup", "soups", "soup andouille", "brand soup", "soupandegg", "o'soup", "o’soup"):
        assert refused(A, meal).startswith(f"没吃成:桌上没有「{meal}」。有道像它的:soup,")
        assert untouched(A, soup, rows=1)
    toms, _ = pot(A, "Tomato Soup", now - 60)
    egg, _ = pot(A, "fried egg", now - 60, outcome="burnt")
    out = tools.call("eat", {"meal": "tomato  soup and Fried Egg"}, A, key="k1")
    assert eaten_at(toms) == now and eaten_at(egg) == now and eaten_at(soup) is None
    assert "像它的" not in out.text
    tools.call("eat", {"meal": "SOUP!"}, A, key="k2")
    assert eaten_at(soup) == now


def test_an_emoji_in_either_name_does_not_block_it(hungry):
    now = hungry["now"]
    s1, _ = pot(A, "🍖咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60)
    tools.call("eat", {"meal": "咕噜肉和🥬炒包菜❤️"}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now


def test_the_whole_text_is_one_dishs_name(hungry):
    now = hungry["now"]
    s1, _ = pot(A, "番茄炒蛋", now - 60)
    assert "有道像它的:番茄炒蛋," in refused(A, "番茄🍅炒蛋") and eaten_at(s1) is None      # parted by an emoji
    tools.call("eat", {"meal": "🍅番茄 炒·蛋！"}, A, key="k1")     # a mark at either end, a blank, a middle dot
    assert eaten_at(s1) == now
    s2, _ = pot(A, "番茄炒蛋", now - 30)
    assert "有道像它的:番茄炒蛋," in refused(A, "番茄炒·蛋和粥") and eaten_at(s2) is None    # only as the whole text


@pytest.mark.parametrize("sep", list("、，,；;＋+／/&。"))
def test_a_list_is_not_one_dishs_name(hungry, sep):
    now = hungry["now"]
    one, _ = pot(A, "咕噜肉炒包菜", now - 60)
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    out = tools.call("eat", {"meal": f"咕噜肉{sep}炒包菜"}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and eaten_at(one) is None, out.text


def test_a_list_names_no_dish_made_of_its_parts(hungry):
    sid, _ = pot(A, "番茄炒蛋", hungry["now"] - 60)
    assert "有道像它的:番茄炒蛋," in refused(A, "番茄、炒蛋")
    assert untouched(A, sid, rows=1)


@pytest.mark.parametrize("meal", ["煎蛋/培根", "煎蛋/培根🥓", "「煎蛋/培根」。", "煎蛋 / 培根", "煎蛋培根", "煎蛋·培根",
                                  "煎蛋/培·根", "「煎·蛋培根」！"])
def test_a_name_written_with_the_same_punctuation_is_still_the_whole_name(hungry, meal):
    now = hungry["now"]
    both, _ = pot(A, "煎蛋/培根", now - 60, outcome="burnt")
    egg, _ = pot(A, "煎蛋", now - 60)
    bacon, _ = pot(A, "培根", now - 60)
    tools.call("eat", {"meal": meal}, A, key="k1")
    assert eaten_at(both) == now and eaten_at(egg) is None and eaten_at(bacon) is None


def test_brackets_in_a_name_may_be_written_either_way(hungry):
    for i, meal in enumerate(("咕噜肉(微辣)", "咕噜肉「微辣」", "咕噜肉微辣")):
        sid, _ = pot(A, "咕噜肉（微辣）", hungry["now"] - 60)
        tools.call("eat", {"meal": meal}, A, key=f"k{i}")
        assert eaten_at(sid) == hungry["now"], meal


@pytest.mark.parametrize("mark", list("·・-"))
def test_a_mark_inside_a_name_is_not_an_edge(hungry, mark):
    sid, _ = pot(A, "蛋花汤", hungry["now"] - 60)
    for meal in (f"番茄{mark}蛋花汤", f"蛋花汤{mark}小份"):
        assert "有道像它的:蛋花汤," in refused(A, meal)
        assert untouched(A, sid, rows=1)
    other, _ = pot(A, f"番茄{mark}炒蛋", hungry["now"] - 60)
    tools.call("eat", {"meal": f"番茄{mark}炒蛋和粥"}, A, key="k1")
    assert eaten_at(other) == hungry["now"]


def test_eaten_and_alike_are_both_told(hungry):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "蛋花汤", now - 60)
    s3, _ = pot(A, "三鲜水饺", now - 60)
    out = tools.call("eat", {"meal": "咕噜肉和番茄蛋花汤，还有水饺"}, A, key="k1")
    assert "菜单划掉：咕噜肉 ✓" in out.text
    assert "菜单里有道像它的：蛋花汤（菜名前后连着别的字" in out.text
    assert "菜单里有道像它的：三鲜水饺（报的像是简称" in out.text
    assert eaten_at(s1) == now and eaten_at(s2) is None and eaten_at(s3) is None
    assert sat(A) == pytest.approx(gain("great")) and len(pending_rows(A)) == 2


def test_still_on_the_fire_is_told_with_what_is_alike_and_eats_nothing(hungry):
    sid, _ = pot(A, "蛋花汤", hungry["now"] - 60)
    c = kitchen._conn()
    c.execute("INSERT INTO cook_sessions (id,who,dish,note,duration_seconds,started_at,status,created_at)"
              " VALUES ('fire',?,'番茄蛋花汤','',600,?,'cooking',?)", (A, hungry["now"], hungry["now"]))
    c.commit()
    c.close()
    text = refused(A, "番茄蛋花汤")
    assert "『番茄蛋花汤』还在火上" in text and "菜单里有道像它的：蛋花汤" in text
    assert untouched(A, sid, rows=1)


def test_food_gone_from_the_fridge_meanwhile_is_not_a_plain_meal(hungry, monkeypatch):
    monkeypatch.setattr(kitchen, "can_eat", lambda who, meal, now=None: {"ok": True, "why": "raw", "text": ""})
    assert refused(A, "苹果") == "没吃成:桌上没有苹果,想吃得先做。"
    assert untouched(A, rows=0)


def test_spoiled_pot_makes_dizzy_with_its_own_name(hungry):
    now = hungry["now"]
    pot(A, "咕噜肉", now - 60)
    pot(A, "炒包菜", now - 60, outcome="spoiled")
    tools.call("eat", {"meal": "咕噜肉＋炒包菜"}, A, key="k1")
    assert fridge.overview(A)["dizzy"]["dish"] == "炒包菜"


def test_her_dishes_each_count_as_a_meal(hungry, pulses):
    menu.add("咕噜肉", "human", A)
    menu.add("炒包菜", "human", A)
    d = kitchen.eat_detail(A, "咕噜肉＋炒包菜", key="k1",
                           menu_rows=[r for r in menu.list_rows(for_who=A, pending=True)])
    assert [p["outcome"] for p in d["portions"]] == ["her", "her"]
    assert sat(A) == pytest.approx(2 * gain("her"))
    assert pulses == []


def test_nothing_crossed_off_stays_one_plain_meal(hungry):
    d = kitchen.eat_detail(A, "外面的拉面和饺子", key="k1")
    assert [p["outcome"] for p in d["portions"]] == ["her"]
    assert sat(A) == pytest.approx(gain("her"))


def test_each_pot_gets_a_plate_and_its_receipt_line(hungry):
    """Two dishes cooked by recipe, each eaten for the first time: the new-dish sentence of both."""
    from kitchenette import service
    play_on("dishwash", "recipes_public", "recipe_cook", "new_dish_bonus")
    fridge.buy_her(A, ["tomato", "egg"])
    for dish, recipe, ing in (("西红柿炒鸡蛋", "hc-d9b1068d", ["番茄", "鸡蛋×2"]), ("蒸水蛋", "hc-e0a19bc9", ["鸡蛋"])):
        r = tools.call("kitchen_cook", {"dish": dish, "minutes": 10, "ingredients": ing, "recipe": recipe}, A)
        assert not r.is_error, r.text
    hungry["now"] += 601
    service.scan_all()
    out = tools.call("eat", {"meal": "西红柿炒鸡蛋和蒸水蛋"}, A, key="k1")
    for dish in ("西红柿炒鸡蛋", "蒸水蛋"):
        assert f"第一次吃到照谱做成的「{dish}」,体力多回了一点。" in out.text
    assert [h["rule"] for h in stamina.history(A, 20)].count("new_dish") == 2
    c = kitchen._conn()
    plates = sorted(r[0] for r in c.execute("SELECT dish FROM dishes WHERE who=?", (A,)).fetchall())
    firsts = c.execute("SELECT COUNT(*) FROM recipe_firsts WHERE who=?", (A,)).fetchone()[0]
    c.close()
    assert plates == sorted(["西红柿炒鸡蛋", "蒸水蛋"]) and firsts == 2


# ── 2. one bite crosses off one row of a name ────────────────────────────

def test_two_rows_of_one_dish_eats_the_one_without_worms(hungry):
    now = hungry["now"]
    bad, bad_row = pot(A, "溏心蛋", now - DAY, outcome="spoiled", worm="noted")
    good, good_row = pot(A, "溏心蛋", now - 600)
    out = tools.call("eat", {"meal": "溏心蛋"}, A, key="k1")
    assert out.text.count("菜单划掉：溏心蛋") == 1
    assert eaten_at(good) == now and eaten_at(bad) is None
    assert pending_rows(A) == [(bad_row, "溏心蛋")]
    assert fridge.overview(A)["dizzy"] is None
    assert sat(A) == pytest.approx(gain("great"))


def test_two_good_rows_of_one_dish_eats_the_earliest(hungry):
    now = hungry["now"]
    first, _ = pot(A, "溏心蛋", now - 3600)
    second, second_row = pot(A, "溏心蛋", now - 600)
    tools.call("eat", {"meal": "溏心蛋"}, A, key="k1")
    assert eaten_at(first) == now and eaten_at(second) is None
    assert pending_rows(A) == [(second_row, "溏心蛋")]


# ── 3. a pot just served, not on the menu yet ────────────────────────────

def test_just_served_pot_eaten_by_a_meal_naming_it(hungry):
    now = hungry["now"]
    sid, _ = pot(A, "咕噜肉", now - 60, outcome="burnt", hung=False)
    for meal in ("吃了咕噜肉", "糖醋咕噜肉", "咕噜肉盖饭"):
        with pytest.raises(menu.EatRefused) as e:
            menu.eat(A, meal, key=meal)
        assert "有道像它的:咕噜肉," in e.value.text and untouched(A, sid, rows=0)
    menu.eat(A, "咕噜肉，好吃", key="k1")
    assert eaten_at(sid) == now and sat(A) == pytest.approx(gain("burnt"))
    added = []
    kitchen.process_due(find_menu=lambda s: None, add_menu=lambda s: added.append(s) or "r", wake=lambda m: kitchen.WAKE_SENT,
                        float_event=lambda s, ok: None, in_quiet=False, busy=lambda: False, who=A)
    assert added == []          # eaten before it reached the menu: never put up


def _rename_meanwhile(monkeypatch, dish, new):
    real = menu._one_row_per_dish

    def chosen_then_renamed(who, rows, now):
        out = real(who, rows, now)
        for d in out:
            if d["dish"] == dish:
                menu.patch(d["id"], {"dish": new})
        return out
    monkeypatch.setattr(menu, "_one_row_per_dish", chosen_then_renamed)


def test_a_row_renamed_meanwhile_is_not_eaten(hungry, monkeypatch):
    play_on("dishwash")
    sid, rid = pot(A, "咕噜肉", hungry["now"] - 60)
    _rename_meanwhile(monkeypatch, "咕噜肉", "红烧肉")
    assert refused(A, "咕噜肉") == "没吃成:咕噜肉那行刚刚被动过,先看一眼菜单。"
    assert untouched(A, sid, rows=1) and menu.get(rid)["dish"] == "红烧肉"


def test_a_row_renamed_meanwhile_leaves_the_others_eaten(hungry, monkeypatch):
    now = hungry["now"]
    s1, r1 = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    _rename_meanwhile(monkeypatch, "咕噜肉", "红烧肉")
    out = tools.call("eat", {"meal": "咕噜肉＋炒包菜"}, A, key="k1")
    assert "菜单划掉：炒包菜" in out.text and "菜单划掉：咕噜肉" not in out.text
    assert eaten_at(s1) is None and menu.get(r1)["eaten_ts"] is None and eaten_at(s2) == now
    assert sat(A) == pytest.approx(gain("burnt"))


def test_a_row_renamed_while_being_fed_is_fed_under_its_new_name(hungry, monkeypatch):
    sid, rid = pot(A, "咕噜肉", hungry["now"] - 60, outcome="burnt")
    real, done = kitchen.eat_detail, []

    def renamed_first(*a, **k):
        if not done:
            done.append(1)
            menu.patch(rid, {"dish": "红烧肉"})
        return real(*a, **k)
    monkeypatch.setattr(kitchen, "eat_detail", renamed_first)
    got = menu.feed(rid)
    assert got["outcome"] == "burnt" and got["row"]["dish"] == "红烧肉" and eaten_at(sid) == hungry["now"]
    assert [m["meal"] for m in menu.meals_since(A, since=0)["meals"]] == ["红烧肉"]
    assert sat(A) == pytest.approx(gain("burnt"))


def test_a_row_renamed_into_a_potion_while_being_fed_is_not_a_meal(hungry, monkeypatch):
    from kitchenette import potion
    sid, rid = pot(A, "咕噜肉", hungry["now"] - 60)
    real, done = kitchen.eat_detail, []

    def renamed_first(*a, **k):
        if not done:
            done.append(1)
            menu.patch(rid, {"dish": potion.NAME})
        return real(*a, **k)
    monkeypatch.setattr(kitchen, "eat_detail", renamed_first)
    with pytest.raises(potion.PotionError):              # nobody gave it an amount
        menu.feed(rid)
    assert untouched(A, sid, rows=1)


def test_food_in_the_fridge_is_eaten_though_a_dish_is_like_it(hungry):
    fridge.buy_her(A, ["apple"])
    row = menu.add("苹果派", "human", A)
    had = sum(b["qty"] for b in fridge.overview(A)["items"])
    out = tools.call("eat", {"meal": "苹果"}, A, key="k1")
    assert not out.is_error and "从冰箱拿了苹果直接吃了" in out.text
    assert "菜单里有道像它的：苹果派（报的像是简称" in out.text
    assert sum(b["qty"] for b in fridge.overview(A)["items"]) == had - 1
    assert sat(A) == pytest.approx(gain("raw")) and meals(A) == 1
    assert menu.get(row["id"])["eaten_ts"] is None and "菜单划掉" not in out.text


@pytest.mark.parametrize("meal", ["- 咕噜肉、炒包菜", "· 咕噜肉\n· 炒包菜", "- 咕噜肉\n- 炒包菜", "今天吃的：\n - 咕噜肉\n - 炒包菜",
                                  "-- 咕噜肉，炒包菜", "・咕噜肉、炒包菜"])
def test_a_bullet_is_an_edge(hungry, meal):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60)
    one, _ = pot(A, "咕噜肉炒包菜", now - 60)
    tools.call("eat", {"meal": meal}, A, key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and eaten_at(one) is None


def test_a_mark_after_a_name_on_the_line_is_not_a_bullet(hungry):
    sid, _ = pot(A, "蛋花汤", hungry["now"] - 60)
    for meal in ("番茄 - 蛋花汤", "- 番茄 - 蛋花汤", "- 番茄·蛋花汤", "粥\n番茄-蛋花汤"):
        assert "像它的:蛋花汤," in refused(A, meal)
        assert untouched(A, sid, rows=1)


def test_the_table_and_a_just_served_pot_share_one_look(hungry):
    now = hungry["now"]
    both, _ = pot(A, "炒包菜加煎蛋", now - 60)                     # on the menu
    egg, _ = pot(A, "煎蛋", now - 60, hung=False)                  # just served
    menu.eat(A, "炒包菜加煎蛋，饱了", key="k1")
    assert eaten_at(both) == now and eaten_at(egg) is None
    veg, _ = pot(A, "炒包菜", now - 60)
    long, _ = pot(A, "炒包菜配粥", now - 60, hung=False)           # just served, the longer one
    menu.eat(A, "炒包菜配粥，饱了", key="k2")
    assert eaten_at(long) == now and eaten_at(veg) is None


def test_a_row_taken_meanwhile_does_not_hand_its_name_to_a_shorter_pot(hungry, monkeypatch):
    now = hungry["now"]
    both, _ = pot(A, "炒包菜加煎蛋", now - 60)
    egg, _ = pot(A, "煎蛋", now - 60, hung=False)
    _take_row_meanwhile(monkeypatch, "炒包菜加煎蛋")[0] = now
    with pytest.raises(menu.EatRefused):
        menu.eat(A, "炒包菜加煎蛋，饱了", key="k1")
    assert eaten_at(both) is None and eaten_at(egg) is None and sat(A) == 0


def test_just_served_and_on_menu_in_one_meal(hungry):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="ok", hung=False)
    menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now
    assert sat(A) == pytest.approx(gain("great") + gain("ok"))


def test_just_served_pot_of_a_name_already_crossed_off_waits(hungry):
    now = hungry["now"]
    s1, _ = pot(A, "溏心蛋", now - 3600)
    s2, _ = pot(A, "溏心蛋", now - 60, hung=False)
    menu.eat(A, "溏心蛋", key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) is None


def test_round_tools_eat_uses_the_same_rule(hungry):
    now = hungry["now"]
    sid, _ = pot(B, "炒包菜", now - 60, hung=False)
    outside(B, "t0", "一盘炒包菜")
    assert eaten_at(sid) is None and sat(B) == pytest.approx(gain("her"))     # eaten elsewhere, the pot stays
    outside(B, "t1", "炒包菜和粥")
    assert eaten_at(sid) == now


def outside(who, tid, meal):
    kitchen.on_round_tools(who, [{"id": tid, "name": "srv__eat", "input": {"meal": meal}}])


# ── 4. feeding goes by the row ───────────────────────────────────────────

def test_feeding_eats_the_pot_behind_that_row(hungry):
    now = hungry["now"]
    older, older_row = pot(A, "煎蛋", now - 3600, outcome="burnt")
    newer, newer_row = pot(A, "煎蛋", now - 600)
    got = menu.feed(older_row)
    assert got["outcome"] == "burnt"
    assert eaten_at(older) == now and eaten_at(newer) is None
    got = menu.feed(newer_row)
    assert got["outcome"] == "great" and eaten_at(newer) == now


def test_feeding_her_own_dish_is_a_plain_meal(hungry):
    sid, _ = pot(A, "煎蛋", hungry["now"] - 600)
    row = menu.add("煎蛋", "human", A)
    assert menu.feed(row["id"])["outcome"] == "her"
    assert eaten_at(sid) is None


# ── 6. an old pot is never eaten again ───────────────────────────────────

def test_old_pot_with_row_gone_is_not_claimed_by_a_new_meal(hungry):
    now = hungry["now"]
    old, _ = pot(A, "煎蛋", now - 3 * DAY, outcome="spoiled", row_eaten=now - 3 * DAY + 60)
    with pytest.raises(menu.EatRefused):
        menu.eat(A, "煎蛋", key="k0")
    menu.add("煎蛋", "human", A)
    menu.eat(A, "煎蛋", key="k1")
    assert eaten_at(old) is None
    assert fridge.overview(A)["dizzy"] is None
    assert sat(A) == pytest.approx(gain("her"))
    assert kitchen.on_eat(A, "煎蛋", key="k2") == "her" and eaten_at(old) is None


# ── idempotency: a repeated key settles nothing ──────────────────────────

def test_same_key_twice_settles_once(hungry, pulses):
    now = hungry["now"]
    s1, r1 = pot(A, "咕噜肉", now - 60)
    s2, r2 = pot(A, "炒包菜", now - 60, outcome="burnt")
    rows = [{"id": r1, "dish": "咕噜肉"}, {"id": r2, "dish": "炒包菜"}]
    d = kitchen.eat_detail(A, "咕噜肉＋炒包菜", key="k1", menu_rows=rows, cross=False)
    assert [p["session_id"] for p in d["portions"]] == [s1, s2]
    v, n = sat(A), len(pulses)
    assert kitchen.eat_detail(A, "咕噜肉＋炒包菜", key="k1", menu_rows=rows, cross=False) is None
    assert sat(A) == pytest.approx(v) and len(pulses) == n


def test_a_bite_failing_halfway_settles_nothing(hungry, monkeypatch):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60)
    real = fridge.settle_meal_in_tx
    calls = {"n": 0}

    def flaky(conn, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("disk")
        return real(conn, *a, **k)
    monkeypatch.setattr(fridge, "settle_meal_in_tx", flaky)
    with pytest.raises(RuntimeError):
        menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) is None and eaten_at(s2) is None
    assert len(pending_rows(A)) == 2 and sat(A) == pytest.approx(0)
    monkeypatch.setattr(fridge, "settle_meal_in_tx", real)
    menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and pending_rows(A) == []


# ── 5. the small places: the same name, written a little differently ────

def _cook(who, dish, minutes=10):
    fridge.buy_her(who, ["egg"])
    return kitchen._exec_cook(None, {"dish": dish, "minutes": minutes, "ingredients": ["鸡蛋"]}, who)


def test_cook_retry_cancel_and_still_cooking_by_the_same_name(clock):
    assert not _cook(A, "红烧肉")[1]
    text, err = _cook(A, " 红烧 肉🍖")
    assert not err and "红烧肉" in text
    c = kitchen._conn()
    assert c.execute("SELECT COUNT(*) FROM cook_sessions").fetchone()[0] == 1
    c.close()
    r = kitchen.can_eat(A, "红烧 肉")
    assert r["why"] == "cooking" and "『红烧肉』" in r["text"]
    r = kitchen.can_eat(A, "吃了红烧肉")                          # a hint only: "contains" is enough
    assert r["why"] == "cooking" and "『红烧肉』" in r["text"]
    assert kitchen.can_eat(A, "烧肉")["why"] == "none"
    assert kitchen._exec_cancel({"dish": "红烧肉饭"}, A)[1]
    text, err = kitchen._exec_cancel({"dish": "🍖红烧肉"}, A)
    assert not err and "红烧肉" in text


def test_toss_wormy_dish_by_the_same_name(clock):
    now = clock["now"]
    sid, rid = pot(B, "虾仁炒蛋", now - DAY, outcome="spoiled", worm="noted")
    assert kitchen.toss_wormed_dish(B, "虾仁炒蛋饭", key="t0") is None
    text = kitchen.toss_wormed_dish(B, " 虾仁 炒蛋 ", key="t1")
    assert text and "『虾仁炒蛋』" in text
    assert menu.get(rid) is None


def test_fridge_names_written_differently_but_not_a_longer_name(clock):
    assert fridge.resolve("苹果") == "apple"
    for text in ("苹果", "🍎苹果", " 苹 果 ", "苹果！"):
        assert fridge.eat_name(text) == "苹果"
    assert fridge.eat_name("苹果派") is None and fridge.eat_name("苹、果") is None
    fridge.buy_her(B, ["apple"])
    assert kitchen.can_eat(B, "🍎苹果")["why"] == "raw"
    assert kitchen.can_eat(B, "苹果派")["ok"] is False
    assert kitchen.on_eat(B, "🍎 苹果", key="r1") == "raw"


# ── the whole bite is one: replays, races and failures halfway ───────────

def meals(who):
    return len(menu.meals_since(who, since=0)["meals"])


def test_same_key_through_eat_returns_the_first_receipt_and_writes_nothing(hungry, pulses):
    now = hungry["now"]
    pot(A, "咕噜肉", now - 60)
    first = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    assert not first.is_error and meals(A) == 1
    v, n = sat(A), len(pulses)
    again = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    assert not again.is_error and again.text == first.text
    assert meals(A) == 1 and sat(A) == pytest.approx(v) and len(pulses) == n     # no second rest either
    # nothing on the table to cross off: eaten straight from the fridge, once
    fridge.buy_her(B, ["apple"])
    out = tools.call("eat", {"meal": "苹果"}, B, key="k2")
    v, apples = sat(B), fridge.overview(B)["items"]
    assert tools.call("eat", {"meal": "苹果"}, B, key="k2").text == out.text
    assert meals(B) == 1 and sat(B) == pytest.approx(v) and fridge.overview(B)["items"] == apples


def test_key_settled_by_an_older_version_is_not_eaten_again(hungry):
    fridge.settle_meal(A, 40, key="eat:old")         # what an older version left: no receipt kept
    v = sat(A)
    assert menu.eat(A, "外面的拉面", key="old") == "这一口已经算过了：外面的拉面。"
    assert meals(A) == 0 and sat(A) == pytest.approx(v)


def test_bite_settled_by_an_older_version_gets_no_second_rest(hungry):
    fridge.settle_meal(A, 40, key="eat:old")         # an older version ate it and gave its rest then
    v, before = sat(A), len(rests(A))
    out = tools.call("eat", {"meal": "外面的拉面"}, A, key="old")
    assert not out.is_error and out.text == "这一口已经算过了：外面的拉面。"
    assert len(rests(A)) == before and meals(A) == 0 and sat(A) == pytest.approx(v)


def _take_row_meanwhile(monkeypatch, *dishes):
    """Between the bite choosing its rows and crossing them off, those rows leave the table."""
    real = menu._one_row_per_dish

    def chosen_then_taken(who, rows, now):
        out = real(who, rows, now)
        for d in out:
            if d["dish"] in dishes:
                menu.patch(d["id"], {"eaten_at": hungry_now[0]})
        return out
    hungry_now = [None]
    monkeypatch.setattr(menu, "_one_row_per_dish", chosen_then_taken)
    return hungry_now


def test_rows_all_taken_meanwhile_is_not_a_free_meal(hungry, monkeypatch):
    play_on("dishwash")
    fridge.buy_her(A, ["apple"])
    menu.add("苹果", "human", A)
    apples = fridge.overview(A)
    _take_row_meanwhile(monkeypatch, "苹果")[0] = hungry["now"]
    with pytest.raises(menu.EatRefused) as e:
        menu.eat(A, "苹果", key="k1")
    assert e.value.text == "没吃成:苹果那行刚刚被动过,先看一眼菜单。"
    assert sat(A) == pytest.approx(0) and meals(A) == 0
    assert fridge.overview(A)["items"] == apples["items"]           # nothing taken from the fridge
    c = kitchen._conn()
    assert c.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 0
    c.close()


def test_rows_partly_taken_meanwhile_settles_only_what_was_eaten(hungry, monkeypatch):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    _take_row_meanwhile(monkeypatch, "炒包菜")[0] = now
    out = menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert "菜单划掉：咕噜肉" in out and "菜单划掉：炒包菜" not in out
    assert eaten_at(s1) == now and eaten_at(s2) is None
    assert sat(A) == pytest.approx(gain("great"))


def test_feeding_waits_for_a_bite_in_progress(hungry):
    import threading
    _, rid = pot(A, "煎蛋", hungry["now"] - 60)
    done = []
    with kitchen.due_lock(A):
        th = threading.Thread(target=lambda: done.append(menu.feed(rid)))
        th.start()
        th.join(0.3)
        assert th.is_alive() and done == []
    th.join(5)
    assert done and done[0]["outcome"] == "great"


def test_feeding_that_fails_halfway_leaves_the_row_and_can_be_retried(hungry, monkeypatch):
    now = hungry["now"]
    sid, rid = pot(A, "煎蛋", now - 60)
    real = playkit.on_eat_in_tx

    def broken(conn, who, **kw):
        raise RuntimeError("disk")
    monkeypatch.setattr(playkit, "on_eat_in_tx", broken)
    with pytest.raises(RuntimeError):
        menu.feed(rid)
    assert menu.get(rid)["eaten_at"] is None and eaten_at(sid) is None
    assert meals(A) == 0 and sat(A) == pytest.approx(0)
    monkeypatch.setattr(playkit, "on_eat_in_tx", real)
    assert menu.feed(rid)["outcome"] == "great"
    assert menu.get(rid)["eaten_at"] is not None and eaten_at(sid) == now and meals(A) == 1
    with pytest.raises(menu.MenuError) as e:
        menu.feed(rid)
    assert e.value.code == "already_eaten"


def test_stamina_failing_on_the_second_pot_undoes_the_whole_bite(hungry, monkeypatch):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    real = stamina.pulse_in_tx
    calls = {"n": 0}

    def flaky(conn, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("disk")
        return real(conn, *a, **k)
    monkeypatch.setattr(stamina, "pulse_in_tx", flaky)
    before = stamina.read(A)
    with pytest.raises(RuntimeError):
        menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) is None and eaten_at(s2) is None and len(pending_rows(A)) == 2
    assert sat(A) == pytest.approx(0) and meals(A) == 0 and stamina.read(A) == pytest.approx(before)
    assert kitchen.bite_done(A, "k1") is None
    menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    delta = config.get().stamina_outcome_delta
    assert eaten_at(s1) == now and eaten_at(s2) == now and meals(A) == 1
    assert stamina.read(A) == pytest.approx(before + delta["great"] + delta["burnt"])


def test_eat_from_outside_crosses_off_the_menu_like_eat(hungry):
    now = hungry["now"]
    sid, rid = pot(B, "炒包菜", now - 60, outcome="ok")
    outside(B, "t1", "炒包菜、外面的拉面")
    assert eaten_at(sid) == now and menu.get(rid)["eaten_ts"] == now
    assert sat(B) == pytest.approx(gain("ok")) and meals(B) == 0
    outside(B, "t1", "炒包菜、外面的拉面")
    assert sat(B) == pytest.approx(gain("ok"))


def test_eat_from_outside_naming_no_dish_leaves_the_table_alone(hungry):
    sid, _ = pot(B, "蛋花汤", hungry["now"] - 60)
    outside(B, "t1", "番茄蛋花汤")
    assert eaten_at(sid) is None and len(pending_rows(B)) == 1
    assert sat(B) == pytest.approx(gain("her")) and meals(B) == 0             # a meal eaten elsewhere, as before


def rests(who):
    return [h for h in stamina.history(who, 100) if h["rule"] == "rest"]


def test_rest_that_cannot_be_written_undoes_the_bite_and_it_can_be_retried(hungry, monkeypatch):
    import sqlite3

    from kitchenette import inline
    play_on("dishwash")
    sid, _ = pot(A, "咕噜肉", hungry["now"] - 60)
    real = stamina.pulse_in_tx
    broken = [True]

    def rest_fails(conn, who, delta, now, rule=""):
        if rule == "rest" and broken:
            raise sqlite3.OperationalError("disk I/O error")
        return real(conn, who, delta, now, rule=rule)
    monkeypatch.setattr(stamina, "pulse_in_tx", rest_fails)
    r = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    assert r.is_error and r.text == "没吃成:厨房的账本写不进去(OperationalError)。"
    assert untouched(A, sid, rows=1) and kitchen.bite_done(A, "k1") is None
    got = inline.execute(A, "[吃 咕噜肉]", "m1")[0]
    assert not got.ok and untouched(A, sid, rows=1)
    broken.clear()
    got = inline.execute(A, "[吃 咕噜肉]", "m1")[0]                # the same reply, sent again
    assert got.ok and eaten_at(sid) == hungry["now"] and len(rests(A)) == 1 and meals(A) == 1
    assert inline.execute(A, "[吃 咕噜肉]", "m1")[0].text == got.text
    assert len(rests(A)) == 1 and meals(A) == 1


def test_a_fault_that_is_not_the_databases_is_raised_and_not_kept_as_an_answer(hungry, monkeypatch):
    """Nothing says it can be tried again; the reply is not answered either, so it can be."""
    from kitchenette import inline
    sid, _ = pot(A, "咕噜肉", hungry["now"] - 60)
    menu.add("粥", "human", A)
    real = playkit.on_eat_in_tx

    def faulty(conn, who, **kw):
        if kw["meal"] == "咕噜肉":
            raise TypeError("a bug")
        return real(conn, who, **kw)
    monkeypatch.setattr(playkit, "on_eat_in_tx", faulty)
    with pytest.raises(TypeError):
        tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    reply = "[吃 粥]\n[吃 咕噜肉]"
    with pytest.raises(TypeError):
        inline.execute(A, reply, "m1")
    assert eaten_at(sid) is None and kitchen.bite_done(A, "k1") is None and meals(A) == 1      # the porridge
    c = kitchen._conn()
    kept = c.execute("SELECT COUNT(*) FROM once_keys WHERE key LIKE 'inline:%'").fetchone()[0]
    c.close()
    assert kept == 1                                                        # only the porridge is answered
    monkeypatch.setattr(playkit, "on_eat_in_tx", real)
    got = inline.execute(A, reply, "m1")
    assert [r.ok for r in got] == [True, True] and eaten_at(sid) == hungry["now"] and meals(A) == 2


def test_a_bite_that_succeeds_always_has_its_rest(hungry, monkeypatch):
    """The key is recorded with the rest: nothing is left to a later step."""
    pot(A, "咕噜肉", hungry["now"] - 60)
    monkeypatch.setattr(stamina, "settle_call", lambda *a, **k: pytest.fail("settled outside the bite"))
    monkeypatch.setattr(stamina, "pulse", lambda *a, **k: pytest.fail("settled outside the bite"))
    before = stamina.read(A)
    first = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    again = tools.call("eat", {"meal": "咕噜肉"}, A, key="k1")
    assert first.text == again.text and len(rests(A)) == 1
    assert stamina.read(A) == pytest.approx(before + 0.10 + config.get().stamina_outcome_delta["great"])


def test_who_gets_the_rest_for_eating_and_who_does_not(hungry):
    now = hungry["now"]
    menu.add("煎蛋", "human", A)
    pot(A, "咕噜肉", now - 60)
    menu.eat(A, "煎蛋", key="direct")                                   # not a tool call: the round's business
    menu.feed(menu.add("煎蛋", "human", A)["id"])                        # fed
    outside(A, "t1", "咕噜肉")                                          # a host's own tool
    assert tools.call("eat", {"meal": "没有的菜"}, A, key="k0").is_error   # refused
    assert rests(A) == []
    fridge.buy_her(A, ["apple"])
    tools.call("eat", {"meal": "苹果"}, A, key="k1")                     # straight from the fridge
    assert len(rests(A)) == 1
    config.override(stamina_auto_account=False)                         # the rounds are accounted for elsewhere
    tools.call("eat", {"meal": "苹果"}, A, key="k2")
    assert len(rests(A)) == 1
    config.override(stamina_auto_account=True)
    tools.call("eat", {"meal": "苹果"}, A, key="k2")                     # a retry is not a reason to give it now
    assert len(rests(A)) == 1
    config.override(stamina_enabled=False)
    menu.add("粥", "human", A)
    assert not tools.call("eat", {"meal": "粥"}, A, key="k3").is_error
    config.override(stamina_enabled=True)
    assert len(rests(A)) == 1


def test_a_potion_and_a_snack_are_settled_as_before(hungry, monkeypatch):
    from kitchenette import potion
    calls = []
    real = stamina.settle_call
    monkeypatch.setattr(stamina, "settle_call", lambda who, name, **k: calls.append((name, k)) or real(who, name, **k))
    in_tx = []
    real_tx = stamina.settle_call_in_tx
    monkeypatch.setattr(stamina, "settle_call_in_tx",
                        lambda conn, who, name, now, key: in_tx.append(name) or real_tx(conn, who, name, now, key))
    potion.hang(A, 30, None, "human")
    assert not tools.call("eat", {"meal": "精力补充药剂"}, A, key="p1").is_error
    assert calls == [] and in_tx == [] and rests(A) == []
    assert not tools.call("snack_eat", {"name": "布丁"}, A, key="s1").is_error
    tools.call("kitchen_status", {}, A)
    assert calls == [("snack_eat", {}), ("kitchen_status", {})] and in_tx == []
    menu.add("粥", "human", A)
    tools.call("eat", {"meal": "粥"}, A, key="k1")
    assert in_tx == ["eat"] and len(calls) == 2


def test_eating_set_up_as_work_is_charged_once_per_round(hungry):
    config.override(stamina_rest={}, stamina_work={"eat": "meal", "kitchen_status": "kitchen"})
    for i in range(2):
        menu.add("粥", "human", A)
        assert not tools.call("eat", {"meal": "粥"}, A, key=f"k{i}").is_error
    tools.call("kitchen_status", {}, A)
    cfg = config.get()
    work = [h["delta"] for h in stamina.history(A, 20) if h["rule"] == "work"]
    assert sorted(work) == pytest.approx(sorted([-(cfg.stamina_cost_base + cfg.stamina_cost_per_kind), -cfg.stamina_cost_per_kind]))


def test_same_key_from_two_roles_is_two_bites(hungry):
    now = hungry["now"]
    sa, _ = pot(A, "咕噜肉", now - 60)
    sb, _ = pot(B, "炒包菜", now - 60, outcome="ok")
    a = tools.call("eat", {"meal": "咕噜肉"}, A, key="same")
    b = tools.call("eat", {"meal": "炒包菜"}, B, key="same")
    assert not b.is_error and b.text != a.text and "菜单划掉：炒包菜" in b.text
    assert eaten_at(sa) == now and eaten_at(sb) == now
    assert sat(B) == pytest.approx(gain("ok")) and meals(B) == 1
    assert len(rests(A)) == 1 and len(rests(B)) == 1
    menu.add("煎蛋", "human", A)
    menu.add("煎蛋", "human", B)
    assert kitchen.bite_done(A, "x") is None
    menu.eat(A, "煎蛋", key="x")
    assert kitchen.bite_done(B, "x") is None and "菜单划掉：煎蛋" in menu.eat(B, "煎蛋", key="x")


def test_a_round_reporting_the_eat_tool_does_not_settle_the_bite_again(hungry):
    from kitchenette import service
    now = hungry["now"]
    sid, _ = pot(A, "咕噜肉", now - 60)
    tools.call("eat", {"meal": "咕噜肉"}, A, key="call-1")
    v, n, st = sat(A), meals(A), stamina.read(A)
    res = service.settle_round(A, [{"name": "srv__eat", "id": "call-1", "input": {"meal": "咕噜肉"}}], round_id="r1")
    assert res["receipts"] == [] and not res["duplicate"]
    assert sat(A) == pytest.approx(v) and meals(A) == n and stamina.read(A) == pytest.approx(st)
    assert eaten_at(sid) == now


def test_eating_and_feeding_one_row_at_once_only_one_wins(hungry, monkeypatch):
    """The feeding arrives exactly between the bite choosing its row and settling it."""
    import threading
    now = hungry["now"]
    sid, rid = pot(A, "煎蛋", now - 60)
    chosen, fed = threading.Event(), threading.Event()
    real = menu._one_row_per_dish
    got = {}

    def choose_then_wait(who, rows, now):
        out = real(who, rows, now)
        chosen.set()
        fed.wait(0.5)
        return out
    monkeypatch.setattr(menu, "_one_row_per_dish", choose_then_wait)

    def feed():
        chosen.wait(5)
        try:
            got["feed"] = menu.feed(rid)
        except menu.MenuError as e:
            got["feed"] = e
        fed.set()
    th = threading.Thread(target=feed)
    th.start()
    ate = tools.call("eat", {"meal": "煎蛋"}, A, key="k1")
    th.join(10)
    assert not ate.is_error and isinstance(got["feed"], menu.MenuError) and got["feed"].code == "already_eaten"
    assert eaten_at(sid) == now and meals(A) == 1
    assert sat(A) == pytest.approx(gain("great"))


def test_receipt_failing_to_save_undoes_the_bite_and_it_can_be_retried(hungry, monkeypatch):
    now = hungry["now"]
    s1, _ = pot(A, "咕噜肉", now - 60)
    s2, _ = pot(A, "炒包菜", now - 60, outcome="burnt")
    real = fridge._mark_once

    def receipt_fails(conn, key, result=""):
        if key.startswith("eat_receipt:"):
            raise RuntimeError("disk")
        return real(conn, key, result)
    monkeypatch.setattr(fridge, "_mark_once", receipt_fails)
    with pytest.raises(RuntimeError):
        menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) is None and eaten_at(s2) is None and len(pending_rows(A)) == 2
    assert meals(A) == 0 and sat(A) == pytest.approx(0) and kitchen.bite_done(A, "k1") is None
    monkeypatch.setattr(fridge, "_mark_once", real)
    out = menu.eat(A, "咕噜肉＋炒包菜", key="k1")
    assert eaten_at(s1) == now and eaten_at(s2) == now and meals(A) == 1
    assert kitchen.bite_done(A, "k1") == out
