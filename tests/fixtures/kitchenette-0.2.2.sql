-- A kitchen database as munch-kitchenette 0.2.2 left it (`sqlite3 kitchenette.db .dump`), for
-- tests/test_upgrade_from_022.py. Made by running 0.2.2 itself (its REST app and its tools, in one process,
-- dev clock on, role "companion", every upgrade switch off): pork, cabbage, tomatoes and eggs bought;
-- 咕噜肉 and 炒白菜 cooked, served and eaten in one meal 「咕噜肉＋炒白菜」 with key call-eat-1 (both menu rows
-- crossed off, both pots left with eaten_at empty: what 0.2.2 did with a meal naming two dishes);
-- 番茄炒蛋 cooked, served and eaten with key call-eat-2 (pot marked eaten); 蛋花汤 and 煎蛋 cooked and served,
-- still on the menu when 0.2.2 stopped, next to 饭团 put up by the human with the note 路上买的.
PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;
CREATE TABLE batches (
  id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  item_id TEXT NOT NULL,
  qty INTEGER NOT NULL,
  bought_at REAL NOT NULL,
  by_who TEXT NOT NULL,                 -- self | her
  source TEXT NOT NULL DEFAULT '',
  wormed_at REAL,                       -- when a spoiled fruit grew worms
  shelf_days REAL                       -- shelf life frozen at purchase (custom kinds only)
);
INSERT INTO batches VALUES('2a18b66a3123426ab52159c053ed16ca','companion','tomato',2,1796221483.814886809,'her','her',NULL,NULL);
INSERT INTO batches VALUES('fd3870c643ec409ab58a266cd5fdd63b','companion','egg',3,1796221483.814886809,'her','her',NULL,NULL);
CREATE TABLE coupons (
  who TEXT PRIMARY KEY,
  count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE once_keys (
  key TEXT PRIMARY KEY,
  at REAL NOT NULL,
  result TEXT NOT NULL DEFAULT ''
);
INSERT INTO once_keys VALUES('worm_since',1796221483.818160058,'');
INSERT INTO once_keys VALUES('fruit_worm_since',1796221483.818160058,'');
INSERT INTO once_keys VALUES('note:kitchen.served:dbac1bfa60484094812ccb0c390d7944',1796222683.862490892,'');
INSERT INTO once_keys VALUES('note:kitchen.served:224c806154814a74bb590a736b115039',1796222683.864489078,'');
INSERT INTO once_keys VALUES('fill:eat:call-eat-1',1796222743.878945112,'');
INSERT INTO once_keys VALUES('note:kitchen.served:46a6c1fa86944ed8b93ad5de5e057f70',1796234143.952692986,'');
INSERT INTO once_keys VALUES('fill:eat:call-eat-2',1796234203.963222981,'');
INSERT INTO once_keys VALUES('note:kitchen.served:7b0829a9ae0147bc91f2813b276a4b53',1796242004.024338006,'');
INSERT INTO once_keys VALUES('note:kitchen.served:55ca77ffe57344ef9a2c08c2c811a521',1796242004.026241064,'');
INSERT INTO once_keys VALUES('note:menu.posted:288febe1566544eda17b7220232c38ff',1796242064.036002159,'');
CREATE TABLE fridge_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  who TEXT NOT NULL,
  at REAL NOT NULL,
  kind TEXT NOT NULL,
  text TEXT NOT NULL
);
INSERT INTO fridge_log VALUES(1,'companion',1796221483.814886809,'bought','用户买了猪肉×1、白菜×1、番茄×3、鸡蛋×6');
CREATE TABLE appetite (
  who TEXT PRIMARY KEY,
  satiety REAL NOT NULL,
  satiety_at REAL NOT NULL,
  dizzy_until REAL,
  dizzy_dish TEXT,
  dizzy_since REAL,
  dizzy_over_told INTEGER NOT NULL DEFAULT 1,
  hungry_told INTEGER NOT NULL DEFAULT 0
);
INSERT INTO appetite VALUES('companion',100.0,1796234203.95964098,NULL,NULL,NULL,1,0);
CREATE TABLE kinds (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  pack_qty INTEGER NOT NULL DEFAULT 1,
  shelf_days REAL,
  raw_edible INTEGER NOT NULL DEFAULT 0,
  art_state TEXT NOT NULL DEFAULT 'pending',
  art_v INTEGER NOT NULL DEFAULT 0,
  art_sizes TEXT NOT NULL DEFAULT '',
  art_err TEXT NOT NULL DEFAULT '',
  art_req INTEGER NOT NULL DEFAULT 1,   -- which drawing request this is; a finished drawing only lands if it matches
  created_at REAL NOT NULL,
  removed_at REAL
);
CREATE TABLE cook_sessions (
  id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  dish TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  duration_seconds INTEGER NOT NULL,
  started_at REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'cooking',   -- cooking | served | cancelled | ruined
  served_at REAL,
  cancelled_at REAL,
  menu_added_at REAL,
  menu_row_id TEXT,
  woke_at REAL,                             -- when the role was told the dish is ready
  created_at REAL NOT NULL,
  ingredients_json TEXT,
  outcome TEXT,                             -- great | ok | burnt | spoiled | ruined
  eaten_at REAL,
  worm_state TEXT,                          -- NULL | skipped | wormed | noted | tossed | gone
  wormed_at REAL,
  method TEXT
, recipe_id TEXT, recipe_version INTEGER, recipe_link TEXT, mishap_id TEXT, mishap_ver INTEGER);
INSERT INTO cook_sessions VALUES('dbac1bfa60484094812ccb0c390d7944','companion','咕噜肉','',600,1796222083.844859839,'served',1796222683.844859839,NULL,1796222683.859030962,'7da8dc18b4f14482a3036868ef497d8d',1796222683.863355876,1796222083.844859839,'[{"item_id": "pork", "name": "猪肉", "qty": 1, "freshness": "fresh", "batch_id": "c690cbf2f9e441c893e768f8edaf3672", "bought_at": 1796221483.8148868, "by": "her"}]','great',NULL,NULL,NULL,'stirfry',NULL,NULL,NULL,NULL,NULL);
INSERT INTO cook_sessions VALUES('224c806154814a74bb590a736b115039','companion','炒白菜','',600,1796222083.852540016,'served',1796222683.852540016,NULL,1796222683.861320018,'0089aa10a77442558422cccae3ec3c55',1796222683.865233899,1796222083.852540016,'[{"item_id": "cabbage", "name": "白菜", "qty": 1, "freshness": "fresh", "batch_id": "9ee0af5c5b6b4440830ca56357e7d66e", "bought_at": 1796221483.8148868, "by": "her"}]','great',NULL,NULL,NULL,'stirfry',NULL,NULL,NULL,NULL,NULL);
INSERT INTO cook_sessions VALUES('46a6c1fa86944ed8b93ad5de5e057f70','companion','番茄炒蛋','',600,1796233543.944715023,'served',1796234143.944715023,NULL,1796234143.951600791,'58242cb3b64245e68ca4e6893cdc8753',1796234143.953453063,1796233543.944715023,'[{"item_id": "tomato", "name": "番茄", "qty": 1, "freshness": "fresh", "batch_id": "2a18b66a3123426ab52159c053ed16ca", "bought_at": 1796221483.8148868, "by": "her"}, {"item_id": "egg", "name": "鸡蛋", "qty": 1, "freshness": "fresh", "batch_id": "fd3870c643ec409ab58a266cd5fdd63b", "bought_at": 1796221483.8148868, "by": "her"}]','great',1796234203.95964098,NULL,NULL,'stirfry',NULL,NULL,NULL,NULL,NULL);
INSERT INTO cook_sessions VALUES('55ca77ffe57344ef9a2c08c2c811a521','companion','蛋花汤','',600,1796241404.011198043,'served',1796242004.011198043,NULL,1796242004.023127079,'f8a9ec0b8ad04af1bdf33713338880f3',1796242004.026991128,1796241404.011198043,'[{"item_id": "egg", "name": "鸡蛋", "qty": 1, "freshness": "fresh", "batch_id": "fd3870c643ec409ab58a266cd5fdd63b", "bought_at": 1796221483.8148868, "by": "her"}]','great',NULL,NULL,NULL,'boil',NULL,NULL,NULL,NULL,NULL);
INSERT INTO cook_sessions VALUES('7b0829a9ae0147bc91f2813b276a4b53','companion','煎蛋','',300,1796241404.014270067,'served',1796241704.014270067,NULL,1796242004.020741939,'b816ebba0cef4eeeb7f551ba47b6dad5',1796242004.025084972,1796241404.014270067,'[{"item_id": "egg", "name": "鸡蛋", "qty": 1, "freshness": "fresh", "batch_id": "fd3870c643ec409ab58a266cd5fdd63b", "bought_at": 1796221483.8148868, "by": "her"}]','great',NULL,NULL,NULL,'fry',NULL,NULL,NULL,NULL,NULL);
CREATE TABLE worm_pending (
  who TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  dish TEXT NOT NULL,
  made_at REAL NOT NULL,
  at REAL NOT NULL,
  snack TEXT NOT NULL DEFAULT 'pudding',
  source TEXT NOT NULL DEFAULT 'dish'
);
CREATE TABLE worm_wakes (
  rid TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  at REAL NOT NULL,
  text TEXT NOT NULL DEFAULT '',
  done_at REAL,
  how TEXT
);
CREATE TABLE potions (
  menu_row_id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  pct INTEGER NOT NULL,                     -- stamina restored, in percentage points
  created_at REAL NOT NULL,
  state TEXT NOT NULL DEFAULT 'pending',    -- pending | taking | used
  taken_at REAL,
  used_at REAL,
  used_by TEXT,                             -- self | her
  energy_after REAL,
  memo TEXT NOT NULL DEFAULT ''
);
CREATE TABLE snack_log (
  id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  snack TEXT NOT NULL,
  variant TEXT NOT NULL DEFAULT '',
  day TEXT NOT NULL,                        -- snack day YYYY-MM-DD (rolls over at the boundary hour)
  by TEXT NOT NULL,                         -- self | her
  gain REAL NOT NULL,
  energy_delta REAL NOT NULL DEFAULT 0,     -- stamina actually added
  ts REAL NOT NULL
);
CREATE TABLE snack_caps (
  who TEXT NOT NULL,
  snack TEXT NOT NULL,
  cap INTEGER NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY (who, snack)
);
CREATE TABLE menu (
  id TEXT PRIMARY KEY,
  dish TEXT NOT NULL,
  note TEXT,
  by TEXT NOT NULL,
  for_who TEXT NOT NULL,
  eaten_at REAL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
INSERT INTO menu VALUES('7da8dc18b4f14482a3036868ef497d8d','咕噜肉','火候刚好','companion','companion',1796222743.871541023,1796222683.857423068,1796222743.873872995);
INSERT INTO menu VALUES('0089aa10a77442558422cccae3ec3c55','炒白菜','火候刚好','companion','companion',1796222743.871541023,1796222683.859831094,1796222743.872613191);
INSERT INTO menu VALUES('58242cb3b64245e68ca4e6893cdc8753','番茄炒蛋','火候刚好','companion','companion',1796234203.95964098,1796234143.950201035,1796234203.960600137);
INSERT INTO menu VALUES('b816ebba0cef4eeeb7f551ba47b6dad5','煎蛋','火候刚好','companion','companion',NULL,1796242004.01914692,1796242004.01914692);
INSERT INTO menu VALUES('f8a9ec0b8ad04af1bdf33713338880f3','蛋花汤','火候刚好','companion','companion',NULL,1796242004.021530151,1796242004.021530151);
INSERT INTO menu VALUES('288febe1566544eda17b7220232c38ff','饭团','路上买的','human','companion',NULL,1796242064.034035922,1796242064.034035922);
CREATE TABLE meals (
  id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  meal TEXT NOT NULL,
  note TEXT,
  at REAL NOT NULL
);
INSERT INTO meals VALUES('bbc2682a0bff45a89e06b74cd5b28f3b','companion','咕噜肉＋炒白菜',NULL,1796222743.871541023);
INSERT INTO meals VALUES('d703271e1b234a54a27ef1e5a8a2f27e','companion','番茄炒蛋',NULL,1796234203.95964098);
CREATE TABLE stamina (
  who TEXT PRIMARY KEY,
  value REAL NOT NULL,
  updated_at REAL NOT NULL,
  round_at REAL,                            -- when the current run of tool calls began
  round_kinds TEXT NOT NULL DEFAULT '[]',   -- kinds of work already charged in it
  round_cost REAL NOT NULL DEFAULT 0
);
INSERT INTO stamina VALUES('companion',0.8243763885108843504,1796241404.011723041,1796241404.011723041,'["kitchen"]',0.05999999999999999778);
CREATE TABLE stamina_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  who TEXT NOT NULL,
  at REAL NOT NULL,
  delta REAL NOT NULL,
  value REAL NOT NULL,
  rule TEXT NOT NULL DEFAULT ''
);
INSERT INTO stamina_log VALUES(1,'companion',1796222083.849921942,-0.05999999999999999778,0.6399999999999999023,'work');
INSERT INTO stamina_log VALUES(2,'companion',1796222743.879802942,0.1000000000000000055,0.7407071207062314589,'rest');
INSERT INTO stamina_log VALUES(3,'companion',1796233543.945259094,-0.05999999999999999778,0.6637071640575822328,'work');
INSERT INTO stamina_log VALUES(4,'companion',1796234203.95964098,0.02000000000000000041,0.7039510651228133575,'kitchen:great');
INSERT INTO stamina_log VALUES(5,'companion',1796234203.964722872,0.1000000000000000055,0.8039512040554538385,'rest');
INSERT INTO stamina_log VALUES(6,'companion',1796241404.011723041,-0.05999999999999999778,0.8243763885108843504,'work');
CREATE TABLE sleep_state (
  who TEXT PRIMARY KEY,
  asleep INTEGER NOT NULL DEFAULT 0,
  asleep_until REAL,
  factor REAL NOT NULL DEFAULT 1.0,
  updated_at REAL NOT NULL
);
CREATE TABLE notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  who TEXT NOT NULL,
  kind TEXT NOT NULL,
  text TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  payload_json TEXT NOT NULL DEFAULT '{}',
  dedupe_key TEXT UNIQUE,
  created_at REAL NOT NULL,
  taken_at REAL,
  pushed_at REAL,
  push_state TEXT
