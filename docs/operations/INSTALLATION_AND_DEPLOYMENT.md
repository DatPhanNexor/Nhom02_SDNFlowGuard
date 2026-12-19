# Cài đặt và triển khai SDNFlowGuard

## Môi trường

- Windows 10/11, PowerShell 5.1+ hoặc 7+, Git, Docker Desktop với Linux containers và Compose v2.
- Sáu dịch vụ Compose: frontend, backend, ONOS, Elasticsearch, Logstash, Kibana. Tổng giới hạn RAM khoảng 4,8 GiB; dành thêm tài nguyên cho WSL/hệ điều hành/build.
- Lab dataplane: WSL2/Linux có Mininet và Open vSwitch. Compose không cài Mininet. Script topology hỗ trợ tham số controller; xem `--help`.
- Phát triển native: Python 3.10.10 (Docker/CI), Node.js 20 và npm. Chạy các lệnh dưới đây tại Git root trừ khi có `Push-Location`.

## Cấu hình và khởi động Compose

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:SDNFLOW_DEFENSE_MODE = 'DRY_RUN'
docker info
docker compose config --quiet
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 up -Build
docker compose ps
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 check
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

Giữ nguyên `.env` đã có. `manage.ps1 up` tạo external volume Elasticsearch nếu chưa tồn tại. Có thể thêm `-SkipKibana` để chạy năm dịch vụ. Không dùng `docker-compose.lab.yml` cho demo an toàn: override đó dành cho thực thi trực tiếp trong lab được cấp quyền.

| Biến trong .env.example | Mục đích |
|---|---|
| `SDNFLOW_DEFENSE_MODE` | Giữ `DRY_RUN` |
| `SDNFLOW_API_KEY` | Bắt buộc cho API thay đổi trạng thái, kể cả DRY_RUN; bỏ trống thì trả 403 |
| `SDNFLOW_ONOS_URL/USER/PASSWORD` | Kết nối controller khi chạy native; Compose dùng service `onos` |
| `SDNFLOW_ELK_URL/USER/PASSWORD` | Kết nối Elasticsearch khi chạy native |
| `SDNFLOW_LOGSTASH_HOST/PORT` | Native dùng `127.0.0.1:18080`, Compose dùng `logstash:8080` |
| `SDNFLOW_DB_PATH` | SQLite; Compose mount `./database:/app/database` |
| `SDNFLOW_FLOW_SYNC_ENABLED/INTERVAL` | Đồng bộ flow; mặc định bật, chu kỳ 10 giây |
| `SDNFLOW_CORS_ORIGINS` | Origin frontend được phép |

Để cấp khóa cho phiên demo mà không ghi ra terminal/lịch sử shell, nhập trước khi chạy `up`:

```powershell
$demoCredential = Get-Credential -UserName 'operator' -Message 'Nhap API key vao truong Password'
$env:SDNFLOW_API_KEY = $demoCredential.GetNetworkCredential().Password
```

Nhập cùng khóa ở **System Settings → Operator Session Authentication**. Trình duyệt giữ khóa trong `sessionStorage`; header là `X-SDNFlow-API-Key` hoặc `Authorization: Bearer <key>`. Không cấu hình khóa trong bundle React.

## Cổng và topology

| Dịch vụ | Endpoint local |
|---|---|
| Frontend | `http://127.0.0.1:3000` |
| Backend | `http://127.0.0.1:5000/api/health` |
| ONOS UI / OpenFlow | `http://127.0.0.1:8181/onos/ui` / TCP 6653 |
| Elasticsearch | `http://127.0.0.1:9200` |
| Kibana | `http://127.0.0.1:5601` |
| Logstash HTTP | `http://127.0.0.1:18080` |

Trong WSL/Linux, tại Git root, khi chưa có topology chạy: `sudo python3 infrastructure/mininet/sdnflowguard_lab_topo.py --topo reference --cli`. Controller mặc định `127.0.0.1:6653` phải truy cập được từ môi trường này. WSL khác chế độ kết nối cần cấu hình controller phù hợp; không mở cổng quản trị ra mạng công cộng. Chạy `pingall` trong Mininet; từ PowerShell chạy `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 status-topo`. Mong đợi 6 switch, 9 host, 10 liên kết có hướng.

## Dependency và phát triển native

Không chạy native đồng thời với các container frontend/backend trên cùng cổng. Tạo venv chỉ khi chưa có:

```powershell
if (-not (Test-Path .\backend\venv\Scripts\python.exe)) { py -3.10 -m venv .\backend\venv }
& .\backend\venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
& .\backend\venv\Scripts\python.exe -m pip check
Push-Location frontend
npm.cmd ci --legacy-peer-deps
Pop-Location
```

Backend native **không tự nạp `.env`**. Cấp biến môi trường trong phiên PowerShell, dùng địa chỉ host thay cho DNS service Docker:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:SDNFLOW_DEFENSE_MODE = 'DRY_RUN'
$env:SDNFLOW_ONOS_URL = 'http://127.0.0.1:8181/onos/v1'
$controllerCredential = Get-Credential -Message 'ONOS lab credentials'
$env:SDNFLOW_ONOS_USER = $controllerCredential.UserName
$env:SDNFLOW_ONOS_PASSWORD = $controllerCredential.GetNetworkCredential().Password
$env:SDNFLOW_ELK_URL = 'http://127.0.0.1:9200'
$env:SDNFLOW_LOGSTASH_HOST = '127.0.0.1'
$env:SDNFLOW_LOGSTASH_PORT = '18080'
& .\backend\venv\Scripts\python.exe -B .\backend\run.py
```

Trong terminal thứ hai tại Git root: `Push-Location frontend`, `npm.cmd start`; nhấn Ctrl+C và `Pop-Location` khi kết thúc. Native dùng Flask development server; Docker dùng Gunicorn một worker/bốn thread để tránh nhân đôi collector/detector.

## Kiểm thử, dừng và khôi phục

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1 -BuildFrontend
python -B .agent/scripts/validate_workspace.py
python -B scripts/verify_readme_screenshots.py
Push-Location frontend
$env:CI = 'true'
npx.cmd --no-install eslint src --max-warnings=0
npm.cmd test -- --watchAll=false --runInBand
Pop-Location
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage.ps1 down
```

`down` trong script gọi `docker compose stop`, giữ container và volume. Thoát Mininet do mình khởi tạo bằng `exit`; không reset topology đang dùng. Test runner tách DB khởi tạo khi import vào `.pytest_cache/test-runs/`, kiểm tra SHA-256 DB chính trước/sau. Số test lấy từ output thực tế.

Xem [demo DRY_RUN](FINAL_DEMO_RUNBOOK.md), [runbook và rollback](../../.agent/docs/RUNBOOK.md), [kết quả nghiệm thu mới](../../.agent/docs/PROGRESS.md). Khi lỗi: `docker compose logs --tail 50 backend`, kiểm tra `docker info`, `/api/collector-status` và kết nối ONOS. HTTP 401/403 cần kiểm tra khóa phiên hoặc Safety Gate; không bỏ xác thực.

