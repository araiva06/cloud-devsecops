# คู่มือขึ้นระบบ Hermes Agent บน AWS (ทีละขั้น)

คู่มือนี้อยู่ใน repo public จึงไม่มีค่าจริงของบัญชี ให้แทนค่าเหล่านี้เอง

| ตัวแทน | หาได้จาก |
|---|---|
| `<SUFFIX>` | ค่า `suffix` ในไฟล์ `bootstrap/bootstrap.tfvars` (มีเฉพาะในเครื่อง pann) |
| `<INSTANCE_ID>` | log ของ workflow deploy บรรทัด `Instance:` หรือ `terraform -chdir=infra output -raw instance_id` |

ทุกคำสั่งรันใน WSL (Ubuntu) ที่โฟลเดอร์ repo ยกเว้นที่บอกไว้

---

## ส่วนที่ 1: ตรวจโค้ดในเครื่องก่อน (ฟรี ไม่แตะ AWS)

```bash
terraform fmt -recursive                      # จัดรูปแบบไฟล์ ถ้ามีชื่อไฟล์ขึ้นมาแปลว่าจัดให้แล้ว
terraform -chdir=infra init -backend=false && terraform -chdir=infra validate
terraform -chdir=bootstrap init -backend=false && terraform -chdir=bootstrap validate
checkov -d . --framework terraform --external-checks-dir policies --compact --quiet
python3 -m unittest discover -s detector -v
```

ผลที่ต้องได้: `Success! The configuration is valid.` ทั้งสอง stack, Checkov `Failed checks: 0`, unit test `OK` (5 tests)

เช็ก image ให้ตรงกับเครื่อง on-prem (รันบนเซิร์ฟเวอร์เดิม) ค่าที่ได้ต้องตรงกับ `hermes_image` ใน `infra/variables.tf` ทุกตัวอักษร

```bash
docker image inspect nousresearch/hermes-agent:latest --format '{{index .RepoDigests 0}}'
```

## ส่วนที่ 2: สร้าง bootstrap (pann ทำครั้งเดียว)

```bash
aws login --remote                 # ล็อกอินแบบกุญแจชั่วคราว เหมือนที่ทำมาแล้ว
aws sts get-caller-identity        # ต้องเห็น user/pann
cd bootstrap
terraform init
terraform plan -var-file=bootstrap.tfvars     # ต้องขึ้น 21 to add, 0 to change, 0 to destroy
terraform apply -var-file=bootstrap.tfvars    # พิมพ์ yes
terraform output                              # จดค่า deploy_role_arn, readonly_role_arn, state_bucket
cd ..
```

- รายการที่เพิ่มจากเดิม 1 รายการคือ policy `read-hermes-secrets-only` ให้เครื่อง Hermes อ่าน secret ของตัวเองได้ตัวเดียว
- ไฟล์ `bootstrap/terraform.tfstate` อยู่ในเครื่องนี้เครื่องเดียว ห้ามลบ (ถูก gitignore ไว้แล้ว)

## ส่วนที่ 3: เก็บ API key ใน SSM Parameter Store (pann ทำครั้งเดียว)

1. สร้างรหัสผ่านสุ่มสองชุด ชุดแรกเป็นรหัสผ่าน dashboard ชุดที่สองใช้เป็น session secret

   ```bash
   openssl rand -base64 24
   openssl rand -base64 24
   ```

2. สร้างไฟล์ `~/hermes.env` (อยู่นอก repo) ใส่ทีละบรรทัดแบบ `ชื่อ=ค่า` **ห้ามมีเครื่องหมายคำพูดและห้ามเว้นวรรครอบ `=`**

   ```
   OPENROUTER_API_KEY=ใส่-key-จริง
   HERMES_DASHBOARD_BASIC_AUTH_USERNAME=cloudlab
   HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=รหัสชุดที่-1
   HERMES_DASHBOARD_BASIC_AUTH_SECRET=รหัสชุดที่-2
   ```

   ถ้า key เป็นของ OpenAI ให้เปลี่ยนบรรทัดแรกเป็น `OPENAI_API_KEY=...` หรือของ Anthropic เป็น `ANTHROPIC_API_KEY=...`

3. ส่งขึ้น SSM แล้วลบไฟล์ทิ้ง

   ```bash
   aws ssm put-parameter --region us-east-1 --name /cloudlab/hermes/env \
     --type SecureString --value file://$HOME/hermes.env
   shred -u ~/hermes.env
   ```

