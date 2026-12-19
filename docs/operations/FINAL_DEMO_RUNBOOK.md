# SDNFlowGuard — Hướng dẫn demo an toàn 3–5 phút

Giữ `DRY_RUN` trong toàn bộ buổi demo. Số liệu phải đọc từ hệ thống đang chạy; các ảnh và báo cáo tháng 11 là bằng chứng lịch sử. Vượt ngưỡng PPS chỉ là ứng viên cảnh báo, chưa xác nhận tấn công.

## Chuẩn bị

Chạy tại `D:\Project\Nhom02_SDNFlowGuard`:

```powershell
docker compose ps
powershell -ExecutionPolicy Bypass -File scripts\manage.ps1 check
powershell -ExecutionPolicy Bypass -File scripts\manage.ps1 status-topo
```

Cần đủ 6 container và kiểm tra API, dataplane, collector, độ mới telemetry; cổng TCP mở chưa đủ kết luận READY. Collector cổng chạy duy nhất trong backend, lấy mẫu mỗi 5 giây; không chạy thêm collector thủ công. Topology tham chiếu có 6 switch available, 9 host có attachment hợp lệ, 10 directed links (5 liên kết vật lý). Nếu topology chưa chạy, dùng `scripts\manage.ps1 start-topo`, rồi kiểm tra lại. Không chạy thêm một bản Mininet hoặc collector song song.

Backend và collector lưu UTC ISO 8601; SQLite cũ do CURRENT_TIMESTAMP tạo được đọc là UTC. UI/PDF hiển thị `dd/MM/yyyy HH:mm:ss UTC+7`. Không chỉnh dữ liệu lịch sử để đổi múi giờ.

## Demo 1 — Docker, Dashboard và Traffic Overview (40 giây)

Mở `http://localhost:3000/`, rồi `/traffic-overview`. Quan sát dữ liệu tự cập nhật, trạng thái dịch vụ và thời gian cập nhật. Đối chiếu ONOS tại `http://localhost:8181/onos/ui`; số flow thay đổi theo lưu lượng, không mặc định 24.

Nói: “Đây là topology và bộ đếm lấy từ ONOS. Hệ thống cập nhật gần thời gian thực theo chu kỳ; trạng thái cũ hoặc mất kết nối phải hiển thị rõ.”

## Demo 2 — Kết nối h1 đến h2 (20 giây)

Lấy PID hiện tại của h1, không sao chép PID từ ảnh cũ:

```powershell
$h1 = @(wsl -d Ubuntu-26.04 -u root -- pgrep -f '^bash.*mininet:h1$')
if ($h1.Count -ne 1) { throw 'Can dung mot namespace h1 dang chay' }
wsl -d Ubuntu-26.04 -u root -- mnexec -a $h1[0].Trim() ping -c 5 -W 2 10.0.0.2
```

Nói: “Đây là kết quả ICMP thực tế giữa hai host. Kỳ vọng 5 gói gửi, 5 nhận, 0% mất gói khi lab khỏe.”

## Demo 3 — ELK và Anomaly Detection (45 giây)

Mở `http://localhost:5601/app/discover`, chọn Data View `sdnflowguard-events-*` với time field `@timestamp`, KQL `event_type: "sdn_port_traffic"`, Last 15 minutes, Refresh every 10 seconds. Kiểm tra timestamp mới xuất hiện.

Kibana 8.15.1 hỗ trợ các thiết lập trong **Stack Management → Advanced Settings → Space Settings**:
- `dateFormat:tz`: `Asia/Ho_Chi_Minh`.
- `dateFormat`: `DD/MM/YYYY HH:mm:ss [UTC+7]`.
- `timepicker:timeDefaults`: `{"from":"now-15m","to":"now"}`.
- `timepicker:refreshIntervalDefaults`: `{"pause":false,"value":10000}`.

Tab Discover đang mở hoặc saved search có thể giữ khoảng thời gian riêng; chọn lại Last 15 minutes và bật refresh. Today theo ngày Việt Nam; khoảng tùy chỉnh 00:00 Việt Nam tương ứng 17:00 UTC ngày trước. `@timestamp` trong Elasticsearch vẫn UTC. Tham khảo [Advanced Settings của Kibana 8.15](https://www.elastic.co/guide/en/kibana/8.15/advanced-options.html).

Mở `/anomaly-detection`, xem tuổi dữ liệu và nguồn bằng chứng. `HISTORICAL_ALERT_CORRELATION_NOT_VERIFIED` nghĩa là chưa xác minh tương quan cảnh báo lịch sử với bằng chứng đang xem; không đồng nghĩa đã nhận diện kẻ tấn công.

Nói: “Telemetry mới là đo đạc thực tế. Cảnh báo PPS và host attachment chưa đủ xác nhận nguồn tấn công; thiếu bằng chứng thì hệ thống tiếp tục quan sát.”

## Demo 4 — DRY_RUN, Safety Gate và rollback (60 giây)

Mở `http://localhost:3000/manual-traffic-control`, giữ Dry-Run bật:
1. Block `10.0.0.2`, prefix `32`: xem policy preview và `executed: false`.
2. Block `10.0.0.254`: phải bị Safety Gate từ chối, hiển thị lý do bảo vệ gateway.
3. Rollback `10.0.0.2`: kiểm tra `ROLLBACK_SIMULATED`, `dry_run: true`, `executed: false`.
4. Chạy lại lệnh ping 5 gói ở Demo 2.

Nói: “Đây là mô phỏng chính sách. Safety Gate từ chối bảo vệ gateway. Rollback cũng là mô phỏng và không xóa luật thật. Ping chứng minh mạng vẫn liên lạc, không chứng minh đã chặn hoặc khôi phục lưu lượng thật.”

Selector TCP không kiểm soát ICMP ping; chỉ giải thích đúng giao thức xuất hiện trong policy preview.

## Demo 5 — Decision Logs và Reports (45 giây)

Mở `/decision-logs`, kiểm tra ba yêu cầu vừa thực hiện, bản ghi mới nhất ở trên, giờ Việt Nam đến giây và trạng thái mô phỏng/từ chối đúng. Không cần F5.

Mở `/reports`, chọn dataset **actions**, cùng khoảng thời gian và cùng bộ lọc với Decision Logs. Tổng số phải khớp; phân biệt mô phỏng, từ chối, thất bại và lịch sử chưa xác minh thực thi. Xuất PDF, kiểm tra giờ UTC+7, tiếng Việt và phân trang. Không dùng số hàng cố định từ ảnh cũ.

Nói: “Nhật ký và báo cáo lấy cùng dữ liệu kiểm toán. Bản ghi lịch sử được giữ nguyên, mọi trạng thái mô phỏng đều có nhãn rõ.”

## Khi gặp lỗi

Dừng phần demo bị lỗi và ghi NOT VERIFIED. Kiểm tra `/api/health`, `/api/service-status`, `scripts\manage.ps1 check`, log của đúng thành phần. Chỉ restart thành phần đã xác định lỗi; không xóa container, volume, index hay sửa database để có kết quả đẹp. Không bật ACTIVE_ENFORCEMENT trong lộ trình này.
