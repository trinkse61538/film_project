# FilmOS v1.5.1 — AI Intelligence Engine V2

Patch từ v1.5.0. Không thay đổi schema Google Sheets, dữ liệu nguồn, workflow crawl, webhook URL, Durable Object migration, secrets hoặc cấu hình AI quota. Chỉ nâng cấp bộ máy truy vấn Worker, test, version dashboard và đăng ký test mới trong CI.

## Những gì đã làm
- Cực trị năm phát hành/năm sản xuất/ngày chiếu VN; cũ nhất và mới nhất trong cùng câu hỏi. Loại năm tương lai và ngày chiếu tương lai đã biết khi hỏi phim phát hành; nếu chỉ biết năm thì nói rõ không xác định được ngày. Hiển thị phim cùng mốc, không tự suy năm sản xuất từ năm phát hành.
- Lọc doanh thu VND theo ngưỡng/khoảng, sắp xếp thấp/cao, top N; tính tổng, trung bình, trung vị trên doanh thu VN tích lũy ghi nhận, ưu tiên bảng box_office_latest đã xuất. Không lấy doanh thu ngày/toàn cầu hay coi phim thiếu số liệu là 0. Tổng theo năm phát hành không phải doanh thu phát sinh trong năm.
- Tên nguồn, mốc và nhãn xác minh doanh thu trong truy vấn nguồn, top doanh thu, hồ sơ và danh sách doanh thu; lọc nối tiếp từ tập kết quả bằng điều kiện AND đơn giản, giữ bộ lọc gốc; không suy đoán ngữ cảnh từ câu không rõ. Duy trì /more, /reset, /ai; thêm /oldest, /newest.
- DeepSeek vẫn chỉ lập kế hoạch truy vấn JSON, Worker kiểm tra kiểu, phạm vi, các điều kiện rõ ràng và thực thi bằng JS. Không gửi toàn bộ database, không cho AI thực thi SQL/code tùy ý. Câu hỏi nhận diện chắc chắn không gọi AI; câu phức tạp gọi tối đa một lần, không tăng quota hoặc đổi model. Không bổ sung bước AI diễn giải tự do để tránh bịa số liệu và tăng chi phí. Không bảo đảm hiểu mọi cách diễn đạt; câu ngoài phạm vi hoặc kế hoạch không phù hợp bị từ chối. Chưa có cache truy vấn AI, phân tích theo tháng/quý, thị phần, lợi nhuận, hoặc truy vấn Internet.

## 1. Cài patch trên Mac

```bash
cd ~/Downloads
unzip -o filmos_patch_v1.5.1.zip
cd filmos_patch_v1.5.1
bash install.sh
```

Bộ cài đối chiếu checksum file cũ/mới và remote GitHub trước khi ghi, sao lưu vào Downloads, không tự commit/push/deploy. Nếu có Conflict, dừng và kiểm tra git diff (không ghi đè tùy tiện).

## 2. Kiểm thử và push

```bash
cd ~/Desktop/film_project
python3 -m pip install -r requirements.txt && \
python3 -m unittest discover -s tests && \
node tests/test_worker.mjs && \
node tests/test_filmography.mjs && \
node tests/test_revenue_query.mjs && \
node tests/test_ai_151.mjs
```

Sau khi toàn bộ test OK:

```bash
git status
git add worker/query.mjs worker/index.mjs \
  tests/test_ai_151.mjs tests/test_revenue_query.mjs \
  docs/index.html export_json.py .github/workflows/film.yml UPGRADE_v1.5.1.md
git commit -m "FilmOS v1.5.1 - AI Intelligence Engine V2"
git push origin main
```

## 3. Deploy riêng Cloudflare Worker (bắt buộc)

GitHub Pages không tự triển khai Worker. Tại Terminal:

```bash
cd ~/Desktop/film_project/worker
npx wrangler deploy
curl -fsS -H 'Cache-Control: no-cache' "https://filmos-zalo.khaitringuyen.workers.dev/health?t=$(date +%s)"
```

Kỳ vọng `FilmOS webhook v1.5.1`. Không đặt lại token, không thay đổi webhook, không thêm secrets nếu đang hoạt động; không gửi key trong ảnh/log. Nếu Wrangler chưa đăng nhập, `npx wrangler login` rồi deploy lại.

## 4. Test Zalo
- /reset
- film lâu đời nhất và mới nhất là film nào?
- film có năm sản xuất lâu nhất là film nào
- 10 phim Việt có doanh thu thấp nhất
- Có bao nhiêu phim vượt 100 tỷ?
- Phim nào có doanh thu từ 50 đến 100 tỷ?
- Doanh thu trung bình phim của Võ Thanh Hòa?
- Tổng doanh thu phim Việt năm 2025?
- Nguồn doanh thu của phim Mai là gì?
- Năm nào có nhiều phim nhất?
- /revenue 2025 → Trong số phim trên, phim nào có diễn viên Thái Hòa?
- /ai để xem số lượt gọi AI.

Có thể chạy `npx wrangler tail` trong Terminal để quan sát local_query / ai_plan / ai_query. Không gửi log chứa secrets hoặc dữ liệu riêng tư. /health xác nhận phiên bản deploy, không chứng minh mọi truy vấn live thành công.

## Kiểm thử và giới hạn
222 Python tests và 9 bộ JS (81 kiểm tra mới, dữ liệu tổng hợp và mock DeepSeek/Zalo). Không gọi API trả phí thực, không triển khai trực tiếp. Không bổ sung năm sản xuất hoặc doanh thu mới. Các tính năng crawl v1.5.0 giữ nguyên. Google Sheets và JSON live có thể khác nhau giữa hai lượt xuất. Sau khi deploy Worker, dữ liệu mới nhất vẫn phụ thuộc GitHub Pages.