- เก็บ username/password ของ dashboard ไว้ในโปรแกรมจัดการรหัสผ่าน
- CloudTrail บันทึกว่ามีการเรียก `PutParameter` แต่ไม่บันทึกค่า SecureString ส่วน detector จะแจ้ง R1 เพราะคนเป็นผู้แก้ production ซึ่งถูกต้องแล้ว ให้อธิบายในรายงานว่าเป็นการตั้ง secret ครั้งแรก
- ถ้าต้องแก้ค่าภายหลัง ใช้คำสั่งเดิมเติม `--overwrite` แล้วสั่ง `sudo systemctl restart hermes` บนเครื่อง

## ส่วนที่ 4: ตั้งค่า GitHub (เจ้าของ repo ทำครั้งเดียว)

```bash
gh variable set SUFFIX            --body "<SUFFIX>"
gh variable set TF_STATE_BUCKET   --body "cloudlab-tfstate-<SUFFIX>"
gh variable set DEPLOY_ROLE_ARN   --body "$(terraform -chdir=bootstrap output -raw deploy_role_arn)"
gh variable set READONLY_ROLE_ARN --body "$(terraform -chdir=bootstrap output -raw readonly_role_arn)"
gh secret set ALERT_EMAIL         # วางอีเมลที่จะรับการแจ้งเตือนแล้วกด Enter
gh variable list                  # ต้องเห็นครบ 4 ตัว
```

ตั้งเป็นระดับ repository ไม่ใช่ใน environment `production` เพราะ job plan กับ detect ใช้ read-only role ซึ่งไม่ได้รันใน environment นั้น

## ส่วนที่ 5: เปิด PR แล้ว deploy ผ่าน pipeline

```bash
git push -u origin feat/hermes-on-ec2
gh pr create --fill
gh pr checks --watch
```

- ต้องผ่าน `terraform-validate`, `checkov`, `detector-tests` และ job `plan` จะแสดงรายการ resource ที่จะสร้าง (มีแค่ชื่อ ไม่มีค่า)
- merge ด้วย `gh pr merge --squash` แล้ว workflow `deploy` จะ apply ด้วย deploy role (ใช้เวลาราว 3–5 นาที)
- **เปิดอีเมลแล้วกด Confirm subscription ของ SNS** ไม่อย่างนั้นจะไม่ได้รับการแจ้งเตือน

## ส่วนที่ 6: เปิด dashboard ของ Hermes

1. ติดตั้ง Session Manager plugin ใน WSL (ครั้งเดียว)

   ```bash
   curl "https://s3.amazonaws.com/session-manager-downloads/plugin/latest/ubuntu_64bit/session-manager-plugin.deb" -o session-manager-plugin.deb
   sudo dpkg -i session-manager-plugin.deb
   ```

2. รอราว 10 นาทีหลัง deploy เสร็จ เพราะเครื่องต้องดาวน์โหลด image ขนาด 4.6 GB แล้วเช็กสถานะ

   ```bash
   aws ssm start-session --target <INSTANCE_ID>
   sudo systemctl status hermes --no-pager      # ต้องขึ้น active (running)
   sudo docker ps                               # ต้องเห็น container ชื่อ hermes
   exit
   ```

3. เปิดอุโมงค์ไปที่ dashboard **และเปิดหน้าต่างนี้ค้างไว้**

   ```bash
   aws ssm start-session --target <INSTANCE_ID> \
     --document-name AWS-StartPortForwardingSession \
     --parameters portNumber=9119,localPortNumber=9119
   ```

4. เปิดเบราว์เซอร์บน Windows ไปที่ `http://localhost:9119` แล้วล็อกอินด้วย username/password จากส่วนที่ 3
5. เลือก model ที่หน้า **MODELS** ใน dashboard หรือสั่งผ่าน session ด้วย `sudo docker exec -it hermes hermes model` ให้เลือก provider ตรงกับ key ที่ใส่ไว้ (เช่น OpenRouter) **ถ้าระบบถามหา API key อย่าพิมพ์ key ลงไป** เพราะ key ถูกส่งเข้ามาทาง environment แล้ว ถ้ายังถามอยู่ให้หยุดแล้วแจ้งทีม
6. ไปที่หน้า **CHAT** ลองพิมพ์คุย ถ้า agent ตอบได้แปลว่าระบบใช้งานได้ครบ

## ส่วนที่ 7: ทดสอบการตรวจจับ

