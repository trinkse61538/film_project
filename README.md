# FilmOS v1.0.0 — Film Market Database
Vietnamese film metadata, Google Sheets, GitHub Pages and optional Zalo polling prototype. No FastAPI, no VPS, no Docker.

## 1. Đích triển khai
- Repo `https://github.com/trinkse61538/film_project`, nhánh `main`.
- Sheet `https://docs.google.com/spreadsheets/d/1mDGdBOOjcBm6SF3Q_2aE9GjfV3MoYj0EJCMx4fF_NPU/edit`.
- URL dự kiến sau khi bật Pages: `https://trinkse61538.github.io/film_project/`. Custom domain chưa cấu hình.
- Workflow `FilmOS - Crawl and Dashboard`, 07:00 và 17:00 giờ Việt Nam (UTC+7). Lịch GitHub có thể bị trễ; không phải SLA.

## 2. Cài trên Mac
Từ thư mục ZIP đã giải nén, chạy `bash install.sh`. Script kiểm tra Git remote, từ chối ghi đè các file khác nội dung, chỉ copy source, không commit/push. Sau đó chạy `cd ~/Desktop/film_project`, `git add .`, `git commit -m "FilmOS v1.0.0"`, `git push -u origin main`. Nếu repo chưa có clone, script tự clone. Kiểm tra `git status` trước khi commit; tuyệt đối không commit key.

## 3. Bật dashboard
GitHub > repo film_project > Settings > Pages > Build and deployment > Source > GitHub Actions. Sau đó Actions > FilmOS - Crawl and Dashboard > Run workflow > mode `preview`. Nếu workflow chưa xuất hiện, kiểm tra branch main và file `.github/workflows/film.yml` đã push. Preview không ghi Sheet, không giả dữ liệu. Mở URL Pages sau khi deployment báo success.

## 4. Kết nối Google Sheets (bắt buộc để crawl)
1. Google Cloud Console > tạo/chọn project > bật Google Sheets API và Google Drive API. Tạo service account và JSON key (nếu chính sách tổ chức cho phép).
2. Share chính Google Sheet với email `client_email` của service account, role Editor. Không cần Publish to web/Anyone with link.
3. Repo > Settings > Secrets and variables > Actions > Secrets > New repository secret: `GOOGLE_SERVICE_ACCOUNT_JSON` = toàn bộ nội dung JSON. Không đưa file vào repo, không gửi token qua chat.
4. Chạy workflow mode `init`. Kiểm tra 11 tab và headers; tab cũ không bị sửa hoặc xóa. Header không khớp sẽ dừng thay vì ghi đè. Chỉ chỉnh nội dung sau header; giữ ID duy nhất, cột năm/ngày dạng text ISO YYYY-MM-DD, doanh thu VND dạng số nguyên không có dấu phân cách, không nhập ký hiệu tỷ vào ô số.

