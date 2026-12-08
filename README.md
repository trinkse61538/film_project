# FilmOS v1.1.0 – Multi-source Intelligence
Repo: https://github.com/trinkse61538/film_project · Sheet: https://docs.google.com/spreadsheets/d/1mDGdBOOjcBm6SF3Q_2aE9GjfV3MoYj0EJCMx4fF_NPU/edit · Web: https://film.khaitringuyen.com

## Cài patch
Tải ZIP vào Downloads, giải nén, `cd ~/Downloads/filmos_patch_v1.1.0 && bash install.sh`. Installer chỉ thay file khớp v1.0.0 hoặc đã là v1.1, không đụng file khác, không xóa dữ liệu, không commit/push. Nếu có conflict, dừng và báo tên file. Backup ở Downloads. Kiểm tra git status và diff, commit các file patch, push main. Không commit credentials. Push tự chạy sync. Có thể chạy `init` nếu chỉ muốn tạo schema, rồi `enrich` nhiều lần để bổ sung metadata. Không chạy preview sau khi đã có live dashboard vì preview triển khai JSON rỗng.

## Crawler / lịch
- GitHub Actions vẫn 07:00/17:00 GMT+7; schedule có thể trễ. Sync quét năm trước/hiện tại/kế tiếp; backfill lịch sử theo khoảng năm. `enrich`: tối đa 120 phim chưa có metadata hoặc chưa được cập nhật trong tháng hiện tại, có log; chạy nhiều lượt. `import`: chỉ xử lý dòng đã duyệt. `init`: thêm tab. Không cần đổi secrets/domain. Google Sheets và TMDB token giữ nguyên.
- 11 tab cũ giữ nguyên header; thêm FILM_METADATA, FIELD_EVIDENCE, SOURCE_IMPORT, FEED_CONFIG. Dữ liệu xuất public chỉ theo allowlist, không xuất config/queue/contact/docs. Không nhập thông tin bí mật vào field được xuất. Source có quyền khai thác và quyền công bố là hai vấn đề khác nhau. `TMDB_ALLOWED`, `PUBLIC_DATA_ALLOWED` chỉ true khi có quyền tương ứng; https://developer.themoviedb.org/docs/faq (thêm logo TMDB được phê duyệt trước khi công bố, notice đã có sẵn).
- TMDB: runtime, poster, synopsis, trailer YouTube nếu có, dấu hiệu chiếu rạp VN (type 2/3); format_hint theo ngưỡng 40 phút chỉ là gợi ý, không phải xác nhận phim điện ảnh. Không suy năm sản xuất từ ngày phát hành; không dùng doanh thu toàn cầu làm VN. Metadata bổ sung có thể trống.
- `WIKIDATA_ALLOWED=true` (repository variable, tùy chọn): SPARQL exact TMDB ID P4947, distributor P750, ghi FIELD_EVIDENCE pending; chưa biết lãnh thổ phân phối, cần xác minh rồi mới approve. Không tự merge tên giống nhau. Giới hạn 150 ID/lượt, xoay theo ngày. Endpoint công cộng có thể timeout/rate limit.
- `RSS_ALLOWED=true` (tùy chọn): nhập FEED_CONFIG feed_id,name,url,enabled=true,notes. Chỉ nhập URL RSS/Atom HTTPS đã được phép thu thập; crawler lấy title/link/date, lưu NEWS pending. Duyệt từng bài và đổi verification_status=public_verified nếu thực sự liên quan và được phép công bố. Không tự suy ra thông tin dự án. Không có feed nào được bật sẵn.
- BOV_ALLOWED mặc định false. Adapter v1.0 vẫn chỉ thu thập ứng viên metadata vào REVIEW_QUEUE, chưa được kiểm thử live. Không tự crawl doanh thu paywall. BOV, Beta, CGV, Galaxy: dùng export/API có phép hoặc nhập dữ liệu đã xác minh qua SOURCE_IMPORT. Chưa có crawler doanh thu tự động/adapter rạp live. Liên hệ nguồn để xin quyền.

## Nhập nguồn đối chiếu / doanh thu
Trong SOURCE_IMPORT, giữ header, mỗi dòng import_id duy nhất. Cột approval để `approved` CHỈ khi dữ liệu đã xác minh và được phép công bố. Không dùng các số mẫu làm dữ liệu thật. Tìm film_id từ FILMS. Nếu chỉ nhập title + release_year, workflow trả candidate film_id để bạn xác nhận; điền film_id rồi chạy lại. Không tự ghép khi mơ hồ. Dùng date ISO YYYY-MM-DD dạng text, số VND nguyên không dấu phân cách. Dùng nguồn HTTPS công khai không chứa token.

