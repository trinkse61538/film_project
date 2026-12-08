# FilmOS v1.2.0 — DeepSeek Hybrid Intelligence

Cài patch trên repo v1.1.0 tại `~/Desktop/film_project`. Giữ toàn bộ Google Sheets, crawler, lịch crawl, URL Worker và Zalo webhook. Không cần Apps Script. Không copy API key vào source.

## 1. Cài patch và chạy test

```sh
cd ~/Downloads
unzip -o filmos_patch_v1.2.0.zip
cd filmos_patch_v1.2.0
bash install.sh
cd ~/Desktop/film_project
node tests/test_worker.mjs
```

Installer giữ nguyên `PUBLIC_DATA_ALLOWED` nếu bạn đã đổi sang true ở v1.1.0. Nếu có sửa đổi khác trong các file cần thay, installer dừng trước khi ghi. Backup trong Downloads. Không chạy `git add .` nếu có credential không được ignore.

## 2. DeepSeek

Vào https://platform.deepseek.com/ tạo API key, nạp balance nếu cần. Dùng model `deepseek-flash` (non-thinking). Không cần thêm key trên GitHub hoặc Apps Script.

```sh
cd ~/Desktop/film_project/worker
npx wrangler secret put DEEPSEEK_API_KEY
npx wrangler deploy
curl -fsS https://filmos-zalo.khaitringuyen.workers.dev/health
npx wrangler secret list
```

Nếu chưa muốn dùng AI, có thể deploy trước mà không thêm key: chỉ truy vấn local. `wrangler.toml` có `AI_ENABLED = "true"`, `AI_DAILY_LIMIT = "100"` (toàn bot, ngày VN), `AI_CHAT_LIMIT = "15"` (mỗi chat). Có thể đổi AI_ENABLED=false để tắt AI; deploy lại. Không bật PUBLIC_DATA_ALLOWED nếu chưa có quyền công bố. Hai secret Zalo đã có giữ nguyên, không đổi URL webhook. Worker mới thêm SQLite Durable Object (migration v1) lưu bộ lọc, số lượt gọi và chống trùng; Cloudflare Free có hỗ trợ SQLite DO, vẫn chịu hạn mức.

## 3. Kiểm tra và publish dashboard

```sh
cd ~/Desktop/film_project
 git status
 git add worker/index.mjs worker/query.mjs worker/wrangler.toml tests/test_worker.mjs docs/app.js docs/index.html UPGRADE_v1.2.md
 git diff --cached --stat
 git commit -m "FilmOS v1.2.0 - DeepSeek hybrid intelligence"
 git push origin main
```

Chờ workflow `sync` hoàn tất để dashboard và link `#film=...` hoạt động. Không chạy preview (preview có thể thay snapshot live bằng bản trống). `curl -fsS https://film.khaitringuyen.com/data/database.json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d.get("mode"),len(d.get("films",[])))'` phải có live. Web dashboard giữ engine miễn phí; chỉ Zalo gọi DeepSeek.

## 4. Test từ Zalo

- Năm 2025 có bao nhiêu phim? (local)
- Tìm film có diễn viên Thái Hòa (local)
- Phim nào doanh thu cao nhất? (kế thừa ngữ cảnh; thiếu doanh thu báo thiếu)
- So sánh số phim đạo diễn Trấn Thành và Lý Hải từ 2020 đến 2025 (AI planner)
- Đạo diễn nào có nhiều phim nhất từ 2020 đến 2025? (AI planner)
- /film Địa Đạo; /quality; /upcoming; /more; /reset; /help

`npx wrangler tail` trong worker hiện log các stage `local_query`, `ai_usage`, `ai_query`, `sent`, `forbidden`, `ai_failed`... Cloudflare tail “Ok” không tự chứng minh gửi tin nhắn thành công. Không chụp/lộ token, secret hoặc nội dung tin nhắn riêng tư. `Control+C` chỉ ngừng xem log. Nếu AI lỗi 402/429, kiểm tra balance/rate limit; 401 kiểm tra key. Nếu secret Zalo bị lộ trước đó chưa reset thì reset và cập nhật `ZALO_BOT_TOKEN`.

## 5. Giới hạn và quyền riêng tư

DeepSeek chỉ nhận câu hỏi (tối đa 350 ký tự) + bộ lọc context tối thiểu, không nhận toàn bộ database, Zalo ID, token, tài liệu hay thông tin nội bộ. Các câu hỏi có thông tin cá nhân rõ ràng bị chặn heuristic, không bảo đảm nhận diện mọi thông tin. Thông báo người dùng rằng câu hỏi phức tạp được xử lý qua DeepSeek; không nhập dữ liệu nhạy cảm. Chỉ dùng dữ liệu công khai đã được phép. Model chỉ tạo JSON plan theo schema giới hạn; Worker tính số liệu. Có thể hiểu nhầm ý định; truy vấn theo tháng/quý, lợi nhuận, gọi vốn, nhiều metric một lần chưa hỗ trợ. Không tự điền doanh thu hoặc năm sản xuất. So sánh doanh thu chỉ cộng số có nguồn, có thể khác mốc. Ngữ cảnh lưu bộ lọc theo người gửi trong mỗi chat 30 phút, /reset xóa bộ lọc; nếu sự kiện thiếu sender ID thì không kế thừa trong nhóm. Chống trùng tối đa 200 ID gần nhất trong 24h, không bảo đảm exactly-once. Webhook ACK sớm qua waitUntil; lỗi gửi/tải DB được log, có thể cần hỏi lại nếu tác vụ bị gián đoạn. Không lưu raw message; chỉ lưu metadata tối thiểu trong Durable Object, xóa sau 24h không hoạt động. Limit ngày áp dụng số lượt yêu cầu, không phải trần billing tuyệt đối; chỉnh limit và theo dõi balance. Không có thay đổi crawler hoặc schema sheet trong patch. Kiểm thử Node mock không chứng minh kết nối live hoặc khả năng deploy thực tế.
