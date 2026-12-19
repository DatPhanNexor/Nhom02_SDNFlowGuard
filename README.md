<p align="center">
  <img src="screenshots/sdnflowguard-logo.png" alt="SDNFlowGuard Logo" width="260" />
</p>

<h1 align="center">
  SDNFlowGuard
</h1>

<p align="center">
  <strong>Automated Software-Defined Network Defense & Security Monitoring Platform</strong>
</p>

<p align="center">
  Nghiên cứu và triển khai phòng thủ mạng tự động qua SDN tích hợp giám sát bằng ELK Stack.
</p>

---

## 01. Giới thiệu và mục tiêu dự án

Dự án kết nối trạng thái mạng, telemetry (dữ liệu đo đạc), bằng chứng gói tin và nhật ký quyết định trong một giao diện. Mục tiêu là hỗ trợ điều tra sự cố và đánh giá chính sách phòng vệ trong lab có thể tái triển khai.

Phiên bản **v1.0.0** tập trung vào quan sát mạng, quyết định có bằng chứng và khả năng tái triển khai lab cho kỹ sư Network Security, DevOps và Software Engineering.

## 02. Chức năng nổi bật

- Theo dõi topology, luật OpenFlow và tốc độ RX/TX từ chênh lệch bộ đếm theo thời gian.
- Phát hiện bất thường theo ngưỡng/baseline, số mẫu liên tiếp và thời gian chờ; đối chiếu IP/MAC với bằng chứng host/gói tin.
- Xem trước Block, Rate Limit, Redirect và Rollback qua Safety Gate; mặc định `DRY_RUN`.
- Lưu lịch sử SQLite, phân loại nguồn dữ liệu, xuất PDF UTC+7; giao diện Việt/Anh và trợ lý tra cứu chỉ đọc.

## 03. Kiến trúc hệ thống và sơ đồ mạng

```mermaid
flowchart TB
  subgraph DP["Data Plane"]
    MN["Mininet: 9 host<br/>6 switch Open vSwitch"]
  end
  subgraph CP["Control Plane"]
    ONOS["ONOS 2.7"]
  end
  subgraph AP["Application Plane"]
    COL["Collector: counters → PPS"] -->|HTTP JSON| LS["Logstash"]
    LS --> ES["Elasticsearch"]
    ES --> KB["Kibana"]
    ES --> API["Flask: API, detector<br/>Safety Gate"]
    API --> DB[("SQLite WAL")]
    API -->|JSON / PDF| UI["React / Nginx"]
  end
  MN <-->|OpenFlow 1.3| ONOS
  ONOS -->|REST| COL
```

Topology tham chiếu trong [sdnflowguard_lab_topo.py](infrastructure/mininet/sdnflowguard_lab_topo.py): `s1–s2, s1–s3, s1–s4, s2–s5, s2–s6`; năm liên kết switch được ONOS biểu diễn thành mười liên kết có hướng. Host `h1/h2→s1, h3→s3, h4/h5→s4, h6→s2, h7/h8→s5, h9→s6`; IP `10.0.0.1–10.0.0.9/24`, `h6` là honeypot trong demo.

<details>
<summary>Sơ đồ kết nối switch và host trong lab</summary>

```mermaid
flowchart TB
  s1["s1 · h1, h2"] --- s2["s2 · h6"]
  s1 --- s3["s3 · h3"]
  s1 --- s4["s4 · h4, h5"]
  s2 --- s5["s5 · h7, h8"]
  s2 --- s6["s6 · h9"]
```

</details>

ONOS là nguồn trạng thái SDN trực tiếp; OVS/OpenFlow cung cấp counters; Elasticsearch lưu telemetry/cảnh báo; SQLite lưu snapshot và audit. Flask còn đọc topology/host/flow từ ONOS REST; UI gọi REST API. Chính sách gửi tới ONOS phải được cấp quyền và qua Safety Gate. Collector mặc định lấy mẫu 5 giây, đồng bộ flow 10 giây trong Compose; UI cập nhật bằng polling theo chu kỳ.

## 04. Công nghệ sử dụng và vai trò

