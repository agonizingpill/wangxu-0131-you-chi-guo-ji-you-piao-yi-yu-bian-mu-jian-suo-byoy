# 邮齿 · 国际邮票异语编目检索

虚构的野堤邮品交换会有三名编目员，以及轮班接待台。接待员先收藏家的外语标签、实测横纵齿孔，再翻不同国别的纸目录。三位编目员曾把同面值异版、德语重音拼写和转置的齿孔测量混为一条。服务接收发行台账、核对词条和纸质目录页。交换会的核签员把最终编号及其来源交给摊位。

查询围绕跨语邮票发行及齿孔变体，交付携实测齿孔方向和目录修订链的同版邮品判定。单轴颠倒、歧义译名和已作废目录页触发待查，原回执可复核。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call compare-perforations --role viewer --body '{"country":"SC","h":14.25,"v":13.5}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19810/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 发行齿孔台账 | `compare-perforations` | 按发行地及版印核查横纵齿孔，保留两轴残差。 |
| 邮商异语题签 | `find-collector-name` | 重音折叠后按语种优先和覆盖率查题签，屏蔽撤回的发行。 |
| 异语同版桥接 | `inspect-language-bridge` | 仅接受同发行且双方词条修订仍一致的异语桥接。 |
| 印本目录编次 | `catalog-number` | 用可引用版次和异语桥接形成在线目录回报，撤页实时生效。 |
| 邮摊同版核签 | `check-inspection-receipt` | 用实测齿孔复验在线目录，拒绝引用已替换的印本页。 |

在线算法采用语种优先词元覆盖、按轴齿孔邻域和版次 disambiguation。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

## 鸟票来信查签条（Solo-BingwuYear-11 / wangxu-0131）

邮商异语题签检索处为鸟票读者处理来信：馆内 2048 条题签含 16 种鸟票的中英核准题签。`open-bird-letter` 凭来信号与鸟名开签条，`get-bird-letter` 报信号读回快照；同一来信号重试不新增签条。唯一鸟名中英两查都回到那枚票及仍核准的另一语题签；燕子同名时在邮商手记单枚线索（把握不大）与馆藏原册套票线索（记录清楚、只到整套）之间裁决一条，签上标明 `stamp`/`set` 层别，不把整套写成单枚。`register-bird-rename` 登记晚到改名并把依据旧名的译签标为 `invalidated`，旧签快照不变，其他鸟译签照常。十六鸟×中英 32 查的 p95 预算为 12ms：`python3 bench_bird_desk.py`，场景测试见 `tests/test_bird_desk.py`，契约详见 [docs/bird-desk.md](docs/bird-desk.md)，`python3 -m app bird-demo` 可回放完整旅程。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
