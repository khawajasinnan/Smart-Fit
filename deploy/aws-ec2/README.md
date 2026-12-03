# Deploying the SmartFit backend on AWS (step by step)

**The result:** the 8 backend services run on one AWS server (EC2) in Docker. Caddy sits in front and gives a free HTTPS address. The app talks to that address from any network, and your PC and ngrok are no longer needed.

| Stays where it is | What it does |
|---|---|
| **Supabase** | accounts, database, product catalog, photos |
| **Modal** | the GPU work: virtual try-on, hairstyles (Qwen), the 3D view |
| **NVIDIA / Gemini** | the stylist chat and the try-on check |

**You do every AWS step yourself.** Never paste a key, password or the `.pem` file into a chat.

```
 phone app ──HTTPS──> Caddy (443) ──> gateway :8000 ──> cv-analysis :8001, recommendation :8002, scraper :8003,
                      on the EC2 server                 chat :8004, tryon :8005, hairstyle :8006, scoring :8007
                                                                     │                 │
                                                      Supabase (data) ┘   Modal (GPU) ─┘
```

---

## 0. Cost (check the live prices in the AWS console)

| Item | Choice | About |
|---|---|---|
| Server | **t3.xlarge** (4 vCPU, 16 GB RAM), Mumbai | USD 0.18 an hour, about USD 130 a month if never stopped |
| Disk | **50 GB gp3** | about USD 5 a month |
| Fixed address | Elastic IP | free while the server runs; about USD 3.6 a month while it is stopped |
| Data out | phone traffic | the first 100 GB a month are free |

**Save credits:** stop the server when nobody is testing (EC2 → Instances → select → **Instance state → Stop**). Everything is kept; **Start** brings it back in about a minute and the services start by themselves.

---

## 1. Prepare your AWS account (once)

1. Sign in at https://console.aws.amazon.com.
2. **Protect the account:** click your name (top right) → **Security credentials** → **Multi-factor authentication (MFA)** → **Assign MFA device** → use an authenticator app on your phone.
3. **Budget alarm**, so you're never surprised:
   1. Go to **Billing and Cost Management → Budgets → Create budget**.
   2. Choose **Use a template → Monthly cost budget**.
   3. Set the amount (e.g. **USD 50**) and your email → **Create budget**.
4. **Region:** at the top right, choose **Asia Pacific (Mumbai) ap-south-1**, the closest to Pakistan. Every step below happens in this region. A server made in another region won't show up here.

---

## 2. On your PC: check the backend and make the package

1. Make sure the code on your PC is the latest, and that `run_local.bat` works (all 8 services answer). The server runs exactly this code.
2. Open **PowerShell** and run:
   ```
   powershell -ExecutionPolicy Bypass -File D:\Smart-Fit\deploy\aws-ec2\make_package.ps1
   ```
   It prints something like `2,345 files, 900 MB -> D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz`.
   - The package holds the backend code **with its model files**: the pose, face and hair models and the hairstyle gallery. Git leaves these out on purpose, so a `git clone` on the server would not be enough.
   - It **never** contains `.env` or any key; the script checks this and stops if it finds one.
3. You also upload your `D:\Smart-Fit\.env` to the server in step 4, by a direct encrypted copy. It holds the Supabase, NVIDIA, Gemini and Modal settings the services need.

---

## 3. Create the server (AWS console in your browser)

1. **EC2 → Instances → Launch instances.**
2. **Name:** `smartfit-backend`.
3. **Application and OS image:** **Ubuntu** → **Ubuntu Server 24.04 LTS (HVM), SSD Volume Type**, architecture **64-bit (x86)**.
4. **Instance type:** **t3.xlarge**.
5. **Key pair (login) → Create new key pair:**
   - name `smartfit-key`, type **RSA**, format **.pem**;
   - the browser downloads `smartfit-key.pem`. Move it to **`D:\Smart-Fit\tools\aws\smartfit-key.pem`** (Git ignores `tools/`).
   - AWS gives this file only once. Keep a copy somewhere safe, and **never share or commit it**.
