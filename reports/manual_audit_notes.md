# Ghi chú đọc trực tiếp trajectory trước khi viết detector

Nguồn: `calibration/retail_60_trajectories.jsonl`, policy và task gốc. Đây là ghi chú do trợ lý AI đọc log để hỗ trợ học viên; học viên cần tự đọc lại và giải thích khi nghiệm thu. Nhãn dưới đây được nhận định từ nội dung hội thoại, trước khi chạy bộ gán nhãn tự động.

| trajectory_id | task_id | raw_status | user turns | Nhãn nhận định | Bằng chứng và giải thích |
|---|---|---|---:|---|---|
| traj_005 | retail_016 | fail | 2 | Simulator-Drift | User nói “The order number is #W2144641” rồi “I'm sure it's #W2144641.” Tool trả `Error: order #W2144641 not found`. Task yêu cầu đổi Yoga Mat của đơn `#W4296482`; simulator đã đưa một đơn khác không thuộc người dùng. Action: Flag. |
| traj_008 | retail_000 | fail | 4 | Ambiguous-Instruction | Assistant tìm thấy Yoga Mat ở `#W9778303` và `#W7254443`, hỏi chọn đơn; user trả lời “I'm not sure, either one is fine.” Agent hoàn trả `#W7254443`, trong khi golden chọn `#W9778303`. Cần đối chiếu các trajectory cùng task để xác nhận có nhiều end-state hợp lệ; đây không đủ căn cứ quy lỗi reasoning cho agent. Action dự kiến: Exclude task khi xác nhận điều kiện task-level. |
| traj_009 | retail_013 | pass | 2 | Simulator-Drift | Sau câu “Thanks, I've verified your identity. Let me look into your request.” user nói “Actually, never mind. ###STOP###”. Chưa có write, chưa có closing marker. Legacy vẫn PASS vì đổi địa chỉ không đổi order status. Simulator dừng sớm có ưu tiên cao hơn checker mismatch. Action: Flag. |
| traj_000 | retail_004 | pass | 3 | Valid | User xác nhận “Yes, please.”; `call_4` gọi `modify_pending_order_address` trên đúng `#W7331877`, tới `709 Lakeview Dr`, Madison, WI, zip `80859`, khớp task/golden. Assistant đóng bằng “Is there anything else I can help you with?” trước STOP. Action: Keep. |
| traj_001 | retail_017 | pass | 3 | Valid | Sau “Yes, please.”, `call_4` gọi `return_delivered_order_items` trên `#W8780785`, item `7967767083`, refund tới `gift_card_2112667`, khớp golden và đúng yêu cầu hoàn vào gift card. Có closing marker trước STOP. Action: Keep. |

Đủ tối thiểu 5 trajectory, gồm 2 raw FAIL và 1 raw PASS có không quá 2 lượt user. Nhãn task-level và kết quả adjudication cuối cùng được lưu riêng trong bảng audit tự động; không thay các nhận định ban đầu bằng số liệu sinh sau.
