# 鸟票异语题签 · 来信查签条

邮商异语题签检索处替收集鸟票的读者查信里提到的邮票。馆内共 **2048 条题签**，
其中 16 种鸟票各有一条中文、一条英文核准题签（32 条 core），中英写法经跨语
译签核对，指向同一枚单枚邮票；另有两条燕子同名线索与 2014 条其他馆藏题签。

所有命令都走统一的 `POST /commands/<命令>`（HTTP 带 `Authorization: Bearer`），
本地等价于 `python3 -m app call <命令> --role <角色> --body '<JSON>'`。
可读命令对三角色开放；开签、改名等写操作需要 `operator`/`admin`。

## 数据层

- `bird_stamps`：16 种鸟票（单枚层，`BIRD-01`…`BIRD-16`）。
- `bird_sets`：馆藏原册著录的套票（整套层，如 `BSET-SWALLOW-01`）。
- `bird_names`：来信使用的短鸟名（中文 `燕子` / 英文 `Swallow` 等 32 条），
  改名后旧名记录置 `deprecated` 并保留，新名另立当前记录。
- `bird_labels`：全部 2048 条题签（`kind=core|clue|filler`），带语种、整条
  题签文本、目标层别（`target_kind=stamp|set|other`）、出处层级
  `source_tier`、把握度 `certainty`、核准标志与状态。
- `bird_translations`：16 条中英译签核准（`status=approved|invalidated`），
  记录核准所依据的旧名 `basis_name_code` 与修订号。
- `bird_letters` / `bird_slips`：来信号信封与每鸟名一条签条；`result_json`
  是开签当时的完整快照。`bird_clue_adjudications` 保留同名裁决审计。
- `bird_rename_records` / `bird_name_revisions` / `bird_translation_revisions`：
  改名台账与不可变修订证据。

种子由 `domain/bird_catalog.py` 确定性生成，`python3 -m app seed` 与测试的
`Scenario.setUp` 都会幂等装入；可用 `python3 -I domain/bird_catalog.py` 自检计数。

## 主流程

### 1. 凭来信号和鸟名开查签条

`open-bird-letter`（同义名：`create-bird-letter`、`register-bird-letter`、
`open-bird-slip`、`open-search-slip`、`open-letter` 等）。

```json
{"letter_no": "LET-2026-0001", "locale": "zh", "query": "画眉"}
```

一封信可带多个鸟名：

```json
{"letter_no": "LET-2026-0002", "names": [
  {"query": "燕子", "locale": "zh"},
  {"query": "Sparrow", "locale": "en"},
  "喜鹊"]}
```

字段兼容别名：来信号可取 `letter_no|letter_code|signal|signal_no|incoming_no|
mail_no|ref|code`；鸟名可取 `query|bird_name|name|phrase|q`，列表键可取
`names|bird_names|queries|items`；语种可取 `locale|language|lang`，缺省时按
文字自动判断中文/英文。

返回信封含 `status`（`opened`/`replayed`）、`replayed`、`letter_no`、
`count`、`slips`（以及等价的 `results`/`items`，单名时另有 `slip`）。
每条签条的关键字段：

- `status`：`resolved`（唯一单枚）/ `adjudicated`（同名裁决）/ `unmatched` /
  `dirty_label`；
- 唯一鸟名：`stamp_code` 指向那枚票，`scope="issue"`、`granularity="stamp"`、
  `level="single_stamp"`；`counterpart` 是**仍经核准的另一语题签**
  （`code/locale/phrase/translation_code/translation_status/valid`）；
- 同名裁决：签条里只有 `clues` 一条有出处线索，`clue`/`selected`/`evidence`
  即该线索；`scope="series"`、`granularity="set"`、`level="whole_set"`，
  `stamp_code=null`、`set_code` 指向整套，`clue.layer_description` 写明只能
  查到整套；`adjudication.candidates` 保留全部候选与裁决依据（不放进回信）。

### 2. 报来信号读回结果

`get-bird-letter`（同义名：`read-bird-letter`、`inspect-bird-letter`、
`bird-letter-record`、`get-bird-slip`、`letter-record`）：

```json
{"letter_no": "LET-2026-0001"}
```

返回开签时持久化的原信封；信号不存在返回 404 `unknown_reference`。

### 3. 在线查单个鸟名（不落签条）

`find-bird-name`（同义名：`search-bird-name`、`query-bird-name`、
`find-bird-label`、`lookup-bird-name` 等），入参 `{"locale":"zh","query":"燕子"}`，
直接返回一条签条形状的结果。32 次压测即十六鸟各中英文一次。

### 4. 同名二选一与层别

燕子（`燕子`/`Swallow`）名下有两条线索：