6. **Network settings → Edit:**
   - **Auto-assign public IP:** Enable.
   - **Firewall (security groups):** Create security group, named `smartfit-sg`, with exactly these inbound rules:

   | Type | Port | Source | Why |
   |---|---|---|---|
   | SSH | 22 | **My IP** | only you can log in |
   | HTTP | 80 | Anywhere (0.0.0.0/0) | the free certificate is fetched over it, then it redirects to HTTPS |
   | HTTPS | 443 | Anywhere (0.0.0.0/0) | the app |

   Do **not** open 8000–8007: only Caddy faces the internet.
7. **Configure storage:** **50** GiB, **gp3**.
8. Click **Launch instance**, then **View all instances**. Wait until **Instance state = Running** and **Status check = 2/2 checks passed** (2–3 minutes).

### A fixed address (Elastic IP)
1. Go to **EC2 → Network & Security → Elastic IPs → Allocate Elastic IP address → Allocate**.
2. Select the new address → **Actions → Associate Elastic IP address**.
3. Choose **Instance:** `smartfit-backend` → **Associate**.
4. Write the address down, e.g. `13.233.10.5`. Everywhere below, **replace `13.233.10.5` with yours**.
5. Your server's web name is that address **with dashes, plus `.sslip.io`**, e.g. **`13-233-10-5.sslip.io`**. It's free and needs no domain purchase.

---

## 4. Upload the package and settings (PowerShell on your PC)

Windows 10 and 11 include `ssh` and `scp`. Run these lines one at a time, using **your** Elastic IP:
```
$ip  = "13.233.10.5"
$key = "D:\Smart-Fit\tools\aws\smartfit-key.pem"
icacls $key /inheritance:r /grant:r "$($env:USERNAME):R"
scp -i $key D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz ubuntu@${ip}:~/
scp -i $key D:\Smart-Fit\.env ubuntu@${ip}:~/smartfit.env
```
- The `icacls` line makes the key file readable only by you. Without it, `ssh` refuses to use the key.
- The first time, `scp` asks *"Are you sure you want to continue connecting?"*. Type `yes`.
- The package upload takes a few minutes, depending on your internet speed.

---

## 5. Set up the server (once)

1. Log in:
   ```
   ssh -i $key ubuntu@$ip
   ```
   The prompt changes to `ubuntu@ip-...:~$`. You're now typing **on the server**.
2. Unpack, move the settings into place, and install Docker, swap space and log limits:
   ```
   mkdir -p ~/smartfit && tar -xzf ~/smartfit-backend.tar.gz -C ~/smartfit
   mv ~/smartfit.env ~/smartfit/.env
   chmod 600 ~/smartfit/.env
   bash ~/smartfit/deploy/aws-ec2/server_setup.sh
   exit
   ```
3. Log in again with the same `ssh -i $key ubuntu@$ip` line, so that `docker` works without `sudo`.
4. Check:
   ```
   docker --version
   docker compose version
   ```
   `docker compose version` must be **2.24 or newer**. The setup script installs Ubuntu 24.04's own version, which is new enough.

---

## 6. Server settings (`.env` on the server)

Open the file with `nano ~/smartfit/.env`. Move with the arrow keys, add or change these lines, then save with **Ctrl+O, Enter** and exit with **Ctrl+X**:

```
SMARTFIT_DOMAIN=13-233-10-5.sslip.io
MODAL_TOKEN_ID=...          (on your PC: C:\Users\Malik\.modal.toml, the token_id line)
MODAL_TOKEN_SECRET=...      (same file, the token_secret line)
TRYON_BACKEND=modal
HAIRSTYLE_BACKEND=modal
HAIRSTYLE_ENGINE=modal
```

These are already in the file from your PC; **don't change them**:
- `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY` (the service key stays on the server; the app never gets it);
- `NVIDIA_API_KEY` and `GEMINI_API_KEY`.