| Thành phần | Công nghệ đang cấu hình | Vai trò |
|---|---|---|
| Mạng lab | Mininet, Open vSwitch, OpenFlow 1.3 | Host/switch mô phỏng và dataplane |
| Controller | ONOS `2.7-latest` | Topology, host, flow, ACL/meter/intent |
| Backend | Python 3.10.10, Flask 3.0.3, Gunicorn | API, chính sách, detector, PDF |
| Dữ liệu | SQLite WAL; ELK 8.15.1 | Lịch sử giao dịch; thu thập, tìm kiếm, trực quan telemetry |
| Frontend | React 18, React Router 6, Nginx | Dashboard Việt/Anh, truy cập API cùng origin |
| Triển khai/QA | Docker Compose v2, PowerShell, unittest, Jest, ESLint, GitHub Actions | Vận hành và kiểm thử tự động |

## 05. Yêu cầu môi trường

Cần Git, Windows 10/11, PowerShell 5.1+ và Docker Desktop chạy Linux containers với Compose v2. Lab dataplane cần WSL2/Linux có Mininet và Open vSwitch; các công cụ này không được Compose cài đặt. Tổng giới hạn RAM sáu container khoảng 4,8 GiB, chưa tính hệ điều hành/WSL và build. Có thể bỏ Kibana bằng `-SkipKibana`.

## 06. Cài đặt và khởi chạy nhanh

Chạy PowerShell tại thư mục chứa repository. Nếu đã có mã nguồn, bỏ qua `git clone` và chuyển vào Git root hiện tại:

```powershell
git clone https://github.com/DatPhanNexor/Nhom02_SDNFlowGuard.git
Set-Location .\Nhom02_SDNFlowGuard
git rev-parse --show-toplevel
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:SDNFLOW_DEFENSE_MODE = 'DRY_RUN'
$demoCredential = Get-Credential -UserName 'operator' -Message 'Nhap API key vao truong Password'
$env:SDNFLOW_API_KEY = $demoCredential.GetNetworkCredential().Password
docker info
docker compose config --quiet
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 up -Build
```

`config --quiet` thành công không in cấu hình; `up` tạo volume Elasticsearch nếu chưa có và khởi động sáu dịch vụ. Giữ nguyên `.env` đã tồn tại. Biến trong phiên PowerShell ưu tiên hơn `.env` khi Compose nội suy; không dùng override lab cho demo này.

| Biến môi trường | Ý nghĩa |
|---|---|
| `SDNFLOW_DEFENSE_MODE` | Giữ `DRY_RUN`; yêu cầu từ client không thể ép thực thi trực tiếp |
| `SDNFLOW_API_KEY` | Khóa cho API thay đổi trạng thái, kể cả mô phỏng; bỏ trống thì từ chối |
| `SDNFLOW_ONOS_*`, `SDNFLOW_ELK_*` | Kết nối khi chạy backend trên host; Compose dùng địa chỉ service nội bộ |
| `SDNFLOW_DB_PATH` | SQLite; Compose gắn `./database` vào `/app/database` |
| `SDNFLOW_FLOW_SYNC_INTERVAL`, `SDNFLOW_CORS_ORIGINS` | Chu kỳ đồng bộ và origin giao diện được phép |

Lệnh trên nhập khóa demo qua hộp thoại có che mật khẩu và cấp cho phiên PowerShell; nhập cùng khóa tại **System Settings → Operator Session Authentication**; không đưa khóa vào frontend hoặc Git. Xem [hướng dẫn triển khai](docs/operations/INSTALLATION_AND_DEPLOYMENT.md) để cài dependency và chạy riêng backend/frontend.

## 07. Demo thực tế trong 3–5 phút

Thời gian tính sau khi stack và topology sẵn sàng; tải image/build lần đầu không nằm trong demo. Chạy tại Git root:

```powershell
docker compose ps
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 check
Invoke-RestMethod http://127.0.0.1:5000/api/health
Invoke-RestMethod http://127.0.0.1:5000/api/collector-status
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 status-topo
```

