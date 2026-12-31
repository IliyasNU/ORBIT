# Running ORBIT

| What | Command (from the folder of the repository) |
|---|---|
| On your own computer | `docker compose up -d`, then http://localhost:8000 |
| On a server with a domain and HTTPS | `./deploy/setup.sh orbit.example.com` |
| Back up everything | `./deploy/backup.sh` |
| Try whether a backup works, next to the running ORBIT | `./deploy/restore.sh --check backups/orbit-…` |
| Put a backup back, also on another computer | `./deploy/restore.sh backups/orbit-…` |
| Update | `./deploy/backup.sh && git pull && docker compose up -d --build` |

On Windows run the scripts in Git Bash or WSL.

## A server

A Linux machine with Docker and the compose plugin, better with 2 GB of memory or more, because building needs more than running
(ORBIT and its database take about 220 MB). Point the DNS record of the domain to it, allow the ports 22, 80 and 443, clone the
repository to `/opt/orbit` and run `setup.sh`. It writes `.env` with a password for the database, starts Caddy in front of ORBIT and
gets a certificate. Then create your account at once: until the first one exists, anybody can.

ORBIT itself listens on this machine only. That matters, because ports that Docker publishes are not covered by `ufw`.

## Locked out

Somebody who uses two-step sign-in and has lost both the phone and the recovery codes gets in again after

```
docker compose exec orbit python -m orbit.unlock you@example.com
```

It switches the second step off, the password stays.

## Backups

A backup is a folder with the database, the uploaded files with the keys, and `.env`. It holds everything, so keep it private, and keep a
copy on another machine. Every night, for the last 14 days (`ORBIT_KEEP_DAYS`):

```
15 3 * * * root cd /opt/orbit && ./deploy/backup.sh /var/backups/orbit
```

in `/etc/cron.d/orbit`. To move to another computer, start ORBIT there, copy the folder and run `restore.sh`. It refuses to overwrite
accounts unless `--replace` is given.

To go back to an earlier version, check out its commit, build, and restore the backup from before the update: the database only migrates
forward.