, claim_token TEXT, claim_at REAL);
INSERT INTO notes VALUES(1,'companion','fridge.bought','用户给你买了菜,放进冰箱了:猪肉×1、白菜×1、番茄×3、鸡蛋×6。','用户给你买了菜,放进冰箱了:猪肉×1、白菜×1、番茄×3、鸡蛋×6。','{"items": "猪肉×1、白菜×1、番茄×3、鸡蛋×6", "events": [{"items": "猪肉×1、白菜×1、番茄×3、鸡蛋×6"}]}',NULL,1796221483.820631028,NULL,NULL,NULL,NULL,NULL);
INSERT INTO notes VALUES(2,'companion','kitchen.served',unistr('【厨房·非用户发言】你 23:34 下锅的『咕噜肉』出锅了(共 10 分钟)。火候刚好。\u000a你 23:34 下锅的『炒白菜』出锅了(共 10 分钟)。火候刚好。\u000a你 02:45 下锅的『番茄炒蛋』出锅了(共 10 分钟)。火候刚好。\u000a你 04:56 下锅的『煎蛋』出锅了(共 5 分钟)。火候刚好。\u000a你 04:56 下锅的『蛋花汤』出锅了(共 10 分钟)。火候刚好。已挂到你的菜单上。'),'你 23:34 下锅的『咕噜肉』出锅了(共 10 分钟)。火候刚好。你 23:34 下锅的『炒白菜』出锅了(共 10 分钟)。火候刚好。你 02:45 下锅的『番茄炒蛋』出锅了(共 10 分钟)。火候刚好。你 04:56 下锅的『煎蛋』出锅了(共 5 分钟)。火候刚好。你 04:56 下锅的『蛋花汤』出锅了(共 10 分钟)。火候刚好。已挂到你的菜单上。','{"dish": "蛋花汤", "started_hm": "04:56", "minutes": "10", "menu_ok": "1", "outcome": "great", "session_id": "55ca77ffe57344ef9a2c08c2c811a521", "events": [{"dish": "咕噜肉", "started_hm": "23:34", "minutes": "10", "menu_ok": "1", "outcome": "great", "session_id": "dbac1bfa60484094812ccb0c390d7944"}, {"dish": "炒白菜", "started_hm": "23:34", "minutes": "10", "menu_ok": "1", "outcome": "great", "session_id": "224c806154814a74bb590a736b115039"}, {"dish": "番茄炒蛋", "started_hm": "02:45", "minutes": "10", "menu_ok": "1", "outcome": "great", "session_id": "46a6c1fa86944ed8b93ad5de5e057f70"}, {"dish": "煎蛋", "started_hm": "04:56", "minutes": "5", "menu_ok": "1", "outcome": "great", "session_id": "7b0829a9ae0147bc91f2813b276a4b53"}, {"dish": "蛋花汤", "started_hm": "04:56", "minutes": "10", "menu_ok": "1", "outcome": "great", "session_id": "55ca77ffe57344ef9a2c08c2c811a521"}]}','kitchen.served:dbac1bfa60484094812ccb0c390d7944',1796222683.862490892,NULL,NULL,NULL,NULL,NULL);
INSERT INTO notes VALUES(3,'companion','menu.posted','用户刚在菜单上挂了一道『饭团』(备注:路上买的)','用户刚在菜单上挂了一道『饭团』(备注:路上买的)','{"dish": "饭团", "note": "路上买的", "events": [{"dish": "饭团", "note": "路上买的"}]}','menu.posted:288febe1566544eda17b7220232c38ff',1796242064.036002159,NULL,NULL,NULL,NULL,NULL);
CREATE TABLE recipe_pages (           -- the role's own recipe pages
  id TEXT PRIMARY KEY,
  who TEXT NOT NULL,
  kind TEXT NOT NULL,                  -- fav | adapt | own | menu | code
  ref_id TEXT,                         -- fav: public recipe id; adapt: what it was adapted from
  ref_version INTEGER,
  cur_version INTEGER NOT NULL DEFAULT 1,
  content_id TEXT,                     -- imported code: the same code imported twice is the same page
  src_label TEXT,
  src_by TEXT,
  created_at REAL NOT NULL,
  deleted_at REAL
);
CREATE TABLE recipe_page_versions (   -- every version of every page, never rewritten
  page_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  name TEXT NOT NULL,
  items_json TEXT NOT NULL DEFAULT '[]',
  optional_json TEXT NOT NULL DEFAULT '[]',
  method TEXT,
  minutes INTEGER,
  note TEXT NOT NULL DEFAULT '',
  menu_json TEXT,
  created_at REAL NOT NULL,
  PRIMARY KEY (page_id, version)
);
CREATE TABLE recipe_notes (
  key TEXT PRIMARY KEY, who TEXT NOT NULL, page_id TEXT NOT NULL, session_id TEXT,
  text TEXT NOT NULL, created_at REAL NOT NULL
);
CREATE TABLE recipe_orders (          -- the human's orders
  id TEXT PRIMARY KEY, who TEXT NOT NULL, identity TEXT NOT NULL, name TEXT NOT NULL,
  state TEXT NOT NULL,                 -- received | planned | cooking | done | withdrawn
  his_note TEXT NOT NULL DEFAULT '', session_id TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE recipe_firsts (          -- the first time a recipe was eaten (the new-dish bonus)
  who TEXT NOT NULL, identity TEXT NOT NULL, eat_key TEXT NOT NULL, session_id TEXT,
  name TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, PRIMARY KEY (who, identity)
);
CREATE TABLE recipe_buys (
  key TEXT PRIMARY KEY, who TEXT NOT NULL, identity TEXT NOT NULL, items_json TEXT NOT NULL,
  receipt TEXT NOT NULL, at REAL NOT NULL
);
CREATE TABLE recipe_flags (           -- a recipe with a mistake can be taken out of circulation
  recipe_id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 1, why TEXT NOT NULL DEFAULT '', at REAL NOT NULL
);
CREATE TABLE kitchen_prefs (          -- things the human does not want recommended
  who TEXT NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (who, kind, item)
);
CREATE TABLE dish_counts (            -- proficiency, by dish name (free pots and changed recipes)
  who TEXT NOT NULL, dish TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (who, dish)
);
CREATE TABLE recipe_counts (          -- proficiency, by recipe (pots that followed it)
  who TEXT NOT NULL, identity TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (who, identity)
);
CREATE TABLE cook_settlements (       -- written once when a pot is served, never changed
  session_id TEXT PRIMARY KEY, who TEXT NOT NULL, dish TEXT NOT NULL, method TEXT,
  outcome TEXT NOT NULL, link TEXT NOT NULL, recipe_id TEXT, recipe_version INTEGER,
  book TEXT, book_key TEXT, before_n INTEGER, after_n INTEGER, before_tier TEXT, after_tier TEXT,
  first_time INTEGER NOT NULL DEFAULT 0, mishap_id TEXT, mishap_ver INTEGER, rescued_item TEXT,
  started_at REAL NOT NULL, settled_at REAL NOT NULL
);
CREATE TABLE achievements_earned (    -- earned is kept for good
  who TEXT NOT NULL, ach TEXT NOT NULL, earned_at REAL NOT NULL, evidence TEXT NOT NULL DEFAULT '',
  why TEXT NOT NULL DEFAULT '', PRIMARY KEY (who, ach)
);
CREATE TABLE dex_art (                -- one picture per dish page; redrawing keeps the old ones
  page_key TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL, path TEXT NOT NULL DEFAULT '',
  err TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, PRIMARY KEY (page_key, version)
);
CREATE TABLE dex_art_choice (page_key TEXT PRIMARY KEY, version INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE dex_notes (who TEXT NOT NULL, page_key TEXT NOT NULL, text TEXT NOT NULL, at REAL NOT NULL,
  PRIMARY KEY (who, page_key));
CREATE TABLE dex_merges (who TEXT NOT NULL, dish TEXT NOT NULL, page_key TEXT NOT NULL, at REAL NOT NULL,
  PRIMARY KEY (who, dish));
CREATE TABLE dishes (                 -- plates: one per meal
  id TEXT PRIMARY KEY, who TEXT NOT NULL, eat_key TEXT NOT NULL UNIQUE, dish TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,                 -- sink | washing | clean | broken | machine
  job_id TEXT, done_at REAL, created_at REAL NOT NULL
);
CREATE TABLE wash_jobs (              -- one washing-up: how many, how long each, which breaks, fixed at the start
  id TEXT PRIMARY KEY, who TEXT NOT NULL, key TEXT NOT NULL UNIQUE, dish_ids_json TEXT NOT NULL, per_s REAL NOT NULL,
  break_idx_json TEXT NOT NULL DEFAULT '[]', started_at REAL NOT NULL, state TEXT NOT NULL, ended_at REAL,
  told INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE wash_settings (who TEXT PRIMARY KEY, self_wash INTEGER NOT NULL DEFAULT 0, quota INTEGER,
  updated_at REAL NOT NULL);
CREATE TABLE jars (                   -- the three jars on the sill
  who TEXT NOT NULL, slot INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'empty', item_id TEXT, item_name TEXT,
  freshness TEXT, how TEXT, how_word TEXT, note TEXT NOT NULL DEFAULT '', sealed_at REAL, due_at REAL, seal_key TEXT,
  goods_name TEXT, odd INTEGER NOT NULL DEFAULT 0,      -- the result's name, fixed when sealed; 1 = a combination that goes wrong
  PRIMARY KEY (who, slot)
);
CREATE TABLE jar_goods (
  id TEXT PRIMARY KEY, who TEXT NOT NULL, name TEXT NOT NULL, item_name TEXT NOT NULL, ok INTEGER NOT NULL,
  total INTEGER NOT NULL, left_n INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '', opened_at REAL NOT NULL,
  told INTEGER NOT NULL DEFAULT 0,
  why TEXT NOT NULL DEFAULT '', how_word TEXT NOT NULL DEFAULT ''   -- why it came out spoiled (bad | odd); its seasonings
);
CREATE TABLE jar_takes (
  take_key TEXT PRIMARY KEY, who TEXT NOT NULL, goods_id TEXT NOT NULL, day TEXT NOT NULL, by_who TEXT NOT NULL,
  receipt TEXT NOT NULL, at REAL NOT NULL
);
CREATE TABLE jar_caps (who TEXT PRIMARY KEY, cap INTEGER NOT NULL);
CREATE TABLE vendor_days (day TEXT PRIMARY KEY, plan_json TEXT NOT NULL, weather TEXT NOT NULL DEFAULT '',
  made_at REAL NOT NULL);
CREATE TABLE vendor_visits (
  id TEXT PRIMARY KEY, day TEXT NOT NULL, slot INTEGER NOT NULL, vendor TEXT NOT NULL,
  arrive_at REAL NOT NULL, leave_at REAL NOT NULL, goods_json TEXT NOT NULL, told TEXT NOT NULL DEFAULT '[]',
  created_at REAL NOT NULL, UNIQUE(day, slot)
);
CREATE TABLE vendor_orders (
  id TEXT PRIMARY KEY, who TEXT NOT NULL, visit_id TEXT NOT NULL, vendor TEXT NOT NULL,
  item_id TEXT NOT NULL, item_name TEXT NOT NULL, kind TEXT NOT NULL, unit TEXT NOT NULL,
  qty INTEGER NOT NULL, unit_price INTEGER NOT NULL, total INTEGER NOT NULL,
  payer TEXT NOT NULL, day TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', balance INTEGER,
  deliver_tries INTEGER NOT NULL DEFAULT 0, receipt_extra TEXT NOT NULL DEFAULT '[]',
  debit_unsure INTEGER NOT NULL DEFAULT 0, told INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE vendor_regulars (who TEXT NOT NULL, vendor TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0,
  last_items TEXT NOT NULL DEFAULT '', last_at REAL, PRIMARY KEY (who, vendor));
CREATE TABLE vendor_gifts (order_id TEXT PRIMARY KEY, who TEXT NOT NULL, item_id TEXT NOT NULL,
  text TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE vendor_talks (visit_id TEXT NOT NULL, who TEXT NOT NULL, history_json TEXT NOT NULL DEFAULT '[]',
  n INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL, PRIMARY KEY (visit_id, who));
CREATE TABLE vendor_talk_lines (msg_key TEXT PRIMARY KEY, visit_id TEXT NOT NULL, who TEXT NOT NULL,
  nth INTEGER NOT NULL, his TEXT NOT NULL, shown TEXT NOT NULL, from_model INTEGER NOT NULL, receipt TEXT NOT NULL,
  at REAL NOT NULL);
CREATE TABLE vendor_flowers (id TEXT PRIMARY KEY, who TEXT NOT NULL, order_id TEXT NOT NULL UNIQUE,
  variety TEXT NOT NULL, name TEXT NOT NULL, bought_at REAL NOT NULL, removed_at REAL, gifted_at REAL, gift_note TEXT);
CREATE TABLE vendor_flower_requests (id TEXT PRIMARY KEY, who TEXT NOT NULL, name TEXT NOT NULL,
  msg_key TEXT NOT NULL UNIQUE, state TEXT NOT NULL, created_at REAL NOT NULL, decided_at REAL);
CREATE TABLE wallet_local (           -- the built-in pocket-money ledger (when no wallet is configured)
  id TEXT PRIMARY KEY, who TEXT NOT NULL, kind TEXT NOT NULL,   -- grant | vendor
  amount INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active', at REAL NOT NULL
);
INSERT INTO sqlite_sequence VALUES('fridge_log',1);
INSERT INTO sqlite_sequence VALUES('notes',3);
INSERT INTO sqlite_sequence VALUES('stamina_log',6);
CREATE INDEX idx_batches_who ON batches(who, item_id, bought_at);
CREATE INDEX idx_fridge_log_who ON fridge_log(who, at);
CREATE INDEX idx_cook_sessions_who_status ON cook_sessions(who, status, started_at);
CREATE INDEX idx_potions_who ON potions(who, state);
CREATE INDEX idx_snack_log_day ON snack_log(who, day, snack);
CREATE INDEX idx_menu_for ON menu(for_who, eaten_at);
CREATE INDEX idx_meals_who ON meals(who, at);
CREATE INDEX idx_notes_who ON notes(who, taken_at);
CREATE INDEX idx_recipe_pages_who ON recipe_pages(who, kind, deleted_at);
CREATE INDEX idx_recipe_orders ON recipe_orders(who, identity, state, created_at);
CREATE INDEX idx_cook_settlements_who ON cook_settlements(who, settled_at);
CREATE INDEX idx_dishes_who ON dishes(who, state, created_at);
CREATE UNIQUE INDEX uq_wash_jobs_running ON wash_jobs(who) WHERE state='running';
CREATE INDEX idx_jar_goods_who ON jar_goods(who, name, opened_at);
CREATE INDEX idx_jar_takes_day ON jar_takes(who, day);
CREATE INDEX idx_vendor_visits_time ON vendor_visits(arrive_at, leave_at);
CREATE INDEX idx_vendor_orders_state ON vendor_orders(state);
CREATE INDEX idx_vendor_orders_quota ON vendor_orders(who, payer, day);
CREATE INDEX idx_vendor_flowers_who ON vendor_flowers(who, bought_at);
COMMIT;
