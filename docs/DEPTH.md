# AI/ML · 传统 ML 深度登记

## 功能模块

| 模块 | 责任 | 依赖 | 核心文件 | 测试文件 |
| --- | --- | --- | --- | --- |
| M1 | 可追溯收单与修订 | 无 | `src/court_dry/court_rounds/service.py` | `tests/test_intake.py` |
| M2 | 训练和在线特征投影 | M1 | `src/court_dry/drainage_vector/service.py` | `tests/test_features.py` |
| M3 | 拟合及偏离识别 | M2 | `src/court_dry/drying_neighbors/service.py` | `tests/test_model.py` |
| M4 | 时间留出与误差估计 | M3 | `src/court_dry/venue_holdout/service.py` | `tests/test_review.py` |
| M5 | 业务约束及资源安排 | M3 | `src/court_dry/reopening_board/service.py` | `tests/test_planning.py` |
| M6 | 发布台账及版本回读 | M1 | `src/court_dry/closure_register/service.py` | `tests/test_ledger.py` |
| R1 | 二次雨后收单与截点可见性 | M1 | `src/court_dry/reopen_intake/service.py` | `tests/test_reopen_intake.py` |
| R2 | 补测重估与依据标注 | R1,M3,M4 | `src/court_dry/reopen_board/reassess.py` | `tests/test_reopen_board.py` |
| R3 | 球场级撤场与持久锁定 | R2 | `src/court_dry/reopen_board/venue.py` | `tests/test_reopen_board.py` |
| R4 | 重签台账与撤场留存 | R1 | `src/court_dry/reopen_register/service.py` | `tests/test_reopen_ledger.py` |

## 深度登记

| 编号 | 现场风险 | 预期 | 核心文件 | 复现测试 |
| --- | --- | --- | --- | --- |
| TRAP-20 | 同号修订冲突 | 最高版本冲突后整单隔离 | `src/court_dry/court_rounds/service.py` | `tests/test_intake.py::test_conflicting_latest_is_quarantined` |
| TRAP-42 | 未来资料污染训练 | 留出期开始之后确认的实绩无法进入训练 | `src/court_dry/venue_holdout/service.py` | `tests/test_review.py::test_future_label_cannot_train` |
| TRAP-43 | 空评估分组 | 空留出保留空指标 | `src/court_dry/venue_holdout/service.py` | `tests/test_review.py::test_empty_holdout_has_no_loss` |
| TRAP-44 | 新作业区高分误放 | 未知区域有显式复核原因 | `src/court_dry/drying_neighbors/service.py` | `tests/test_model.py::test_new_zone_is_distinct` |
| TRAP-53 | 批量推理受相邻行影响 | 输入顺序影响不了同一单项预测 | `src/court_dry/drying_neighbors/service.py` | `tests/test_model.py::test_prediction_is_independent` |
| TRAP-54 | 重算读取旧特征快照 | 更改观测数值后特征向量重新投影 | `src/court_dry/drainage_vector/service.py` | `tests/test_features.py::test_changed_readings_are_reflected` |
| TRAP-24 | 资源超账 | 零额度不产生安排量 | `src/court_dry/reopening_board/service.py` | `tests/test_planning.py::test_zero_capacity_cannot_allocate` |
| TRAP-26 | 重试重复签发 | 重复签发返回原凭证 | `src/court_dry/closure_register/service.py` | `tests/test_ledger.py::test_duplicate_issue_keeps_first_receipt` |
| TRAP-61 | 二次截点后的实绩污染重训 | 截点后确认的标签被摘除，不进训练/留出/待处理 | `src/court_dry/reopen_intake/service.py` | `tests/test_reopen_intake.py::test_label_confirmed_after_cutoff_never_enters_sample` |
| TRAP-62 | 未补测区块被误当新结论 | 未补测沿用原预测并显式标注，不据此扩大开放 | `src/court_dry/reopen_board/reassess.py` | `tests/test_reopen_board.py::test_unretested_tickets_keep_original_prediction_with_reason` |
| TRAP-63 | 积水区块所在球场被部分开放 | 任一区块积水则整场撤出，撤场状态持久化 | `src/court_dry/reopen_board/venue.py` | `tests/test_reopen_board.py::test_puddle_venue_is_fully_withdrawn` |
| TRAP-64 | 重签失败覆盖旧凭证 | 失败不写凭证，旧凭证保留，撤场球场仍不开放 | `src/court_dry/reopen_register/service.py` | `tests/test_reopen_ledger.py::test_failed_issue_keeps_old_receipt_and_closure` |
| TRAP-65 | 撤场回流后重复签发被误判冲突 | 已签发指纹幂等回读原凭证，单写事务串行化 | `src/court_dry/reopen_register/service.py` | `tests/test_reopen_ledger.py::test_duplicate_issue_returns_original_receipt` |