- GitHub > Actions > `detect` > **Run workflow** ระบบจะทำ 3 อย่าง: เช็กว่า CloudTrail ยังบันทึกอยู่, รัน detector กับ log 2 วันล่าสุด และตรวจ drift
- รายละเอียดว่าใครทำอะไรจาก IP ไหนจะส่งไปทางอีเมลเท่านั้น ส่วน log บน GitHub แสดงแค่จำนวน alert
- ครั้งแรกควรเห็น R1 จากการกระทำของ pann เช่น `ssm:PutParameter` และ `ssm:StartSession` ซึ่งเป็นการกระทำที่คาดไว้ ให้ใช้เป็นตัวอย่างในรายงาน

## ส่วนที่ 8: Scenario (ปรับจากเอกสารเดิม)

| Scenario | สิ่งที่ทำ | ผลที่คาด |
|---|---|---|
| S2 | sim-attacker เปิด port 22 ให้ทั้งโลกที่ `cloudlab-hermes-sg` | อีเมลแจ้ง R1 + R5 และ drift check เจอ `aws_security_group.hermes` (เพราะโค้ดตั้ง `ingress = []` ไว้ชัดเจน) |
| S3 | สร้าง access key ให้ sim-attacker แล้วใช้ key นั้นแก้ tag ของ bucket data | อีเมลแจ้ง R3 + R1 ระบุตัว sim-attacker |
| S4 | sim-attacker สั่ง stop CloudTrail | อีเมลแจ้ง R4 critical สองทาง คือจาก log และจาก `get-trail-status` ส่วน deploy role หยุด trail ไม่ได้เพราะมี Deny |

ลบ access key ของ sim-attacker ทันทีหลังทดสอบ

## ส่วนที่ 9: ปิดระบบหลังนำเสนอ

```bash
terraform -chdir=infra init -backend-config="bucket=cloudlab-tfstate-<SUFFIX>" \
  -backend-config="key=infra/terraform.tfstate" -backend-config="region=us-east-1" \
  -backend-config="use_lockfile=true"
TF_VAR_suffix=<SUFFIX> TF_VAR_alert_email=อีเมล terraform -chdir=infra destroy
terraform -chdir=bootstrap destroy -var-file=bootstrap.tfvars
aws ssm delete-parameter --region us-east-1 --name /cloudlab/hermes/env
```

- pann ต้องเป็นคนรัน destroy เพราะ deploy role ถูก Deny `DeleteTrail` ไว้ **จึงห้ามลดสิทธิ์ pann ก่อนถึงขั้นนี้**
- หลัง destroy ให้ revoke API key ที่ผู้ให้บริการ LLM แล้วให้เพื่อนลบ user pann

## แก้ปัญหา

| อาการ | วิธีแก้ |
|---|---|
| job `plan` หรือ `apply` ขึ้น `AccessDenied` / `Not authorized to perform sts:AssumeRoleWithWebIdentity` | ค่าใน `gh variable list` ผิด หรือยังไม่ได้ apply bootstrap |
| `systemctl status hermes` ขึ้นว่า `secret is missing HERMES_DASHBOARD_BASIC_AUTH_PASSWORD` | ทำส่วนที่ 3 ใหม่โดยเติม `--overwrite` แล้วสั่ง `sudo systemctl restart hermes` |
| สถานะยังเป็น `activating` นาน | ยังดาวน์โหลด image อยู่ ดูความคืบหน้าด้วย `sudo journalctl -u hermes -f` |
| เปิด `localhost:9119` ไม่ขึ้น | หน้าต่าง port forwarding ถูกปิดไป หรือ container ยังไม่ขึ้น |
| อยากดู log ของเครื่องตอนบูต | `sudo tail -n 100 /var/log/cloud-init-output.log` |
| `bootstrap destroy` ฟ้อง `BucketNotEmpty` | ใน S3 console เลือก bucket `cloudlab-tfstate-<SUFFIX>` > **Empty** (ลบทุกเวอร์ชัน) แล้วรัน destroy ใหม่ |
| `journalctl -u hermes` เห็น container หยุดแล้วเริ่มใหม่วนไปเรื่อยๆ (data volume ยังว่าง ไม่เคย setup) | รัน setup ครั้งแรกตามคำสั่งข้างล่าง |

**setup ครั้งแรก** (รันใน `aws ssm start-session` ทีละบรรทัด ถ้า wizard ถามหา API key ให้ข้าม เพราะ key มาจาก SSM แล้ว)

```bash
sudo systemctl stop hermes
IMAGE=$(grep -o 'nousresearch/hermes-agent@sha256:[0-9a-f]*' /etc/systemd/system/hermes.service | head -1)
sudo docker run -it --rm --env-file /run/hermes/secrets.env -v /srv/hermes-data:/opt/data "$IMAGE" setup
sudo systemctl start hermes
```
