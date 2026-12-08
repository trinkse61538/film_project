# FilmOS v1.3.0 — Coverage & Box Office

## Cài trên Mac
- Tải ZIP, giải nén ở Downloads, chạy `bash install.sh` trong thư mục patch.
- Patch chỉ thay các file đã xác định, sao lưu trước, không chạm file cấu hình wrangler.toml, secrets, Google Sheets hoặc snapshot JSON hiện có. Chấp nhận index Worker v1.2.0 và hotfix v1.2.1 đã hướng dẫn. Nếu có xung đột, installer dừng toàn bộ.
- `cd ~/Desktop/film_project && git status` rồi commit/push các file patch; không commit credentials.
- Worker: `cd ~/Desktop/film_project/worker && npx wrangler deploy` (giữ secrets & webhook URL), kiểm tra `/health?t=...` là v1.3.0. GitHub Pages deploy qua Actions.

## GitHub Actions
Mở https://github.com/trinkse61538/film_project/settings/variables/actions
- `TMDB_ALLOWED=true` khi có quyền dùng TMDB như trước.
- `DANAFF_ALLOWED=true` khi được phép dùng danh mục đối chiếu. Bản này chứa danh mục tham chiếu 7 phim từ trang hồ sơ Võ Thanh Hòa; tìm TMDB theo tên/năm và kiểm tra credit. Không crawl toàn bộ DANAFF.
- `BOV_ALLOWED=true` CHỈ khi được phép tự động thu thập và (nếu PUBLIC_DATA_ALLOWED=true) công bố số liệu BOV. Nếu chưa, giữ false. Không truy cập gói trả phí hay dữ liệu che. Nếu quyền dùng nội bộ khác quyền xuất bản, chưa bật BOV cho site công khai. `SOURCE_IMPORT` vẫn dùng được cho dữ liệu được duyệt và phép xuất bản.
- `TICKETBOX_ALLOWED=true` CHỈ khi đã xác nhận quyền dùng MCP cho đồng bộ định kỳ và công bố dữ liệu. Ticketbox.vn cung cấp sự kiện, không có doanh thu rạp. Nếu website người dùng muốn khác ticketbox.vn, cần URL chính xác; adapter này chỉ dành cho Ticketbox MCP public.
- `PUBLIC_DATA_ALLOWED=true` chỉ khi được phép xuất bản tất cả dữ liệu trong các bảng xuất public.
- Các secret Google/TMDB và Workers không đổi.

### Lần đầu
Chạy mode `coverage` để tạo PERSON_TRACK và MARKET_EVENTS, tìm filmography 8 nhân sự/lần (ưu tiên Võ Thanh Hòa ban đầu), bổ sung tối đa 100 movie IDs/người/lần. Danh sách theo dõi tự lấy tối đa 250 director/producer đã có credits; bật thêm thủ công bằng TMDB person ID trong PERSON_TRACK. Mỗi lượt ưu tiên người chưa kiểm tra, sau đó luân phiên theo thời điểm kiểm tra. Các phim thiếu xác nhận quốc gia vào REVIEW_QUEUE. Nếu một seed chưa khớp TMDB thì lưu ứng viên, không tạo phim giả.

Nếu BOV_ALLOWED bật: chạy `boxoffice_backfill` một lần để thử danh mục 12 trang đã quan sát ở bản legacy, không bảo đảm đầy đủ; tiếp tục `coverage` hoặc `sync` sau khi đối chiếu. `BOX_OFFICE` lưu tổng doanh số VN quan sát tại ngày lấy dữ liệu, không phải thời điểm gốc nếu trang không công bố. Chỉ match tên duy nhất + ngày VN chính xác hoặc đạo diễn trùng, và kiểm tra quốc gia/năm; trường hợp không đủ chứng cứ lưu REVIEW_QUEUE. Không sử dụng số vé giả 888,888, doanh thu toàn cầu, hay tính từ giá vé. Snapshot cùng phim/nguồn/ngày/giá trị không lặp. Dashboard/Worker chọn bản ghi gần nhất, không cộng các snapshot; nếu khác nguồn có thể chênh lệch.

Nếu TICKETBOX_ALLOWED bật: mode coverage/sync thử handshake MCP, tools/list, search_events (keyword schema tự phát hiện), lưu bản ghi sự kiện có URL Ticketbox chính thức vào MARKET_EVENTS. Đây là adapter beta, chưa được kiểm thử live; nếu schema khác/không có URL thì cần chỉnh, xem CRAWL_LOG. Không đưa sự kiện thành phim hoặc doanh thu. Không đặt vé. RSS/Wikidata hiện tại giữ nguyên, cần quyền/FEED_CONFIG. Moveek, Beta, CGV, Galaxy: chưa có adapter mới.

### Lịch định kỳ
07:00 / 19:00 giờ VN, cron UTC `0 0,12 * * *`. GitHub có thể trễ hoặc tạm bỏ lần chạy; push vẫn kích hoạt sync. Main crawler + coverage + export JSON + Pages. Mỗi ngày tìm thêm phim theo nhân sự; BOV cập nhật archive đầu, luân phiên trang cũ và tối đa 40 URL đã khớp thuộc phim gần đây. Lỗi adapter riêng được ghi CRAWL_LOG, không xóa dữ liệu và không chặn export. Không có dữ liệu = chưa có, không phải 0. Theo dõi tab Data Monitor sau mỗi lượt.

### Kiểm tra
`python -m unittest discover -s tests`, `node tests/test_filmography.mjs`, `node tests/test_worker.mjs`, `node tests/test_search.js` (cài requirements trước). Mô phỏng, chưa live. Sau khi sync, kiểm tra FILMS, FILM_CREDITS, PERSON_TRACK, BOX_OFFICE, MARKET_EVENTS, REVIEW_QUEUE, CRAWL_LOG. Bot: `/talent Võ Thanh Hòa`, `Đạo diễn Võ Thanh Hòa`, `Nhà sản xuất Võ Thanh Hòa`, `Top 5 doanh thu phim đạo diễn Võ Thanh Hòa`, `/film Siêu Lừa Gặp Siêu Lầy`. Đọc dashboard hồ sơ phim có doanh thu gần nhất, nguồn, mốc ghi nhận. Worker giữ DeepSeek hybrid, bổ sung role producer/writer/creative và kết hợp credits. Không gửi toàn bộ database cho AI.

## Nguồn tham chiếu
- https://danaff.vn/nguoi/vo-thanh-hoa
- https://moveek.com/nghe-sy/vo-thanh-hoa/
- https://v1.boxofficevietnam.com/movie/sieu-lua-gap-sieu-lay/
- https://v1.boxofficevietnam.com/movie_category/phim-viet-nam/
- https://v1.boxofficevietnam.com/pricing-plan/
- https://mcp.ticketbox.vn/ và https://mcp.ticketbox.vn/terms
