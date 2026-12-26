# Vận hành Bot UTH trên Ubuntu

## Luồng truy cập

Vercel build React/Vite từ frontend của nhánh main. https://botuth.xyz chuyển /api/* qua frontend/vercel.json đến https://api.botuth.xyz/api/* trên VPS 160.191.86.226. Production dùng URL tương đối, bỏ qua VITE_API_BASE_URL cũ. Vite dev vẫn hỗ trợ biến này. Caddy cấp TLS, chuyển tiếp SSE và HTTP đến Uvicorn tại 127.0.0.1:3102. Không mở cổng này ra Internet. Bản ghi A của api trỏ đến VPS. Không sửa DNS web và email.

FastAPI dùng SQLAlchemy với Neon PostgreSQL hiện có. Khi APP_ENV=production, startup chỉ kiểm tra kết nối và hai bảng, không tạo schema hay seed. JWT Bearer do frontend giữ, đăng xuất bỏ token phía trình duyệt. Không dùng cookie phiên. Không thấy luồng OAuth, webhook, SMTP, WebSocket hay upload tệp người dùng trên backend này. Hội thoại có SSE. Cache, bộ đếm và hàng đợi audit trong RAM không bền qua restart. Dùng một worker. Các chức năng đăng nhập nhanh và khôi phục token quản trị của bản demo cần được khóa trước khi dùng dữ liệu thật.

## Phân quyền và đường dẫn

- /var/www/botuth/backend là symlink nguyên tử đến releases/<UTC>-<SHA>. Mỗi bản có backend/ và .venv riêng. root sở hữu, botuth đọc.
- /var/www/botuth/config/backend.env chỉ root đọc (0600), systemd nạp vào tiến trình. Giữ nguyên JWT_SECRET_KEY và DATABASE_URL. Không sao chép secrets sang Git.
- data/backups chứa cấu hình, manifest và tệp sao lưu của app. backups/ dành cho bản sao của người vận hành. logs/ dành cho tệp riêng. Log dịch vụ ở journald với giới hạn tốc độ. state/ chứa lock, pending, failed, paused và good-*.
- botuth-deploy đọc GitHub qua Deploy Key chỉ đọc tại /var/lib/botuth-deploy/.ssh, kho bare tại /var/lib/botuth-deploy/repo.git. botuth-build cài wheel và thử SQLite không nhận env production. /opt/botuth có uv và python311 riêng (3.11). Không cập nhật Python hệ thống.
- /usr/local/sbin/botuth-deploy, ba unit trong /etc/systemd/system và /etc/caddy/sites/botuth.caddy được root cài riêng sau khi duyệt. Timer không tự cài script hay unit từ Git. Khi sửa hạ tầng, soát diff, kiểm tra bash -n, systemd-analyze verify và systemctl daemon-reload. Luôn chạy caddy validate --config /etc/caddy/Caddyfile trước systemctl reload caddy. Không restart Caddy hay thao tác dịch vụ khác.

## Cập nhật

Sau khi kiểm tra git status và chỉ stage tệp cần thiết trên main, chạy

    git commit -m "Update"
    git push origin main

VPS kiểm tra lại sau mỗi 60 giây kể từ khi lần trước kết thúc. Chỉ cây backend/ quyết định build. Nếu thêm module dùng chung ngoài thư mục này phải sửa cả git archive và phép so sánh tree trước. Cập nhật backend/requirements.lock trên Linux Python 3.11 bằng uv pip compile backend/requirements.txt --only-binary :all: -o backend/requirements.lock khi thay dependencies. Không sửa trực tiếp release.

Script dùng flock, kiểm tra commit lần nữa sau build, kiểm tra bản đang chạy rồi đổi symlink, restart riêng botuth và kiểm tra API, Neon, HTTPS, PID trong ít nhất 30 giây sau khi sẵn sàng. Có thể gián đoạn ngắn khi restart. Giữ tối đa 5 bản tốt. Nếu tiến trình bị ngắt sau khi ghi pending, lượt kế tiếp phục hồi bản trước. Lỗi fetch tự thử lại. Lỗi build hoặc kiểm tra bản mới đánh dấu SHA lỗi, push commit sửa để thử lại.

