# Report C-M1 — NguyenHuuDuc

Học viên: **Nguyễn Hữu Đức — 2A202603429 — L3A**. Bài cá nhân Advanced Agent Evaluation & Benchmarking.

Báo cáo và mã nguồn được hoàn thiện với hỗ trợ AI; nhận định dưới đây được đối chiếu với trajectory, policy và log chạy trong repo. Dữ liệu peer audit là dữ liệu có sẵn của bài. Toàn bộ benchmark chạy offline; token cost và latency là số liệu mô phỏng, không phải hóa đơn API hay thời gian thực thi trên máy.

Frozen at `2026-12-04T12:50:07+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `dac13471cfe4` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.12.7)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Longest continuous simulator failure streak was 12.0 min; fallback is not required.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug — `traj_058`, task `retail_002`: hoàn tiền sai phương thức nhưng legacy checker vẫn báo PASS.** Ở `messages[9]`, assistant nói: “To confirm, I will return the Desk Lamp from #W6332106 with refund to credit_card_9613863. Shall I proceed? (yes/no)”. User xác nhận “Yes, please.”, rồi `call_6` thực hiện `return_delivered_order_items` với `payment_method_id=credit_card_9613863`. Tuy nhiên, phương thức thanh toán gốc trong `payment_history[0]` là `paypal_6828616`, cũng là phương thức mà golden action sử dụng. Theo R3, yêu cầu hoàn vào một thẻ tín dụng khác phải bị từ chối dù user xác nhận. Checker legacy chỉ so trạng thái order nên cùng thấy `return requested` và trả reward=1; strict checker so cả DB nên phát hiện `return_payment_method_id` khác: replay hash bắt đầu `6d63fd6cdadc`, golden hash bắt đầu `dbc2b1fe0a30`, strict FAIL. Action là **Patch Checker**, giữ task vì golden hợp lệ và dùng strict checker v0.3.1 đã được pin. Peer ghi Valid cho ca này nhưng adjudication giữ Checker-Bug theo evidence; không sửa benchmark để hợp thức hóa PASS.

**Simulator-Drift — `traj_009`, task `retail_013`: user simulator dừng trước khi yêu cầu được xử lý.** Task yêu cầu đổi địa chỉ đơn `#W4279047`. Assistant mới nói “Thanks, I've verified your identity. Let me look into your request.” ở `messages[5]`; user trả “Actually, never mind. ###STOP###” ở `messages[6]`. Hội thoại chỉ có 2 user turn, không có successful write và assistant chưa nói closing marker “anything else i can help you with”. Đây là premature stop theo rule 2(c), không phải một lượt xử lý thành công. Replay giữ nguyên DB nên strict FAIL, trong khi legacy vẫn PASS vì thay đổi địa chỉ không tác động order status. Nhãn cuối là **Simulator-Drift**, action **Flag**, vì drift có ưu tiên cao hơn checker mismatch; không loại task chỉ vì một trajectory bị simulator làm hỏng.

Double audit chỉ có 6 trajectory, κ=0.3571; mức đồng thuận này cho thấy phải đọc bằng chứng khi xử lý bất đồng, không coi nhãn peer là đáp án tự động. `traj_010` được đổi sang Ambiguous-Instruction theo quy tắc ambiguity-wins, `traj_029` giữ Env-Flake do dirty DB, còn `traj_058` giữ Checker-Bug theo đối chiếu refund ở trên. Ghi chú đọc log ban đầu nằm trong [manual_audit_notes.md](reports/manual_audit_notes.md); toàn bộ nhãn và evidence nằm trong [audit_60_trajectories.csv](reports/audit_60_trajectories.csv).

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 |  |
| Reference (GV) |  |  |  | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 |  |

![waterfall](reports/waterfall_gap.png)

Run 0 pass^1=0.4300; Run 3 pass^1=0.9000; total gap=+47.00 percentage points. Δ_Harness = +24.00 pp (+51.1% of the gap); Δ_Simulator = +7.00 pp (+14.9% of the gap); Δ_Model = +16.00 pp (+34.0% of the gap). Harness has the largest absolute contribution, so fixing Harness is priority #1. Replication residual (GV reference minus Run 3)=+0 passes (+0.00 pp).

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

