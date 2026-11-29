# 户外篮球场雨后重开交班手册

先检查本班交接时点和接收单。`profile` 会显示排除原因。需要用自己的证据离线回放时，先按 `sample_data/shift.json` 结构准备文件，再运行 `python -m court_dry.cli --file 交班.json preview`。实绩和确认时间一同填入，未确认项两者保持为空。

| 现象 | 值班动作 |
| --- | --- |
| 新作业区或异常量程 | 先核验测点与仪器，再登记正确的收单记录 |
| 同修订冲突 | 查原件并提交新修订，两份冲突记录均不能直接选用 |
| 没有可签发作业 | 检查组合完整性及剩余资源，保留既有签发 |
| 签发冲突 | 重读当前签发与预览，再基于该指纹交班 |

回看历史使用 `history` 和 `receipt` 子命令。HTTP 端可用 `GET /api/receipts?after=序号` 分页。SQLite 数据文件随 Compose 命名卷保存，重启后仍可回查。

## 二次雨后重签

第二场雨后用二次重开工作台处理晚到巡检，证据文件结构同首轮，额外包含 `first_cutoff`，演练样本为 `sample_data/reopen_shift.json`（由 `tools/build_reopen_fixture.py` 确定性生成）。

```sh
python -m court_dry.cli reopen-profile
python -m court_dry.cli reopen-preview
python -m court_dry.cli reopen-issue --fingerprint <预览指纹> --operator 领班
python -m court_dry.cli reopen-history
python -m court_dry.cli reopen-receipt <凭证指纹>
```

工作台页面位于 `/reopen`，接口前缀 `/api/reopen`。

| 现象 | 值班动作 |
| --- | --- |
| 晚到补测在二次截点后才送达 | 该修订不进二次视图，留用早到版本，下一班再处理 |
| 实绩确认时间晚于签发截点 | 标签自动摘除，单据不进训练，`reopen-profile` 可查 |
| 某区块仍积水 | 整场自动撤出开放清单，撤场原因写入持久台账 |
| 重签返回 409 | 不覆盖旧凭证；按提示回读当前凭证与预览，积水撤场仍保留 |
| 未补测球场 | 清单标注“沿用原预测”，不据此扩大开放，等补测后再签 |

重签失败时旧版凭证仍是当前生效版本；已撤下球场在下次成功重签前持续锁定。重复提交同一预览指纹会回读原凭证而不是新建记录。