## Lệnh trên VPS bằng quyền quản trị

    systemctl status botuth.service botuth-deploy.timer
    systemctl list-timers botuth-deploy.timer
    systemctl show botuth-deploy.service -p Result
    journalctl -u botuth -n 40
    journalctl -u botuth-deploy -n 60
    readlink /var/www/botuth/backend
    curl -fsS https://api.botuth.xyz/api/health
    curl -fsS https://botuth.xyz/api/health

Unit deploy kiểu oneshot trở về inactive khi hoàn tất. Không chia sẻ log chứa thông tin cá nhân. Để bảo trì, tạm dừng timer và đợi deploy hiện tại kết thúc.

    systemctl disable --now botuth-deploy.timer
    systemctl is-active botuth-deploy.service
    cd /var/www/botuth
    ls state/good-*

Rollback thủ công bằng tên thư mục sau tiền tố good-*, khi đã có ít nhất hai bản tốt.

    /usr/local/sbin/botuth-deploy rollback <UTC-SHA>

Rollback thành công đặt paused. Sửa trên main trước khi chạy lại. Nếu lỗi do môi trường, dùng sudoedit /var/www/botuth/config/backend.env, giữ quyền 0600 rồi chạy systemctl restart botuth và kiểm tra health. Chỉ bỏ failed sau khi xác định nguyên nhân nếu cần thử lại chính SHA lỗi. Không xóa pending.

    cd /var/www/botuth
    rm -f state/paused
    systemctl enable --now botuth-deploy.timer
    systemctl start botuth-deploy.service

## Dữ liệu và phục hồi

Giữ BOTUTH_SCHEDULER=0 khi chuyển đổi. Chỉ đặt 1 và restart botuth khi đã xác minh không còn worker cũ, đã kiểm tra giờ UTC, dung lượng, retention và cấu hình backup. Thư mục data/backups không nằm trong release. Các bản sao trên máy chủ cũ không tự di chuyển.

Trước migration, tạo điểm khôi phục trên Neon hoặc dùng pg_dump -Fc với thông tin kết nối trực tiếp qua cấu hình libpq bảo mật. Lưu riêng bản sao được mã hóa của dump, data/ và config/ ngoài VPS. Kiểm tra pg_restore trên nhánh Neon thử nghiệm, đối chiếu số liệu và đăng nhập. Chỉ chuyển kết nối sau khi được duyệt và đã dừng ghi. Dùng migration tương thích cả bản đang chạy lẫn bản rollback. Không có bước tự động phục hồi DB. Nếu lỗi frontend, có thể phục hồi bản Vercel tương thích với VPS, kiểm tra lại cả hai URL health.

## Đổi nhà cung cấp AI

Cài bằng quyền root từ bản đã kiểm tra với `install -m 700 deploy/ubuntu/botuth-ai /usr/local/sbin/botuth-ai`.
Chạy `sudo botuth-ai` trong SSH tương tác. Chọn 1 để nhập key FableAI và model,
2 để sắp xếp lại danh sách nhà cung cấp, ví dụ `fable,openai,gemini`.
Danh sách chỉ gồm các nhà cung cấp được phép dùng. Hệ thống bỏ qua nhà cung cấp thiếu key.
Để ngừng gửi yêu cầu sang FableAI, chọn 2 và nhập `openai,gemini`.

Khi nhập key, công cụ gọi thử một yêu cầu ngắn có thể tính phí tới https://api.fableaiapi.com/v1/messages.
Sau khi xác minh, công cụ lưu vào backend.env riêng của VPS (root, 0600), khởi động lại botuth
và khôi phục cấu hình cũ nếu kiểm tra sức khỏe thất bại. Không nhập key vào chat hoặc trang demo.