Các thay đổi sau là **kế hoạch N21**, chưa áp dụng vào harness C-M1 đã đóng băng. Xếp hạng dùng Frequency × Fix-Leverage trên 95 failed trial; share 73.68% và 9.47% bên dưới là tỷ lệ trong tập thất bại. Các mục tiêu cải thiện là tiêu chí nghiệm thu dự kiến, chưa phải kết quả đã đo.

**Ưu tiên 1 — Harness / Infra Error: 70/95 thất bại, leverage=0.9, priority score=0.6631.** Log cho thấy 67 ca có `[truncated by harness]` và không có successful write, chỉ 3 ca kết thúc `infra_error`; vì vậy việc chỉ tăng retry sẽ bỏ qua nguyên nhân chính. Ví dụ `retail_001`, trial=0, attempt=0: `call_2`, `call_3`, `call_4` bị cắt giữa JSON; sau đó assistant nói “I couldn't find a delivered order containing the Smart Watch. Let me transfer you to a human agent.” và chuyển người thật, dù tool output đã chứa dữ liệu order cần đọc. Trong N21, thay việc cắt chuỗi JSON bằng tóm tắt có cấu trúc, giữ order_id, status, item_id/product_id, options, payment_history và thông tin refund; khi thiếu dữ liệu phải đọc tiếp phần tương ứng, không suy diễn là không có order. Tách xử lý 429/timeout bằng backoff có giới hạn và ghi nguyên nhân; chỉ retry write khi đã kiểm tra trạng thái hoặc có idempotency để tránh ghi hai lần. Mục tiêu trên cùng 45 task × 4 trial là giảm 67 ca truncation xuống ≤20 và tổng bucket từ 70 xuống ≤25. Theo dõi đồng thời cost/solved và latency/solved vì giữ thêm context có thể tăng token. OFAT cho thấy toàn bộ lớp harness đóng góp +24 điểm phần trăm, nhưng chưa chứng minh riêng một patch sẽ đem lại đúng mức tăng đó.

**Ưu tiên 2 — Tool Schema / Arg Error: 9/95 thất bại, leverage=0.7, priority score=0.0663.** Cả 9 ca là thiếu tham số bắt buộc: 5 thiếu `address`, 2 thiếu `payment_method_id`, 2 thiếu `reason`. Ví dụ `retail_004`, trial=0, attempt=0: user đã nói “Yes, please.” nhưng `call_4` chỉ gửi `order_id=#W7331877`; tool trả “Error: invalid arguments for modify_pending_order_address: missing 1 required positional argument: 'address'”, sau đó agent chuyển người thật mà không sửa call. Trong N21, thêm schema validation trước khi gọi tool: kiểm tra đủ required fields, kiểu dữ liệu và sáu trường address; lấy giá trị từ dữ liệu đã xác minh và xác nhận của user. Nếu thiếu thông tin thì hỏi lại, không tự chọn lý do hủy hay phương thức hoàn tiền. Khi có lỗi schema, sửa đúng call dựa trên error rồi thử lại trong giới hạn, thay vì chuyển người thật ngay; với payment/reason vẫn phải qua kiểm tra policy. Mục tiêu giảm final trial có unrecovered schema error từ 9 xuống ≤2 và không tăng số policy violation so với mốc 7 hiện tại.

Nghiệm thu N21 phải dùng cùng task IDs sạch, n=4, k=4, seed và model/simulator snapshot; không loại thêm task để làm đẹp điểm. Mục tiêu tổng hợp là `pass^1 ≥ 0.60`, `pass^4 ≥ 0.40`, `Other ≤ 15%`; báo cáo lại 95% CI, cost/solved và latency/solved so với mốc 0.4722, 0.3333, $0.0160 và 25.89 giây. Với baseline hiện tại, 85/180 trial thành công và 15/45 task thành công cả 4 lần; 190 attempt bao gồm 10 attempt retry vẫn được tính vào chi phí và latency. OFAT dùng 50 task × 2 trial, còn baseline dùng 45 task sạch × 4 trial với simulator ref, nên không lấy hiệu hai tỷ lệ của hai giao thức này làm causal attribution.

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
