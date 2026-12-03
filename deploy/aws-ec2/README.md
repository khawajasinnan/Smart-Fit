# SmartFit backend on AWS: one EC2 server

Your choices (29 Nov 2026):
- one EC2 server running the 8 backend services with Docker Compose;
- the GPU parts (try-on, hairstyle) stay on Modal;
- your existing AWS account with credits.

**What runs on the server:**
- the gateway and the services for chat, recommendations, scraping, body scan, try-on, hairstyle and scoring;
- Caddy in front, which gives the server a free HTTPS address.

Supabase (accounts and database) and Modal (GPU) stay where they are.

**You do the AWS steps yourself.** I never see your account, card, keys or passwords.

## Cost (check the current price in the AWS console; these are estimates)
| Item | Choice | About |
|---|---|---|
| Server | t3.xlarge (4 vCPU, 16 GB) in Mumbai (ap-south-1) | $0.18/hour, about $130/month if always on |
| Disk | 40 GB gp3 | about $4/month |
| Fixed IP | Elastic IP | free while attached to a running server; about $3.6/month while the server is stopped |

- **Save credits:** stop the server when you aren't testing or demoing (EC2 → Instances → Stop). Stopping keeps everything; starting brings it back in about a minute.
- **Smaller server:** once everything runs, `docker stats` shows the real memory use. Under about 6 GB, a t3.large (8 GB, about half the price) is enough.

## 1. Make the package (on your PC)
```
powershell -ExecutionPolicy Bypass -File D:\Smart-Fit\deploy\aws-ec2\make_package.ps1
```
This creates `D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz`.

It contains the backend code and its model files (which git leaves out on purpose). It never contains `.env` or any secret; the script checks this itself.

## 2. Create the server (AWS console, in your browser)
1. **Region:** top right → **Asia Pacific (Mumbai) ap-south-1**. It's the closest to Pakistan.
2. **EC2 → Launch instance.**
   - **Name:** `smartfit-backend`
   - **Image:** **Ubuntu Server 24.04 LTS** (64-bit x86)
   - **Instance type:** **t3.xlarge**
   - **Key pair:** *Create new key pair*, name `smartfit-key`, type RSA, format `.pem`. Save it in `D:\Smart-Fit\tools\aws\` (git already ignores `tools/`). Never share or commit it.
   - **Network settings → Edit,** then add these security group rules:
     - SSH, port 22, source **My IP**
     - HTTP, port 80, source Anywhere
     - HTTPS, port 443, source Anywhere
   - **Storage:** **40** GB, **gp3**
   - **Launch instance.**
3. **Fixed IP address:** EC2 → **Elastic IPs** → **Allocate**, then **Actions → Associate** with `smartfit-backend`.
   - Note the IP, e.g. `13.233.10.5`.
   - Your server's web address is that IP with dashes plus `.sslip.io`, e.g. **`13-233-10-5.sslip.io`**. It's free, needs no domain purchase, and HTTPS works on it.

## 3. Upload (PowerShell on your PC)
Replace `13.233.10.5` with your Elastic IP.

```
$key = "D:\Smart-Fit\tools\aws\smartfit-key.pem"
icacls $key /inheritance:r /grant:r "$($env:USERNAME):R"
scp -i $key D:\Smart-Fit\deploy-out\smartfit-backend.tar.gz ubuntu@13.233.10.5:~/
scp -i $key D:\Smart-Fit\.env ubuntu@13.233.10.5:~/smartfit.env
```
The `icacls` line restricts the key file to you; ssh refuses keys others can read.

## 4. Set up the server (once)
```
ssh -i $key ubuntu@13.233.10.5
mkdir -p ~/smartfit && tar -xzf ~/smartfit-backend.tar.gz -C ~/smartfit
mv ~/smartfit.env ~/smartfit/.env
bash ~/smartfit/deploy/aws-ec2/server_setup.sh
exit
```
Then log in again with the same `ssh` line, so that `docker` works without `sudo`.

## 5. Settings on the server
Open the file with `nano ~/smartfit/.env` and add or change these lines. Use your own values; **never send them in a chat**.

```
SMARTFIT_DOMAIN=13-233-10-5.sslip.io
MODAL_TOKEN_ID=...       (from C:\Users\Malik\.modal.toml on your PC: token_id)
MODAL_TOKEN_SECRET=...   (same file: token_secret)
TRYON_BACKEND=modal
HAIRSTYLE_BACKEND=modal
```
Save with Ctrl+O, Enter, then exit with Ctrl+X.

The ngrok lines aren't needed on the server; they can stay or go.

## 6. Start SmartFit
```
cd ~/smartfit
docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml up -d --build
```
- **First time:** about 15–30 minutes while the 8 images build.
- **Check the services:**
  ```
  docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml ps
  ```
  Every service should be "running" ("healthy" where it has a health check).
- **Check from your phone or PC browser:** `https://13-233-10-5.sslip.io/health`
- **Logs of one service, if something is wrong:**
  ```
  docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml logs --tail 100 gateway
  ```

## 7. Point the app at the server (on your PC)
1. Add `SMARTFIT_SERVER_DOMAIN=13-233-10-5.sslip.io` to `D:\Smart-Fit\.env`.
2. Run `D:\Smart-Fit\backend\set_app_ip.bat`. The app now uses `https://13-233-10-5.sslip.io/api/v1` on any network.
3. Build a new APK (or ask me to). After that, the backend on your PC (`run_local`) and ngrok are no longer needed.

## Updating the server later
Re-run step 1, upload the package (step 3, first `scp` only), then on the server:
```
cd ~/smartfit && tar -xzf ~/smartfit-backend.tar.gz -C ~/smartfit
docker compose -f docker-compose.yml -f deploy/aws-ec2/docker-compose.prod.yml up -d --build
```
Your `.env` on the server isn't touched by an update.

## Safety notes
- **SSH (port 22)** is open only to your own IP. If your home IP changes, update that rule in the security group.
- **Never commit** the `.pem` key or `.env`. Both are git-ignored.
- **Supabase service key:** the server's `.env` holds it, but the app never gets it.