| kind | field | value | as_of | scope | revenue_period |
|---|---|---|---|---|---|
| revenue | (trống) | số nguyên VND | ngày số liệu | VN | total |
| film | production_year | năm sản xuất xác minh | (trống) | | |
| film | distributor | nhà phát hành đã xác minh | | | |
| film | release_date_vn | YYYY-MM-DD | | | |
| film | budget_vnd | số nguyên VND | | | |
| project | planned_release_date | YYYY-MM-DD | | | |
| news | (trống) | tiêu đề bài báo | ngày công bố | | |

Mỗi dòng cần film_id và source_url. Chạy mode import. `result=applied` nghĩa là đã ghi; `review: ...` cần sửa. Dòng applied không chạy lại; tạo import_id mới nếu sửa. Doanh thu snapshot theo film+source+ngày, không cộng các snapshot; chỉ xếp hạng tổng doanh thu VN. FIELD_EVIDENCE đã approved chỉ điền field thiếu trong JSON/bot, không ghi đè FILMS. Nếu nhiều giá trị xung đột sẽ giữ trống. Có thể duyệt ứng viên Wikidata thủ công bằng status=approved khi đã kiểm chứng. Giai đoạn dự án chưa suy đoán từ tin tức; loại project ở trên chỉ ghi lịch công bố. Các field nội bộ vẫn nhập riêng vào tab cũ.

## Dashboard
Thêm Chất lượng, Tin tức; click tên phim mở profile poster, synopsis, trailer và evidence. Dữ liệu không xác minh vẫn trống, không dùng số giả. Website không yêu cầu login; JSON public có thể tải xuống. Dữ liệu TMDB có thể thiếu nhiều phim lịch sử và không đồng nhất với phim chiếu rạp. Cần kiểm tra thủ công nguồn, bản quyền và chất lượng trước khi sử dụng doanh nghiệp.

## Zalo: cập nhật script thử nghiệm
Trước hết chạy stopBot trong Apps Script để gỡ trigger 30s mỗi phút (vượt quota). Copy đè TOÀN BỘ Mã.gs/Code.gs từ apps-script/Code.gs và Search.gs tương ứng (không append, tránh trùng hàm). Giữ Script Properties. testBot, testQuery, pollZalo thủ công; gửi tin trong khi poll đang chờ. `installBot` v1.1 chủ động từ chối tạo trigger dài vì quota. Không cần deploy Apps Script. Bot đọc Sheet hiện tại, truy vấn rule-based. Nếu token từng lộ trên ảnh, reset và không chia sẻ lại.

## Webhook Worker (beta, tùy chọn; chưa deploy)
Không cần VPS. Worker đọc snapshot JSON public dashboard, không đọc trực tiếp Sheet: chậm hơn tới lần sync kế tiếp. Cần Cloudflare account; nếu chưa muốn deploy, vẫn test Apps Script thủ công. Cloudflare Free có hạn mức, không bảo đảm production SLA. Worker chưa có durable idempotency/queue: có thể trùng phản hồi khi Zalo retry; kiểm thử trước khi dùng nhóm lớn.
1. `cd ~/Desktop/film_project/worker` ; `npx wrangler login`. Sửa PUBLIC_DATA_ALLOWED trong wrangler.toml thành true chỉ khi có phép. `npx wrangler deploy`.
2. `npx wrangler secret put ZALO_BOT_TOKEN` và `npx wrangler secret put ZALO_WEBHOOK_SECRET` (tự tạo chuỗi ngẫu nhiên 32+ ký tự, ví dụ `openssl rand -hex 32`, không đưa vào Git). Chạy deploy lại nếu cần. Mở URL Worker `/health` kiểm tra.
3. Trong Apps Script chạy stopBot. Trong Zalo Bot Creator > Thiết lập chung, đặt Webhook URL = URL Worker + `/webhook`, Secret Token = cùng chuỗi vừa lưu. Lưu. Không chạy polling khi webhook đã bật. Gửi tin nhắn mới để test. Worker kiểm tra header X-Bot-Api-Secret-Token theo https://docs.zaloplatforms.com/docs/BOT/apis/setWebhook. Nếu muốn quay về polling, xóa webhook rồi test thủ công. Nếu URL JSON chưa có dữ liệu live, worker trả lỗi, không bịa câu trả lời.

## Kiểm thử
`python -m unittest discover -s tests`, `node tests/test_search.js`, `node tests/test_worker.mjs`. Kiểm thử fixture/mock, chưa có API credentials hoặc test live. Không sử dụng test data trên Sheet. `python3 -m http.server 8080 --directory docs` để xem preview local. Không cài thêm server hosting.