These are not needed on the server:
- the `NGROK_...` lines (they can stay; they're ignored here);
- `LIGHTX_API_KEY` (hairstyles use Qwen on Modal).

---

## 7. Start SmartFit on the server

```
cd ~/smartfit
docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml up -d --build
```

- **First time:** 15–30 minutes while the 8 images build. The recommendation image downloads PyTorch and FashionCLIP.
- **When it returns to the prompt, check all services:**
  ```
  docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml ps
  ```
  Every line must say **running** (or **healthy**). If one says **restarting** or **exited**, see step 11.
- **Give it about 2 minutes** after the first start: the recommendation service loads FashionCLIP and the 29,000-product catalog from Supabase.

**To save typing,** add a short name once:
```
echo "alias sf='docker compose -f ~/smartfit/docker-compose.yml -f ~/smartfit/deploy/aws-ec2/docker-compose.prod.yml'" >> ~/.bashrc && source ~/.bashrc
```
After that, `sf ps`, `sf logs --tail 100 hairstyle`, `sf restart gateway` and so on work from any folder.

---

## 8. Check every service

1. **From the server**, one line checks all 8:
   ```
   for s in gateway:8000 cv-analysis:8001 recommendation:8002 scraper:8003 chat-orchestrator:8004 tryon:8005 hairstyle:8006 scoring:8007; do n=${s%%:*}; p=${s##*:}; printf "%-18s " $n; sf exec -T $n python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:$p/health',timeout=10).read()[:120])"; done
   ```
   Each line must show `"status":"ok"`. Two lines need a closer look:
   - **tryon** must also show `"backend":"modal","connected":true`;
   - **hairstyle** must show `"hair_engine":"qwen"`.
2. **From your phone or PC browser:** open `https://13-233-10-5.sslip.io/health`. It must show `{"status":"ok","service":"gateway"}` with a lock icon (a valid HTTPS certificate). The very first visit may take up to a minute while Caddy gets the certificate.
3. **API page (optional):** `https://13-233-10-5.sslip.io/docs`.

---

## 9. Point the app at the server and rebuild it (on your PC)

1. Add this line to `D:\Smart-Fit\.env`:
   ```
   SMARTFIT_SERVER_DOMAIN=13-233-10-5.sslip.io
   ```
2. Run `D:\Smart-Fit\backend\set_app_ip.bat`. It writes `API_BASE_URL=https://13-233-10-5.sslip.io/api/v1` into `frontend\env\dev.json`.
3. Rebuild the app:
   - **Android:**
     ```
     cd D:\Smart-Fit\frontend
     flutter build apk --debug --dart-define-from-file=env/dev.json
     ```
     The APK is at `frontend\build\app\outputs\flutter-apk\app-debug.apk`.
   - **iPhone:** see `docs/IOS_BUILD.md`, with the same `env/dev.json`.
4. **Supabase dashboard** → Authentication → URL Configuration: nothing changes. The sign-in return links are the app's, not the server's.
5. **Stop the PC backend** (`backend\run_local.bat -Stop`). Two backends running at once would both refresh the catalog into Supabase.

**Test the whole app on the phone, on mobile data (not Wi-Fi):**
- sign in;
- Home shows "Trending for you";
- the chat answers and shows products;
- a body scan;
- a virtual try-on;
- a hairstyle from the gallery;
- the look score.

---

## 10. Updating the server after code changes

1. On the PC: run step 2 again (make the package).
2. Upload only the package:
   ```
   scp -i $key D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz ubuntu@${ip}:~/
   ```
3. On the server:
   ```
   cd ~/smartfit && tar -xzf ~/smartfit-backend.tar.gz -C ~/smartfit
   sf up -d --build
   sf ps
   ```
   Only the changed images rebuild, usually in a few minutes. The server's `.env`, the HTTPS certificate and the learned models (Docker volumes) are kept.
4. **If you changed `.env` settings:** edit `~/smartfit/.env` on the server, then run `sf up -d` (no rebuild needed).
5. **If you changed GPU code** (`modal_app.py`, `qwen_hair_app.py`, ...): deploy it to Modal from the PC as before (`modal deploy ...`). The server only calls Modal.

---

## 11. Logs, problems and fixes

- **One service's latest log:** `sf logs --tail 100 hairstyle` (any name: gateway, cv-analysis, recommendation, scraper, chat-orchestrator, tryon, hairstyle, scoring, caddy).
- **Follow it live:** `sf logs -f gateway` (Ctrl+C to stop watching).
- **Memory and CPU per service:** `docker stats` (Ctrl+C to stop).
- **Disk:** `df -h /`. To clean up old images: `docker image prune -f`.

| What you see | What to do |
|---|---|
| `ssh: Permission denied (publickey)` | Use the right key (`-i $key`), user `ubuntu`, and run the `icacls` line again. |
| `ssh: Connection timed out` | The SSH rule allows only your old IP; your home IP changed. Go to **EC2 → Security Groups → smartfit-sg → Edit inbound rules → SSH → My IP → Save**. Also check the server is **Running**. |
| `SMARTFIT_DOMAIN` error when starting | The `SMARTFIT_DOMAIN=` line is missing from `~/smartfit/.env` (step 6). |
| `/health` in the browser: certificate error or no answer | Ports 80 and 443 must be open to Anywhere (step 3). Look at `sf logs --tail 50 caddy`. If it says "rate limit" for sslip.io, use a free DuckDNS name instead (below). |
| A service is **restarting** | `sf logs --tail 100 <name>` shows the error. A message naming a missing setting means `.env` needs that line (compare with your PC's `.env`). |
| **recommendation** is slow or "starting up" | Normal for about 2 minutes after a start (FashionCLIP and the catalog loading). If it stays that way, check `docker stats`: memory near the limit means the server needs a t3.xlarge. |
| Try-on or hairstyle: "busy" or "not available" | `sf exec tryon env \| grep MODAL` must show both Modal lines. Check that `TRYON_BACKEND=modal` and `HAIRSTYLE_BACKEND=modal` are in `.env`, and that your Modal account has credits. |
| The app says "Backend is not reachable" | The server is stopped, or the app was built with the old ngrok address. Do step 9 again. |
| Disk full | `docker image prune -af` and `docker builder prune -af`, then `sf up -d --build`. |
| Out of memory while building | The setup script adds 4 GB of swap; build again. If it repeats, build one image at a time: `sf build recommendation`, then `sf up -d --build`. |

**If sslip.io's certificate fails (rate limit), use a free DuckDNS name:**
1. Go to https://www.duckdns.org and sign in. Create a name, e.g. `smartfit-ali`, and set its IP to your Elastic IP.
2. On the server, set `SMARTFIT_DOMAIN=smartfit-ali.duckdns.org` in `.env`, then run `sf up -d caddy`.
3. On the PC, set `SMARTFIT_SERVER_DOMAIN=smartfit-ali.duckdns.org`, then do step 9 again.

---

## 12. Day-to-day

- **Stop / start:** EC2 console → the instance → **Instance state → Stop / Start**. The services start by themselves after **Start**. The Elastic IP and HTTPS stay the same.
- **Reboot after Ubuntu updates:** run `sudo apt-get update && sudo apt-get upgrade -y`, then `sudo reboot`. Everything comes back by itself.
- **Watch costs:** Billing → Bills, plus the budget alarm from step 1.
- **Backups:** the important data is in **Supabase**, not on this server, so the server can be rebuilt from steps 3–8 at any time. Optionally, make a disk snapshot: EC2 → Volumes → the volume → Actions → Create snapshot.

## 13. Removing everything (when the project is over)

1. Go to **EC2 → Instances** → the instance → **Instance state → Terminate**. This deletes its disk.
2. Go to **Elastic IPs** → the address → **Actions → Release Elastic IP address**. An address you keep but don't use is billed.
3. Delete any snapshots and the `smartfit-sg` security group.

## Safety notes
- SSH (port 22) is open only to your IP. The services (8000–8007) aren't reachable from the internet; only Caddy on 443 is.
- `.env` on the server is readable only by the `ubuntu` user (`chmod 600`). The Supabase service key never goes into the app.
- **Never commit** `smartfit-key.pem` or `.env`; both are ignored by Git.
