---
name: ops-repo
description: Cách dựng và mở rộng một repo operations bằng Ansible, để cài server và deploy nhiều service Docker lên development và production. Có sẵn repo mẫu đã chạy thử để chép. Dùng khi tạo repo operations cho dự án mới, thêm service, playbook hoặc môi trường vào repo operations đã có, hoặc viết tài liệu setup và deploy cho repo đó.
argument-hint: "<tên dự án, hoặc việc cần thêm>"
---

# ops-repo: repo operations cho một dự án

Repo mẫu nằm ở `reference/repo/`. **Chép mẫu rồi đổi tên, đừng viết lại từ đầu.** Tên giả trong mẫu: `acme`, `acme-org`, `example.com`, `user-service`, `api-gateway`.

Mẫu hợp với: một server Ubuntu cho mỗi môi trường, Docker, Traefik đứng trước, vài service. Dự án cần nhiều server chạy cùng một service, tự co giãn, hoặc đã dùng Kubernetes thì dừng lại và chạy `/design`.

Luật an toàn khi đổi hạ tầng (xin phép trước khi ghi lên môi trường thật, cách lùi, GitHub Actions) nằm ở skill `ops-change`. Đọc nó trước.

## Chọn đường đi

| Việc | Làm |
|---|---|
| Repo mới | Bước 1 tới 6 bên dưới |
| Thêm service | `reference/repo/docs/SERVICE_REGISTRATION.md` |
| Thêm thành phần hạ tầng (Keycloak, log, giám sát...) | Mục "Thêm một playbook" |
| Repo đã có sẵn, khác mẫu | Giữ cấu trúc của repo. So với mục "Luật", nêu chỗ lệch cho người dùng, chỉ sửa khi được đồng ý |

## Dựng repo mới

```mermaid
flowchart LR
  A[1 Hỏi đủ thông tin] --> B[2 Chép và đổi tên] --> C[3 Khai báo service] --> D[4 Secret] --> E[5 Chạy development] --> F[6 Production]
```

### 1. Hỏi đủ thông tin
Lấy từ repo của dự án trước, thiếu mới hỏi người dùng, gộp vào một lượt:
- Tên dự án, tổ chức trên registry, domain của từng môi trường.
- Danh sách service: port, đường kiểm tra sức khỏe, có public không, cần Postgres hay Valkey không, biến môi trường (đọc `.env.example`).
- Postgres production: dịch vụ có quản lý (managed) hay tự chạy. Tự chạy thì phải có thêm playbook sao lưu.

**Xong khi:** mỗi service có đủ một dòng thông tin, không còn ô đoán.

### 2. Chép và đổi tên
1. Chép cả `reference/repo/` sang repo mới.
2. Đổi tên `gitignore` thành `.gitignore`, `README.example.md` thành `README.md`, `CLAUDE.example.md` thành `CLAUDE.md`.
3. Thay hết tên giả. Xóa playbook, biến và dòng tài liệu của thứ dự án không dùng.
4. Xem bản mới của các image ở `group_vars/all/vars.yml` và ghim lại.

**Xong khi:** `grep -rniE "acme|example\.com" .` không ra gì, và `make check` qua.

### 3. Khai báo service
Làm theo `docs/SERVICE_REGISTRATION.md` cho từng service. Danh sách `services` xếp service nội bộ trước, service public sau cùng.

**Xong khi:** mọi biến trong `.env.example` của service có mặt ở `env` hoặc trong danh sách secret.

### 4. Secret
Người dùng tự tạo mật khẩu vault và tự nhập giá trị, theo `docs/VAULT_SETUP.md`. Đưa cho họ từng lệnh `make secret` và danh sách khóa cần điền. Không đọc, không in giá trị.

**Xong khi:** `make check` qua sau khi `git add`.

### 5. Chạy development
Theo bảng thứ tự trong `docs/ENVIRONMENT_SETUP.md`. Mỗi bước kiểm cột "Done when" rồi mới sang bước sau.

**Xong khi:** mục Verify của tài liệu đó đạt hết, và đã thử một lần `make rollback`.

### 6. Production
Chỉ bắt đầu khi development đã đạt. Người dùng chạy lệnh, hoặc đồng ý từng lệnh trong session.

**Xong khi:** mục Verify đạt hết, gồm một lần khôi phục thử bản sao lưu database.

## Luật
Mỗi luật chặn một lỗi đã gặp ở repo thật.

