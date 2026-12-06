# Full Project Context

Bộ nhớ dự án dùng chung giữa các AI agent: lưu kiến trúc, nghiệp vụ, quy ước code và điểm bàn giao trong năm file `.ai-context/`. Agent đọc bộ nhớ trước khi làm việc và cập nhật sau mỗi lượt thay đổi.

## Cài bằng một lệnh từ GitHub

Yêu cầu: **Node.js 20+** có `npm`/`npx`, **Python 3.10+** và Git để cài từ GitHub. Python chỉ dùng thư viện chuẩn; không có dependency npm hay script `postinstall`.

Trong terminal tại **dự án muốn cài skill**, chạy:

```sh
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 install
```

Thay `YOUR_USER/YOUR_REPO` bằng repository GitHub chứa dự án này. Repository phải có `package.json`, `bin/` và `full-project-context/` tại gốc, cùng tag `v0.1.0`. Ví dụ trên là mẫu lệnh; repo/tag thực tế cần được chủ dự án phát hành trước.

Lệnh sẽ tạo tại thư mục hiện tại:

```text
your-project/
├── .agents/skills/full-project-context/    # Skill và công cụ đi kèm
├── .ai-context/                           # Năm file bộ nhớ ban đầu
├── AGENTS.md                              # Hướng dẫn cho agent hỗ trợ AGENTS.md
├── CLAUDE.md                              # Hướng dẫn cho Claude Code
├── .cursor/rules/full-project-context.mdc  # Cursor: alwaysApply
└── .agent/rules/full-project-context.md    # Antigravity: always_on
```

Không thay đổi `package.json` của dự án người dùng. Bộ nhớ đã có và nội dung hướng dẫn ngoài khối quản lý được giữ nguyên. Cài lại cùng phiên bản không đặt lại dữ liệu; bản skill khác hoặc quy tắc kích hoạt mâu thuẫn sẽ khiến lệnh dừng để đối chiếu trước khi hợp nhất.

Sau khi cài, mở dự án bằng agent và gửi:

```text
Dùng skill full-project-context để /init-context cho dự án này.
Quét mã nguồn thực tế và điền đủ năm file .ai-context; chỉ rõ phần chưa xác minh.
```

**Lệnh install chuẩn bị cấu trúc; AI agent thực hiện việc đọc hiểu mã nguồn và ghi kiến thức.** CLI chạy trên máy người dùng không gọi API AI và không gửi mã nguồn dự án đi đâu.

Hỗ trợ tự nạp quy tắc tùy cấu hình/phiên bản của host. Nếu agent chưa nạp, yêu cầu nó đọc `AGENTS.md` rồi `SKILL.md` được trỏ tới trong đó. `/init-context`, `/handoff` và “Chốt context” là các yêu cầu được skill nhận diện; host có thể cần gửi chúng như tin nhắn thường.

## Các lệnh khác

```sh
# Kiểm tra bộ nhớ của dự án hiện tại
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 check

# Liệt kê cấu trúc và trạng thái Git
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 inventory

# Chỉ định một dự án khác
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 install --root ./another-project

# Cài skill global cho Codex
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 install-global

# Xem trợ giúp
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 --help
```

`install-global` dùng `<CODEX_HOME>/skills/full-project-context` khi có `CODEX_HOME`, mặc định là `~/.codex/skills/full-project-context`. Dùng `--destination <path>` để chọn vị trí khác; thêm `--project-root <path>` nếu muốn khởi tạo dự án cùng lần cài global. Vẫn cần bộ nhớ và hướng dẫn tại từng dự án để agent có ngữ cảnh riêng.

Nếu không tìm thấy Python, chỉ định **đường dẫn executable**, ví dụ trong PowerShell:

```powershell
$env:FULL_PROJECT_CONTEXT_PYTHON = 'C:\Python313\python.exe'
npx --yes github:YOUR_USER/YOUR_REPO#v0.1.0 install
```

Khi bàn giao cho agent khác, gửi: `Chốt context: dừng code, cập nhật .ai-context và ghi chính xác bước tiếp theo.`

## Phát hành repository của bạn

1. Push source lên GitHub, bao gồm `package.json`, `bin/` và `full-project-context/`. Thêm file `LICENSE` theo giấy phép bạn chọn nếu muốn phát hành dưới giấy phép nguồn mở.
2. Kiểm tra và tạo tag khớp phiên bản trong `package.json`:

   ```sh
   npm test
   python -m unittest discover -s tests -v
   npm run pack:check
   git tag v0.1.0
   git push origin v0.1.0
   ```