| 线索 | 代码 | 出处 | 把握度 | 可达层别 |
|---|---|---|---|---|
| 邮商手记单枚题签 | `BL-SW-NB-01` | 邮商随身手记（自注把握不大、未见原票） | 0.40 | 具体单枚 `BIRD-01` |
| 馆藏原册套票题签 | `BL-SW-AL-01` | 馆藏原册鸟票专册第 12 页，记录清楚 | 0.99 | 整套 `BSET-SWALLOW-01` |

裁决策略 `source_authority_then_certainty`：先比出处权威层级
（馆藏原册 3 > 登记册 3 > 目录 2 > 邮商手记 1），再比把握度，最后按代码
定序。中选 `BL-SW-AL-01`，签上如实写 `whole_set`，**绝不把整套写成单枚**
（`stamp_code` 为 `null`）。照抄整条核准题签（如 `枝头燕子`）走精确题签
路径，直接命中 `BIRD-01` 与英文译签，不触发同名裁决。

### 5. 断线重试幂等

同一 `letter_no` 且解析后的请求相同：`open-bird-letter` 回读原信封并置
`replayed=true`、`status="replayed"`，`bird_letters`/`bird_slips` 不新增
行（仅 `replay_count+1` 与一条审计事件）。同一信号携带不同鸟名请求返回
409 `letter_conflict`。HTTP 层的 `Idempotency-Key` 仍由 `service_replies`
机制保留；本工作流的业务幂等以**来信号**为准。

### 6. 晚到改名与译签失效

`register-bird-rename`（同义名：`rename-bird-name`、`record-bird-rename`、
`revise-bird-name`、`change-bird-name`）：

```json
{"name_code": "BN-RED-CROWNED-CRANE-ZH", "new_name": "丹顶鹤",
 "source": "晚到改名记录 · 馆藏改名册第 7 页"}
```

也可用 `{"bird_code":"BIRD-15","old_name":"鸽子","locale":"zh","new_name":"家鸽"}`
定位旧名；可带 `if_revision` 做乐观锁（不一致返回 `stale_revision`）。

入册后：

1. 旧名记录置 `deprecated` 并写入 `bird_name_revisions`，新名另立 current 记录；
2. 凡 `basis_name_code/zh_name_code/en_name_code` 指向旧名的**核准译签**
   立即置 `status=invalidated`，写明原因并留修订链；本数据集恰好失效
   `BTR-RED-CROWNED-CRANE`（仙鹤→丹顶鹤）；
3. 其他 15 枚邮票的译签保持 `approved` 可用；
4. 改名前已开出的 `bird_letters.result_json`/`bird_slips.payload_json` 是
   冻结快照，`get-bird-letter` 仍能读出当时选中的线索与当时核准状态的译签；
5. 在线再查旧名/新名仍指回同一邮票，但 `counterpart.translation_status`
   为 `invalidated`、`valid=false`。

`reconcile-bird-translations`（别名 `invalidate-bird-translation`）可按当前
废弃名状态幂等补做失效级联。

### 7. 复核读取

- `get-bird-label` / `browse-bird-label`（过滤 `locale/kind/bird_code/...`，
  返回 `total=2048`）/ `revisions-bird-label`
- `get-bird-name` / `browse-bird-name` / `revisions-bird-name`
- `get-bird-translation` / `browse-bird-translation`（含 `approved/invalidated`
  计数）/ `revisions-bird-translation`
- `browse-bird-letter`（来信号台账与签条数）

## 性能

`bench_bird_desk.py` 用十六鸟各中英文共 32 个请求，经完整
`runtime.dispatch.invoke`（建连、迁移快检、领域处理、审计事件、签条持久化、
提交）计时，最近秩 p95 口径（第 31 笔）阈值 12ms：

```sh
python3 bench_bird_desk.py            # open-bird-letter 全链路（递信→签条）
python3 bench_bird_desk.py --find     # find-bird-name 不落库路径
python3 bench_bird_desk.py --both
```

当前环境实测两条路径 p95 均约 1ms 量级（预算 12ms）。运行时对已迁移库的
连接初始化做了快路径，并对命令线程复用按库路径缓存的 SQLite 连接（事务边界
不变：每命令仍显式 `BEGIN`/提交/回滚），消除了每请求建连与 WAL 末次连接
检查点开销；WAL、外键与 `PRAGMA journal_mode=wal` 不变。

## 验证

```sh
python3 -m unittest tests.test_bird_desk -v   # 15 个场景
python3 -m unittest discover -s tests        # 全部 70 个测试
python3 -m pytest -q
python3 -m app bird-demo                      # 脚本化完整旅程 JSON
python3 -m app bird-bench                     # 32 查 p95
```