| Luật | Vì sao |
|---|---|
| Luôn chọn môi trường bằng `-i inventory/<env>` (Makefile lo việc này). `ansible.cfg` không đặt inventory mặc định | Inventory trỏ vào cả thư mục thì quên `-l` là chạy luôn lên production. File `.example` cũng bị đọc và đè IP thật |
| Mỗi môi trường một mật khẩu vault. CI chỉ giữ của development | Chung một mật khẩu thì lộ secret của CI là lộ luôn production |
| File secret phải mã hóa ngay từ commit đầu, `scripts/check-secrets.sh` kiểm | README ghi "đã mã hóa" trong khi file vẫn là chữ thường. Lịch sử git không xóa được |
| Khóa SSH của CI không có trong production | Deploy production luôn do người bấm |
| Container mới phải healthy rồi mới thay container cũ | Bản hỏng không được thay bản đang chạy |
| Tag cố định cho mọi image, cả service lẫn hạ tầng | `latest` làm rollback vô nghĩa |
| Cổng nội bộ chỉ mở ở `127.0.0.1`, vào bằng `ssh -L` | Cổng Docker mở ra đi vòng qua tường lửa UFW |
| `docker-socket-proxy` ở mạng riêng với Traefik | API của nó cho xem biến môi trường, tức là secret, của mọi container |
| Khai biến nào thì role phải dùng biến đó | Từng có `cpu_limit`, `memory_limit` khai đủ mà không áp vào container |
| Tên khóa có biến (label Traefik) phải dựng trong một biểu thức `{{ }}` | Ansible không thay biến trong tên khóa YAML. Hai service public sẽ trùng router |
| Admin của Postgres managed không phải superuser, thử database bằng một admin như vậy | Chạy đúng với `postgres` ở development không có nghĩa là chạy được ở production |
| Tài liệu chỉ tả thứ đang có. Thứ dự định ghi ở Known Gaps | Từng có tài liệu tả sao lưu mỗi 6 giờ mà repo không có playbook nào làm việc đó |

## Thêm một playbook
1. Chép `reference/repo/playbooks/setup-valkey.yml`: đủ header, thư mục dữ liệu, image ghim, healthcheck, `state: healthy`.
2. Header đúng ba phần: tên, `Notes`, `Usage`. Notes chỉ ghi điều gây bất ngờ cho người đọc.
3. Image vào `group_vars/all/vars.yml`. Secret vào `vault.yml` và tên khóa vào `inventory/vault.example.yml`. Task có secret đặt `no_log: true`.
4. Thêm một dòng vào bảng Setup Order, đúng chỗ theo phụ thuộc, có "Done when".
5. Chạy hai lần. Lần hai phải `changed=0`.

Với từng loại:
- **Keycloak:** database khai trong `databases`; trang quản trị chỉ ở `127.0.0.1`; realm và client tạo bằng module `community.general.keycloak_*`, không chép file export.
- **Gom log:** dùng Grafana Alloy, vì Promtail đã dừng phát triển. Cần nơi nhận (Loki) chạy trước.
- **Giám sát:** Prometheus, node-exporter và cAdvisor chỉ trong mạng Docker. Mỗi cảnh báo dẫn tới một việc cụ thể.
- **Sao lưu Postgres tự chạy:** `pg_dump` theo lịch, đẩy ra ngoài server, báo khi lỗi, và thử khôi phục.

## Viết tài liệu
Người mới phải tự dựng được môi trường mà không hỏi ai. Giữ dáng của `reference/repo/docs/`:
- Mỗi file một mục tiêu, câu đầu nói mục tiêu đó.
- Thứ tự: cần có gì trước, bảng các bước, lệnh chép là chạy, cách kiểm tra.
- Nhiều bước thì dùng bảng. Có rẽ nhánh thì dùng sơ đồ mermaid.
- Cảnh báo (`> [!WARNING]`) chỉ cho việc mất dữ liệu, mất đường vào server hoặc lộ secret.
- Mỗi ý ở một file, file khác dẫn link tới.

## Thử trên máy ảo trước khi đụng server thật
Sửa playbook hoặc role của server thì chạy lại trên máy ảo Ubuntu bằng Multipass, vì lỗi SSH hay tường lửa trên server thật có thể khóa mất đường vào. Cài phần mềm và tải ảnh cần người dùng đồng ý.

1. Tạo SSH key riêng chỉ để thử. Ghi `user-data.yml` gồm `#cloud-config`, `disable_root: false` và `ssh_authorized_keys` với key đó, để `root` nhận key như server mới thuê.
2. `multipass launch 24.04 --name ops-test --cpus 2 --memory 4G --disk 20G --cloud-init user-data.yml`
3. Đi đúng `docs/ENVIRONMENT_SETUP.md` với IP lấy từ `multipass info ops-test`. Chạy mỗi playbook hai lần.
4. Thử thêm: một bản hỏng, một lần rollback, `multipass restart ops-test` rồi `make verify`, và từ máy mình chỉ thấy cổng 22, 80, 443.

## Mẫu đã thử tới đâu
Đã chạy từ server trống trên máy ảo Ubuntu 24.04 (arm64): mọi playbook, deploy, bản hỏng, rollback, khởi động lại máy, admin Postgres không phải superuser. Chưa chạy: chứng chỉ Let's Encrypt thật, Postgres managed thật (có TLS), hai file CI.