## 5. Cấu hình nguồn và backfill
- TMDB: đăng ký API Read Access Token và quyền sử dụng/phát hành metadata phù hợp tại https://developer.themoviedb.org/docs/faq. Tạo repository secret `TMDB_TOKEN`; chỉ khi đã có quyền, tạo repository variable `TMDB_ALLOWED=true`. Crawler discover movie theo quốc gia VN, kiểm tra production_countries VN, lấy metadata/credits. Không đảm bảo đủ phim chiếu rạp; không có dữ liệu năm sản xuất/thu nhập VN thì để trống. `release_year` ưu tiên ngày chiếu rạp VN, nếu thiếu dùng ngày chung. TMDB không có số liệu phòng vé VN chính xác; không dùng revenue toàn cầu thay thế. API attribution: hiển thị tên/notice; trước công bố dữ liệu thật thêm logo được TMDB phê duyệt theo điều khoản.
- Box Office Vietnam: `BOV_ALLOWED=true` chỉ khi được phép thu thập. Adapter thử nghiệm public HTML kiểm tra robots.txt, ghi ứng viên vào REVIEW_QUEUE, chưa tự hợp nhất và chưa crawl doanh thu. Không vượt paywall. Nếu parser không đọc được, không tạo phim giả. Dữ liệu box office có thể nhập theo export được cấp phép vào BOX_OFFICE: snapshot_id duy nhất, film_id đúng FILMS, as_of ISO, revenue_period `total` hoặc `opening_week`, revenue_vnd số nguyên VND, tickets nếu có, scope `VN`, source_url và captured_at. Giữ mỗi lần chụp một dòng. Ranking lấy total/VN mới nhất từng phim, không cộng dồn snapshots. Mốc doanh thu có thể khác nhau giữa phim.
- Beta/CGV/Galaxy/Lotte/báo chí: chưa có crawler tự động trong v1.0.0, dùng nhập liệu hoặc export được cấp phép; dự án và talent có trường nhập tay.
- Backfill: Actions > Run workflow > `backfill` > start_year 2015, end_year 2026; nên chia thành các khoảng 2–3 năm để hạn chế timeout/quota. Mỗi lần tối đa 50 trang/năm, có log khi chạm giới hạn. Sync thường quét năm trước, hiện tại, năm kế tiếp; phim cũ được bổ sung bằng backfill thủ công. Dữ liệu cũ không bị xóa khi API thiếu kết quả.
- Chỉ khi xác nhận metadata có quyền công khai và không chứa dữ liệu nội bộ, đặt repository variable `PUBLIC_DATA_ALLOWED=true`; workflow export bản JSON allowlist sang Pages artifact. Không cần public Google Sheet. Dashboard mặc định không hiện dữ liệu thật khi chưa bật biến. Không có đăng nhập, nên mọi dữ liệu được xuất có thể tải xuống. Không đưa dữ liệu riêng tư vào các trường được export; DOCUMENTS, NEWS, REVIEW_QUEUE, số điện thoại/email/Zalo/ghi chú talent và nhu cầu vốn/hợp tác không xuất. Các dự án sắp chiếu nhập tay chỉ xuất khi `verification_status=public_verified`. Không để key trong source_url. Nếu tắt biến và deploy lại sẽ dùng JSON rỗng trong repo (không thu hồi được bản đã tải).

## 6. Zalo thử nghiệm bằng Apps Script
Zalo Bot (không phải OA): https://docs.zaloplatforms.com/docs/BOT/create_bot. Google Sheet > Extensions > Apps Script. Copy `apps-script/Code.gs` vào Code.gs, tạo file `Search.gs` và paste tương ứng. Project Settings > Script Properties: `ZALO_BOT_TOKEN` = token, `PUBLIC_DATA_ALLOWED` = `true` chỉ khi quyền công bố đã xác nhận. Run `testBot`, `testQuery`, cấp quyền, rồi `installBot` để tạo trigger mỗi phút. Không cần deploy Web App. Không dùng cùng webhook/long polling khác; nếu đã có webhook, tự xóa cấu hình cũ theo docs trước khi test. Nhắn bot câu hỏi ví dụ `Năm 2025 có bao nhiêu phim?`, `Phim "Địa Đạo"`, `Đạo diễn Trấn Thành`, `Top doanh thu năm 2025`. Rule-based, không có AI API, mỗi câu độc lập. Bot có thể chậm/mất event; Zalo chỉ khuyên polling cho dev, xem https://docs.zaloplatforms.com/docs/BOT/apis/getUpdates. `stopBot` xóa trigger. Chưa test token live. Nếu bot không phản hồi, kiểm tra Apps Script Executions, getMe, webhook, sự kiện và quota. Không log token.

## 7. Kiểm thử local
`python3 -m http.server 8080 --directory docs` rồi mở http://localhost:8080. `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && python -m unittest discover -s tests`. `node tests/test_search.js`. Có thể `cp .env.example .env` và tự cấu hình credentials local; `python crawl.py --init-only` tạo tab. Không chạy live nếu chưa có quyền khai thác nguồn. Tất cả dữ liệu kiểm thử là fixture và không xuất ra dashboard.

## 8. Database mapping
FILMS, BOX_OFFICE, UPCOMING_PROJECTS, TALENTS, COMPANIES, FILM_CREDITS, NEWS, DOCUMENTS, SOURCES, CRAWL_LOG, REVIEW_QUEUE. Cột riêng năm sản xuất, phát hành, nguồn, timestamp. Khớp dữ liệu TMDB theo ID; cross-source review thủ công. Những trường nội bộ của file yêu cầu được giữ để nhập tay, không đưa ra website hay bot. Không tự nhập chi phí, số điện thoại hay vốn nếu không có nguồn xác nhận.