Mong đợi sáu container chạy, health HTTP 200 với `defense_mode=DRY_RUN`; topology tham chiếu có 6 switch, 9 host, 10 liên kết có hướng. Collector trống/offline phải được giữ đúng nhãn.

Nếu chưa có topology: trong WSL/Linux, tại cùng Git root chạy `sudo python3 infrastructure/mininet/sdnflowguard_lab_topo.py --topo reference --cli`. Controller mặc định `127.0.0.1:6653` phải truy cập được từ WSL; xem [triển khai](docs/operations/INSTALLATION_AND_DEPLOYMENT.md) nếu khác chế độ kết nối. Không tạo topology thứ hai trên lab đang dùng.

| Thời gian | Thao tác thực tế | Kết quả mong đợi |
|---|---|---|
| 0–1 phút | Mở `http://127.0.0.1:3000`; xem Dashboard, Traffic Overview; chạy `pingall` trong Mininet | Host được khám phá; RX/TX phản ánh lưu lượng thực |
| 1–2 phút | Mở Anomaly Detection, xem nguồn và đối chiếu IP/MAC/UTC | Không có sự kiện thì giữ NO_DATA; port-only chỉ OBSERVE |
| 2–3 phút | Nhập khóa phiên tại System Settings; mở Manual Traffic Control; giữ DRY_RUN; Block `10.0.0.2/32` | Preview và mô phỏng: `executed: false` |
| 3–4 phút | Thử Block gateway `10.0.0.254/32`; xem Decision Logs | Safety Gate từ chối IP bảo vệ, nêu lý do |
| 4–5 phút | Mở Reports, chọn khoảng thời gian, tải PDF | Mode đúng dữ liệu API; bản ghi mô phỏng được phân biệt, thời gian UTC+7 |

Demo không yêu cầu tạo tấn công để có cảnh báo. Xem [runbook demo và rollback DRY_RUN](docs/operations/FINAL_DEMO_RUNBOOK.md) để đối chiếu bằng chứng chi tiết.

| Dịch vụ | Endpoint local |
|---|---|
| Frontend / Backend | `http://127.0.0.1:3000` / `http://127.0.0.1:5000/api/health` |
| ONOS UI / OpenFlow | `http://127.0.0.1:8181/onos/ui` / TCP `6653` |
| Elasticsearch / Kibana | `http://127.0.0.1:9200` / `http://127.0.0.1:5601` |
| Logstash HTTP | `http://127.0.0.1:18080` |