3. Thay `YOUR_USER/YOUR_REPO` trong tài liệu bằng repo thật. Người dùng có thể chạy lệnh `npx` từ GitHub ngay sau khi repo/tag truy cập được; **không cần đăng lên npm** để dùng cách này. Dùng tag cố định giúp chọn chính xác phiên bản phát hành.

Muốn có lệnh ngắn qua npm registry, chọn tên package còn trống hoặc dùng scope của bạn (ví dụ `@YOUR_SCOPE/full-project-context`), sửa trường `name`, đăng nhập npm rồi chạy:

```sh
npm publish --access public
```

Sau khi package được phát hành với tên đó, người dùng chạy:

```sh
npx --yes @YOUR_SCOPE/full-project-context install
```

Việc push, gắn tag và publish là thao tác của người phát hành; tạo các file cấu hình trong repo không tự xuất bản package. Chưa kiểm thử tải từ GitHub/npm registry khi chưa có địa chỉ phát hành thực tế.

`package.json.files` giới hạn gói npm vào CLI, skill, template và tài liệu README. Bộ nhớ riêng `.ai-context/`, `.agents/` của workspace phát triển, test, ZIP và cache không được đưa vào package npm. Các file cá nhân vẫn cần được chủ repo chọn lọc khi commit lên GitHub; danh sách `files` không điều khiển nội dung repository.

Workflow `.github/workflows/ci.yml` chạy kiểm thử trên Windows, Linux, macOS khi push/pull request; kết quả trên các hệ điều hành khác cần được xác nhận từ CI thực tế.

## Dùng bản tải về hoặc clone

Từ thư mục chứa source:

```sh
node bin/full-project-context.cjs install --root /path/to/your-project
```

Hoặc chỉ dùng Python, không cần Node.js:

```sh
python full-project-context/scripts/contextctl.py init --root /path/to/your-project
python full-project-context/scripts/contextctl.py check --root /path/to/your-project
```

Nếu dự án đã chứa nguyên gói skill, có thể trỏ hướng dẫn tới gói đó thay vì sao chép vào `.agents`:

```sh
node bin/full-project-context.cjs init --root . --link-skill full-project-context
```

`full-project-context.zip` là bản skill độc lập để sao chép thủ công, dùng `scripts/contextctl.py` sau khi giải nén. ZIP không chứa wrapper `npx`; package npm có cả wrapper và skill.

## Năm file bộ nhớ

| File | Nội dung | Tối đa dòng |
| --- | --- | ---: |
| `01-tech-and-architecture.md` | Stack, kiến trúc, schema, tích hợp | 120 |
| `02-business-logic.md` | Vai trò, luồng xử lý, công thức, ngoại lệ | 150 |
| `03-coding-rules-and-patterns.md` | Pattern, naming, API, validate, xử lý lỗi | 120 |
| `04-current-state.md` | Handoff Summary, việc đang làm, thay đổi, kiểm thử, blocker | 120 |
| `05-next-steps.md` | Task theo P0/P1/P2, tối đa năm task đã xong | 90 |

Cả năm dùng bullet ngắn, tổng **dưới 600 dòng**, mục tiêu **không quá 3.000 token**. Các chi tiết sâu được dẫn tới source/docs; agent kiểm chứng phần liên quan trước khi sửa code. Dùng `UNKNOWN`, `INFERRED`, `USER-CONFIRMED`, `N/A` để phân biệt mức độ xác nhận; chỉ lưu tên biến môi trường, không lưu giá trị bí mật.

`check` kiểm tra cấu trúc và ngân sách. Nếu có `tiktoken` cùng cache `o200k_base` thì đo token thực tế offline; thiếu thì báo ước lượng `UTF-8 bytes / 3`. `check --strict-tokens` thất bại nếu không đo được hoặc vượt 3.000 token. Không tự tải thư viện/từ vựng. Ngân sách này chỉ tính năm file bộ nhớ, không tính prompt, skill hay mã nguồn đọc thêm.

Auto-Boot/Sync hoạt động khi agent nạp và tuân thủ hướng dẫn. Đây là quy trình cho agent; gián đoạn đột ngột có thể thiếu checkpoint cuối. Bộ nhớ không cấp quyền tự commit/stash/reset hoặc thực hiện công việc ngoài yêu cầu.

## Phát triển

```sh
npm test
python -m unittest discover -s tests -v
npm run pack:check
```

Gói không có npm dependency nên không cần `npm install` để chạy các kiểm thử trên. Sửa skill ở `full-project-context/`; sửa wrapper terminal ở `bin/full-project-context.cjs`. Các bản skill đã cài khác phiên bản cần được đối chiếu/hợp nhất trước khi cài đè; bộ nhớ dự án không được đặt lại.