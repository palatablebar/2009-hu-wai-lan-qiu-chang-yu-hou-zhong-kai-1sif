# 户外篮球场雨后重开

场馆巡检领班使用本工程处理球场区块。模型输出干燥耗时（分钟），再结合现场证据决定本班资源去向。

## 运行

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
docker compose exec -T app python -m court_dry.cli audit
docker compose exec -T app python -m court_dry.cli preview
docker compose exec -T app python -m court_dry.cli export
docker compose exec -T app python -m court_dry.cli reopen-profile
docker compose exec -T app python -m court_dry.cli reopen-preview
```

工作台位于 `http://127.0.0.1:21809/`，二次雨后重签页位于 `/reopen`。 接口说明见 `/docs`。Docker 以外可安装 `requirements.txt` 并设置 `PYTHONPATH=src`。不联网下载模型或样本。演练样本由确定性程序合成，与任何真实客户、资产和生产记录无关。二次重开样本由 `python tools/build_reopen_fixture.py` 生成到 `sample_data/reopen_shift.json`。

## 交班

- 仍积水区域锁定。
- 同场所有区块满足干燥窗才允许整场开放，混合结果留待复检。
- 在预览中检查复核卡、模型留出验证和已安排数量。签发须传该预览指纹以及当前签发指纹。重复签发回读原凭证，旧版本与并行写入发生冲突时保留最新记录。
- `GET /api/profile` 查看隔离记录，`GET /api/model/audit` 查看训练与留出验证，`GET /api/tickets/{ticket}` 回查观测源。`GET /api/plan` 预览，`POST /api/plan/issue` 签发。`GET /api/export` 下载清单，`GET /api/compare?capacity=0` 回读额度变更在各区域的调入调出。单据依据显示测量扰动对预测的影响。
- 二次雨后重签：`GET /api/reopen/profile` 查看晚到补测与截点后标签，`GET /api/reopen/plan` 预览补测重估/沿用原预测与积水撤场，`POST /api/reopen/issue` 重签，`GET /api/reopen/receipts` 回查重签凭证与持久撤场。重签失败保留旧凭证，已撤下球场仍不开放。CLI 对应 `reopen-profile`、`reopen-preview`、`reopen-issue`、`reopen-history`、`reopen-receipt` 子命令。

[业务契约](docs/SPEC.md) · [模块与测试](docs/DEPTH.md) · [交班与回放](docs/OPERATIONS.md)