Dừng an toàn: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 down` (script gọi Compose stop, giữ dữ liệu). Thoát Mininet do mình khởi tạo bằng `exit`. Khi lỗi: `docker compose logs --tail 50 backend`; 401/403 cần kiểm tra khóa và Safety Gate; topology trống cần kiểm tra controller/OpenFlow và `pingall`.

## 08. Giao diện và kết quả thực nghiệm

Ảnh gốc là bằng chứng lịch sử, chứa cả dữ liệu thử nghiệm/lịch sử; nhãn và số lượng trong ảnh không phản ánh trạng thái hiện tại. Nhấp ảnh để xem nguyên kích thước.

<p align="center">
  <a href="screenshots/Hinh_4.6_Dashboard_RX_TX.png">
    <img src="screenshots/Hinh_4.6_Dashboard_RX_TX.png" width="880" alt="Dashboard theo dõi trạng thái mạng và lưu lượng RX/TX">
  </a>
  <br>
  <em>Hình 1. Dashboard tách trạng thái dịch vụ, counters và thông lượng.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.4_Topo_6Switch_9Host.png">
    <img src="screenshots/Hinh_4.4_Topo_6Switch_9Host.png" width="880" alt="Topology SDN gồm sáu switch và chín host">
  </a>
  <br>
  <em>Hình 2. Topology do ONOS khám phá trên Traffic Overview.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.8_Anomaly_Host_Correlation.png">
    <img src="screenshots/Hinh_4.8_Anomaly_Host_Correlation.png" width="880" alt="Đối chiếu IP/MAC và bằng chứng gói tin">
  </a>
  <br>
  <em>Hình 3. Thiếu tương quan bằng chứng UTC vẫn giữ OBSERVE.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.10_DecisionLogs_93_Actions.png">
    <img src="screenshots/Hinh_4.10_DecisionLogs_93_Actions.png" width="880" alt="Nhật ký quyết định phòng vệ DRY_RUN">
  </a>
  <br>
  <em>Hình 4. Phân biệt quyết định mô phỏng với bản ghi thực thi lịch sử.</em>
</p>

<details>
<summary>Hạ tầng: Docker, ONOS, Kibana và Mininet</summary>

<p align="center">
  <a href="screenshots/Hinh_4.1_Docker_06_Containers.png">
    <img src="screenshots/Hinh_4.1_Docker_06_Containers.png" width="880" alt="Sáu container của stack lab.">
  </a>
  <br>
  <em>Hình 5. Sáu container của stack lab.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.2_KhoiDong_KiemTra_CongDichVu.png">
    <img src="screenshots/Hinh_4.2_KhoiDong_KiemTra_CongDichVu.png" width="880" alt="Khởi động và kiểm tra cổng dịch vụ.">
  </a>
  <br>
  <em>Hình 6. Khởi động và kiểm tra cổng dịch vụ.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.3_HealthCheck_Topology_ONOS.png">
    <img src="screenshots/Hinh_4.3_HealthCheck_Topology_ONOS.png" width="880" alt="Health check và topology ONOS.">
  </a>
  <br>
  <em>Hình 7. Health check và topology ONOS.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.5_ONOS_24_OpenFlowRules.png">
    <img src="screenshots/Hinh_4.5_ONOS_24_OpenFlowRules.png" width="880" alt="Luật OpenFlow do ONOS quản lý tại thời điểm chụp.">
  </a>
  <br>
  <em>Hình 8. Luật OpenFlow do ONOS quản lý tại thời điểm chụp.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.7_Kibana_145_Events_Telemetry.png">
    <img src="screenshots/Hinh_4.7_Kibana_145_Events_Telemetry.png" width="880" alt="Tra cứu telemetry trên Kibana.">
  </a>
  <br>
  <em>Hình 9. Tra cứu telemetry trên Kibana.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.17_Mininet_Ping_h1_h2.png">
    <img src="screenshots/Hinh_4.17_Mininet_Ping_h1_h2.png" width="880" alt="Kiểm tra ICMP giữa hai host Mininet.">
  </a>
  <br>
  <em>Hình 10. Kiểm tra ICMP giữa hai host Mininet.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.18_Mininet_PingFullMesh_72_72.png">
    <img src="screenshots/Hinh_4.18_Mininet_PingFullMesh_72_72.png" width="880" alt="Kiểm tra kết nối toàn bộ host.">
  </a>
  <br>
  <em>Hình 11. Kiểm tra kết nối toàn bộ host.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.19_Mininet_iPerf_TCP_h1_h9.png">
    <img src="screenshots/Hinh_4.19_Mininet_iPerf_TCP_h1_h9.png" width="880" alt="Đo TCP bằng iPerf trong lab.">
  </a>
  <br>
  <em>Hình 12. Đo TCP bằng iPerf trong lab.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.20_ONOS_Logstash_Elasticsearch_38.png">
    <img src="screenshots/Hinh_4.20_ONOS_Logstash_Elasticsearch_38.png" width="880" alt="Đối chiếu pipeline ONOS, Logstash và Elasticsearch.">
  </a>
  <br>
  <em>Hình 13. Đối chiếu pipeline ONOS, Logstash và Elasticsearch.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.24_SystemVerification_READY_6S9H.png">
    <img src="screenshots/Hinh_4.24_SystemVerification_READY_6S9H.png" width="880" alt="Kết quả kiểm tra topology lịch sử; không đại diện phiên hiện tại.">
  </a>
  <br>
  <em>Hình 14. Kết quả kiểm tra topology lịch sử; không đại diện phiên hiện tại.</em>
</p>

</details>

<details>
<summary>Phòng vệ: Manual Control, Safety Gate và rollback</summary>

<p align="center">
  <a href="screenshots/Hinh_4.9_SafetyGate_Block_Simulation.png">
    <img src="screenshots/Hinh_4.9_SafetyGate_Block_Simulation.png" width="880" alt="Safety Gate đánh giá yêu cầu mô phỏng.">
  </a>
  <br>
  <em>Hình 15. Safety Gate đánh giá yêu cầu mô phỏng.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.11_ManualControl_DRY_RUN.png">
    <img src="screenshots/Hinh_4.11_ManualControl_DRY_RUN.png" width="880" alt="Cấu hình chính sách thủ công ở DRY_RUN.">
  </a>
  <br>
  <em>Hình 16. Cấu hình chính sách thủ công ở DRY_RUN.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.12_Backend_OpenFlow_Preview.png">
    <img src="screenshots/Hinh_4.12_Backend_OpenFlow_Preview.png" width="880" alt="Payload xem trước luật OpenFlow.">
  </a>
  <br>
  <em>Hình 17. Payload xem trước luật OpenFlow.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.16_Settings_Detection_SafetyGate.png">
    <img src="screenshots/Hinh_4.16_Settings_Detection_SafetyGate.png" width="880" alt="Cấu hình detector và Safety Gate.">
  </a>
  <br>
  <em>Hình 18. Cấu hình detector và Safety Gate.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.21_PPSDetector_Normal_UnitTests.png">
    <img src="screenshots/Hinh_4.21_PPSDetector_Normal_UnitTests.png" width="880" alt="Kiểm thử detector theo PPS.">
  </a>
  <br>
  <em>Hình 19. Kiểm thử detector theo PPS.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.22_SafetyGate_ProtectedGateway_9Tests.png">
    <img src="screenshots/Hinh_4.22_SafetyGate_ProtectedGateway_9Tests.png" width="880" alt="Kiểm thử bảo vệ gateway.">
  </a>
  <br>
  <em>Hình 20. Kiểm thử bảo vệ gateway.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.23_Rollback_Simulation_DRY_RUN.png">
    <img src="screenshots/Hinh_4.23_Rollback_Simulation_DRY_RUN.png" width="880" alt="Rollback mô phỏng, không sửa dataplane.">
  </a>
  <br>
  <em>Hình 21. Rollback mô phỏng, không sửa dataplane.</em>
</p>

</details>

<details>
<summary>Báo cáo: Reports và PDF kiểm toán</summary>

<p align="center">
  <a href="screenshots/Hinh_4.13_Reports_93_DefenseActions.png">
    <img src="screenshots/Hinh_4.13_Reports_93_DefenseActions.png" width="880" alt="Báo cáo nhật ký hành động lịch sử.">
  </a>
  <br>
  <em>Hình 22. Báo cáo nhật ký hành động lịch sử.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.14_Reports_08_HistoricalEvents.png">
    <img src="screenshots/Hinh_4.14_Reports_08_HistoricalEvents.png" width="880" alt="Báo cáo sự kiện có nguồn dữ liệu lịch sử.">
  </a>
  <br>
  <em>Hình 23. Báo cáo sự kiện có nguồn dữ liệu lịch sử.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.15.1_AuditPDF_Trang_1.png">
    <img src="screenshots/Hinh_4.15.1_AuditPDF_Trang_1.png" width="580" alt="PDF kiểm toán, trang 1.">
  </a>
  <br>
  <em>Hình 24. PDF kiểm toán, trang 1.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.15.2_AuditPDF_Trang_2.png">
    <img src="screenshots/Hinh_4.15.2_AuditPDF_Trang_2.png" width="580" alt="PDF kiểm toán, trang 2.">
  </a>
  <br>
  <em>Hình 25. PDF kiểm toán, trang 2.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.15.3_AuditPDF_Trang_3.png">
    <img src="screenshots/Hinh_4.15.3_AuditPDF_Trang_3.png" width="580" alt="PDF kiểm toán, trang 3.">
  </a>
  <br>
  <em>Hình 26. PDF kiểm toán, trang 3.</em>
</p>

</details>

<details>
<summary>Assistant: tra cứu chỉ đọc và giao diện tiếng Anh</summary>

<p align="center">
  <a href="screenshots/Hinh_4.25_Assistant_ReadOnly_UI.png">
    <img src="screenshots/Hinh_4.25_Assistant_ReadOnly_UI.png" width="420" alt="Trợ lý vận hành chỉ đọc.">
  </a>
  <br>
  <em>Hình 27. Trợ lý vận hành chỉ đọc.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.26.1_Assistant_English_ONOS_Query.png">
    <img src="screenshots/Hinh_4.26.1_Assistant_English_ONOS_Query.png" width="420" alt="Truy vấn trạng thái ONOS bằng tiếng Anh.">
  </a>
  <br>
  <em>Hình 28. Truy vấn trạng thái ONOS bằng tiếng Anh.</em>
</p>

<p align="center">
  <a href="screenshots/Hinh_4.26.2_Assistant_ONOS_6Switch_REST.png">
    <img src="screenshots/Hinh_4.26.2_Assistant_ONOS_6Switch_REST.png" width="420" alt="Kết quả tra cứu ONOS REST được hiển thị trong trợ lý.">
  </a>
  <br>
  <em>Hình 29. Kết quả tra cứu ONOS REST được hiển thị trong trợ lý.</em>
</p>

</details>

## 09. Cơ chế bảo mật và phòng vệ

- API thay đổi trạng thái xác thực phía server: chưa cấu hình khóa trả 403, khóa thiếu/sai trả 401. Trình duyệt chỉ lưu khóa trong `sessionStorage`; đây là shared key, chưa có RBAC nhiều người dùng.
- Safety Gate bảo vệ gateway, controller/ELK, DNS, loopback và CIDR hạ tầng; port counters đơn thuần chỉ dẫn tới **OBSERVE**. Thực thi tự động cần bằng chứng độc lập và tương quan UTC; thực thi thủ công được cấp quyền là luồng riêng.
- `LIVE/TEST/HISTORICAL/SAMPLE` là nguồn dữ liệu; `DRY_RUN/SIMULATED` là kết quả mô phỏng. `RULE_INSTALLED/ENFORCED` không tự chứng minh `DATAPLANE_VERIFIED`; rollback phải có bằng chứng riêng.
- SQLite dùng WAL (Write-Ahead Logging), migration, upsert và tombstone chống phát lại lịch sử đã xóa; audit được giữ lại. Thời gian lưu UTC, UI/PDF hiển thị `dd/MM/yyyy HH:mm:ss UTC+7`.

## 10. Kiểm thử và hiệu năng

Chạy tại Git root sau khi cài Python 3.10, Node.js 20 và dependency theo [hướng dẫn triển khai](docs/operations/INSTALLATION_AND_DEPLOYMENT.md):

```powershell
& .\backend\venv\Scripts\python.exe -B scripts\verify_syntax.py backend
& .\backend\venv\Scripts\python.exe -B -m unittest discover -s backend/tests -t backend -p "test_*.py"
& .\backend\venv\Scripts\python.exe -B -m pip check
& .\backend\venv\Scripts\python.exe -B .agent\scripts\validate_workspace.py
& .\backend\venv\Scripts\python.exe -B scripts\verify_readme_screenshots.py
Push-Location frontend
$env:CI = 'true'
npx.cmd --no-install eslint src --max-warnings=0
npm.cmd test -- --watchAll=false --runInBand
npm.cmd run e2e
npm.cmd run build
Pop-Location
git diff --check
```

Bộ kiểm định offline hiện hành đạt: **93/93** tệp Python `backend/` (99 tệp toàn repo), **132/132** backend unittest PASS, **58/58** frontend Jest PASS (`10/10` suites), ESLint `0` cảnh báo, **4/4** Playwright E2E smoke test PASS trên desktop (`1280×800`) và mobile (`390×844`) với API mock (`DRY_RUN` + `Safety Gate`, không gửi enforcement thật), và `CI=true npm run build` thành công. CI chạy syntax, self-test, unittest (`-t backend`), ESLint, Jest, Playwright E2E, production build, SQLite và Compose base/lab. Kết quả mới: [tiến độ nghiệm thu](.agent/docs/PROGRESS.md) và [báo cáo kỹ thuật chuẩn](.agent/docs/FINAL_ENGINEERING_REPORT.md). [Ma trận lịch sử](.agent/evals/ACCEPTANCE_MATRIX.md) ghi nhận kết quả lab trước đó (**13/14 PASS**, AC-13 **BLOCKED**); các gate Docker/ONOS live chưa chạy lại trong đợt kiểm định offline gần nhất được giữ nguyên trạng thái `BLOCKED/NOT RUN`.

[Benchmark lab ngày 14/12/2026](.agent/evals/BENCHMARK_BASELINE.md): 125 lượt API tuần tự sau warm-up và 100 lượt đồng thời/4 worker; 225/225 HTTP 200, 83,71 req/s, p95 đồng thời 132,07 ms; SQLite WAL p95 2,11 ms. Kiểm đo offline in-process trên bản sao SQLite ([P1c Performance Audit](docs/audit/P1C_PERFORMANCE_AUDIT.md)): các endpoint đọc đạt p95 `0,18–7,84 ms`. Sáu kịch bản detector: TP=2, FP=0, FN=0, TN=4, độ trễ 5 giây. Đây là phép đo lab có phạm vi giới hạn, không phải SLA hay tỷ lệ phát hiện tổng quát.

## 11. Cấu trúc thư mục chính

`backend/app`: lớp tương thích/API, controller và báo cáo; `backend/sdnflowguard`: domain/policy, application, infrastructure và HTTP; `backend/collectors`: telemetry; `backend/defense`: bằng chứng; `backend/tests`: regression (ghi chú chồng lấn tầng backend tại [CURRENT_ARCHITECTURE.md](docs/architecture/CURRENT_ARCHITECTURE.md)). `frontend/src`: React SPA; `frontend/e2e`: Playwright smoke tests (mock API). `infrastructure`: Compose/Logstash/Mininet; `database`: SQLite; `scripts`: vận hành & kiểm tra; `docs`: tài liệu (`operations/FINAL_DEMO_RUNBOOK.md`, `audit/P1A..P1E`, `archive/` chứa bản cũ đã thay thế); `screenshots`: 30 ảnh gốc; `.github`: CI; `.agent`: quy tắc, 20 skills, workflows và evidence.

## 12. Hạn chế, tài liệu và giấy phép

- **Mức độ sẵn sàng (trung thực):** **Portfolio-ready có giới hạn kiểm chứng**; **Production NOT READY** (`AC-13 BLOCKED`); môi trường **Docker/Compose và ONOS/Mininet lab chưa tái nghiệm thu** trong đợt kiểm định offline hiện tại.
- **Giới hạn kỹ thuật:** lab đơn node, chưa có HTTP rate-limiting middleware (OWASP API4), SQLite/report tăng chi phí khi lịch sử lớn; API key dùng chung (`sessionStorage`), HTTP local, Elasticsearch chưa bật TLS/auth; `onosproject/onos:2.7-latest` chưa khóa digest. Trợ lý dựa trên logic tra cứu có cấu trúc; không dùng mô hình AI/ML tự huấn luyện. Triển khai production bắt buộc bổ sung TLS, OIDC/JWT RBAC, Elasticsearch X-Pack TLS/auth, rate limiting và xoay vòng credentials.

Đọc thêm [kiến trúc](.agent/docs/ARCHITECTURE.md), [hợp đồng dữ liệu/API](.agent/docs/DATA_CONTRACTS.md), [mô hình đe dọa](.agent/docs/THREAT_MODEL.md), [báo cáo kỹ thuật](.agent/docs/FINAL_ENGINEERING_REPORT.md), [runbook demo](docs/operations/FINAL_DEMO_RUNBOOK.md), [vận hành/khôi phục](.agent/docs/RUNBOOK.md), [kiểm toán 5 góc nhìn](docs/audit/P1A_ARCHITECTURE_AUDIT.md) và [changelog](CHANGELOG.md). Giấy phép [MIT](LICENSE).
